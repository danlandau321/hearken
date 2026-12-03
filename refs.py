"""Spell out Bible-study references the way they should be spoken.

  Heb 10:35-38 KJV  ->  Hebrews ten, thirty-five through thirty-eight, King James Version
  Z. '01-118        ->  Zion's Watch Tower, nineteen oh one, page one eighteen
  R2792:3           ->  Reprint twenty-seven ninety-two, paragraph three
  A124              ->  Volume one, page one twenty-four
  Q742:2            ->  Question Book, page seven forty-two, paragraph two
  G5281             ->  Strong's Greek fifty-two eighty-one
"""
import re

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def cardinal(n: int) -> str:
    """35 -> thirty-five, 119 -> one hundred nineteen."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" " + cardinal(n % 100) if n % 100 else "")
    return cardinal(n // 1000) + " thousand" + (" " + cardinal(n % 1000) if n % 1000 else "")


def paired(n: int) -> str:
    """Read like a year or house number: 2792 -> twenty-seven ninety-two,
    187 -> one eighty-seven, 1901 -> nineteen oh one, 5000 -> five thousand."""
    if n < 100:
        return cardinal(n)
    head, tail = divmod(n, 100)
    if tail == 0:
        return cardinal(n) if head % 10 == 0 else cardinal(head) + " hundred"
    return cardinal(head) + " " + ("oh " + ONES[tail] if tail < 10 else cardinal(tail))


# Full name -> abbreviations seen in print (matched with or without a period).
BOOKS = {
    "Genesis": "Gen Ge Gn", "Exodus": "Exod Exo Ex", "Leviticus": "Lev Le Lv",
    "Numbers": "Num Nu Nm", "Deuteronomy": "Deut Deu De Dt", "Joshua": "Josh Jos",
    "Judges": "Judg Jdg", "Ruth": "Ru", "Samuel": "Sam Sa", "Kings": "Kgs Ki",
    "Chronicles": "Chron Chr Ch", "Ezra": "Ezr", "Nehemiah": "Neh Ne", "Esther": "Esth Est",
    "Job": "", "Psalm": "Psalms Psa Ps Pss", "Proverbs": "Prov Pro Pr",
    "Ecclesiastes": "Eccles Eccl Ecc Ec", "Song of Solomon": "Song Cant Canticles",
    "Isaiah": "Isa", "Jeremiah": "Jer", "Lamentations": "Lam", "Ezekiel": "Ezek Eze Ez",
    "Daniel": "Dan Da", "Hosea": "Hos", "Joel": "", "Amos": "", "Obadiah": "Obad Oba",
    "Jonah": "Jon", "Micah": "Mic", "Nahum": "Nah", "Habakkuk": "Hab", "Zephaniah": "Zeph Zep",
    "Haggai": "Hag", "Zechariah": "Zech Zec", "Malachi": "Mal",
    "Matthew": "Matt Mat Mt", "Mark": "Mk Mr", "Luke": "Lu Lk", "John": "Jno Jn",
    "Acts": "", "Romans": "Rom Ro", "Corinthians": "Cor Co", "Galatians": "Gal Ga",
    "Ephesians": "Eph", "Philippians": "Phil Php", "Colossians": "Col",
    "Thessalonians": "Thess Thes Th", "Timothy": "Tim Ti", "Titus": "Tit",
    "Philemon": "Philem Phm", "Hebrews": "Heb", "James": "Jas", "Peter": "Pet Pe",
    "Jude": "", "Revelation": "Rev Re",
}
NUMBERED = {"Samuel", "Kings", "Chronicles", "Corinthians", "Thessalonians", "Timothy",
            "Peter", "John"}
ORDINAL = {"1": "First", "2": "Second", "3": "Third", "I": "First", "II": "Second",
           "III": "Third"}
VERSIONS = {
    "KJV": "King James Version", "NKJV": "New King James Version",
    "RSV": "Revised Standard Version", "NRSV": "New Revised Standard Version",
    "ASV": "American Standard Version", "RV": "Revised Version",
    "NIV": "New International Version", "ESV": "English Standard Version",
    "NASB": "New American Standard Bible", "NAS": "New American Standard Bible",
    "YLT": "Young's Literal Translation", "NLT": "New Living Translation",
}

_lookup = {}
for full, abbrs in BOOKS.items():
    for form in [full] + abbrs.split():
        _lookup[form.lower()] = full
_forms = sorted(_lookup, key=len, reverse=True)
_book_alt = "|".join(f"{f.title()}|{f.upper()}" for f in _forms)

END = "\x00"   # marks the end of a spoken reference; turned into a pause below

SCRIPTURE_RE = re.compile(
    r"(?<![A-Za-z])(?:(?P<num>[123]|III|II|I)\s?)?(?P<book>" + _book_alt + r")\.?\s?"
    r"(?P<ch>\d{1,3}):(?P<v>\d{1,3})"
    r"(?P<rest>(?:\s?[-–]\s?\d{1,3}(?::\d{1,3})?|,\s?\d{1,3}(?![\d:]))*)"
    r"(?:,?\s(?P<ver>" + "|".join(VERSIONS) + r")\b)?")
ZWT_RE = re.compile(r"\bZ\.?\s?['’‘](?P<yy>\d{2})\s?[-–]\s?(?P<page>\d{1,3})\b")
# Symbols from the Bible Student "Explanation of Format" legend.
VOLUMES = {"A": "one", "B": "two", "C": "three", "D": "four", "E": "five", "F": "six"}
WORKS = {
    "R": "Reprint", "Q": "Question Book", "T": "Tabernacle Shadows",
    "CR": "Convention Report", "HG": "Harvest Gleanings", "NS": "Newspaper Sermons",
    "OV": "Overland Monthly", "PD": "Photo Drama", "PT": "What Pastor Russell Taught",
    "SM": "Sermon Book",
}
SECTION_WORKS = {"CR", "HG", "NS"}     # ":3" is a section of the page, not a paragraph
ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50}
CITE_RE = re.compile(
    r"(?<![A-Za-z0-9'’])(?:(?P<sym>CR|HG|NS|OV|PD|PT|SM|[A-FQT])|(?P<r>R)\.?\s?)(?P<n>\d{1,4})"
    r"(?::(?P<a>\d|T))?"
    r"(?:\s?[-–]\s?(?P<n2>\d{1,4})(?::(?P<a2>\d|T))?)?"
    r"(?:/(?P<alt>\d{1,4}))?(?![\d:A-Za-z])\*?")
FOREWORD_RE = re.compile(r"(?<![A-Za-z0-9])(?P<sym>[A-F]):\s?(?P<rom>[ivxIVX]{1,5})\b")
STRONGS_RE = re.compile(r"\b(?P<lang>[GH])(?P<n>\d{3,4})\b")


_REST = r"(?P<rest>(?:\s?[-–]\s?\d{1,3}(?::\d{1,3})?|,\s?\d{1,3}(?![\d:]))*)"
CONTINUED_RE = re.compile(END + r"(?P<sep>[;,])\s?(?P<ch>\d{1,3}):(?P<v>\d{1,3})" + _REST)
BARE_RE = re.compile(r"\((?P<ch>\d{1,3}):(?P<v>\d{1,3})" + _REST + r"\)")


def _verses(m):
    out = f"{cardinal(int(m.group('ch')))}, {cardinal(int(m.group('v')))}"
    for sep, a, b in re.findall(r"([-–,])\s?(\d{1,3})(?::(\d{1,3}))?", m.group("rest") or ""):
        if sep == ",":
            out += " and " + cardinal(int(a))
        elif b:
            out += f" through chapter {cardinal(int(a))}, verse {cardinal(int(b))}"
        else:
            out += " through " + cardinal(int(a))
    return out


def _scripture(m):
    full = _lookup[m.group("book").lower()]
    num = m.group("num")
    if num and full not in NUMBERED:
        return m.group(0)                       # "2 Mark" is not a reference
    name = (ORDINAL[num] + " " if num else "") + full
    out = f"{name} {cardinal(int(m.group('ch')))}, {cardinal(int(m.group('v')))}"
    for sep, a, b in re.findall(r"([-–,])\s?(\d{1,3})(?::(\d{1,3}))?", m.group("rest") or ""):
        if sep == ",":
            out += " and " + cardinal(int(a))
        elif b:                                  # range into another chapter
            out += f" through chapter {cardinal(int(a))}, verse {cardinal(int(b))}"
        else:
            out += " through " + cardinal(int(a))
    if m.group("ver"):
        out += ", " + VERSIONS[m.group("ver")]
    return out + END


def _zwt(m):
    yy = int(m.group("yy"))
    year = (1800 if yy >= 79 else 1900) + yy     # the Watch Tower began in 1879
    return f"Zion's Watch Tower, {paired(year)}, page {paired(int(m.group('page')))}" + END


def _area(sym, a):
    if a == "T":
        return ", top of page"
    kind = "section" if sym in SECTION_WORKS else "paragraph"
    return f", {kind} {cardinal(int(a))}"


def _cite(m):
    n, a, n2, a2, alt = (m.group(k) for k in ("n", "a", "n2", "a2", "alt"))
    sym = m.group("sym") or "R"
    if sym in VOLUMES:
        out = f"Volume {VOLUMES[sym]}, page {paired(int(n))}"
    elif sym == "R":
        out = "Reprint " + paired(int(n))
    else:
        out = f"{WORKS[sym]}, page {paired(int(n))}"
    if a:
        out += _area(sym, a)
    if n2:
        if a and not a2 and len(n2) == 1:        # "R2792:3-5": sections three to five
            out += " to " + cardinal(int(n2))
        else:
            out += " to " + paired(int(n2)) + (_area(sym, a2) if a2 else "")
    if alt:                                      # Photo Drama: old / new edition pages
        out += f", or page {paired(int(alt))} in the new edition"
    return out + END


def _foreword(m):
    total, prev = 0, 0
    for ch in reversed(m.group("rom").lower()):
        v = ROMAN[ch]
        total += -v if v < prev else v
        prev = max(prev, v)
    return f"Volume {VOLUMES[m.group('sym')]}, foreword page {cardinal(total)}" + END


def _strongs(m):
    lang = "Greek" if m.group("lang") == "G" else "Hebrew"
    return f"Strong's {lang} {paired(int(m.group('n')))}" + END


def speak_references(text: str) -> str:
    # "Heb 10:35-38 ... (36) For ye have ... (37) For yet ...": the passage is
    # already announced, so the verse numbers inside it are dropped.
    cited = set()
    for m in SCRIPTURE_RE.finditer(text):
        first = int(m.group("v"))
        for sep, a, b in re.findall(r"([-–,])\s?(\d{1,3})(?::(\d{1,3}))?", m.group("rest") or ""):
            if sep != "," and not b and first < int(a) <= first + 60:
                cited.update(range(first, int(a) + 1))
    if cited:
        text = re.sub(r"\s*\((\d{1,3})\)(?=\s)",
                      lambda m: "" if int(m.group(1)) in cited else m.group(0), text)
    text = ZWT_RE.sub(_zwt, text)
    text = FOREWORD_RE.sub(_foreword, text)
    text = CITE_RE.sub(_cite, text)
    text = STRONGS_RE.sub(_strongs, text)
    text = SCRIPTURE_RE.sub(_scripture, text)
    # "Rom. 2:4; 9:22" -- further chapter:verse pairs in the same book
    while True:
        new = CONTINUED_RE.sub(lambda m: f"{m.group('sep')} {_verses(m)}" + END, text)
        if new == text:
            break
        text = new
    # "Titus (2:2)" -- a bare chapter:verse in brackets
    text = BARE_RE.sub(lambda m: f"(chapter {cardinal(int(m.group('ch')))}, verse "
                       + _verses(m).split(", ", 1)[1] + ")", text)
    # A reference that runs straight into the next words needs a pause after it.
    text = re.sub(END + r"\.?(?=\s*[“\"‘])", ".", text)
    text = re.sub(END + r"(?=\s+[A-Z])", ",", text)
    return text.replace(END, "")
