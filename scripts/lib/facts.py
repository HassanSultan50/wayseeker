"""What the person can prove: master-cv/master-cv-v1.md and knowledge/never-claim.txt (Rules 1, 91, 94 to 99, 149).

Every claim in a CV, a letter, a form or a message is held against the master CV. Its section 13 is waiting for the
person's answer and proves nothing; a line that says "NOT TRUE, never claim" proves the opposite.
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import settings  # noqa: E402
from text_tools import company_key, fold, nfc, plain  # noqa: E402

MONTHS = {name: n for n, names in enumerate(("jan january", "feb february", "mar march", "apr april", "may", "jun june", "jul july",
                                              "aug august", "sep sept september", "oct october", "nov november", "dec december"), 1)
          for name in names.split()}
_MON = "|".join(sorted((m.capitalize() for m in MONTHS), key=len, reverse=True))
_WHEN = rf"(?:(?:{_MON})\.?\s+\d{{4}}|\d{{1,2}}[./]\d{{4}}|\d{{4}}-\d{{2}}(?!\d)|\d{{4}})"
NOW = r"(?:[Pp]resent|[Nn]ow|[Tt]oday|[Cc]urrent(?:ly)?|[Oo]ngoing)"
_RANGE = re.compile(rf"({_WHEN})\s*(?:–|—|-{{1,3}}|to|until)\s*({_WHEN}|{NOW})")
_YEAR = r"(?:19|20)\d{2}"
# Dates in figures, as many countries write them: 3/2023, 03.2023, 03-2023, 12.3.2023; 2023-03, 2023/03, 2023.03, 2023-03-12.
_FIGURES = re.compile(rf"(?<![\w.,/])(?:\d{{1,2}}[./-])?(\d{{1,2}})[./-]({_YEAR})(?!\d|[.,/]\d)|(?<![\d.,/-])({_YEAR})[-/.](\d{{2}})(?:[-/.]\d{{2}})?(?!\d|[.,/-]\d)")
_YEAR_PAIR = re.compile(rf"(?<![\d.,/-])({_YEAR})[-/–]({_YEAR}|\d{{2}})(?!\d|[.,/-]\d)")   # 2019-2023, 2022/23
NUMBER_WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                           "seventeen eighteen nineteen twenty".split())}


# --- comparing words ----------------------------------------------------------------------------

def words(text) -> list:
    """Words without accents, capitals and plural s; C++ and C# stay whole."""
    out = []
    for w in re.findall(r"[^\W_]+[+#]*", plain(text).casefold()):
        out.append(w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def phrase(text) -> str:
    return " " + " ".join(words(text)) + " "


def contains(text_phrase: str, term) -> bool:
    """True when the term stands in a text prepared with phrase(). "VAT (value added tax)" is found in either form."""
    forms = [term]
    m = re.fullmatch(r"\s*(.+?)\s*\((.+?)\)\s*", str(term))
    if m:
        forms += [m.group(1), m.group(2)]
    return any(key != "  " and key in text_phrase for key in (phrase(f) for f in forms))


def _date(m):
    """(year, month) of a date in figures; None when the figures are no month."""
    y, month = (m.group(2), m.group(1)) if m.group(2) else (m.group(3), m.group(4))
    return (int(y), int(month)) if 1 <= int(month) <= 12 else None


def _two_years(m) -> list:
    """2019-2023 and 2022/23 are two years; 2023-03 is a month, 2023/07 too."""
    first, second = m.groups()
    if len(second) == 2:
        second = first[:2] + second if int(second) > max(12, int(first[2:])) else ""
    return [first, second] if second else []


def numbers(text) -> set:
    """Every number of a text in one spelling: 1,200 and 1.200 and 1 200 are 1200; 7,5 is 7.5. Dates, addresses of the
    web, phone numbers and years are left out: years_in() and month_years() look at those."""
    t = nfc(text)
    t = re.sub(r"\S+@\S+|https?://\S+|\b[\w-]+(?:\.[\w-]+)+/\S*", " ", t)
    t = re.sub(r"\+\d[\d ()./-]{6,}\d|\b0\d[\d ()/-]{6,}\d", " ", t)
    t = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[./]\d{1,2}[./](?:\d{4}|\d{2})\b|\d{4}年\d{1,2}月(?:\d{1,2}日)?", " ", t)
    t = _FIGURES.sub(lambda m: " " if _date(m) else m.group(0), t)
    t = _YEAR_PAIR.sub(lambda m: " " if _two_years(m) else m.group(0), t)
    t = re.sub(r"\b\d{1,2}\.?\s+(?:de\s+|of\s+)?[^\W\d_]{3,}\.?,?\s+(?:de\s+)?(?:19|20)\d{2}\b", " ", t)   # 12 March 2030, 12 de março de 2030
    t = re.sub(rf"\b(?:{_MON})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?\b,?", " ", t, flags=re.I)
    t = re.sub(rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MON})\b", " ", t, flags=re.I)
    t = re.sub(r"(?<![\w.,])(?:19|20)\d{2}(?![\w]|[.,]\d)", " ", t)
    out = set()
    for m in re.finditer(r"(?<![\w.,])(?:\d{1,3}(?:[ \u00a0\u202f.,']\d{3})+(?!\d)|\d+(?:[.,]\d+)*)(?=(?:[kKmMhtx]|kg|km|cm|mm|am|pm)?(?![\w]))", t):   # not 3D, 5G or 2nd
        s = m.group(0)
        if re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f.,']\d{3})+", s):
            s = re.sub(r"\D", "", s)
        elif s.count(",") + s.count(".") == 1:
            s = s.replace(",", ".")
        out.add(s.lstrip("0") or "0")
    return out


def years_in(text) -> set:
    """Every year of a text, alone or in a date: 2019, 2019-2023, 2022/23, 3/2023, 2023-03."""
    t = re.sub(r"\S+@\S+|https?://\S+", " ", str(text or ""))
    out = set(re.findall(rf"(?<![\w.,/-])({_YEAR})(?![\w]|[.,]\d|-\d)", t)) | {str(y) for y, _ in month_years(t, words=False)}
    return out.union(re.findall(rf"({_YEAR})[年년]", t), *(_two_years(m) for m in _YEAR_PAIR.finditer(t)))


def month_years(text, words: bool = True) -> set:
    """Pairs (year, month): Mar 2030, 03/2030, 2030-03. words=False: only dates in figures, for a text in another language."""
    text = str(text or "")
    out = {d for d in map(_date, _FIGURES.finditer(text)) if d}
    return out | ({(int(y), MONTHS[m.lower()]) for m, y in re.findall(rf"\b({_MON})\.?\s+(\d{{4}})\b", text)} if words else set())


def _month(text: str, end: bool):
    """A month as one number (12 * year + month - 1); a year alone means its first or last month."""
    if re.fullmatch(NOW, text):
        now = settings.now_local()
        return 12 * now.year + now.month - 1
    pairs = month_years(text)
    if pairs:
        y, m = next(iter(pairs))
        return 12 * y + m - 1
    y = re.search(r"\d{4}", text)
    return 12 * int(y.group(0)) + (11 if end else 0) if y else None


def years_of(text) -> float:
    """The years covered by all date ranges of a text; time covered twice counts once."""
    months = set()
    for a, b in _RANGE.findall(str(text or "")):
        first, last = _month(a, False), _month(b, True)
        if first is not None and last is not None and first <= last < 12 * (date.today().year + 2):
            months.update(range(first, last + 1))
    return len(months) / 12


# --- the master CV ---------------------------------------------------------------------------------

def _split_header(rest: str) -> tuple:
    for mark in (" -- ", " — ", " – ", " - ", " | "):
        if mark in rest:
            t, e = rest.split(mark, 1)
            return t.strip(), re.split(r"\s*(?:\||,\s*\w+\s+\d{4}|\(\s*(?:19|20)\d{2}|\s--\s)", e, maxsplit=1)[0].strip()
    return rest.strip(), ""


PART_TIME = re.compile(r"^[ \t]*[-*][ \t]*Contract:.*?(?:part[- ]?time|osa-aika|teilzeit|temps partiel|tiempo parcial|tempo parcial|deltid)", re.M | re.I)


class MasterCV:
    """The master CV in the form the checks need."""

    def __init__(self, text: str):
        text = nfc(text)
        text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
        self.whole = text
        self.never = re.findall(r"NOT TRUE, never claim:\s*(.+?)\s*(?:\(|$)", text, re.M | re.I)
        proof = re.sub(r"^.*NOT TRUE, never claim.*$", " ", text, flags=re.M | re.I)
        self.text = re.sub(r"^##[ \t]*13\b.*?(?=^##[ \t]|\Z)", "", proof, flags=re.M | re.S)
        counted = re.sub(r"^(#{1,4})[ \t]*\d+(?:\.\d+)*\.?(?=[ \t])|\(\d{1,2}\.\d{1,2}(?:,[ \t]*\d{1,2}\.\d{1,2})*\)", r"\1", self.text, flags=re.M)   # section numbers are no facts
        self.phrase, self.numbers, self.years = phrase(self.text), numbers(counted), years_in(self.text)
        self.jobs = []
        for m in re.finditer(r"^###[ \t]*4\.\d+\.?[ \t]+(.+?)[ \t]*\n(.*?)(?=^#{1,3}[ \t]|\Z)", self.text + "\n", re.M | re.S):
            title, employer = _split_header(m.group(1))
            self.jobs.append({"title": title, "employer": employer, "text": m.group(0)})
        self.work_years = years_of("\n".join(j["text"] for j in self.jobs))
        self.full_years = years_of("\n".join(j["text"] for j in self.jobs if not PART_TIME.search(j["text"])))   # part-time work counts apart
        part = self.work_years - self.full_years
        self.years_text = f"{self.work_years:.1f} years" + (f", of these {self.full_years:.1f} full time and {part:.1f} part time" if part >= 0.1 else "")

    def years_problem(self, n: float) -> tuple:
        """(is it wrong for sure, why) for a claim of n years of work; ("", "") when the dates carry it (Rule 107)."""
        if n > self.work_years + 0.6:
            return True, f"the work in the master CV adds up to {self.years_text} (Rule 107)"
        if n > self.full_years + 0.6:
            how = "say which part was part time, or give the smaller number" if self.full_years >= 1 else "say that it was part time"
            return False, f"this counts part-time work like full-time work, the master CV has {self.years_text}: {how} (Rule 107)"
        return False, ""

    def has(self, term) -> bool:
        return contains(self.phrase, term) or (not words(term) and nfc(term).strip() in self.text) or (
            bool(re.search(r"[^\x00-\u024f]", nfc(term))) and nfc(term).strip() in self.text)   # alphabets without spaces between words

    def jobs_at(self, employer) -> list:
        key = company_key(employer)
        exact = [j for j in self.jobs if key and company_key(j["employer"]) == key]
        return exact or [j for j in self.jobs if len(key) > 3 and len(company_key(j["employer"])) > 3
                         and (key in company_key(j["employer"]) or company_key(j["employer"]) in key)]

    def same_title(self, title, jobs) -> bool:
        a = fold(title)
        return any(a and (a in fold(j["title"]) or fold(j["title"]) in a) for j in jobs if j["title"])


def master_cv() -> MasterCV:
    if not paths.MASTER_CV.exists():
        raise paths.PipelineError(f"{paths.rel(paths.MASTER_CV)} does not exist yet, so nothing can be checked against the person's facts. "
                                  "The setup writes it from their own CV: say \"continue the setup\"")
    return MasterCV(paths.read_text(paths.MASTER_CV))


def never_claim() -> list:
    """The terms of knowledge/never-claim.txt: what adverts ask for and the person does not have (Rule 98)."""
    out = []
    if paths.NEVER_CLAIM.exists():
        for line in paths.read_text(paths.NEVER_CLAIM).splitlines():
            term = line.split("#", 1)[0].strip().lstrip("-* ").strip() if not re.search(r"\w#", line) else line.strip()
            if term and not term.startswith("#"):
                out.append(nfc(term))
    return out


LEARNING = re.compile(r"\b(?:learn(?:ing)?|next step|build depth|pick(?:ing)? up|new to|grow(?:ing)? into|heading next)\b", re.I)


def sentences(text: str) -> list:
    return [s for s in re.split(r"(?<=[.!?])\s+|\n\s*\n|\n(?=[•*-]\s)", text) if s.strip()]


def claimed_terms(text: str, terms: list, leave_out=()) -> list:
    """The never-claim terms a text presents as the person's own. A sentence about learning something is no claim."""
    skip = " ".join(phrase(x) for x in leave_out)
    hits = []
    wanted = [t for t in terms if not (contains(skip, t) if skip else False)]
    for s in sentences(text):
        p = phrase(s)
        for t in wanted:
            if t not in hits and contains(p, t) and not LEARNING.search(s):
                hits.append(t)
    return hits


YEARS_CLAIM = re.compile(r"\b(\d{1,2}(?:[.,]\d)?|" + "|".join(NUMBER_WORDS) + r")\s*\+?\s+years?(?:['’]?\s+(?:of|in|as|with|working|experience|doing))\b", re.I)


def years_claims(text: str) -> list:
    """Every "<n> years of/in/as ..." of an English text: [(number, the words)]."""
    out = []
    for m in YEARS_CLAIM.finditer(text):
        w = m.group(1).lower()
        n = float(NUMBER_WORDS[w]) if w in NUMBER_WORDS else float(w.replace(",", "."))
        out.append((n, re.sub(r"\s+", " ", text[m.start():m.end() + 30]).strip()))
    return out
