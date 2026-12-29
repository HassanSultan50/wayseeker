"""review_packet.py: one file a day, and every line the person types reaches its place exactly once (Rules 158, 161, 163, 166)."""
import json
import re
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import JOB, PACK, RECORD, Folder  # noqa: E402
from test_scripts_outreach import OPENER  # noqa: E402

PACKET, QUEUE, PEOPLE = "validation/review_packet.py", "lib/day_queue.py", "lib/connections.py"
CALL = "https://example.com/jobs/accountant?id=77&utm_source=mail"
KAISA, MATTI = "https://www.linkedin.com/in/kaisa-lindström", "https://www.linkedin.com/in/matti-virtanen"


class Packet(Folder):
    built = True

    def setUp(self):
        super().setUp()
        self.today = self.ok("lib/connections.py", "summary").split('"date": "')[1][:10]   # the day as the scripts see it

    # --- what a day looks like ---
    def queue(self, url, company, role, lane="payroll", stage="your_call", score=6, **more) -> None:
        self.write("state/tmp/c.json", {"company": company, "role": role, "url": url, "source": "company_site", "lane": lane, **more})
        self.ok(QUEUE, "add", "--json-file", "state/tmp/c.json")
        self.ok(QUEUE, "set", "--url", url, "--stage", stage, "--score", score, "--reason", "they want an accountant's exam", "--deadline", self.day(3))

    def day(self, plus: int) -> str:
        return (date.fromisoformat(self.today) + timedelta(days=plus)).isoformat()

    def row(self, company, position="Payroll Clerk", **more) -> None:
        self.write("state/tmp/r.json", {"company": company, "position": position, "applied_at": self.day(-2), "route": "portal", "status": "submitted", "score": 8, "lane": "payroll",
                                        "region": "home", "contact_made": {"who": "none found"}, "followup_due": self.day(12), "next_action": "wait for the receipt", **more})
        self.ok("lib/tracker.py", "add", "--json-file", "state/tmp/r.json")

    def contact(self, name, url, *states, **more) -> None:
        self.write("state/tmp/p.json", {"name": name, "profile_url": url, "company": "Aurora Têxtil", "title": "Payroll manager", "relation": "hiring_manager", "lane": "payroll", "region": "home",
                                        "posting_url": JOB, "pack": PACK, "source": "research", "extra_person": "yes, both", **more})
        self.ok(PEOPLE, "add" if states else "defer", "--json-file", "state/tmp/p.json", *([] if states else ["--reason", "mode draft: the person sends it"]))
        for state in states[1:]:
            self.ok(PEOPLE, "set", "--url", url, "--state", state, *(["--reply-text", "Please call me on Friday", "--draft-reply-file", self.draft("Hello, Friday at 10 is good.")] if state == "replied" else []))

    def draft(self, text) -> str:
        self.write("state/connections-drafts/reply.md", text)
        return "state/connections-drafts/reply.md"

    def opener(self) -> str:
        self.write("state/connections-drafts/opener.md", OPENER)
        return self.verdict("validation/validate_outreach.py", "--kind", "linkedin", "--to", "Kaisa Lindström", "--company", "aurora-textil", "--body-file", "state/connections-drafts/opener.md")["review_file"]

    def build(self, *args) -> str:   # noqa: D102  the packet, not the PDF
        self.ok(PACKET, "build", *args)
        return self.packet(args[1] if args[:1] == ("--date",) else None)

    def packet(self, day=None) -> str:
        return self.read(f"state/review-packets/{day or self.today}.md")

    def type(self, entry, label, text, day=None) -> None:
        """Write behind the first empty `label:` below the marker of an entry."""
        old = self.packet(day)
        at = old.index(f"<!-- {entry}")
        new = old[:at] + re.sub(rf"(?m)^(\s*(?:- )?{label}:)[ ]*$", lambda m: f"{m.group(1)} {text}", old[at:], count=1)
        self.assertNotEqual(old, new, f"no empty {label}: below {entry}")
        self.write(f"state/review-packets/{day or self.today}.md", new)


class Building(Packet):
    def test_an_empty_folder(self):
        for name in ("search-and-apply/config.md", "profile-updates.md", RECORD):
            if self.path(name).exists():
                self.path(name).unlink()
        text = self.build()
        self.assertTrue(text.startswith(f"# Review packet {self.today}\n\n- Nothing waits for you today\n"))
        self.assertIn("## Payroll\n\n(nothing in A, B, C, D)\n", text)
        self.ok(PACKET, "check", says="OK")
        self.ok(PACKET, "apply-answers", says="nothing else to do")

    def test_a_full_day(self):
        self.ready_pack()
        self.ok("validation/profile_gaps.py", "record", PACK)
        self.queue(CALL, "Nordic Têxtil", "Accountant", lane="books")
        self.queue("https://example.com/jobs/low", "Low Oy", "Clerk", stage="skipped", score=3)
        self.queue("https://example.com/jobs/good", "Good Oy", "Payroll Lead", stage="scored", score=8.5)
        self.contact("Kaisa Lindström", KAISA, "requested", "accepted")
        self.contact("Matti Virtanen", MATTI, "requested", "accepted", "replied")
        self.opener()
        self.row("Interview Oy", status="interview", next_action="call on Monday at 10")
        self.row("Quiet Oy", applied_at=self.day(-20), followup_due=self.day(-1), contact_made={"who": "Liisa Laine", "channel": "email", "date": self.day(-19)}, next_action="write to Liisa")
        self.row("Fresh Oy")
        self.write("state/needs-user-review.md", (self.root / "templates/needs-user-review.template.md").read_text(encoding="utf-8") + f"\n## {self.today}: Sign-in at Fresh Oy\n- What: the portal\n- You: open "
                   f"https://example.com/x and sign in\n- Until: no hurry\n\n## {self.day(-3)}: Old thing\n- You: nothing\nDone: {self.day(-1)}\n")
        text = self.build("--run", "morning")
        self.assertTrue(text.startswith(f"# Review packet {self.today} (morning)\n"))
        top = text.split("\n>")[0]
        for says in ("**1 person answered you** and waits", "1 message waits for your OK", "**1 application is ready** for your yes (section A); first: Payroll Specialist at Aurora Têxtil, deadline 2030-01-31",
                     "1 job waits for your decision", f"{self.today}: Sign-in at Fresh Oy. You: open https://example.com/x and sign in"):
            self.assertIn(says, top)
        self.assertNotIn("Old thing", text)
        for says in (f"#### 1. Payroll Specialist at Aurora Têxtil <!-- pack:{PACK} -->", "- Weakest point: No experience with SAP", "Do you have the right to work in Finland? Yes · Salary request, euros a month: 3,600",
                     "1 free text, written for this form", "LinkedIn: Kaisa Lindström: accepted; Matti Virtanen: replied", "Reviewer, round 1: **pass** (evidence fit 4", "Ideas for later: [optional] Name the reporting",
                     "**Training colleagues**: Whom did you train, and in what? <!-- id:fact:training-colleagues -->\n    answer:\n", f"application_gate.py {PACK} --approve`",
                     "#### 2. Accountant at Nordic Têxtil <!-- cand:example.com/jobs/accountant?id=77 -->", "- Clerk at Low Oy: 3, they want", "#### M1. Opener to Kaisa Lindström · Payroll manager · Aurora Têxtil",
                     "  > thank you for accepting. My name is Inês Gonçalves", "#### H1. Matti Virtanen", "They wrote: Please call me on Friday", "  > Hello, Friday at 10 is good.",
                     "**Interview**: Payroll Clerk at Interview Oy. Next: call on Monday at 10", "Follow up since " + self.day(-1) + ": Payroll Clerk at Quiet Oy", "Contact: Liisa Laine",
                     "Payroll Clerk at Fresh Oy, sent on " + self.day(-2) + ": no receipt found yet", "Good fits that are not built yet: Payroll Lead at Good Oy (8.5)",
                     "- Payroll: found 2, scored 2, at the floor or above 1", "Last 30 days, Payroll: 3 applications, 1 answers, 1 interviews"):
            self.assertIn(says, text)
        self.assertLess(text.index("## Payroll"), text.index("## Bookkeeping"))
        self.ok(PACKET, "check", says="OK")
        self.assertEqual(self.build("--run", "morning"), text)   # nothing changed: the same packet
        self.write("state/setup.json", {"mail": "none"})
        self.assertIn("waiting for your word that the receipt arrived", self.build())

    def test_where_a_pack_stands(self):
        self.verdict("validation/validate_application.py", PACK)
        text = self.build()
        self.assertIn("### B. Waits for something", text)
        self.assertIn("form-answers.md was not checked in its present form", text)
        self.ready_pack()
        self.approve()
        self.assertIn("### A. Ready to approve", self.build())
        self.assertIn("1 approved application waits to be sent", self.packet())
        self.assertIn("**You approved it** on", self.packet())
        self.change(f"{PACK}/form-answers.md", "3,600", "3,700")
        self.assertIn("a file changed after your approval, so it is void", self.build())
        self.change(f"{PACK}/meta-data.md", "8/10", "6/10")
        self.assertIn("### C. Your call (fit 5 up to 7", self.build())
        self.change(f"{PACK}/meta-data.md", "6/10", "4/10")
        self.assertIn("### D. Skipped today\n\n- Payroll Specialist at Aurora Têxtil: 4,", self.build())
        self.row("Aurora Têxtil Oy", "Payroll specialist")
        self.refused(PACKET, "check", says=f"NO LONGER OPEN: {PACK}: submitted in the tracker") if f"pack:{PACK}" in self.packet() else None
        self.assertNotIn("Skipped today", self.build())


class Lines(Packet):
    def test_every_line_reaches_its_place_once(self):
        self.ready_pack()
        self.ok("validation/profile_gaps.py", "record", PACK)
        self.queue(CALL, "Nordic Têxtil", "Accountant", lane="books")
        self.queue("https://example.com/jobs/far", "Far Oy", "Bookkeeper", lane="books")
        self.contact("Kaisa Lindström", KAISA, "requested", "accepted")
        self.contact("Matti Virtanen", MATTI, "requested", "accepted", "replied")
        file = self.opener()
        self.build()
        self.type(f"pack:{PACK}", "answer", "Two new colleagues, in Mepco,\n    in the spring of 2022")
        self.type(f"pack:{PACK}", "instruction", "lead with the move of the two sites")
        self.type("cand:example.com/jobs/accountant?id=77", "tick", "Yes")
        self.type("cand:example.com/jobs/far", "reject", "too far away")
        self.type("msg:", "ok", "yes")
        self.type("conn:in/matti", "sent", "yes")
        before = self.packet()
        self.assertEqual(re.sub(r"Mepco,\n +in", "Mepco, in", before), self.build())     # a rebuild keeps the lines
        got = json.loads(self.ok(PACKET, "read"))
        self.assertEqual(got["answers"], [{"pack": f"pack:{PACK}", "id": "fact:training-colleagues", "answer": "Two new colleagues, in Mepco, in the spring of 2022"}])
        self.assertEqual([got[k][0]["text"] for k in ("instructions", "ticks", "rejects", "oks", "sent")], ["lead with the move of the two sites", "Yes", "too far away", "yes", "yes"])
        said = self.ok(PACKET, "apply-answers")
        for says in ("1 answer stands in profile-updates.md", f"change {PACK}: lead with the move of the two sites", "build Accountant at Nordic Têxtil with user_directed: yes", "APPROVED in the person's words (packet"):
            self.assertIn(says, said)
        self.assertIn("- [x] **Training colleagues**", self.read("profile-updates.md"))
        self.assertIn("evidence: Two new colleagues, in Mepco, in the spring of 2022", self.read("profile-updates.md"))
        rows = self.data("state/queue.json")["candidates"]
        self.assertEqual([(rows[k]["stage"], rows[k]["reason"]) for k in ("example.com/jobs/accountant?id=77", "example.com/jobs/far")],
                         [("building", f"they want an accountant's exam | the person's direction: tick yes in the packet of {self.today}"), ("withdrawn", "too far away")])
        self.assertEqual((self.data(file)["approval"]["confirmation"], self.data(file)["approval"]["packet"], self.data(file)["approval"]["user_words"]), ("packet", self.today, "ok: yes"))
        self.assertEqual(self.data("state/connections.json")["people"]["in/matti-virtanen"]["state"], "handed_over")
        self.ok(PACKET, "apply-answers", says="nothing else to do")                      # a second time enters nothing
        said = self.refused(PACKET, "check", says="NO LONGER OPEN: example.com/jobs/far: withdrawn in the queue")
        self.assertIn("Matti Virtanen: handed over", said)
        text = self.build()
        self.assertNotIn("Far Oy", text.split("## Your lines")[0])
        self.assertIn("The connection agent sends it in the next run", text)

    def test_a_no_ends_an_approved_pack(self):
        self.ready_pack()
        self.approve()
        self.build()
        self.type(f"pack:{PACK}", "reject", "I know somebody there who left")
        self.ok(PACKET, "apply-answers", says="withdrawn (I know somebody there who left)")
        self.refused("validation/application_gate.py", PACK, says="is not approved")
        self.assertNotIn("Aurora Têxtil <!--", self.build())
        self.refused("validation/application_gate.py", PACK, "--approve-from-chat", "yes", says="the person withdrew this application on")
        self.ok("validation/validate_application.py", PACK)                               # built again: they want it after all
        self.assertIn("Aurora Têxtil <!--", self.build())

    def test_lines_nobody_entered_come_along(self):
        self.queue(CALL, "Nordic Têxtil", "Accountant", lane="books")
        yesterday = self.day(-1)
        self.build("--date", yesterday)
        self.type("cand:", "tick", "no", yesterday)
        self.assertIn("- tick: no\n", self.build())                                      # typed yesterday, not entered yet
        self.ok(PACKET, "apply-answers")
        self.assertEqual(self.data("state/queue.json")["candidates"]["example.com/jobs/accountant?id=77"]["stage"], "withdrawn")
        self.assertNotIn("Nordic", self.build("--date", self.day(1)))
        self.refused(PACKET, "read", "--date", self.day(-9), code=2, says="there is no packet of")

    def test_a_scheduled_run_enters_no_ok(self):
        self.contact("Kaisa Lindström", KAISA, "requested", "accepted")
        file = self.opener()
        self.build()
        self.type("msg:", "ok", "yes")
        self.refused(PACKET, "apply-answers", says="NOT APPROVED: a scheduled run is active", WAYSEEKER_SCHEDULED=1)
        self.assertEqual(self.data(file)["status"], "validated")
        self.ok(PACKET, "apply-answers", says="APPROVED")
        self.assertEqual(self.data(file)["status"], "approved")

    def test_an_ok_counts_for_the_text_that_was_shown(self):
        self.contact("Kaisa Lindström", KAISA, "requested", "accepted")
        file = self.opener()
        self.build()
        self.type("msg:", "ok", "yes, but shorter")
        self.ok(PACKET, "apply-answers", says="is not a yes, so it is not approved")
        self.write(f"state/review-packets/{self.today}.md", self.packet().replace("ok: yes, but shorter", "ok: yes"))
        self.path(file).unlink()
        self.refused(PACKET, "apply-answers", says="does not exist")

    def test_the_person_clicks_in_draft_mode(self):
        self.edit("search-and-apply/profile.json", lambda d: d["linkedin"].update(mode="draft"))
        self.contact("Kaisa Lindström", KAISA)
        text = self.build()
        self.assertIn("You click Connect on the profile", text)
        self.type("ask:in/kaisa", "sent", "yes")
        self.ok(PACKET, "apply-answers", says="request_due -> requested")
        self.ok(PEOPLE, "set", "--url", KAISA, "--state", "accepted")
        self.assertIn("Accepted, the opener is written next: Kaisa Lindström", self.build())
        self.ok("validation/outreach_gate.py", "approve", self.opener(), "--user-approved", "yes, I send it")
        self.assertIn("You send it: copy the text", self.build())
        self.type("opener:in/kaisa", "sent", "yes")
        self.ok(PACKET, "apply-answers", says="-> opener_sent")

    def test_a_second_answer_is_a_new_entry(self):
        self.contact("Matti Virtanen", MATTI, "requested", "accepted", "replied")
        self.build()
        self.type("conn:in/matti", "sent", "yes")
        self.ok(PACKET, "apply-answers", says="-> handed_over")
        self.edit("state/connections.json", lambda d: d["people"]["in/matti-virtanen"].update(state="replied", replied_at="2030-01-01T10:00:00+00:00"))
        self.assertIn("- sent:\n", self.build().split("They answered you")[1])
        self.ok(PACKET, "apply-answers", says="nothing else to do")
        self.assertEqual(self.data("state/connections.json")["people"]["in/matti-virtanen"]["state"], "replied")

    def test_learning_ideas(self):
        for n in range(3):
            job = f"cvs/firm-{n}/clerk"
            self.path(job).mkdir(parents=True)
            self.write(f"state/application-reviews/firm-{n}__clerk.json", {"job_dir": job, "reviewer": {"profile_gaps": {"skill_gaps": [{"name": "Netvisor"}]}}})
            self.ok("validation/profile_gaps.py", "record", job)
        self.assertIn("- **Netvisor**: 3 adverts in 30 days asked for it", self.build())
        self.type("learn:skill:netvisor", "tick", "yes")
        self.ok(PACKET, "apply-answers", says="learning: plan a small project or course for netvisor")
        self.assertIn("You said yes to it", self.build())
        self.write(f"state/review-packets/{self.today}.md", self.packet().replace("- tick: yes", "- tick: no"))
        self.ok(PACKET, "apply-answers")
        self.assertIn("(no skill was missing", self.build())


if __name__ == "__main__":
    unittest.main()
