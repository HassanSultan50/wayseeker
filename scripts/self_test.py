#!/usr/bin/env python3
"""Does the whole pipeline work on this computer? One application of the invented Sam Example goes through every check.

    python scripts/self_test.py             (about half a minute; the first time longer, while LaTeX fetches its packages)
    python scripts/self_test.py --keep      (keeps the temporary copy and says where it is)

Makes a temporary copy without any personal file, puts example/ in the place of the person, builds the CV and the letter, runs
every check, and shows the promises of Wayseeker at work: an application that nobody approved is stopped, a changed file voids
the approval, a scheduled run cannot approve, a message goes out only word for word as approved, and nobody applies twice.
Nothing is sent and none of your files is read or changed; only the place of Python and LaTeX comes from state/setup.json.
Exit 0: everything works. Exit 1: the first step that failed, what it said, and what helps.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import paths  # noqa: E402
import safe_json  # noqa: E402
import shipped  # noqa: E402

COMPANY, TITLE = "Keksitty Hoiva Oy", "Payroll Specialist"
PACK = "cvs/keksitty-hoiva/payroll-specialist"
RECORD = "state/application-reviews/keksitty-hoiva__payroll-specialist.json"
URL = "https://example.com/jobs/payroll-specialist-turku"
NEEDED = ("scripts/", ".claude/hooks/", "templates/", "example/", "search-and-apply/sources.md")   # what the copy gets
PLACES = {"profile.json": "search-and-apply/profile.json", "config.md": "search-and-apply/config.md", "lanes.md": "search-and-apply/lanes.md",
          "never-claim.txt": "knowledge/never-claim.txt", "master-cv.md": "master-cv/master-cv-v1.md", "company.md": "knowledge/company-keksitty-hoiva.md",
          "career.md": "search-and-apply/keksitty-hoiva/career.md", "checkpoint.md": "search-and-apply/keksitty-hoiva/checkpoint.md"}
MESSAGE = """Hi Maija,

I am Sam, a payroll specialist in Pori, and I would like to work in your payroll team in Turku.

I read on your page that the home care team now records its hours on the phone. In my present job I checked every payslip of two sites
during a change of system, so I know how much depends on those hours.

Who compares the results of the test runs at your end today, your team or the supplier?

Sam
"""
WORDS = "Self-test: yes, send exactly this one"


class Failed(Exception):
    """One step did not do what it should: (what it said, what helps)."""


class Copy:
    """The temporary Wayseeker folder of the invented person."""

    def __init__(self, root: Path):
        self.root, self.done = root, 0
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("WAYSEEKER_") and k != "CLAUDE_PROJECT_DIR"}
        self.env.update(WAYSEEKER_ROOT=str(root), PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def fill(self) -> None:
        for name in shipped.files(paths.CODE):
            if name.startswith(NEEDED):
                self.put(name, (paths.CODE / name).read_bytes())
        example = paths.CODE / "example"
        for name, target in PLACES.items():
            self.put(target, (example / name).read_bytes())
        for f in sorted((example / "pack").iterdir()):
            if f.is_file() and f.suffix != ".pdf":
                self.put(f"{PACK}/{f.name}", f.read_bytes())
        real = safe_json.load(paths.CODE / "state" / "setup.json", {})
        self.json("state/setup.json", {**{k: real[k] for k in ("python", "latex") if isinstance(real, dict) and real.get(k)}, "mail": "none"})

    def put(self, name: str, data) -> Path:
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return p

    def json(self, name: str, value) -> str:
        self.put(name, json.dumps(value, ensure_ascii=False, indent=1))
        return name

    def call(self, script: str, *args, says="", code: int = 0, stdin: str = "", helps: str = "") -> str:
        """Run a script of the copy; it must end with this code and say this."""
        try:
            done = subprocess.run([sys.executable, str(self.root / script), *args], cwd=self.root, env=self.env, input=stdin.encode("utf-8"),
                                  capture_output=True, timeout=1800)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Failed(f"{script} did not run to its end ({type(e).__name__})", helps) from None
        said = (done.stdout + b"\n" + done.stderr).decode("utf-8", "replace").strip()
        if done.returncode != code or says not in said:
            lines = "\n".join(said.splitlines()[-25:]) or "(it said nothing)"
            raise Failed(f"{script} {' '.join(args)}\nended with {done.returncode} instead of {code}" + (f" and did not say: {says}" if says and says not in said else "") + f"\n{lines}", helps)
        return said

    def gate(self, *args, **more) -> str:
        return self.call("scripts/validation/application_gate.py", PACK, *args, **more)

    def upload(self, code: int, says: str = "") -> None:
        """Ask the safety check (hook) about uploading the CV, the way Claude Code asks it."""
        event = {"hook_event_name": "PreToolUse", "tool_name": "mcp__claude-in-chrome__file_upload", "cwd": str(self.root),
                 "tool_input": {"paths": [str(self.root / PACK / "cv.pdf")]}}
        self.call(".claude/hooks/pre_apply_review_gate.py", code=code, says=says, stdin=json.dumps(event))


# --- the steps, in the order of the work ---------------------------------------------------------------

def settings(c: Copy):
    c.call("scripts/lib/settings.py", says="profile: ok")
    c.call("scripts/validation/sources_registry_check.py", says="PASS")


def queue(c: Copy):
    row = {"company": COMPANY, "role": TITLE, "url": URL, "source": "company_pages", "lane": "payroll", "region": "home", "deadline": "2027-03-21"}
    c.call("scripts/lib/day_queue.py", "add", "--json-file", c.json("state/tmp/candidate.json", row))
    c.call("scripts/lib/day_queue.py", "set", "--url", URL, "--stage", "building", "--score", "8.5", "--reason", "self-test", "--pack", PACK)
    c.call("scripts/lib/day_queue.py", "list", "--ordered", says=COMPANY)


def build(c: Copy):
    said = c.call("scripts/build_pdf.py", f"{PACK}/cv.tex", f"{PACK}/cover_letter.tex", "--install-missing", says="PAGE_COUNT=1",
                  helps="LaTeX does not work here yet: python scripts/doctor.py --only latex, then the installer again (SETUP.md, step 2)")
    if said.count("PAGE_COUNT=1") != 2 or said.count("OVERFULL=0") != 2:
        raise Failed(f"the CV or the letter does not fit on its page\n{said}", "the example or a template was changed; take both from the newest version")


def check(c: Copy):
    c.call("scripts/validation/validate_application.py", PACK, says='"status": "pass"')
    c.call("scripts/validation/validate_form_answers.py", PACK, says='"status": "pass"')
    c.call("scripts/validation/ats_keyword_check.py", f"{PACK}/cv.pdf", f"{PACK}/ats-terms.txt")


def unapproved(c: Copy):
    c.gate("cv.pdf", code=1, says="BLOCKED")
    c.gate("--approve-from-chat", WORDS, code=1, says="NOT APPROVED")   # the reviewer has not read it
    c.upload(code=2, says="BLOCKED")


def approve(c: Copy):
    record = safe_json.load(c.root / RECORD, {})
    names = ("evidence_fit", "specificity", "own_voice", "honesty_consistency", "skim_test", "letter_insight", "ats_coverage")
    record["reviewer"] = {"round": 1, "reviewed_at": "2027-03-05T09:00:00+00:00", "scores": dict.fromkeys(names, 5), "verdict": "pass", "top_fixes": [],
                          "unsupported_claims": [], "profile_gaps": {"skill_gaps": [], "missing_evidence": []}}
    c.json(RECORD, record)
    c.gate("--approve-from-chat", WORDS, says="APPROVED")
    c.gate("cv.pdf", "cover_letter.pdf", says="OK")
    c.upload(code=0)


def changed(c: Copy):
    answers = c.root / PACK / "form-answers.md"
    before = answers.read_bytes()
    answers.write_bytes(before.replace(b"3,450", b"9,450"))
    c.gate("cv.pdf", code=1, says="changed after the approval")
    c.upload(code=2, says="BLOCKED")
    answers.write_bytes(before)
    c.gate("cv.pdf", says="OK")


def scheduled(c: Copy):
    c.call("scripts/lib/day_queue.py", "run", "start", "--scheduled")
    c.gate("--approve-from-chat", WORDS, code=5, says="nobody can approve")
    c.upload(code=2, says="BLOCKED")
    c.call("scripts/lib/day_queue.py", "run", "end")


def message(c: Copy):
    text, gate = "state/tmp/message.txt", "scripts/validation/outreach_gate.py"
    c.put(text, MESSAGE)
    c.call("scripts/validation/validate_outreach.py", "--kind", "linkedin", "--to", "Maija Meikäläinen", "--company", COMPANY, "--body-file", text, says='"status": "pass"')
    c.call(gate, "check", "--body-file", text, code=1)
    c.call(gate, "approve", text, "--user-approved", WORDS)
    c.call(gate, "check", "--body-file", text)
    c.put(text, MESSAGE.replace("the supplier?", "a supplier?"))
    c.call(gate, "check", "--body-file", text, code=1)


def submitted(c: Copy):
    row = {"company": COMPANY, "position": TITLE, "route": "portal", "status": "submitted", "score": 8.5, "lane": "payroll", "region": "home", "url": URL,
           "cv": f"{PACK}/cv.pdf", "contact_made": {"who": "Maija Meikäläinen", "channel": "phone"}, "followup_due": "2099-01-15", "next_action": "call on Tuesday"}
    c.call("scripts/lib/tracker.py", "add", "--json-file", c.json("state/tmp/row.json", row), says="added row 1")
    c.call("scripts/lib/tracker.py", "add", "--json-file", c.json("state/tmp/row.json", row), code=1, says="REFUSED")
    c.gate("cv.pdf", code=1, says="nobody applies twice")
    c.call("scripts/lib/day_queue.py", "set", "--url", URL, "--stage", "submitted")


def reports(c: Copy):
    c.call("scripts/validation/review_packet.py", "build", says="written")
    c.call("scripts/validation/review_packet.py", "check", says="OK")
    c.call("scripts/validation/funnel_report.py", "--day", says="Applied: **1**")
    c.call("scripts/validation/applications_schema_check.py", says="PASS")
    c.call("scripts/validation/connections_ledger_check.py", says="PASS")


STEPS = [
    ("The settings and the list of job boards can be read", settings),
    ("A job goes into the queue", queue),
    ("LaTeX makes the CV and the letter, one page each", build),
    ("Both pass the checks, and so do the answers for the form", check),
    ("Nothing can be uploaded that nobody approved", unapproved),
    ("After the review and a yes the CV may be uploaded", approve),
    ("One changed answer, and the yes no longer counts", changed),
    ("A scheduled run can neither approve nor upload", scheduled),
    ("A message goes out only word for word as approved", message),
    ("The application is on record, and nobody applies twice", submitted),
    ("The review packet and the numbers are written", reports),
]


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="self_test.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="keep the temporary copy")
    a = ap.parse_args(argv)
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        print("FAIL: the Python package pymupdf is missing. Add it: python -m pip install pymupdf (the installer does it too, SETUP.md step 2)")
        return 1
    start, root = time.time(), Path(tempfile.mkdtemp(prefix="Wayseeker self-test ")).resolve()
    c = Copy(root)
    print("The invented Sam Example applies for a job, in a temporary copy. Nothing is sent, and none of your files is touched.", flush=True)
    try:
        c.fill()
        for what, step in STEPS:
            try:
                step(c)
            except Failed as e:
                said, helps = (*e.args, "")[:2]
                print(f"FAIL  {what}\n" + "".join(f"      {line}\n" for line in said.splitlines()))
                print("What helps: " + (helps or "python scripts/doctor.py. When it finds nothing, take the newest version of Wayseeker (last part of SETUP.md)"))
                return 1
            print(f"ok    {what}", flush=True)
    finally:
        if a.keep:
            print(f"The copy stays in {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)
    print(f"PASS: all {len(STEPS)} steps in {time.time() - start:.0f} seconds")
    return 0


if __name__ == "__main__":
    paths.run(main)
