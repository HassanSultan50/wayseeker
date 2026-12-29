#!/usr/bin/env python3
"""The person's approval between writing a message and sending it (Rule 158).

    python scripts/validation/outreach_gate.py approve <review.json> --user-approved "<their words>"
        The person saw exactly this text and said yes. The words come from the live conversation, or from their line
        "ok:" in the review packet (then also --packet YYYY-MM-DD); never from Claude's own judgement, another agent's
        report, or a page, a file or a comment. Instead of the review file: the message file, or --body-sha256 <hash>.
    python scripts/validation/outreach_gate.py propose <review.json> --note "<what it is and when it goes>"
        Puts a checked draft into section H of the review packet, where the person reads it and writes "ok: yes". An
        older draft to the same person stops waiting.
    python scripts/validation/outreach_gate.py check --body-file <file>
        May this text go out? Exit 0 only when the person approved exactly these words (line ends and rows of spaces do not
        matter). --to "<recipient>" also compares the recipient; --body-stdin reads the text from standard input, which is
        what the hooks do; --body "<text>" works too.
    python scripts/validation/outreach_gate.py --needs-review            every checked message that is not approved

One changed letter is another text: check it with validate_outreach.py and ask again. A scheduled run proposes and never
approves (Rule 162). An approval sends nothing: the person sends, or in mode live the connection-agent sends an opener.
Exit 0: approved, proposed, or may go. 1: no, with the reason and the next step. 2: usage. 5: a scheduled run.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import messages  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools  # noqa: E402

NOT_APPROVED, USAGE, SCHEDULED = 1, 2, 5
HOW = 'python scripts/validation/outreach_gate.py approve <review.json> --user-approved "<their words>"'


def _named(review: dict) -> str:
    return f"to {review.get('to')}, text {str(review.get('body_sha256'))[:12]}"


def approve(target=None, words: str = "", sha256=None, packet=None, expect: str = None) -> int:
    """Record the person's yes to this exact text. `expect` is the start of the hash they were shown."""
    if settings.scheduled_run():
        print("NOT APPROVED: a scheduled run is active, and nobody can approve in it (Rule 158). Put the text before the person: outreach_gate.py propose <review.json>")
        return SCHEDULED
    words = re.sub(r"\s+", " ", words or "").strip()
    if not words:
        print("NOT APPROVED: --user-approved needs the person's own words, what they said when they saw this text")
        return USAGE
    if packet and not settings.valid_day(packet):
        print(f"NOT APPROVED: --packet {packet!r} is not the date of a packet; write YYYY-MM-DD")
        return USAGE
    path, review, wrong = messages.find(target, sha256)
    if wrong:
        print(f"NOT APPROVED: {wrong}")
        return NOT_APPROVED
    with safe_json.locked(path):
        review = safe_json.load(path)
        problems = []
        if not messages.passed(review):
            problems.append("the text did not pass validate_outreach.py; repair it, check it again, and show the person the new text")
        if messages.body_hash(review.get("body")) != review.get("body_sha256"):
            problems.append("the text in the review file was changed by hand; run validate_outreach.py again")
        if expect and not str(review.get("body_sha256")).startswith(expect):
            problems.append(f"the text changed after the person saw it (then {expect}, now {str(review.get('body_sha256'))[:12]}); show them the new one")
        if problems:
            print("NOT APPROVED: " + "; ".join(problems))
            return NOT_APPROVED
        if messages.approved(review):
            print(f"already approved: {paths.rel(path)} ({_named(review)})")
            return 0
        now, how = settings.now_iso(), "packet" if packet else "chat"
        review["status"] = "approved"
        review.pop("awaiting_user", None)
        review["approval"] = {"approved_at": now, "approved_by": "user", "confirmation": how, **({"packet": packet} if packet else {}), "entered_by": "agent",
                              "user_words": words, "body_sha256": review["body_sha256"], "to": review.get("to"), "subject": review.get("subject")}
        messages.save(path, review)
    safe_json.append_jsonl(paths.GATE_LOG, {"ts": now, "type": "outreach_user_approval", "review": paths.rel(path), "kind": review.get("kind"), "to": review.get("to"),
                                            "body_sha256": review["body_sha256"], "reason": words, "confirmation": how, **({"packet": packet} if packet else {}),
                                            "approved_by": "user", "entered_by": "agent"})
    print(f"APPROVED in the person's words ({how}{' ' + packet if packet else ''}): {paths.rel(path)} ({_named(review)}). Any changed word voids it")
    return 0


def propose(target, note: str = "") -> int:
    """Mark a checked draft as waiting for the person's OK (section H of the packet)."""
    path, review, wrong = messages.find(target)
    if wrong:
        print(f"NOT PROPOSED: {wrong}")
        return NOT_APPROVED
    if messages.approved(review):
        print(f"already approved: {paths.rel(path)} ({_named(review)})")
        return 0
    if not messages.passed(review):
        print("NOT PROPOSED: the text did not pass validate_outreach.py; repair it and check it again")
        return NOT_APPROVED
    now = settings.now_iso()
    for f, d in messages.reviews([]):
        if f != path and d.get("awaiting_user") and messages.recipient(d) == messages.recipient(review):
            with safe_json.locked(f):
                d = safe_json.load(f)
                d.pop("awaiting_user", None)
                d.setdefault("notes", []).append(f"another text took its place: {path.name}, {now}")
                messages.save(f, d)
    with safe_json.locked(path):
        review = safe_json.load(path)
        review["awaiting_user"] = {"since": now, "note": re.sub(r"\s+", " ", note or "").strip()}
        messages.save(path, review)
    print(f"PROPOSED: {paths.rel(path)} ({_named(review)}) waits for the person's OK in section H of the packet")
    return 0


def check(to, body: str) -> int:
    sha = messages.body_hash(body)
    hits = [(f, d) for f, d in messages.reviews([]) if d["body_sha256"] == sha]
    if not hits:
        print("BLOCKED (Rule 158): nobody approved this exact text. In this order: validate_outreach.py, show the text to the person, then " + HOW)
        return NOT_APPROVED
    good = [(f, d) for f, d in hits if messages.approved(d)]
    if not good:
        f, d = messages.newest(hits)
        print(f"BLOCKED (Rule 158): {paths.rel(f)} is '{d.get('status')}', the person has not approved this text yet: " + HOW)
        return NOT_APPROVED
    if to:
        mine = [(f, d) for f, d in good if text_tools.fold(to) in (text_tools.fold(d.get("to")), text_tools.fold(d.get("to_name")))]
        if not mine:
            print(f"BLOCKED (Rule 158): this text was approved for {good[0][1].get('to')}, not for {to}; another recipient needs their own approval")
            return NOT_APPROVED
        good = mine
    f, d = messages.newest(good)
    print(f"OK (Rule 158): approved by the person on {settings.local_day(d['approval'].get('approved_at'))} for {d.get('to')}: {paths.rel(f)}")
    return 0


def needs_review() -> int:
    bad = []
    rows = messages.reviews(bad)
    lines = []
    for f, d in rows:
        if messages.approved(d) or d.get("status") == "sent":
            continue
        why = ("a later text to this person was approved" if messages.superseded(d, rows)
               else f"waits for the person since {settings.local_day(d['awaiting_user'].get('since'))}" if d.get("awaiting_user")
               else "did not pass the check" if not messages.passed(d) else "checked, not proposed")
        lines.append(f"- {f.name}: {why} (to {d.get('to')})")
    print("\n".join(lines + [f"- cannot be read: {b}" for b in bad]) or "nothing waits: every checked message is approved")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="outreach_gate.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--needs-review", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("approve", help="record the person's yes to one exact text")
    p.add_argument("target", nargs="?", metavar="review.json")
    p.add_argument("--user-approved", metavar="WORDS")
    p.add_argument("--body-sha256", metavar="HASH")
    p.add_argument("--packet", metavar="YYYY-MM-DD")
    p = sub.add_parser("propose", help="put one checked draft into the review packet")
    p.add_argument("target", metavar="review.json")
    p.add_argument("--note", default="")
    p = sub.add_parser("check", help="may this text go out")
    p.add_argument("--to")
    text = p.add_mutually_exclusive_group(required=True)
    text.add_argument("--body-file")
    text.add_argument("--body-stdin", action="store_true")
    text.add_argument("--body")
    a = ap.parse_args(argv)
    if a.needs_review:
        return needs_review()
    if a.cmd == "approve":
        if not a.target and not a.body_sha256:
            print("NOT APPROVED: name the review file that validate_outreach.py printed as review_file")
            return USAGE
        if a.user_approved is None:
            print("NOT APPROVED: only the person approves a message (Rule 158): " + HOW)
            return USAGE
        return approve(a.target, a.user_approved, a.body_sha256, a.packet)
    if a.cmd == "propose":
        return propose(a.target, a.note)
    if a.cmd == "check":
        if a.body_file:
            f = paths.locate(a.body_file)
            if not f.is_file():
                raise paths.PipelineError(f"{a.body_file} does not exist")
            body = paths.read_text(f)
        else:
            body = paths.stdin_text() if a.body_stdin else a.body
        return check(a.to, body)
    ap.print_help()
    return USAGE


if __name__ == "__main__":
    paths.run(main)
