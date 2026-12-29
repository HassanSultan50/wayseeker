"""The files several workers write: the queue, the applications, the LinkedIn ledger, and the lock that keeps them whole (Rules 133, 141, 160, 166)."""
import json
import os
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import JOB, PACK, REPO, SCRIPTS, Folder  # noqa: E402

import safe_json  # noqa: E402

QUEUE, TRACKER, PEOPLE, SETTINGS = "lib/day_queue.py", "lib/tracker.py", "lib/connections.py", "lib/settings.py"


def hours_ago(n: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=n)).isoformat(timespec="seconds")


class Queue(Folder):
    """scripts/lib/day_queue.py"""

    def add(self, **more):
        row = {"company": "Aurora Têxtil Oy", "role": "Payroll Specialist", "url": JOB, "source": "company_pages", "lane": "payroll", **more}
        return self.run_script(QUEUE, "add", "--json", json.dumps(row, ensure_ascii=False))

    def rows(self, *args) -> list:
        return json.loads(self.ok(QUEUE, "list", "--json", *args))

    def test_one_posting_one_row(self):
        self.assertIn("added", self.add(url="https://www.example.com/viewjob?jk=ABC&utm_source=mail#top").out)
        self.assertIn("exists", self.add(url="http://example.com/viewjob/?utm_campaign=x&jk=abc").out)
        self.assertIn("added", self.add(url="https://example.com/viewjob?jk=other", role="Bookkeeper", lane="books").out)
        self.assertEqual(len(self.rows()), 2)

    def test_an_advert_that_was_pasted_as_text(self):
        self.assertIn('"source": "person"', self.add(url="").out)   # a job from a board has an address
        self.assertIn("no address", self.add(url="", source="person").out)
        self.assertIn("exists", self.add(url=None, source="person", company="Aurora Textil").out)
        name = self.rows()[0]["url"]
        self.assertEqual(name, "pasted:aurora-textil/payroll-specialist")
        self.ok(QUEUE, "set", "--url", name, "--stage", "building", "--score", "8")
        self.refused(QUEUE, "set", "--url", name, "--stage", "ready", "--new-url", "the paper", says="https://")
        self.add(url="https://example.com/taken", role="Bookkeeper")
        self.refused(QUEUE, "set", "--url", name, "--stage", "ready", "--new-url", "https://example.com/taken", says="another posting")
        self.ok(QUEUE, "set", "--url", name, "--stage", "ready", "--new-url", JOB)
        self.assertEqual({r["url"]: r["stage"] for r in self.rows()}, {JOB: "ready", "https://example.com/taken": "found"})
        self.refused(QUEUE, "set", "--url", name, "--stage", "ready", says="add it first")

    def test_the_same_job_under_another_address_is_named(self):
        self.add()
        self.assertIn("CHECK: the queue has Aurora Têxtil Oy / Payroll Specialist already", self.add(company="Aurora Textil", url="https://other.example/1").out)

    def test_what_is_refused(self):
        self.write("search-and-apply/sources.md", (REPO / "search-and-apply/sources.md").read_text(encoding="utf-8"))
        for more, says in (({"lane": "it"}, "Rule 165"), ({"region": "mars"}, "Rule 169"), ({"source": "a-board-nobody-knows"}, "Rule 168"),
                           ({"company": " "}, "missing company"), ({"poster": "Kaisa"}, "poster must be an object")):
            done = self.add(**more)
            self.assertEqual(done.returncode, 1, more)
            self.assertIn(says, done.out)
        self.assertIn("not valid JSON", self.refused(QUEUE, "add", "--json", "{broken", code=2))
        self.refused(QUEUE, "add", "--json-file", "state/tmp/nothing.json", code=2, says="does not exist")
        self.refused(QUEUE, "set", "--url", "https://nowhere.example", "--stage", "scored", says="add it first")
        self.assertEqual(self.rows(), [])

    def test_the_file_is_read_whatever_wrote_it(self):
        """PowerShell writes UTF-16, old editors write the Windows code page; a file in state/tmp/ goes after reading."""
        for n, code in enumerate(("utf-8", "utf-8-sig", "utf-16", "cp1252")):
            row = {"company": "Aurora Têxtil Oy", "role": f"Job {n}", "url": f"https://example.com/{n}", "source": "person", "lane": "books"}
            file = self.path("state/tmp/row.json")
            file.write_bytes(json.dumps(row, ensure_ascii=False).encode(code))
            self.ok(QUEUE, "add", "--json-file", "state\\tmp\\row.json", says="Aurora Têxtil Oy")
            self.assertFalse(file.exists(), code)
        self.assertEqual({r["company"] for r in self.rows()}, {"Aurora Têxtil Oy"})

    def test_a_posting_moves_on(self):
        self.add()
        self.ok(QUEUE, "set", "--url", JOB, "--stage", "scored", "--score", "7,5", "--gates", "language:no; on-site:Lahti", "--pack", PACK.replace("/", "\\"))
        row = self.rows()[0]
        self.assertEqual((row["score"], row["gates"], row["pack_dir"], row["stage"]), (7.5, ["language:no", "on-site:Lahti"], PACK, "scored"))
        self.assertEqual([h["stage"] for h in row["history"]], ["found", "scored"])
        self.refused(QUEUE, "set", "--url", JOB, "--stage", "sent", says="'sent' is not one of")
        self.refused(QUEUE, "set", "--url", JOB, "--stage", "scored", "--score", "good", code=2, says="is not a number")
        self.assertEqual(json.loads(self.ok(QUEUE, "summary"))["lanes"]["payroll"]["fits"], 1)

    def test_the_order_of_work(self):
        """Hiring posts first, then home before the rest, newest first (Rules 44, 167, 169)."""
        for name, more in (("far", {"region": "row", "posted_at": "2030-01-09"}), ("old", {"posted_at": "2030-01-01"}), ("new", {"posted_at": "2030-01-08"}),
                           ("post", {"region": "eu", "source": "linkedin_post", "posted_at": "2029-12-01"})):
            self.add(url=f"https://example.com/{name}", role=name, **more)
        self.assertEqual([r["role"] for r in self.rows("--ordered")], ["post", "new", "old", "far"])
        self.assertEqual([r["role"] for r in self.rows("--region", "eu")], ["post"])

    def test_watermarks(self):
        mark = ("--source", "Linkedin_Posts", "--lane", "payroll")
        self.assertEqual(self.ok(QUEUE, "watermark", "get", *mark).strip(), "none")
        self.ok(QUEUE, "watermark", "set", *mark, "--value", hours_ago(1))
        self.assertIn("T", self.ok(QUEUE, "watermark", "get", *mark))
        self.refused(QUEUE, "watermark", "set", *mark, "--value", hours_ago(-24), says="lies in the future")
        self.refused(QUEUE, "watermark", "set", *mark, "--value", "yesterday", says="is not a time")

    def test_one_run_at_a_time(self):
        self.ok(QUEUE, "run", "status", says="no run is active")
        self.ok(QUEUE, "run", "start", "--scheduled", says="Nothing can be approved")
        self.refused(QUEUE, "run", "start", says="run end")
        self.ok(QUEUE, "run", "end", says="ended: the scheduled run")
        self.ok(QUEUE, "run", "start", says="an interactive run")
        self.edit("state/run.json", lambda r: r.update(started_at=hours_ago(7), expires_at=hours_ago(1)))   # it broke off
        self.ok(QUEUE, "run", "status", says="no run is active")
        self.ok(QUEUE, "run", "start")

    def test_a_broken_file_is_never_overwritten(self):
        self.add()
        self.ok(QUEUE, "set", "--url", JOB, "--stage", "scored")
        self.write("state/queue.json", '{"version": 1, "candi')
        self.assertIn("queue.json.bak", self.refused(QUEUE, "add", "--json", "{}", code=1) + self.refused(QUEUE, "list", code=2, says="not valid JSON"))
        self.assertEqual(self.read("state/queue.json"), '{"version": 1, "candi')


class Lock(Folder):
    """scripts/lib/safe_json.py: parallel workers lose nothing, and a stopped one blocks nobody."""

    def test_eight_writers_at_once(self):
        env = {**os.environ, "WAYSEEKER_ROOT": str(self.root), "PYTHONIOENCODING": "utf-8"}
        rows = [json.dumps({"company": f"Company {n}", "role": "Ä", "url": f"https://example.com/{n}", "source": "person", "lane": "books"}) for n in range(8)]
        started = [subprocess.Popen([sys.executable, str(SCRIPTS / QUEUE), "add", "--json", row], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for row in rows]
        for p in started:
            said = p.communicate(timeout=120)[0].decode("utf-8", "replace")
            self.assertEqual(p.returncode, 0, said)
        self.assertEqual(len(self.data("state/queue.json")["candidates"]), 8)
        self.assertEqual([f.name for f in self.path("state").glob(".*")], [])   # no lock and no half-written file stays

    def test_the_lock_of_a_stopped_program(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait(timeout=60)
        file = self.path("state/numbers.json")
        lock = file.with_name(".numbers.json.lock")
        for content, age in ((f"{gone.pid} abc", 0), ("", 60), (f"{os.getpid()} abc", safe_json.STALE_SECONDS + 5)):
            lock.write_text(content, encoding="utf-8")
            os.utime(lock, (time.time() - age, time.time() - age))
            with safe_json.locked(file, timeout=5):
                safe_json.atomic_save(file, [content])
            self.assertFalse(lock.exists(), content)

    def test_a_living_owner_is_respected(self):
        file = self.path("state/numbers.json")
        lock = file.with_name(".numbers.json.lock")
        lock.write_text(f"{os.getpid()} somebody-else", encoding="utf-8")
        with self.assertRaises(safe_json.LockTimeout):
            with safe_json.locked(file, timeout=0.2):
                pass
        self.assertTrue(lock.exists())

    def test_load_and_backup(self):
        file = self.path("state/numbers.json")
        self.assertEqual(safe_json.load(file, []), [])
        with self.assertRaises(safe_json.StateFileError):
            safe_json.load(file)
        safe_json.atomic_save(file, ["ä"], backup=True)
        safe_json.atomic_save(file, ["ł"], backup=True)
        self.assertEqual((safe_json.load(file), safe_json.load(file.with_name("numbers.json.bak"))), (["ł"], ["ä"]))
        self.assertIn("ł", file.read_text(encoding="utf-8"))


class Tracker(Folder):
    """scripts/lib/tracker.py"""
    ROW = {"company": "Aurora Têxtil Oy", "position": "Payroll Specialist", "route": "portal", "score": "7,5", "lane": "payroll", "applied_at": "2030-01-04",
           "contact_made": {"who": "Kaisa Lindström", "channel": "linkedin", "date": "2030-01-04"}, "followup_due": "2030-01-18", "next_action": "write to Kaisa"}

    def add(self, **more):
        return self.run_script(TRACKER, "add", "--json", json.dumps({**self.ROW, **more}, ensure_ascii=False))

    def set(self, field, value, company="aurora textil", **more):
        return self.run_script(TRACKER, "set", "--company", company, "--field", field, "--value", value, **more)

    def row(self, n=0) -> dict:
        return self.data("state/applications.json")[n]

    def test_a_complete_row(self):
        self.assertEqual(self.add(url="https://aurora.teamtailor.com/jobs/1").returncode, 0)
        row = self.row()
        self.assertEqual((row["score"], row["status_norm"], row["outcome"], row["ats_norm"], row["role_family"], row["region"]), (7.5, "submitted", "open", "teamtailor", "payroll", "home"))

    def test_an_incomplete_row_is_refused(self):
        done = self.add(contact_made=None, followup_due=None, next_action="", score=None)
        self.assertEqual(done.returncode, 1)
        for says in ("contact_made missing (Rule 157)", "ten working days after 2030-01-04 is 2030-01-18", "next_action missing", "score missing"):
            self.assertIn(says, done.out)
        self.assertFalse(self.path("state/applications.json").exists())

    def test_the_accents_do_not_matter(self):
        self.add()
        self.assertIn("REFUSED (Rule 48)", self.add(company="AURORA TEXTIL", position="payroll specialist").out)
        self.assertIn("Aurora Têxtil Oy", self.ok(TRACKER, "show", "--company", "aurora textil ltd"))
        self.assertIn("Aurora Têxtil Oy", self.ok(TRACKER, "show", "--company", "auror"))

    def test_no_uncertain_status(self):
        self.add()
        self.assertIn("REFUSED (Rule 113)", self.set("status", "likely_submitted").out)
        self.assertEqual(self.set("status", "confirmed").returncode, 0)
        self.assertEqual(self.row()["status_norm"], "confirmed")
        self.assertIn("follows from the status", self.set("outcome", "rejected").out)

    def test_one_follow_up_then_closed(self):
        self.add()
        self.ok(TRACKER, "due", "--date", "2030-01-17", says="0 row(s) due")
        self.ok(TRACKER, "due", "--date", "2030-01-18", says="follow up: Aurora Têxtil Oy / Payroll Specialist, applied 2030-01-04, due 2030-01-18, contact: Kaisa Lindström")
        self.set("followup_sent", "2030-01-18")
        self.ok(TRACKER, "due", "--date", "2030-01-31", says="0 row(s) due")
        self.ok(TRACKER, "due", "--date", "2030-02-01", says="close: Aurora Têxtil Oy")
        self.set("outcome", "no_response")
        self.ok(TRACKER, "due", "--date", "2030-02-01", says="0 row(s) due")
        self.assertEqual(self.row()["outcome"], "no_response")
        self.refused(TRACKER, "due", "--date", "soon", says="YYYY-MM-DD")

    def test_an_interview_stays_on_record(self):
        self.add()
        self.set("status", "interview")
        self.set("status", "rejected")
        self.assertTrue(self.row()["interviewed_at"])
        self.assertEqual(self.row()["outcome"], "rejected")

    def test_two_rows_need_the_position(self):
        self.add()
        self.add(position="Payroll Assistant")
        self.assertIn("2 rows match", self.set("next_action", "x").out)
        self.ok(TRACKER, "set", "--company", "Aurora Têxtil", "--position", "payroll assistant", "--field", "next_action", "--value", "call Matti")
        self.assertEqual(self.row(1)["next_action"], "call Matti")
        self.assertEqual(self.set("next_action", "x", company="Nobody").returncode, 1)


class Ledger(Folder):
    """scripts/lib/connections.py"""
    KAISA = {"name": "Kaisa Lindström", "profile_url": "https://fi.linkedin.com/in/Kaisa-Lindstr%C3%B6m/?x=1", "company": "Aurora Têxtil Oy", "relation": "hiring_manager",
             "lane": "payroll", "region": "home", "posting_url": JOB}
    KEY = "in/kaisa-lindström"

    def setUp(self):
        super().setUp()
        self.edit("search-and-apply/profile.json", lambda p: p["linkedin"].update(window=["00:00", "23:59"]))

    def add(self, command="add", *options, **more):
        return self.run_script(PEOPLE, command, "--json", json.dumps({**self.KAISA, **more}, ensure_ascii=False), *options)

    def set(self, state, *options, url=KEY):
        return self.run_script(PEOPLE, "set", "--url", url, "--state", state, *options)

    def person(self, key=KEY) -> dict:
        return self.data("state/connections.json")["people"][key]

    def test_one_person_is_asked_once(self):
        self.assertIn("added", self.add().out)
        again = self.add(profile_url="linkedin.com/in/kaisa-lindström")
        self.assertEqual((again.returncode, "Rule 46" in again.out), (1, True))
        self.refused(PEOPLE, "check-contact", "--name", "kaisa lindstrom", says="CONTACTED BEFORE")
        self.ok(PEOPLE, "check-contact", "--name", "Matti Virtanen", says="no prior contact")
        self.refused(PEOPLE, "check-contact", code=2)

    def test_one_person_per_posting(self):
        self.add()
        matti = {"name": "Matti Virtanen", "profile_url": "https://www.linkedin.com/in/matti-virtanen", "relation": "team_lead"}
        self.assertIn("1 per posting", self.add(**matti).out)
        self.assertIn("added", self.add(**matti, extra_person="ask Matti too").out)

    def test_who_was_written_to_by_mail(self):
        self.write("state/applications.json", [{"company": "Aurora Têxtil Oy", "position": "Clerk", "contact_made": {"who": "Kaisa Lindström", "channel": "email", "date": "2029-05-02"}}])
        self.assertIn("Kaisa Lindström was written to (email, 2029-05-02)", self.add().out)

    def test_what_is_refused(self):
        for more, says in (({"profile_url": "https://www.linkedin.com/company/aurora"}, "not the address of a LinkedIn profile"), ({"relation": "friend"}, "is not one of"),
                           ({"lane": "it"}, "is not one of"), ({"name": ""}, "missing name")):
            self.assertIn(says, self.add(**more).out)
        self.assertIn("add the person first", self.set("accepted").out)
        self.add()
        self.assertIn("is not a step of Rule 166", self.set("opener_sent").out)
        self.set("accepted")
        self.assertIn("needs --opener-review", self.set("opener_sent").out)
        self.write("state/outreach-reviews/x.json", {"status": "validated", "to": "Kaisa Lindström"})
        self.assertIn("is not approved by the person", self.set("opener_sent", "--opener-review", "state/outreach-reviews/x.json").out)
        self.assertIn("needs --note", self.set("opener_skipped").out)
        self.set("blocked")
        self.assertIn("nothing more", self.set("accepted").out)

    def test_a_request_that_waits(self):
        self.assertIn("reason", self.add("defer", profile_url="").out)
        self.assertIn("due: Kaisa Lindström", self.add("defer", profile_url="", reason="weekend").out)
        self.ok(PEOPLE, "check-contact", "--name", "Kaisa Lindström", says="waits since")
        self.assertIn("already due", self.add("defer", profile_url="", reason="weekend").out)
        self.assertIn("weekend", self.ok(PEOPLE, "due"))
        self.assertIn("give the profile", self.set("requested", url="name/kaisa-lindstrom").out)
        self.assertEqual(self.set("requested", "--profile-url", self.KAISA["profile_url"], url="name/kaisa-lindstrom").returncode, 0)
        self.assertEqual(self.person()["state"], "requested")

    def test_a_cancelled_plan_stays_cancelled(self):
        self.add("defer", reason="weekend")
        self.assertIn("needs --note", self.set("request_cancelled").out)
        self.set("request_cancelled", "--note", "she left the company")
        for done in (self.add(), self.add("defer", reason="again")):
            self.assertIn("she left the company", done.out)
        self.assertEqual(self.set("request_due", "--note", "yes, ask her").returncode, 0)

    def test_a_warm_company_gets_no_cold_request(self):
        self.path("interviews/aurora-textil").mkdir(parents=True)
        self.assertIn("Rule 84", self.add("defer", reason="weekend").out)
        self.refused(PEOPLE, "check-contact", "--name", "Kaisa Lindström", "--company", "Aurora Têxtil Oy", says="WARM COMPANY")

    def test_the_caps(self):
        self.ok(PEOPLE, "caps", says="requests allowed")
        self.edit("search-and-apply/profile.json", lambda p: p["linkedin"].update(per_run=1))
        self.add()
        self.refused(PEOPLE, "caps", says="CAP REACHED: run 1/1")
        self.refused(PEOPLE, "caps", "--for", "request", says="run 1/1")
        self.ok(PEOPLE, "caps", "--for", "opener")

    def test_a_hold_stops_requests_and_not_openers(self):
        self.change("search-and-apply/config.md", "- **Status:** ACTIVE", "- **Status:** PAUSED (LinkedIn showed a warning)")
        self.refused(PEOPLE, "caps", "--for", "request", says="ON HOLD")
        self.ok(PEOPLE, "caps", "--for", "opener", says="openers allowed")

    def test_linkedin_switched_off(self):
        self.edit("search-and-apply/profile.json", lambda p: p["linkedin"].update(mode="off"))
        for kind in ((), ("--for", "request"), ("--for", "opener")):
            self.refused(PEOPLE, "caps", *kind, says="LinkedIn is off")
        self.ok(PEOPLE, "due")

    def test_a_request_nobody_answered(self):
        self.add()
        self.ok(PEOPLE, "stale", says="0 request(s)")
        self.edit("state/connections.json", lambda d: d["people"][self.KEY].update(requested_at=hours_ago(24 * 22)))
        self.ok(PEOPLE, "stale", says="Kaisa Lindström")
        self.ok(PEOPLE, "stale", "--days", 30, says="0 request(s)")
        self.set("withdrawn")
        self.assertEqual(self.person()["state"], "withdrawn")


class Consoles(Folder):
    """An old Windows console knows few letters; the scripts must not stop there."""

    def test_an_old_code_page(self):
        name = "Łódź 東京 Têxtil"
        row = json.dumps({"company": name, "role": "Księgowa", "url": "https://example.com/1", "source": "person", "lane": "books"}, ensure_ascii=False)
        self.write("state/tmp/row.json", row)
        for code in ("cp1252", "cp437", "ascii"):
            done = self.run_script(QUEUE, "list", PYTHONIOENCODING=code)
            self.assertEqual(done.returncode, 0, done.err)
        self.ok(QUEUE, "add", "--json-file", "state/tmp/row.json", PYTHONIOENCODING="cp1252", says=name)
        self.ok(QUEUE, "list", PYTHONIOENCODING="cp1252", says=name)
        self.assertEqual(self.data("state/queue.json")["candidates"]["example.com/1"]["company"], name)


if __name__ == "__main__":
    unittest.main()
