"""validate_form_answers.py: every answer of a form is true and the person's own (Rules 50, 159)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, RECORD, Folder  # noqa: E402

CHECK = "validation/validate_form_answers.py"
FILE = f"{PACK}/form-answers.md"


def table(rows) -> str:
    return "# Form answers\n\n| Field | Required | Answer |\n|---|---|---|\n" + "".join(f"| {q} | no | {a} |\n" for q, a in rows)


class FormAnswers(Folder):
    def answer(self, rows) -> dict:
        self.write(FILE, rows if isinstance(rows, str) else table(rows))
        return self.verdict(CHECK, PACK)

    def expect(self, kind, cases) -> None:
        """One file with all questions: each one gives exactly the finding named beside it."""
        got = self.answer([(q, a) for q, a, _ in cases])
        for question, answer, says in cases:
            with self.subTest(question=question, answer=answer):
                hits = [f for f in got[kind] if question[:25] in f]
                self.assertTrue(any(says in f for f in hits), f"nothing says {says!r} about it:\n" + "\n".join(got["fails"] + got["warnings"]))

    def clean(self, rows) -> None:
        got = self.answer(rows)
        self.assertEqual((got["fails"], got["warnings"]), ([], []))

    def test_the_finished_example(self):
        got = self.verdict(CHECK, PACK)
        self.assertEqual((got["status"], got["pairs"], got["fails"], got["warnings"]), ("pass", 9, [], []))
        self.assertEqual(self.data(RECORD)["validator"]["form_answers"]["status"], "pass")
        self.assertEqual(self.data(RECORD)["status"], "unchecked")

    def test_true_answers_in_many_shapes(self):
        self.clean([("E-mail address", "ines.goncalves@example.org"), ("Name", "Inês Gonçalves"), ("Etunimi", "Inês"), ("Mobile phone", "0005550123"),
                    ("Are you legally authorised to work in the EU?", "Yes"), ("Do you need a work permit to work in Finland?", "No"),
                    ("Do you have a work permit?", "Not needed, any employer may hire me"), ("Are you authorized to work in the United States?", "No"),
                    ("Will you require visa sponsorship to work in the US?", "Yes"), ("Do you have at least 3 years of experience in payroll?", "Yes"),
                    ("How many years of payroll experience?", "3 to 5 years"), ("Total years of work experience", "more than 8"),
                    ("Which languages do you speak?", "Portuguese (native), English C1, Finnish B1"), ("English and Finnish", "C1 and B1"),
                    ("Do you speak fluent English?", "Yes"), ("Do you speak French?", "No"), ("Do you know Finnish employment law?", "Yes"),
                    ("Salary expectation per year", "42 000 €"), ("Salary, gross per month", "3.5k"), ("Have you worked with SAP?", "No"),
                    ("May we keep your data for other jobs?", "No"), ("Do you have a driving licence?", "No"), ("Date of birth", "prefer not to say"),
                    ("Password", "the person types it"), ("Personal identity code", "the person types it, never written here"), ("CV", "upload cv.tex"),
                    ("Notice period", "one month"), ("When can you start?", "1 March 2030")])

    def test_what_fails(self):
        self.expect("fails", [
            ("Email", "ines@example.com", "Rule 122"), ("First name", "Maria", "First name: Inês"), ("Phone number", "+358 00 111 2222", "config.md says"),
            ("Do you have the right to work in the USA?", "Yes", "for the USA: No"), ("Do you have the right to work in Finland?", "No", "the home country"),
            ("Do you need sponsorship for a visa in Finland?", "Yes", "Rule 159"), ("How good is your Finnish?", "fluent", "claims Finnish at about C1"),
            ("Do you speak Swedish?", "Yes", "nothing about this language"), ("Languages you speak", "English C2, Finnish B2", "claims English at about C2"),
            ("Years of experience in payroll", "6", "'years: payroll': 4"), ("Years of experience with VAT returns", "25", "adds up to"),
            ("Do you have five years of payroll experience?", "Yes", "'years: payroll': 4"), ("Do you know SAP HCM?", "Yes", "the honest answer is No"),
            ("Which systems do you use?", "Mepco and SAP", "claims SAP"), ("May we add you to our talent pool?", "Yes", "talent pools"),
            ("Do you have a driving licence, class B?", "Yes", "config.md says none"), ("Social security number", "010190-123A", "never stand in a file"),
            ("One-time code", "482913", "never stand in a file"), ("Attachment", "certificate.pdf", "not in the pack"),
            ("Why us?", "<<your answer>>", "still open"), ("Hobbies", "ask the person", "still open"), ("Shift work", "open", "still open")])
        text = " ".join(self.data(RECORD)["validator"]["form_answers"]["fails"])
        self.assertNotIn("010190", text)   # the finding never repeats the secret
        self.assertNotIn("482913", text)

    def test_what_only_warns(self):
        self.expect("warnings", [
            ("Salary request", "6000", "outside the salary band"), ("Your level of English", "B1", "less than the person has"),
            ("Years of experience in payroll", "2", "config.md gives more"), ("Years of experience with Excel", "6", "has no row 'Years"),
            ("Citizenship", "Portuguese", "only the person can have given"), ("Finnish skills from 1 to 5", "3", "names no level"),
            ("Date of birth", "3 May 1994", "Only the person decides"), ("City", "Lahti", "config.md says: Tampere"),
            ("Earliest start", "at once", "config.md says: 1 March 2030")])

    def test_part_time_years(self):
        self.change("master-cv/master-cv-v1.md", "- Dates: Sep 2019 -- Feb 2023\n", "- Dates: Sep 2019 -- Feb 2023\n- Contract: permanent, part-time\n")
        text = "I run the monthly payroll of two companies in Tampere, and I like to find out why two payslips differ. I bring 7 years of experience in payroll and accounting, and I would like to use them in your team."
        self.expect("warnings", [("Years of experience with Excel", "7", "of these"), ("Tell us about yourself", text, "counts part-time work")])
        self.assertEqual(self.answer([("Tell us about yourself", text)])["fails"], [])   # the dates carry the 7, so it need not stand in the master CV

    def test_no_guess_about_a_permit(self):
        self.change("search-and-apply/config.md", "| Right to work in the USA | No |", "| Right to work in the USA | <...> |")
        got = self.answer([("Are you authorized to work in the USA?", "No")])
        self.assertIn("Never guess it", got["fails"][0])
        self.change(f"{PACK}/meta-data.md", "**region:** home", "**region:** row")
        self.assertIn("this country", self.answer([("Do you have the right to work in the country of this job?", "Yes")])["fails"][0])
        self.change("search-and-apply/config.md", "| Right to work in the USA |", "| Right to work in Norway | Yes, until 2031 |\n| Right to work in the USA |")
        self.clean([("Do you have the right to work in Norway?", "Yes")])

    def test_free_text(self):
        good = ("In my present job I check every payslip of two sites, and I like the moment when the last question of the month is answered. "
                "I would like to do that with your three sites.")
        block = "# Form answers\n\n### Q1. What do you like about your work? (at most 300 characters)\n\n**Answer:** {}\n\n> a note for the person\n"
        self.clean(block.format(good))
        for text, says in ((good.replace("your three", "your 12"), "number(s) 12"), (good + " Unfortunately I have never used your system.", "Rule 152.7"),
                           (good + " I am passionate about payroll.", "banned phrase"), (good + " I also know Netvisor very well.", "names Netvisor"),
                           (good + " I have used SAP every day.", "claims SAP"), (good + " " + good, "the form takes 300"),
                           (good + " I have 15 years of experience.", "Rule 1"), (good.replace(", and I", " — I"), "long dash")):
            with self.subTest(says=says):
                self.assertIn(says, " ".join(self.answer(block.format(text))["fails"]))
        copied = good + " Take part in the move to the new system."
        self.assertIn("words of the advert", " ".join(self.answer(block.format(copied))["warnings"]))
        self.clean(block.replace("What do you like about your work?", "Have you worked with SAP? Tell us more").format(
            "No. I use Mepco every day, and the way from the recorded hours to the payslip is the same: collect, check, correct, pay, and explain."))
        self.assertIn("claims SAP", " ".join(self.answer(block.format("No doubt I am a good fit, because I use payroll systems every day at work. I use SAP every day, too, for all sites."))["fails"]))

    def test_other_languages(self):
        self.change(f"{PACK}/meta-data.md", "**language:** en", "**language:** pt")
        self.clean([("Tem autorização de trabalho na Finland?", "Sim"), ("Nível de inglês", "C1"), ("Fala finlandês?", "Sim, B1"), ("Apelido", "Gonçalves"),
                    ("Correio eletrónico (e-mail)", "ines.goncalves@example.org")])
        got = self.answer([("Fala francês?", "Sim"), ("Suomen kielen taito", "sujuva"), ("Hetu", "010190-123A")])
        self.assertEqual(len(got["fails"]), 3, got["fails"])

    def test_required_and_empty(self):
        got = self.answer("| Field | Required | Answer |\n|---|---|---|\n| Website | yes | |\n| Permit number (only if you have one) | yes | n/a |\n| Street | no | leave empty |\n\n"
                          "### Q1. Anything else? (required)\n\n**Answer:**\n\n### Q2. Your question?\n\n```text\nWho checks the first payroll?\n```\n")
        self.assertEqual(len(got["fails"]), 2, got["fails"])
        self.assertIn("no question with an answer", self.answer("# Form answers\n\nnothing yet\n")["fails"][0])

    def test_the_file_and_the_folder(self):
        self.path(FILE).unlink()
        self.refused(CHECK, PACK, code=2, says="does not exist")
        self.refused(CHECK, code=2)
        self.write(FILE, "\ufeff" + table([("First name", "Inês")]).replace("\n", "\r\n"))   # saved by a Windows editor
        self.assertEqual(self.verdict(CHECK, PACK)["pairs"], 1)


if __name__ == "__main__":
    unittest.main()
