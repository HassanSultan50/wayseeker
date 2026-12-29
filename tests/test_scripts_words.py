"""settings.py and text_tools.py: every country, every language, every spelling of a name; and a plain message for every mistake."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PROFILE, REPO, Folder, pymupdf  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import build_pdf  # noqa: E402
import facts  # noqa: E402
import paths  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402

SETTINGS, WORDS, QUEUE = "lib/settings.py", "lib/text_tools.py", "lib/day_queue.py"


class Names(unittest.TestCase):
    """One person or one employer in all the spellings that turn up."""

    def test_folder_names(self):
        for name, folder in (("Aurora Têxtil Oy", "aurora-textil"), ("Müller & Söhne GmbH", "muller-and-sohne"), ("Łódź Księgowość Sp. z o.o.", "lodz-ksiegowosc"), ("L'Oréal S.A.", "l-oreal"),
                             ("Exemplo, Lda.", "exemplo"), ("Nordic Group", "nordic-group"), ("Örsted A/S", "orsted"), ("AB", "ab"), ("  ", "")):
            self.assertEqual(tt.company_slug(name), folder, name)
        for name, folder in (("C++ / C# Developer (m/f/d)", "cpp-csharp-developer-m-f-d"), ("Sr. .NET Engineer", "sr-net-engineer"), ("Con", "con-1"), ("Küche & Service", "kuche-and-service")):
            self.assertEqual(tt.slug(name), folder, name)
        code = tt.slug("東京株式会社")   # another alphabet: a short code that is always the same
        self.assertRegex(code, r"^name-[0-9a-f]{8}$")
        self.assertEqual(code, tt.slug("東京株式会社"))
        self.assertLessEqual(len(tt.slug("a very long name " * 20)), 60)

    def test_the_same_employer(self):
        for a, b in (("Müller & Söhne GmbH", "Mueller und Soehne"), ("Müller & Söhne", "muller-and-sohne"), ("Aurora Têxtil Oy", "AURORA TEXTIL"), ("Example Ltd", "Example"),
                     ("Ação e Cia Ltda", "Acao e Cia"), ("Mäkelä", "Makela"), ("Ma\u0308kela\u0308", "Mäkelä")):
            self.assertTrue(tt.same_company(a, b), (a, b))
        for a, b in (("Aurora", "Aurora Textil"), ("Example", "Sample"), ("", ""), ("Oy", "")):
            self.assertFalse(tt.same_company(a, b), (a, b))

    def test_names_in_file_names(self):
        self.assertEqual(tt.file_words("Senior Accountant (m/f/d)"), "Senior-Accountant")
        self.assertEqual(tt.file_words("Contabilista Sénior & Payroll"), "Contabilista-Senior-and-Payroll")


class Latex(unittest.TestCase):
    """LaTeX, PDF and Markdown spell one letter in three ways."""

    def test_accents(self):
        for tex, text in ((r"S\~{a}o Jos\'e", "São José"), (r"Gon\c{c}alves", "Gonçalves"), (r"M\"akel\"a", "Mäkelä"), (r"\L{}\'od\'z", "Łódź"), (r"\v{C}ech", "Čech"), (r"\AA{}rhus", "Århus"),
                          (r"Stra\ss{}e", "Straße"), (r"\'\i ndice", "índice"), (r"{\"o}l", "öl"), (r"Research \& Development, 40\,\%", "Research & Development, 40 %")):
            self.assertEqual(" ".join(tt.tex_to_text(tex).split()), text, tex)

    def test_what_a_reader_sees(self):
        tex = "\\documentclass{article}\nin the head\n\\begin{document}\nMar 2023 -- Present % a note\n\\href{mailto:a@example.org}{a@example.org}\\vspace{3pt}\\textbf{Bold} 40\\% \\end{document} after"
        self.assertEqual(" ".join(tt.tex_to_text(tex).split()), "Mar 2023 – Present a@example.org Bold 40%")
        self.assertEqual(tt.tex_arguments(r"\resumeSubheading{A \{x\}}{B {b}}" + "\n  {C}{D} \\other{E}", "resumeSubheading"), [[r"A \{x\}", "B {b}", "C", "D"]])

    def test_letters_that_fall_apart_in_a_pdf(self):
        for raw, text in (("H¨am¨al¨ainen t¨oit¨a p¨a¨a", "Hämäläinen töitä pää"), ("Ha¨ma¨la¨inen to¨ita¨ pa¨a¨", "Hämäläinen töitä pää"),   # before the letter, behind it
                          ("Jos´e Mar´ıa L´opez", "José María López"), ("Jose´ Marı´a Lo´pez", "José María López"), ("premi`ere exp´erience", "première expérience"),
                          ("Gon¸calves", "Gonçalves"), ("Gonc¸alves", "Gonçalves"), ("C¸ elik", "Çelik"), ("genc¸ adam", "genç adam"), ("S˜ao Jo˜ao", "São João"),
                          ("t¨am¨a ˚\nAke", "tämä Åke"), ("oﬃce", "office"), ("e\u0301", "é")):
            self.assertEqual(tt.clean_pdf_text(raw), text, raw)

    def test_an_accent_typed_for_an_apostrophe(self):
        for text in ("Bachelor´s degree", "I don´t and I´ll", "Sean O´Brien", "our customers´ data", "l´entreprise à Lyon", "since ´98", "the `code` of Aino", "tämä /˜anna"):
            self.assertEqual(tt.clean_pdf_text(text), text)
        for a, b in (("Sean O´Brien", "Sean O'Brien"), ("Bachelor´s", "Bachelor’s"), ("L´Oréal", "L'Oréal")):
            self.assertEqual(tt.fold(a), tt.fold(b))
        self.assertEqual(facts.words("Master´s thesis"), facts.words("Master's thesis"))

    @unittest.skipIf(pymupdf is None or build_pdf.find_program("pdflatex") is None, "LaTeX or pymupdf is not installed on this computer")
    def test_a_pdf_with_the_old_fonts(self):
        """Without the T1 fonts of the template, LaTeX draws an accent and a letter; a CV somebody brings along may be made so."""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "old.tex").write_text(r"""\documentclass{article}\begin{document}\pagestyle{empty}{\Huge \r{A}ke H\"am\"al\"ainen}

p\"a\"a t\"oit\"a Jos\'e L\'opez Gon\c{c}alves \c{C}elik Dvo\v{r}\'ak S\~ao Paulo\end{document}""", encoding="utf-8")
            subprocess.run([str(build_pdf.find_program("pdflatex")), "-interaction=nonstopmode", "-halt-on-error", "old.tex"], cwd=folder, check=True, capture_output=True)
            self.assertIn("¨", tt.pdf_raw_text(Path(folder, "old.pdf")))
            self.assertEqual(" ".join(tt.pdf_text(Path(folder, "old.pdf")).split()), "Åke Hämäläinen pää töitä José López Gonçalves Çelik Dvořák São Paulo")

    @unittest.skipIf(pymupdf is None, "the package pymupdf is not installed")
    def test_no_pdf(self):
        with self.assertRaises(paths.PipelineError):
            tt.pdf_text(REPO / "README.md" / "nothing.pdf")


class Settings(Folder):
    """search-and-apply/profile.json"""
    FILE = "search-and-apply/profile.json"

    def test_the_finished_example(self):
        self.ok(SETTINGS, says="profile: ok")
        self.path(self.FILE).unlink()
        self.ok(SETTINGS, says="the defaults count")

    def test_every_mistake_is_named(self):
        for key, value, says in (("fit_floor", 70, "fit_floor must be a number from 0 to 10 (found 70)"), ("fit_floor", "7", "fit_floor must be a number"), ("your_call_floor", 9, "must not be above fit_floor"),
                                 ("regions", ["eu", "home"], "regions must start with"), ("lanes", [], "at least one lane"), ("lanes", [{"id": "My Lane", "name": "x", "families": ["a"]}], "a lane id must be a short word"),
                                 ("cv_max_pages", 1.5, "whole number"), ("languages", [{"name": "English", "level": "good"}], "level must be A1"), ("linkedin", {"mode": "auto"}, "off, draft or live"),
                                 ("linkedin", {"window": ["18:00", "07:00"]}, "linkedin.window"), ("schedule", {"times": ["7.30"]}, "schedule.times"), ("candidate", {"file_name": "Inês G."}, "candidate.file_name"),
                                 ("home", {"code": "Finland"}, "two-letter country code"), ("cv_headings", {"skills": "Skills"}, "cv_headings.skills")):
            self.write(self.FILE, {**PROFILE, key: value})
            self.assertIn(says, self.refused(SETTINGS), (key, value))
            self.assertIn("needs a correction", self.refused(QUEUE, "add", "--json", '{"company": "A", "role": "B", "url": "c", "source": "person", "lane": "payroll"}', code=2))
        self.write(self.FILE, "{broken")
        self.refused(SETTINGS, code=2, says="not valid JSON")

    def test_a_time_zone_nobody_knows(self):
        """Windows without the package tzdata, or a slip of the pen: the clock of the computer counts, nothing stops."""
        self.edit(self.FILE, lambda p: p["home"].update(timezone="Mars/Olympus"))
        self.ok(SETTINGS, says="its own clock counts")
        self.ok("lib/connections.py", "due")
        with mock.patch.object(settings, "raw", lambda: {"home": {"timezone": "Europe/Lisbon"}}), mock.patch.dict(sys.modules, {"zoneinfo": None}):
            self.assertIsNotNone(settings.tz())

    def test_the_template(self):
        """templates/profile.template.json says the same as the defaults."""
        data = json.loads((REPO / "templates/profile.template.json").read_text(encoding="utf-8"))
        self.assertEqual(settings._merge(settings.DEFAULTS, {k: v for k, v in data.items() if not k.startswith("_")}), settings.DEFAULTS)
        self.assertEqual(settings.problems(settings.DEFAULTS), [])

    def test_the_standing_answers(self):
        with mock.patch.object(settings, "CONFIG", self.path("search-and-apply/config.md")):
            got = settings.standing_answers()
            self.assertEqual((got["email"], got["first name"]), ("ines.goncalves@example.org", "Inês"))
            self.assertNotIn("notice period", got)   # <none, or how long> is not decided yet
            self.assertEqual(settings.person(), {"name": "Inês Gonçalves", "first": "Inês", "last": "Gonçalves", "email": "ines.goncalves@example.org", "phone": "+358 00 555 0123"})

    def test_a_scheduled_run(self):
        run = self.path("state/run.json")
        soon, past = ((datetime.now(timezone.utc) + timedelta(hours=h)).isoformat() for h in (1, -1))
        with mock.patch.object(settings, "RUN", run), mock.patch.dict(os.environ):
            os.environ.pop("WAYSEEKER_SCHEDULED", None)
            for data, wanted in (({"kind": "scheduled", "started_at": past, "expires_at": soon}, True), ({"kind": "interactive", "started_at": past, "expires_at": soon}, False),
                                 ({"kind": "scheduled", "started_at": past, "expires_at": past}, False), ({"kind": "scheduled", "started_at": past, "expires_at": soon, "ended_at": past}, False), ([], False)):
                self.write("state/run.json", data)
                self.assertEqual(settings.scheduled_run(), wanted, data)
            os.environ["WAYSEEKER_SCHEDULED"] = "1"
            self.assertTrue(settings.scheduled_run())


class Paths(Folder):
    """A folder with a space and an accent, and paths as Windows and as people write them."""

    def test_a_path_in_any_form(self):
        with mock.patch.object(paths, "ROOT", self.root.resolve()):
            wanted = self.path("search-and-apply/config.md").resolve()
            for typed in ("search-and-apply/config.md", "search-and-apply\\config.md", '"search-and-apply/config.md"', str(wanted)):
                self.assertEqual(paths.locate(typed), wanted, typed)
            self.assertEqual(paths.rel(paths.locate("cvs\\new firm\\a role")), "cvs/new firm/a role")

    def test_a_line_to_type(self):
        """A person's own terminal knows the word python as nothing, or as an old one, so the line names the program."""
        script, root = "scripts/doctor.py", self.root.resolve()
        inside, outside = root / ".venv" / "bin" / "python", root.parent / "Python312" / "python"
        with mock.patch.object(paths, "ROOT", root):
            for program, line in ((inside, os.path.join(".venv", "bin", "python") + f" {script} --only latex"), ("python3", f"python3 {script} --only latex")):
                with mock.patch.object(sys, "executable", str(program)):
                    self.assertEqual(paths.typed(script, "--only", "latex"), line)
            for system, start in (("nt", '& "'), ("posix", "'")):
                with mock.patch.object(sys, "executable", str(outside / "a b")), mock.patch.object(paths.os, "name", system):
                    self.assertTrue(paths.typed(script).startswith(start))

    def test_the_command_line(self):
        self.assertEqual(self.ok(WORDS, "company", "Aurora Têxtil Oy").strip(), "aurora-textil")
        self.assertEqual(self.ok(WORDS, "slug", "Payroll Specialist (m/f/d)").strip(), "payroll-specialist-m-f-d")
        self.refused(WORDS, code=2)


if __name__ == "__main__":
    unittest.main()
