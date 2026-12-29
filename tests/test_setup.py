"""The setup: its steps, the reader for old CVs, the backup, the installers and the pages a new person reads first."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, REPO, Folder, pymupdf  # noqa: E402

for part in ("scripts", "scripts/setup"):
    sys.path.insert(0, str(REPO / part))
import doctor  # noqa: E402
import progress  # noqa: E402

GIT = doctor.find_git()
MASTER = "master-cv/master-cv-v1.md"


def page(name: str) -> str:
    return (REPO / name).read_text(encoding="utf-8")


class Steps(Folder):
    """scripts/setup/progress.py: a restart goes on where the setup stopped, and no step counts as done without its result."""
    script = "setup/progress.py"

    def test_the_order(self):
        self.ok(self.script, says="next: step 1,")
        self.ok(self.script, "done", 1, says="Next: step 2,")
        self.refused(self.script, "skip", 2, code=2, says="cannot be left out")
        self.ok(self.script, "done", 2)
        self.ok(self.script, "skip", 3, says="skipped. Next: step 4,")
        self.refused(self.script, "done", 9, says="step 4 ")
        self.refused(self.script, "done", 12, code=2)
        self.assertEqual(self.data("state/setup.json")["steps"]["3"]["status"], "skipped")

    def test_the_mail_choice_is_noted(self):
        self.refused(self.script, "done", 5, says="mail choice")
        self.refused(self.script, "set", "mail", "outlook", code=2, says="gmail, none")
        self.ok(self.script, "set", "mail", "none")
        self.ok(self.script, "done", 5)

    def test_the_files_are_made_once(self):
        for name in ("search-and-apply/config.md", "search-and-apply/profile.json", MASTER):
            self.assertIn("there already: " + name, self.ok(self.script, "files"))
        kept = self.read(MASTER)
        self.path("search-and-apply/config.md").unlink()
        said = self.ok(self.script, "files", says="made: search-and-apply/config.md")
        self.assertEqual(self.read("search-and-apply/config.md"), page("templates/config.template.md"))
        self.assertEqual(self.read(MASTER), kept)
        self.assertNotIn("MISSING", said)

    def test_the_master_cv_is_finished(self):
        self.ok(self.script, "done", 7, says="Payroll Specialist at Mäkelä Metalli Oy")
        self.change(MASTER, "## 8. Education", "- <one more fact>\n\n## 8. Education")
        self.refused(self.script, "done", 7, says="<one more fact>")
        self.change(MASTER, "- <one more fact>\n\n", "")
        self.change(MASTER, "### 4.2 Accounting Assistant -- Sousa & Filhos Lda", "### 4.2 Accounting Assistant")
        self.refused(self.script, "done", 7, says="does not name the employer")

    def test_the_settings_are_complete(self):
        self.change("search-and-apply/config.md", "| City | Tampere |", "| City | Tampere |\n| Country | Finland |")
        for name in ("lanes.md", "questions.md"):
            self.write(f"search-and-apply/{name}", "# x\n")
        for name in ("profile-updates.md", "state/needs-user-review.md"):
            self.write(name, "# x\n")
        self.ok(self.script, "done", 8)
        self.change("search-and-apply/config.md", "| +358 00 555 0123 |", "| <your phone number> |")
        self.refused(self.script, "done", 8, says='"Phone" is still open')
        self.edit("search-and-apply/profile.json", lambda d: d["home"].update(city=""))
        self.refused(self.script, "done", 8, says="home.city is still empty")

    def test_every_template_has_its_place(self):
        self.assertEqual({p.name for p in (REPO / "templates").iterdir() if ".template." in p.name}, set(progress.TEMPLATES))


class OldCv(Folder):
    """scripts/setup/read_cv.py: the text of the CV that a person has already, whatever program wrote it."""
    script = "setup/read_cv.py"
    W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    O = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
         'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:xlink="http://www.w3.org/1999/xlink"')

    def pack(self, name, **parts) -> str:
        """A file that is a zip archive with these XML parts, as Word and LibreOffice write them."""
        target = self.path("state/tmp") / name
        with zipfile.ZipFile(target, "w") as z:
            for part, text in parts.items():
                z.writestr(part.replace("__", "/"), '<?xml version="1.0" encoding="UTF-8"?>' + text)
        return f"state/tmp/{name}"

    def word(self, body, name="Mein Lebenslauf ä.docx", links="") -> str:
        return self.pack(name, **{"word/document.xml": f"<w:document {self.W}><w:body>{body}</w:body></w:document>",
                                  "word/_rels/document.xml.rels": f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{links}</Relationships>'})

    @staticmethod
    def p(text, inside="") -> str:
        return f"<w:p>{inside}<w:r><w:t>{text}</w:t></w:r></w:p>"

    def test_word(self):
        cell = "<w:tc>{}</w:tc>"
        file = self.word(self.p("Inês Gonçalves", '<w:pPr><w:pStyle w:val="Title"/></w:pPr>') + self.p("Payroll for 140 people", "<w:pPr><w:numPr/></w:pPr>")
                         + "<w:p><w:del><w:r><w:delText>an old sentence</w:delText></w:r></w:del><w:moveFrom><w:r><w:t>an old sentence, moved</w:t></w:r></w:moveFrom>"
                         + "<w:r><w:t>a new sentence</w:t></w:r></w:p>"
                         + f"<w:tbl><w:tr>{cell.format(self.p('2019'))}{cell.format(self.p('Sousa &amp; Filhos'))}</w:tr></w:tbl>"
                         + '<w:p><w:hyperlink r:id="r1"><w:r><w:t>my page</w:t></w:r></w:hyperlink></w:p>',
                         links='<Relationship Id="r1" Type="x" Target="https://example.com/ines" TargetMode="External"/>')
        said = self.ok(self.script, file)
        for expected in ("## Inês Gonçalves", "- Payroll for 140 people", "a new sentence", "2019 | Sousa & Filhos", "my page <https://example.com/ines>"):
            self.assertIn(expected, said)
        self.assertNotIn("old sentence", said)
        self.ok(self.script, file, "--out", "state/tmp/cv-1.txt", says="state/tmp/cv-1.txt:")
        self.assertIn("Sousa & Filhos", self.read("state/tmp/cv-1.txt"))
        self.assertTrue(self.path(file).exists())

    def test_libreoffice(self):
        file = self.pack("cv.odt", **{"content.xml": f"<office:document-content {self.O}><office:body><office:text><text:h>Work</text:h>"
                                                     '<text:p>Payroll<text:s text:c="2"/>Specialist, <text:a xlink:href="https://example.com/ines">page</text:a></text:p>'
                                                     "<text:list><text:list-item><text:p>VAT returns</text:p></text:list-item></text:list></office:text></office:body></office:document-content>"})
        said = self.ok(self.script, file)
        for expected in ("## Work", "Payroll Specialist, page <https://example.com/ines>", "- VAT returns"):
            self.assertIn(expected, said)

    def test_text_from_an_old_windows_editor(self):
        self.path("state/tmp/cv.txt").write_bytes("Inês Gonçalves\r\nPayroll".encode("cp1252"))
        self.assertEqual(self.ok(self.script, "state/tmp/cv.txt").split("\n")[:2], ["Inês Gonçalves", "Payroll"])

    @unittest.skipIf(pymupdf is None, "the package pymupdf is not installed")
    def test_pdf_and_scan(self):
        for name, text in (("cv.pdf", "Payroll Specialist at a company with 140 people, since March 2023"), ("scan.pdf", "")):
            doc = pymupdf.open()
            sheet = doc.new_page()
            if text:
                sheet.insert_text((72, 72), text)
            else:
                sheet.draw_rect(pymupdf.Rect(50, 50, 200, 200), fill=(0, 0, 0))
            doc.save(str(self.path("state/tmp") / name))
        self.ok(self.script, "state/tmp/cv.pdf", says="140 people, since March 2023")
        self.refused(self.script, "state/tmp/scan.pdf", code=2, says="state/tmp/cv-page-1.png")
        self.assertTrue(self.path("state/tmp/cv-page-1.png").exists())

    def test_what_it_cannot_read(self):
        self.write("state/tmp/old.doc", "x")
        self.write("state/tmp/broken.docx", "x")
        self.refused(self.script, "state/tmp/old.doc", code=2, says="Save as")
        self.refused(self.script, "state/tmp/broken.docx", code=2, says="save it as PDF")
        self.refused(self.script, "state/tmp/none.pdf", code=2, says="broken.docx")   # what is there instead
        trap = self.pack("trap.docx", **{"word/document.xml": f'<!DOCTYPE x [<!ENTITY a "aaaa">]><w:document {self.W}><w:body>{self.p("&a;")}</w:body></w:document>'})
        self.refused(self.script, trap, code=2, says="was not read")


class Backup(Folder):
    """scripts/setup/backup.py: everything of the person, nothing else, and an older copy is never lost."""
    script = "setup/backup.py"

    def setUp(self):
        super().setUp()
        self.write("state/setup.json", {"python": "/here/python", "latex": "/here/tex", "mail": "none", "steps": {str(n): {"status": "done"} for n in range(1, 9)}})
        self.write("state/tmp/rubbish.txt", "x")
        self.write("state/run.json", {"kind": "scheduled"})
        self.write("search-and-apply/aurora-textil/career.md", "# x\n")
        self.write("search-and-apply/sources.md", "# my boards\n")
        self.write("interviews/aurora-textil/payroll-specialist/notes.md", "# x\n")
        self.place = self._base / f"backup of {self.root.name}"

    def test_one_file(self):
        self.ok(self.script, self.place / "wayseeker ü.zip", says="saved:")
        self.ok(self.script, self.place / "wayseeker ü.zip")
        self.assertEqual(len(list(self.place.glob("*.zip"))), 2)   # the first one is still there
        with zipfile.ZipFile(self.place / "wayseeker ü.zip") as z:
            names = set(z.namelist())
            setup = json.loads(z.read("state/setup.json"))
        for name in (MASTER, "knowledge/never-claim.txt", "knowledge/company-aurora-textil.md", "search-and-apply/profile.json", "search-and-apply/sources.md",
                     "search-and-apply/aurora-textil/career.md", f"{PACK}/cv.tex", "interviews/aurora-textil/payroll-specialist/notes.md"):
            self.assertIn(name, names)
        self.assertEqual([n for n in names if n.startswith(("state/tmp", "state/run", "templates", "scripts"))], [])
        self.assertEqual((set(setup), set(setup["steps"])), ({"mail", "steps"}, {"6", "7", "8"}))   # another computer installs again

    def test_a_folder(self):
        self.ok(self.script, self.place, says="saved:")
        self.write(MASTER, "# changed\n")
        self.ok(self.script, self.place, says="saved: 1 new or changed files")
        self.assertEqual((self.place / MASTER).read_text(encoding="utf-8"), "# changed\n")

    def test_places_it_refuses(self):
        self.refused(self.script, self.root / "backup.zip", code=2, says="inside the Wayseeker folder")
        self.refused(self.script, code=2)
        for name in (MASTER, "search-and-apply/profile.json"):
            self.path(name).unlink()
        self.refused(self.script, self.place / "x.zip", code=2, says="nothing to save")

    def test_it_knows_every_personal_file(self):
        """What .gitignore calls personal is in the backup too."""
        names = [line.strip("/") for block in page(".gitignore").split("\n\n")[1:4] for line in block.splitlines() if line.startswith("/")]
        self.assertGreater(len(names), 10)
        listed = self.ok(self.script, "--list").split("\n")
        for name in names:
            example = name.replace("company-*", "company-x").replace("/*", "/x")
            if "." not in example.rsplit("/", 1)[-1]:
                example += "/one/two.md"
            if example not in listed:
                self.write(example, "x")
        listed = self.ok(self.script, "--list").split("\n")
        for name in names:
            pattern = re.escape(name).replace(r"\*", "[^/]*") + ("" if "." in name.rsplit("/", 1)[-1] else "/")
            self.assertTrue(any(re.match(pattern, x) for x in listed), name)


class Installers(unittest.TestCase):
    def test_the_shell_scripts_are_whole(self):
        for name in ("unix_common.sh", "install_mac.sh", "install_linux.sh"):
            data = (REPO / "scripts/setup" / name).read_bytes()
            self.assertNotIn(b"\r", data, name)
            if os.name != "nt":
                done = subprocess.run(["sh", "-n", str(REPO / "scripts/setup" / name)], capture_output=True, text=True)
                self.assertEqual((done.returncode, done.stderr), (0, ""), name)

    @unittest.skipIf(os.name == "nt", "the installers for macOS and Linux")
    def test_a_dry_run_changes_nothing(self):
        name = "install_mac.sh" if sys.platform == "darwin" else "install_linux.sh"
        there = (REPO / "state").exists()
        done = subprocess.run(["sh", f"scripts/setup/{name}", "--dry-run"], cwd=REPO, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("RESULT: DRY RUN", done.stdout)
        self.assertEqual((REPO / "state").exists(), there)

    def test_the_windows_script(self):
        file = REPO / "scripts/setup/install_windows.ps1"
        file.read_bytes().decode("ascii")   # Windows PowerShell 5.1 reads a script without a mark in the old code page of the computer
        if os.name != "nt":
            return
        check = "$e = $null; [void][Management.Automation.Language.Parser]::ParseFile($env:WAYSEEKER_FILE, [ref]$null, [ref]$e); $e | ForEach-Object { $_.ToString() }; exit $e.Count"
        done = subprocess.run(["powershell", "-NoProfile", "-Command", check], capture_output=True, text=True, env={**os.environ, "WAYSEEKER_FILE": str(file)})
        self.assertEqual((done.returncode, done.stdout.strip()), (0, ""))

    def test_nothing_comes_from_elsewhere(self):
        """The addresses the installers download from are those of the makers."""
        official = {"astral.sh", "github.com", "tinytex.yihui.org", "www.python.org", "aka.ms", "dl.google.com"}
        by_hand = {"tug.org", "miktex.org", "www.google.com", "git-scm.com"}
        for name in ("unix_common.sh", "install_mac.sh", "install_linux.sh", "install_windows.ps1"):
            found = set(re.findall(r"https?://([\w.-]+)", page(f"scripts/setup/{name}")))
            self.assertLessEqual(found, official | by_hand, name)
            self.assertNotIn("http://", page(f"scripts/setup/{name}"))


class Pages(unittest.TestCase):
    """README.md, START-HERE.md and SETUP.md say the same."""

    @staticmethod
    def prompt(name) -> str:
        return re.findall(r"```text\n(.*?)```", page(name), re.S)[0]

    def test_the_first_prompt(self):
        self.assertEqual(self.prompt("README.md"), self.prompt("START-HERE.md"))
        self.assertLessEqual(len(self.prompt("README.md").split()), 130)
        for word in ("Windows", "macOS", "Linux", "SETUP.md", "zip", "permission", "password", "https://github.com/"):
            self.assertIn(word, self.prompt("README.md"))

    def test_the_steps(self):
        text = page("SETUP.md")
        self.assertEqual([int(n) for n in re.findall(r"(?m)^## Step (\d+)\.", text)], [n for n, *_ in progress.STEPS])
        for n, _, optional in progress.STEPS[2:]:
            self.assertIn(f"progress.py done {n}", text)
        for name in ("install_windows.ps1", "install_mac.sh", "install_linux.sh"):
            self.assertIn(f"scripts/setup/{name}", text)

    def test_the_answers_of_the_installers_are_explained(self):
        for name in ("install_windows.ps1", "unix_common.sh"):
            for line in re.findall(r"RESULT: ([A-Z][A-Z ]+[A-Z])", page(f"scripts/setup/{name}")):
                if line != "DRY RUN":
                    self.assertIn(f"RESULT: {line}", page("SETUP.md"))

    def test_the_shared_settings(self):
        settings = json.loads(page(".claude/settings.json"))["permissions"]
        for rule in settings["allow"]:
            self.assertNotRegex(rule, r"^(?:Bash|PowerShell)(?:\(\*?\))?$")          # no free way for every command
            self.assertNotRegex(rule, r"(?i)send|mcp__")
        for word in ("application_gate.py", "outreach_gate.py"):
            self.assertTrue(any(word in rule for rule in settings["ask"]))
        for word in (".env", ".ssh", "Chrome", "Keychains", "Credentials"):
            self.assertTrue(any(word in rule for rule in settings["deny"]), word)


@unittest.skipIf(GIT is None, "there is no Git on this computer")
class Ignored(Folder):
    def test_personal_files_stay_out_of_git(self):
        shutil.copy2(REPO / ".gitignore", self.path(".gitignore"))
        subprocess.run([GIT, "init", "-q", str(self.root)], check=True, capture_output=True)

        def ignored(names) -> set:
            done = subprocess.run([GIT, "-c", "core.quotePath=false", "check-ignore", "--stdin"], cwd=self.root, input="\n".join(names).encode("utf-8"), capture_output=True)
            return set(done.stdout.decode("utf-8").splitlines())
        personal = [MASTER, "master-cv/old/cv.md", "knowledge/never-claim.txt", "knowledge/company-x.md", "search-and-apply/profile.json", "search-and-apply/config.md",
                    "search-and-apply/lanes.md", "search-and-apply/questions.md", "search-and-apply/aurora/career.md", "profile-updates.md", "cvs/a/b/cv.tex",
                    "interviews/a/b/notes.md", "state/applications.json", "state/tmp/x.txt", "My CV.pdf", "knowledge/My CV.docx", "photo.jpg", ".venv/bin/python",
                    ".tools/uv/uv", ".claude/settings.local.json", ".env", ".mcp.json"]
        shipped = ["README.md", "search-and-apply/sources.md", "knowledge/fit-rubric.md", "templates/profile.template.json", "example/pack/cv.tex", ".claude/settings.json",
                   ".claude/hooks/hooklib.py", "scripts/doctor.py", "tests/test_setup.py", ".github/workflows/check.yml"]
        self.assertEqual(ignored(personal), set(personal))
        self.assertEqual(ignored(shipped), set())


if __name__ == "__main__":
    unittest.main()
