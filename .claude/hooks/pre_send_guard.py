#!/usr/bin/env python3
"""Gate for mail and messages (Rules 42, 142, 77, 81): everything is a draft, the person presses Send.

Stops the send, reply and forward tools of any connector, calendar invitations to other people and answers to
invitations, mail programs started from a shell, and clicks on Send in a webmail page. A draft passes; a draft that
carries a file is shown to the person first, because a CV goes only to somebody who asked for it. Messages between
Claude's own sessions are not mail and pass. Fails closed.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as h  # noqa: E402

VERBS = {"send", "sends", "reply", "replyall", "respond", "forward", "sendmail", "sendmessage", "sendemail", "senddraft"}
OWN = re.compile(r"^mcp__(?:ccd_|scheduled-tasks|terminal|claude-code)", re.I)
MAIL_PROGRAM = re.compile(
    r"smtplib|\bsmtps?://|Send-MailMessage|Send-MgUserMail|"
    r"Outlook\.Application|tell application \"(?:Mail|Microsoft Outlook|Messages)\"|gmail\.googleapis\.com|/messages/send\b|"
    r"api\.(?:sendgrid|mailgun|postmarkapp|resend|mailjet|brevo)\.|graph\.microsoft\.com/\S*sendMail|System\.Net\.Mail", re.I)
MAIL_VERBS = {"sendmail", "mail", "mailx", "mutt", "neomutt", "msmtp", "swaks", "s-nail", "ssmtp", "blat", "send-mailmessage"}
WEBMAIL = re.compile(r"^(?:mail\.google\.com|outlook\.(?:live|office|office365)\.com|outlook\.cloud\.microsoft|(?:[\w-]+\.)?mail\.yahoo\.com|mail\.proton\.me|"
                     r"app\.fastmail\.com|mail\.zoho\.\w+|(?:www\.)?gmx\.\w+|web\.de|(?:www\.)?icloud\.com/mail|web\.whatsapp\.com|web\.telegram\.org|"
                     r"teams\.(?:live|microsoft)\.com|app\.slack\.com)")
SEND_CLICK = re.compile(r"\b(?:sends?|sending|repl(?:y|ies) all and send)\b", re.I)
SEND_KEY = re.compile(r"(?:ctrl|control|cmd|meta|command)\+(?:enter|return)", re.I)
HOW = ("Write the text as a draft instead: with the Gmail connector as a Gmail draft, otherwise as a file in state/connections-drafts/. "
       "The person reads it and presses Send.")


def tokens(name: str) -> set:
    parts = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    return set(re.split(r"[^A-Za-z]+", parts.lower())) | {re.sub(r"[^a-z]", "", name.lower())}


def main(data: dict) -> None:
    tool, inp = h.tool_of(data)

    if tool in h.SHELLS:
        command = str(inp.get("command") or "")
        verbs = {re.split(r"[/\\]", seg["words"][0])[-1].lower() for seg in h.segments(h.without_heredocs(command)[0], tool == "PowerShell") if seg["words"]}
        found = MAIL_PROGRAM.search(command)
        if verbs & MAIL_VERBS or (found and not verbs <= {"grep", "rg", "findstr", "select-string", "sls", "git", "cat", "type", "get-content", "head", "ls"}):
            h.block(f"no mail leaves from a script or a shell (Rule 142). {HOW}")
        return
    if not tool.startswith("mcp__") or OWN.match(tool) or "session_id" in inp:
        return

    name = tool.split("__")[-1]
    said = tokens(name)
    if {"calendar", "event", "events", "invite"} & said or "eventId" in inp:
        if said & {"respond", "rsvp", "accept", "decline"}:
            h.block("an answer to an invitation is a message in the person's name (Rule 42). Tell the person, who answers it.")
        if said & {"create", "update", "insert", "add", "patch", "quick"} and any(inp.get(k) for k in ("attendees", "attendeeEmails", "guests")):
            h.block("an event with guests sends them an invitation (Rules 42, 142). Make the event without guests; the person invites them.")
        return
    if said & VERBS:
        h.block(f"this tool sends in the person's name, and only the person does that (Rules 42, 142). {HOW}")
    if "draft" in said and inp.get("attachments"):
        h.ask("This draft carries a file. A CV or letter goes by mail only to somebody who asked for it, or when the advert names an address for "
              "applications (Rules 77, 81). Allow it only then.")

    steps = h.browser_steps(tool, inp)
    if any(s["kind"] in ("click", "key", "script") for s in steps):
        ctx = h.browser_context()
        for step in steps:
            h.follow(step, ctx)
            if WEBMAIL.match(h.page_of(step, ctx)) and (
                    (step["kind"] == "click" and SEND_CLICK.search(step["says"])) or (step["kind"] == "key" and SEND_KEY.search(step["key"]))):
                h.block(f"Send is the person's click (Rules 42, 142). {HOW}")


if __name__ == "__main__":
    h.run_hook(main, closed=True)
