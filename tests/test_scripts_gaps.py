"""profile_gaps.py: a new fact enters the master CV only after the person saw the exact line (Rules 150, 152.8)."""
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, RECORD, Folder  # noqa: E402

GAPS = "validation/profile_gaps.py"
FILE, MASTER, NEVER = "profile-updates.md", "master-cv/master-cv-v1.md", "knowledge/never-claim.txt"


class Gaps(Folder):
    def setUp(self):
        super().setUp()
        self.write(RECORD, {"job_dir": PACK})
        self.review()
        self.write(FILE, (self.root / "templates/profile-updates.template.md").read_text(encoding="utf-8"))

    def tick(self, name, mark, evidence="") -> None:
        text = self.read(FILE)
        new = re.sub(rf"- \[.\] (\*\*{re.escape(name)}\*\*.*?\n(?:  - .*\n)*)  evidence:.*\n", lambda m: f"- [{mark}] {m.group(1)}  evidence: {evidence}\n", text)
        self.assertNotEqual(text, new, name)
        self.write(FILE, new)

    def test_from_the_review_to_the_master_cv(self):
        self.ok(GAPS, "record", PACK, says="recorded 2 open point(s)")
        self.ok(GAPS, "record", PACK, says="recorded 0")                       # a job counts once
        text = self.read(FILE)
        self.assertIn("The skill `/update-profile` goes through it with you", text)   # the text above the lists stays
        self.assertIn("- [ ] **Netvisor** <!-- id:skill:netvisor -->\n  - wanted by: 1 advert (aurora-textil/payroll-specialist)\n  - the advert says: and so is Netvisor\n  evidence:\n", text)
        self.assertIn("**Training colleagues**: Whom did you train, and in what?", text)
        self.ok(GAPS, "promote", says="no answer in profile-updates.md")
        self.tick("Netvisor", "x", "Ran the payroll of a school with it from Jan 2022 to Aug 2022, 60 people")
        self.tick("Training colleagues", "X")
        said = self.ok(GAPS, "promote", says="Nothing is changed yet")
        self.assertIn("section 12:\n  + - Netvisor: Ran the payroll of a school with it from Jan 2022 to Aug 2022, 60 people (confirmed by you on ", said)
        self.assertIn("left open: Training colleagues (ticked, but no sentence", said)
        before = self.read(MASTER)
        self.assertNotIn("Netvisor:", before)
        self.ok(GAPS, "promote", "--apply", says="written: 1 confirmed, 0 refused")
        after = self.read(MASTER)
        self.assertRegex(after, r"### Confirmed via profile-updates\.md\n\n- Netvisor, confirmed on \d{4}-\d\d-\d\d\n\n## 8\. Education")
        self.assertRegex(after, r"## 12\. CONFIRMED ADDITIONS \(profile-updates\.md\)\n\n- Netvisor: Ran the payroll .*\n\n## 13\.")
        self.assertNotIn("The scripts", after)
        self.assertEqual([self.path("state/archive") / f.name for f in self.path("state/archive").iterdir()][0].read_text(encoding="utf-8"), before)
        self.assertNotIn("**Netvisor**", self.read(FILE))
        self.assertIn("- [x] **Training colleagues**", self.read(FILE))
        self.ok(GAPS, "record", PACK, says="the master CV shows already: Netvisor")

    def test_the_time_of_a_review_comes_from_the_clock(self):
        def reviewer():
            return self.data(RECORD)["reviewer"]
        self.edit(RECORD, lambda d: d["reviewer"].pop("reviewed_at"))
        self.ok(GAPS, "record", PACK)
        first = reviewer()["reviewed_at"]
        self.assertLess(abs((datetime.now(timezone.utc) - datetime.fromisoformat(first)).total_seconds()), 600)
        self.ok(GAPS, "record", PACK)
        self.assertEqual(reviewer()["reviewed_at"], first)          # the same round keeps its time
        self.edit(RECORD, lambda d: d["reviewer"].update(round=2, reviewed_at="1999-01-01T00:00:00+00:00"))
        self.ok(GAPS, "record", PACK)
        self.assertNotIn("1999", reviewer()["reviewed_at"])         # a time that a reviewer made up does not count

    def test_lines_nobody_saw_are_refused(self):
        self.ok(GAPS, "record", PACK)
        self.tick("Netvisor", "x", "Two years at school")
        self.refused(GAPS, "promote", "--apply", says="were not shown yet")
        self.tick("Netvisor", "x", "Three years at school")
        self.refused(GAPS, "promote", "--apply", says="an answer changed since")
        self.refused(GAPS, "promote", "--apply", code=5, WAYSEEKER_SCHEDULED=1)
        self.assertNotIn("Three years", self.read(MASTER))
        self.ok(GAPS, "promote", "--apply")
        self.assertIn("- Netvisor: Three years at school (confirmed by you", self.read(MASTER))

    def test_a_no_is_never_claimed_and_never_asked_again(self):
        self.ok(GAPS, "record", PACK)
        self.tick("Netvisor", "-")
        self.tick("Training colleagues", "no")
        said = self.ok(GAPS, "promote")
        self.assertIn("knowledge/never-claim.txt:\n  + Netvisor", said)
        self.ok(GAPS, "promote", "--apply", says="0 confirmed, 2 refused")
        self.assertTrue(self.read(NEVER).endswith("\nNetvisor\n"))
        self.assertIn("- NOT TRUE, never claim: Training colleagues (", self.read(MASTER))
        self.edit("state/profile-gap-ledger.json", lambda d: d["items"]["skill:netvisor"]["jobs"].clear())
        self.ok(GAPS, "record", PACK)
        self.assertNotIn("Netvisor", self.read(FILE))

    def test_a_later_review_keeps_the_answers(self):
        self.ok(GAPS, "record", PACK)
        self.tick("Netvisor", "x", "First line of an answer")
        self.write(FILE, self.read(FILE).replace("First line of an answer\n", "First line of an answer\n    and its second line, with ä and ł\n") + "\n## My own notes\n\n- call the tax office\n")
        self.edit(RECORD, lambda d: d["reviewer"].update(profile_gaps={"skill_gaps": ["Fivaldi", {"name": "netvisor", "importance": "must-have"}, {"name": "SAP"}, {"name": ""}],
                                                                      "missing_evidence": {"name": "Shift work", "question": "Have you counted evening work?"}}))
        self.path("cvs/another-oy/payroll-clerk").mkdir(parents=True)
        self.write("state/application-reviews/another-oy__payroll-clerk.json", {**self.data(RECORD), "job_dir": "cvs/another-oy/payroll-clerk"})
        self.ok(GAPS, "record", "cvs/another-oy/payroll-clerk", says="recorded 4")
        text = self.read(FILE)
        self.assertIn("- [x] **Netvisor** <!-- id:skill:netvisor -->\n  - wanted by: 2 adverts, a must for 1 (", text)
        self.assertIn("evidence: First line of an answer and its second line, with ä and ł\n", text)
        self.assertTrue(text.endswith("\n## My own notes\n\n- call the tax office\n"))
        self.assertIn("**Shift work**: Have you counted evening work?", text)
        self.assertNotIn("**SAP**", text)                                    # it stands in never-claim.txt: not asked, only counted
        self.assertEqual(self.data("state/profile-gap-ledger.json")["items"]["skill:sap"]["status"], "rejected")

    def test_questions_written_by_hand(self):
        self.write(FILE, self.read(FILE).replace("record\n\n(empty until the first review)", "record\n\n- [x] **Driving licence, class B**: do you have one?\n  yes, since 2015\n"
                                                 "- Did Inês ever lead a team?\n- [ ] Night work: how often\n  Evidence: \n"))
        self.ok(GAPS, "report", says="3 facts open, 1 answered")
        text = self.read(FILE)
        self.assertIn("- [x] **Driving licence, class B**: do you have one? <!-- id:fact:driving-licence-class-b -->\n  evidence: yes, since 2015\n", text)
        self.assertIn("- [ ] **Did Inês ever lead a team** <!--", text)
        self.ok(GAPS, "report", says="3 facts open")
        self.assertEqual(self.read(FILE), text)                               # writing it again changes nothing
        self.ok(GAPS, "promote", says="+ - Driving licence, class B: yes, since 2015 (confirmed by you")

    def test_a_master_cv_in_another_shape(self):
        self.write(MASTER, "# Master CV\n\n## 4. Work\n\n### 4.1 Clerk -- Yritys Oy\n\n- Dates: 2020 -- 2022\n\n---\n\n## 6. Skills\n\n- Excel\n\n---\n\n## 13. Waiting\n\n- none\n")
        self.ok(GAPS, "record", PACK)
        self.tick("Netvisor", "x", "yes")
        self.ok(GAPS, "promote")
        self.ok(GAPS, "promote", "--apply")
        text = self.read(MASTER)
        self.assertLess(text.index("## 6. Skills"), text.index("### Confirmed via profile-updates.md"))
        self.assertLess(text.index("- Netvisor, confirmed on"), text.index("## 12. CONFIRMED ADDITIONS"))
        self.assertLess(text.index("- Netvisor: yes"), text.index("## 13. Waiting"))

    def test_refusals(self):
        self.refused(GAPS, code=2)
        self.refused(GAPS, "record", "cvs/nobody/nothing", code=2, says="does not exist")
        self.edit(RECORD, lambda d: d.pop("reviewer"))
        self.refused(GAPS, "record", PACK, says="has no profile_gaps")
        self.path(MASTER).unlink()
        self.refused(GAPS, "promote", code=2, says="master-cv-v1.md does not exist yet")


if __name__ == "__main__":
    unittest.main()
