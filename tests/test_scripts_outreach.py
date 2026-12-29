"""validate_outreach.py and outreach_gate.py: no message goes out before the person approved its exact text (Rules 33, 46, 158)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import JOB, PACK, SCRIPTS, Folder  # noqa: E402

sys.path.insert(0, str(SCRIPTS / "validation"))

CHECK = "validation/validate_outreach.py"
GATE = "validation/outreach_gate.py"
DRAFT = "state/connections-drafts/aurora-textil-kaisa.md"
KAISA = "Kaisa Lindström"

OPENER = """Hello Kaisa,

thank you for accepting. My name is Inês Gonçalves and I am a payroll specialist in Tampere. I read that the payroll of three sites moves to
one system this year. In my present job I checked every payslip of two sites during such a move, and no payment was wrong in the first month.
The role of Payroll Specialist sounds like the same work. Who looks at the differences between Lahti and Kuopio today, and may I call you for ten
minutes this week?
"""
EMAIL = OPENER.replace("Hello Kaisa,", "Hello Kaisa Lindström,").replace("thank you for accepting. My", "my") + """
Best regards,
Inês Gonçalves
+358 00 555 0123
ines.goncalves@example.org
"""
MAIL = ("--kind", "email", "--to", "kaisa.lindstrom@aurora.example", "--company", "aurora-textil", "--subject", "Payroll move of the Lahti site")


class Messages(Folder):
    def check(self, text=OPENER, *args) -> dict:
        self.write(DRAFT, text)
        return self.verdict(CHECK, "--body-file", DRAFT, *(args or ("--kind", "linkedin", "--to", KAISA, "--company", "aurora-textil")))

    def mail(self, text=EMAIL, *more, **change) -> dict:
        args = list(MAIL)
        for k, v in change.items():
            args[args.index("--" + k) + 1] = v
        return self.check(text, *args, *more)

    def clean(self, got) -> dict:
        self.assertEqual((got["fails"], got["warnings"]), ([], []))
        return got

    def fails(self, says, got) -> None:
        self.assertIn(says, " ".join(got["fails"]))

    def warns(self, says, got) -> None:
        self.assertEqual(got["fails"], [])
        self.assertIn(says, " ".join(got["warnings"]))

    def person(self, state="accepted", **more) -> None:
        """Kaisa in the ledger, in this state."""
        self.write("state/tmp/p.json", {"name": KAISA, "profile_url": "https://www.linkedin.com/in/kaisa-lindström/", "company": "Aurora Têxtil Oy", "title": "Payroll manager",
                                        "relation": "hiring_manager", "lane": "payroll", "region": "home", "posting_url": JOB, "pack": PACK, "source": "linkedin_post"})
        self.ok("lib/connections.py", "add", "--json-file", "state/tmp/p.json")
        for step in {"accepted": ["accepted"], "opener_skipped": ["accepted", "opener_skipped"], "withdrawn": ["withdrawn"]}.get(state, []):
            self.ok("lib/connections.py", "set", "--url", "in/kaisa-lindström", "--state", step, "--note", "not now")

    def applied(self, **more) -> None:
        self.write("state/tmp/r.json", {"company": "Aurora Têxtil", "position": "Payroll Specialist", "applied_at": "2030-01-05", "route": "portal", "status": "submitted",
                                        "score": 8, "lane": "payroll", "region": "home", "url": JOB, "contact_made": {"who": "none found"},
                                        "followup_due": "2030-01-19", "next_action": "wait for the receipt", **more})
        self.ok("lib/tracker.py", "add", "--json-file", "state/tmp/r.json")


class Texts(Messages):
    def test_good_messages(self):
        self.person()
        got = self.clean(self.check())
        self.assertTrue(50 <= got["words"] <= 90)
        self.assertTrue(got["review_file"].startswith("state/outreach-reviews/aurora-textil__linkedin__"))
        self.assertEqual(self.data(got["review_file"])["status"], "validated")
        self.clean(self.mail())
        self.clean(self.check("Hello Kaisa, you are looking for a payroll specialist for the move of the Lahti site. I run the payroll of two sites today. May I ask who leads the hiring?",
                              "--kind", "linkedin", "--to", "Kaisa Lindstrom", "--company", "Another Oy", "--note"))

    def test_the_text_itself(self):
        self.person()
        for old, new, says in (("thank you for accepting.", "I hope this message finds you well.", "mass mailing"), ("in Tampere.", "in Tampere, passionate about numbers.", "banned phrase"),
                               ("sounds like the same work.", "is new to me, but I have never worked with SAP.", "Rule 152.7"),
                               ("in Tampere.", "in Tampere — with Excel.", "long dash"), ("in Tampere.", "in Tampere | Excel.", "a bar"),
                               ("sounds like", "at <<your answer: the site>> sounds like", "still open"), ("In my present job", "\n- In my present job", "a list"),
                               ("in Tampere.", "in Tampere. I have attached my CV.", "Rule 81"), ("Hello Kaisa,", "To: Kaisa\n\nHello Kaisa,", "more than the message"),
                               (", and may I call you for ten\nminutes this week?", ", and I would be happy to connect.", "Rule 109")):
            with self.subTest(says=says):
                self.assertIn(old, OPENER)
                self.fails(says, self.check(OPENER.replace(old, new)))
        self.fails("words", self.check("Hello Kaisa, thank you. May I call you?"))
        self.fails("--note", self.check("Hello Kaisa, thank you. May I call you?"))
        self.fails("at most 90", self.check(OPENER.replace("In my present job", "I like this work a lot, because every month begins with a question and ends with an answer that people can see on paper. " * 2 + "In my present job")))
        self.fails("290", self.check(OPENER, "--kind", "linkedin", "--to", KAISA, "--company", "Another Oy", "--note"))
        self.warns("praise", self.check(OPENER.replace("sounds like", "is impressive and sounds like")))
        self.warns("who is writing", self.check(OPENER.replace("My name is Inês Gonçalves and I am a payroll specialist in Tampere.", "It is good to have a name for the page now.")))

    def test_claims(self):
        self.person()
        for old, new, says in (("I checked every payslip", "I moved SAP and checked every payslip", "claims SAP"), ("In my present job", "In my job at Meridian Oyj", "'at Meridian Oyj'"),
                               ("no payment was wrong", "the errors fell by 45 percent", "45"), ("a payroll specialist in Tampere", "a payroll specialist with 20 years of experience", "Rule 107"),
                               ("In my present job I checked", "In my present job I used Netvisor and checked", "Netvisor"), ("The role of", "I applied for the role of", "Rule 80")):
            with self.subTest(says=says):
                self.assertIn(old, OPENER)
                self.fails(says, self.check(OPENER.replace(old, new).replace("\n", " ")))
        self.change("master-cv/master-cv-v1.md", "- Dates: Sep 2019 -- Feb 2023\n", "- Dates: Sep 2019 -- Feb 2023\n- Contract: permanent, part-time\n")
        self.warns("counts part-time work", self.check(OPENER.replace("a payroll specialist in Tampere", "a payroll specialist with 7 years of experience")))
        skills = OPENER.replace("The role of Payroll Specialist sounds like the same work.", "I have expertise in Mepco, monthly payroll and VAT returns.")
        self.clean(self.check(skills))
        self.fails("Kubernetes", self.check(skills.replace("monthly payroll", "Kubernetes")))
        self.warns("in these words", self.check(skills.replace("monthly payroll", "wage slips")))
        self.warns("names SAP", self.check(OPENER.replace("moves to\none system this year", "moves from SAP to one system this year")))
        self.clean(self.check(OPENER.replace("may I call you for ten\nminutes this week", "may I call on 14 January at 14:30 or between 16 and 17")))
        self.applied()
        self.clean(self.check(OPENER.replace("The role of Payroll Specialist sounds like", "I applied for the role of Payroll Specialist. It sounds like")))

    def test_something_specific(self):
        """One thing about their work, or the warning; the words around it are the same."""
        text = ("Hello Kaisa,\n\nthank you for accepting. I am a payroll specialist and I work with payroll, collective agreements, bank reconciliation and Excel. "
                "In my present job I checked every payslip of two sites, and no payment was wrong in the first month. THEIRS The role of Payroll Specialist sounds like the work "
                "I do now. May I call you for ten minutes this week, whenever a day is good for you?\n\nInês")
        for theirs, specific in (("I read that you make clothes for hospitals.", True), ("How do the three sites report their absences today?", True), ("You move the payroll of three sites to one system.", True),
                                 ("Your work clothes go to hospitals every week.", True), ("Your laundry in Lahti is new to me.", True), ("I read your advert with great interest.", False),
                                 ("Your company looks like a very good place to work.", False), ("I would love to join your team soon.", False)):
            got = self.check(text.replace("THEIRS", theirs))
            self.assertEqual(any("nothing in it names one specific thing" in w for w in got["warnings"]), not specific, (theirs, got))

    def test_another_language(self):
        self.person()
        text = ("Olá Kaisa,\n\nobrigada por aceitar. Chamo-me Inês Gonçalves e trabalho no processamento de salários em Tampere. Li que os salários de três lojas passam para um "
                "só sistema este ano. No meu trabalho atual comparei todos os recibos de dois locais durante uma mudança assim, e no primeiro mês nenhum pagamento saiu errado. "
                "O vosso lugar parece o mesmo trabalho com mais um local. Quem compara hoje as diferenças entre Tampere e Lahti, e posso telefonar esta semana?")
        self.clean(self.check(text))
        self.warns("SAP", self.check(text.replace("um só sistema", "SAP")))
        self.fails("no question", self.check(text.replace("?", ".")))


    def test_what_counts_as_i_applied(self):
        import validate_outreach as vo
        for text in ("I've applied for the job.", "I have just applied through your page.", "I applied last week.", "I have applied.", "my application for the role", "about my payroll job application",
                     "I sent my application yesterday.", "I have submitted an application to you.", "I sent you my application."):
            self.assertTrue(vo.APPLIED.search(text), text)
        for text in ("Before I apply, one question.", "I would like to apply for it.", "How do I apply?", "Where can I send my application?", "I applied the same rule to both sites.",
                     "I am preparing my application this week."):
            self.assertFalse(vo.APPLIED.search(text), text)

    def test_which_sentences_are_claims(self):
        import validate_outreach as vo
        for text, claim in (("I have used SAP for years.", True), ("In my present job I run SAP.", True), ("I read that you use SAP, and I have used it, too.", True),
                            ("I read that you are moving from SAP to one system.", False), ("You use SAP and Mepco.", False), ("May I ask how you use SAP?", False),
                            ("I would like to hear how you use SAP.", False), ("I saw your talk about SAP.", False), ("I am interested in the SAP job.", False)):
            self.assertEqual(bool(vo.re.search(r"\b(?:I|[Mm]y|[Ww]e|[Oo]ur)\b", vo.NEUTRAL.sub(" ", text))), claim, text)

    def test_greeting_and_signature(self):
        import validate_outreach as vo
        for text, name in (("Hello Kaisa,\n\nthank you", "Kaisa"), ("Hi Kaisa! Thank you", "Kaisa"), ("Dear Ms Lindström,\nmy name", "Ms Lindström"), ("Olá Kaisa, obrigada", "Kaisa"),
                           ("Sehr geehrte Frau Beispiel,\n\nich", "Frau Beispiel"), ("Highly paid people", ""), ("Hey there, a question", "there")):
            m = vo.GREETING.match(text)
            self.assertEqual(m.group(1).strip() if m else "", name, text)
        person = {"name": "Inês Gonçalves", "first": "Inês"}
        for end in ("Best regards,\nInês Gonçalves\n+358 00 555 0123\nines@example.org", "Kind regards\n\nInês", "Com os melhores cumprimentos,\nInes Goncalves", "Viele Grüße\nInês Gonçalves", "Thanks!\nInês"):
            self.assertEqual(vo.without_signature("May I call you?\n\n" + end, person), "May I call you?", end)


class People(Messages):
    def test_who_gets_it(self):
        self.fails("general address", self.mail(to="rekry@aurora.example"))
        self.fails("nobody reads", self.mail(to="no-reply@aurora.example"))
        self.fails("not one email address", self.mail(to="kaisa@aurora.example, matti@aurora.example"))
        self.fails("greeting says", self.mail(to="Matti Virtanen <matti@aurora.example>"))
        self.fails("is not a person", self.check(OPENER, "--kind", "linkedin", "--to", "Hiring Team", "--company", "aurora-textil"))
        self.clean(self.mail(to="Kaisa Lindström <kaisa.lindstrom@aurora.example>"))
        self.fails("Never, whatever the advert says", self.mail(company="Makela Metalli"))
        self.warns("does not stand in the saved advert", self.mail(EMAIL, "--formal", to="jobs@aurora.example"))
        self.warns("has not accepted", self.check())

    def test_nobody_twice(self):
        self.applied(contact_made={"who": KAISA, "channel": "email", "date": "2030-01-07"})
        self.fails("Rule 46", self.mail())
        self.clean(self.mail(EMAIL, "--followup"))
        self.ok("lib/tracker.py", "set", "--company", "Aurora Têxtil", "--field", "followup_sent", "--value", "2030-01-19")
        self.fails("no second one", self.mail(EMAIL, "--followup"))
        self.clean(self.mail(EMAIL, "--warm"))

    def test_what_the_ledger_knows(self):
        self.person("requested")
        self.warns("has not accepted", self.check())
        self.ok("lib/connections.py", "set", "--url", "in/kaisa-lindström", "--state", "accepted")
        self.clean(self.check())
        self.ok("lib/connections.py", "set", "--url", "in/kaisa-lindström", "--state", "opener_skipped", "--note", "no, not her")
        self.fails("no, not her", self.check())
        self.ok("lib/connections.py", "set", "--url", "in/kaisa-lindström", "--state", "replied", "--reply-text", "Please apply")
        self.fails("got a message before", self.check())
        short = "Hello Kaisa, thank you. I have sent my application through your page today."
        self.fails("Rule 80", self.check(short, "--kind", "linkedin", "--to", KAISA, "--company", "Aurora Têxtil", "--warm"))
        self.applied()
        self.clean(self.check(short, "--kind", "linkedin", "--to", KAISA, "--company", "Aurora Têxtil", "--warm"))

    def test_an_interview_company_is_warm(self):
        self.write("interviews/aurora-textil/interview.md", "# Interview\n")
        self.fails("Rule 84", self.mail())
        self.clean(self.mail(EMAIL, "--warm"))

    def test_subjects(self):
        for subject, says in (("", "needs --subject"), ("Quick question about the payroll", "every mass mailing"), ("Application for Payroll Specialist Tampere", "does not belong"),
                              ("Payroll", "words"), ("Payroll move of the three laundry sites in Tampere and Lahti", "characters"), ("Re: Payroll move of the Lahti site", "does not exist")):
            with self.subTest(subject=subject):
                self.fails(says, self.mail(subject=subject))
        self.warns("names nothing of theirs", self.mail(subject="A small thing about payslips"))
        self.clean(self.mail(EMAIL, "--warm", subject="Re: Payroll move of the Lahti site"))


class Approval(Messages):
    def test_the_way_to_a_yes(self):
        self.person()
        file = self.check()["review_file"]
        self.refused(GATE, "check", "--body-file", DRAFT, says="has not approved this text yet")
        self.refused(GATE, "approve", file, code=2, says="only the person approves")
        self.refused(GATE, "approve", file, "--user-approved", "  ", code=2)
        self.ok(GATE, "propose", file, "--note", "opener after the accepted request", says="PROPOSED")
        self.assertIn("waits for the person", self.ok(GATE, "--needs-review"))
        self.refused(GATE, "approve", file, "--user-approved", "yes", code=5, WAYSEEKER_SCHEDULED=1)
        self.ok(GATE, "approve", file, "--user-approved", "Yes, send it to Kaisa", says="APPROVED")
        self.ok(GATE, "approve", file, "--user-approved", "Yes", says="already approved")
        a = self.data(file)["approval"]
        self.assertEqual((a["approved_by"], a["user_words"], a["confirmation"], a["to"]), ("user", "Yes, send it to Kaisa", "chat", KAISA))
        self.assertIn('"type": "outreach_user_approval"', self.read("state/gate-overrides.jsonl"))
        self.ok(GATE, "check", "--body-file", DRAFT, "--to", "kaisa lindström", says="OK")
        self.ok(GATE, "check", "--body-stdin", stdin=" ".join(OPENER.split()))     # typed as one paragraph
        self.refused(GATE, "check", "--body-stdin", stdin=OPENER.replace("ten", "five"), says="nobody approved")
        self.refused(GATE, "check", "--body-file", DRAFT, "--to", "Matti Virtanen", says="another recipient")
        self.ok("lib/connections.py", "set", "--url", "in/kaisa-lindström", "--state", "opener_sent", "--opener-review", file)

    def test_another_text_needs_another_yes(self):
        self.person()
        file = self.check()["review_file"]
        self.ok(GATE, "approve", file, "--user-approved", "yes")
        self.assertNotIn("note", self.check())                        # the same text again keeps the approval
        self.ok(GATE, "check", "--body-file", DRAFT)
        got = self.check(OPENER, "--kind", "linkedin", "--to", "Kaisa Virtanen", "--company", "aurora-textil")
        self.assertIn("the approval is gone", got["note"])
        self.refused(GATE, "check", "--body-file", DRAFT)
        got = self.check(OPENER.replace("ten\nminutes", "a few minutes"))
        self.assertNotEqual(got["review_file"], file)
        self.refused(GATE, "check", "--body-file", DRAFT)
        self.write(DRAFT, "something else")
        self.refused(GATE, "approve", DRAFT, "--user-approved", "yes", says="not checked in its present form")

    def test_what_cannot_be_approved(self):
        bad = self.check(OPENER.replace("?", "."))["review_file"]
        self.refused(GATE, "approve", bad, "--user-approved", "yes", says="did not pass")
        self.refused(GATE, "propose", bad, says="did not pass")
        self.refused(GATE, "approve", "state/outreach-reviews/nothing.json", "--user-approved", "yes", says="does not exist")
        self.refused(GATE, "approve", "search-and-apply/profile.json", "--user-approved", "yes", says="is not a review")
        good = self.check()["review_file"]
        self.edit(good, lambda d: d.update(body=d["body"] + " P.S. Call me."))
        self.refused(GATE, "approve", good, "--user-approved", "yes", says="changed by hand")
        self.assertEqual(self.run_script(GATE).returncode, 2)

    def test_a_newer_draft_takes_the_place(self):
        self.person()
        one = self.check()["review_file"]
        two = self.check(OPENER.replace("ten\nminutes", "a few minutes"))["review_file"]
        self.ok(GATE, "propose", one)
        self.ok(GATE, "propose", two)
        self.assertNotIn("awaiting_user", self.data(one))
        self.assertIn("another text took its place", self.data(one)["notes"][0])
        self.edit(one, lambda d: d["validator"].update(checked_at="2030-01-01T00:00:00+00:00"))
        self.edit(two, lambda d: d["validator"].update(checked_at="2030-01-01T00:00:00+00:00"))
        self.ok(GATE, "approve", two, "--user-approved", "yes")
        self.edit(two, lambda d: d["approval"].update(approved_at="2030-01-02T00:00:00+00:00"))
        self.assertIn("a later text to this person was approved", self.ok(GATE, "--needs-review"))
        self.warns("another text to Kaisa Lindström was approved", self.check(OPENER.replace("ten\nminutes", "a moment")))


if __name__ == "__main__":
    unittest.main()
