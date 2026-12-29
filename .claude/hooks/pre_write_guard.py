#!/usr/bin/env python3
"""Guard for the files (Rules 1, 82, 88, 90, 98, 133, 141, 144, 150): what counts is changed only in the way that keeps it right.

Runs before Write and Edit and before shell commands that change files. It protects:
  the master CV            only profile_gaps.py promote --apply adds to it, or the setup while its step 7 is open; a
                           correction of a line is shown to the person, who allows it or not
  cv.tex, cover_letter.tex only after step 7 of the setup and the pack gate (GATE STATUS: PASSED in the company's checkpoint.md)
  state/*.json, packets    only through the scripts; the person's ticks and approvals are never written by an agent
  the never-claim list     lines are added freely, removed only when the person agrees
  the person's documents   what lies in reference-docs/ is read; a change or a deletion needs the person's yes
  rules, hooks, scripts    the person sees and allows each change; never in a scheduled run
  LinkedIn mode            the person confirms a change towards draft or live
  order                    no stray, temporary or script files outside state/tmp/, no git command that deletes personal files

Files outside this folder are not its business. When this hook breaks it says so and lets the action happen; the
validators and the two gates still check everything before something leaves the computer.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as h  # noqa: E402

MASTER = "master-cv/master-cv-v1.md"
NEVER = "knowledge/never-claim.txt"
TOP_FILES = {"readme.md", "start-here.md", "setup.md", "claude.md", "claude.local.md", "agents.md", "rulebook.md", "license",
             "profile-updates.md", ".gitignore", ".gitattributes"}
SYSTEM = re.compile(r"^(?:\.claude/|\.github/|scripts/|tests/|templates/|example/|(?:rulebook|claude|agents)\.md$|\.git(?:ignore|attributes)$)", re.I)
STRAY = re.compile(r"^(?:tmp[_.-].*|temp[_.-].*|scratch.*|audit-.*\.md|report-.*\.md|session-.*\.md|.*\.(?:tmp|temp|bak|orig|old|swp|log)|.*~)$", re.I)
CODE = (".py", ".sh", ".ps1", ".bat", ".cmd", ".js", ".mjs", ".cjs", ".ts", ".vbs", ".rb", ".pl", ".applescript")
PERSONAL = {"cvs", "state", "master-cv", "reference-docs", "interviews", "search-and-apply", "knowledge", "templates", "example", "scripts", ".claude", ".git", "."}
GATE = re.compile(r"GATE STATUS\W{0,6}([A-Za-z]+)", re.I)
MODES = ("off", "draft", "live")


def gate_open(folder: str) -> str:
    """"" when the pack gate allows writing the CV and the letter, else what is missing."""
    company = folder.split("/")[1]
    checkpoint = f"search-and-apply/{company}/checkpoint.md"
    found = GATE.findall(h.current_text(h.ROOT / checkpoint))
    if not found or found[-1].upper() != "PASSED":
        return f"{checkpoint} does not say GATE STATUS: PASSED"
    missing = [n for n in ("posting.md", "jd.md", "meta-data.md") if not (h.ROOT / folder / n).is_file()]
    return f"{folder} has no {' and no '.join(missing)} yet" if missing else ""


def linkedin_mode(text: str):
    try:
        li = json.loads(text).get("linkedin")
        mode = str(li.get("mode", "off")).lower()
    except (ValueError, AttributeError):
        return None
    return mode if mode in MODES else None


def judge(rel: str, how: str, new_text, agent: str, tool: str = "") -> None:
    """Judge one change. how: file (Write or Edit), write, copy, delete, edit, code. new_text: the text after the change, or None.
    agent: the kind of agent that makes it, "" for the conversation itself."""
    rel = re.sub(r"(?:^|/)\*(?:\.\*)?$", "", rel.rstrip("/")) or "."  # state/* means the folder state
    low = rel.casefold()
    path, name, ext = h.ROOT / rel, low.rsplit("/", 1)[-1], os.path.splitext(low)[1]
    exists = path.exists()
    if how in ("edit", "code") and not exists:
        return  # a word of a command that is not one of our files

    if low == "state/tmp" or low.startswith("state/tmp/"):
        return
    if how == "delete":
        if low == MASTER or (low.startswith("state/") and ext in (".json", ".jsonl")):
            h.block(f"{rel} is never deleted (Rules 133, 144).")
        if (low in PERSONAL or low.split("/")[0] in ("interviews", "master-cv") or re.fullmatch(r"cvs/[^/]+(?:/[^/]+)?|search-and-apply/[^/]+", low)) and path.is_dir():
            h.ask(f"This deletes the folder {rel} with everything in it, for good. The pipeline itself never deletes; old material goes to state/archive/ (Rule 144).")
        if low in ("profile-updates.md", NEVER, "search-and-apply/profile.json", "search-and-apply/config.md"):
            h.ask(f"This deletes {rel}, a file of the person that the pipeline needs.")
        if low.startswith("reference-docs/") and exists:
            h.ask(f"This deletes {rel}, one of your own documents, or moves it away.")
        return

    if low == MASTER:
        if not h.setup_step_done(7):
            return
        if how == "file" and tool == "Edit" and not agent and new_text.strip():
            h.ask("This corrects a line of your master CV, the record that every application is built from. Allow it only if the new line is true word for word (Rule 150).")
        h.block("the master CV is the person's record (Rules 150, 152.8). A new fact goes to profile-updates.md; the person confirms the exact line, then: "
                "python scripts/validation/profile_gaps.py promote --apply. A mistake in a line is corrected with the Edit tool in the live conversation.")

    pack = h.pack_of(low)
    if pack:
        if ext in CODE:
            h.block("no scripts in cvs/ (Rule 144); a temporary helper goes to state/tmp/.")
        if pack[1] in ("cv.tex", "cover_letter.tex"):
            if not h.setup_step_done(7):
                h.block("the master CV is not confirmed yet (step 7 of the setup), so no CV and no letter can be built from it. Go on with the setup (SETUP.md); "
                        "meanwhile the advert may be saved and judged.")
            missing = gate_open(pack[0])
            if missing:
                h.block(f"the pack gate is not open: {missing} (Rule 88). First read what the rule names, write the evidence map, then the gate line, then {pack[1]}.")
        if how in ("write", "edit", "code") and ext in (".tex", ".md", ".txt"):
            h.block(f"write {pack[1]} with the Write or Edit tool, not from the shell, so that the fact check sees the text (Rule 1).")

    if low.startswith("state/"):
        if low.startswith("state/application-reviews/") and ext == ".json":
            if "reviewer" not in agent.casefold() or how != "file":
                h.block("the review of a pack is written by the application-reviewer agent and by the scripts, nobody else (Rule 155).")
            before, after = (json_or_none(t) for t in (h.current_text(path), new_text or ""))
            if after is None:
                h.block("this review would not be valid JSON afterwards; write the whole object.")
            if after.get("status") == "approved" and (before or {}).get("status") != "approved" or after.get("approval") != (before or {}).get("approval"):
                h.block("the approval is the person's and is entered only with application_gate.py (Rule 155). Write the scores and the verdict, nothing else.")
            return
        if ext in (".json", ".jsonl"):
            h.block(f"{rel} changes only through its script (Rule 133): day_queue.py, tracker.py, connections.py, profile_gaps.py, outreach_gate.py, "
                    "scripts/setup/progress.py. The data go into a file in state/tmp/ and then to --json-file.")
        if low.startswith("state/review-packets/"):
            h.block("the packet is written by review_packet.py build and ticked by the person (Rule 161). What they say in the conversation is entered with "
                    "the scripts: application_gate.py --approve-from-chat, outreach_gate.py approve, profile_gaps.py promote.")

    if low == NEVER and exists and h.setup_step_done(8):
        old, new = ({line.strip().casefold() for line in t.splitlines() if line.strip() and not line.lstrip().startswith("#")}
                    for t in (h.current_text(path), new_text or ""))
        if old - new or new_text is None:
            h.ask("This takes something off the list of things that may never be claimed (Rule 98). Allow it only if it is true for you now.")

    if low.startswith("reference-docs/") and path.is_file():
        h.ask(f"This changes {rel}, one of your own documents. They are only read here; allow it only if you asked for the change.")

    if low == "search-and-apply/profile.json" and new_text is not None:
        before, after = linkedin_mode(h.current_text(path)) or "off", linkedin_mode(new_text)
        if after and MODES.index(after) > MODES.index(before):
            h.ask(f"This switches the help on LinkedIn from {before} to {after} (Rule 166). LinkedIn does not allow automated use and can restrict the "
                  "account. Only you decide this.")

    if low == ".claude/settings.local.json":
        h.ask("This changes the file that switches the safety checks on and holds your permissions. Allow it only if you asked for it. "
              "(Claude: the checks are renewed with python scripts/setup/enable_hooks.py.)")
    if SYSTEM.match(low):
        h.ask(f"This changes {rel}, a part of the pipeline itself (its rules, checks or programs). Allow it only if you asked for it.")

    if not exists and how != "edit":
        if ext in CODE:
            h.block(f"no new scripts in the folder (Rules 141, 144): {rel}. A small temporary helper may stand in state/tmp/.")
        if "/" not in low and name not in TOP_FILES and ext:
            h.block(f"{rel} has no place at the top of the folder (Rule 144). Temporary things go to state/tmp/, everything else into the folder it belongs to.")
        if STRAY.match(name) and not low.startswith(("state/day-runs/", "state/archive/")):
            h.block(f"{rel} looks like a temporary file (Rule 144). Its place is state/tmp/.")
        if re.fullmatch(r"search-and-apply/[^/]+/.+", low) and ext != ".md":
            h.block(f"a company folder holds only .md notes (Rule 90): {rel}. Raw pages go to state/tmp/.")


def json_or_none(text: str):
    try:
        value = json.loads(text) if text.strip() else {}
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def git(seg: dict) -> None:
    """The two git commands that endanger personal files, which git ignores on purpose."""
    ws = [w for w in seg["words"]]
    if not ws or re.split(r"[/\\]", ws[0])[-1].lower() not in ("git", "git.exe"):
        return
    rest = ws[1:]
    if "clean" in rest and any(re.fullmatch(r"-[a-zA-Z]*[xX][a-zA-Z]*", w) for w in rest):
        h.block("git clean with x deletes every file that git ignores, and that is all of the person's data: CVs, tracker, settings. Never use it here.")
    if "add" in rest and any(w in ("-f", "--force") for w in rest):
        h.block("personal files stay out of git on purpose (.gitignore). For a backup of them see README.md, 'Back up'.")


def main(data: dict) -> None:
    tool, inp = h.tool_of(data)
    cwd = data.get("cwd") or str(h.ROOT)
    agent = str(data.get("agent_type") or ("an agent" if data.get("agent_id") else ""))
    if tool in h.SHELLS:
        command, power = str(inp.get("command") or ""), tool == "PowerShell"
        for seg in h.segments(h.without_heredocs(command)[0] if not power else command, power):
            git(seg)
        for how, raw, base in h.touched(command, power):
            rel = h.inside(raw, h.absolute(base, cwd) if base else cwd)
            if rel is not None:
                judge(rel, how, None, agent)
        return
    raw = inp.get("file_path") or inp.get("notebook_path")
    rel = h.inside(raw, cwd) if raw else None
    if rel is None:
        return
    judge(rel, "file", h.text_after(tool, inp, h.current_text(h.ROOT / rel)), agent, tool)


if __name__ == "__main__":
    h.run_hook(main, closed=False)
