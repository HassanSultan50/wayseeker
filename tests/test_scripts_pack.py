"""validate_application.py: one mistake at a time in the pack of the invented Inês (Rule 155); and the keyword check (Rule 150)."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, RECORD, SCRIPTS, Folder  # noqa: E402

sys.path.insert(0, str(SCRIPTS / "validation"))
import facts  # noqa: E402
import validate_application as check  # noqa: E402

CHECK, KEYWORDS = "validation/validate_application.py", "validation/ats_keyword_check.py"
CV, LETTER, META, REACH = (f"{PACK}/{n}" for n in ("cv.tex", "cover_letter.tex", "meta-data.md", "reach.md"))
LINE = "Run the monthly payroll of two companies, from the absence reports to the payslips."


class OneMistake(Folder):
    built = True

    def after(self, file, old, new) -> dict:
        """The verdict after one change; a changed .tex gets its new PDF. The folder is as before afterwards."""
        names = [f"{PACK}/{p.name}" for p in self.path(PACK).iterdir()] + ["state/builds.json"]
        before = {n: self.path(n).read_bytes() for n in names}
        if old is None:
            self.write(file, new)
        else:
            self.change(file, old, new)
        if file.endswith(".tex"):
            self.build(Path(file).stem)
        answer = self.verdict(CHECK, PACK)
        for n, data in before.items():
            self.path(n).write_bytes(data)
        return answer

    def fails(self, says, file, old, new):
        got = self.after(file, old, new)
        self.assertTrue(any(says in f for f in got["fails"]), f"{new!r} should fail with {says!r}\n" + "\n".join(got["fails"] + got["warnings"]))

    def warns(self, says, file, old, new):
        got = self.after(file, old, new)
        self.assertEqual(got["fails"], [], new)
        self.assertTrue(any(says in w for w in got["warnings"]), f"{new!r} should warn with {says!r}\n" + "\n".join(got["warnings"]))

    def test_the_finished_example(self):
        got = self.verdict(CHECK, PACK)
        self.assertEqual((got["fails"], got["warnings"]), ([], []))
        self.assertEqual(self.data(RECORD)["validator"]["status"], "pass")

    def test_the_facts_of_the_cv(self):
        """Rules 1, 91, 94, 97, 98, 99, 107."""
        self.fails("does not stand in section 4 of the master CV", CV, r"{M\"akel\"a Metalli Oy}{Tampere}", "{Nordic Steel Oy}{Tampere}")
        self.fails("is not the one of the master CV", CV, "{Payroll Specialist}{Mar 2023 -- Present}", "{Payroll Manager}{Mar 2023 -- Present}")
        self.fails("is not a date of the master CV", CV, "{Mar 2023 -- Present}", "{Jan 2023 -- Present}")
        self.fails("in the master CV this job has ended", CV, "{Sep 2019 -- Feb 2023}", "{Sep 2019 -- Present}")
        self.fails("skills that the master CV does not show: Tableau", CV, "Mepco, Excel, Power Query, VAT", "Mepco, Excel, Tableau, VAT")
        self.fails("never-claim.txt", CV, "Mepco, Excel, Power Query, VAT", "Mepco, SAP, Excel, VAT")
        self.fails("numbers that stand neither", CV, LINE, "Run the monthly payroll of two companies with 350 employees.")
        self.fails("the work in the master CV adds up to", CV, "with years of monthly payroll", "with 25 years of monthly payroll")
        self.change("master-cv/master-cv-v1.md", "- Dates: Sep 2019 -- Feb 2023\n", "- Dates: Sep 2019 -- Feb 2023\n- Contract: permanent, part-time\n")
        self.warns("counts part-time work like full-time work", CV, "with years of monthly payroll", "with 7 years of monthly payroll")

    def test_the_words(self):
        """Rules 2, 20, 101, 152.6, 152.7, 155.1."""
        self.fails("is not on the list of headings", CV, r"\section{Languages}", r"\section{Additional Information}")
        self.fails("a banned phrase", CV, LINE, "Run the monthly payroll and am passionate about it.")
        self.fails("a sentence that says what is missing", LETTER, "I work with lists and I talk to people.", "I have no experience with SAP. I work with lists and people.")
        self.fails("a placeholder", CV, LINE, "Run the monthly payroll. TODO")
        self.fails("a bar | in a sentence", LETTER, "I work with lists and I talk to people.", "I work with lists $|$ people.")
        self.fails("etc.", CV, LINE, "Run the monthly payroll, absences etc. every month.")
        self.fails("the advert", CV, LINE, "Take responsibility for the monthly payroll, answer the questions of our employees, and take part in the move to the new system.")

    def test_a_long_dash(self):
        """Rule 2: never in a sentence; a range of dates keeps its short one in every language."""
        for text, bad in (("lists — and people", True), ("lists – and people", True), ("three sites – 140 people – each month", True), ("Mar 2023 – Present", False),
                          ("syyskuu 2019 – 2023", False), ("mar. 2023 – atualmente", False), ("9–17", False)):
            found = check.Findings()
            check.check_words(SimpleNamespace(text={"cv.pdf": text}, english=True, sections=lambda: [], letter_body=lambda: ""), found)
            self.assertEqual(any("a long dash" in f for f in found.fails), bad, text)

    def test_the_letter(self):
        """Rules 95, 152.5."""
        self.fails("does not name Aurora Têxtil", LETTER, None, self.read(LETTER).replace("Aurora Têxtil Oy", "Nordwind Oy").replace("Aurora Têxtil", "Nordwind"))
        self.fails("is no employer of the master CV", LETTER, r"In my present job at Mäkelä Metalli I went", "When I worked at Volvo Trucks I went")
        text = self.read(LETTER)
        story, weeks, end = (text.index(s) for s in ("In my present job at Mäkelä Metalli I went", "In the first weeks with you", "I use Finnish at work"))
        self.warns("words between greeting and sign-off", LETTER, text[story:end], "")
        got = self.after(LETTER, text[weeks:end], "")   # nothing true to say about the first weeks: the letter goes without them
        self.assertEqual((got["fails"], got["warnings"]), ([], []))

    def test_the_letter_to_somebody_else(self):
        self.ok("lib/day_queue.py", "add", "--json", json.dumps({"company": "Nordwind Oy", "role": "Clerk", "url": "https://example.com/9", "source": "person", "lane": "books"}))
        self.warns("names Nordwind Oy, another employer of your list", LETTER, "I work with lists and I talk to people.", "I work with lists, like Nordwind Oy, and I talk to people.")

    def test_the_header_of_the_notes(self):
        """Rules 89, 135, 136, 163, 165, 169."""
        for says, old, new in (("higher than its components", "8/10", "9.5/10"), ("below the floor of 7", "8/10", "6/10"), ("submission_blockers is not empty", "submission_blockers:** []", "submission_blockers:** licence missing"),
                               ("lane 'it' is not one of", "**lane:** payroll", "**lane:** it"), ("region 'fi' is not one of", "**region:** home", "**region:** fi"),
                               ("honest_match_score is missing", "> **honest_match_score:** 8/10\n", ""), ("'## Weakest point' is missing", "## Weakest point", "## Something")):
            self.fails(says, META, old, new)
        text = self.read(META).replace("8/10", "6/10").replace("**ceiling_reason:** none", "**ceiling_reason:** SAP is demanded")
        self.assertEqual(self.after(META, None, text.replace("**user_directed:** no", "**user_directed:** yes, she named this job"))["fails"], [])
        self.fails("is below 5: such a pack is never built", META, None, text.replace("6/10", "4.5/10").replace("**user_directed:** no", "**user_directed:** yes"))

    def test_the_person_behind_the_role(self):
        """Rule 157, with names in any alphabet."""
        for text, says in (("Contact: the hiring team\nChannel: email", "names nobody"), ("Contact: none found", "which pages were checked"), ("Contact: Kaisa Lindström, manager", "no line 'Channel:'")):
            self.fails(says, REACH, None, f"# Reach\n\n## Warm path\n{text}\n")
        self.fails("no section '## Warm path'", REACH, None, "# Reach\nKaisa Lindström\n")
        for who in ("Łukasz Żółkiewski, kierownik", "山田太郎, 部長", "Nuno d'Água"):
            self.assertEqual(self.after(REACH, None, f"# Reach\n\n## Warm path\n- **Contact:** {who}\n- **Channel:** phone\n")["fails"], [], who)
        self.warns("nobody was found", REACH, None, "# Reach\n\n## Warm path\nContact: none found. Checked: https://example.com/team, LinkedIn. Fallback: the phone number.\n")

    def test_the_pdfs(self):
        """Rules 78, 82, 100, 103."""
        self.change(CV, LINE, "Run the monthly payroll of two companies.")
        self.assertIn("cv.tex was changed after cv.pdf was built", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.build()
        self.assertEqual(self.verdict(CHECK, PACK)["fails"], [])
        copy = self.path(f"{PACK}/Ines-Goncalves-CV-Payroll-Specialist.pdf")
        copy.write_bytes(b"%PDF-1.4 something else")
        self.assertIn("is not identical to cv.pdf", " ".join(self.verdict(CHECK, PACK)["fails"]))
        copy.unlink()
        self.assertIn("the named copy of cv.pdf is missing", " ".join(self.verdict(CHECK, PACK)["warnings"]))
        self.build(pages=2)
        self.assertIn("2 pages, the limit is 1", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.build(overfull=["12 pt past the margin, line 9: x"])
        self.assertIn("run past the margin", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.build()
        self.fails("never a smaller font", CV, r"\section{Education}", r"\small\section{Education}")
        self.fails("changes the margins of the template", CV, "]{geometry}", ",left=0.5cm]{geometry}")
        self.write("state/builds.json", {})
        self.assertIn("was not built with python scripts/build_pdf.py", " ".join(self.verdict(CHECK, PACK)["fails"]))

    def test_missing_and_foreign_files(self):
        for name in ("reach.md", "form-answers.md", "posting.md"):
            self.path(f"{PACK}/{name}").unlink()
        self.write(f"{PACK}/message.txt", "x")
        got = self.verdict(CHECK, PACK)
        for says in ("reach.md is missing", "form-answers.md is missing", "posting.md is missing"):
            self.assertIn(says, " ".join(got["fails"]))
        self.assertIn("message.txt does not belong into a pack", " ".join(got["warnings"]))
        self.refused(CHECK, "cvs/nobody/nothing", code=2)

    def test_a_folder_written_the_windows_way(self):
        self.assertEqual(self.verdict(CHECK, PACK.replace("/", "\\"))["status"], "pass")
        self.assertEqual(self.verdict(CHECK, str(self.path(PACK)))["status"], "pass")

    def test_an_application_in_another_language(self):
        """The word lists are English; the facts, the pages and the copied sentences count in every language."""
        self.change(META, "**language:** en", "**language:** pt")
        for old, new in ((r"\section{Skills}", r"\section{Compet\^{e}ncias}"), (r"\section{Work Experience}", r"\section{Experiência Profissional}"), (r"\section{Education}", r"\section{Forma\c{c}\~{a}o}")):
            self.change(CV, old, new)
        self.build()
        self.assertEqual(self.verdict(CHECK, PACK)["fails"], [])
        self.assertEqual(self.after(CV, LINE, "Processamento salarial mensal de duas empresas, TODO o mês")["fails"], ["cv.pdf: 'TODO' is a placeholder (Rule 20)"])
        self.fails("does not stand in section 4", CV, r"{M\"akel\"a Metalli Oy}{Tampere}", "{Aço Nórdico Lda}{Tampere}")
        self.fails("numbers that stand neither", CV, LINE, "Processamento salarial de 350 pessoas.")

    def test_a_section_name_of_ones_own(self):
        """The usual names of other languages are known; any other one counts once it stands in profile.json (Rule 102)."""
        self.change(META, "**language:** en", "**language:** de")
        self.change(CV, r"\section{Skills}", r"\section{Was ich kann}")
        self.build()
        self.assertIn("no section for the skills", " ".join(self.verdict(CHECK, PACK)["fails"]))
        self.edit("search-and-apply/profile.json", lambda p: p.update(cv_headings={"skills": ["Was ich kann"]}))
        self.assertEqual(self.verdict(CHECK, PACK)["fails"], [])


    def test_dates_in_figures(self):
        """3/2023 and 03.2023 are dates, not numbers; a wrong one is still found (Rules 1, 97)."""
        self.change(META, "**language:** en", "**language:** fi")
        for old, new in (("{Mar 2023 -- Present}", "{3/2023 -- nykyinen}"), ("{Sep 2019 -- Feb 2023}", "{09.2019 -- 02.2023}"), ("Sep 2016 -- Jun 2019", "9/2016--6/2019")):
            self.change(CV, old, new)
        self.build()
        self.assertEqual(self.verdict(CHECK, PACK)["fails"], [])
        self.fails("4/2023 at Mäkelä Metalli Oy is not a date of the master CV", CV, "{3/2023 -- nykyinen}", "{4/2023 -- nykyinen}")
        self.fails("3/2022 at Mäkelä Metalli Oy is not a date of the master CV", CV, "{3/2023 -- nykyinen}", "{3/2022 -- nykyinen}")
        self.fails("years that do not stand in the master CV: 2015", CV, "9/2016--6/2019", "9/2015--6/2019")
        self.fails("numbers that stand neither in the master CV nor in the advert: 13", CV, "9/2016--6/2019", "13/2016--6/2019")


class Dates(unittest.TestCase):
    """facts.py: what is a number, what is a date."""

    def test_every_form(self):
        for text, numbers, years, months in (
                ("Mar 2023 -- Aug 2025", (), ("2023", "2025"), ((2023, 3), (2025, 8))), ("3/2023-8/2025.", (), ("2023", "2025"), ((2023, 3), (2025, 8))), ("03.2023.", (), ("2023",), ((2023, 3),)),
                ("03-2023", (), ("2023",), ((2023, 3),)), ("2023-03 – 2025-08", (), ("2023", "2025"), ((2023, 3), (2025, 8))), ("12.3.2023", (), ("2023",), ((2023, 3),)),
                ("2019-2023", (), ("2019", "2023"), ()), ("2022/23", (), ("2022", "2023"), ()), ("2023年3月", (), ("2023",), ()), ("Q1/2023", (), (), ()), ("13/2023", ("13",), (), ()),
                ("7,5 of 1.200", ("7.5", "1200"), (), ()), ("open 24/7", ("24", "7"), (), ()), ("in 2023 40 %", ("40",), ("2023",), ())):
            got = facts.numbers(text), facts.years_in(text), facts.month_years(text)
            self.assertEqual(got, (set(numbers), set(years), set(months)), text)
        self.assertEqual(facts.month_years("Mar 2023, 4/2024", words=False), {(2024, 4)})
        self.assertAlmostEqual(facts.years_of("01/2020 -- 12/2020 and 2021-01 -- 2021-06"), 1.5)

    def test_part_time_years_stand_apart(self):
        """Rule 107: 2 years full time and 2 part time are not said as 4 years of full work."""
        jobs = "## 4. Work\n\n### 4.1 Tester -- Alpha Oy\n\n- Dates: 01/2020 -- 12/2021\n- Contract: permanent, full-time\n\n### 4.2 Trainee -- Beta Oy\n\n- Dates: 01/2018 -- 12/2019\n- Contract: {}\n"
        for word in ("trainee, part-time", "part time, 20 hours a week", "osa-aikainen", "Teilzeit", "temps partiel", "tiempo parcial", "a tempo parcial", "deltid"):
            cv = facts.MasterCV(jobs.format(word))
            self.assertEqual((cv.work_years, cv.full_years), (4, 2), word)
            self.assertEqual(cv.years_text, "4.0 years, of these 2.0 full time and 2.0 part time")
            self.assertEqual([cv.years_problem(n)[0] for n in (2, 4, 5)], [False, False, True])
            self.assertEqual([bool(cv.years_problem(n)[1]) for n in (2, 4, 5)], [False, True, True])
        whole = facts.MasterCV(jobs.format("permanent"))
        self.assertEqual((whole.full_years, whole.years_text, whole.years_problem(4)), (4, "4.0 years", (False, "")))
        self.assertIn("say that it was part time", facts.MasterCV(jobs.format("deltid").replace("full-time", "part-time")).years_problem(4)[1])


class Keywords(Folder):
    built = True

    def check(self, terms, *args):
        self.write("state/tmp/terms.txt", terms)
        self.write(f"{PACK}/ats-terms.txt", terms)
        return self.run_script(KEYWORDS, f"{PACK}/cv.pdf", f"{PACK}/ats-terms.txt", *args)

    def test_the_finished_example(self):
        said = self.ok(KEYWORDS, f"{PACK}/cv.pdf", f"{PACK}/ats-terms.txt")
        self.assertIn("RESULT: OK", said)
        self.assertRegex(said, r"GAP[^\n]+\n  T3  SAP\n  T3  Netvisor")

    def test_a_term_with_proof_is_missing(self):
        done = self.check("T1: absence reporting\nPayroll Specialist\n")   # the master CV shows it, the CV does not say it so
        self.assertEqual((done.returncode, "first-tier term(s) with proof are missing: absence reporting" in done.out), (1, True), done.out)

    def test_the_total(self):
        self.assertEqual(self.check("T1: Excel\nT3: SAP\n").returncode, 0)
        self.assertIn("50% is below --min-overall 85", self.check("T1: Excel\nT3: SAP\n", "--min-overall", "85").out)

    def test_what_cannot_be_read(self):
        self.assertIn("holds no term", self.check("# nothing\n").out)
        self.path(f"{PACK}/cv.pdf").write_bytes(b"no pdf")
        self.assertEqual(self.check("T1: Excel\n").returncode, 2)
        self.refused(KEYWORDS, f"{PACK}/gone.pdf", f"{PACK}/ats-terms.txt", code=2, says="does not exist")


if __name__ == "__main__":
    unittest.main()
