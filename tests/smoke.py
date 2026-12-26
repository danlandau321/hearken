"""End-to-end check used by the automatic builds.

  python tests/smoke.py                      test the source code
  python tests/smoke.py path/to/Hearken.exe  test a packaged app

Makes a two-column PDF and a Word file, checks the cleaned text, then makes
a short MP3 with the lean voice."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = [sys.argv[1], "--cli"] if len(sys.argv) > 1 else [sys.executable, str(ROOT / "listen.py")]

LEFT = ("Because thou hast kept the word of My patience, I also will keep thee from the hour "
        "of temptation. This is the special reward of those who are running the race with "
        "patient endurance in the present time. See Z. '01-118 R2792:3 for more on this sub-\n"
        "ject of patience.")
RIGHT = ("Heb 10:35-38 KJV says we have need of patience. (36) The second column must be read "
         "after the first one--never line by line across the page. Compare A124 and G5281.")


def run(*args):
    r = subprocess.run(ENGINE + list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        sys.exit(f"FAILED {args}\n--- stdout\n{r.stdout[-3000:]}\n--- stderr\n{r.stderr[-3000:]}")
    return r.stdout


def expect(text, *phrases):
    flat = " ".join(text.split())
    for p in phrases:
        if p not in flat:
            sys.exit(f"MISSING: {p!r}\n--- got\n{text}")


def check_windows_picker():
    """Windows only: the "choose files" window really opens, and hands back odd file names intact."""
    import ctypes
    import os
    import time
    sys.path.insert(0, str(ROOT / "shared"))
    import hearken_window as hw
    name = "C:\\Études bibliques\\Zion's Watch Tower.pdf"
    os.environ["HEARKEN_PICKER_TEST"] = name
    got = hw.windows_picker()
    del os.environ["HEARKEN_PICKER_TEST"]
    assert got == [name], f"file chooser handed back {got!r}"
    p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command", hw.PICKER])
    seen = False
    for _ in range(60):
        time.sleep(0.5)
        if ctypes.windll.user32.FindWindowW(None, "Choose documents for Hearken"):
            seen = True
            break
        if p.poll() is not None:
            break
    p.kill()
    assert seen, "the file chooser window never appeared"
    print("File chooser: ok")


def check_whats_new():
    """The download page carries a "What is new" sentence the update notice can show."""
    sys.path.insert(0, str(ROOT / "shared"))
    try:
        import hearken_window as hw
    except ImportError:
        return print("Update notice: skipped (no window library here)")
    news = hw.whats_new((ROOT / "DOWNLOAD.md").read_text(encoding="utf-8"))
    assert news, 'DOWNLOAD.md needs a short first sentence after "What is new:"'
    print(f"Update notice: ok (A newer Hearken is ready: {news}.)")


def main():
    import docx
    import pymupdf
    tmp = Path(tempfile.mkdtemp())

    pdf = tmp / "two column.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(72, 60, 540, 90), "A Study in Patience", fontsize=18, align=1)
    page.insert_textbox(pymupdf.Rect(60, 110, 295, 500), LEFT, fontsize=11, align=3)
    page.insert_textbox(pymupdf.Rect(317, 110, 552, 500), RIGHT, fontsize=11, align=3)
    page.insert_textbox(pymupdf.Rect(280, 750, 332, 770), "17", fontsize=9, align=1)
    doc.save(pdf)
    text = run(str(pdf), "--text")
    expect(text,
           "Zion's Watch Tower, nineteen oh one, page one eighteen",
           "Reprint twenty-seven ninety-two, paragraph three",
           "subject of patience",
           "Hebrews ten, thirty-five through thirty-eight, King James Version",
           "one—never line by line",
           "Volume one, page one twenty-four",
           "Strong's Greek fifty-two eighty-one")
    flat = " ".join(text.split())
    assert flat.index("subject of patience") < flat.index("Hebrews ten"), "columns out of order"
    assert "(36)" not in flat, "verse number not dropped"
    print("PDF text: ok")

    word = tmp / "study.docx"
    d = docx.Document()
    d.add_heading("The Word of My Patience", 1)
    d.add_paragraph("We have need of patience (1 Thess. 2:11; Rom. 2:4)")
    d.add_paragraph("If ever patient endurance was necessary it is necessary now. Let us "
                    "run with patience the race that is set before us, looking unto Jesus.")
    d.core_properties.title = "Word Document"    # what Word stores; never the title we want
    d.save(word)
    expect(run(str(word), "--text"), "The Word of My Patience",
           "First Thessalonians two, eleven; Romans two, four")
    print("Word text: ok")

    out = tmp / "out"
    log = run(str(word), "--out", str(out), "--engine", "lean", "--voice", "man")
    mp3 = out / "study.mp3"
    assert mp3.is_file() and mp3.stat().st_size > 20_000, f"no usable MP3\n{log}"
    print(f"Audio: ok ({mp3.stat().st_size // 1000} KB)")
    tags = mp3.read_bytes()[:4000]
    shown = any("The Word of My Patience".encode(e) in tags for e in ("utf-8", "utf-16-le"))
    stale = any("Word Document".encode(e) in tags for e in ("utf-8", "utf-16-le"))
    assert shown and not stale, "the audio player title is not the document's headline"
    print("Audio title: ok")
    if sys.platform == "win32" and len(sys.argv) == 1:
        check_windows_picker()
    if len(sys.argv) == 1:
        check_whats_new()
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
