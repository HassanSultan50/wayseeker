#!/usr/bin/env python3
"""Text as people write it, in any language: names, folder names, LaTeX source and PDF text made comparable.

    python scripts/lib/text_tools.py company "<company>"     (its folder name everywhere: small letters and hyphens, without Ltd, Oy or GmbH)
    python scripts/lib/text_tools.py slug "<role>"           (the folder name of a role)
    python scripts/lib/text_tools.py pdf <file.pdf>          (the text of a PDF, as a machine reads it)

The same name reaches the scripts in three spellings: Markdown and JSON hold the letter itself (a with two dots), a
LaTeX file may hold a command for it (\\"a), and a PDF may hold the letter and its dots apart. nfc(), tex_to_text() and
pdf_text() bring all three to one spelling; fold() goes further and forgets accents, capitals and punctuation, so two
spellings of one name compare as equal.
"""
from __future__ import annotations

import hashlib
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PipelineError, locate, run  # noqa: E402

# Letters that do not fall apart into a base letter and an accent.
PLAIN = {"ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D",
         "þ": "th", "Þ": "Th", "ł": "l", "Ł": "L", "ı": "i", "ŋ": "n", "Ŋ": "N", "ħ": "h", "Ħ": "H", "’": "'", "‘": "'"}
_PLAIN = str.maketrans(PLAIN)
# Forms of companies at the end of a name; "Example Oy", "Example Ltd" and "Example" are one employer.
_LEGAL = re.compile(r"(?: (?:oyj?|ab(?: publ)?|asa?|a s|aps|gmbh(?:(?: and)? co(?: kg(?:aa)?)?)?|mbh|ag|kgaa|kg|se|sa|s a|sas|s a s|sarl|s a r l|srl|s r l|"
                    r"spa|s p a|bv|b v|nv|n v|ltd|limited|llc|l l c|inc|incorporated|corp|corporation|co|company|plc|pty|lda|ltda|"
                    r"sp z o o|kft|zrt|sro|s r o|doo|d o o|ou|uab|sia|pte|pvt|private|kk|k k|group|holding))+$")
_LEGAL_ONLY = re.compile(_LEGAL.pattern.replace("|co|company|", "|").replace("|group|holding", ""))   # "Nordic Group" keeps its word in a folder name
_AND = re.compile(r"(?<=\w) (?:and|und|och|et|ja)(?= \w)")
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(1, 10)), *(f"lpt{n}" for n in range(1, 10))}


def nfc(text) -> str:
    return unicodedata.normalize("NFC", str(text or ""))


def plain(text) -> str:
    """The text without accents; letters of other alphabets stay."""
    s = unicodedata.normalize("NFKD", join_accents(str(text or ""))).translate(_PLAIN)
    return unicodedata.normalize("NFC", "".join(c for c in s if not unicodedata.combining(c)))


def fold(text) -> str:
    """For comparing names: no accents, no capitals, one space where anything but letters and digits stood."""
    s = plain(text).casefold().translate(_PLAIN)
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())


def company_key(name) -> str:
    """One key for the spellings of an employer: Müller & Söhne GmbH, Mueller und Soehne and the folder muller-and-sohne are one."""
    s = fold(name)
    return re.sub(r"([aou])e", r"\1", _AND.sub("", _LEGAL.sub("", s) or s).replace(" ", ""))


def same_company(a, b) -> bool:
    return bool(company_key(a)) and company_key(a) == company_key(b)


def slug(name) -> str:
    """A folder name every system accepts: small ASCII letters, digits and hyphens."""
    s = str(name or "").replace("&", " and ")
    s = re.sub(r"(?i)\bc\+\+", "cpp", s)
    s = re.sub(r"(?i)\b([cf])#", r"\1sharp", s)
    s = plain(s).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[.']", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60].strip("-")
    if not s and str(name or "").strip():  # a name in another alphabet has no ASCII letters: a short stable code instead
        s = "name-" + hashlib.sha256(nfc(name).strip().encode("utf-8")).hexdigest()[:8]
    return f"{s}-1" if s in _RESERVED else s


def company_slug(name) -> str:
    """The folder name of an employer: "Example Hoiva Oy" and "Example Hoiva" get the same one."""
    words = fold(str(name or "").replace("&", " and "))
    return slug(_LEGAL_ONLY.sub("", words) or words)


def file_words(name) -> str:
    """A name for the visible part of a file name, capitals kept: "Senior Accountant (m/f/d)" becomes Senior-Accountant."""
    s = re.sub(r"\([^()]*\)", " ", str(name or "")).replace("&", " and ")
    s = re.sub(r"(?i)\bc\+\+", "Cpp", s)
    s = re.sub(r"(?i)\b([cf])#", r"\1Sharp", s)
    s = plain(s).encode("ascii", "ignore").decode("ascii").replace("'", "")
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")[:60].strip("-")


# --- accents that arrive in pieces --------------------------------------------------------------

_SPLIT = {"`": "\u0300", "´": "\u0301", "ˆ": "\u0302", "˜": "\u0303", "¯": "\u0304", "˘": "\u0306", "˙": "\u0307", "¨": "\u0308", "˚": "\u030a",
          "˝": "\u030b", "ˇ": "\u030c", "¸": "\u0327", "˛": "\u0328"}
_CARRIERS = {"¸": "cst", "˛": "aeiu"}   # these two hang below a letter
_SIGN = re.compile("[" + "".join(_SPLIT) + "]")
_L = r"[^\W\d_]"
_BESIDE = re.compile(f"(?<={_L})[´ˆ˜¯˘˙¨˚˝ˇ¸˛]|[´ˆ˜¯˘˙¨˚˝ˇ¸˛](?={_L})")
# Bachelor´s and don´t, O´Brien and dell´Università, the customers´ data
_APOSTROPHE = re.compile(rf"(?<={_L})´(?=(?i:s|t|d|m|ll|re|ve)\b|[A-ZÀ-ÖØ-Þ][a-zß-ÿ])|(?<=[sS])´(?!{_L})")


def _whole(letter: str, sign: str):
    """The letter with this accent on it when a European alphabet has it: ä or ć, but no ẗ and no ḿ. Else None."""
    c = unicodedata.normalize("NFC", ("i" if letter == "ı" else letter) + _SPLIT[sign]) if letter.isalpha() else ""
    return c if len(c) == 1 and ord(c) < 0x180 else None


def _whole_already(text: str) -> bool:
    """Whether this text has no split accents: then a ´ in it is typed for an apostrophe. So it is when no other sign
    stands beside a letter, and the letters with accents are whole or every ´ stands where only an apostrophe can."""
    signs = _BESIDE.findall(text)
    if any(s != "´" for s in signs):
        return False
    return any(c > "\x7f" and len(unicodedata.normalize("NFD", c)) > 1 for c in set(text)) or len(_APOSTROPHE.findall(text)) >= len(signs)


def join_accents(text: str) -> str:
    """Letters whose accent stands beside them in a PDF become one letter again: H¨am¨al¨ainen is Hämäläinen. The old fonts
    of LaTeX put the accent before its letter, other programs behind it, and a text does it in one way only, so the places
    where one side alone can carry the accent decide the others. A cedilla belongs to the c, s or t beside it."""
    at = [m.start() for m in _SIGN.finditer(text) if text[m.start() - 1:m.start()] != "/"]   # /˜anna is an address
    if not at or _whole_already(text):
        return text
    sides = {i: ((i + 1, _whole(text[i + 1:i + 2], text[i])), (i - 1, _whole(text[i - 1:i], text[i]))) for i in at}
    above = [i for i in at if text[i] not in _CARRIERS and text[i] != "`"]
    behind = sum(bool(sides[i][1][1]) - bool(sides[i][0][1]) for i in above) > 0
    out, used = list(text), set()
    for i in at:
        after, before = sides[i]
        gap = text[i + 1:i + 2] in (" ", "\n") and text[i + 2:i + 3].isalpha()
        if text[i] in _CARRIERS:
            tries = sorted((before, after), key=lambda side: text[side[0]:side[0] + 1].lower() not in _CARRIERS[text[i]])
        elif text[i] == "`":   # a grave accent only before a vowel, a single quotation mark otherwise
            tries = [after] if text[i + 1:i + 2].lower() in tuple("aeiouı") else []
        elif behind:
            tries = [before, after]
        else:   # in a large heading the line may break between an accent and its capital letter
            tries = [after, (i + 2, _whole(text[i + 2], text[i]) if gap else None), before]
        k, letter = next(((k, letter) for k, letter in tries if letter and k not in used), (None, None))
        if letter:
            out[k], out[i] = letter, ""
            used.add(k)
            if gap and (k > i or text[i] in _CARRIERS and letter.isupper()):   # C¸ elik: a capital with a cedilla leaves a gap
                out[i + 1] = ""
    return "".join(out)


# --- LaTeX ----------------------------------------------------------------------------------------

_TEX_ACCENT = {"`": "\u0300", "'": "\u0301", "^": "\u0302", "~": "\u0303", "=": "\u0304", "u": "\u0306", ".": "\u0307", '"': "\u0308",
               "r": "\u030a", "H": "\u030b", "v": "\u030c", "d": "\u0323", "c": "\u0327", "k": "\u0328", "b": "\u0331"}
_LETTER = r"(\\[ij](?![A-Za-z])[ \t]*|[^\W\d_])"   # LaTeX takes the space after \i away
_TEX_MARK = re.compile(r"\\([`'^~=.\"])\s*(?:\{\s*" + _LETTER + r"\s*\}|" + _LETTER + r")")
_TEX_WORD_MARK = re.compile(r"\\([uvHcdbkr])(?:\s*\{\s*" + _LETTER + r"\s*\}|\s+" + _LETTER + r")")
_TEX_LETTER = {"ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "aa": "å", "AA": "Å", "i": "i",
               "j": "j", "dh": "ð", "DH": "Ð", "th": "þ", "TH": "Þ", "dj": "đ", "DJ": "Đ", "ng": "ŋ", "NG": "Ŋ", "textendash": "–",
               "textemdash": "—", "textbullet": "•", "textperiodcentered": "·", "ldots": "...", "dots": "...", "texteuro": "€", "euro": "€",
               "pounds": "£", "textdegree": "°", "textquoteright": "'", "textquoteleft": "'", "textasciitilde": "~", "textbackslash": "\\",
               "LaTeX": "LaTeX", "TeX": "TeX", "textbar": "|", "slash": "/"}
_TEX_NAMED = re.compile(r"\\(" + "|".join(sorted(_TEX_LETTER, key=len, reverse=True)) + r")(?![A-Za-z])(?:\{\}|[ \t]*)")


def tex_letters(tex: str) -> str:
    """LaTeX source with its accent commands turned into the letters themselves; everything else stays."""
    def mark(m):
        letter = (m.group(2) or m.group(3)).strip().lstrip("\\")
        return unicodedata.normalize("NFC", letter + _TEX_ACCENT[m.group(1)])
    tex = _TEX_WORD_MARK.sub(mark, _TEX_MARK.sub(mark, tex))
    tex = re.sub(r"\{([^\W\d_])\}", r"\1", tex)  # {\"a} and {ä} inside a word
    return nfc(tex)


def tex_body(tex: str) -> str:
    """The document between \\begin{document} and \\end{document}, without comments."""
    tex = re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", tex)
    m = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|\Z)", tex, re.S)
    return m.group(1) if m else tex


def tex_to_text(tex: str) -> str:
    """What a reader sees of a LaTeX file, roughly: for word checks, not for layout."""
    t = tex_letters(tex_body(tex))
    t = re.sub(r"\\href\s*\{[^{}]*\}", " ", t)
    t = re.sub(r"\\(?:vspace|hspace|setlength|fontsize|color|textcolor|begin|end|includegraphics|input|label|ref|pagestyle|thispagestyle)"
               r"\*?\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}(?:\s*\{-?[\d.]+\s*(?:pt|em|ex|cm|mm|in)?\})?", " ", t)
    t = re.sub(r"\\\\(?:\[[^\]]*\])?", "\n", t)
    t = _TEX_NAMED.sub(lambda m: _TEX_LETTER[m.group(1)], t)
    t = re.sub(r"\\([&%$#_{}])", r"\1", t)
    t = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", " ", t)
    t = t.replace("---", "—").replace("--", "–").replace("``", '"').replace("''", '"').replace("~", " ")
    t = re.sub(r"(?<!\\)[{}$]", " ", t)
    return re.sub(r"[ \t]+", " ", re.sub(r"\\[,;:! ]", " ", t))


def tex_arguments(tex: str, command: str) -> list:
    """The arguments of every use of a command, for example of \\resumeSubheading{a}{b}{c}{d}; braces inside count."""
    out = []
    for m in re.finditer(r"\\" + re.escape(command) + r"(?![A-Za-z])", tex):
        i, args = m.end(), []
        while True:
            while i < len(tex) and tex[i] in " \t\r\n":
                i += 1
            if i >= len(tex) or tex[i] != "{":
                break
            depth, start = 0, i
            while i < len(tex):
                if tex[i] == "\\":
                    i += 2
                    continue
                depth += {"{": 1, "}": -1}.get(tex[i], 0)
                i += 1
                if depth == 0:
                    break
            args.append(tex[start + 1:i - 1])
        out.append(args)
    return out


# --- PDF --------------------------------------------------------------------------------------------

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st", "\u00ad": "", "\u00a0": " ", "\u200b": ""}


def open_pdf(path):
    """The PDF opened with pymupdf, or a plain message when the package or the file is not usable."""
    try:
        import pymupdf
    except ImportError as e:
        raise PipelineError("the Python package pymupdf is missing, so the PDF cannot be read. Install it with: "
                            "python -m pip install pymupdf") from e
    try:
        return pymupdf.open(str(path))
    except Exception as e:  # noqa: BLE001  pymupdf raises its own classes
        raise PipelineError(f"{path} cannot be opened as a PDF ({e}); build it again with python scripts/build_pdf.py") from e


def pdf_pages(path) -> int:
    with open_pdf(path) as doc:
        return doc.page_count


def pdf_raw_text(path) -> str:
    """The text exactly as a machine reads it from the PDF."""
    with open_pdf(path) as doc:
        return "\n".join(page.get_text("text", sort=False) for page in doc)


def pdf_text(path) -> str:
    """The text of a PDF with whole letters: no ligatures, no split accents."""
    return clean_pdf_text(pdf_raw_text(path))


def clean_pdf_text(raw: str) -> str:
    for a, b in _LIGATURES.items():
        raw = raw.replace(a, b)
    return nfc(join_accents(raw))


def main(argv) -> int:
    if len(argv) == 2 and argv[0] in ("slug", "company"):
        print((slug if argv[0] == "slug" else company_slug)(argv[1]))
        return 0
    if len(argv) == 2 and argv[0] == "pdf":
        file = locate(argv[1])
        if not file.is_file():
            raise PipelineError(f"{argv[1]} does not exist")
        print(f"{pdf_pages(file)} page(s)\n\n{pdf_text(file)}")
        return 0
    print(__doc__)
    return 0 if argv and argv[0] in ("-h", "--help") else 2


if __name__ == "__main__":
    run(main)
