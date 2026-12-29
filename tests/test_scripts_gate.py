"""application_gate.py: nothing goes to an employer before the person approved exactly these files (Rules 155, 159, 163)."""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, RECORD, SCRIPTS, SLUG, Folder  # noqa: E402

GATE = "validation/application_gate.py"
CHECK = "validation/validate_application.py"


class Approval(Folder):
    built = True

    def test_nothing_goes_without_the_whole_way(self):
        self.refused(GATE, PACK, says="was never checked")
        self.refused(GATE, PACK, "cv.pdf", says="BLOCKED")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="was not checked yet")
        self.ok(CHECK, PACK)
        said = self.refused(GATE, PACK, "--approve-from-chat", "yes", says="the application-reviewer has not read this version")
        self.assertIn("form-answers.md was not checked", said)
        self.ok("validation/validate_form_answers.py", PACK)
        self.review("revise", specificity=3)
        said = self.refused(GATE, PACK, "--approve-from-chat", "yes", says="specificity 3")
        self.assertIn("the reviewer says revise", said)
        self.assertEqual(self.data(RECORD)["status"], "validated")
        self.review()
        self.refused(GATE, PACK, says="is not approved")
        self.approve()
        self.ok(GATE, PACK, says="is approved by the person")
        self.ok(GATE, PACK, "cv.pdf", "Ines-Goncalves-Cover-Letter-Aurora-Textil.pdf", says="OK")

    def test_the_record_of_an_approval(self):
        self.ready_pack()
        self.approve("Sim, envia a candidatura à Aurora Têxtil")
        a = self.data(RECORD)["approval"]
        self.assertEqual((a["approved_by"], a["confirmation"], a["entered_by"]), ("user", "chat", "agent"))
        self.assertEqual(a["user_words"], "Sim, envia a candidatura à Aurora Têxtil")
        self.assertEqual(set(a["sha256"]), {"cv.pdf", "cover_letter.pdf", "form-answers.md", "Ines-Goncalves-CV-Payroll-Specialist.pdf",
                                            "Ines-Goncalves-Cover-Letter-Aurora-Textil.pdf"})
        rows = [json.loads(line) for line in self.read("state/gate-overrides.jsonl").splitlines()]
        self.assertEqual([(r["type"], r["job_dir"]) for r in rows], [("chat_approval", PACK)])
        self.ok(GATE, "--day", says="approvals today: 1")
        self.ok(GATE, "--week", says=PACK)
        self.ok(GATE, "--needs-review", says="nothing waits")

    def test_one_changed_byte_voids_it(self):
        self.ready_pack()
        for name in ("cv.pdf", "form-answers.md"):
            self.approve()
            file = self.path(f"{PACK}/{name}")
            old = file.read_bytes()
            file.write_bytes(old + b"\n")
            self.refused(GATE, PACK, says=f"{name} changed after the approval")
            self.refused(GATE, PACK, "cover_letter.pdf" if name == "form-answers.md" else name, says="so it is void")
            file.write_bytes(old)
            self.ok(GATE, PACK)
        self.path(f"{PACK}/essay.pdf").write_bytes(self.path(f"{PACK}/cv.pdf").read_bytes())
        self.refused(GATE, PACK, says="essay.pdf was not there")
        self.refused(GATE, PACK, "essay.pdf", says="essay.pdf was not there")
        self.ok(GATE, PACK, "cv.pdf")
        self.refused(GATE, PACK, "cvs/other/job/cv.pdf", says="does not lie in")

    def test_a_check_after_the_approval(self):
        self.ready_pack()
        self.approve()
        self.assertNotIn("note", self.verdict(CHECK, PACK))          # nothing changed: review and approval stay
        self.ok(GATE, PACK)
        self.change(f"{PACK}/form-answers.md", "| 3,600 |", "| 3,700 |")
        self.assertIn("the approval is gone", self.verdict("validation/validate_form_answers.py", PACK)["note"])
        self.refused(GATE, PACK, says="is not approved")
        self.assertEqual(self.data(RECORD)["status"], "reviewed")    # the review of the PDFs still counts
        self.approve()
        self.change(f"{PACK}/cv.tex", "Run the monthly payroll", "Do the monthly payroll")
        self.build()
        note = self.verdict(CHECK, PACK)["note"]
        self.assertIn("the application-reviewer reads this pack again", note)
        self.assertIn("the approval is gone", note)
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="has not read this version")
        self.assertEqual(len(self.data(RECORD)["review_history"]), 1)

    def test_optional_fixes_keep_the_review(self):
        self.ready_pack()
        self.change(f"{PACK}/cv.tex", "Run the monthly payroll", "Do the monthly payroll")
        self.build()
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="changed after the check")
        done = self.run_script(CHECK, PACK, "--optional-fixes", "a plainer verb in the first bullet")
        self.assertIn("the review stays valid", json.loads(done.out)["note"])
        self.approve()
        self.assertEqual(self.data(RECORD)["reviewer"]["optional_fixes"][0]["what"], "a plainer verb in the first bullet")

    def test_the_way_in_the_terminal_needs_a_terminal(self):
        self.ready_pack()
        self.assertIn(f"scripts/validation/application_gate.py {PACK} --approve\n", self.refused(GATE, PACK, "--approve", code=3, says="at a terminal of their own"))
        self.assertNotIn("approval", self.data(RECORD))

    @unittest.skipIf(os.name == "nt", "a terminal cannot be played on Windows")
    def test_the_person_types_the_phrase(self):
        import pty
        import subprocess
        self.ready_pack()
        for typed, code, says in (("yes please", 4, "nothing was approved"), (f"approve {SLUG}", 0, "APPROVED by you")):
            ours, theirs = pty.openpty()
            env = {**os.environ, "WAYSEEKER_ROOT": str(self.root), "PYTHONDONTWRITEBYTECODE": "1"}
            p = subprocess.Popen([sys.executable, str(SCRIPTS / GATE), PACK, "--approve"], cwd=self.root, env=env, stdin=theirs, stdout=theirs, stderr=theirs)
            os.close(theirs)
            os.write(ours, (typed + "\n").encode())
            seen = b""
            while True:
                try:
                    part = os.read(ours, 4096)
                except OSError:   # the program has ended
                    break
                if not part:
                    break
                seen += part
            os.close(ours)
            self.assertEqual(p.wait(60), code, seen.decode("utf-8", "replace"))
            self.assertIn(says, seen.decode("utf-8", "replace"))
        self.assertIn("Weakest point: No experience with SAP", seen.decode("utf-8", "replace"))
        self.assertEqual(self.data(RECORD)["approval"]["confirmation"], "tty")

    def track(self, position="Payroll Specialist", **fields):
        """One row of an application to the same company, as the applier writes it."""
        row = {"company": "Aurora Têxtil Oy", "position": position, "applied_at": "2029-12-03", "route": "portal", "status": "confirmed", "score": 7.5,
               "contact_made": {"who": "none found"}, "next_action": "wait for the receipt", "followup_due": "2029-12-17", **fields}
        self.write("state/tmp/row.json", json.dumps(row, ensure_ascii=False))
        self.ok("lib/tracker.py", "add", "--json-file", "state/tmp/row.json")

    def set(self, position, field, value):
        self.ok("lib/tracker.py", "set", "--company", "Aurora Textil", "--position", position, "--field", field, "--value", value)

    def test_nobody_applies_twice_for_one_job(self):
        self.ready_pack()
        self.track()
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="applied for on 2029-12-03")
        self.set("Payroll Specialist", "status", "rejected")
        self.set("Payroll Specialist", "reply_received", "2029-12-20")
        said = self.ok(GATE, PACK, "--approve-from-chat", "yes, once more", says="an earlier application for this job is on record")
        self.assertIn("they said no on 2029-12-20, so Rule 138 waits until 2030-01-19", said)
        self.track(cv=f"{PACK}/cv.pdf", applied_at="2030-01-04", followup_due="2030-01-18")
        self.refused(GATE, PACK, "cv.pdf", says="applied for on 2030-01-04")

    def test_another_title_from_the_same_pack_counts_too(self):
        self.ready_pack()
        self.track("Payroll Specialist (m/f/d)", cv=str(self.path(f"{PACK}/cv.pdf")))
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="Rule 48")

    def test_nothing_goes_where_interviews_run(self):
        self.ready_pack()
        self.track("Accountant")
        self.approve()
        self.ok(GATE, PACK, "cv.pdf")
        self.set("Accountant", "status", "interview")
        self.refused(GATE, PACK, "cv.pdf", says="interviews for Accountant run at Aurora Têxtil")
        self.ok("validation/review_packet.py", "build", says="A 0  B 1")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="Rule 145")
        self.set("Accountant", "closed_at", "2030-01-02")
        self.ok(GATE, PACK, "cv.pdf")

    def test_an_interview_folder_without_a_row(self):
        self.ready_pack()
        self.write("interviews/aurora-textil/accountant/prep.md", "# Interview\n")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="interviews/aurora-textil/ exists")
        self.track("Accountant", status="interview")
        self.set("Accountant", "status", "rejected")
        self.approve()

    def test_a_day_is_a_day(self):
        self.track()
        self.refused("lib/tracker.py", "set", "--company", "Aurora Têxtil", "--field", "reply_received", "--value", "yesterday", says="YYYY-MM-DD")
        self.set("Payroll Specialist", "reply_received", "20.12.2029")
        self.assertEqual(self.data("state/applications.json")[0]["reply_received"], "2029-12-20")

    def test_a_scheduled_run_never_approves(self):
        self.ready_pack()
        self.refused(GATE, PACK, "--approve-from-chat", "yes", code=5, says="a scheduled run is active", WAYSEEKER_SCHEDULED=1)
        self.ok("lib/day_queue.py", "run", "start", "--scheduled")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", code=5)
        self.refused(GATE, PACK, "--approve", code=5)
        self.ok("lib/day_queue.py", "run", "end")
        self.approve()

    def test_the_floors(self):
        self.change(f"{PACK}/meta-data.md", "match_score:** 8/10", "match_score:** 6,5/10")
        self.change(f"{PACK}/meta-data.md", "ceiling_reason:** none", "ceiling_reason:** they want five years in payroll")
        self.assertIn("below the floor of 7", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.change(f"{PACK}/meta-data.md", "user_directed:** no", "user_directed:** yes")
        self.ready_pack()
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="--user-directed")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", "--user-directed", " ", code=2)
        self.ok(GATE, PACK, "--approve-from-chat", "yes", "--user-directed", "I know the team", says="score 6.5")
        self.assertEqual(self.data(RECORD)["approval"]["overrides"], {"user_directed": "I know the team"})
        self.assertIn('"type": "user_directed"', self.read("state/gate-overrides.jsonl"))
        self.change(f"{PACK}/meta-data.md", "6,5/10", "4.5/10")
        self.refused(CHECK, PACK, says="is below 5")
        self.refused(GATE, PACK, "--approve-from-chat", "yes", "--user-directed", "I know the team", says="never approved")

    def test_a_cv_with_two_pages(self):
        self.ready_pack()
        self.build(pages=2)
        self.assertIn("cv.pdf has 2 pages", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.refused(GATE, PACK, "--approve-from-chat", "yes", says="the limit is 1")

    def test_words_and_folders(self):
        self.refused(GATE, PACK, "--approve-from-chat", " ", code=2, says="own words")
        self.refused(GATE, "cvs/nobody/nothing", code=2, says="does not exist")
        self.refused(GATE, "state", code=2, says="is not an application pack")
        self.refused(GATE, PACK.replace("/", "\\"), says="was never checked")          # as Windows writes it
        self.refused(GATE, f"{PACK}/cv.pdf", says="was never checked")                 # a file of the pack names the pack
        self.ready_pack()
        self.assertNotIn(SLUG, self.ok(GATE, "--day"))

    def test_what_waits(self):
        """--needs-review names the one thing every pack needs next."""
        self.verdict("validation/validate_form_answers.py", PACK)
        self.verdict(CHECK, PACK)
        self.ok(GATE, "--needs-review", says=f"- {PACK}: the application-reviewer has not read this version yet")
        self.review(verdict="revise")
        self.ok(GATE, "--needs-review", says="the reviewer says revise, not pass")
        self.review()
        self.ok(GATE, "--needs-review", says=f"- {PACK}: the checks and the review are passed, only the person's approval is missing")
        self.approve()
        self.ok(GATE, "--needs-review", says="nothing waits")
        self.change(f"{PACK}/form-answers.md", "3,600", "3,700")
        self.ok(GATE, "--needs-review", says="a file changed after the approval, so it is void; form-answers.md was not checked")
        self.track(position="Payroll Specialist")   # the person sent it all the same: nothing waits any more
        self.ok(GATE, "--needs-review", says="nothing waits")


if __name__ == "__main__":
    unittest.main()
