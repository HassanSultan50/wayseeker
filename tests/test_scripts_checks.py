"""The checks: numbers of the funnel, tracker, LinkedIn ledger, job boards, rulebook, names in the texts, secrets, and all of them in one call.

Keys, card numbers and rule numbers that do not exist are put together here from pieces, because the checks read this file too.
"""
import json
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import JOB, PACK, REPO, Folder  # noqa: E402

GIT = shutil.which("git")
FUNNEL, LEDGER, SCHEMA, BOARDS = (f"validation/{n}.py" for n in ("funnel_report", "connections_ledger_check", "applications_schema_check", "sources_registry_check"))
BOOK, REFS, LEAKS, ALL = (f"validation/{n}.py" for n in ("rulebook_check", "docs_refs_check", "leak_scan", "run_all_checks"))


def ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


class Numbers(Folder):
    """funnel_report.py and applications_schema_check.py on a small record."""

    def setUp(self):
        super().setUp()
        self.today = self.ok("lib/connections.py", "summary").split('"date": "')[1][:10]
        row = {"route": "portal", "lane": "payroll", "region": "home", "score": 8, "status": "submitted", "applied_at": self.today, "followup_due": "2099-01-01",
               "next_action": "wait", "contact_made": {"who": "Kaisa Lindström"}, "schema_version": 2, "role_family": "payroll"}
        self.rows = [{**row, "company": "Aurora Têxtil Oy", "position": "Payroll Specialist", "url": JOB},
                     {**row, "company": "Sousa Lda", "position": "Bookkeeper", "lane": "books", "role_family": "tax", "score": 6.5, "status": "rejected", "interviewed_at": "2030-01-02",
                      "contact_made": {"who": "none found"}},
                     {**row, "company": "Mäkelä Oy", "position": "Clerk", "applied_at": "2020-03-02", "status": "confirmed", "followup_sent": "2020-03-16", "closed_at": "2020-04-01"}]
        sys.path.insert(0, str(REPO / "scripts/lib"))
        import tracker
        self.write("state/applications.json", [{**r, "status_norm": r["status"], "outcome": tracker.derive_outcome({**r, "status_norm": r["status"]})} for r in self.rows])
        self.write("state/queue.json", {"version": 1, "candidates": {JOB.split("//")[1]: {"company": "Aurora Têxtil Oy", "role": "Payroll Specialist", "source": "company_pages"}}})

    def test_the_funnel(self):
        said = self.ok(FUNNEL)
        self.assertIn("Applied: **2** · answered: 1 · interviewed: **1** (50 % of applied)", said)
        self.assertIn("| company_pages | 1 | 0 | 0 |", said)
        self.assertIn("| Bookkeeping | 1 | 1 | 1 | 1 |", said)
        self.assertIn("| 5 up to 7 | 1 |", said)
        self.assertIn("With somebody behind the role: 1 · without: 1", said)
        self.assertIn("Applied: **3**", self.ok(FUNNEL, "--all"))
        self.assertIn("closed without an answer: 1", self.ok(FUNNEL, "--since", "2020-01-01", "--write", says="written: state/funnel-report-"))
        self.assertIn("Applied: **3**", self.read(f"state/funnel-report-{self.today}.md"))
        self.refused(FUNNEL, "--since", "last week", says="YYYY-MM-DD")

    def test_no_mailbox_is_no_mistake(self):
        self.assertIn("look into the mailbox", self.ok(FUNNEL))
        self.write("state/setup.json", {"mail": "none"})
        self.assertIn("waiting for your word that the receipt arrived: 1 (Aurora Têxtil Oy, Payroll Specialist)", self.ok(FUNNEL, says="2 applications say little"))
        self.write("state/applications.json", self.data("state/applications.json")[:1])
        self.ok(FUNNEL, says="One application says little")

    def test_an_empty_record(self):
        self.path("state/applications.json").unlink()
        self.ok(FUNNEL, says="Applied: **0**")
        self.ok(SCHEMA, says="no applications yet")

    def test_the_rows(self):
        self.ok(SCHEMA, says="PASS: 3 application(s) complete")
        self.edit("state/applications.json", lambda rows: (rows[0].update(applied_at="2099-01-01", contact_made=None, cv=f"{PACK}/gone.pdf"), rows.append(dict(rows[0]))))
        said = self.refused(SCHEMA)
        for says in ("row 1, Aurora Têxtil Oy / Payroll Specialist: contact_made missing", "lies in the future", "gone.pdf does not exist", "rows 1 and 4: the same job, twice open"):
            self.assertIn(says, said)
        self.edit("state/applications.json", lambda rows: rows[1].update(status_norm="maybe"))
        self.assertIn("'maybe' is not one of", self.refused(SCHEMA))


class People(Folder):
    """connections_ledger_check.py"""

    def setUp(self):
        super().setUp()
        self.ok(LEDGER, says="no ledger yet")
        kaisa = {"name": "Kaisa Lindström", "profile_url": "https://www.linkedin.com/in/kaisa-lindström", "company": "Aurora Têxtil Oy", "relation": "hiring_manager", "lane": "payroll",
                 "region": "home", "posting_url": JOB}
        self.ok("lib/connections.py", "add", "--json", json.dumps(kaisa))
        self.ok(LEDGER, says="PASS")

    def change_her(self, **fields):
        self.edit("state/connections.json", lambda d: d["people"]["in/kaisa-lindström"].update(fields))

    def test_fields_and_keys(self):
        self.change_her(state="accepted", relation="friend", profile_url="https://www.linkedin.com/in/other")
        said = self.refused(LEDGER)
        for says in ("relation 'friend' is not one of", "the key does not belong to the profile address", "accepted_at holds no date"):
            self.assertIn(says, said)
        self.edit("state/connections.json", lambda d: d["people"]["in/kaisa-lindström"].pop("lane"))
        self.assertIn("lane missing", self.refused(LEDGER))

    def test_an_opener_without_approval(self):
        self.change_her(state="opener_sent", accepted_at=ago(1), opener_sent_at=ago(1))
        self.assertIn("the approval of its text is missing (Rule 158)", self.refused(LEDGER))
        self.write("state/outreach-reviews/k.json", {"status": "approved", "approval": {"approved_by": "user"}, "body_sha256": "abc"})
        self.change_her(opener_review="state/outreach-reviews/k.json", opener_hash="another text")
        self.assertIn("is not the text of", self.refused(LEDGER))
        self.change_her(opener_hash="abc")
        self.ok(LEDGER, says="PASS")

    def test_a_reply_that_waits(self):
        self.change_her(state="replied", replied_at=ago(5))
        self.ok(LEDGER, says="answered 5 days ago")
        self.refused(LEDGER, "--strict", says="1 warning(s)")

    def test_a_request_that_waits_too_long(self):
        self.change_her(state="request_due", due_at=ago(9), due_reason="weekend")
        self.assertIn("longer than a whole weekday window", self.refused(LEDGER))
        self.edit("search-and-apply/profile.json", lambda p: p["linkedin"].update(mode="draft"))
        self.assertIn("WARN", self.ok(LEDGER))

    def test_the_caps(self):
        self.edit("search-and-apply/profile.json", lambda p: p["linkedin"].update(per_day=0))
        self.assertIn("1 requests today, the cap is 0", self.refused(LEDGER))


class JobBoards(Folder):
    """sources_registry_check.py"""
    HEAD = "| id | Board | Region | Lanes | Access | Query or URL pattern | Cadence | Status | Checked | Notes |\n|---|---|---|---|---|---|---|---|---|---|\n"
    GOOD = "| `linkedin_posts` | LinkedIn posts | any | any | browser | https://example.com/?q=<title> | run | browser | never | |\n"

    def boards(self, *rows):
        self.write("search-and-apply/sources.md", "# Boards\n\n" + self.HEAD + "".join(rows))

    def test_the_list_that_everybody_gets(self):
        self.write("search-and-apply/sources.md", (REPO / "search-and-apply/sources.md").read_text(encoding="utf-8"))
        self.assertIn("linkedin_posts", self.ok(BOARDS, "--ids").split())
        self.ok(BOARDS, says="PASS")
        self.change("search-and-apply/sources.md", "| duunitori | Duunitori | fi | any | plain |", "| duunitori | Duunitori | fi | any | curl |")   # a row of version 1.0
        self.ok(BOARDS, says="PASS")

    def test_mistakes(self):
        self.boards(self.GOOD, self.GOOD, "| Bad-Id | A | mars | it | phone | | sometimes | live | 2099-01-01 | |\n", "| short | row |\n",
                    "| old | B | fi | payroll | plain | | weekly | live | never | |\n", "| gone | C | fi | any | script | x | off | dead | never | |\n")
        said = self.refused(BOARDS)
        for says in ("this id stands there twice", "the id has only small letters", "Region 'mars'", "Lanes 'it'", "Access 'phone'", "Cadence 'sometimes'", "Checked '2099-01-01'",
                     "2 cells instead of 10", "needs an address or a search pattern", "a dead board needs the day"):
            self.assertIn(says, said)

    def test_posts_are_read_in_every_run(self):
        self.boards(self.GOOD.replace("| run |", "| weekly |"))
        self.assertIn("Rule 167", self.refused(BOARDS))

    def test_warnings(self):
        self.boards(self.GOOD.replace("| never |", "| 2020-01-01 |"))
        said = self.ok(BOARDS)
        self.assertIn("read last on 2020-01-01", said)
        self.assertIn("no board of the home country (fi) is active", said)
        self.refused(BOARDS, "--strict")

    def test_a_missing_or_empty_list(self):
        self.refused(BOARDS, code=2, says="is missing")
        self.write("search-and-apply/sources.md", "# Nothing here\n")
        self.refused(BOARDS, says="no table with the column id")


class Texts(Folder):
    """rulebook_check.py and docs_refs_check.py on a small Wayseeker of their own."""
    RULES = """# Rulebook

## A. Rules

### Rule 1. Only true statements
Text.

*Why:* a false line is found out.
*Enforced by:* `scripts/check.py`

### Rule 152. The pack
- **152.7** Name nothing that is missing.

*Why:* it reads as an apology.
*Enforced by:* `scripts/check.py`

## B. Guidance

- Be short (52, 60).

## C. Numbers

- Retired: 7, 8.
- Merged: 9, 10 into 1.
"""

    def setUp(self):
        super().setUp()
        for folder in ("cvs", "templates", "knowledge", "master-cv", "search-and-apply"):
            shutil.rmtree(self.path(folder), ignore_errors=True)
        self.write("RULEBOOK.md", self.RULES)
        self.write("scripts/check.py", 'import argparse\nap = argparse.ArgumentParser()\nsub = ap.add_subparsers()\np = sub.add_parser("look")\np.add_argument("--day")\n')
        self.write("CLAUDE.md", "Only true statements (1, 152). `check.py` looks: `python scripts/check.py look --day 3`. Also Rules 1, 52 and 152.7, and [the rules](RULEBOOK.md#b-guidance).\n")

    def test_whole(self):
        self.ok(BOOK, says="PASS: 2 rules")
        self.ok(REFS, says="PASS")

    def test_a_citation_of_nothing(self):
        self.write("CLAUDE.md", "See Rule " + "7" + "3, Rules 1 and " + "15" + "2.9, and point (1, " + "7" + "4).\n")
        said = self.refused(BOOK)
        for number in ("73", "152.9", "74"):
            self.assertIn(f"CLAUDE.md:1 names Rule {number}, which", said)

    def test_a_rule_without_reason_or_file(self):
        self.change("RULEBOOK.md", "*Why:* a false line is found out.\n", "")
        self.change("RULEBOOK.md", "*Why:* it reads as an apology.\n*Enforced by:* `scripts/check.py`", "*Why:* it reads as an apology.\n*Enforced by:* `scripts/gone.py`")
        self.change("RULEBOOK.md", "## B. Guidance", "### Rule 8. Back again\n\n*Why:* x\n\n### Rule 1. Twice\n*Why:* x\n*Enforced by:* a feeling\n\n### Rule 2" + "00. Mine\n*Why:* x\n*Enforced by:* `scripts/check.py`\n\n## B. Guidance")
        said = self.refused(BOOK)
        for says in ("Rule 152: scripts/gone.py does not exist", "Rule 8 was given up", "Rule 8 has no line *Enforced by:*", "Rule 1 stands there twice", "own rules start at 500"):
            self.assertIn(says, said)

    def test_names_of_nothing(self):
        for text, says in (("read knowledge/" + "gone.md first", "knowledge/gone.md does not exist"), ("`gone" + ".py` does it", "no file has the name gone.py"),
                           ("[here](docs/x.md)", "leads to nothing"), ("[here](RULEBOOK.md#nowhere)", "names a heading that does not exist"),
                           ("`python scripts/check.py jump --day 3`", "has no command 'jump'"), ("`python scripts/check.py look --week`", "has no option --week"),
                           ("[here](../../etc/passwd)", "leads out of this folder")):
            self.write("CLAUDE.md", text + "\n")
            self.assertIn(says, self.refused(REFS), text)

    def test_names_that_may_be_missing(self):
        self.write("CLAUDE.md", "`knowledge/company-<company>.md`, cvs/<company>/<role>/cv.tex, `state/queue.json`, search-and-apply/profile.json, `python scripts/check.py look --help`, "
                   "[site](https://example.com/x.md)\n")
        self.ok(REFS, says="PASS")


class Secrets(Folder):
    """leak_scan.py"""

    def scan(self, *args):
        return self.run_script(LEAKS, *args)

    def test_a_clean_folder(self):
        done = self.scan()
        self.assertEqual(done.returncode, 0, done.out)

    def test_keys_and_numbers(self):
        card, account = "4111 1111 1111 " + "1111", "FI21 1234 5600 0007 " + "85"
        for kind, text in (("aws-access-key", "AKIA" + "ABCDEFGHIJKLMNOP"), ("github-token", "ghp_" + "a1" * 18), ("anthropic-key", "sk-ant-" + "api03-" + "x9" * 20),
                           ("stripe-secret-key", "sk_live_" + "a1" * 12), ("google-api-key", "AIza" + "a" * 35), ("private-key", "-----BEGIN " + "PRIVATE KEY-----"), ("card-number", card),
                           ("bank-account", account), ("password", "pass" + "word: Kesä2030x"), ("password", "https://ana:" + "s3cret99@example.com/"), ("key", "api" + "_key = abcdefghij0123456789")):
            for name in ("knowledge/note.md", "profile-updates.md"):   # in a shipped file and in a file of the person
                file = self.write(name, f"before {text} after\n")
                done = self.scan()
                self.assertEqual((done.returncode, f"{name}:1: [{kind}]" in done.out), (1, True), (name, text, done.out))
                self.assertNotIn(text, done.out)   # the report itself holds no secret
                file.unlink()

    def test_what_is_no_secret(self):
        self.write("knowledge/note.md", "password: ask the person\npassword = os.environ['X1']\n4111 1111 1111 1112 is no card\nFI99 1234 5600 0007 85 is no account\n"
                   "phone +358 00 555 0123, order 1234567890123456\n<your password here 1>\n")
        self.assertEqual(self.scan().returncode, 0, self.scan().out)

    def test_who_somebody_is(self):
        """An address or a home folder is a finding in a public file; the person's own files may hold it."""
        mail, home = "maria.silva" + "@gmail.com", "/Users/" + "mariasilva/Documents/"
        for text, kind in ((mail, "email"), (home, "home-path"), ("C:\\Users\\" + "Maria Silva\\Desktop", "home-path")):
            self.write("knowledge/note.md", text + "\n")
            self.assertIn(f"[{kind}]", self.scan().out, text)
        self.path("knowledge/note.md").unlink()
        self.write("master-cv/master-cv-v1.md", f"- Email: {mail}\n- {home}\n")
        self.write("knowledge/other.md", "ines.goncalves@example.org, noreply@company.fi, git@github.com, /home/user/x, C:\\Users\\you\\x\n")
        self.assertEqual(self.scan().returncode, 0, self.scan().out)

    def test_the_denylist(self):
        self.path("knowledge/note.md").write_text("The Sousa case\nkesäkuu\n", encoding="utf-8")
        deny = self._base / "deny list.txt"
        deny.write_text("# private\nsousa\nre:kes.kuu\n", encoding="utf-8")
        done = self.scan("--denylist", str(deny))
        self.assertEqual((done.returncode, done.out.count("[denylist]")), (1, 2), done.out)
        self.assertNotIn("Sousa", done.out)
        self.refused(LEAKS, "--denylist", "nowhere.txt", code=2, says="does not exist")

    def test_hooks_of_one_computer(self):
        """The hooks hold the path of this computer's Python, so they stay out of the settings that everybody gets."""
        for command, wanted in (('"C:\\\\Users\\\\you\\\\python.exe" hook.py', 1), ("/opt/python3 hook.py", 1), ("python hook.py", 0)):
            self.write(".claude/settings.json", {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})
            done = self.scan()
            self.assertEqual((done.returncode, "settings.local.json" in done.out), (wanted, bool(wanted)), command)
        self.write(".claude/settings.json", "{broken")
        self.assertIn("is not valid JSON", self.scan().out)

    @unittest.skipIf(GIT is None, "git is not installed")
    def test_what_git_holds(self):
        def git(*args):
            subprocess.run([GIT, "-c", "user.name=Ana Example", "-c", "user.email=ana@example.org", "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, capture_output=True)
        shutil.copy(REPO / ".gitignore", self.root / ".gitignore")
        self.write("knowledge/note.md", "nothing special\n")
        self.write("reference-docs/PUT-YOUR-DOCUMENTS-HERE.txt", "this note belongs to Wayseeker\n")
        self.write("reference-docs/notes.txt", "x\n")
        personal = ("master-cv/master-cv-v1.md", "search-and-apply/profile.json", "reference-docs/notes.txt")
        git("init", "-q")
        git("add", ".")
        self.ok(LEAKS, "--public", says="git holds no personal file")
        git("add", "-f", *personal)
        said = self.refused(LEAKS, "--public", says="git rm --cached")
        for name in personal:
            self.assertIn(f"{name}: [personal file]", said)
        git("rm", "-q", "--cached", *personal)
        self.write("knowledge/note.md", "token " + "ghp_" + "b2" * 18 + "\n")
        git("add", ".")
        git("commit", "-q", "-m", "one")
        self.write("knowledge/note.md", "nothing special\n")
        git("commit", "-q", "-am", "two")
        self.ok(LEAKS, "--public")
        self.assertIn("[github-token]", self.refused(LEAKS, "--git-log"))


    @unittest.skipIf(GIT is None, "git is not installed")
    def test_a_repository_around_the_folder(self):
        """Somebody keeps all documents in one repository: its answers say nothing about this folder."""
        inner = self.path("all documents/way seeker")
        shutil.copytree(self._base / "person", inner)
        subprocess.run([GIT, "init", "-q", str(inner.parent)], check=True, capture_output=True)
        subprocess.run([GIT, "-C", str(inner.parent), "add", "."], check=True, capture_output=True)   # with the personal files
        for step in (lambda: None, lambda: (inner / ".git").mkdir()):   # nothing there, and a broken one
            step()
            self.ok(LEAKS, "--public", "--root", str(inner), says="there is no git here")


class Everything(Folder):
    """run_all_checks.py"""

    def setUp(self):
        super().setUp()
        for name in ("RULEBOOK.md", "search-and-apply/sources.md"):
            self.write(name, (REPO / name).read_text(encoding="utf-8"))

    def test_one_line_for_each_check(self):
        said = self.run_script(ALL).out
        for name in ("rulebook", "names in the texts", "secrets and personal files", "settings", "job boards", "applications", "LinkedIn ledger", "state files", "safety checks"):
            self.assertRegex(said, rf"(?m)^(PASS|FAIL)  {name}")
        self.assertRegex(said, r"(?m)^PASS  safety checks: not switched on yet")

    def test_what_is_wrong_is_named(self):
        self.write("state/queue.json", "{broken")
        self.write("search-and-apply/profile.json", {"fit_floor": 70})
        done = self.run_script(ALL)
        self.assertEqual(done.returncode, 1)
        self.assertIn("state/queue.json cannot be read", done.out)
        self.assertIn("fit_floor must be a number from 0 to 10 (found 70)", done.out)
        self.assertEqual(len(self.run_script(ALL, "--quiet").out.splitlines()), 1)

    def test_not_a_wayseeker_folder(self):
        self.path("RULEBOOK.md").unlink()
        self.refused(ALL, says="is no Wayseeker folder")

    def test_this_copy(self):
        """The rulebook and the texts that everybody gets pass their own checks."""
        for script in (BOOK, REFS):
            with self.subTest(script=script):
                done = self.run_script(script, WAYSEEKER_ROOT=str(REPO))
                self.assertEqual(done.returncode, 0, done.out + done.err)


if __name__ == "__main__":
    unittest.main()
