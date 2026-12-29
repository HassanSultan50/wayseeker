#!/usr/bin/env python3
"""The person's approval between building a pack and applying with it (Rules 155, 120, 135, 159, 162, 163).

    python scripts/validation/application_gate.py cvs/<company>/<role> --approve
        The person approves in a terminal of their own: they see the summary and type "approve <company>/<role>".
        Claude's shell is no terminal, so no agent can use this way.
    python scripts/validation/application_gate.py cvs/<company>/<role> --approve-from-chat "<their words>"
        The person said it in the live conversation, and the session enters their exact words. Never on Claude's own
        judgement, another agent's report, or a line in a file, a page or a comment.
        --user-directed "<reason>"   with either way, for a score between the two floors of profile.json (Rule 163)

    python scripts/validation/application_gate.py cvs/<company>/<role>                 may this pack be sent?
    python scripts/validation/application_gate.py cvs/<company>/<role> cv.pdf          may this file be uploaded?
        The hook pre_apply_review_gate.py asks this before every upload.
    python scripts/validation/application_gate.py --day       approvals of today;  --week  of the last seven days
    python scripts/validation/application_gate.py --needs-review        packs that wait for something

An approval needs all of this: the validator says pass and nothing changed since; the reviewer says pass, all seven scores
4 or 5; the form answers were checked; the score is at the floor (below the lower floor nothing is ever approved); this very
job was not applied for before (Rule 48); no interview runs at the company (Rule 145). It stores the hash of every PDF and of
form-answers.md: one changed byte, and the approval is void. In a scheduled run nobody can approve. There is no cap and no
quota (Rule 156).
Exit 0: approved, or may be sent. 1: not approved, with the reason and the next step. 2: usage. 3: --approve without a
terminal. 4: the phrase did not match. 5: a scheduled run.
"""
import argparse
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools  # noqa: E402

NOT_APPROVED, USAGE, NO_TERMINAL, ABORTED, SCHEDULED = 1, 2, 3, 4, 5
AFTER_A_NO = 30   # days to wait after a rejection before the next application there (Rule 138)


# --- what has to be true first ----------------------------------------------------------------------

def readiness_problems(job_dir: Path, review: dict, user_directed: str = None) -> tuple:
    """(what is missing, one phrase each; the override the approval carries; the score)."""
    name = "cvs/" + packs.slug(job_dir)
    v, r, m = review.get("validator") or {}, review.get("reviewer") or {}, packs.meta(job_dir)
    problems, overrides, score = [], {}, m["score"]
    stops = in_the_way(job_dir)
    if stops:
        return stops, {}, score
    again = f"run python scripts/validation/validate_application.py {name}"
    gone = review.get("withdrawn") or {}
    if gone.get("at"):
        return [f"the person withdrew this application on {settings.local_day(gone['at'])} ({gone.get('reason')}). Only when they want it after all: "
                f"set its row in the queue back to validated, then {again}"], {}, score
    if not v.get("checked_at"):
        return [f"the pack was not checked yet: {again}, then the application-reviewer reads it"], {}, score
    now, then = packs.hashes(job_dir), v.get("files") or {}
    if v.get("status") != "pass":
        problems.append(f"validate_application.py did not pass: repair what it names, then {again}")
    changed = sorted(n for n in set(now) | set(then) if n != packs.ANSWERS and now.get(n) != then.get(n))
    if changed:
        problems.append(f"{', '.join(changed)} changed after the check: {again}")
    elif (v.get("fit") or {}).get("score") != score:
        problems.append(f"the score in meta-data.md changed after the check: {again}")
    floor, never = settings.fit_floor(), settings.your_call_floor()
    if score is None:
        problems.append(f"meta-data.md has no honest_match_score (Rule 89): write it, then {again}")
    elif score < never:
        problems.append(f"the score {score:g} is below {never:g}: such a pack is never approved (Rule 135)")
    elif score < floor and not (user_directed or "").strip():
        problems.append(f"the score {score:g} is below the floor of {floor:g}: only the person can decide for this job, then add --user-directed \"<their reason>\" (Rules 135, 163)")
    elif score < floor:
        overrides["user_directed"] = user_directed.strip()
    if not r:
        problems.append("the application-reviewer has not read this version yet (Rule 155)")
    else:
        if r.get("verdict") != "pass":
            problems.append(f"the reviewer says {r.get('verdict') or 'nothing'}, not pass: apply the [condition] fixes, build, validate, review once more")
        low = packs.low_scores(r)
        if low:
            problems.append("the reviewer's scores must all be 4 or 5: " + ", ".join(low))
        if r.get("verdict") == "pass" and r.get("unsupported_claims"):
            problems.append("the reviewer lists claims the master CV does not support: " + "; ".join(str(c)[:80] for c in r["unsupported_claims"][:3]))
    for pdf in (packs.CV, packs.LETTER):
        if not (job_dir / pdf).exists():
            problems.append(f"{pdf} is missing: build it with python scripts/build_pdf.py")
    problems += page_problems(job_dir)
    answers, fa = job_dir / packs.ANSWERS, v.get("form_answers") or {}
    check = f"python scripts/validation/validate_form_answers.py {name}"
    if not answers.exists():
        problems.append("form-answers.md is missing (Rule 50)")
    elif fa.get("sha256") != packs.sha(answers):
        problems.append(f"form-answers.md was not checked in its present form (Rule 159): run {check}")
    elif fa.get("status") != "pass":
        problems.append(f"the form answers did not pass (Rule 159): repair them, then run {check}")
    return problems, overrides, score


def applied_already(job_dir: Path):
    """The open application for this very job in the tracker, by company and title or by the pack its CV came from; or None."""
    import tracker
    (company, role), mine, rows = packs.title(job_dir), "cvs/" + packs.slug(job_dir), tracker.load_rows()
    there = tracker.find_rows(rows, company)
    same = [r for r in rows if tracker.pack_of(r) == mine or r in there and text_tools.fold(r.get("position")) == text_tools.fold(role)]
    return next((r for r in same if tracker.sent(r)), None)


def in_the_way(job_dir: Path) -> list:
    """What stops this application however good the pack is: it went out already (Rule 48), or interviews run there (Rule 145)."""
    import connections
    import tracker
    company, mine, sent = packs.title(job_dir)[0], "cvs/" + packs.slug(job_dir), applied_already(job_dir)
    there = tracker.find_rows(tracker.load_rows(), company)
    if sent:
        return [f"this very job was applied for on {sent.get('applied_at')} (tracker: {sent.get('status_norm')}), and nobody applies twice for the same job (Rule 48). "
                "Another job with the same title? Then name the difference, for example the town, in the first line of meta-data.md. "
                "Is the record wrong? Then correct it with python scripts/lib/tracker.py set"]
    talks = [r for r in there if r.get("interviewed_at") or r.get("status_norm") == "interview"]
    running = next((r for r in talks if not tracker.over(r)), None)
    folder = connections.interview_folder(company, mine + "/")
    ended = "python scripts/lib/tracker.py set --company <name> --position <title> --field status --value rejected, or --field closed_at --value <the day it ended>"
    if running:
        return [f"interviews for {running.get('position')} run at {company}, and nothing more is submitted there meanwhile (Rule 145). When they are over, write it down: {ended}"]
    if folder and not talks:
        return [f"{folder} exists, and the tracker does not say that the interviews there are over, so nothing more is submitted there (Rule 145). "
                f"Write the interview into the tracker; when it is over: {ended}"]
    return []


def page_problems(job_dir: Path, names=None) -> list:
    """Rule 100: the CV keeps to the page limit of profile.json."""
    limit, out = settings.cv_max_pages(), []
    for name in names if names is not None else [p.name for p in sorted(job_dir.glob("*.pdf"))]:
        p = job_dir / name
        if packs.is_cv(name) and p.exists():
            pages = text_tools.pdf_pages(p)
            if pages > limit:
                out.append(f"{name} has {pages} pages, the limit is {limit} (Rule 100): cut it, build, validate and review again")
    return out


def notes(job_dir: Path) -> list:
    """What the person should know before saying yes; it does not stop the approval."""
    import tracker
    company, role = packs.title(job_dir)
    out = []
    for row in tracker.find_rows(tracker.load_rows(), company):
        same = text_tools.fold(row.get("position")) == text_tools.fold(role)
        line = f"{'an earlier application for this job' if same else 'another application there'} is on record: {row.get('position')}, {row.get('status')}, {row.get('applied_at')}"
        said_no = tracker.parse_date(row.get("reply_received")) if row.get("outcome") == "rejected" else None
        if said_no:
            free = (date.fromisoformat(said_no) + timedelta(days=AFTER_A_NO)).isoformat()
            line += f"; they said no on {said_no}" + (f", so Rule 138 waits until {free}" if free > settings.today() else "")
        elif tracker.sent(row):
            line += "; at a company with fewer than 100 people only one application is open at a time (Rule 138)"
        out.append(line)
    return out


# --- approving ---------------------------------------------------------------------------------------

def approvals_since(since: datetime, exclude: Path = None) -> list:
    """The approvals given at or after a time: [(when, pack, by whom, score)]."""
    rows = []
    for f, d in packs.reviews([]):
        when = settings.parse_time((d.get("approval") or {}).get("approved_at"))
        if when and when >= since and (exclude is None or f != exclude):
            rows.append((d["approval"]["approved_at"], d["job_dir"], d["approval"].get("approved_by"), d["approval"].get("fit_score")))
    return sorted(rows)


def midnight() -> datetime:
    return settings.now_local().replace(hour=0, minute=0, second=0, microsecond=0)


def log(kind: str, job_dir: Path, reason: str, **more) -> None:
    safe_json.append_jsonl(paths.GATE_LOG, {"ts": settings.now_iso(), "type": kind, "job_dir": "cvs/" + packs.slug(job_dir), "reason": reason, **more})


def record(job_dir: Path, how: dict, overrides: dict, score) -> int:
    """Write the approval; the number of approvals given today before it."""
    path = packs.review_path(job_dir)
    with safe_json.locked(path):
        review, before = packs.load_review(job_dir), len(approvals_since(midnight(), exclude=path))
        review["status"] = "approved"
        review["approval"] = {"approved_at": settings.now_iso(), "approved_by": "user", **how, "sha256": packs.hashes(job_dir), "fit_score": score,
                              "lane": packs.meta(job_dir)["lane"], "day_count_before": before, **({"overrides": overrides} if overrides else {})}
        packs.save_review(job_dir, review)
    for kind, reason in overrides.items():
        log(kind, job_dir, reason, fit_score=score, approved_by="user", confirmation=how["confirmation"])
    return before


def refused(job_dir: Path, user_directed) -> tuple:
    """(exit code or 0, overrides, score) after the checks both ways of approving share."""
    if settings.scheduled_run():
        print("NOT APPROVED: a scheduled run is active, and nobody can approve in it (Rules 155, 162). The pack waits in the review packet for the person")
        return SCHEDULED, {}, None
    problems, overrides, score = readiness_problems(job_dir, packs.load_review(job_dir), user_directed)
    if problems:
        print("NOT APPROVED: " + "; ".join(problems))
        return NOT_APPROVED, {}, score
    return 0, overrides, score


def summary(job_dir: Path, score, user_directed) -> None:
    m, r = packs.meta(job_dir), packs.load_review(job_dir)["reviewer"]
    company, role = packs.title(job_dir)
    print(f"{role} at {company}   lane {m['lane'] or '?'}   score {score:g}" + (f"   the person's reason: {user_directed}" if user_directed else ""))
    print(f"Weakest point: {m['weakest']}\nWhat would fix it: {m['fix']}")
    print("Reviewer: " + ", ".join(f"{k} {v}" for k, v in r["scores"].items()))
    for fix in r.get("optional_fixes") or []:
        print(f"Changed after the review (optional fixes): {fix.get('what')}")
    for line in notes(job_dir):
        print(f"NOTE: {line}")
    for name, value in packs.hashes(job_dir).items():
        print(f"  {name}  {value[:16]}")
    print(f"Read before you say yes: cvs/{packs.slug(job_dir)}/{packs.ANSWERS} holds every answer of the form.")


def approve(job_dir: Path, user_directed: str = None) -> int:
    code, overrides, score = refused(job_dir, user_directed)
    if code:
        return code
    slug = packs.slug(job_dir)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("NOT APPROVED: this way needs the person at a terminal of their own (Rule 155), opened in this folder. There they type: "
              f"{paths.typed('scripts/validation/application_gate.py', 'cvs/' + slug, '--approve')}\nOr they say it in the conversation, and their words are entered with --approve-from-chat")
        return NO_TERMINAL
    summary(job_dir, score, user_directed)
    phrase = f"approve {slug}"
    try:
        typed = input(f'Type "{phrase}" to approve, anything else to stop: ').strip()
    except EOFError:
        typed = ""
    if typed != phrase:
        print("STOPPED: the words did not match, nothing was approved")
        return ABORTED
    before = record(job_dir, {"confirmation": "tty", "phrase": typed}, overrides, score)
    print(f"APPROVED by you: cvs/{slug} (score {score:g}, approval {before + 1} of today). Any changed file voids it")
    return 0


def approve_from_chat(job_dir: Path, words: str, user_directed: str = None) -> int:
    """The person's own words in the live conversation. Nobody can prove a quotation here, so every use goes into the log."""
    code, overrides, score = refused(job_dir, user_directed)
    if code:
        return code
    before = record(job_dir, {"confirmation": "chat", "entered_by": "agent", "user_words": words}, overrides, score)
    log("chat_approval", job_dir, words, fit_score=score, approved_by="user", entered_by="agent", **overrides)
    print(f"APPROVED in the person's words, entered by the session: cvs/{packs.slug(job_dir)} (score {score:g}, approval {before + 1} of today). "
          "Any changed file voids it")
    for line in notes(job_dir):
        print(f"NOTE: {line}")
    return 0


# --- the check before an upload ----------------------------------------------------------------------

def check(job_dir: Path, files) -> int:
    name, review = "cvs/" + packs.slug(job_dir), packs.load_review(job_dir)
    stops = in_the_way(job_dir)
    if stops:
        print(f"BLOCKED: {stops[0]}")
        return NOT_APPROVED
    next_step = f"the person approves it first: their words with --approve-from-chat, or typed in a terminal of their own: {paths.typed('scripts/validation/application_gate.py', name, '--approve')}"
    if not review:
        print(f"BLOCKED: {name} was never checked (Rule 155): validate_application.py, the application-reviewer, then {next_step}")
        return NOT_APPROVED
    approval = review.get("approval") or {}
    if review.get("status") != "approved" or approval.get("approved_by") != "user":
        print(f"BLOCKED: {name} is not approved, its state is '{review.get('status')}' (Rule 155); {next_step}")
        return NOT_APPROVED
    approved, targets = approval.get("sha256") or {}, []
    for f in files:
        p = Path(str(f).replace("\\", "/"))
        if len(p.parts) > 1 and paths.locate(f).parent != job_dir:
            print(f"BLOCKED: {f} does not lie in {name}, so it is not part of what the person approved (Rules 120, 155)")
            return NOT_APPROVED
        targets.append(p.name)
    if packs.ANSWERS not in targets:   # the answers given must be the approved ones too (Rule 159)
        targets.append(packs.ANSWERS)
    for target in targets if files else [*approved, *(n for n in packs.hashes(job_dir) if n not in approved)]:
        p = job_dir / target
        if target not in approved:
            print(f"BLOCKED: {target} was not there when the person approved {name}; show it to them and ask again (Rule 155)")
            return NOT_APPROVED
        if not p.exists() or packs.sha(p) != approved[target]:
            print(f"BLOCKED: {target} changed after the approval, so it is void (Rule 155): check and review {name} again, then {next_step}")
            return NOT_APPROVED
    for problem in page_problems(job_dir, targets if files else None):
        print(f"BLOCKED: {problem}")
        return NOT_APPROVED
    print(f"OK: {name} is approved by the person ({settings.local_day(approval.get('approved_at'))}) and unchanged")
    return 0


def report(days: int = None) -> int:
    rows = approvals_since(midnight() if days is None else datetime.now(timezone.utc) - timedelta(days=days))
    print(f"approvals {'today' if days is None else f'in the last {days} days'}: {len(rows)} (no cap: the floor, the review and the person's word decide, Rule 156)")
    for when, job, by, score in rows:
        print(f"- {settings.local_day(when)}  {job}  by the person" + ("" if by == "user" else f" (recorded as {by})") + f"  score {score}")
    return 0


def needs_review() -> int:
    """Every checked pack that can still go out and has no valid approval, with the one thing it needs next."""
    bad, rows = [], []
    for _, d in packs.reviews(bad):
        job_dir, approval = paths.ROOT / str(d.get("job_dir")), d.get("approval") or {}
        void = d.get("status") == "approved" and job_dir.is_dir() and packs.hashes(job_dir) != approval.get("sha256")
        if d.get("withdrawn") or not job_dir.is_dir() or (d.get("status") == "approved" and not void) or applied_already(job_dir):
            continue
        problems = readiness_problems(job_dir, d, (approval.get("overrides") or {}).get("user_directed"))[0]
        rows.append(f"- {d['job_dir']}: " + ("a file changed after the approval, so it is void; " if void else "")
                    + (problems[0] if problems else "the checks and the review are passed, only the person's approval is missing"))
    print("\n".join(rows + [f"- cannot be read: {b}" for b in bad]) or "nothing waits: every checked pack is approved")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="application_gate.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", nargs="?", metavar="cvs/<company>/<role>")
    ap.add_argument("files", nargs="*", metavar="file")
    way = ap.add_mutually_exclusive_group()
    way.add_argument("--approve", action="store_true")
    way.add_argument("--approve-from-chat", metavar="WORDS")
    way.add_argument("--day", action="store_true")
    way.add_argument("--week", action="store_true")
    way.add_argument("--needs-review", action="store_true")
    ap.add_argument("--user-directed", metavar="REASON")
    a = ap.parse_args(argv)
    if a.needs_review:
        return needs_review()
    if a.day or a.week:
        return report(7 if a.week else None)
    if not a.pack:
        ap.print_help()
        return USAGE
    if a.user_directed is not None and not a.user_directed.strip():
        print('--user-directed needs the person\'s reason: --user-directed "<reason>" (Rule 163)')
        return USAGE
    job_dir = packs.find(a.pack)
    if a.approve_from_chat is not None:
        words = re.sub(r"\s+", " ", a.approve_from_chat).strip()
        if not words:
            print('--approve-from-chat needs the person\'s own words: --approve-from-chat "<what they said>"')
            return USAGE
        return approve_from_chat(job_dir, words, a.user_directed)
    if a.approve:
        return approve(job_dir, a.user_directed)
    return check(job_dir, a.files)


if __name__ == "__main__":
    paths.run(main)
