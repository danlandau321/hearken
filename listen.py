#!/usr/bin/env python3
"""listen <file.pdf>  --  turn a PDF into an MP3 you can play on your phone.

Steps:
  1. Read the PDF in true reading order (PyMuPDF4LLM layout analysis handles
     multi-column pages).
  2. Clean it for listening: drop running headers/footers, page numbers,
     footnotes and footnote markers, figures, tables, captions, citations
     like [12] and the reference list; rejoin words hyphenated across lines.
  3. Speak it with Kokoro (voice af_jessica) in small chunks, streamed straight
     into an MP3 so long documents never have to fit in memory.
  4. Save the MP3 into the "Listen" folder of Google Drive.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from pathlib import Path

import names
from refs import speak_references

DRIVE_FOLDER_NAME = "Listen"
SAMPLE_RATE = 24000          # Kokoro's output rate
MAX_CHUNK_CHARS = 350        # comfortably under Kokoro's 510-token limit
MODEL_REPO = "hexgrad/Kokoro-82M"
VOICES = {"woman": "af_jessica", "man": "am_onyx"}

SKIP_CLASSES = {"page-header", "page-footer", "footnote", "picture",
                "formula", "table", "caption"}
HEADING_CLASSES = {"title", "section-header"}

CAPTION_RE = re.compile(r"^(figure|fig\.?|table|tab\.|algorithm|listing|scheme|plate)\s*\d+\s*[.:|]", re.I)
REFS_RE = re.compile(r"^(\d+\.?\s*|[ivx]+\.\s*)?(references|bibliography|works cited|literature cited|references and notes)\s*$", re.I)
PAGENUM_RE = re.compile(r"^(page\s*)?[-–—\s]*(\d{1,4}|[ivxlc]{1,7})[-–—\s]*(\s*(of|/)\s*\d{1,4})?$", re.I)
EMAIL_RE = re.compile(r"@[\w-]+\.[A-Za-z]{2,}")
CITATION_RE = re.compile(r"\s*\[\s*\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\s*\]")
MARKER_RE = re.compile(r"^[\d*†‡§¶‖#,]{1,4}$")
SENT_END = ('.', '!', '?', ':', ';', '."', '.”', '?”', '!”', '.)', '.’')


# --------------------------------------------------------------------------
# 1 + 2. Extraction and cleaning
# --------------------------------------------------------------------------

_WORDS = None


def _dictionary():
    global _WORDS
    if _WORDS is None:
        _WORDS = set()
        try:
            with open("/usr/share/dict/words", encoding="utf-8", errors="ignore") as f:
                _WORDS = {w.strip().lower() for w in f}
        except OSError:
            pass
    return _WORDS


def _is_word(w: str) -> bool:
    d = _dictionary()
    w = w.lower()
    if w in d:
        return True
    for suf in ("s", "es", "ed", "d", "ing", "ly", "er", "ers"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            stem = w[: -len(suf)]
            if stem in d or stem + "e" in d:
                return True
    return False


def join_hyphen(left: str, right: str) -> str:
    """Join `left` (ends with '-') and `right` (continuation on next line)."""
    m1 = re.search(r"([A-Za-z]+)-$", left)
    m2 = re.match(r"([A-Za-z]+)", right)
    if not m1 or not m2:
        return left + right                       # e.g. "152-" + "layer"
    a, b = m1.group(1), m2.group(1)
    if b[0].isupper():                            # "Levenberg-" + "Marquardt"
        return left + right
    if _dictionary() and not _is_word(a + b) and _is_word(a) and _is_word(b) \
            and len(a) > 2 and len(b) > 2:
        return left + right                       # real compound: keep hyphen
    return left[:-1] + right                      # line-break hyphen: remove


_SPAN_FIX = {}     # span text as extracted -> text with phantom spaces removed


def find_phantom_spaces(page):
    """Some typesetting programs mark every possible hyphenation point with a
    zero-width "space", so text extracts as "dis ci ples". A real space pushes
    the next letter along; a phantom one has the next letter sitting on top of
    it. Record the corrected text of every span that contains one."""
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                chars = span["chars"]
                raw = "".join(c["c"] for c in chars)
                if " " not in raw:
                    continue
                keep = []
                for i, c in enumerate(chars):
                    if c["c"] == " " and i + 1 < len(chars):
                        width = c["bbox"][2] - c["bbox"][0]
                        if chars[i + 1]["bbox"][0] < c["bbox"][0] + 0.4 * width:
                            continue             # next letter overlaps: phantom
                    keep.append(c["c"])
                fixed = "".join(keep)
                if fixed != raw:
                    _SPAN_FIX[raw] = fixed


def _span_text(s) -> str:
    if not _SPAN_FIX:
        return s["text"]
    return _SPAN_FIX.get(s["text"], s["text"])


def _line_text(line, drop_markers=True) -> str:
    """Text of one line. Spaces come from the gaps between spans (justified
    PDFs often carry no space characters); superscript markers are dropped."""
    spans = [s for s in line["spans"] if s["text"].strip()]
    if not spans:
        return ""
    base = max(s["size"] for s in spans)
    out, prev = "", None
    for s in spans:
        t = _span_text(s)
        small_raised = s["size"] <= base * 0.8 and prev is not None and \
            s["origin"][1] < prev["origin"][1] - 0.5
        if drop_markers and (s["flags"] & 1 or small_raised) and MARKER_RE.match(t.strip()) \
                and out and not out.rstrip()[-1:].isdigit():
            continue                              # footnote marker
        if prev is not None and not out.endswith(" ") and not t.startswith(" "):
            gap = s["bbox"][0] - prev["bbox"][2]
            if gap > 0.12 * max(s["size"], prev["size"]) or gap < -5:
                out += " "
        out += t
        prev = s
    return re.sub(r"\s+", " ", out).strip()


def _box_text(box) -> str:
    """Join a block's lines into running text. A line that stops well short of
    the right edge, followed by a full line opening with a capital, is a real
    break (e.g. a verse reference set on its own line above the comment): if
    it has no punctuation of its own, give it a full stop so the voice pauses."""
    lines = [(l, _line_text(l)) for l in box.textlines or []]
    lines = [(l, t) for l, t in lines if t]
    width = max(box.x1 - box.x0, 1)
    text, prev = "", None
    for line, lt in lines:
        if not text:
            text = lt
        elif text.endswith("-") and lt[:1].isalpha():
            text = join_hyphen(text, lt)
        else:
            short = prev["bbox"][2] < box.x0 + 0.75 * width
            full = line["bbox"][2] > box.x0 + 0.90 * width
            opener = lt.lstrip("\"“‘'(")[:1]
            if short and full and opener.isupper() and text[-1].isalnum():
                text += "."
            text += " " + lt
        prev = line
    return text


def _starts_with_marker(box) -> bool:
    """A 'text' box that opens with a superscript number is a stray footnote."""
    for line in box.textlines or []:
        spans = [s for s in line["spans"] if s["text"].strip()]
        if not spans:
            continue
        s0 = spans[0]
        if not MARKER_RE.match(s0["text"].strip()):
            return False
        if s0["flags"] & 1:
            return True
        return len(spans) > 1 and s0["size"] <= spans[1]["size"] * 0.8 and \
            s0["origin"][1] < spans[1]["origin"][1]
    return False


def _norm_key(text: str) -> str:
    return re.sub(r"\d+", "#", text.lower()).strip()


def clean_inline(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("­", "")
    text = CITATION_RE.sub("", text)
    text = re.sub(r"\s*\{\d{1,3}\}\s*", " ", text)       # "{1}" note markers
    text = speak_references(text)
    text = re.sub(r"https?://\S+|www\.\S+", "", text)
    text = re.sub(r"[-_=*~.]{4,}|[–—]{3,}", " ", text)      # ruled lines, dot leaders
    text = re.sub(r"\s*(?<!-)-{2,3}(?!-)\s*", "—", text)       # "--" is an em dash
    text = re.sub(r"\bFigs?\.\s*(?=\d)", "Figure ", text)
    text = re.sub(r"\bEqn?s?\.\s*(?=[\d(])", "Equation ", text)
    text = re.sub(r"\bSec\.\s*(?=\d)", "Section ", text)
    text = re.sub(r"\bet al\.(?=\s+[a-z(,\[])", "et al", text)
    text = re.sub(r"\s+([,.;:!?)])", r"\1", text)
    text = re.sub(r"\(\s*[,;]?\s*\)", "", text)       # brackets emptied above
    return re.sub(r"\s{2,}", " ", text).strip()


SMALL_WORDS = {"a", "an", "and", "as", "at", "but", "by", "for", "from", "in", "into", "nor",
               "of", "on", "or", "the", "to", "upon", "with"}
KEEP_CAPS = {"KJV", "RSV", "RV", "ASV", "NIV", "NAS", "NASB", "AD", "BC", "USA", "UK"}


def _title_case(text: str) -> str:
    words, out = text.split(), []
    for i, word in enumerate(words):
        core = word.strip("\"'“”‘’()[],.;:!?")
        if any(c.isdigit() for c in core) or core in KEEP_CAPS \
                or (len(core) > 1 and re.fullmatch(r"[IVXLC]+", core)):
            out.append(word)                     # R4064, 12-20-26, KJV, VII stay as written
            continue
        low = word.lower()
        opens = i == 0 or words[i - 1].endswith((":", ".", "?", "!", "—"))
        if core.lower() in SMALL_WORDS and not opens and i != len(words) - 1:
            out.append(low)
            continue
        out.append(re.sub(r"(?:^|(?<=[-—/]))([^a-z]*)([a-z])",
                          lambda m: m.group(1) + m.group(2).upper(), low))
    return " ".join(out)


def written_title(text: str) -> str:
    """The name shown in an audio player: as written on the page (R4064, not
    "Reprint forty sixty-four"), with all-capitals turned into normal capitals."""
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    text = re.sub(r"\s*\{\d{1,3}\}\s*", " ", text)       # "{1}" note markers
    text = " ".join(text.split()).strip(" -–—_")
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 3 and (sum(c.isupper() for c in letters) > 0.6 * len(letters)
                             or not any(c.isupper() for c in letters)):
        text = _title_case(text)
    return re.sub(r"\br(?=\d{3,4}\b)", "R", text)


EXTRA_RE = re.compile(r"""[\s_,-]*(?: \(\d+\)                       # "(1)" from a second download
                           | \b(?:revision|rev|version|ver|draft)\.?\s*\d+(?:\.\d+)*
                           | \bv\d+(?:\.\d+)*\b
                           | \b(?:copy|final|draft)\b
                           | [\s_-]+-\s*normal $ )""", re.I | re.X)


def name_title(stem: str) -> str:
    """A file name as a title, without the bookkeeping: "- Revision 4(1)", "copy"."""
    tidy = stem.replace("_", " ")
    while True:
        cut = EXTRA_RE.sub("", tidy)
        if cut == tidy:
            break
        tidy = cut
    return written_title(tidy) or written_title(stem)


def player_title(head, stem: str, page_label: str = "", reprint=None) -> str:
    """What an audio player shows: the first page's headline, else the file
    name; with the Reprint number in front when the document has one."""
    title = head or (name_title(stem) + page_label)
    if not re.search(r"\bR\d{3,4}\b", title):
        m = re.search(r"\bR(\d{3,4})\b", stem, re.I)
        number = reprint or (m and "R" + m.group(1))
        if number:
            title = f"{number} {title}"
    return title


PAGE_MARK = re.compile(r"\[?(R\d+) ?: ?page \d+\]?$", re.I)   # "[R2274 : page 74]"


DATE_ONLY = re.compile(r"(?:[A-Z][a-z]{2,8}\.? \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?|[\d/.-]+)\.?$")


def headline(text: str):
    """The text as a title, if it reads like a headline; otherwise None."""
    t = written_title(text)
    if PAGE_MARK.match(t) or DATE_ONLY.match(t):
        return None                              # the file name says more than these
    if text.strip().isupper() and re.search(r"\w\.$", t):
        t = t[:-1]                               # "STRONG DELUSION." is a headline
    if 3 <= len(t) <= 90 and len(t.split()) <= 14 and re.search(r"[A-Za-z]{3}", t) \
            and not t.endswith((".", ",", ";", ":")):
        return t
    return None


WORD_TYPES = {".docx", ".doc", ".rtf", ".odt"}
TEXT_TYPES = {".txt", ".md"}


def _finish(paras):
    """Shared last step: clean each paragraph and end it with a full stop."""
    out = []
    for kind, text in paras:
        text = clean_inline(text)
        if kind == "text" and text[-1:].isalnum():
            text += "."
        if text and re.search(r"[A-Za-z]", text):
            out.append((kind, text))
    return out


def _join_lines(text: str) -> str:
    """Line breaks inside a paragraph: a break with no punctuation is a full stop."""
    out = ""
    for line in (l.strip() for l in text.splitlines()):
        if not line:
            continue
        if out and out[-1].isalnum():
            out += "."
        out += (" " if out else "") + line
    return out


def _unwrap(block: str) -> str:
    """Text wrapped at a fixed width (every line about the same length) is one
    paragraph, so its line breaks are not sentence ends."""
    lines = [l.strip() for l in block.splitlines() if l.strip()]
    body = [len(l) for l in lines[:-1]]
    if len(lines) >= 3 and min(body) >= 45 and max(body) - min(body) <= 22:
        return " ".join(lines)
    return block


def _looks_like_heading(text: str) -> bool:
    return len(text) < 100 and text.isupper() and len(re.findall(r"[A-Z]{2,}", text)) >= 2 \
        and not text.endswith((".", ",", ";"))


def extract_document(path: Path):
    """Word documents and plain text: the words are already in reading order.
    Headers, footers, footnotes and tables are left out. The title is the
    headline that opens a Word document, if it has one (the title stored
    inside the file is ignored: it is often just "Word Document")."""
    suffix = path.suffix.lower()
    paras, title, reprint = [], None, None
    if suffix in TEXT_TYPES:
        raw = path.read_text(encoding="utf-8", errors="replace")
        m = re.match(r"\s*\[(R\d+) ?: ?page \d+\]", raw)
        reprint = m and m.group(1)
        for block in re.split(r"\n\s*\n", raw):
            block = re.sub(r"\[R\d+ ?: ?page \d+\]", "", block)   # Reprint page markers
            text = _join_lines(_unwrap(block))
            if text:
                paras.append(["heading" if _looks_like_heading(text) else "text", text])
    else:
        import docx
        with tempfile.TemporaryDirectory() as tmp:
            if suffix != ".docx" and sys.platform != "darwin":
                sys.exit(f"{path.name}: on this computer only .docx Word files can be read. "
                         "Open it in Word and save it as .docx.")
            if suffix != ".docx":                # old .doc, .rtf, .odt: let the Mac convert
                converted = Path(tmp) / "converted.docx"
                r = subprocess.run(["textutil", "-convert", "docx", "-output", str(converted),
                                    str(path)], capture_output=True, text=True)
                if r.returncode != 0 or not converted.is_file():
                    sys.exit(f"Couldn't read {path.name}. {r.stderr.strip()}")
                path_to_open = converted
            else:
                path_to_open = path
            document = docx.Document(str(path_to_open))
            for p in document.paragraphs:
                text = _join_lines(p.text)
                if not text:
                    continue
                style = (p.style.name or "").lower() if p.style is not None else ""
                heading = style.startswith(("heading", "title")) or _looks_like_heading(text)
                if title is None and (all(PAGE_MARK.match(t) for _, t in paras)
                                      or (style.startswith("title") and len(paras) < 5)):
                    title = headline(p.text)
                    m = PAGE_MARK.match(written_title(p.text))
                    reprint = reprint or (m and m.group(1))
                paras.append(["heading" if heading else "text", text])
    return title, _finish(paras), reprint


def fix_reading_order(boxes):
    """The layout model sometimes reads a whole right-hand column before the
    last few blocks at the foot of the left-hand one. Put those blocks back.
    The tell-tale: the left column's earlier block ends a sentence, yet the
    right-hand column opens mid-sentence (lower case) -- so what it continues
    must be the stranded blocks under that earlier block. (A block that ends
    mid-word or mid-sentence really does continue to the right: leave it.)"""
    out, moved = [], set()
    for b in boxes:
        pos = len(out)
        for k in range(len(out) - 1, -1, -1):
            p = out[k]
            overlap = min(b.x1, p.x1) - max(b.x0, p.x0)
            if overlap > 0.5 * (b.x1 - b.x0):          # p is in b's column
                between = out[k + 1:]
                if between and p.y1 <= b.y0 + 5 \
                        and min(r.y0 for r in between) < p.y0 - 20:
                    ptxt, rtxt = _box_text(p), _box_text(between[0])
                    if id(p) in moved or (ptxt.endswith(SENT_END)
                                          and rtxt[:1].islower()):
                        pos = k + 1
                        moved.add(id(b))
                break
            if p.x0 < b.x1 - 10:                       # p is not to the right of b
                break
        out.insert(pos, b)
    return out


def extract(pdf_path: Path, keep_references=False, pages=None):
    """Return (title, [(kind, text), ...], reprint) with kind in {'heading', 'text'}.
    title is the first page's headline, or None if it has none; reprint is the
    Reprint number from a page marker above it ("R2274"), or None."""
    import pymupdf
    from pymupdf4llm.helpers import document_layout

    doc = pymupdf.open(pdf_path)
    if doc.needs_pass:
        sys.exit("This PDF is password-protected. Remove the password and try again.")
    _SPAN_FIX.clear()
    for n in (pages if pages is not None else range(doc.page_count)):
        find_phantom_spaces(doc[n])
    parsed = document_layout.parse_document(doc, use_ocr=False, pages=pages)
    npages = len(parsed.pages)

    # Pass 1: turn layout boxes into candidate items, remembering position.
    items = []                                   # dicts: kind, text, page, margin
    for pg in parsed.pages:
        for box in fix_reading_order(pg.boxes):
            cls = box.boxclass
            if cls in SKIP_CLASSES or not box.textlines:
                continue
            if cls not in HEADING_CLASSES and _starts_with_marker(box):
                continue                         # footnote the model missed
            text = _box_text(box)
            if not text:
                continue
            if re.match(r"\{\d{1,3}\}", text) and len(text) < 80 \
                    and box.y0 > pg.height * 0.85:
                continue                         # "{1} Dec. 3 Manna, ..." source note
            if cls == "text" and len(text) < 100 and text.isupper() \
                    and len(re.findall(r"[A-Z]{2,}", text)) >= 2 \
                    and not text.endswith((".", ",", ";")):
                cls = "section-header"           # an all-capitals line is a heading
            margin = box.y1 < pg.height * 0.10 or box.y0 > pg.height * 0.90
            short = len(box.textlines) <= 2 and len(text) < 120
            items.append({"cls": cls, "text": text, "page": pg.page_number,
                          "margin": margin and short, "y0": box.y0, "y1": box.y1,
                          "w": box.x1 - box.x0,
                          # last line stops short of the right edge: paragraph is over
                          "ended": len(box.textlines) > 1 and box.textlines[-1]["bbox"][2]
                          < box.x0 + 0.75 * (box.x1 - box.x0)})

    # Pass 2: running headers/footers the layout model let through --
    # the same short line (digits ignored) in the margin of many pages.
    seen = Counter()
    for it in items:
        if it["margin"]:
            seen[_norm_key(it["text"])] += 1
    repeated = {k for k, n in seen.items() if n >= (2 if npages < 12 else 3)
                and n >= 0.25 * npages}

    paras, title, reprint, in_refs, last = [], None, None, False, None
    for it in items:
        text, cls = it["text"], it["cls"]
        if it["margin"] and (_norm_key(text) in repeated or PAGENUM_RE.match(text)):
            continue
        if PAGENUM_RE.match(text) and len(text) < 12:
            continue
        if CAPTION_RE.match(text):
            continue
        heading = cls in HEADING_CLASSES and not text[:1].islower() \
            and len(text) < 200
        if heading:
            in_refs = bool(REFS_RE.match(text)) and not keep_references
            if in_refs:
                continue
        elif in_refs:
            continue
        if not heading and len(text) < 200 and EMAIL_RE.search(text):
            continue                             # author e-mail lines
        if title is None and it["page"] == items[0]["page"] \
                and (cls == "title" or (heading and all(k == "heading" for k, _ in paras))):
            title = headline(text)               # the headline on the first page
            m = PAGE_MARK.match(written_title(text))
            reprint = reprint or (m and m.group(1).upper())

        if heading:
            if paras and paras[-1][0] == "heading" and last and last["page"] == it["page"] \
                    and last["cls"] != "title" and 0 <= it["y0"] - last["y1"] < 6:
                paras[-1][1] += " " + text       # a heading set on two lines
            else:
                paras.append(["heading", text])
            last = it
            continue
        before, last = last, it

        # Body text: glue a paragraph that was split by a column or page break.
        prev = paras[-1] if paras else None
        if prev and prev[0] == "text":
            if prev[1].endswith("-") and text[:1].isalpha() and text[:1].islower():
                prev[1] = join_hyphen(prev[1], text)
                continue
            if text[:1].islower() or (not prev[1].endswith(SENT_END)
                                      and len(prev[1]) > 40 and cls == "text"
                                      and not (before and (before.get("ended") or
                                                           abs(before["w"] - it["w"]) > 0.15 * it["w"]))):
                prev[1] += " " + text
                continue
        if cls == "list-item":
            text = re.sub(r"^[•●◦▪■□–\-*·○]\s*", "", text)
        paras.append(["text", text])

    return title, _finish(paras), reprint


# --------------------------------------------------------------------------
# 3. Speech
# --------------------------------------------------------------------------

def split_chunks(text: str, limit: int = MAX_CHUNK_CHARS):
    """Split a paragraph into speakable chunks no longer than `limit`,
    breaking at sentence ends, then clause marks, then spaces."""
    sentences = re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”’)]))\s+(?=[\"“‘(A-Z0-9])", text)
    pieces = []
    for s in sentences:
        while len(s) > limit:
            cut = max(s.rfind(m, 0, limit) for m in ("; ", ", ", ": ", " – ", " — "))
            cut = cut + 1 if cut > limit // 3 else s.rfind(" ", 0, limit)
            if cut <= 0:
                cut = limit
            pieces.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            pieces.append(s)
    chunks, cur = [], ""
    for p in pieces:
        if cur and len(cur) + 1 + len(p) > limit:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def _model_cached(voice: str) -> bool:
    hub = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub"
    snap = hub / ("models--" + MODEL_REPO.replace("/", "--")) / "snapshots"
    return bool(glob.glob(str(snap / "*" / "*.pth"))) and \
        bool(glob.glob(str(snap / "*" / "voices" / f"{voice}.pt")))


def app_folder() -> Path:
    """Where our own files live: next to this script, or inside the packaged app."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


LEAN_MODEL = Path(os.environ.get("HEARKEN_MODEL") or app_folder() / "models" / "kokoro-v1.0.int8.onnx")
LEAN_VOICES = app_folder() / "models" / "voices-v1.0.bin"
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}   # no console flash


def ffmpeg_path() -> str:
    """The system's ffmpeg if there is one, otherwise the copy that ships with the app."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("ffmpeg is missing, so the MP3 can't be made.")


def default_engine() -> str:
    """'lean' (small ONNX player) when its voice files are present, else 'full'."""
    choice = os.environ.get("HEARKEN_ENGINE")
    if choice in ("lean", "full"):
        return choice
    try:
        import importlib.util
        if importlib.util.find_spec("kokoro") and importlib.util.find_spec("torch"):
            return "full"
    except Exception:
        pass
    return "lean"


def make_voice(engine: str, voice: str, speed: float):
    """Return a function: text -> list of float32 audio arrays at 24 kHz.

    Both engines run the same Kokoro voice and the same pronunciation step
    (misaki); they differ only in the software that plays the voice model.
      full: PyTorch (the original, large)
      lean: ONNX Runtime (small; what the shared Mac/PC app ships with)"""
    import warnings
    warnings.filterwarnings("ignore")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")   # plain HTTPS downloads

    if engine == "lean":
        import logging
        logging.getLogger("kokoro_onnx").setLevel(logging.ERROR)
        from kokoro_onnx import Kokoro
        from misaki import en, espeak
        if not LEAN_MODEL.is_file() or not LEAN_VOICES.is_file():
            sys.exit(f"The voice files are missing from {LEAN_MODEL.parent}.")
        g2p = en.G2P(trf=False, british=False, fallback=espeak.EspeakFallback(british=False))
        names.teach(g2p.lexicon)
        kokoro = Kokoro(str(LEAN_MODEL), str(LEAN_VOICES))

        def lean_chunk(text):
            phonemes, _ = g2p(names.calm_capitals(text, g2p.lexicon))
            if not phonemes.strip():
                return []
            audio, _rate = kokoro.create(phonemes, voice=voice, speed=speed, is_phonemes=True)
            return [audio]
        return lean_chunk

    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    if _model_cached(voice):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")   # no network once downloaded
    from kokoro import KPipeline
    pipeline = KPipeline(lang_code="a", repo_id=MODEL_REPO)
    names.teach(pipeline.g2p.lexicon)

    def full_chunk(text):
        return [r.audio.detach().cpu().numpy()
                for r in pipeline(names.calm_capitals(text, pipeline.g2p.lexicon), voice=voice, speed=speed, split_pattern=None)
                if r.audio is not None]
    return full_chunk


def end_chime():
    """Two soft bell notes, so the end of one recording doesn't run into the next."""
    import numpy as np
    t = np.arange(int(1.8 * SAMPLE_RATE)) / SAMPLE_RATE

    def bell(freq, start):
        since = np.clip(t - start, 0, None)
        ring = np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t)
        return ring * np.exp(-3.2 * since) * np.clip(since / 0.008, 0, 1)
    sound = 0.16 * (bell(659.26, 0.0) + bell(523.25, 0.38))        # E, then C below it
    sound[-1200:] *= np.linspace(1, 0, 1200)
    quiet = lambda s: np.zeros(int(s * SAMPLE_RATE))               # noqa: E731
    return np.concatenate([quiet(0.7), sound, quiet(0.8)]).astype("float32")


def synthesize(paras, mp3_path: Path, title: str, voice: str, speed: float, engine: str = "full",
               chime: bool = True):
    """Speak every paragraph and stream the audio into an MP3. Returns seconds."""
    import numpy as np

    voice_chunk = make_voice(engine, voice, speed)

    jobs = []                                    # (text, pause_after_seconds)
    for kind, text in paras:
        chunks = split_chunks(text)
        for i, c in enumerate(chunks):
            last = i == len(chunks) - 1
            jobs.append((c, (0.9 if kind == "heading" else 0.55) if last else 0.2))
    total_chars = sum(len(c) for c, _ in jobs) or 1

    ffmpeg = subprocess.Popen(
        [ffmpeg_path(), "-loglevel", "error", "-y",
         "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
         "-codec:a", "libmp3lame", "-b:a", "64k",
         "-metadata", f"title={title}", "-metadata", "artist=Hearken",
         "-metadata", "genre=Speech", "-id3v2_version", "3", str(mp3_path)],
        stdin=subprocess.PIPE, **NO_WINDOW)

    def speak(text):
        n = 0
        for audio in voice_chunk(text):
            pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
            ffmpeg.stdin.write(pcm.tobytes())
            n += len(pcm)
        return n

    def speak_safely(text, depth=0):
        """A chunk that fails is retried in halves; a hopeless scrap is skipped."""
        try:
            return speak(text)
        except BrokenPipeError:
            raise
        except Exception as e:                    # noqa: BLE001
            words = text.split()
            if depth >= 3 or len(words) < 4:
                print(f"\n  skipped an unreadable passage ({e.__class__.__name__}): "
                      f"{text[:60]}...", file=sys.stderr)
                return 0
            mid = len(words) // 2
            return speak_safely(" ".join(words[:mid]), depth + 1) + \
                speak_safely(" ".join(words[mid:]), depth + 1)

    samples, done, t0 = 0, 0, time.time()
    try:
        for i, (text, pause) in enumerate(jobs, 1):
            samples += speak_safely(text)
            silence = int(pause * SAMPLE_RATE)
            ffmpeg.stdin.write(b"\0\0" * silence)
            samples += silence
            done += len(text)
            el = time.time() - t0
            eta = el / done * (total_chars - done)
            print(f"\r  speaking: chunk {i}/{len(jobs)}  {100 * done // total_chars:3d}%  "
                  f"audio {samples / SAMPLE_RATE / 60:5.1f} min  "
                  f"about {eta / 60:4.1f} min left ", end="", flush=True)
        if chime:
            pcm = (end_chime() * 32767).astype("<i2")
            ffmpeg.stdin.write(pcm.tobytes())
            samples += len(pcm)
    finally:
        ffmpeg.stdin.close()
        rc = ffmpeg.wait()
        print()
    if rc != 0:
        sys.exit("ffmpeg failed while writing the MP3.")
    return samples / SAMPLE_RATE


# --------------------------------------------------------------------------
# 4. Google Drive
# --------------------------------------------------------------------------

def drive_folder() -> Path:
    if os.environ.get("LISTEN_DIR"):
        return Path(os.environ["LISTEN_DIR"]).expanduser()
    roots = sorted(glob.glob(str(Path.home() / "Library/CloudStorage/GoogleDrive-*/My Drive")))
    if not roots and sys.platform != "darwin":
        desktop = Path.home() / "Desktop"
        return desktop if desktop.is_dir() else Path.home()
    if not roots:
        sys.exit("Google Drive for desktop isn't running or signed in, so there is "
                 "no Drive folder to save to.\nOpen Google Drive from Applications, "
                 "sign in, then run this again (or pass --out <folder>).")
    return Path(roots[0]) / DRIVE_FOLDER_NAME


def printed_page_finder(doc):
    """Return a function mapping a page number as printed in the book to its
    position in the file (0-based). A title page, contents and foreword push
    the two apart. Uses the PDF's own page labels when it has them, otherwise
    the number printed in each page's top or bottom margin."""
    if doc.get_page_labels():
        labels = {}
        for i in range(doc.page_count):
            labels.setdefault(doc[i].get_label().strip(), i)
        return lambda n: labels.get(str(n))

    seen = {}                                     # file index -> numbers in its margins
    for i, page in enumerate(doc):
        h = page.rect.height
        nums = {int(w[4]) for w in page.get_text("words")
                if (w[3] < h * 0.12 or w[1] > h * 0.88) and re.fullmatch(r"\d{1,4}", w[4])}
        if nums:
            seen[i] = nums
    # The true numbering shows up as one offset shared by a long run of pages.
    support = Counter(n - (i + 1) for i, nums in seen.items() for n in nums)
    good = {off: c for off, c in support.items() if c >= max(3, 0.05 * doc.page_count)}
    if not good:
        return lambda n: n - 1                    # no printed numbers: use file order
    main = max(good, key=good.get)

    def locate(n):
        hits = [i for i, nums in seen.items() if n in nums and (n - (i + 1)) in good]
        if hits:
            return max(hits, key=lambda i: good[n - (i + 1)])
        return n - 1 - main                       # that page carries no number
    return locate


def fetch_pdf(url: str, folder: Path) -> Path:
    """Download a PDF from a web link (curl uses the Mac's own certificates)."""
    from urllib.parse import unquote, urlparse
    name = unquote(Path(urlparse(url).path).name) or "document.pdf"
    name = re.sub(r'[\\/:*?"<>|]+', " ", name).strip() or "document.pdf"
    if Path(name).suffix.lower() not in WORD_TYPES | TEXT_TYPES | {".pdf"}:
        name += ".pdf"
    dest = folder / name
    print("Downloading the document ...", file=sys.stderr)
    try:
        r = subprocess.run(["curl", "-fsSL", "--max-time", "300", "-A", "Mozilla/5.0",
                            "-o", str(dest), url], capture_output=True, text=True, **NO_WINDOW)
        ok, why = r.returncode == 0, r.stderr.strip()
    except FileNotFoundError:                    # no curl: use Python's own downloader
        import urllib.request
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as f:
                shutil.copyfileobj(resp, f)
            ok, why = True, ""
        except Exception as e:                   # noqa: BLE001
            ok, why = False, str(e)
    if not ok or not dest.is_file():
        sys.exit(f"Couldn't download that link. {why}")
    if dest.suffix.lower() == ".pdf":
        with open(dest, "rb") as f:
            if b"%PDF" not in f.read(1024):
                sys.exit("That link didn't lead to a PDF (it may be a web page about one).")
    return dest


def main():
    ap = argparse.ArgumentParser(
        prog="hearken", description="Hearken: turn a PDF into an MP3 you can listen to.")
    ap.add_argument("pdf", help="what to read aloud: a PDF or Word document, or a web link to one")
    ap.add_argument("page_range", nargs="?", metavar="pages",
                    help="optional pages, e.g. 3-5 (same as --pages)")
    ap.add_argument("--out", type=Path, help="save the MP3 in this folder instead of Google Drive")
    ap.add_argument("--voice", default="woman",
                    help="woman, man, or any Kokoro voice name (default: woman)")
    ap.add_argument("--no-chime", action="store_true", help="leave off the bell at the end")
    ap.add_argument("--speed", type=float, default=1.0, help="speaking speed, e.g. 1.2 (default: 1.0)")
    ap.add_argument("--pages", help="only these pages, as numbered on the page itself, e.g. 3-5 or 1-4,9")
    ap.add_argument("--file-pages", action="store_true",
                    help="count pages from the start of the file, not as printed on the page")
    ap.add_argument("--engine", choices=["full", "lean"], default=default_engine(),
                    help="voice software: full (PyTorch) or lean (small ONNX player)")
    ap.add_argument("--keep-references", action="store_true", help="also read the reference list")
    ap.add_argument("--text", action="store_true", help="just print the cleaned text; make no audio")
    args = ap.parse_args()
    args.voice = VOICES.get(args.voice.lower(), args.voice)

    download_dir = None
    if re.match(r"https?://", args.pdf, re.I):
        download_dir = tempfile.TemporaryDirectory()
        pdf = fetch_pdf(args.pdf, Path(download_dir.name))
    else:
        pdf = Path(args.pdf).expanduser()
        if not pdf.is_file():
            sys.exit(f"Can't find {pdf}")

    kind = pdf.suffix.lower()
    is_pdf = kind not in WORD_TYPES | TEXT_TYPES
    pages, page_label = None, ""
    wanted = args.pages or args.page_range
    if wanted and not is_pdf:
        print("  Word and text documents have no fixed page numbers; reading all of it.",
              file=sys.stderr)
        wanted = None
    if wanted:
        spec = re.sub(r"(?i)\b(pages?|pp?\.?)\s*", "", wanted)
        spec = re.sub(r"(?i)\s*(to|through|thru|–|—)\s*", "-", spec).replace(" ", "")
        if not re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", spec):
            sys.exit("Pages should look like 3-5, or 1-4,9")
        import pymupdf
        book = pymupdf.open(pdf)
        total = book.page_count
        locate = (lambda n: n - 1) if args.file_pages else printed_page_finder(book)
        pages = []
        for part in spec.split(","):
            a, _, b = part.partition("-")
            a, b = int(a), int(b or a)
            if b < a:
                sys.exit(f"Page range {part} doesn't make sense.")
            first, last = locate(a), locate(b)
            if first is None or first < 0 or first >= total:
                sys.exit(f"Can't find page {a} in this PDF ({total} pages in the file).")
            last = total - 1 if last is None else min(last, total - 1)
            pages.extend(range(first, last + 1))
            if first != a - 1:
                print(f"  Printed pages {part} are pages {first + 1}-{last + 1} of the PDF file.",
                      file=sys.stderr)
        pages = sorted(set(pages))
        page_label = " p" + spec

    print(f"Reading {pdf.name} ...", file=sys.stderr)
    if is_pdf:
        title, paras, reprint = extract(pdf, keep_references=args.keep_references, pages=pages)
    else:
        title, paras, reprint = extract_document(pdf)
    words = sum(len(t.split()) for _, t in paras)
    if words < 20:
        if not is_pdf:
            sys.exit("Found almost no text in this document.")
        if pages is not None:
            sys.exit("Found almost nothing to read on those pages. They may be tables, "
                     "charts or pictures, which are skipped.")
        sys.exit("Found almost no text in this PDF. It is probably a scan (pictures of "
                 "pages); it needs OCR before it can be read aloud.")

    name = re.sub(r'[\\/:*?"<>|]+', " ", pdf.stem).strip() or "listen"
    title = player_title(title, name, page_label, reprint)
    if args.text:
        print(f"  Title in the audio player: {title}", file=sys.stderr)
        for kind, text in paras:
            print(("\n# " + text if kind == "heading" else text) + "\n")
        return

    out_dir = (args.out.expanduser() if args.out else drive_folder())
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"{name}{page_label}.mp3"

    print(f"  \"{title}\": {words:,} words, roughly {words / 165 / args.speed:.0f} "
          f"minutes of audio", file=sys.stderr)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_mp3 = Path(tmp) / "out.mp3"
        t0 = time.time()
        seconds = synthesize(paras, tmp_mp3, title, args.voice, args.speed, args.engine,
                             chime=not args.no_chime)
        existed = final.exists()
        shutil.copyfile(tmp_mp3, final)          # only a finished file reaches Drive
    size = final.stat().st_size / 1e6
    print(f"{'Replaced' if existed else 'Saved'} {final}\n"
          f"  {seconds / 60:.1f} minutes of audio, {size:.1f} MB, "
          f"made in {(time.time() - t0) / 60:.1f} minutes.")
    if not args.out and not os.environ.get("LISTEN_DIR"):
        print(f"  On your phone: Google Drive app > Files > {DRIVE_FOLDER_NAME}.")


def run():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nStopped.")


if __name__ == "__main__":
    run()
