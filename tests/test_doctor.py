"""scripts/doctor.py: it finds what is wrong, says in plain words what helps, and changes nothing.

The real test of LaTeX is a run of the doctor itself; the installers do it, and so does the workflow on Windows, macOS and Linux.
"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import REPO, Folder  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import doctor  # noqa: E402

GIT = doctor.find_git()


class WholeFolder(Folder):
    """The invented person in a folder that has the programs too, as on a real computer."""

    def setUp(self):
        super().setUp()
        for name in ("scripts", ".claude/hooks"):
            shutil.copytree(REPO / name, self.path(name), ignore=shutil.ignore_patterns("__pycache__"))

    def examine(self, *options) -> dict:
        """The answer of the doctor as data: {"ok": ..., "checks": [...]}"""
        done = self.run_script("doctor.py", "--json", *options)
        answer = json.loads(done.out)
        self.assertEqual(done.returncode, 0 if answer["ok"] else 1)
        return answer

    def row(self, name, *options) -> dict:
        """The only row of this name."""
        rows = [r for r in self.examine(*options)["checks"] if r["name"] == name]
        self.assertEqual(len(rows), 1, rows)
        return rows[0]

    def finish(self, *open_steps) -> None:
        self.write("state/setup.json", {"python": sys.executable, "mail": "none", "steps": {str(n): {"status": "done"} for n in range(1, 12) if n not in open_steps}})


class Answers(WholeFolder):
    def test_a_setup_that_goes_on_is_not_a_mistake_but_no_run_may_start(self):
        self.assertEqual(self.row("Setup", "--only", "setup")["state"], "LATER")
        quick = self.row("Setup", "--only", "setup", "--quick")
        self.assertEqual(quick["state"], "FAIL")
        self.assertIn("/setup", quick["fix"])
        self.finish(10, 11)
        self.assertEqual(self.row("Setup", "--only", "setup", "--quick")["state"], "OK")
        self.assertIn("not connected", self.row("Mail", "--only", "setup")["text"])

    def test_no_mail_connection_is_no_mistake(self):
        self.finish()
        for choice in ("gmail", "none"):
            self.edit("state/setup.json", lambda d: d.update(mail=choice))
            self.assertEqual(self.row("Mail", "--only", "setup", "--quick")["state"], "INFO")

    def test_the_safety_checks_really_answer(self):
        self.assertIn("not switched on", self.row("Safety checks", "--only", "hooks")["text"])
        self.ok("setup/enable_hooks.py")
        self.assertEqual(self.row("Safety checks", "--only", "hooks")["state"], "OK")
        self.write(".claude/hooks/pre_send_guard.py", "import sys\nsys.exit(0)\n")   # it answers, and lets everything through
        self.assertIn("pre_send_guard.py did not stop", self.row("Safety checks", "--only", "hooks")["text"])
        self.write(".claude/hooks/facts_guard.py", "import nothing_like_this\n")
        self.assertIn("facts_guard.py does not answer", self.row("Safety checks", "--only", "hooks")["text"])
        self.path(".claude/hooks/pre_send_guard.py").unlink()
        self.assertIn("pre_send_guard.py is missing", self.row("Safety checks", "--only", "hooks")["text"])

    def test_the_settings(self):
        self.assertEqual(self.row("Settings", "--only", "settings")["state"], "OK")
        self.edit("search-and-apply/profile.json", lambda d: d["home"].update(timezone="Europe/Nowhere"))
        self.assertIn("Europe/Nowhere", self.row("Settings", "--only", "settings")["text"])
        self.edit("search-and-apply/profile.json", lambda d: d["linkedin"].update(mode="always"))
        self.assertEqual(self.row("Settings", "--only", "settings")["state"], "FAIL")
        self.path("search-and-apply/profile.json").unlink()
        self.assertIn("search-and-apply/profile.json", self.row("Your files", "--only", "settings")["text"])

    def test_a_python_that_is_gone(self):
        self.finish()
        self.edit("state/setup.json", lambda d: d.update(python=str(self.path("old place/python"))))
        rows = [r for r in self.examine("--only", "python")["checks"] if r["state"] == "FAIL"]
        self.assertIn("Was the folder moved?", rows[0]["text"])

    def test_what_it_prints(self):
        said = self.refused("doctor.py", "--quick", says="NOT READY")
        self.assertIn("What helps:", said)
        self.assertNotIn("OK    Disk", said)          # quick shows only what matters
        self.ok("doctor.py", "--only", "disk", says="Disk")
        self.refused("doctor.py", "--only", "weather", code=2)
        self.refused("doctor.py", "--nonsense", code=2)
        self.ok("doctor.py", "--help", says="--quick")

    def test_it_changes_nothing(self):
        def now():
            return {p.relative_to(self.root).as_posix(): p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}
        before = now()
        self.examine("--quick")
        self.assertEqual(now(), before)


class Pieces(unittest.TestCase):
    """Single checks, with the computer around them replaced."""

    def rows(self, check, quick=False) -> list:
        r = doctor.Report(quick)
        check(r)
        return r.rows

    def test_folders_that_are_copied_to_the_cloud(self):
        for text in (r"C:\Users\Ana\OneDrive\wayseeker", r"C:\Users\Ana\OneDrive - Firma AG\Documents\wayseeker", r"D:\Dropbox (Personal)\x", r"G:\My Drive\x",
                     "/Users/ana/Library/Mobile Documents/com~apple~CloudDocs/x", "/Users/ana/Library/CloudStorage/GoogleDrive-ana/x", "/home/ana/Nextcloud/x"):
            self.assertRegex(text, doctor.CLOUD)
        for text in (r"C:\Users\Ana\wayseeker", "/Users/ana/Documents/wayseeker", "/home/ana/one drive in winter/x", "/home/ana/mydropbox-notes/x"):
            self.assertNotRegex(text, doctor.CLOUD)

    def test_no_latex(self):
        import build_pdf
        with mock.patch.object(build_pdf, "find_program", lambda name: None):
            row = self.rows(doctor.check_latex)[0]
        self.assertEqual(row["state"], "FAIL")
        self.assertIn("installer", row["fix"])

    def test_latex_that_loses_letters(self):
        import build_pdf
        import text_tools
        with mock.patch.object(build_pdf, "find_program", lambda name: "pdflatex"), mock.patch.object(build_pdf, "version", lambda engine: "a LaTeX"), \
                mock.patch.object(build_pdf, "build", lambda tex: {"ok": True, "pdf": "x.pdf"}), \
                mock.patch.object(text_tools, "pdf_text", lambda pdf: doctor.SAMPLE.replace("ø", "o").replace("Ø", "O")):
            row = self.rows(doctor.check_latex)[0]
        self.assertEqual(row["state"], "FAIL")
        self.assertIn("Øystein", row["text"])

    def test_a_check_that_breaks_does_not_hide_the_others(self):
        def broken(r):
            raise RuntimeError("something")
        with mock.patch.dict(doctor.CHECKS, {"disk": broken}):
            r = doctor.examine(False, "disk")
        self.assertFalse(r.ok)
        self.assertIn("RuntimeError", r.rows[0]["text"])

    def test_little_space(self):
        for free, state in ((100, "FAIL"), (900, "WARN"), (9000, "OK")):
            with mock.patch.object(doctor.shutil, "disk_usage", lambda p: SimpleNamespace(free=free * doctor.MB)):
                self.assertEqual(self.rows(doctor.check_disk)[0]["state"], state)

    # --- who can read a repository ---
    def test_who_can_read_a_repository(self):
        asked = []

        def answer(url, status=200):
            @contextlib.contextmanager
            def opened(request, timeout):
                asked.append(request.full_url)
                if status >= 400:
                    raise urllib.error.HTTPError(request.full_url, status, "no", {}, io.BytesIO())
                yield SimpleNamespace(status=status, geturl=lambda: url or request.full_url)
            return mock.patch.object(urllib.request, "urlopen", opened)
        with answer(""):
            for remote in ("https://github.com/someone/jobs.git", "git@github.com:someone/jobs.git", "ssh://git@github.com/someone/jobs", "https://key@github.com/someone/jobs"):
                self.assertTrue(doctor.everybody_can_read(remote), remote)
            self.assertEqual(set(asked), {"https://github.com/someone/jobs"})   # never a key or a name in the address
            asked.clear()
            for remote in ("https://git.example.com/someone/jobs.git", "/home/ana/backup.git", "C:/backup"):
                self.assertFalse(doctor.everybody_can_read(remote), remote)
            self.assertEqual(asked, [])                                         # an unknown place is not asked
        with answer("", 404):
            self.assertFalse(doctor.everybody_can_read("https://github.com/someone/private"))
        with answer("https://gitlab.com/users/sign_in"):
            self.assertFalse(doctor.everybody_can_read("https://gitlab.com/someone/private"))


@unittest.skipIf(GIT is None, "there is no Git on this computer")
class Privacy(Folder):
    """Personal files that git tracks although .gitignore names them."""

    def git(self, *args) -> str:
        done = subprocess.run([GIT, "-C", str(self.root), "-c", "user.name=test", "-c", "user.email=test@example.com", *args], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def check(self, public=False) -> dict:
        r = doctor.Report(False)
        with mock.patch.object(doctor.paths, "ROOT", self.root), mock.patch.object(doctor, "everybody_can_read", lambda remote: public):
            doctor.check_public(r)
        self.assertEqual(len(r.rows), 1)
        return r.rows[0]

    def test_personal_files_in_git(self):
        shutil.copy2(REPO / ".gitignore", self.path(".gitignore"))
        self.git("init", "-q")
        self.git("add", ".")
        self.assertEqual(self.git("ls-files", "--", "cvs", "master-cv", "state", "search-and-apply", "knowledge").split(), [])
        self.assertEqual(self.check()["state"], "OK")
        self.git("add", "-f", "master-cv")
        self.assertEqual(self.check()["state"], "INFO")
        self.git("remote", "add", "origin", "https://secret@github.com/someone/jobs.git")
        row = self.check()
        self.assertEqual(row["state"], "WARN")
        self.assertIn("master-cv/master-cv-v1.md", row["text"])
        self.assertNotIn("secret", row["text"])
        self.assertEqual(self.check(public=True)["state"], "FAIL")


if __name__ == "__main__":
    unittest.main()
