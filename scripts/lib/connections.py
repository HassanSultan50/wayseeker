#!/usr/bin/env python3
"""The LinkedIn ledger (Rule 166): every request, acceptance, opener, reply and withdrawal, one person per call.

    python scripts/lib/connections.py add --json-file state/tmp/person.json          (a request that went out)
        {"name": "...", "profile_url": "https://www.linkedin.com/in/...", "company": "...", "title": "...",
         "relation": "poster|hiring_manager|team_lead|engineer|recruiter|other", "lane": "<lane>", "region": "home",
         "posting_url": "...", "post_url": "...", "pack": "cvs/<company>/<role>", "source": "linkedin_post|job_search|board|research"}
        --state handed_over records somebody the person has already written to on their own
    python scripts/lib/connections.py defer --json-file state/tmp/person.json        (a request that has to wait; add "reason": "...")
        outside the weekday window, with a cap reached, or left to a run: it is recorded as request_due, never only as prose.
        Leave profile_url out while it is not known.
    python scripts/lib/connections.py due --overdue --json                            (the waiting requests, oldest first, with all checks)
    python scripts/lib/connections.py set --url <profile_url> --state accepted
        states: accepted, opener_sent, opener_skipped, replied, handed_over, withdrawn, declined, blocked, requested,
                request_due, request_cancelled
        more options: --opener-review state/outreach-reviews/<file>.json --reply-text "..." --reply-file <path>
                --draft-reply-file <path> --note "..." --profile-url <url>
        opener_sent needs the review whose exact text the person approved (Rule 158); opener_skipped needs --note with the person's words;
        requested on a waiting request says that it went out (--profile-url when it was recorded by name);
        request_cancelled needs --note with the reason
    python scripts/lib/connections.py list --state <state> --lane <lane> --company <name> --today --json
    python scripts/lib/connections.py caps --date YYYY-MM-DD --json                   (exit 1 when a cap is reached or LinkedIn is off;
                --for request or --for opener asks about one of them: exit 1 when it may not go out now, a hold included)
    python scripts/lib/connections.py stale --days 21                                 (requests nobody answered: withdraw them)
    python scripts/lib/connections.py check-contact --url <profile_url> --name "..." --company "..."     (exit 1: written to before, Rule 46)
    python scripts/lib/connections.py summary --date YYYY-MM-DD
    python scripts/lib/connections.py packet-items --date YYYY-MM-DD

--json '<...>' works instead of --json-file, but quotes get lost in some shells; a file in state/tmp/ is deleted after reading.
Mode and caps stand in search-and-apply/profile.json (linkedin): off sends nothing; draft finds the person and writes the
text, and the person clicks; live lets the connection agent click. One person per posting: a further one only when the
person asked for it, and then the JSON carries "extra_person": "<their words>".
Flow: requested -> accepted -> opener_sent -> replied -> handed_over. A request that was planned and not sent is no contact:
Rule 46 and the caps skip it, and check-contact names it apart. A waiting request still unsent once a whole weekday window
has passed is overdue, and connections_ledger_check.py says so.
"""
import argparse
import json
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools  # noqa: E402
from settings import local_day, now_iso, parse_time  # noqa: E402

STATES = ("requested", "accepted", "opener_sent", "opener_skipped", "replied", "handed_over", "withdrawn", "declined", "blocked",
          "request_due", "request_cancelled")
DUE_STATES = ("request_due", "request_cancelled")   # a plan: nothing was sent, so no contact (Rule 46) and no cap
RELATIONS = ("poster", "hiring_manager", "team_lead", "engineer", "recruiter", "other")
SOURCES = ("linkedin_post", "job_search", "board", "research")
TRANSITIONS = {"request_due": {"requested", "request_cancelled"},
               "request_cancelled": {"request_due"},
               "requested": {"accepted", "withdrawn", "declined", "blocked", "replied"},
               "accepted": {"opener_sent", "opener_skipped", "replied", "handed_over", "blocked"},
               "opener_skipped": {"opener_sent", "replied", "handed_over", "blocked"},
               "opener_sent": {"replied", "blocked", "handed_over"},
               "replied": {"handed_over", "blocked"},
               "handed_over": {"replied", "handed_over"},
               "withdrawn": set(), "declined": set(), "blocked": set()}
STAMP = {"requested": "requested_at", "accepted": "accepted_at", "opener_sent": "opener_sent_at", "opener_skipped": "opener_skipped_at",
         "replied": "replied_at", "handed_over": "handed_over_at", "withdrawn": "withdrawn_at", "declined": "declined_at",
         "blocked": "blocked_at", "request_due": "due_at", "request_cancelled": "cancelled_at"}
RUN_WINDOW_HOURS = 4   # "per run" counts from the start of the active run, or these hours back


def now() -> datetime:
    return datetime.now(timezone.utc)


def norm_profile(url) -> str:
    """The key of a person: in/<name>, however the address was copied."""
    u = re.sub(r"^https?://", "", str(url or "").strip(), flags=re.I)
    u = re.sub(r"^([a-z]{2,3}\.)?linkedin\.com/", "", u, flags=re.I)
    u = u.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    return text_tools.nfc(urllib.parse.unquote(u)).lower()


def caps_from_config() -> dict:
    li = settings.linkedin()
    return {k: li[k] for k in ("per_run", "per_day", "per_week", "openers_per_day", "people_per_posting", "withdraw_after_days")}


def connection_mode() -> str:
    return settings.linkedin_mode()


def linkedin_hold() -> str:
    """The Status line of config.md, section LinkedIn Rate Limit Status, when it is anything but ACTIVE; else "". A hold
    stops searches and new requests; openers the person approved may still go. Only the person lifts it."""
    if paths.CONFIG.exists():
        part = re.search(r"^#+[ \t]*LinkedIn Rate Limit Status[^\n]*\n(.*?)(?=^#{1,2}[ \t]|\Z)", paths.read_text(paths.CONFIG), re.M | re.S | re.I)
        m = re.search(r"^[ \t>*|-]*Status[ \t]*[:|][ \t*|]*(.+?)[ \t|]*$", part.group(1), re.M | re.I) if part else None
        if m and not m.group(1).lstrip("*` ").upper().startswith("ACTIVE"):
            return m.group(1).strip()
    return ""


def hold_line(hold: str) -> str:
    return ("ON HOLD (config.md, LinkedIn Rate Limit Status): " + re.split(r"[(.]", hold, maxsplit=1)[0].strip()
            + ". No LinkedIn search and no new request until the person lifts it; openers the person approved may still go")


# ---------- the window and waiting requests (Rule 166) ----------

def _window() -> tuple:
    return tuple(tuple(map(int, w.split(":"))) for w in settings.linkedin()["window"])


def _wall(d: date, clock: tuple) -> datetime:
    """That time of day on the person's own clock (summer time included)."""
    return datetime(d.year, d.month, d.day, *clock, tzinfo=settings.tz())


def in_window(at: datetime = None) -> bool:
    t = (at or now()).astimezone(settings.tz())
    start, end = _window()
    return t.weekday() < 5 and start <= (t.hour, t.minute) < end


def next_window(after: datetime) -> tuple:
    """(start, end) of the first whole weekday window that starts at or after `after`."""
    t = after.astimezone(settings.tz())
    start, end = _window()
    d = t.date()
    while d.weekday() >= 5 or _wall(d, start) < t:
        d += timedelta(days=1)
    return _wall(d, start), _wall(d, end)


def due_since(p: dict):
    return parse_time(p.get("due_at") or p.get("created_at"))


def overdue_from(p: dict):
    """When a waiting request turns overdue: at the end of the first whole weekday window after it was recorded."""
    since = due_since(p)
    return next_window(since)[1] if since else None


def is_overdue(p: dict, at: datetime = None) -> bool:
    if p.get("state") != "request_due" or linkedin_hold() or connection_mode() == "off":
        return False   # nothing is late while LinkedIn work rests
    end = overdue_from(p)
    return bool(end and (at or now()) >= end)


# ---------- the ledger ----------

def load() -> dict:
    d = safe_json.load(paths.CONNECTIONS, {"schema_version": 1, "people": {}})
    d.setdefault("schema_version", 1)
    d.setdefault("people", {})
    return d


def save(d: dict) -> None:
    safe_json.atomic_save(paths.CONNECTIONS, d, backup=True)


def people(d=None) -> list:
    return list((d or load())["people"].values())


def name_key(name) -> str:
    """The key of a person whose profile address is not known yet (a waiting request only)."""
    s = text_tools.slug(name)
    return "name/" + s if s else ""


def same_company(a, b) -> bool:
    """Lenient, for a person recorded by name: an unknown company matches, and so does a name that starts the other."""
    ka, kb = text_tools.company_key(a), text_tools.company_key(b)
    return not ka or not kb or ka.startswith(kb) or kb.startswith(ka)


def interview_folder(company, pack=None):
    """interviews/<folder>/ when the company has one (Rule 84: warm, no cold request), else None."""
    if not paths.INTERVIEWS.is_dir():
        return None
    m = re.match(r"cvs/([^/]+)/", str(pack or "").replace("\\", "/"))
    names = {text_tools.company_key(company), text_tools.company_key(re.sub(r"\(.*?\)", " ", str(company or "")))}
    names |= {text_tools.company_key(m.group(1))} if m else set()
    names.discard("")
    return next((f"interviews/{f.name}/" for f in sorted(paths.INTERVIEWS.iterdir()) if f.is_dir() and text_tools.company_key(f.name) in names), None)


def planned(url=None, name=None, d=None, company=None) -> list:
    """Waiting and cancelled requests to this person: plans, not contacts."""
    key, who = norm_profile(url) if url else "", text_tools.fold(name)
    return [p for p in people(d) if p["state"] in DUE_STATES
            and ((key and p["id"] == key) or (who and text_tools.fold(p.get("name")) == who and same_company(p.get("company"), company)))]


def posting_people(d, posting, exclude=None) -> list:
    """The people asked, or waiting to be asked, about this posting."""
    return [p for p in people(d) if posting and p["id"] != exclude and p["state"] != "request_cancelled"
            and posting in (p.get("posting_url"), p.get("post_url"))]


def prior_contact(url=None, name=None, company=None) -> list:
    """Every record that this person was written to before (Rule 46): the ledger, the tracker and the approved messages.
    A name counts whatever the company, because records may spell an employer differently; the line then says so."""
    hits = []
    key, who = norm_profile(url) if url else "", text_tools.fold(name)
    for p in people():
        if p["state"] in DUE_STATES:
            continue
        by_url, by_name = bool(key and p["id"] == key), bool(who and text_tools.fold(p.get("name")) == who)
        if by_url or by_name:
            other = by_name and not by_url and company and not same_company(p.get("company"), company)
            hits.append(f"state/connections.json: {p.get('name')} ({p.get('company')}), {p['state']} since "
                        f"{local_day(p.get(STAMP[p['state']]) or p.get('created_at'))}"
                        + (f" [same name, another company than {company!r}: compare the profile address]" if other else ""))
    if who:
        import tracker
        for r in tracker.load_rows():
            contact = r.get("contact_made")
            if isinstance(contact, dict) and text_tools.fold(contact.get("who")) == who:
                hits.append(f"state/applications.json: {r.get('company')} / {r.get('position')}: {contact.get('who')} was written to "
                            f"({contact.get('channel') or 'channel not noted'}, {str(contact.get('date') or 'no date')[:10]})")
        if paths.OUTREACH_REVIEWS.is_dir():
            for f in sorted(paths.OUTREACH_REVIEWS.glob("*.json")):
                r = safe_json.load(f)
                if r.get("status") in ("approved", "sent") and text_tools.fold(r.get("to")) == who and r.get("kind") != "linkedin":
                    hits.append(f"{paths.rel(f)}: a message to {r.get('to')} ({r.get('company')}) was approved")
    return hits


# ---------- caps ----------

def counts(d=None, on: str = None) -> dict:
    on = on or settings.today()
    week_start = (date.fromisoformat(on) - timedelta(days=6)).isoformat()
    run = settings.active_run()
    since = parse_time(run["started_at"]) if run else now() - timedelta(hours=RUN_WINDOW_HOURS)
    c = {"run": 0, "day": 0, "week": 0, "openers_day": 0, "pending": 0, "replies_waiting": 0, "due": 0, "due_overdue": 0}
    for p in people(d):
        if p["state"] in DUE_STATES:
            c["due"] += p["state"] == "request_due"
            c["due_overdue"] += is_overdue(p)
            continue
        asked = p.get("requested_at")
        if asked:
            c["day"] += local_day(asked) == on
            c["week"] += week_start <= local_day(asked) <= on
            c["run"] += bool(parse_time(asked) and since and parse_time(asked) >= since)
        c["openers_day"] += bool(p.get("opener_sent_at")) and local_day(p["opener_sent_at"]) == on
        c["pending"] += p["state"] == "requested"
        c["replies_waiting"] += p["state"] == "replied"
    return c


def caps_cmd(on=None, as_json=False, kind=None) -> int:
    on = on or settings.today()
    if not settings.valid_day(on):
        print(f"REFUSED: --date {on!r} is not a day; write YYYY-MM-DD"); return 1
    caps, c, mode, hold = caps_from_config(), counts(on=on), connection_mode(), linkedin_hold()
    reached = [f"{what} {c[what]}/{caps['per_' + what]}" for what in ("run", "day", "week") if c[what] >= caps["per_" + what]]
    openers_ok = c["openers_day"] < caps["openers_per_day"] and mode != "off"
    requests_ok = not reached and not hold and mode != "off"
    allowed = {"request": requests_ok, "opener": openers_ok}.get(kind, not reached and openers_ok)
    if as_json:
        print(json.dumps({"date": on, "mode": mode, "caps": caps, "counts": c, "requests_allowed": requests_ok,
                          "openers_allowed": openers_ok, "reached": reached, "hold": hold}, ensure_ascii=False, indent=1))
        return 0 if allowed else 1
    print(f"mode {mode} · requests: run {c['run']}/{caps['per_run']}, day {c['day']}/{caps['per_day']}, week {c['week']}/{caps['per_week']} · "
          f"openers today {c['openers_day']}/{caps['openers_per_day']} · pending {c['pending']} · replies waiting {c['replies_waiting']} · "
          f"due {c['due']}" + (f" ({c['due_overdue']} overdue)" if c["due_overdue"] else ""))
    if mode == "off":
        print("LinkedIn is off (profile.json, linkedin.mode): nothing is sent there"); return 1
    if c["due"] and not hold:   # never the last line: the hook quotes the last line when a cap is reached
        print(f"{c['due']} waiting request(s) go first: python scripts/lib/connections.py due (Rule 166)")
    if hold:
        print(hold_line(hold))
    print("CAP REACHED: " + "; ".join(reached) + " (Rule 166: no more connection requests now)" if reached
          else "requests ON HOLD, openers allowed" if hold else "requests allowed")
    if not openers_ok:
        print("CAP REACHED: openers today (Rule 166: no more openers today)")
    return 0 if allowed else 1


# ---------- commands ----------

def _bad_fields(c: dict, required: tuple) -> str:
    missing = [k for k in required if not str(c.get(k) or "").strip()]
    if missing:
        return "missing " + ", ".join(missing)
    for k, allowed in (("relation", RELATIONS), ("lane", settings.lane_ids()), ("region", settings.regions())):
        if c[k] not in allowed:
            return f"{k} {c[k]!r} is not one of {', '.join(allowed)}"
    return ""


def _too_many(d, c: dict, posting) -> str:
    """Why nobody more may be asked about this posting, or ""."""
    same, cap = posting_people(d, posting), settings.linkedin()["people_per_posting"]
    if len(same) < cap or str(c.get("extra_person") or "").strip():
        return ""
    return (f"{len(same)} person(s) already asked or waiting for this posting ({'; '.join(q['name'] + ' ' + q['state'] for q in same[:3])}; Rule 166: "
            f"{cap} per posting). Another one only when the person asked for it: then add \"extra_person\": \"<their words>\" to the JSON")


def _cancelled_line(p: dict) -> str:
    return (f"a request to {p['name']} ({p['company']}) was planned and cancelled {local_day(p.get('cancelled_at'))}: {p.get('notes')}. "
            f"Only if the person wants it now: python scripts/lib/connections.py set --url {p['id']} --state request_due --note \"<their words>\"")


def _row(c: dict, key: str, state: str, ts: str, note: str = None) -> dict:
    row = {"id": key, "name": text_tools.nfc(c["name"]).strip(), "profile_url": str(c.get("profile_url") or "").strip(),
           "company": text_tools.nfc(c["company"]).strip(), "title": text_tools.nfc(c.get("title")).strip(), "relation": c["relation"],
           "lane": c["lane"], "region": c["region"], "posting_url": c.get("posting_url"), "post_url": c.get("post_url"), "pack": c.get("pack"),
           "source": c.get("source") if c.get("source") in SOURCES else "research", "state": state, "created_at": ts,
           **{stamp: None for stamp in STAMP.values()}, "opener_review": None, "draft_reply": "", "thread_excerpt": "",
           "run_id": c.get("run_id"), "notes": c.get("notes") or "", "extra_person": c.get("extra_person") or "",
           "history": [{"state": state, "at": ts, **({"note": note} if note else {})}]}
    row[STAMP[state]] = ts
    return row


@safe_json.exclusive(lambda: paths.CONNECTIONS)
def add(c: dict, state: str = "requested", reason=None) -> int:
    if state == "request_due":
        return defer(c, reason)
    if state not in STATES or state == "request_cancelled":
        print(f"REFUSED: a person cannot be added with the state {state!r}"); return 1
    bad = _bad_fields(c, ("name", "profile_url", "company", "relation", "lane", "region"))
    if bad:
        print("REFUSED: " + bad); return 1
    key = norm_profile(c["profile_url"])
    if not key.startswith("in/"):
        print(f"REFUSED: {c['profile_url']} is not the address of a LinkedIn profile (linkedin.com/in/...)"); return 1
    d = load()
    due = due_row(d, key, c["name"], c.get("company"))
    if due is not None and state == "requested":   # the waiting request went out: record it on its own row
        return mark_sent(d, due, c["profile_url"], c)
    cancelled = [p for p in planned(c["profile_url"], c["name"], d, c.get("company")) if p["state"] == "request_cancelled"]
    if cancelled:
        print("REFUSED: " + _cancelled_line(cancelled[0])); return 1
    if key in d["people"]:
        p = d["people"][key]
        print(f"exists: {p['name']} ({p['company']}), {p['state']} since {local_day(p.get(STAMP[p['state']]) or p.get('created_at'))} (Rule 46: do not contact again)")
        return 1
    prior = prior_contact(c["profile_url"], c["name"], c.get("company"))
    if prior and state == "requested":
        print("REFUSED (Rule 46): written to before:\n  " + "\n  ".join(prior[:6])); return 1
    many = _too_many(d, c, c.get("posting_url") or c.get("post_url")) if state == "requested" else ""
    if many:
        print("REFUSED: " + many); return 1
    row = _row(c, key, state, now_iso())
    d["people"][key] = row
    save(d)
    print(f"added: {row['name']} ({row['company']}, {row['relation']}) [{row['lane']}/{row['region']}] state {state}")
    return 0


@safe_json.exclusive(lambda: paths.CONNECTIONS)
def defer(c: dict, reason=None) -> int:
    """A request that cannot go now is recorded as request_due with every check a request needs; a run sends it (due)."""
    reason = str(reason or c.get("reason") or "").strip()
    posting = c.get("posting_url") or c.get("post_url")
    bad = _bad_fields({**c, "posting_url or post_url": posting, "reason": reason},
                      ("name", "company", "relation", "lane", "region", "posting_url or post_url", "reason"))
    if bad:
        print(f"REFUSED: {bad} (a waiting request names the person, the posting and why it waits)"); return 1
    url = str(c.get("profile_url") or "").strip()
    key = norm_profile(url) if url else name_key(c["name"])
    if url and not key.startswith("in/"):
        print(f"REFUSED: {url} is not the address of a LinkedIn profile (linkedin.com/in/...); leave profile_url out while it is not known"); return 1
    d = load()
    if not url and key in d["people"] and not same_company(d["people"][key].get("company"), c["company"]):
        key = name_key(f"{c['name']} {c['company']}")   # somebody else with the same name
    p = d["people"].get(key)
    if p is not None and p["state"] not in DUE_STATES:
        print(f"exists: {p['name']} ({p['company']}), {p['state']} since {local_day(p.get(STAMP[p['state']]) or p.get('created_at'))} (Rule 46: do not contact again)")
        return 1
    for p in planned(url or None, c["name"], d, c["company"]):
        since = local_day(p.get("due_at") or p.get("created_at"))
        if p["state"] == "request_cancelled":
            print("REFUSED: " + _cancelled_line(p)); return 1
        if posting in (p.get("posting_url"), p.get("post_url")):
            print(f"already due: {p['name']} ({p['company']}) since {since}, key {p['id']}"); return 0
        print(f"REFUSED: a request to {p['name']} ({p['company']}) already waits since {since} for another posting (key {p['id']}); one request per person (Rule 46)"); return 1
    prior = prior_contact(url or None, c["name"], c.get("company"))
    if prior:
        print("REFUSED (Rule 46): written to before:\n  " + "\n  ".join(prior[:6])); return 1
    warm = interview_folder(c["company"], c.get("pack"))
    if warm:
        print(f"REFUSED (Rule 84): {warm} exists, so the company is warm and gets no cold request"); return 1
    many = _too_many(d, c, posting)
    if many:
        print("REFUSED: " + many); return 1
    row = _row(c, key, "request_due", now_iso(), reason)
    row["due_reason"] = reason
    d["people"][key] = row
    save(d)
    when = "the window is open now" if in_window() else "next window " + next_window(now())[0].strftime("%a %Y-%m-%d %H:%M")
    print(f"due: {row['name']} ({row['company']}, {row['relation']}) [{row['lane']}/{row['region']}] key {key}: {reason}. "
          f"The next run takes it up (connections.py due); {when}.")
    return 0


def due_row(d, key: str, name, company=None):
    """The waiting row of this person: under the profile key, else recorded by name at the same company."""
    p = d["people"].get(key)
    if p is not None and p["state"] == "request_due":
        return p
    return next((q for q in people(d) if q["state"] == "request_due" and q["id"].startswith("name/")
                 and same_company(q.get("company"), company) and text_tools.fold(q.get("name")) == text_tools.fold(name)), None)


def mark_sent(d, p: dict, profile_url=None, fields: dict = None) -> int:
    """request_due -> requested: the waiting request went out. A row recorded by name takes the profile address now."""
    fields = fields or {}
    url = str(profile_url or p.get("profile_url") or "").strip()
    key = norm_profile(url)
    if not url or not key.startswith("in/"):
        print(f"REFUSED: give the profile the request went to: python scripts/lib/connections.py set --url {p['id']} --state requested "
              "--profile-url <linkedin.com/in/...>"); return 1
    if key != p["id"]:
        other = d["people"].get(key)
        if other is not None:
            print(f"REFUSED: {url} is in the ledger already as {other['name']} ({other['company']}), {other['state']} (Rule 46); cancel the "
                  f"waiting row: python scripts/lib/connections.py set --url {p['id']} --state request_cancelled --note \"<why>\""); return 1
        del d["people"][p["id"]]
        p["id"], p["profile_url"] = key, url
        d["people"][key] = p
    for k in ("title", "posting_url", "post_url", "pack"):
        if fields.get(k) and not p.get(k):
            p[k] = fields[k]
    ts = now_iso()
    p["state"], p["requested_at"], p["updated_at"] = "requested", ts, ts
    p.setdefault("history", []).append({"state": "requested", "at": ts, "from": "request_due"})
    save(d)
    print(f"{p['name']} ({p['company']}) request_due -> requested: the request that waited since {local_day(p.get('due_at'))} went out (Rule 166)")
    return 0


@safe_json.exclusive(lambda: paths.CONNECTIONS)
def set_state(url, state: str, **fields) -> int:
    if state not in STATES:
        print(f"REFUSED: state {state!r} is not one of {', '.join(STATES)}"); return 1
    d = load()
    p = d["people"].get(norm_profile(url))
    if p is None:
        print(f"REFUSED: nobody in the ledger has the address {url}; add the person first"); return 1
    if state not in TRANSITIONS.get(p["state"], set()) and state != p["state"]:
        print(f"REFUSED: {p['state']} -> {state} is not a step of Rule 166; from {p['state']} it goes to "
              + (", ".join(sorted(TRANSITIONS.get(p["state"], set()))) or "nothing more")); return 1
    note = str(fields.get("notes") or "").strip()
    if state == "opener_skipped" and not note:
        print('REFUSED: opener_skipped needs --note "<the words of the person who declined the opener>" (Rule 158: only the person decides that)'); return 1
    if state in DUE_STATES and state != p["state"] and not note:
        print(f'REFUSED: {state} needs --note "<why>" (Rule 166)'); return 1
    if p["state"] == "request_due" and state == "requested":
        return mark_sent(d, p, fields.get("profile_url"), fields)
    if state == "request_due" and state != p["state"]:
        p["due_reason"] = note
    if state == "opener_sent":
        problem = _opener_problem(p, fields.get("opener_review"))
        if problem:
            print("REFUSED: " + problem); return 1
    for k in ("draft_reply", "thread_excerpt"):
        if fields.get(k):
            p[k] = fields[k]
    if note:
        p["notes"] = (p["notes"] + " | " if p.get("notes") else "") + note
    ts = now_iso()
    if not (state == p["state"] and p.get(STAMP[state])):
        p[STAMP[state]] = ts
    p["state"], p["updated_at"] = state, ts
    p.setdefault("history", []).append({"state": state, "at": ts, **({"note": note} if note else {})})
    save(d)
    print(f"{p['name']} ({p['company']}) -> {state}")
    return 0


def _opener_problem(p: dict, review) -> str:
    """Why this opener may not count as sent: only a text the person approved word for word goes out (Rule 158)."""
    if not review:
        return "opener_sent needs --opener-review state/outreach-reviews/<file>.json (Rule 158)"
    f = paths.locate(review)
    if not f.is_file():
        return f"{review} does not exist (Rule 158)"
    r = safe_json.load(f)
    if r.get("status") not in ("approved", "sent") or (r.get("approval") or {}).get("approved_by") != "user":
        return f"{paths.rel(f)} is not approved by the person (Rule 158): show them the exact text and record their answer with outreach_gate.py approve"
    if text_tools.fold(r.get("to")) and text_tools.fold(r.get("to")) != text_tools.fold(p.get("name")):
        return f"{paths.rel(f)} was approved for {r.get('to')}, not for {p.get('name')} (Rule 158)"
    p["opener_review"], p["opener_hash"] = paths.rel(f), r.get("body_sha256")
    return ""


def list_cmd(state=None, lane=None, company=None, today=False, as_json=False) -> int:
    day, part, sel = settings.today(), text_tools.company_key(company), []
    for p in sorted(people(), key=lambda r: (r["state"], r.get("requested_at") or r.get("created_at") or "")):
        if (state and p["state"] != state) or (lane and p.get("lane") != lane) or (part and part not in text_tools.company_key(p.get("company"))):
            continue
        if today and not any(p.get(k) and local_day(p[k]) == day for k in STAMP.values()):
            continue
        sel.append(p)
    if as_json:
        print(json.dumps(sel, ensure_ascii=False, indent=1)); return 0
    for p in sel:
        print(f"{p['state']:<17} {local_day(p.get(STAMP[p['state']]) or p.get('created_at')):<10} [{p.get('lane')}/{p.get('region')}] {p['name']} · "
              f"{p.get('title') or p.get('relation')} · {p['company']}  {p.get('profile_url') or p['id']}")
    print(f"{len(sel)} row(s)")
    return 0


def stale_rows(days=None) -> list:
    limit = now() - timedelta(days=days or settings.linkedin()["withdraw_after_days"])
    return [p for p in people() if p["state"] == "requested" and parse_time(p.get("requested_at")) and parse_time(p["requested_at"]) <= limit]


def stale_cmd(days=None) -> int:
    out = stale_rows(days)
    for p in out:
        print(f"stale {local_day(p['requested_at'])}: {p['name']} · {p['company']}  {p['profile_url']}  -> withdraw it on LinkedIn, then: "
              f"python scripts/lib/connections.py set --url {p['profile_url']} --state withdrawn")
    print(f"{len(out)} request(s) without an answer for more than {days or settings.linkedin()['withdraw_after_days']} days")
    return 0


def check_contact(url=None, name=None, company=None) -> int:
    if not url and not name:
        print("REFUSED: check-contact needs --url or --name"); return 2
    hits = prior_contact(url, name, company)
    if hits:
        print("CONTACTED BEFORE (Rule 46): skip this person\n  " + "\n  ".join(hits[:8])); return 1
    warm = interview_folder(company) if company else None
    if warm:
        print(f"WARM COMPANY (Rule 84): {warm} exists, so nobody there gets a cold request"); return 1
    plans = planned(url, name, company=company)
    for p in plans:
        if p["state"] == "request_cancelled":
            print("CANCELLED PLAN (Rule 166): " + _cancelled_line(p)); return 1
    print("no prior contact on record")
    for p in plans:
        print(f"due (Rule 166): a request to {p['name']} ({p['company']}) waits since {local_day(p.get('due_at'))} ({p.get('due_reason')}); once it is "
              f"sent: python scripts/lib/connections.py set --url {p['id']} --state requested" + ("" if p.get("profile_url") else " --profile-url <the profile it went to>"))
    return 0


def summary(on=None) -> dict:
    """The counts of one day, for the packet."""
    day = on or settings.today()
    s = {"date": day, "requested": 0, "accepted": 0, "openers": 0, "replied": 0, "handed_over": 0, "withdrawn": 0, "pending_total": 0,
         "replies_waiting": 0, "stale": len(stale_rows()), "due_total": 0, "due_overdue": 0,
         "by_lane": {lane: {"requested": 0, "accepted": 0, "replied": 0} for lane in settings.lane_ids()}}
    for p in people():
        s["due_total"] += p["state"] == "request_due"
        s["due_overdue"] += is_overdue(p)
        s["pending_total"] += p["state"] == "requested"
        s["replies_waiting"] += p["state"] == "replied"
        for state, key in (("requested", "requested_at"), ("accepted", "accepted_at"), ("openers", "opener_sent_at"),
                           ("replied", "replied_at"), ("handed_over", "handed_over_at"), ("withdrawn", "withdrawn_at")):
            if p.get(key) and local_day(p[key]) == day:
                s[state] += 1
                if state in ("requested", "accepted", "replied") and p.get("lane") in s["by_lane"]:
                    s["by_lane"][p["lane"]][state] += 1
    return s


def packet_items(on=None) -> dict:
    """The people of section H of the review packet."""
    day = on or settings.today()

    def on_day(key):
        return [p for p in people() if p.get(key) and local_day(p[key]) == day]
    return {"replies": [p for p in people() if p["state"] == "replied"], "accepted_today": on_day("accepted_at"),
            "requested_today": on_day("requested_at"), "openers_today": on_day("opener_sent_at"), "withdrawn_today": on_day("withdrawn_at"),
            "stale": stale_rows(), "due": due_rows()}


def due_rows(d=None) -> list:
    """The waiting requests, oldest first."""
    return sorted((p for p in people(d) if p["state"] == "request_due"), key=lambda p: p.get("due_at") or p.get("created_at") or "")


def due_cmd(overdue=False, as_json=False) -> int:
    """Every waiting request with the window, the caps, a fresh Rule 46 and Rule 84 check and the two commands for each. It only lists."""
    d = load()
    caps, c, mode, hold = caps_from_config(), counts(d), connection_mode(), linkedin_hold()
    room = 0 if hold or mode == "off" else max(0, min(caps["per_" + k] - c[k] for k in ("run", "day", "week")))
    open_ = in_window()
    import day_queue
    queue = day_queue.load()["candidates"]
    items = []
    for p in due_rows(d):
        if overdue and not is_overdue(p):
            continue
        posting, end = p.get("posting_url") or p.get("post_url"), overdue_from(p)
        items.append({**{k: p.get(k) for k in ("id", "name", "company", "title", "relation", "lane", "region", "pack")},
                      "profile_url": p.get("profile_url") or None, "posting": posting, "reason": p.get("due_reason"),
                      "due_since": p.get("due_at") or p.get("created_at"), "overdue": is_overdue(p), "overdue_from": end.isoformat() if end else None,
                      "queue_stage": (queue.get(day_queue.norm_url(posting)) or {}).get("stage"),
                      "rule46": prior_contact(p.get("profile_url") or None, p["name"], p.get("company")),
                      "rule84": interview_folder(p.get("company"), p.get("pack"))})
    if as_json:
        print(json.dumps({"now_local": settings.now_local().isoformat(timespec="minutes"), "window_open": open_, "mode": mode, "hold": hold,
                          "room": room, "caps": caps, "counts": c, "due": items}, ensure_ascii=False, indent=1))
        return 0
    late = sum(i["overdue"] for i in items)
    print(f"LinkedIn requests due (Rule 166): {len(items)}" + (f", {late} overdue" if late else "") + f" · {settings.now_local():%a %Y-%m-%d %H:%M}, window "
          + ("open" if open_ else "closed (next " + next_window(now())[0].strftime("%a %H:%M") + ")") + f" · mode {mode} · "
          f"requests run {c['run']}/{caps['per_run']}, day {c['day']}/{caps['per_day']}, week {c['week']}/{caps['per_week']} · room for {room}")
    if hold:
        print(hold_line(hold) + ". Send none of the requests below; every row stays due.")
    for i in items:
        print(f"- {i['name']} · {i['title'] or i['relation']} · {i['company']} ({i['relation']}) [{i['lane']}/{i['region']}] · due since "
              f"{local_day(i['due_since'])}" + (" · OVERDUE" if i["overdue"] else ""))
        print(f"    why: {i['reason']}")
        print(f"    posting: {i['posting']}" + (f" · pack {i['pack']}" if i["pack"] else "") + (f" · queue {i['queue_stage']}" if i["queue_stage"] else ""))
        print("    profile: " + (i["profile_url"] or "not known yet: find it (the author of the post, the advert's contact line, reach.md, the team page; a LinkedIn people search last)"))
        if i["rule46"]:
            print("    Rule 46: WRITTEN TO BEFORE, do not send: " + i["rule46"][0])
        if i["rule84"]:
            print(f"    Rule 84: {i['rule84']} exists, the company is warm: do not send")
        if not hold:
            print(f"    sent:     python scripts/lib/connections.py set --url {i['id']} --state requested" + ("" if i["profile_url"] else " --profile-url <the profile it went to>"))
            print(f"    not sent: python scripts/lib/connections.py set --url {i['id']} --state request_cancelled --note \"<why>\""
                  + ("   <- this one" if (i["rule46"] or i["rule84"]) else ""))
    if items and not hold:
        if mode == "off":
            print("LinkedIn is off (profile.json, linkedin.mode): nothing is sent; the rows stay due.")
        elif not open_:
            print("The window is closed: nothing goes now; the next run inside the window takes these up.")
        elif room < len(items):
            print(f"Room for {room} now (the caps): the oldest first; the rest stay due for the next run.")
        if mode == "draft":
            print("Mode draft: show the person each name and address; they click Connect themselves and say so, then record it as sent.")
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="connections.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("add", "record a request that went out"), ("defer", "record a request that has to wait")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--json")
        p.add_argument("--json-file")
        p.add_argument("--reason")
        if name == "add":
            p.add_argument("--state", default="requested")
    p = sub.add_parser("due", help="the waiting requests")
    p.add_argument("--overdue", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("set", help="move one person to the next state")
    p.add_argument("--url", required=True)
    p.add_argument("--state", required=True)
    for opt in ("--opener-review", "--reply-text", "--reply-file", "--draft-reply-file", "--note", "--profile-url"):
        p.add_argument(opt)
    p = sub.add_parser("list", help="show people")
    for opt in ("--state", "--lane", "--company"):
        p.add_argument(opt)
    p.add_argument("--today", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("caps", help="may more requests or openers go out")
    p.add_argument("--date")
    p.add_argument("--json", action="store_true")
    p.add_argument("--for", dest="kind", choices=("request", "opener"))
    p = sub.add_parser("stale", help="requests nobody answered")
    p.add_argument("--days", type=int)
    p = sub.add_parser("check-contact", help="was this person written to before")
    for opt in ("--url", "--name", "--company"):
        p.add_argument(opt)
    for name, text in (("summary", "the counts of one day"), ("packet-items", "the people of section H")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--date")
    return ap


def _file_text(path):
    if not path:
        return None
    f = paths.locate(path)
    if not f.is_file():
        raise paths.PipelineError(f"{path} does not exist")
    return paths.read_text(f).strip()


def main(argv) -> int:
    a = parser().parse_args(argv)
    if a.cmd == "add":
        return add(paths.json_argument(a.json, a.json_file), a.state, a.reason)
    if a.cmd == "defer":
        return defer(paths.json_argument(a.json, a.json_file), a.reason)
    if a.cmd == "due":
        return due_cmd(a.overdue, a.json)
    if a.cmd == "set":
        return set_state(a.url, a.state, opener_review=a.opener_review, thread_excerpt=a.reply_text or _file_text(a.reply_file),
                         draft_reply=_file_text(a.draft_reply_file), notes=a.note, profile_url=a.profile_url)
    if a.cmd == "list":
        return list_cmd(a.state, a.lane, a.company, a.today, a.json)
    if a.cmd == "caps":
        return caps_cmd(a.date, a.json, a.kind)
    if a.cmd == "stale":
        return stale_cmd(a.days)
    if a.cmd == "check-contact":
        return check_contact(a.url, a.name, a.company)
    print(json.dumps(summary(a.date) if a.cmd == "summary" else packet_items(a.date), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    paths.run(main)
