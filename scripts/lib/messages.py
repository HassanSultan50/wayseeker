"""One message to one person, and its review record in state/outreach-reviews/ (Rule 158).

A message is known by its text: norm() makes every row of spaces and line ends one space, body_hash() is the SHA-256 of
that. One changed letter is another message, which the person has not approved.
"""
from __future__ import annotations

import hashlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
from text_tools import company_slug, fold, nfc  # noqa: E402

KINDS = ("linkedin", "email")
_NEVER = datetime.fromtimestamp(0, timezone.utc)


def norm(text) -> str:
    return re.sub(r"\s+", " ", nfc(text)).strip()


def body_hash(text) -> str:
    return hashlib.sha256(norm(text).encode("utf-8")).hexdigest()


def review_path(company, kind: str, sha256: str) -> Path:
    return paths.OUTREACH_REVIEWS / f"{company_slug(company) or 'unknown'}__{kind}__{sha256[:12]}.json"


def save(path: Path, review: dict) -> None:
    safe_json.atomic_save(path, review)


def reviews(problems: list = None) -> list:
    """Every review record as (path, record). A file that cannot be read goes to `problems`, or stops the script."""
    out = []
    for f in sorted(paths.OUTREACH_REVIEWS.glob("*.json")) if paths.OUTREACH_REVIEWS.is_dir() else []:
        try:
            d = safe_json.load(f)
        except paths.PipelineError as e:
            if problems is None:
                raise
            problems.append(str(e))
            continue
        if isinstance(d, dict) and d.get("body_sha256"):
            out.append((f, d))
    return out


def find(target=None, sha256=None) -> tuple:
    """(path, record, what is wrong): the review somebody names by its file, by its message file, or by the hash of the text."""
    if sha256:
        hits = [(f, d) for f, d in reviews([]) if len(str(sha256)) >= 12 and d["body_sha256"].startswith(str(sha256).lower())]
        return (*newest(hits), "") if hits else (None, None, f"no message with the hash {str(sha256)[:12]} was checked; run validate_outreach.py")
    p = paths.locate(target)
    if not p.is_file():
        return None, None, f"{target} does not exist"
    if p.suffix == ".json":
        d = safe_json.load(p)
        if not isinstance(d, dict) or not d.get("body_sha256") or p.parent != paths.OUTREACH_REVIEWS.resolve():
            return None, None, f"{target} is not a review of a message; validate_outreach.py prints the right file as review_file"
        return p, d, ""
    text = body_hash(paths.read_text(p))
    hits = [(f, d) for f, d in reviews([]) if d["body_sha256"] == text]
    return (*newest(hits), "") if hits else (None, None, f"the text of {paths.rel(p)} was not checked in its present form; run validate_outreach.py")


# --- times, and which draft is the present one ----------------------------------------------------------

def drafted_at(review: dict) -> datetime:
    return settings.parse_time((review.get("validator") or {}).get("checked_at")) or _NEVER


def approved_at(review: dict) -> datetime:
    return settings.parse_time((review.get("approval") or {}).get("approved_at")) or _NEVER


def newest(rows: list) -> tuple:
    return max(rows, key=lambda fd: (approved_at(fd[1]), drafted_at(fd[1]))) if rows else (None, None)


def recipient(review: dict) -> tuple:
    return str(review.get("kind")), fold(review.get("to"))


def approved(review: dict) -> bool:
    """The person approved exactly the text this record holds."""
    a = review.get("approval") or {}
    return (review.get("status") in ("approved", "sent") and a.get("approved_by") == "user" and a.get("body_sha256") == review.get("body_sha256")
            and body_hash(review.get("body")) == review.get("body_sha256"))


def passed(review: dict) -> bool:
    return (review.get("validator") or {}).get("status") == "pass"


def superseded(review: dict, rows=None) -> bool:
    """Another text to the same person was approved after this draft was checked, so the draft no longer waits for anybody."""
    if review.get("status") in ("approved", "sent"):
        return False
    return any(approved(d) and recipient(d) == recipient(review) and approved_at(d) > drafted_at(review)
               for _, d in (reviews([]) if rows is None else rows))


def awaiting(rows=None) -> list:
    """The drafts that outreach_gate.py propose put before the person and that still wait, newest first: [(path, record)]."""
    rows = reviews([]) if rows is None else rows
    out = [(f, d) for f, d in rows if d.get("awaiting_user") and d.get("status") == "validated" and passed(d) and not superseded(d, rows)]
    return sorted(out, key=lambda fd: str(fd[1]["awaiting_user"].get("since")), reverse=True)


def latest_draft(name, kind: str = "linkedin", rows=None) -> tuple:
    """(path, record) of the newest checked and not yet approved text to this person, a proposed one first; else (None, None)."""
    rows = reviews([]) if rows is None else rows
    hits = [(f, d) for f, d in rows if recipient(d) == (kind, fold(name)) and d.get("status") == "validated" and passed(d) and not superseded(d, rows)]
    return max(hits, key=lambda fd: (bool(fd[1].get("awaiting_user")), drafted_at(fd[1]))) if hits else (None, None)


def latest_approved(name, kind: str = "linkedin", rows=None) -> tuple:
    """(path, record) of the newest text to this person that was approved; else (None, None)."""
    return newest([(f, d) for f, d in (reviews([]) if rows is None else rows) if recipient(d) == (kind, fold(name)) and approved(d)])
