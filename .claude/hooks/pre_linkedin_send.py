#!/usr/bin/env python3
"""Gate for LinkedIn (Rules 166, 158, 42, 46): nothing goes out there that the settings and the person did not allow.

Runs before every browser action, and after it to note which page each tab shows (state/.browser_context.json, addresses
only). On linkedin.com it looks at linkedin.mode in search-and-apply/profile.json:

  off    reading only. No request, no message, no reaction, no withdrawal.
  draft  the same: Claude finds the person and writes the text, the person clicks.
  live   requests and approved openers inside the caps (python scripts/lib/connections.py caps); a text is typed only when
         the person approved exactly this text (python scripts/validation/outreach_gate.py check).

Reactions, comments, posts and following are never part of the pipeline. Forms on LinkedIn job pages belong to the
application gate (Rule 121): there the approved answers may be typed. Fails closed.
"""
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as h  # noqa: E402

READS = re.compile(r"^\s*(?:opens?|shows?|reads?|views?|expands?|collapses?|closes?|dismiss(?:es)?|scrolls?|search(?:es)?|filters?|sorts?|goes|go|"
                   r"switch(?:es)?|selects?|picks?|loads?|focus(?:es)?|unticks?|unchecks?|clears?|copies|copy|next|back|returns?)\b", re.I)
REQUEST = re.compile(r"\b(?:connect|connects|invites?|invitations?|connection request|send(?:s|ing)? (?:the |a )?request|without a note|add(?:s|ing)? a note)\b", re.I)
MESSAGE = re.compile(r"\b(?:send|sends|sending|sent|message|messages|inmail|repl(?:y|ies))\b", re.I)
WITHDRAW = re.compile(r"\bwithdraws?\b", re.I)
PUBLIC = re.compile(r"\b(?:likes?|react(?:s|ion)?|reposts?|endorses?|follows?|subscribes?|celebrates?)\b|\b(?:adds?|posts?|writes?|submits?|publish(?:es)?) "
                    r"(?:a |the |an )?(?:comment|post|reply|update|article)\b|\bcomments on\b", re.I)
ACTS = re.compile(r"\.click\s*\(|dispatchEvent|\.submit\s*\(|requestSubmit|execCommand|KeyboardEvent|MouseEvent|insertText|\.value\s*=(?!=)|"
                  r"innerText\s*=(?!=)|textContent\s*=(?!=)|method\s*:\s*[\"'](?:post|put|patch|delete)|XMLHttpRequest|sendBeacon", re.I)
SENT_KEYS = re.compile(r"(?:^|[\s+])(?:enter|return)\b", re.I)
LONG = 80


def note_pages(data: dict) -> None:
    """After an action: remember the page of each tab as the browser itself reported it."""
    tool, inp = h.tool_of(data)
    ctx = h.browser_context()
    said = "\n".join(h.strings(data.get("tool_response")))[:200_000]
    seen = re.findall(r"tabId\"?[\s:=]+\"?([\w-]+)\"?[^\n{}]{0,600}?\(?(https?://[^\s)\"'\\]+)", said)
    seen += re.findall(r"\"tabId\"\s*:\s*\"?([\w-]+)\"?[^{}]{0,1500}?\"(?:url|origin)\"\s*:\s*\"(https?://[^\"]+)\"", said)
    before = dict(ctx["tabs"], _last=ctx.get("last"))
    for tab, url in seen:
        ctx["tabs"][tab] = h.address(url)
    page = re.findall(r"Page URL:\s*(https?://\S+)", said)
    if page:
        ctx["last"] = h.address(page[-1])
    else:
        for step in h.browser_steps(tool, inp):
            if step.get("tab") in ctx["tabs"]:
                ctx["last"] = ctx["tabs"][step["tab"]]
    if dict(ctx["tabs"], _last=ctx.get("last")) != before:
        ctx["typed"] = ""  # another page: what was typed before does not stand in a box any more
        h.save_browser_context(ctx)


def mode() -> str:
    li = h.read_json(h.ROOT / "search-and-apply" / "profile.json", {}).get("linkedin")
    value = str(li.get("mode") if isinstance(li, dict) else "off").strip().lower()
    return value if value in ("draft", "live") else "off"


def per_day() -> int:
    li = h.read_json(h.ROOT / "search-and-apply" / "profile.json", {}).get("linkedin")
    try:
        return max(0, int((li or {}).get("per_day", 5)))
    except (TypeError, ValueError, AttributeError):
        return 15


def refuse(now: str, what: str):
    h.block(f"LinkedIn help is set to {now} (linkedin.mode in search-and-apply/profile.json), so {what} (Rule 166). "
            + ("Name the person and write the text; the person clicks." if now == "draft"
               else "Leave it. Only the person changes this setting; say that it exists when they ask for such help."))


def approved_answers(text: str) -> bool:
    """Whether a text stands in the form-answers.md of a pack the person approved."""
    flat = " ".join(text.split())
    for review in sorted((h.ROOT / "state" / "application-reviews").glob("*.json")):
        r = h.read_json(review, {})
        folder = h.inside(r.get("job_dir") or "")
        if r.get("status") == "approved" and h.pack_of(f"{folder}/x"):
            answers = h.ROOT / folder / "form-answers.md"
            if flat in " ".join(h.current_text(answers).split()):
                return h.script("scripts/validation/application_gate.py", folder)[0] == 0
    return False


def typed(step: dict, page: str, now: str, ctx: dict) -> None:
    """Judge one text. ctx["typed"] remembers what stands in the box now: "approved", or "other" for a short search word."""
    on_jobs, on_messages = "/jobs" in page, "/messaging" in page
    for text in step["texts"]:
        if not text.strip():
            continue
        long = len(text) >= LONG
        ctx["typed"] = "other"
        if on_jobs:
            if long and not approved_answers(text):
                h.block("this text is not in the form-answers.md of an approved pack (Rules 50, 159). Write it there first, then the person approves again.")
            continue
        if not long and not on_messages:
            continue
        if now != "live":
            refuse(now, "no message is typed there")
        if "\n" in text.strip():
            h.block("a line break typed on LinkedIn sends the message halfway (Rule 158). Type the approved text as one paragraph.")
        code, said = h.script("scripts/validation/outreach_gate.py", "check", "--body-stdin", stdin=text)
        if code != 0:
            h.block("the person has not approved this exact text (Rule 158): python scripts/validation/validate_outreach.py first, then the "
                    "person's approval, then outreach_gate.py approve. " + said[:200])
        ctx["typed"] = "approved"


def clicked(step: dict, page: str, now: str, ctx: dict) -> bool:
    """Judge one click; True when it was a connection request, which is counted."""
    says = step["says"]
    if "/jobs" in page and not REQUEST.search(says) and not re.search(r"\bmessages?\b|\binmail\b", says, re.I):
        return False  # a job page: Easy Apply is judged by the application gate (Rule 121)
    if not says:
        h.ask("Claude wants to click on a LinkedIn page and does not say on what. Allow it only if you can see that nothing is sent. "
              "(Claude: describe the click in action_summary or element.)")
    if WITHDRAW.search(says):
        if now != "live":
            refuse(now, "requests are not withdrawn")
        return False
    request = REQUEST.search(says) and not re.search(r"\b(?:my network|invitation manager|sent invitations|received)\b", says, re.I)
    if READS.match(says) and not re.search(r"\b(?:send|sends|connect|connects)\b", says, re.I):
        return False
    if PUBLIC.search(says):
        h.block("reactions, comments, posts and following are not part of this pipeline (Rules 42, 166). The person does that in their own name.")
    if not request and not MESSAGE.search(says):
        return False
    if now != "live":
        refuse(now, "no request and no message goes out")
    if ctx.get("typed") == "other" or (not request and re.search(r"\bsend", says, re.I) and ctx.get("typed") != "approved"):
        h.block("what stands in the text box was not checked (Rule 158). Type the text the person approved, whole and unchanged, then send it.")
    code, said = h.script("scripts/lib/connections.py", "caps", "--for", "request" if request else "opener")
    if code != 0:
        h.block(f"no more requests or messages now (Rule 166): {said[-200:]} Record it with connections.py defer.")
    if request:
        today, clicks = date.today().isoformat(), ctx.get("clicks")
        count = (clicks.get(today, 0) if isinstance(clicks, dict) else 0) + 1
        if count > per_day() * 2:  # a request can take two clicks: Connect, then Send without a note
            h.block(f"{count} request clicks today are more than the day cap of {per_day()} allows (Rule 166). Record what was sent with connections.py add, then stop.")
        ctx["clicks"] = {today: count}
        return True
    return False


def main(data: dict) -> None:
    if data.get("hook_event_name") == "PostToolUse":
        return note_pages(data)
    tool, inp = h.tool_of(data)
    ctx, changed = h.browser_context(), False
    now = None
    for step in h.browser_steps(tool, inp):
        if h.follow(step, ctx):
            ctx["typed"], changed = "", True
            continue
        page = h.page_of(step, ctx)
        if "linkedin." not in page.split("/")[0]:
            continue
        now = now or mode()
        if step["kind"] == "type":
            typed(step, page, now, ctx)
            changed = True
        elif step["kind"] == "click":
            changed = clicked(step, page, now, ctx) or changed
        elif step["kind"] == "key" and SENT_KEYS.search(step["key"]) and "/messaging" in page:
            if now != "live":
                refuse(now, "no message is sent there")
            if ctx.get("typed") != "approved":
                h.block("Enter sends what stands in the message box, and that was not checked (Rule 158). Type the approved text first.")
        elif step["kind"] == "script" and ACTS.search(step.get("code", "")):
            h.block("a script on LinkedIn may read the page, not click, type or send (Rule 166). Use the click and type tools, so that the gate sees what happens.")
    if changed:
        h.save_browser_context(ctx)


if __name__ == "__main__":
    # The note after an action may fail quietly; the check before it may not.
    h.run_hook(main, closed="--after" not in sys.argv[1:])
