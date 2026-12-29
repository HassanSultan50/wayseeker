"""Where everything lives, and the few helpers every script needs.

ROOT is the Wayseeker folder. WAYSEEKER_ROOT points the scripts at another folder: the
self-test and the tests use it to work on a temporary copy, never on the person's own data.
"""
from __future__ import annotations

import codecs
import json
import os
import re
import shlex
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
ROOT = Path(os.environ.get("WAYSEEKER_ROOT") or CODE).expanduser().resolve()

STATE = ROOT / "state"
TMP = STATE / "tmp"
QUEUE = STATE / "queue.json"
WATERMARKS = STATE / "discovery-watermark.json"
RUN = STATE / "run.json"
SETUP = STATE / "setup.json"
APPLICATIONS = STATE / "applications.json"
CONNECTIONS = STATE / "connections.json"
BUILDS = STATE / "builds.json"
GAP_LEDGER = STATE / "profile-gap-ledger.json"
GATE_LOG = STATE / "gate-overrides.jsonl"
NEEDS_REVIEW = STATE / "needs-user-review.md"
APPLICATION_REVIEWS = STATE / "application-reviews"
OUTREACH_REVIEWS = STATE / "outreach-reviews"
PACKETS = STATE / "review-packets"
DRAFTS = STATE / "connections-drafts"

SEARCH = ROOT / "search-and-apply"
PROFILE = SEARCH / "profile.json"
CONFIG = SEARCH / "config.md"
SOURCES = SEARCH / "sources.md"
MASTER_CV = ROOT / "master-cv" / "master-cv-v1.md"
NEVER_CLAIM = ROOT / "knowledge" / "never-claim.txt"
PROFILE_UPDATES = ROOT / "profile-updates.md"
DOCUMENTS = ROOT / "reference-docs"   # what the person puts there: old CVs, certificates. It is read, never changed
DOCUMENTS_NOTE = "PUT-YOUR-DOCUMENTS-HERE.txt"   # the one file there that belongs to Wayseeker
CVS = ROOT / "cvs"
INTERVIEWS = ROOT / "interviews"


class PipelineError(RuntimeError):
    """Something the person or Claude has to put right first; the message says what and how."""


def console() -> None:
    """Print any letter on any console: a Windows console may still use an old code page."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def run(main) -> None:
    """Start a script's main(argv): safe output, and a plain message instead of a traceback."""
    console()
    if sys.version_info < (3, 10):   # the old Python that macOS brings along
        print(f"STOPPED: this is Python {sys.version.split()[0]}, and Wayseeker needs 3.10 or newer. "
              "The setup installs one: SETUP.md, step 2", file=sys.stderr)
        sys.exit(2)
    try:
        code = main(sys.argv[1:])
    except PipelineError as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        code = 2
    except OSError as e:
        print(f"STOPPED: the computer refused a file operation: {e}", file=sys.stderr)
        code = 2
    except KeyboardInterrupt:
        print("stopped by the keyboard; nothing more was done", file=sys.stderr)
        code = 130
    sys.exit(code)


def rel(path) -> str:
    """The path as the texts write it: from the root, with forward slashes."""
    p = Path(path)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except (ValueError, OSError):
        return p.as_posix()


def locate(arg) -> Path:
    """The file or folder a person or an agent typed: absolute, from the root or from here, with / or \\."""
    raw = str(arg).strip().strip('"')
    for text in dict.fromkeys((raw, raw.replace("\\", "/"))):
        p = Path(text).expanduser()
        for candidate in ((p,) if p.is_absolute() else (ROOT / p, Path.cwd() / p)):
            if candidate.exists():
                return candidate.resolve()
    p = Path(raw.replace("\\", "/")).expanduser()
    return p if p.is_absolute() else ROOT / p


def decode(data: bytes) -> str:
    """Text from bytes: UTF-8 with or without a mark, UTF-16 (Windows PowerShell writes it), or the old
    Windows code page; line ends become \\n."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def read_text(path) -> str:
    """The text of a file a person may have edited in any Windows editor."""
    return decode(Path(path).read_bytes())


def json_argument(text, file):
    """The object behind --json '<...>' or --json-file <path>. A file inside state/tmp/ is deleted once it was read."""
    if file:
        p = locate(file)
        if not p.is_file():
            raise PipelineError(f"--json-file: {file} does not exist; write the JSON there first (state/tmp/ is the place)")
        text, name = read_text(p), rel(p)
    elif text:
        p, name = None, "--json"
    else:
        raise PipelineError("give the data with --json-file <path> (a file in state/tmp/) or --json '<...>'")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as e:
        hint = "" if p else "; quotes get lost in some shells, --json-file <path> is the safe way"
        raise PipelineError(f"{name} is not valid JSON ({e}){hint}") from e
    if not isinstance(value, dict):
        raise PipelineError(f"{name} must be one JSON object {{...}}")
    if p and TMP.resolve() in p.parents:
        try:
            p.unlink()
        except OSError:
            pass
    return value


def typed(script: str, *rest: str) -> str:
    """The line that a person types in a terminal of their own, opened in this folder. There the word python may mean nothing, or an old one."""
    program = sys.executable or "python"
    for here in (str(ROOT), str(CODE)):
        if program.startswith(here + os.sep):
            program = program[len(here) + 1:]
    if re.search(r"[^\w./\\:~-]", program):   # PowerShell needs a sign before a name in quotes
        program = f'& "{program}"' if os.name == "nt" else shlex.quote(program)
    return " ".join((program, script, *rest))


def stdin_text() -> str:
    """Everything on standard input, read as UTF-8 whatever the console thinks."""
    buffer = getattr(sys.stdin, "buffer", None)
    return decode(buffer.read()) if buffer else sys.stdin.read()
