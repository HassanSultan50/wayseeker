"""One application pack, the folder cvs/<company>/<role>/: its files, its header and its review record (Rules 78, 89, 155)."""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools  # noqa: E402

CV, LETTER, ANSWERS = "cv.pdf", "cover_letter.pdf", "form-answers.md"
FILES = ("posting.md", "jd.md", "meta-data.md", "ats-terms.txt", "cv.tex", CV, "cover_letter.tex", LETTER, "reach.md", ANSWERS)
RUBRIC = (("must_haves", 4), ("differentiators", 2), ("seniority", 2), ("warm_path", 1), ("evidence", 1))
SCORES = ("evidence_fit", "specificity", "own_voice", "honesty_consistency", "skim_test", "letter_insight", "ats_coverage")


# --- the folder ---------------------------------------------------------------------------------

def find(arg) -> Path:
    """The pack folder somebody typed. Anything that is not cvs/<company>/<role> is refused."""
    p = paths.locate(arg)
    p = (p.parent if p.is_file() else p).resolve()
    if len(_parts(p)) != 2:
        raise paths.PipelineError(f"{arg} is not an application pack; a pack is a folder cvs/<company>/<role>")
    if not p.is_dir():
        raise paths.PipelineError(f"{paths.rel(p)} does not exist")
    return p


def _parts(p: Path) -> tuple:
    try:
        return p.relative_to(paths.CVS.resolve()).parts
    except ValueError:
        return ()


def slug(job_dir: Path) -> str:
    return "/".join(_parts(job_dir.resolve()))


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hashes(job_dir: Path) -> dict:
    """The files an employer gets to see, each with its SHA-256: every PDF, and the form answers."""
    files = sorted(job_dir.glob("*.pdf")) + ([job_dir / ANSWERS] if (job_dir / ANSWERS).exists() else [])
    return {p.name: sha(p) for p in files}


# --- names ----------------------------------------------------------------------------------------

def title(job_dir: Path) -> tuple:
    """(company, role) as the first line of meta-data.md writes them: # <Role> at <Company>."""
    p = job_dir / "meta-data.md"
    if p.exists():
        m = re.search(r"^#[ \t]+(.+)[ \t]at[ \t]+(.+?)[ \t]*$", paths.read_text(p), re.M)
        if m:
            return m.group(2).strip(), m.group(1).strip()
    return tuple(part.replace("-", " ").title() for part in (job_dir.parent.name, job_dir.name))


def copy_prefix(name: str) -> str:
    """How the named copy of cv.pdf or cover_letter.pdf begins; "" before setup has set the person's file name."""
    who = settings.file_name()
    return f"{who}-{'CV' if name == CV else 'Cover-Letter'}-" if who else ""


def copies(job_dir: Path, name: str) -> list:
    """The named copies of cv.pdf or cover_letter.pdf that stand in the pack."""
    prefix = copy_prefix(name)
    return [p for p in sorted(job_dir.glob("*.pdf")) if prefix and p.name.startswith(prefix)]


def copy_name(job_dir: Path, name: str) -> str:
    """The name a copy gets (Rule 78): Sam-Example-CV-<Role>.pdf or Sam-Example-Cover-Letter-<Company>.pdf."""
    prefix = copy_prefix(name)
    company, role = title(job_dir)
    return f"{prefix}{text_tools.file_words(role if name == CV else company) or 'Application'}.pdf" if prefix else ""


def is_cv(name: str) -> bool:
    prefix = copy_prefix(CV)
    return name == CV or bool(prefix and name.startswith(prefix) and name.endswith(".pdf"))


# --- meta-data.md -----------------------------------------------------------------------------------

def field(md: str, name: str):
    """The value of a header line such as `> **lane:** qa`, or None when there is no such line."""
    m = re.search(rf"^>?[ \t]*(?:[-*][ \t]+)?\**[ \t]*{re.escape(name)}[ \t]*(?::[ \t]*\**|\**[ \t]*:)[ \t]*(.*?)[ \t]*$", md, re.M | re.I)
    return m.group(1).strip().strip("`").strip() if m else None


def section(md: str, heading: str):
    """The text under a heading that begins with these words, up to the next heading of the same or a higher level."""
    m = re.search(rf"^(#{{1,4}})[ \t]*{re.escape(heading)}[^\n]*\n(.*?)(?=^#{{1,4}}[ \t]|\Z)", md, re.M | re.S | re.I)
    return m.group(2).strip() if m else None


def number(text):
    m = re.search(r"\d+(?:[.,]\d+)?", str(text or ""))
    return float(m.group(0).replace(",", ".")) if m else None


def meta(job_dir: Path) -> dict:
    """The header of meta-data.md and its two closing sections, read tolerantly."""
    p = job_dir / "meta-data.md"
    md = paths.read_text(p) if p.exists() else ""

    def first_line(heading):
        return next((line.strip("-*> ").strip() for line in (section(md, heading) or "").splitlines() if line.strip()), "")
    return {"exists": bool(md), "text": md, "score": number(field(md, "honest_match_score")), "reason": field(md, "honest_match_reason") or "",
            "rubric": field(md, "rubric") or "", "blockers": field(md, "submission_blockers"), "ceiling": field(md, "ceiling_reason"),
            "user_directed": (field(md, "user_directed") or "no").lower().startswith("yes"), "lane": (field(md, "lane") or "").lower(),
            "region": (field(md, "region") or "").lower(), "language": (field(md, "language") or "").lower(),
            "apply_route": field(md, "apply_route") or "", "deadline": field(md, "deadline") or "",
            "weakest": first_line("Weakest point"), "fix": first_line("What would fix it")}


def english(m: dict) -> bool:
    """Word lists such as the banned phrases are English, so they count only for an English pack (the standard)."""
    return m["language"] in ("", "en", "eng", "english") or m["language"].startswith("en-")


def posting_url(job_dir: Path, m: dict = None) -> str:
    p = job_dir / "posting.md"
    texts = ([paths.read_text(p)[:1500]] if p.exists() else []) + [(m or {}).get("apply_route") or ""]
    return next((u.group(0).rstrip(").,>") for u in (re.search(r"https?://\S+", t) for t in texts) if u), "")


def terms(text: str) -> list:
    """The terms of an ats-terms.txt as (tier, term). "T2:" counts for its own line and for the lines below it; a comment
    begins with # at the start of a line or after a space, so that C# stays a term."""
    out, tier = [], "T1"
    for line in text.splitlines():
        line = re.split(r"(?:^|\s)#", line, maxsplit=1)[0].strip().lstrip("-*•").strip()
        m = re.match(r"\**T([1-4])\b\**\s*[:.)]?\**\s*(.*)$", line)
        if m:
            tier, line = "T" + m.group(1), m.group(2).strip()
        if line:
            out.append((tier, text_tools.nfc(line)))
    return out


# --- the review record --------------------------------------------------------------------------------

def company_notes(*names) -> str:
    """The text of knowledge/company-<company>.md for the first of these names that has one; Ltd, Oy or GmbH do not matter."""
    folder = paths.ROOT / "knowledge"
    files = {text_tools.company_key(p.stem.partition("-")[2]): p for p in sorted(folder.glob("company-*.md"))} if folder.is_dir() else {}
    return next((paths.read_text(files[k]) for k in map(text_tools.company_key, names) if k in files), "")


def review_path(job_dir: Path) -> Path:
    return paths.APPLICATION_REVIEWS / ("__".join(_parts(job_dir.resolve())) + ".json")


def load_review(job_dir: Path) -> dict:
    return safe_json.load(review_path(job_dir), {})


def save_review(job_dir: Path, data: dict) -> None:
    data["job_dir"] = "cvs/" + slug(job_dir)
    safe_json.atomic_save(review_path(job_dir), data)


def reviews(problems: list = None):
    """Every review record as (path, record). A file that cannot be read goes to `problems`, or stops the script."""
    for f in sorted(paths.APPLICATION_REVIEWS.glob("*.json")) if paths.APPLICATION_REVIEWS.is_dir() else []:
        try:
            d = safe_json.load(f)
        except paths.PipelineError as e:
            if problems is None:
                raise
            problems.append(str(e))
            continue
        if isinstance(d, dict) and d.get("job_dir"):
            yield f, d


def low_scores(reviewer: dict) -> list:
    """The reviewer's scores that are missing or below 4, so that nothing half-graded counts as a pass."""
    scores = reviewer.get("scores") if isinstance(reviewer.get("scores"), dict) else {}
    value = {k: number(v) for k, v in scores.items() if isinstance(v, (int, float, str)) and not isinstance(v, bool)}   # 4, "4" or "4/5"
    return [f"{k} {scores.get(k, 'missing')}" for k in SCORES if value.get(k) is None or not 4 <= value[k] <= 5]


def passed_review(reviewer: dict) -> bool:
    return isinstance(reviewer, dict) and reviewer.get("verdict") == "pass" and not low_scores(reviewer)
