"""Teach the voice how to say Bible names and study words (the list is names.txt)."""
import sys
from pathlib import Path

FOLDER = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def load(path: Path = None) -> dict:
    """names.txt -> {word: sounds}. Blank lines and # comments are skipped."""
    out = {}
    try:
        lines = (path or FOLDER / "names.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.split("#")[0].strip()
        word, _, sounds = line.partition(" ")
        if word and sounds.strip():
            out[word] = sounds.strip()
    return out


def teach(lexicon) -> int:
    """Put our names into the voice's dictionary. They win over its own entries.
    Each is also added in capitals (for headings) and, when that spelling means
    nothing else, in small letters."""
    names = load()
    for word, sounds in names.items():
        lexicon.golds[word] = sounds
        lexicon.golds[word.upper()] = sounds
        low = word.lower()
        if low not in lexicon.golds and low not in lexicon.silvers:
            lexicon.golds[low] = sounds
    return len(names)


def calm_capitals(text: str, lexicon) -> str:
    """A name in a heading set in capitals (DAVID AND GOLIATH) would be spelled
    out letter by letter, because the voice only knows it as "David". Hand it
    over in that form instead."""
    import re

    def fix(m):
        word = m.group(0)
        if word in lexicon.golds or word.lower() in lexicon.golds or word.lower() in lexicon.silvers:
            return word
        title = word.capitalize()
        return title if title in lexicon.golds or title in lexicon.silvers else word
    def short(m):                       # MY, OF, IN inside a line of capitals
        low = m.group(0).lower()
        return low if low in lexicon.golds or low in lexicon.silvers else m.group(0)

    def run(m):
        return re.sub(r"\b[A-Z]{2,3}\b", short, m.group(0))
    text = re.sub(r"(?:\b[A-Z][A-Z']*\b[ ,;:—-]*){3,}", run, text)
    return re.sub(r"\b[A-Z]{4,}\b", fix, text)
