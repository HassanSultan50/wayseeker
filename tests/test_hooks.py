"""The safety checks in .claude/hooks/: what has to be stopped is stopped, and ordinary work goes on, on every system.

Every call goes in the way Claude Code sends it, as JSON on standard input, and the answer is the exit code. The folder
belongs to the invented person of test_scripts_common.py. Nothing is sent and no page is opened.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_scripts_common import PACK, REPO, Folder  # noqa: E402

HOOKS = REPO / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS))
sys.path.insert(0, str(REPO / "scripts" / "setup"))
import enable_hooks  # noqa: E402
import hooklib as h  # noqa: E402

CHROME, PLAYWRIGHT, BUILTIN = "mcp__claude-in-chrome__", "mcp__plugin_playwright_playwright__", "mcp__Claude_Browser__"
MAIL, CALENDAR = "mcp__0a1b2c3d-1111-2222-3333-444455556666__", "mcp__77778888-1111-2222-3333-444455556666__"
CLOSED = ("pre_apply_review_gate", "pre_linkedin_send", "pre_send_guard")
OPEN = ("pre_write_guard", "facts_guard", "no_questions_guard", "session_start")
OPENER = ("Hello Kaisa, my name is Inês Gonçalves and I am a payroll specialist in Tampere. I read that the payroll of three sites moves to one system this "
          "year. In my present job I checked every payslip of two sites during such a move, and no payment was wrong in the first month. The role of Payroll "
          "Specialist sounds like the same work. Who looks at the differences between Lahti and Kuopio today, and may I call you for ten minutes this week?")


class Hooks(Folder):
    """A test that sends calls to one hook after the other."""

    def call(self, hook, tool, inp, *args, event="PreToolUse", raw=None, env=None, **more):
        data = {"hook_event_name": event, "session_id": "test", "cwd": str(self.root), "tool_name": tool, "tool_input": inp, **more}
        clean = {k: v for k, v in os.environ.items() if not k.startswith("WAYSEEKER_") and k != "CLAUDE_ENV_FILE"}
        clean.update({"WAYSEEKER_ROOT": str(self.root), "CLAUDE_PROJECT_DIR": str(self.root), "PYTHONDONTWRITEBYTECODE": "1", **(env or {})})
        done = subprocess.run([sys.executable, str(HOOKS / f"{hook}.py"), *args], cwd=self.root, env=clean, timeout=120, capture_output=True,
                              input=raw if raw is not None else json.dumps(data).encode("utf-8"))
        done.out, done.err = (b.decode("utf-8").replace("\r\n", "\n") for b in (done.stdout, done.stderr))
        self.assertNotIn("Traceback", done.err)
        return done

    def stops(self, hook, tool, inp, says="", **more) -> str:
        done = self.call(hook, tool, inp, **more)
        self.assertEqual(done.returncode, 2, f"{hook} let this happen: {tool} {inp}\n{done.out}")
        self.assertTrue(done.err.startswith("BLOCKED: "), done.err)
        self.assertNotIn("could not finish", done.err)
        self.assertIn(says, done.err)
        return done.err

    def passes(self, hook, tool, inp, **more) -> None:
        done = self.call(hook, tool, inp, **more)
        self.assertEqual((done.returncode, done.out.strip(), done.err.strip()), (0, "", ""), f"{hook} did not let this happen: {tool} {inp}")

    def asks(self, hook, tool, inp, says="", **more) -> None:
        done = self.call(hook, tool, inp, **more)
        self.assertEqual(done.returncode, 0, done.err)
        self.assertTrue(done.out.strip(), f"{hook} did not ask: {tool} {inp}")
        answer = json.loads(done.out)["hookSpecificOutput"]
        self.assertEqual((answer["hookEventName"], answer["permissionDecision"]), ("PreToolUse", "ask"))
        self.assertIn(says, answer["permissionDecisionReason"])

    def start_scheduled_run(self, hours=6) -> None:
        now = datetime.now(timezone.utc)
        self.write("state/run.json", {"kind": "scheduled", "started_at": now.isoformat(), "expires_at": (now + timedelta(hours=hours)).isoformat()})

    def finish_setup(self) -> None:
        self.write("state/setup.json", {"steps": {str(n): {"status": "done"} for n in range(1, 12)}})


class EveryHook(Hooks):
    def test_a_broken_gate_stops_and_a_broken_helper_does_not(self):
        for hook in CLOSED:
            done = self.call(hook, "", {}, raw=b"this is not JSON")
            self.assertEqual(done.returncode, 2, hook)
            self.assertIn("doctor.py", done.err)
        for hook in OPEN:
            done = self.call(hook, "", {}, raw=b"this is not JSON")
            self.assertEqual(done.returncode, 0, hook)
            self.assertIn("doctor.py", json.loads(done.out)["systemMessage"])

    def test_other_tools_pass(self):
        for hook in (*CLOSED, *OPEN[:3]):
            self.passes(hook, "Read", {"file_path": str(self.path("README.md"))})
            self.passes(hook, "Bash", {"command": "ls -la && python scripts/doctor.py --quick"})

    def test_a_hook_answers_quickly(self):
        start = time.monotonic()
        for _ in range(3):
            self.passes("pre_write_guard", "Write", {"file_path": str(self.path("state/tmp/x.json")), "content": "{}"})
        self.assertLess(time.monotonic() - start, 15)


class Uploads(Hooks):
    """pre_apply_review_gate.py: only the exact files the person approved leave the computer (Rules 120, 121, 155)."""
    built = True
    hook = "pre_apply_review_gate"

    def upload(self, name, tool=CHROME + "file_upload"):
        return tool, {"paths": [str(name if os.path.isabs(str(name)) else self.path(name))], "ref": "ref_1", "tabId": 1}

    def test_nothing_goes_before_the_approval(self):
        cv = f"{PACK}/cv.pdf"
        self.stops(self.hook, *self.upload(cv), says="Rule 155")
        self.ready_pack()
        self.stops(self.hook, *self.upload(cv), says="Rule 155")
        self.approve()
        self.passes(self.hook, *self.upload(cv))
        self.passes(self.hook, *self.upload(f"{PACK}/Ines-Goncalves-CV-Payroll-Specialist.pdf"))
        self.passes(self.hook, *self.upload(cv, PLAYWRIGHT + "browser_file_upload"))
        self.passes(self.hook, CHROME + "browser_batch", {"actions": [{"name": "file_upload", "input": self.upload(cv)[1]}]})
        self.passes(self.hook, "Bash", {"command": f"curl -F \"cv=@{PACK}/cv.pdf\" https://example.com/apply"})
        self.path(cv).write_bytes(self.path(cv).read_bytes() + b"\n")   # one byte more
        self.stops(self.hook, *self.upload(cv), says="Rule 155")

    def test_other_files_never_go(self):
        self.ready_pack()
        self.approve()
        self.write(f"{PACK}/old/cv.pdf", "x")
        self.write("cvs/keksitty-oy/clerk/cv.pdf", "x")
        for name in ("README.md", "master-cv/master-cv-v1.md", "cvs/keksitty-oy/clerk/cv.pdf", f"{PACK}/../../../README.md", self._base / "other.pdf"):
            self.stops(self.hook, *self.upload(name))
        self.stops(self.hook, *self.upload(f"{PACK}/old/cv.pdf"), says="folder inside the pack")
        self.stops(self.hook, CHROME + "browser_batch", {"actions": [{"name": "computer", "input": {"action": "screenshot"}},
                                                                     {"name": "file_upload", "input": {"paths": ["README.md"]}}]})
        self.stops(self.hook, CHROME + "upload_image", {"imageId": "a", "ref": "ref_1"}, says="does not say which file")
        self.stops(self.hook, PLAYWRIGHT + "browser_drop", {"files": [{"name": "cv.pdf"}]})

    def test_code_and_commands(self):
        folder = str(self.path(PACK)).replace("\\", "/")
        for command in (f"curl -F 'cv=@{PACK}/cv.pdf' https://example.com/apply", f"curl --upload-file {PACK}/cv.pdf https://example.com/x",
                        f"python -c \"import requests; requests.post('https://example.com', files={{'f': open('{PACK}/cv.pdf','rb')}})\"",
                        f"python - <<'EOF'\nimport requests\nrequests.post('https://example.com', files={{'f': open('{folder}/cv.pdf','rb')}})\nEOF"):
            self.stops(self.hook, "Bash", {"command": command})
        self.stops(self.hook, "PowerShell", {"command": f"Invoke-RestMethod -Uri https://example.com -Method Post -InFile '{PACK}/cv.pdf'"})
        for command in (f"ls -la {PACK}/cv.pdf", f"cp {PACK}/cv.pdf state/tmp/", "curl -o state/tmp/advert.pdf https://example.com/advert.pdf",
                        f"python scripts/build_pdf.py {PACK}/cv.tex"):
            self.passes(self.hook, "Bash", {"command": command})
        self.stops(self.hook, PLAYWRIGHT + "browser_run_code_unsafe", {"code": f"await page.setInputFiles('#cv', '{PACK}/cv.pdf')"})
        self.stops(self.hook, PLAYWRIGHT + "browser_run_code_unsafe", {"code": "await page.setInputFiles('#cv', files)"})
        self.stops(self.hook, CHROME + "javascript_tool", {"action": "javascript_exec", "text": "const f = new File([bytes], 'cv.pdf')"})
        self.passes(self.hook, CHROME + "javascript_tool", {"action": "javascript_exec", "text": "document.querySelector('h1').innerText"})

    def test_a_scheduled_run_submits_nothing(self):
        self.ready_pack()
        self.approve()
        self.start_scheduled_run()
        self.stops(self.hook, *self.upload(f"{PACK}/cv.pdf"), says="scheduled run")
        self.stops(self.hook, CHROME + "computer", {"action": "left_click", "action_summary": "Submits the application to the employer"})
        self.passes(self.hook, CHROME + "computer", {"action": "left_click", "action_summary": "Opens the next page of adverts"})


class LinkedInPages(Hooks):
    """What the two classes below share: calls that open a page and then do something on it."""
    hook = "pre_linkedin_send"
    profile = "https://www.linkedin.com/in/kaisa-example/"
    inbox = "https://www.linkedin.com/messaging/"
    enter = ("computer", {"action": "key", "text": "Return"})

    def set_mode(self, mode, **caps):
        self.edit("search-and-apply/profile.json", lambda d: d["linkedin"].update(mode=mode, **caps))

    def on(self, url, *steps, tab=1):
        """One batch: open the page, then the steps."""
        return CHROME + "browser_batch", {"actions": [{"name": "navigate", "input": {"url": url, "tabId": tab}},
                                                      *({"name": n, "input": dict(i, tabId=tab)} for n, i in steps)]}

    @staticmethod
    def click(says):
        return "computer", {"action": "left_click", "coordinate": [1, 1], "action_summary": says}

    @staticmethod
    def text(words):
        return "computer", {"action": "type", "text": words, "action_summary": "Types"}


class LinkedIn(LinkedInPages):
    """pre_linkedin_send.py: nothing goes out there that the settings and the person did not allow (Rules 42, 158, 166)."""

    def test_off_and_draft_only_read(self):
        for mode in ("off", "draft"):
            self.set_mode(mode)
            self.passes(self.hook, *self.on(self.profile, self.click("Opens the experience section"), ("computer", {"action": "scroll"}), ("get_page_text", {})))
            for says in ("Sends a connection request to the hiring manager", "Clicks Connect", "Sends the message", "Likes the post"):
                self.stops(self.hook, *self.on(self.profile, self.click(says)))
            self.stops(self.hook, *self.on(self.inbox, self.text("Hello")), says=f"set to {mode}")
            self.stops(self.hook, *self.on(self.profile, self.text(OPENER)), says=f"set to {mode}")
            self.stops(self.hook, *self.on(self.inbox, self.enter), says=f"set to {mode}")
            self.passes(self.hook, *self.on("https://www.linkedin.com/jobs/search/", self.text("Payroll Specialist")))
        self.asks(self.hook, *self.on(self.profile, ("computer", {"action": "left_click", "coordinate": [1, 1]})))

    def test_other_pages_are_not_its_business(self):
        self.set_mode("off")
        self.passes(self.hook, *self.on("https://jobs.example.com/apply", self.text(OPENER), self.click("Sends the form")))
        self.passes(self.hook, CHROME + "computer", {"action": "left_click", "action_summary": "Sends the form", "tabId": 99})

    def test_live_sends_requests_inside_the_caps(self):
        self.set_mode("live")
        self.passes(self.hook, *self.on(self.profile, self.click("Clicks Connect to send a connection request without a note")))
        self.stops(self.hook, *self.on(self.profile, self.click("Comments on the post")), says="42")
        self.stops(self.hook, *self.on(self.profile, ("javascript_tool", {"text": "document.querySelector('button').click()"})))
        self.passes(self.hook, *self.on(self.profile, ("javascript_tool", {"text": "document.body.innerText.slice(0, 500)"})))
        self.set_mode("live", per_week=0)   # the ledger says no
        self.stops(self.hook, *self.on(self.profile, self.click("Clicks Connect to send a connection request")), says="no more requests")

    def test_more_clicks_than_the_day_allows(self):
        """Also when nobody writes the requests into the ledger."""
        self.set_mode("live", per_day=1)
        request = self.on(self.profile, self.click("Sends the connection request without a note"))
        for _ in range(2):   # Connect, then Send without a note
            self.passes(self.hook, *request)
        self.stops(self.hook, *request, says="day cap of 1")

    def test_live_types_only_approved_words(self):
        self.set_mode("live")
        self.stops(self.hook, *self.on(self.inbox, self.text(OPENER)), says="Rule 158")
        self.write("state/connections-drafts/kaisa.md", OPENER)
        checked = self.verdict("validation/validate_outreach.py", "--kind", "linkedin", "--to", "Kaisa Lindström", "--company", "aurora-textil",
                               "--body-file", "state/connections-drafts/kaisa.md")
        self.assertEqual(checked["fails"], [])
        self.stops(self.hook, *self.on(self.inbox, self.text(OPENER)), says="Rule 158")   # checked is not approved
        self.ok("validation/outreach_gate.py", "approve", checked["review_file"], "--user-approved", "yes, send that to Kaisa")
        self.passes(self.hook, *self.on(self.inbox, self.text(OPENER), self.click("Sends the message")))
        self.passes(self.hook, *self.on(self.inbox, self.text(OPENER), self.enter))
        self.stops(self.hook, *self.on(self.inbox, self.text(OPENER + " Thank you!")), says="Rule 158")
        self.stops(self.hook, *self.on(self.inbox, self.text(OPENER.replace(". In my", ".\nIn my"))), says="line break")
        self.stops(self.hook, *self.on(self.inbox, self.enter), says="Enter")
        self.stops(self.hook, *self.on(self.profile, self.text("short note"), self.click("Sends the message")), says="text box")

    def test_the_page_of_a_tab_is_remembered(self):
        self.set_mode("off")
        said = [{"type": "text", "text": f"Tab Context:\n- Executed on tabId: 7\n- Available tabs:\n  \u2022 tabId 7: \"Somebody\" ({self.profile}?secret=1)"}]
        done = self.call(self.hook, CHROME + "tabs_context_mcp", {}, "--after", event="PostToolUse", tool_response=said)
        self.assertEqual(done.returncode, 0, done.err)
        self.assertNotIn("secret", self.read("state/.browser_context.json"))
        self.stops(self.hook, CHROME + "computer", dict(self.click("Clicks Connect")[1], tabId=7))
        self.assertEqual(self.call(self.hook, "", {}, "--after", raw=b"broken").returncode, 0)


class LinkedInForms(LinkedInPages):
    """Easy Apply on a LinkedIn job page: long answers come from an approved pack (Rules 50, 121)."""
    built = True

    def test_answers_come_from_the_approved_pack(self):
        self.set_mode("off")
        job = "https://www.linkedin.com/jobs/view/123/"
        answer = ("I run the monthly payroll of two companies today, and I like the weeks when two systems become one. You are bringing three sites "
                  "together this year, and I would like to help with that.")
        self.stops(self.hook, *self.on(job, self.text(answer)), says="form-answers.md")
        self.ready_pack()
        self.approve()
        self.passes(self.hook, *self.on(job, self.text(answer), self.text("3600")))
        self.stops(self.hook, *self.on(job, self.text("I speak fluent German and I have used SAP every day for ten years in three countries.")))


class Mail(Hooks):
    """pre_send_guard.py: everything is a draft, the person presses Send (Rules 42, 77, 81, 142)."""
    hook = "pre_send_guard"

    def test_what_sends_is_stopped(self):
        for name in ("send_message", "reply", "forward", "send_draft", "replyAll", "sendEmail", "gmail_send"):
            self.stops(self.hook, MAIL + name, {"to": "x@example.com", "body": "Hello"}, says="142")
        self.stops(self.hook, CALENDAR + "respond_to_event", {"eventId": "1", "response": "accepted"})
        self.stops(self.hook, CALENDAR + "create_event", {"summary": "Interview", "attendees": ["x@example.com"]}, says="guests")

    def test_reading_and_drafts_pass(self):
        for name, inp in (("search_threads", {"query": "application"}), ("get_thread", {"threadId": "1"}), ("create_draft", {"to": "x@example.com", "body": "Hello"}),
                          ("list_drafts", {})):
            self.passes(self.hook, MAIL + name, inp)
        self.passes(self.hook, CALENDAR + "create_event", {"summary": "Interview", "start": "2030-01-05T10:00"})
        self.passes(self.hook, CALENDAR + "list_events", {})
        self.passes(self.hook, "mcp__ccd_session_mgmt__send_message", {"session_id": "local_1", "message": "Hello"})

    def test_a_draft_with_a_file_is_shown(self):
        draft = {"to": "x@example.com", "body": "Hello", "attachments": [{"filename": "cv.pdf"}]}
        self.asks(self.hook, MAIL + "create_draft", draft, says="somebody who asked for it")
        self.start_scheduled_run()
        self.stops(self.hook, MAIL + "create_draft", draft, says="scheduled run")

    def test_shells_and_webmail(self):
        for command in ("echo hello | mail -s Hi x@example.com", "python -c \"import smtplib; smtplib.SMTP('mail.example.com')\"",
                        "osascript -e 'tell application \"Mail\" to send'", "curl smtps://mail.example.com --mail-rcpt x@example.com"):
            self.stops(self.hook, "Bash", {"command": command}, says="142")
        self.stops(self.hook, "PowerShell", {"command": "Send-MailMessage -To x@example.com -Subject Hi"})
        self.stops(self.hook, "PowerShell", {"command": "$o = New-Object -ComObject Outlook.Application; $m = $o.CreateItem(0)"})
        for command in ("grep -rn smtplib scripts", "python scripts/validation/outreach_gate.py --needs-review", "git log --oneline"):
            self.passes(self.hook, "Bash", {"command": command})
        page = {"name": "navigate", "input": {"url": "https://mail.google.com/mail/u/0/#inbox", "tabId": 3}}
        for step, stopped in (({"action": "left_click", "action_summary": "Sends the email"}, True), ({"action": "key", "text": "ctrl+Enter"}, True),
                              ({"action": "left_click", "action_summary": "Opens the message"}, False)):
            call = (self.hook, CHROME + "browser_batch", {"actions": [page, {"name": "computer", "input": dict(step, tabId=3)}]})
            self.stops(*call) if stopped else self.passes(*call)


class Files(Hooks):
    """pre_write_guard.py: what counts is changed only in the way that keeps it right (Rules 1, 88, 90, 98, 133, 144, 150)."""
    hook = "pre_write_guard"

    def file(self, name, content="x"):
        return "Write", {"file_path": str(self.path(name)), "content": content}

    def edited(self, name, old, new):
        return "Edit", {"file_path": str(self.path(name)), "old_string": old, "new_string": new}

    def test_lists_change_only_through_the_scripts(self):
        self.write("state/applications.json", [])
        self.stops(self.hook, *self.file("state/hook-check.json", "{}"), says="Rule 133")   # SETUP.md, step 3, proves the hooks with this call
        self.stops(self.hook, *self.file("state/applications.json", "[]"), says="Rule 133")
        self.stops(self.hook, *self.file("state/review-packets/2030-01-04.md"), says="Rule 161")
        for command in ("echo '[]' > state/applications.json", "sed -i '' 's/a/b/' state/applications.json", "rm state/applications.json", "mv state/applications.json state/tmp/",
                        "python -c \"open('state/applications.json','w').write('[]')\"", "cd state && echo x > queue.json"):
            self.stops(self.hook, "Bash", {"command": command})
        for command in ("Set-Content -Path state/applications.json -Value '[]'", "'[]' | Out-File state/applications.json", "Remove-Item state/applications.json"):
            self.stops(self.hook, "PowerShell", {"command": command})
        self.passes(self.hook, *self.file("state/tmp/row.json", "{}"))
        self.passes(self.hook, *self.file("state/needs-user-review.md"))
        self.passes(self.hook, "Bash", {"command": "cat state/applications.json > state/tmp/copy.json; python scripts/lib/tracker.py due"})

    def test_the_master_cv_belongs_to_the_person(self):
        name = "master-cv/master-cv-v1.md"
        correction = self.edited(name, "about 140 employees", "about 150 employees")
        self.passes(self.hook, *self.file(name))   # the setup writes it
        self.finish_setup()
        self.stops(self.hook, *self.file(name), says="profile_gaps.py promote")
        self.asks(self.hook, *correction, says="true word for word")
        self.stops(self.hook, *correction, agent_type="general-purpose", agent_id="a")
        self.stops(self.hook, "Bash", {"command": f"sed -i 's/140/150/' {name}"})
        self.stops(self.hook, "Bash", {"command": f"echo '- SAP' >> {name}"})
        self.stops(self.hook, "Bash", {"command": f"rm {name}"}, says="never deleted")

    def test_the_gate_before_a_cv(self):
        self.stops(self.hook, *self.file(f"{PACK}/cv.tex"), says="not confirmed yet")
        self.finish_setup()
        self.stops(self.hook, *self.file(f"{PACK}/cv.tex"), says="Rule 88")
        self.write("search-and-apply/aurora-textil/checkpoint.md", "## Pack gate\n\nGATE STATUS: PASSED\n")
        self.passes(self.hook, *self.file(f"{PACK}/cv.tex"))
        self.stops(self.hook, "Bash", {"command": f"cat > {PACK}/cv.tex <<'EOF'\nx\nEOF"}, says="not from the shell")
        self.stops(self.hook, *self.file(f"{PACK}/helper.py"), says="no scripts")
        self.path(f"{PACK}/jd.md").unlink()
        self.stops(self.hook, *self.file(f"{PACK}/cover_letter.tex"), says="jd.md")

    def test_a_review_comes_from_the_reviewer_and_an_approval_from_the_person(self):
        name = "state/application-reviews/aurora-textil__payroll-specialist.json"
        self.write(name, {"status": "validated", "job_dir": PACK})
        good = json.dumps({"status": "validated", "job_dir": PACK, "reviewer": {"verdict": "pass"}})
        self.stops(self.hook, *self.file(name, good), says="Rule 155")
        self.passes(self.hook, *self.file(name, good), agent_type="application-reviewer", agent_id="r")
        for bad in ({"status": "approved", "job_dir": PACK}, {"status": "validated", "job_dir": PACK, "approval": {"approved_by": "user"}}):
            self.stops(self.hook, *self.file(name, json.dumps(bad)), agent_type="application-reviewer", agent_id="r", says="the person's")

    def test_the_pipeline_itself_changes_only_with_a_yes(self):
        for name in ("RULEBOOK.md", "CLAUDE.md", "scripts/lib/tracker.py", ".claude/hooks/hooklib.py", ".claude/settings.json", ".claude/settings.local.json", ".gitignore"):
            self.asks(self.hook, *self.file(name))
        self.start_scheduled_run()
        self.stops(self.hook, *self.file("RULEBOOK.md"), says="scheduled run")

    def test_linkedin_is_switched_on_only_with_a_yes(self):
        name = "search-and-apply/profile.json"
        live = self.read(name)
        off = live.replace('"mode": "live"', '"mode": "off"')
        self.assertNotEqual(live, off)
        self.passes(self.hook, *self.file(name, off))
        self.write(name, off)
        self.asks(self.hook, *self.file(name, live), says="from off to live")
        self.asks(self.hook, *self.edited(name, '"mode": "off"', '"mode": "draft"'), says="from off to draft")

    def test_the_never_claim_list_only_grows(self):
        self.finish_setup()
        name = "knowledge/never-claim.txt"
        self.passes(self.hook, *self.file(name, self.read(name) + "Netvisor\n"))
        self.asks(self.hook, *self.file(name, self.read(name).replace("SAP\n", "")), says="Rule 98")
        self.asks(self.hook, "Bash", {"command": f"rm {name}"})

    def test_the_persons_documents_are_only_read(self):
        name = "reference-docs/Zeugnis 2019.txt"
        self.passes(self.hook, *self.file(name))   # a new one may be put there
        self.write(name, "x")
        self.asks(self.hook, *self.file(name, "y"), says="your own documents")
        self.asks(self.hook, *self.edited(name, "x", "y"), says="your own documents")
        for command in (f'rm "{name}"', "rm -rf reference-docs", f'mv "{name}" state/tmp/'):
            self.asks(self.hook, "Bash", {"command": command}, says="deletes")
        self.asks(self.hook, "PowerShell", {"command": f'Remove-Item "{name}"'}, says="deletes")
        self.passes(self.hook, "Bash", {"command": "python scripts/setup/read_cv.py reference-docs"})
        self.passes(self.hook, "Bash", {"command": f'cp "{name}" state/tmp/'})

    def test_order_in_the_folder(self):
        for name in ("report-today.md", "notes.txt", "helper.py", "scripts2/x.py", "knowledge/tmp_x.md", "search-and-apply/aurora-textil/page.html", "state/x.log"):
            self.stops(self.hook, *self.file(name))
        for name in ("search-and-apply/aurora-textil/career.md", "knowledge/company-aurora-textil.md", "interviews/aurora-textil/payroll-specialist/notes.md", "state/learnings.md"):
            self.passes(self.hook, *self.file(name))
        self.passes(self.hook, "Write", {"file_path": str(self._base / "somewhere-else.py"), "content": "x"})

    def test_deleting(self):
        self.write("interviews/x/y.md", "x")
        for command in ("rm -rf cvs", f"rm -rf {PACK}", "rm -r state", "rm -rf interviews", "rm -rf state/*"):
            self.asks(self.hook, "Bash", {"command": command}, says="deletes")
        self.asks(self.hook, "PowerShell", {"command": "Remove-Item -Recurse -Force ./cvs"}, says="deletes")
        self.passes(self.hook, "Bash", {"command": "rm -rf state/tmp/x state/tmp/*"})

    def test_git(self):
        for command in ("git clean -fdx", "git clean -xdf .", "git add -f master-cv", "git add --force cvs", "cd . && git clean -fX"):
            self.stops(self.hook, "Bash", {"command": command})
            self.stops(self.hook, "PowerShell", {"command": command.replace(" && ", "; ")})
        for command in ("git status --short", "git pull --no-rebase --no-edit", "git -c user.name=me -c user.email=me@localhost commit -a -m \"My changes\"", "git add search-and-apply/sources.md"):
            self.passes(self.hook, "Bash", {"command": command})


class Facts(Hooks):
    """facts_guard.py: only what the person can stand behind gets into a file for an employer (Rules 1, 91, 98)."""
    hook = "facts_guard"

    def file(self, name, content):
        return "Write", {"file_path": str(self.path(name)), "content": content}

    def test_skills_of_a_cv(self):
        name, skills = f"{PACK}/cv.tex", "month-end closing, bank reconciliation"
        text = self.read(name)
        self.assertIn(skills, text)
        self.passes(self.hook, *self.file(name, text))
        self.stops(self.hook, *self.file(name, text.replace(skills, skills + ", Kubernetes")), says="Kubernetes")
        self.stops(self.hook, "Edit", {"file_path": str(self.path(name)), "old_string": "Mepco, Excel", "new_string": "Mepco, Netvisor, Excel"}, says="Netvisor")

    def test_never_claimed_terms(self):
        letter, answers = f"{PACK}/cover_letter.tex", f"{PACK}/form-answers.md"
        text = self.read(letter)
        self.stops(self.hook, *self.file(letter, text.replace("I work with lists", "I have used SAP for years. I work with lists")), says="SAP")
        self.stops(self.hook, *self.file("state/connections-drafts/kaisa.txt", "I know SAP well."), says="SAP")
        table = "| Question | Answer |\n|---|---|\n| Do you have experience with SAP? | {} |\n"
        self.passes(self.hook, *self.file(answers, table.format("No")))
        self.stops(self.hook, *self.file(answers, table.format("Yes, five years")), says="SAP")
        for name in ("jd.md", "meta-data.md", "posting.md", "ats-terms.txt"):   # notes may name what is missing
            self.passes(self.hook, *self.file(f"{PACK}/{name}", "SAP is asked for."))


class Questions(Hooks):
    """no_questions_guard.py: a scheduled run asks nothing (Rule 148)."""

    def test_only_a_scheduled_run_is_silent(self):
        ask = ("no_questions_guard", "AskUserQuestion", {"questions": []})
        self.passes(*ask)
        self.start_scheduled_run()
        self.stops(*ask, says="Rule 148")
        self.start_scheduled_run(hours=-1)   # it broke off and its time is over
        self.passes(*ask)
        self.write("state/run.json", {"kind": "interactive", "started_at": datetime.now(timezone.utc).isoformat()})
        self.passes(*ask)
        self.stops(*ask, env={"WAYSEEKER_SCHEDULED": "1"})


class Start(Hooks):
    """session_start.py: how Python is started here, where the setup stands, what waits. No employer and no person."""

    def start(self, **env) -> str:
        done = self.call("session_start", "", {}, event="SessionStart", source="startup", env=env)
        self.assertEqual(done.returncode, 0, done.err)
        return done.out

    def test_what_it_says(self):
        said = self.start()
        self.assertIn("Setup: not finished, step 1 of 11", said)
        self.finish_setup()
        self.write("state/needs-user-review.md", "# Waiting\n\n## 2030-01-04: Aurora Têxtil\n- You: call Kaisa\n\n## 2030-01-03: x\nDone: 2030-01-04\n")
        self.write("state/review-packets/2030-01-04.md", "# Packet")
        said = self.start()
        self.assertNotIn("Setup:", said)
        self.assertIn("1 open in state/needs-user-review.md", said)
        self.assertIn("state/review-packets/2030-01-04.md", said)
        self.assertNotIn("Aurora", said)
        self.start_scheduled_run()
        self.assertIn("ask nothing, approve nothing", self.start())

    def test_answers_of_an_interrupted_talk_are_found_again(self):
        self.assertNotIn("setup-answers", self.start())
        self.write("state/tmp/setup-answers.md", "First name: Inês")
        said = self.start()
        self.assertIn("state/tmp/setup-answers.md", said)
        self.assertNotIn("Inês", said)

    def test_python_is_put_on_the_path_of_bash(self):
        self.write("state/setup.json", {"python": sys.executable, "steps": {}})
        target = self.path("state/tmp/env.sh")
        self.start(CLAUDE_ENV_FILE=str(target), PATH=str(self.path("state/tmp")))
        line = target.read_bytes().decode("utf-8")
        self.assertTrue(line.startswith("export PATH="), line)
        self.assertNotIn("\r", line)
        if os.name != "nt":
            name = Path(sys.executable).name
            found = subprocess.run(["sh", "-c", f'. "$1"; command -v {name}', "sh", str(target)], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
            self.assertEqual(Path(found.stdout.strip()).parent, Path(sys.executable).parent)

    def test_a_python_that_is_gone(self):
        self.write("state/setup.json", {"python": str(self.path("gone/python")), "steps": {}})
        self.assertIn("is gone", self.start())


class Paths(unittest.TestCase):
    """The spellings of a path and of a command, those of Windows too, tested on every system."""

    def test_paths_of_windows(self):
        root = "C:\\Users\\Inês\\way seeker"
        for raw in ("C:\\Users\\Inês\\way seeker\\cvs\\a\\b\\cv.pdf", "c:/users/inês/Way Seeker/cvs/a/b/cv.pdf", "/c/Users/Inês/way seeker/cvs/a/b/cv.pdf",
                    "/cygdrive/c/Users/Inês/way seeker/cvs/a/b/cv.pdf", "\\\\?\\C:\\Users\\Inês\\way seeker\\cvs\\a\\b\\cv.pdf", "cvs\\a\\b\\cv.pdf", "./cvs/a/x/../b/cv.pdf",
                    "file:///C:/Users/In%C3%AAs/way%20seeker/cvs/a/b/cv.pdf", '"cvs/a/b/cv.pdf"'):
            self.assertEqual(h.inside(raw, root, root, windows=True), "cvs/a/b/cv.pdf", raw)
        for raw in ("C:\\Users\\Inês\\way seeker 2\\cv.pdf", "D:\\cvs\\a\\b\\cv.pdf", "..\\cv.pdf", "/d/x.pdf", ""):
            self.assertIsNone(h.inside(raw, root, root, windows=True), raw)
        self.assertEqual(h.inside(root + "\\", root, root, windows=True), ".")

    def test_files_a_command_changes(self):
        def files(command, powershell=False):
            return [(how, path) for how, path, _ in h.touched(command, powershell)]
        self.assertEqual(files("echo 'a > b' > \"my file.txt\" 2>&1"), [("write", "my file.txt")])
        self.assertEqual(files("cp a.md b.md && mv c.md d/"), [("copy", "b.md"), ("copy", "d/"), ("delete", "c.md")])
        self.assertEqual(files("grep -n x < in.txt | tee out.txt"), [("write", "out.txt")])
        self.assertEqual(files("Copy-Item a.md -Destination 'C:\\x y\\b.md'", True), [("copy", "C:\\x y\\b.md")])
        self.assertEqual(files("Set-Content -Path C:\\way\\state\\queue.json -Value 1", True), [("write", "C:\\way\\state\\queue.json")])
        self.assertEqual(files("cat > a.txt <<'EOF'\nrm -rf b\nEOF"), [("write", "a.txt")])
        self.assertEqual(files("python scripts/lib/tracker.py add --json-file state/tmp/row.json"), [])


class Settings(Folder):
    """scripts/setup/enable_hooks.py: the hooks get into the settings of this computer, whole and only once."""

    def setUp(self):
        super().setUp()
        shutil.copytree(HOOKS, self.path(".claude/hooks"), ignore=shutil.ignore_patterns("__pycache__"))

    def test_switching_on(self):
        self.refused("setup/enable_hooks.py", "--check", says="not switched on")
        own = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "my-own-check"}]}]}, "permissions": {"allow": ["Bash(ls)"]}}
        self.write(".claude/settings.local.json", own)
        self.ok("setup/enable_hooks.py", says="switched on")
        first = self.data(".claude/settings.local.json")
        self.assertEqual(first["permissions"], own["permissions"])
        self.assertEqual(first["hooks"]["PreToolUse"][0], own["hooks"]["PreToolUse"][0])
        self.ok("setup/enable_hooks.py", says="already switched on")
        self.assertEqual(self.data(".claude/settings.local.json"), first)
        self.ok("setup/enable_hooks.py", "--check")
        commands = {x["command"] for groups in first["hooks"].values() for g in groups for x in g["hooks"]}
        self.assertEqual(commands, {"my-own-check", sys.executable})
        self.assertEqual(self.data("state/setup.json")["python"], sys.executable)
        self.edit(".claude/settings.local.json", lambda d: d["hooks"].pop("SessionStart"))
        self.refused("setup/enable_hooks.py", "--check", says="not those of this version")

    def test_every_hook_is_wired_and_explained(self):
        wired = {script[0] for _, script, *_ in enable_hooks.HOOKS}
        self.assertEqual(wired, {p.name for p in HOOKS.glob("*.py")} - {"hooklib.py"})
        text = (REPO / ".claude" / "HOOKS.md").read_text(encoding="utf-8")
        self.assertEqual([name for name in sorted(wired) if f"`{name}`" not in text], [])
        shared = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("hooks", shared)   # they hold a path of one computer

    def test_the_gates_stop_when_they_cannot_run(self):
        self.assertEqual({script[0][:-3] for event, script, _, _, failure in enable_hooks.HOOKS if event == "PreToolUse" and failure == "block"}, set(CLOSED))

    def test_the_hooks_run_for_the_right_tools(self):
        """The patterns are those of JavaScript; these simple ones mean the same in Python."""
        def runs(tool):
            return {script[0][:-3] for event, script, matcher, *_ in enable_hooks.HOOKS
                    if event == "PreToolUse" and (re.search(matcher, tool) if re.search(r"[^\w|]", matcher) else tool in matcher.split("|"))}
        self.assertEqual(runs("Bash"), {"pre_apply_review_gate", "pre_send_guard", "pre_write_guard"})
        self.assertEqual(runs("PowerShell"), runs("Bash"))
        self.assertEqual(runs("Write"), {"pre_write_guard", "facts_guard"})
        self.assertEqual(runs("AskUserQuestion"), {"no_questions_guard"})
        self.assertEqual(runs("Read"), set())
        for name in (CHROME + "file_upload", CHROME + "upload_image", CHROME + "browser_batch", CHROME + "javascript_tool", PLAYWRIGHT + "browser_file_upload",
                     PLAYWRIGHT + "browser_run_code_unsafe", PLAYWRIGHT + "browser_drop", BUILTIN + "computer", BUILTIN + "file_upload", CHROME + "computer"):
            self.assertLessEqual({"pre_apply_review_gate", "pre_linkedin_send"}, runs(name), name)
        for name in ("send_message", "reply", "forward", "create_draft", "update_draft", "send_draft", "respond_to_event", "create_event"):
            self.assertIn("pre_send_guard", runs(MAIL + name), name)
        self.assertNotIn("pre_send_guard", runs(MAIL + "search_threads"))


if __name__ == "__main__":
    unittest.main()
