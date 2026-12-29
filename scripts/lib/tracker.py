#!/usr/bin/env python3
"""The record of every application (Rule 160): one row per application in state/applications.json.

    python scripts/lib/tracker.py add --json-file state/tmp/row.json
        {"company": "...", "position": "...", "applied_at": "YYYY-MM-DD", "route": "portal", "status": "submitted", "score": 7.5,
         "lane": "<lane>", "region": "home", "url": "...", "cv": "cvs/<company>/<role>/cv.pdf", "screenshots": ["..."],
         "contact_made": {"who": "...", "channel": "...", "date": "YYYY-MM-DD", "review_file": "..."},
         "followup_due": "YYYY-MM-DD", "next_action": "..."}
    python scripts/lib/tracker.py set --company <name> --position <title> --field status --value confirmed
    python scripts/lib/tracker.py set --company <name> --position <title> --field contact_made --json-file state/tmp/contact.json
    python scripts/lib/tracker.py show --company <name>      (the exact name first; without one, every company that contains it)
    python scripts/lib/tracker.py due                        (what to follow up today, and what to close; --date YYYY-MM-DD, --json)

--json '<...>' works instead of --json-file, but quotes get lost in some shells; a file in state/tmp/ is deleted after reading.
Every row keeps the keys it was given and carries these canonical fields:
    route           linkedin_easy_apply | portal | email | form | other
    ats_norm        the application system behind the portal, or other
    status_norm     submitted | confirmed | rejected | interview | failed | resubmit_needed | staged | other
    score           the honest match score of the pack
    role_family     a family of profile.json, or other;   lane, region: ids of profile.json (Rules 165, 169)
    contact_made    null or {who, channel, date, review_file} (Rule 157); who is "none found" when nobody could be found
    reply_received  null or YYYY-MM-DD;   interviewed_at: the day the first interview was known; it stays when a rejection follows
    followup_due    ten working days after the application;   followup_sent  the day the one follow-up went out (Rule 111)
    screenshots     the two proofs in state/screenshots/ (Rule 119); with set --value write the paths with ; between them
    outcome         open | interview | rejected | no_response | failed | staged
    closed_at       the day it ended without a rejection: nobody answered, or the person stopped it
A row without an answer 14 days after its follow-up is closed with: set --field outcome --value no_response
Interviews that ended without a rejection (an offer, or the person stopped) are closed with: set --field closed_at --value YYYY-MM-DD
"""
import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
from text_tools import company_key, fold, nfc  # noqa: E402

SCHEMA_VERSION = 2
CLOSE_AFTER_DAYS = 14
ROUTES = ("linkedin_easy_apply", "portal", "email", "form", "other")
STATUSES = ("submitted", "confirmed", "rejected", "interview", "failed", "resubmit_needed", "staged", "other")
OUTCOMES = ("open", "interview", "rejected", "no_response", "failed", "staged")
FORBIDDEN_RAW = ("likely_submitted", "uncertain", "no_confirmation", "manual_submit_needed")
DATES = ("applied_at", "reply_received", "interviewed_at", "followup_due", "followup_sent", "closed_at")
_US = re.compile(r"\b(united states|usa|u\.s\.|us.based|us only|within the us|new york|california|texas|boston|seattle|denver|chicago|"
                 r"atlanta|austin|san francisco|colorado|washington,? dc)\b", re.I)
_EU = re.compile(r"\b(eu|eea|emea|europe|european union|european|nordics?|sweden|norway|denmark|finland|iceland|germany|netherlands|ireland|"
                 r"france|spain|portugal|poland|estonia|latvia|lithuania|italy|austria|belgium|luxembourg|czechia|czech|slovakia|slovenia|"
                 r"croatia|hungary|romania|bulgaria|greece|cyprus|malta|united kingdom|uk|switzerland|schengen|stockholm|oslo|copenhagen|"
                 r"helsinki|berlin|munich|amsterdam|dublin|paris|madrid|barcelona|lisbon|warsaw|krakow|tallinn|riga|vilnius|milan|vienna|"
                 r"brussels|prague|budapest|london|zurich)\b", re.I)
ATS_KEYS = [("teamtailor", r"teamtailor"), ("greenhouse", r"greenhouse"), ("lever", r"\blever\b|jobs\.lever"), ("ashby", r"ashby"),
            ("workable", r"workable"), ("personio", r"personio"), ("recruitee", r"recruitee"), ("jobylon", r"jobylon"),
            ("talentadore", r"talentadore"), ("successfactors", r"successfactors"), ("workday", r"workday"), ("icims", r"icims"),
            ("taleo", r"taleo"), ("smartrecruiters", r"smartrecruiters"), ("bamboohr", r"bamboo"), ("breezy", r"breezy"),
            ("join", r"\bjoin\.com"), ("google_form", r"google.?form|forms\.gle|docs\.google"), ("linkedin", r"linkedin|easy.?apply")]


def parse_date(value):
    """YYYY-MM-DD from 2030-01-31..., or 31.1.2030; None for anything else."""
    text = str(value or "")
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", text)
    parts = tuple(map(int, m.groups())) if m else None
    if parts is None:
        m = re.search(r"\b(\d{1,2})\.(\d{1,2})\.(20\d\d)\b", text)
        parts = tuple(map(int, reversed(m.groups()))) if m else None
    try:
        return date(*parts).isoformat() if parts else None
    except ValueError:
        return None


def add_working_days(day: str, n: int) -> str:
    d = date.fromisoformat(day)
    while n:
        d += timedelta(days=1)
        n -= d.weekday() < 5
    return d.isoformat()


def applied_at(row: dict):
    return next((d for d in (parse_date(row.get(k)) for k in ("applied_at", "timestamp", "applied_date", "date", "submitted_at")) if d), None)


def normalize_route(row: dict) -> str:
    if row.get("route") in ROUTES:
        return row["route"]
    text = " ".join(str(row.get(k) or "") for k in ("route", "method", "ats", "url", "apply_url")).lower()
    if re.search(r"easy.?apply|linkedin_easy", text):
        return "linkedin_easy_apply"
    if re.search(r"\bemail\b|mailto", text) and "portal" not in text:
        return "email"
    if re.search(r"google.?form|forms\.gle|docs\.google|typeform", text):
        return "form"
    if re.search(r"portal|careers|apply|jobs", text) or normalize_ats(row) not in ("other", "linkedin"):
        return "portal"
    return "other"


def normalize_ats(row: dict) -> str:
    text = " ".join(str(row.get(k) or "") for k in ("ats", "method", "url", "apply_url", "confirmation_url")).lower()
    return next((name for name, pattern in ATS_KEYS if re.search(pattern, text)), "other")


def normalize_status(raw) -> str:
    s = re.sub(r"[ -]+", "_", str(raw or "").strip().lower())
    if s in STATUSES:
        return s
    if not s or s in FORBIDDEN_RAW or "uncertain" in s or "likely" in s:
        return "other"
    if re.search(r"(^|_)(not|never|un)_?(yet_)?(submitted|sent|applied|confirmed)", s):
        return "staged"
    for words, status in ((("interview",), "interview"), (("reject", "declined"), "rejected"), (("resubmit",), "resubmit_needed"),
                          (("confirmed",), "confirmed"), (("submitted",), "submitted"), (("fail", "error", "closed", "expired"), "failed"),
                          (("staged", "blocked", "pending", "draft"), "staged")):
        if any(w in s for w in words):
            return status
    return "submitted" if s in ("applied", "sent") else "other"


def parse_score(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = re.search(r"\d+(?:[.,]\d+)?", str(value))
    return float(m.group(0).replace(",", ".")) if m else None


def _lane_by_title(title):
    """The lane whose job titles share most words with this title; None when no lane shares one."""
    words, best = set(fold(title).split()), (0, None)
    for lane in settings.lanes():
        shared = max((len(words & set(fold(t).split())) for t in lane["titles"]), default=0)
        if shared > best[0]:
            best = (shared, lane["id"])
    return best[1]


def lane_for(row: dict) -> str:
    """Rule 165: a valid lane that was given wins, then the lane of the family, then the job title, then the first lane."""
    if row.get("lane") in settings.lane_ids():
        return row["lane"]
    return settings.lane_of_family(row.get("role_family")) or _lane_by_title(row.get("position")) or settings.lane_ids()[0]


def family_for(row: dict) -> str:
    """The role family that was given; a lane with only one family needs none."""
    if row.get("role_family") in settings.families():
        return row["role_family"]
    fams = next((lane["families"] for lane in settings.lanes() if lane["id"] == lane_for(row)), [])
    title = set(fold(row.get("position")).split())
    return next((f for f in fams if f in title), fams[0] if len(fams) == 1 else "other")


def region_for(row: dict) -> str:
    """Rule 169: a valid region that was given wins; otherwise the place decides, and "home" when nothing says otherwise."""
    ids = settings.regions()
    if row.get("region") in ids:
        return row["region"]
    text = " ".join(str(row.get(k) or "") for k in ("location", "country", "remote_scope", "job_location"))
    home = settings.home()
    if not text.strip() or any(fold(home.get(k)) and f" {fold(home[k])} " in f" {fold(text)} " for k in ("country", "city")):
        return "home"
    for rid, pattern in (("eu", _EU), ("us", _US)):
        if rid in ids and pattern.search(text):
            return rid
    return "row" if "row" in ids else ids[-1]


def over(row: dict) -> bool:
    """The employer said no, or nobody answered: a new application for the same job title is possible again (Rules 48, 138)."""
    return bool(row.get("closed_at")) or row.get("outcome") in ("rejected", "no_response")


def sent(row: dict) -> bool:
    """The application is at the employer and still open, so a second one would be a double application (Rule 48)."""
    return row.get("status_norm") in ("submitted", "confirmed", "interview") and not over(row)


def pack_of(row: dict) -> str:
    """cvs/<company>/<role>, the pack a row came from, or ""."""
    m = re.search(r"(?:^|/)(cvs/[^/]+/[^/]+)/", str(row.get("cv") or "").replace("\\", "/"))
    return m.group(1) if m else ""


def proofs(row: dict) -> list:
    """What is missing as proof of a submission (Rules 119, 120), one phrase each. A person who submitted by hand has no screenshots."""
    if row.get("status_norm") not in ("submitted", "confirmed") or row.get("route") == "email":
        return []
    shots = row.get("screenshots")
    shots = [shots] if isinstance(shots, str) and shots.strip() else shots if isinstance(shots, list) else []
    out = [f"{s} does not exist" for s in shots if not paths.locate(s).is_file()]
    if not shots:
        out.append("no screenshots are named (fine when the person submitted it by hand)")
    if row.get("cv") and not paths.locate(row["cv"]).is_file():
        out.append(f"{row['cv']} does not exist")
    return out


def derive_outcome(row: dict) -> str:
    s = row.get("status_norm") or normalize_status(row.get("status"))
    if s in ("interview", "rejected", "failed", "staged"):
        return s
    return "no_response" if row.get("closed_at") and not row.get("reply_received") else "open"


def canonicalize(row: dict) -> dict:
    """Add or refresh the canonical fields; a key the row was given is never removed."""
    row["schema_version"] = SCHEMA_VERSION
    row["applied_at"] = applied_at(row)
    row["position"] = row.get("position") or row.get("role")
    for k in ("company", "position"):
        if row.get(k):
            row[k] = nfc(row[k]).strip()
    row["route"] = normalize_route(row)
    row["ats_norm"] = normalize_ats(row)
    row["status_norm"] = normalize_status(row.get("status"))
    row["score"] = parse_score(row.get("score", row.get("honest_match_score")))
    row["lane"] = lane_for(row)
    row["role_family"] = family_for(row)
    row["region"] = region_for(row)
    row.setdefault("contact_made", None)
    row.setdefault("reply_received", None)
    row["interviewed_at"] = parse_date(row.get("interviewed_at")) or (settings.today() if row["status_norm"] == "interview" else None)
    row["outcome"] = derive_outcome(row)
    return row


def validate_row(row: dict) -> list:
    """Everything that is wrong with a row, one phrase each."""
    p = []
    if not row.get("company"):
        p.append("company missing")
    if not row.get("position"):
        p.append("position missing")
    if row.get("schema_version") != SCHEMA_VERSION:
        p.append(f"schema_version is not {SCHEMA_VERSION}")
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", str(row.get("applied_at"))):
        p.append("applied_at missing or not YYYY-MM-DD")
    for field, allowed in (("route", ROUTES), ("status_norm", STATUSES), ("outcome", OUTCOMES), ("role_family", settings.families()),
                           ("lane", settings.lane_ids()), ("region", settings.regions())):
        if row.get(field) not in allowed:
            p.append(f"{field} {row.get(field)!r} is not one of {', '.join(allowed)}")
    if str(row.get("status") or "").strip().lower() in FORBIDDEN_RAW:
        p.append(f"the status {row.get('status')!r} is not allowed (Rule 113): find out what happened, then write submitted, confirmed or failed")
    if row.get("score") is not None and not isinstance(row.get("score"), (int, float)):
        p.append("score is not a number")
    if row.get("status_norm") in ("submitted", "confirmed"):
        if not parse_date(row.get("followup_due")):
            day = parse_date(row.get("applied_at"))
            p.append("followup_due missing (Rule 152.1)" + (f": ten working days after {day} is {add_working_days(day, 10)}" if day else ""))
        if not str(row.get("next_action") or "").strip():
            p.append("next_action missing (Rule 152.1): who does what next")
        contact = row.get("contact_made")
        if not isinstance(contact, dict) or not str(contact.get("who") or "").strip():
            p.append("contact_made missing (Rule 157): {\"who\": ...}, or {\"who\": \"none found\"} when nobody could be found")
        if row.get("score") is None:
            p.append("score missing (Rule 135)")
    return p


def load_rows() -> list:
    rows = safe_json.load(paths.APPLICATIONS, [])
    if not isinstance(rows, list):
        raise safe_json.StateFileError(f"{paths.rel(paths.APPLICATIONS)} must hold a list of applications; nothing was overwritten")
    return rows


def save_rows(rows: list) -> None:
    safe_json.atomic_save(paths.APPLICATIONS, rows, backup=True)


def find_rows(rows: list, company, position=None) -> list:
    """The rows of one employer; accents, capitals and the legal form (Ltd, Oy, GmbH) do not matter."""
    key = company_key(company)
    return [r for r in rows if key and company_key(r.get("company")) == key
            and (not position or fold(r.get("position") or r.get("role")) == fold(position))]


@safe_json.exclusive(lambda: paths.APPLICATIONS)
def add(row: dict) -> int:
    rows = load_rows()
    row.setdefault("status", "submitted")
    if not applied_at(row):
        row["applied_at"] = settings.today()
    canonicalize(row)
    if any(not over(r) for r in find_rows(rows, row.get("company"), row.get("position"))):
        print(f"REFUSED (Rule 48): a row for {row.get('company')} / {row.get('position')} exists; change it with tracker.py set. Another job with the "
              "same title gets the difference into its position, for example the town"); return 1
    problems = validate_row(row)
    if problems:
        print("REFUSED (Rule 160): " + "; ".join(problems)); return 1
    rows.append(row)
    save_rows(rows)
    print(f"added row {len(rows)}: {row['company']} / {row['position']} ({row['status_norm']}, score {row['score']}, {row['route']})")
    for line in proofs(row):
        print(f"CHECK (Rule 119): {line}")
    return 0


@safe_json.exclusive(lambda: paths.APPLICATIONS)
def set_field(company, position, field: str, value) -> int:
    rows = load_rows()
    hits = find_rows(rows, company, position)
    if len(hits) > 1 and sum(not over(r) for r in hits) == 1:   # an old application that is over, and the present one
        hits = [r for r in hits if not over(r)]
    if len(hits) != 1:
        print(f"REFUSED: {len(hits)} rows match {company}" + (f" / {position}" if position else "") + "; give --company and --position exactly as "
              "tracker.py show prints them"); return 1
    row = hits[0]
    if field == "outcome":
        if value != "no_response":
            print("REFUSED: the outcome follows from the status; set --field status (interview, rejected, failed), or --field outcome --value "
                  "no_response to close a row nobody answered"); return 1
        row["closed_at"] = settings.today()
    elif field == "status" and str(value).strip().lower() in FORBIDDEN_RAW:
        print(f"REFUSED (Rule 113): {value!r} is no status. Find out what happened, then write submitted, confirmed or failed"); return 1
    elif field in DATES and value is not None and not parse_date(value):
        print(f"REFUSED: {field} is a day; write YYYY-MM-DD, not {value!r}"); return 1
    elif field in DATES:
        row[field] = parse_date(value)
    else:
        if field == "screenshots" and isinstance(value, str):
            value = [v.strip() for v in value.split(";") if v.strip()]
        row[field] = value
    canonicalize(row)
    problems = validate_row(row)
    if problems:
        print("WARN (Rule 160): " + "; ".join(problems))
    save_rows(rows)
    print(f"set {field} on {row['company']} / {row.get('position')} -> status {row['status_norm']}, outcome {row['outcome']}")
    return 0


SHOWN = ("company", "position", "applied_at", "route", "status", "status_norm", "score", "outcome", "contact_made", "reply_received",
         "followup_due", "followup_sent", "next_action")


def show(company=None) -> int:
    rows = load_rows()
    hits = find_rows(rows, company) if company else rows[-5:]
    if company and not hits:
        part = company_key(company)
        hits = [r for r in rows if part and part in company_key(r.get("company"))]
        print(f"no company is named exactly {company!r}; {len(hits)} row(s) contain it", file=sys.stderr)
    for r in hits:
        print(json.dumps({k: r.get(k) for k in SHOWN}, ensure_ascii=False))
    return 0


def due(day=None) -> list:
    """The open rows that need something by `day`: the one follow-up (Rule 111), or closing after no answer."""
    day = day or settings.today()
    out = []
    for r in load_rows():
        if r.get("outcome") != "open" or r.get("reply_received") or r.get("status_norm") not in ("submitted", "confirmed"):
            continue
        sent, when = parse_date(r.get("followup_sent")), parse_date(r.get("followup_due"))
        if sent:
            close = (date.fromisoformat(sent) + timedelta(days=CLOSE_AFTER_DAYS)).isoformat()
            if close <= day:
                out.append({"what": "close", "since": close, "row": r})
        elif when and when <= day:
            out.append({"what": "follow up", "since": when, "row": r})
    return sorted(out, key=lambda d: d["since"])


def due_cmd(day=None, as_json=False) -> int:
    if day and not settings.valid_day(day):
        print(f"REFUSED: --date {day!r} is not a day; write YYYY-MM-DD"); return 1
    items = due(day)
    if as_json:
        print(json.dumps([{"what": d["what"], "since": d["since"], **{k: d["row"].get(k) for k in SHOWN}} for d in items], ensure_ascii=False, indent=1))
        return 0
    for d in items:
        r = d["row"]
        who = (r.get("contact_made") or {}).get("who") or "nobody named"
        if d["what"] == "close":
            print(f"close: {r['company']} / {r['position']}: no answer {CLOSE_AFTER_DAYS} days after the follow-up of {r['followup_sent']} "
                  "(tracker.py set --field outcome --value no_response)")
        else:
            print(f"follow up: {r['company']} / {r['position']}, applied {r['applied_at']}, due {d['since']}, contact: {who}; next: {r.get('next_action')}")
    print(f"{len(items)} row(s) due")
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tracker.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="record one application")
    p.add_argument("--json")
    p.add_argument("--json-file")
    p = sub.add_parser("set", help="change one field of one application")
    p.add_argument("--company", required=True)
    p.add_argument("--position")
    p.add_argument("--field", required=True)
    p.add_argument("--value")
    p.add_argument("--json")
    p.add_argument("--json-file")
    p = sub.add_parser("show", help="the applications to one employer, or the last five")
    p.add_argument("--company")
    p = sub.add_parser("due", help="what to follow up or close today")
    p.add_argument("--date")
    p.add_argument("--json", action="store_true")
    return ap


def main(argv) -> int:
    a = parser().parse_args(argv)
    if a.cmd == "add":
        return add(paths.json_argument(a.json, a.json_file))
    if a.cmd == "set":
        if a.value is None and not a.json and not a.json_file:
            print("REFUSED: give the new value with --value, --json-file or --json"); return 2
        return set_field(a.company, a.position, a.field, a.value if a.value is not None else paths.json_argument(a.json, a.json_file))
    if a.cmd == "show":
        return show(a.company)
    return due_cmd(a.date, a.json)


if __name__ == "__main__":
    paths.run(main)
