"""build_pdf.py: LaTeX is found wherever an installer puts it, its messages become plain words, and the same text gives the same file (Rules 78, 82, 100)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, REPO, Folder  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import build_pdf  # noqa: E402

BUILD = "build_pdf.py"
WINDOWS = os.name == "nt"


class Search(unittest.TestCase):
    """Where pdflatex is looked for: the folder the installer noted, the PATH, the usual places."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="Inês LaTeX "))
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)

    def program(self, folder, name="pdflatex") -> Path:
        p = self.base / folder / (name + ".exe" if WINDOWS else name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("not a real program", encoding="utf-8")
        p.chmod(0o755)
        return p

    def noted(self, text):
        """state/setup.json holds this text."""
        file = self.base / "setup.json"
        file.write_text(text, encoding="utf-8")
        return mock.patch.object(build_pdf.paths, "SETUP", file)

    def places(self, system, env=None):
        return [p.relative_to(self.base).as_posix() for p in build_pdf.usual_places(system, env or {}, self.base) if self.base in p.parents]

    def test_right_after_an_installation(self):
        """The terminal is older than the installation, so the PATH does not know LaTeX: no error, and the usual place counts."""
        name = "a-program-only-this-test-has"
        there = [self.program(folder, name) for folder in ("Library/TinyTeX/bin/universal-darwin", ".TinyTeX/bin/x86_64-linux", "Roaming/TinyTeX/bin/windows")]
        env = {"PATH": os.pathsep.join(["/usr/bin", "/bin"]), "HOME": str(self.base), "USERPROFILE": str(self.base), "APPDATA": str(self.base / "Roaming")}
        with self.noted("{}"), mock.patch.dict(os.environ, env):
            self.assertIn(build_pdf.find_program(name), there)
            self.assertIsNone(build_pdf.find_program("a-program-nobody-has"))

    def test_a_folder_that_is_a_usual_place_itself(self):
        for folder in ("bin", ".local/bin"):
            (self.base / folder).mkdir(parents=True)
        self.assertEqual(self.places("linux"), [".local/bin", "bin"])
        self.assertEqual(self.places("darwin"), [".local/bin", "bin"])

    def test_mac_and_linux(self):
        for folder in ("Library/TinyTeX/bin/universal-darwin", ".TinyTeX/bin/x86_64-linux", "texlive/2029/bin/x86_64-linux", "texlive/2030/bin/x86_64-linux"):
            (self.base / folder).mkdir(parents=True)
        self.assertEqual(self.places("darwin"), ["Library/TinyTeX/bin/universal-darwin", ".TinyTeX/bin/x86_64-linux", "texlive/2030/bin/x86_64-linux", "texlive/2029/bin/x86_64-linux"])

    def test_windows(self):
        for folder in ("Local/Programs/MiKTeX/miktex/bin/x64", "PF/MiKTeX 2.9/miktex/bin/x64", "Roaming/TinyTeX/bin/windows", "PD/TinyTeX/bin/windows"):
            (self.base / folder).mkdir(parents=True)
        env = {"LOCALAPPDATA": str(self.base / "Local"), "ProgramFiles": str(self.base / "PF"), "APPDATA": str(self.base / "Roaming"), "ProgramData": str(self.base / "PD")}
        found = [p for p in self.places("nt", env) if not p.endswith("/bin")]
        self.assertEqual(found, ["Local/Programs/MiKTeX/miktex/bin/x64", "PF/MiKTeX 2.9/miktex/bin/x64", "Roaming/TinyTeX/bin/windows", "PD/TinyTeX/bin/windows"])

    def test_the_noted_folder_comes_first(self):
        noted, on_path = self.program("noted bin"), self.program("path bin")
        with mock.patch.dict(os.environ, {"PATH": str(on_path.parent)}):
            with self.noted(json.dumps({"latex": str(noted.parent)})):
                self.assertEqual(build_pdf.find_program("pdflatex"), noted)
            for text in (json.dumps({"latex": str(self.base / "gone")}), json.dumps({"latex": ""}), "{}", "[]", "{broken"):
                with self.noted(text):
                    self.assertEqual(build_pdf.find_program("pdflatex"), on_path, text)

    def test_no_latex_at_all(self):
        self.assertIn("continue the setup", build_pdf.no_latex("pdflatex"))


class Words(unittest.TestCase):
    """What LaTeX says, for people who do not know LaTeX."""

    def test_a_missing_package_is_named(self):
        for log, wanted in (("! LaTeX Error: File `enumitem.sty' not found.", ("enumitem.sty", "enumitem")),
                            ("! LaTeX Error: File `fullpage.sty' not found.", ("fullpage.sty", "preprint")),
                            ("! I can't find file `glyphtounicode'.", ("glyphtounicode", "pdftex")),
                            ("! Package babel Error: Unknown option 'portuguese'. Either you misspelled it\n(babel) or the language definition file portuguese.ldf was not found.",
                             ("portuguese.ldf", "babel-portuges")),
                            ("! Font T1/lmr/m/n/10=ec-lmr10 at 10.0pt not loadable: Metric (TFM) file not found.", ("ec-lmr10", "lm")),
                            ("!pdfTeX error: pdflatex (file ecrm1000): Font ecrm1000 at 600 not found", ("ecrm1000", "ec")),
                            ("! LaTeX Error: File `photo.jpg' not found.", None), ("! Undefined control sequence.", None)):
            self.assertEqual(build_pdf.missing_package(log), wanted, log)

    def test_the_command_that_adds_it(self):
        engine = Path(tempfile.gettempdir()) / "no such folder" / "pdflatex"
        with mock.patch.object(build_pdf, "find_tlmgr", lambda e: None), mock.patch.object(build_pdf.shutil, "which", lambda name: None):
            say = [build_pdf.how_to_add("enumitem", "enumitem.sty", engine, dist) for dist in ("MiKTeX-pdfTeX 4.19 (MiKTeX 24.4)", "pdfTeX 3.14 (TeX Live 2030/Debian)", "pdfTeX 3.14 (TeX Live 2030)")]
        self.assertIn("miktex packages install enumitem", say[0])
        self.assertIn("apt install", say[1])
        self.assertEqual(say[2], "tlmgr install enumitem")

    def test_the_line_of_a_mistake(self):
        source = [r"\begin{document}", "Research & development", r"\end{document}"]
        said = build_pdf.errors("! Misplaced alignment tab character &.\nl.2 Research &\n               development", source)
        self.assertEqual(said, ["LaTeX says: Misplaced alignment tab character &.", "line 2: Research & development", r"what helps: write \& for the sign &"])
        self.assertEqual(build_pdf.errors("nothing", source), ["LaTeX stopped without an error message"])

    def test_lines_past_the_margin(self):
        log = ("Overfull \\hbox (23.4pt too wide) in paragraph at lines 2--3\nOverfull \\hbox (0.4pt too wide) in paragraph at lines 1--1\n"
               "Overfull \\vbox (12.0pt too high) has occurred while \\output is active")
        self.assertEqual(build_pdf.overfull(log, ["a", "a long line", "and more"]), ["23 pt past the margin, line 2 to 3: a long line and more", "12 pt past the bottom of the page"])

    def test_a_percent_sign_hides_the_rest(self):
        self.assertEqual(build_pdf.hidden_text([r"\begin{document}", r"cut by 30 \% in a year", "cut by 30% in a year", "% a comment", r"\url{https://example.com/a%20b}"]),
                         ["line 3: cut by 30% in a year"])


FAKE_LATEX = """import pathlib, sys
here = pathlib.Path(__file__).parent
if "--version" in sys.argv:
    print("pdfTeX 3.14 (TeX Live 2030)")
    sys.exit(0)
stem = pathlib.Path(sys.argv[-1]).stem
missing = next((p for p in {needs} if not (here / p).exists()), None)
if missing:
    pathlib.Path(stem + ".log").write_text("! LaTeX Error: File `" + missing + ".sty' not found.")
    sys.exit(1)
pathlib.Path(stem + ".log").write_text("Output written on " + stem + ".pdf (1 page, 9 bytes).")
pathlib.Path(stem + ".pdf").write_text("%PDF fake")
"""
FAKE_TLMGR = """import pathlib, sys
if sys.argv[2] == "nobody-has-it":
    print("tlmgr install: package nobody-has-it not present in repository.")
else:
    (pathlib.Path(__file__).parent / sys.argv[2]).write_text("installed")
"""


@unittest.skipIf(WINDOWS, "the stand-ins for LaTeX and tlmgr are scripts for macOS and Linux")
class MissingPackages(Folder):
    """A small LaTeX such as TinyTeX: what a text needs is named, and added when that was asked for."""

    def latex(self, *needs):
        folder = self.path("small latex")
        folder.mkdir()
        for name, text in (("pdflatex", FAKE_LATEX), ("tlmgr", FAKE_TLMGR)):
            (folder / f"{name}.py").write_text(text.replace("{needs}", repr(needs)), encoding="utf-8")
            (folder / name).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{folder}/{name}.py" "$@"\n', encoding="utf-8")   # a #! line knows no spaces
            (folder / name).chmod(0o755)
        self.write("state/setup.json", {"latex": str(folder)})

    def test_named_then_added(self):
        self.latex("enumitem", "titlesec")
        said = self.refused(BUILD, f"{PACK}/cv.tex", says="the LaTeX package enumitem is missing")
        self.assertIn("tlmgr install enumitem", said)
        self.assertFalse(self.path(f"{PACK}/cv.pdf").exists())
        self.ok(BUILD, f"{PACK}/cv.tex", "--install-missing", says="LaTeX packages added: enumitem, titlesec")
        self.assertTrue(self.path(f"{PACK}/cv.pdf").exists())

    def test_a_package_that_does_not_exist(self):
        self.latex("nobody-has-it")
        self.refused(BUILD, f"{PACK}/cv.tex", "--install-missing", says="could not be added: tlmgr install: package nobody-has-it not present in repository.")


@unittest.skipIf(build_pdf.find_program("pdflatex") is None, "LaTeX is not installed on this computer")
class Building(Folder):
    """With the real LaTeX, in a folder with spaces and accents."""

    def setUp(self):
        super().setUp()
        noted = build_pdf.noted_place()   # a computer may have a second LaTeX that cannot build the templates
        if noted:
            self.write("state/setup.json", {"latex": str(noted)})

    def test_a_pack(self):
        said = self.ok(BUILD, f"{PACK}/cv.tex", f"{PACK}/cover_letter.tex", "--install-missing")
        self.assertEqual((said.count("PAGE_COUNT=1"), said.count("OVERFULL=0"), said.count("NAMED_COPY=")), (2, 2, 2))
        one, copy = self.path(f"{PACK}/cv.pdf"), self.path(f"{PACK}/Ines-Goncalves-CV-Payroll-Specialist.pdf")
        self.assertEqual(one.read_bytes(), copy.read_bytes())
        self.assertEqual({p.suffix for p in self.path(PACK).iterdir()}, {".md", ".txt", ".tex", ".pdf"})   # no helper files of LaTeX
        text = build_pdf.packs.text_tools.pdf_text(one)
        for word in ("Inês Gonçalves", "Mäkelä Metalli", "Licenciatura"):
            self.assertIn(word, text)
        before = one.read_bytes()
        self.ok(BUILD, f"{PACK}/cv.tex", says="unchanged")
        self.path(f"{PACK}/cv.pdf").unlink()
        self.ok(BUILD, f"{PACK}/cv.tex", says="built")   # the same text gives the same file, so an approval stays good
        self.assertEqual(one.read_bytes(), before)
        self.ok("validation/validate_application.py", PACK)

    def test_a_mistake_leaves_the_old_pdf(self):
        self.ok(BUILD, f"{PACK}/cv.tex", "--install-missing")
        old = self.path(f"{PACK}/cv.pdf").read_bytes()
        self.change(f"{PACK}/cv.tex", r"Sousa \& Filhos", "Sousa & Filhos")
        self.assertIn(r"write \& for the sign &", self.refused(BUILD, f"{PACK}/cv.tex", says="NOT BUILT"))
        self.assertEqual(self.path(f"{PACK}/cv.pdf").read_bytes(), old)
        self.refused(BUILD, f"{PACK}/nothing.tex", f"{PACK}/meta-data.md", says="does not exist")

    def test_too_long(self):
        self.change(f"{PACK}/cv.tex", r"\end{document}", r"\newpage A second page \end{document}")
        self.ok(BUILD, f"{PACK}/cv.tex", "--install-missing", says="the limit is 1 (Rule 100)")


if __name__ == "__main__":
    unittest.main()
