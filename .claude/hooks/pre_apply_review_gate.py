#!/usr/bin/env python3
"""Gate before every upload (Rules 155, 120, 121, 159): only the exact files the person approved leave this computer.

Runs before every browser tool that can put a file into a page, and before shell commands that could send one. A file
may go when it lies in a pack (cvs/<company>/<role>/) and scripts/validation/application_gate.py says that the person
approved this pack and that nothing in it changed since. Everything else is stopped, also a file from another place:
what was not looked at with the pack is not sent. In a scheduled run nothing is uploaded and nothing is submitted.

Fails closed: when this check itself breaks, the upload waits.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as h  # noqa: E402

NETWORK = re.compile(r"(?<![\w./\\-])(?:curl|wget|scp|sftp|ftp|rsync|nc|ncat|httpie|invoke-webrequest|iwr|invoke-restmethod|irm|start-bitstransfer)\b"
                     r"|requests\.(?:post|put|patch|request)|httpx\.|aiohttp|urllib\.request|urlopen|fetch\(|axios|UploadFile|HttpClient|WebClient", re.I)
QUOTED = re.compile(r"[\"'`]([^\"'`\n]+)[\"'`]")
SETS_FILES = re.compile(r"setInputFiles|set_input_files|setFiles\s*\(|DOM\.setFileInputFiles", re.I)
BUILDS_FILE = re.compile(r"new\s+(?:File|DataTransfer)\s*\(", re.I)
SUBMITS = re.compile(r"\b(?:submits?|sends?|files?)\b[^.]{0,40}\bapplications?\b|\bsubmit application\b|\bapplication\b[^.]{0,20}\bsubmit", re.I)


def check(raw, cwd) -> None:
    """Stop unless this one file belongs to an approved, unchanged pack."""
    rel = h.inside(raw, cwd)
    pack = h.pack_of(rel)
    name = os.path.basename(str(raw).replace("\\", "/"))
    if not pack:
        h.block(f"{name} is not part of an application pack (Rules 120, 155). Only files in cvs/<company>/<role>/ that the person "
                "approved are uploaded. Does the form need another document? Copy it into the pack, tell the person, and ask for "
                "the approval again; or the person uploads it by hand.")
    folder, file = pack
    if "/" in file:
        h.block(f"{file} lies in a folder inside the pack; the approval covers only the files directly in {folder} (Rule 155).")
    code, said = h.script("scripts/validation/application_gate.py", folder, file, timeout=50)
    if code != 0:
        h.block(f"{said[:400] or 'the pack is not approved'} Do not upload {file} (Rule 155). Correct the pack, validate and review it again, "
                "then the person approves it. After three failed attempts: state/needs-user-review.md.")


def is_document(name: str) -> bool:
    return name.lower().endswith(h.DOCUMENTS) and "://" not in name


def sent_by_shell(command: str, powershell: bool) -> list:
    """The documents that a command with a network program names: curl -F "cv=@cvs/.../cv.pdf", a line of Python, and so on."""
    plain, bodies = h.without_heredocs(command) if not powershell else (command, [])
    names = []
    for seg in h.segments(plain, powershell):
        line = " ".join(seg["words"])
        code = line + "\n" + "\n".join(bodies)
        if NETWORK.search(line if not bodies else code):
            saved = {b for a, b in zip(seg["words"], seg["words"][1:]) if a.lower() in ("-o", "--output", "--output-document", "-outfile", "-destination")}
            names += [w.split("@")[-1].split(";")[0] for w in seg["words"] if w not in saved] + QUOTED.findall(code)
    return list(dict.fromkeys(n.strip() for n in names if is_document(n.strip())))


def sent_by_code(code: str) -> list:
    return list(dict.fromkeys(n for n in QUOTED.findall(code) if is_document(n)))


def main(data: dict) -> None:
    tool, inp = h.tool_of(data)
    cwd = data.get("cwd") or str(h.ROOT)

    if tool in h.SHELLS:
        for name in sent_by_shell(str(inp.get("command") or ""), tool == "PowerShell"):
            if os.path.exists(h.absolute(name, cwd)):
                check(name, cwd)
        return

    for step in h.browser_steps(tool, inp):
        kind = step["kind"]
        if kind == "upload":
            if h.scheduled():
                h.block("a scheduled run uploads nothing and submits nothing (Rules 155, 162). The pack waits for the person in the review packet.")
            if step["nameless"]:
                h.block("this upload does not say which file it sends (Rule 155). Give the full path of the file in the approved pack; "
                        "a screenshot or a file made on the fly is uploaded by the person.")
            for path in step["paths"]:
                check(path, cwd)
        elif kind == "script":
            code = step.get("code", "")
            if SETS_FILES.search(code):
                names = sent_by_code(code)
                if h.scheduled() or not names:
                    h.block("this code puts a file into a form without naming a file of an approved pack (Rule 155). Use the upload tool with the full path.")
                for name in names:
                    check(name, cwd)
            elif BUILDS_FILE.search(code):
                h.block("this code builds a file inside the page (Rule 155). Only the approved PDF of the pack is uploaded, with the upload tool.")
        elif kind == "click" and h.scheduled() and SUBMITS.search(step["says"]):
            h.block("a scheduled run submits nothing (Rules 155, 162). The pack waits for the person in the review packet.")


if __name__ == "__main__":
    h.run_hook(main, closed=True)
