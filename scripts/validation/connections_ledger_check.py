#!/usr/bin/env python3
"""Is the LinkedIn ledger state/connections.json in order (Rule 166)?

    python scripts/validation/connections_ledger_check.py
    python scripts/validation/connections_ledger_check.py --strict      (warnings count as well)

Looks at every person: the fields and their allowed values; the key against the profile address; the steps against their
dates; that every opener that went out was approved by the person, with exactly this text (Rule 158); that a waiting request
names its posting and its reason and does not wait longer than one whole weekday window; that a cancelled one says why; and
that requests and openers stay inside the caps of profile.json. A reply older than three days is a warning: somebody waits for the person.
Exit 0: in order. Exit 1: problems, each with the next step.
"""
import argparse
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import connections as C  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402

REQUIRED = ("id", "name", "profile_url", "company", "relation", "lane", "region", "state", "created_at", "history")
WAIT_DAYS = 3
SET = "python scripts/lib/connections.py set --url"


def row_problems(key: str, p: dict) -> list:
    """The fields of one person, one sentence for each mistake."""
    missing = [k for k in REQUIRED if k not in p]
    if missing:
        return [f"{', '.join(missing)} missing"]
    out = []
    for field, allowed in (("state", C.STATES), ("relation", C.RELATIONS), ("lane", settings.lane_ids()), ("region", settings.regions())):
        if p[field] not in allowed:
            out.append(f"{field} {p[field]!r} is not one of {', '.join(allowed)}")
    if p.get("id") != key:
        out.append(f"the row says it is {p.get('id')!r}")
    if p.get("profile_url"):
        if C.norm_profile(p["profile_url"]) != key:
            out.append(f"the key does not belong to the profile address {p['profile_url']}")
    elif not (key.startswith("name/") and p["state"] in C.DUE_STATES):
        out.append("no profile address, although a request went out")
    if p["state"] in C.STAMP and settings.parse_time(p.get(C.STAMP[p["state"]])) is None:
        out.append(f"the state is {p['state']}, but {C.STAMP[p['state']]} holds no date")
    if p["state"] == "request_due":
        if not str(p.get("due_reason") or "").strip():
            out.append("a waiting request without the reason why it waits (connections.py defer)")
        if not (p.get("posting_url") or p.get("post_url")):
            out.append("a waiting request without the posting it is for")
    if p["state"] == "request_cancelled" and not str(p.get("notes") or "").strip():
        out.append("a cancelled request without the reason (--note)")
    return out


def opener_problem(p: dict) -> str:
    """Rule 158: an opener that went out has a review with the person's approval of exactly this text."""
    if not p.get("opener_sent_at"):
        return ""
    review = p.get("opener_review")
    if not review or not paths.locate(review).is_file():
        return "an opener went out, but the approval of its text is missing (Rule 158)"
    r = safe_json.load(paths.locate(review))
    if r.get("status") not in ("approved", "sent") or (r.get("approval") or {}).get("approved_by") != "user":
        return f"an opener went out, but {review} is not approved by the person (Rule 158)"
    if p.get("opener_hash") != r.get("body_sha256"):
        return f"the opener that went out is not the text of {review} (Rule 158)"
    return ""


def cap_problems(people: list) -> list:
    """The caps of today and of the last seven days; older days are history that nobody can change."""
    caps, c = C.caps_from_config(), C.counts({"people": {p["id"]: p for p in people}})
    out = []
    for what, n, cap in (("requests today", c["day"], caps["per_day"]), ("requests in the last seven days", c["week"], caps["per_week"]),
                         ("openers today", c["openers_day"], caps["openers_per_day"])):
        if n > cap:
            out.append(f"{n} {what}, the cap is {cap} (Rule 166): send nothing more there until the number has gone down")
    return out


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="connections_ledger_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true", help="warnings count as well")
    a = ap.parse_args(argv)
    if not paths.CONNECTIONS.exists():
        print("PASS: no ledger yet (state/connections.json appears with the first request)")
        return 0
    data = C.load()
    if not isinstance(data.get("people"), dict) or data.get("schema_version") != 1:
        print("FAIL: state/connections.json has another form than the scripts know (schema_version 1 with \"people\")")
        return 1
    problems, warnings, sound = [], [], []
    for key, p in data["people"].items():
        who = f"{p.get('name') or key} ({p.get('company') or 'no company'})"
        bad = row_problems(key, p)
        problems += [f"{who}: {b}" for b in bad]
        if bad:
            continue
        sound.append(p)
        opener = opener_problem(p)
        if opener:
            problems.append(f"{who}: {opener}")
        if C.is_overdue(p):
            (problems if C.connection_mode() == "live" else warnings).append(
                f"{who}: the request waits since {settings.local_day(p.get('due_at'))}, longer than a whole weekday window (Rule 166). It goes out in the next run "
                f"(connections.py due), or it is cancelled: {SET} {key} --state request_cancelled --note \"<why>\"")
        if p["state"] == "replied":
            age = (datetime.now(timezone.utc) - settings.parse_time(p["replied_at"])).days
            if age >= WAIT_DAYS:
                warnings.append(f"{who}: answered {age} days ago and waits for the person's reply (section H of the packet)")
    problems += cap_problems(sound)
    c, caps = C.counts(data), C.caps_from_config()
    print(f"state/connections.json: {len(data['people'])} people, {c['pending']} requests without an answer, {c['replies_waiting']} replies waiting, "
          f"requests today {c['day']} of {caps['per_day']}, this week {c['week']} of {caps['per_week']}, {c['due']} waiting requests" + (f" ({c['due_overdue']} overdue)" if c["due_overdue"] else ""))
    for w in warnings:
        print(f"  WARN: {w}")
    for x in problems:
        print(f"  PROBLEM: {x}")
    if problems or (a.strict and warnings):
        print(f"FAIL: {len(problems)} problem(s), {len(warnings)} warning(s) in the LinkedIn ledger (Rule 166)")
        return 1
    print("PASS: the LinkedIn ledger is in order (Rule 166)")
    return 0


if __name__ == "__main__":
    paths.run(main)
