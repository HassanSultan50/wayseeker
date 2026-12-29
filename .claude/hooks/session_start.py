#!/usr/bin/env python3
"""At the start of every session: how Python is started here, where the setup stands, and what waits for the person.

Claude gets the text as background. It holds numbers and file names, no employer, no person and no message. For Bash the hook also puts the
Python of the setup first on the path of this session (the file named by CLAUDE_ENV_FILE), so that `python scripts/...`
works although nothing on the computer was changed for it. PowerShell cannot be told that way: there the installer has
set the path of the account, and where that is not enough Claude uses the full path.
"""
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts" / "setup"))
import hooklib as h  # noqa: E402

LAST = 11


def same_place(a, b) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)) or os.path.samefile(a, b)
    except OSError:
        return False


def for_bash(folder: Path) -> str:
    """A folder as Bash writes it; Git Bash on Windows says /c/Users/... for C:\\Users\\..."""
    s = str(folder).replace("\\", "/")
    m = re.match(r"([A-Za-z]):/", s)
    return f"/{m.group(1).lower()}/{s[3:]}" if m else s


def python_line() -> str:
    """Make `python` mean the interpreter of the setup, and say what to do where that is not possible."""
    recorded = str(h.read_json(h.ROOT / "state" / "setup.json", {}).get("python") or sys.executable)
    if not os.path.isfile(recorded):
        return f"Python: the interpreter of the setup is gone ({recorded}). Run the installer of this system again (SETUP.md, step 2), before anything else."
    found = shutil.which("python")
    if found and same_place(Path(found).parent, Path(recorded).parent):
        return ""
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if env_file:
        try:
            with open(env_file, "a", encoding="utf-8", newline="\n") as f:
                f.write(f"export PATH={shlex.quote(for_bash(Path(recorded).parent))}:\"$PATH\"\n")
        except OSError:
            env_file = None
    if h.WINDOWS:
        return (f"Python: in PowerShell write & \"{recorded}\" where the texts say python; `python` alone means nothing or another one there. "
                "Right after an installation it helps to close the Claude app completely and to open it again.")
    return "" if env_file else f"Python: write \"{recorded}\" where the texts say python."


def setup_line() -> str:
    """The first step of the setup that is still open, or nothing."""
    try:
        from progress import STEPS
        titles = {n: title for n, title, *_ in STEPS}
    except Exception:  # noqa: BLE001  the titles are a courtesy
        titles = {}
    step = next((n for n in range(1, LAST + 1) if not h.setup_step_done(n)), None)
    if step is None:
        return ""
    title = f" ({titles[step]})" if step in titles else ""
    if step > 9:
        return f"Setup: everything needed is done; step {step} of {LAST}{title} is still open. Offer it when it fits (skill setup)."
    return (f"Setup: not finished, step {step} of {LAST}{title} is next. Whatever the person asks for about jobs, go on with the skill setup first; "
            "it knows where it stopped. No search and no application before step 9 is done.")


def talk_line() -> str:
    """Answers of a setup talk that could not be written into the person's files."""
    if not (h.ROOT / "state" / "tmp" / "setup-answers.md").is_file():
        return ""
    return ("Answers of an earlier talk stand in state/tmp/setup-answers.md: read them before you ask the person anything, write them into the "
            "person's files (SETUP.md, step 6), and then move that note to state/archive/.")


def open_entries(text: str) -> int:
    """Entries of state/needs-user-review.md: a heading with a date, without a line "Done:"."""
    parts = re.split(r"(?m)^## +(?=\d{4}-\d{2}-\d{2})", text)[1:]
    return sum(1 for p in parts if not re.search(r"(?mi)^\W*done\W*:", p))


def waiting_line() -> str:
    """How much waits for the person."""
    found = []
    n = open_entries(h.current_text(h.ROOT / "state" / "needs-user-review.md"))
    if n:
        found.append(f"{n} open in state/needs-user-review.md")
    n = len(re.findall(r"(?m)^\s*[-*] \[ \]", h.current_text(h.ROOT / "profile-updates.md")))
    if n:
        found.append(f"{n} open questions in profile-updates.md")
    packets = sorted(p.name for p in (h.ROOT / "state" / "review-packets").glob("????-??-??.md"))
    if packets:
        found.append(f"the newest review packet is state/review-packets/{packets[-1]}")
    return "Waiting for the person: " + "; ".join(found) + "." if found else ""


def main(data: dict) -> None:
    lines = [python_line(), setup_line(), talk_line(), waiting_line()]
    if h.scheduled():
        lines.append("A scheduled run is open: ask nothing, approve nothing, submit and send nothing (Rules 148, 155, 158). If the person is here, close it "
                     "first: python scripts/lib/day_queue.py run end")
    lines = [line for line in lines if line]
    if lines:
        print("Wayseeker, state of this folder:\n" + "\n".join(f"- {line}" for line in lines))


if __name__ == "__main__":
    h.run_hook(main, closed=False)
