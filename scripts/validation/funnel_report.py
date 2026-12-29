#!/usr/bin/env python3
"""The funnel (Rule 160): applied, answered, interviewed, by score, way in, contact, lane, family, region and job board.

    python scripts/validation/funnel_report.py              (the last seven days)
    python scripts/validation/funnel_report.py --day        (today)
    python scripts/validation/funnel_report.py --since 2030-01-01
    python scripts/validation/funnel_report.py --all        (everything on record; the view that tells what to do more of)
    --write saves the report as state/funnel-report-<today>.md too

It also says how many applications want their follow-up, or can be closed, in the next seven days (Rule 111).

Answered means that anything came back: a message, an interview or a rejection. An application that led to an interview
counts there for good, also when a rejection follows. The numbers come from state/applications.json, the job board from
the queue. Exit 0: printed. Exit 1: --since is not a day.
"""
import argparse
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import day_queue  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402
import tracker  # noqa: E402

APPLIED = ("submitted", "confirmed", "interview", "rejected")


def answered(r: dict) -> bool:
    return bool(r.get("reply_received") or r.get("interviewed_at")) or r.get("outcome") in ("interview", "rejected")


def interviewed(r: dict) -> bool:
    return bool(r.get("interviewed_at"))


def warm(r: dict) -> bool:
    """Somebody behind the role was found and written to; "none found" is an honest entry, but no contact (Rule 157)."""
    who = tt.fold((r.get("contact_made") or {}).get("who")) if isinstance(r.get("contact_made"), dict) else ""
    return bool(who) and who not in ("none", "none found", "nobody", "nobody found", "no contact", "n a")


def score_group(score, floor: float, lower: float) -> str:
    if score is None:
        return "no score"
    return f"{floor:g} and more" if score >= floor else f"{lower:g} up to {floor:g}" if score >= lower else f"below {lower:g}"


def boards() -> dict:
    """{address of the advert, or (company, role): the board it was found on}, from the queue."""
    out = {}
    for key, c in day_queue.load()["candidates"].items():
        out[key] = out[(tt.company_key(c.get("company")), tt.fold(c.get("role")))] = c.get("source")
    return out


def board_of(r: dict, found: dict) -> str:
    return (r.get("source") or found.get(day_queue.norm_url(r.get("url"))) or found.get((tt.company_key(r.get("company")), tt.fold(r.get("position"))))
            or "not noted")


def percent(n: int, of: int) -> str:
    return f"{round(100 * n / of)} %" if of else "0 %"


def table(title: str, rows: list, group_of, order=()) -> list:
    """One table; the groups in the given order, the others by size."""
    groups = defaultdict(list)
    for r in rows:
        groups[group_of(r)].append(r)
    if not rows:
        return []
    keys = [k for k in order if k in groups] + sorted((k for k in groups if k not in order), key=lambda k: (-len(groups[k]), str(k)))
    out = [f"## {title}", "", "| | Applied | Answered | Interviewed | Rejected | No answer, closed | Interviews of applied |", "|---|---|---|---|---|---|---|"]
    for k in keys:
        g = groups[k]
        talks = sum(map(interviewed, g))
        out.append(f"| {k} | {len(g)} | {sum(map(answered, g))} | {talks} | {sum(r.get('outcome') == 'rejected' for r in g)} | "
                   f"{sum(r.get('outcome') == 'no_response' for r in g)} | {percent(talks, len(g))} |")
    return out + [""]


def receipts_line(rows: list) -> str:
    """Applications without a receipt: nothing is wrong when no mailbox is connected, only the person's word is missing."""
    open_ = [r for r in rows if r.get("status_norm") == "submitted" and r.get("outcome") == "open"]
    if not open_:
        return ""
    names = "; ".join(f"{r.get('company')}, {r.get('position')}" for r in open_[:8]) + (" ..." if len(open_) > 8 else "")
    how = "no receipt found yet, look into the mailbox and the spam folder" if settings.mail_connected() else "waiting for your word that the receipt arrived"
    return f"- Sent, {how}: {len(open_)} ({names})"


def report(since, title: str) -> str:
    today = settings.today()
    every = [tracker.canonicalize(dict(r)) for r in tracker.load_rows()]
    rows = [r for r in every if r.get("status_norm") in APPLIED and (since is None or str(r.get("applied_at") or "") >= since)]
    n, talks = len(rows), sum(map(interviewed, rows))
    out = [f"# Funnel, {title} (written {today})", "",
           f"- Applied: **{n}** · answered: {sum(map(answered, rows))} · interviewed: **{talks}**" + (f" ({percent(talks, n)} of applied)" if n else "")]
    if n:
        out += [f"- Rejected: {sum(r.get('outcome') == 'rejected' for r in rows)} · closed without an answer: {sum(r.get('outcome') == 'no_response' for r in rows)} · "
                f"open: {sum(r.get('outcome') == 'open' for r in rows)}",
                f"- With somebody behind the role: {sum(map(warm, rows))} · without: {sum(not warm(r) for r in rows)}"]
    out += [line for line in [receipts_line(rows)] if line]
    week = (date.fromisoformat(today) + timedelta(days=7)).isoformat()
    items = tracker.due(week)
    late = sum(d["since"] <= today for d in items)
    out += [f"- To follow up or to close in the next 7 days: {len(items)}" + (f", {late} of them now (python scripts/lib/tracker.py due)" if late else ""), ""]
    floor, lower = settings.fit_floor(), settings.your_call_floor()
    found, names = boards(), {lane["id"]: lane["name"] for lane in settings.lanes()}
    out += table("By score", rows, lambda r: score_group(r.get("score"), floor, lower), [score_group(s, floor, lower) for s in (10, floor - 0.01 if floor > lower else 10, -1, None)])
    out += table("By way in", rows, lambda r: str(r.get("route")).replace("_", " "))
    out += table("Somebody behind the role", rows, lambda r: "written to" if warm(r) else "nobody found", ["written to", "nobody found"])
    out += table("By lane (Rule 165)", rows, lambda r: names.get(r.get("lane"), r.get("lane")), list(names.values()))
    out += table("By role family", rows, lambda r: r.get("role_family"))
    out += table("By region (Rule 169)", rows, lambda r: r.get("region"), settings.regions())
    out += table("By job board (Rule 168)", rows, lambda r: board_of(r, found))
    out += table("By application system", rows, lambda r: r.get("ats_norm"))
    if 0 < n < 20:
        out += [f"{'One application says' if n == 1 else f'{n} applications say'} little: read the tables as a hint, not as a result.", ""]
    return "\n".join(out).rstrip() + "\n"


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="funnel_report.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    span = ap.add_mutually_exclusive_group()
    span.add_argument("--since", metavar="YYYY-MM-DD")
    span.add_argument("--day", action="store_true", help="today")
    span.add_argument("--all", action="store_true", help="everything on record")
    ap.add_argument("--write", action="store_true", help="save it in state/ too")
    a = ap.parse_args(argv)
    today = settings.today()
    if a.since and not settings.valid_day(a.since):
        print(f"REFUSED: --since {a.since!r} is not a day; write YYYY-MM-DD")
        return 1
    since = None if a.all else today if a.day else a.since or (date.fromisoformat(today) - timedelta(days=7)).isoformat()
    text = report(since, "everything on record" if since is None else "today" if a.day else f"since {since}")
    print(text, end="")
    if a.write:
        path = paths.STATE / f"funnel-report-{today}.md"
        safe_json.atomic_write_text(path, text)
        print(f"\nwritten: {paths.rel(path)}")
    return 0


if __name__ == "__main__":
    paths.run(main)
