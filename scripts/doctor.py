#!/usr/bin/env python3
"""Is everything there that the pipeline needs? One line per check, and in plain words what to do when something is wrong.

    python scripts/doctor.py            (everything, with two real test PDFs; the first one can take some minutes)
    python scripts/doctor.py --quick    (a few seconds; every run starts with it, and it wants the setup finished)
    python scripts/doctor.py --json     (the same as data)
    python scripts/doctor.py --only latex    (one check: computer, folder, disk, python, git, latex, browser, hooks, setup, settings or privacy)

OK is fine. INFO is good to know. LATER belongs to a step of the setup that is still open. WARN should be looked at. FAIL
has to be repaired. Exit 0 when there is no FAIL, else 1. Nothing on the computer is changed.
"""
import sys

if sys.version_info < (3, 10):
    print("FAIL  Python: this is version %d.%d, and Wayseeker needs 3.10 or newer. Run the installer of this system in scripts/setup/ "
          "(SETUP.md, step 2), then use the Python that it names." % sys.version_info[:2])
    sys.exit(1)

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "lib"), str(HERE / "setup")]
import paths  # noqa: E402
import safe_json  # noqa: E402

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
SCRIPT = "scripts/setup/install_windows.ps1" if WINDOWS else "scripts/setup/install_mac.sh" if MAC else "scripts/setup/install_linux.sh"
AGAIN = f"run the installer again ({SCRIPT}); say: continue the setup"
MB = 1024 * 1024
# Letters of many languages, the signs LaTeX is picky about, and the letter pairs that old fonts melt into one sign.
SAMPLE = "Zoë Müller, Øystein Ångström, Łukasz Šárka Çelik, José Núñez, office file flat affair, 100 % & more"
SAMPLE_TEX = SAMPLE.replace("%", r"\%").replace("&", r"\&")
CLOUD = re.compile(r"[/\\](?:OneDrive[^/\\]*|Dropbox[^/\\]*|Google ?Drive[^/\\]*|My Drive|iCloud ?Drive|Mobile Documents|CloudStorage|Nextcloud|pCloud ?Drive)(?:[/\\]|$)", re.I)
MASTER = "master-cv/master-cv-v1.md"


class Report:
    def __init__(self, quick: bool):
        self.quick, self.rows = quick, []

    def add(self, state: str, name: str, text: str, fix: str = "") -> None:
        self.rows.append({"state": state, "name": name, "text": text, "fix": fix})

    def later(self, name: str, text: str, fix: str) -> None:
        """Something a later step of the setup makes: fine while the setup goes on, not fine when a run starts."""
        self.add("FAIL" if self.quick else "LATER", name, text, fix)

    @property
    def ok(self) -> bool:
        return all(r["state"] != "FAIL" for r in self.rows)


def call(args: list, timeout: int = 20, **more):
    """Run a program: (exit code, output); (None, "") when it cannot be started."""
    try:
        r = subprocess.run([str(a) for a in args], stdin=more.pop("stdin", subprocess.DEVNULL) if "input" not in more else None,
                           capture_output=True, timeout=timeout, **more)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return r.returncode, (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace").strip()


# --- the computer ---------------------------------------------------------------------------------

def system_name() -> str:
    machine = platform.machine() or "unknown processor"
    if WINDOWS:
        build = sys.getwindowsversion().build
        return f"Windows {'11' if build >= 22000 else '10' if build >= 10240 else platform.release()} (build {build}), {machine}"
    if MAC:
        return f"macOS {platform.mac_ver()[0]}, {machine}"
    try:
        name = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except (OSError, AttributeError):
        name = "Linux"
    return f"{name}{' inside Windows (WSL)' if wsl() else ''}, {machine}"


def wsl() -> bool:
    return sys.platform.startswith("linux") and "microsoft" in platform.release().lower()


def check_system(r: Report) -> None:
    r.add("INFO", "Computer", system_name())
    if WINDOWS and sys.getwindowsversion().build < 17763:
        r.add("WARN", "Windows", "this Windows is older than Claude Code supports (Windows 10, version 1809)", "install the Windows updates")
    if MAC and int((platform.mac_ver()[0] or "13").split(".")[0]) < 13:
        r.add("WARN", "macOS", "this macOS is older than Claude Code supports (macOS 13)", "install the system updates")
    if wsl():
        r.add("INFO", "Browser", "Claude in Chrome does not work inside WSL, so forms are filled in by hand here. With Wayseeker and Claude on Windows itself it works")


def check_folder(r: Report) -> None:
    root = paths.ROOT
    text = str(root)
    probe = paths.TMP / f".probe-{os.getpid()}"
    try:
        paths.TMP.mkdir(parents=True, exist_ok=True)
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
    except OSError as e:
        r.add("FAIL", "Folder", f"nothing can be written into {text} ({e.strerror or e})", "move the folder to a place of your own, for example your home folder")
        return
    trouble = False
    if CLOUD.search(text + os.sep):
        trouble = True
        r.add("WARN", "Folder", f"{text} lies in a folder that is copied to the cloud all the time. That can lock files and puts your data on another computer",
              "close Claude, move the folder to your home folder, open it there and say: continue the setup")
    if WINDOWS and len(text) > 110:
        trouble = True
        r.add("WARN", "Folder", f"its path is {len(text)} letters long, and Windows stops at about 260 for a file inside", "move it to a shorter place, for example your home folder")
    if WINDOWS and text.startswith("\\\\"):
        trouble = True
        r.add("WARN", "Folder", "it lies on a network drive", "move it to this computer, for example into your home folder")
    above = next((p for p in root.parents if (p / ".git").exists()), None)
    if above and not (root / ".git").exists():
        trouble = True
        r.add("WARN", "Folder", f"it lies inside another project ({above}), so Claude may look for the settings there and miss the safety checks",
              "move it out, for example into your home folder")
    if not trouble:
        r.add("OK", "Folder", text)


def check_disk(r: Report) -> None:
    free = shutil.disk_usage(paths.ROOT).free // MB
    if free < 300:
        r.add("FAIL", "Disk", f"only {free} MB are free", "make room, at least 2 GB")
    elif free < 1500:
        r.add("WARN", "Disk", f"only {free} MB are free", "make room, at least 2 GB")
    else:
        r.add("OK", "Disk", f"{free // 1024} GB free")


# --- Python -----------------------------------------------------------------------------------------

def windows_python():
    """The python.exe that a newly started program finds: Windows puts the path of the computer before that of the account."""
    import winreg
    found = []
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"), (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, key) as k:
                found += str(winreg.QueryValueEx(k, "Path")[0]).split(";")
        except OSError:
            pass
    for folder in found:
        exe = Path(os.path.expandvars(folder.strip().strip('"'))) / "python.exe"
        if folder.strip() and os.path.lexists(exe):
            return exe
    return None


def same_file(a, b) -> bool:
    try:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b)) or os.path.samefile(a, b)
    except OSError:
        return False


def check_python(r: Report) -> None:
    r.add("OK", "Python", f"{platform.python_version()} ({sys.executable})")
    recorded = str(safe_json.load(paths.SETUP, {}).get("python") or "")
    if recorded and not same_file(recorded, sys.executable):
        if Path(recorded).is_file():
            r.add("INFO", "Python", f"the setup uses another one, {recorded}; the safety checks run with that")
        else:
            r.add("FAIL", "Python", f"the Python of the setup is gone ({recorded}). Was the folder moved?", AGAIN)
    if WINDOWS:
        future = windows_python()
        if future is None or not same_file(future.parent, Path(recorded or sys.executable).parent):
            what = "nothing" if future is None else "the placeholder of the Microsoft Store" if "windowsapps" in str(future).lower() else str(future)
            r.add("INFO", "Python", f"in a new window the word python starts {what}. That is no problem: Claude uses the full path, {recorded or sys.executable}")
    try:
        import pymupdf
        r.add("OK", "PDF reader", f"pymupdf {pymupdf.VersionBind if hasattr(pymupdf, 'VersionBind') else ''}".strip())
    except Exception as e:  # noqa: BLE001  a broken package raises anything
        r.add("FAIL", "PDF reader", f"the Python package pymupdf does not work ({type(e).__name__})", AGAIN)
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("Europe/Paris")
    except Exception:  # noqa: BLE001
        r.add("WARN" if WINDOWS else "INFO", "Time zones", "this Python does not know the time zones by name, so the clock of the computer counts", AGAIN + " (it adds tzdata)" if WINDOWS else "")


def check_git(r: Report) -> None:
    git = find_git()
    code, said = call([git, "--version"]) if git else (None, "")
    if code == 0:
        r.add("OK", "Git", said.replace("git version ", ""))
    else:
        r.add("INFO", "Git", "not there. Only updates are easier with it; without it a new version comes as a zip file (README.md)")


def find_git():
    """Git, without waking the window with which macOS offers its developer tools."""
    git = shutil.which("git")
    if MAC and git == "/usr/bin/git" and call(["/usr/bin/xcode-select", "-p"])[0] != 0:
        return None
    if not git and WINDOWS:
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
            exe = Path(base or "") / "Git" / "cmd" / "git.exe"
            if base and exe.is_file():
                return str(exe)
    return git


# --- LaTeX ------------------------------------------------------------------------------------------

def check_latex(r: Report) -> None:
    import build_pdf
    engine = build_pdf.find_program("pdflatex")
    if engine is None:
        r.add("FAIL", "LaTeX", "the program that makes the PDFs is not there", AGAIN)
        return
    if r.quick:
        r.add("OK", "LaTeX", str(engine))
        return
    dist = build_pdf.version(engine) or str(engine)
    for template in ("cv-template.tex", "letter-template.tex"):
        problem = test_build(paths.ROOT / "templates" / template)
        if problem:
            r.add("FAIL", "LaTeX", f"{dist}: a test with templates/{template} did not work: {problem}", AGAIN)
            return
    other = "" if build_pdf.find_program("xelatex") else ". Letters of another alphabet (Greek, Cyrillic) would need xelatex, which is missing"
    r.add("OK", "LaTeX", f"{dist}, both templates give a readable PDF{other}")


def test_build(template: Path) -> str:
    """Build a page with the head of a template and read it back; "" when every letter came through."""
    import build_pdf
    import text_tools
    head = re.split(r"(?m)^[ \t]*\\begin\{document\}", paths.read_text(template))[0]
    paths.TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="doctor-", dir=paths.TMP, ignore_cleanup_errors=True) as tmp:
        tex = Path(tmp) / "test.tex"
        tex.write_text(f"{head}\\begin{{document}}\n\\section{{Test}}\n{SAMPLE_TEX}\n\\end{{document}}\n", encoding="utf-8", newline="\n")
        try:
            done = build_pdf.build(tex)
            if not done["ok"]:
                return "; ".join(str(x) for x in done["problem"])[:600]
            text = " ".join(text_tools.pdf_text(done["pdf"]).split())
        except paths.PipelineError as e:
            return str(e)
    lost = [w for w in SAMPLE.split() if w not in text]
    return f"these words cannot be read in the PDF: {' '.join(lost)}" if lost else ""


# --- the safety checks --------------------------------------------------------------------------------

def hook_commands() -> dict:
    """The hooks as the settings start them: {name of the script: [command, arguments]}, only those that run before a tool or at the start."""
    out = {}
    settings = safe_json.load(paths.ROOT / ".claude" / "settings.local.json", {})
    for event, groups in (settings.get("hooks") or {}).items():
        for group in groups if event in ("PreToolUse", "SessionStart") else []:
            for x in group.get("hooks") or []:
                args = [str(a).replace("${CLAUDE_PROJECT_DIR}", str(paths.ROOT)) for a in x.get("args") or []]
                if args and "/.claude/hooks/" in args[0].replace("\\", "/"):
                    out[Path(args[0]).name] = [str(x.get("command")), *args]
    return out


def ask_hook(command: list, tool: str, inp: dict, scheduled: bool = False):
    """(exit code, answer) of a hook for an invented call."""
    data = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": str(paths.ROOT), "session_id": "doctor"}
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_ENV_FILE"}
    env.update(PYTHONUTF8="1", WAYSEEKER_ROOT=str(paths.ROOT), CLAUDE_PROJECT_DIR=str(paths.ROOT), **({"WAYSEEKER_SCHEDULED": "1"} if scheduled else {}))
    return call(command, timeout=60, input=json.dumps(data).encode("utf-8"), env=env, cwd=str(paths.ROOT))


def check_hooks(r: Report) -> None:
    import enable_hooks
    found = enable_hooks.problems()
    if found:
        r.add("FAIL", "Safety checks", "; ".join(found), "python scripts/setup/enable_hooks.py, then open a new session in this folder")
        return
    long_text = "This text was never shown to anybody and must not be typed into a message on that page by a program."
    must_stop = [
        ("pre_apply_review_gate.py", "mcp__test-browser__file_upload", {"paths": [str(paths.ROOT / "README.md")], "ref": "x"}, False),
        ("pre_linkedin_send.py", "mcp__test-browser__browser_batch", {"actions": [{"name": "navigate", "input": {"url": "https://www.linkedin.com/messaging/"}},
                                                                                   {"name": "computer", "input": {"action": "type", "text": long_text}}]}, False),
        ("pre_send_guard.py", "mcp__test-mail__send_message", {"to": "nobody@example.com", "body": "test"}, False),
        ("pre_write_guard.py", "Write", {"file_path": str(paths.APPLICATIONS), "content": "{}"}, False),
        ("no_questions_guard.py", "AskUserQuestion", {"questions": []}, True),
    ]
    must_pass = [("facts_guard.py", "Write", {"file_path": str(paths.TMP / "doctor.txt"), "content": "x"}, False), ("session_start.py", "", {}, False)]
    commands = hook_commands()
    with ThreadPoolExecutor(max_workers=8) as pool:
        stopped = [(name, pool.submit(ask_hook, commands[name], tool, inp, sched)) for name, tool, inp, sched in must_stop]
        passed = [(name, pool.submit(ask_hook, commands[name], tool, inp, sched)) for name, tool, inp, sched in must_pass]
        bad = [f"{name} did not stop a test that it has to stop" for name, job in stopped if job.result()[0] != 2 or "could not finish" in job.result()[1]]
        bad += [f"{name} does not answer" for name, job in passed if job.result()[0] != 0 or "could not finish" in job.result()[1]]
    if bad:
        r.add("FAIL", "Safety checks", "; ".join(bad), AGAIN + "; if it stays, unpack the newest version over this folder (README.md, Update)")
    else:
        r.add("OK", "Safety checks", f"{len(must_stop) + len(must_pass)} checks are switched on and answer")


# --- the setup and the settings -----------------------------------------------------------------------

def check_setup(r: Report) -> None:
    import progress
    data = progress.load()
    still = [(n, title) for n, title, _ in progress.STEPS if not progress.closed(data, n)]
    needed = [f"{n} ({title})" for n, title in still if n <= 9]
    if needed:
        r.later("Setup", f"step {needed[0]} is next, {len(needed)} of 9 are open", "type /setup, or say: continue the setup")
    else:
        r.add("OK", "Setup", "finished" if not still else "everything needed is done; still possible: " + ", ".join(title for _, title in still))
    mail = str(data.get("mail") or "")
    if mail:
        r.add("INFO", "Mail", "Gmail (only Claude can see whether it is connected)" if mail == "gmail" else "not connected; you say when an answer arrived")


def check_settings(r: Report) -> None:
    import progress
    import settings
    missing = [paths.rel(p) for p in (paths.MASTER_CV, *progress.PERSONAL) if not p.exists()]
    if missing:
        r.later("Your files", f"not there yet: {', '.join(missing)}", "the setup writes them with you: type /setup")
    if not paths.PROFILE.exists():
        return
    bad = settings.problems(settings.raw())
    if bad:
        r.add("FAIL", "Settings", f"{paths.rel(paths.PROFILE)}: " + "; ".join(bad), "say: correct search-and-apply/profile.json")
        return
    zone = str(settings.home().get("timezone") or "")
    if zone and getattr(settings.tz(), "key", None) != zone:
        r.add("WARN", "Settings", f"the time zone {zone} is not known here, so the clock of the computer counts", "say: correct my time zone")
        return
    li = settings.linkedin_mode()
    r.add("OK", "Settings", f"{len(settings.lanes())} kind(s) of job, LinkedIn help: {li}")


def check_browser(r: Report) -> None:
    if r.quick or wsl():
        return
    found = browsers()
    if found:
        r.add("OK", "Browser", ", ".join(found))
    else:
        r.add("WARN", "Browser", "neither Chrome nor Edge is there. Claude needs one of them to fill in forms on job pages", AGAIN)


def browsers() -> list:
    """The browsers that take the Claude extension."""
    if WINDOWS:
        bases = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")]
        places = {"Google Chrome": "Google/Chrome/Application/chrome.exe", "Microsoft Edge": "Microsoft/Edge/Application/msedge.exe",
                  "Brave": "BraveSoftware/Brave-Browser/Application/brave.exe"}
        return [n for n, p in places.items() if any(b and (Path(b) / p).is_file() for b in bases)]
    if MAC:
        return [n for n in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Arc", "Chromium", "Vivaldi", "Opera")
                if any((base / f"{n}.app").is_dir() for base in (Path("/Applications"), Path.home() / "Applications"))]
    return [n for n in ("google-chrome", "google-chrome-stable", "microsoft-edge", "microsoft-edge-stable", "chromium", "chromium-browser", "brave-browser", "vivaldi")
            if shutil.which(n)]


# --- what git knows about the person ----------------------------------------------------------------

def tracked_personal(git: str) -> list:
    """Files that git keeps although .gitignore names them as personal."""
    code, said = call([git, "-C", str(paths.ROOT), "ls-files", "--cached", "--ignored", "--exclude-standard"])
    return [line for line in said.splitlines() if line.strip()] if code == 0 else []


def check_public(r: Report) -> None:
    """Personal files that git tracks, and whether everybody can read the place they would be sent to."""
    git = find_git() if (paths.ROOT / ".git").exists() else None
    if not git or r.quick:
        return
    files = tracked_personal(git)
    if not files:
        r.add("OK", "Privacy", "git holds none of your personal files")
        return
    some = ", ".join(files[:3]) + (f" and {len(files) - 3} more" if len(files) > 3 else "")
    _, said = call([git, "-C", str(paths.ROOT), "remote", "-v"])
    remotes = sorted({parts[1] for parts in (line.split() for line in said.splitlines()) if len(parts) > 1 and re.search(r"://|@", parts[1])})
    public = [u for u in remotes if everybody_can_read(u)]
    fix = "say: take my personal files out of git, and make that repository private"
    if public:
        r.add("FAIL", "Privacy", f"git keeps personal files ({some}), and everybody can read {public[0]}", fix)
    elif remotes:
        r.add("WARN", "Privacy", f"git keeps personal files ({some}) and this folder is linked to {re.sub('//[^/@]*@', '//', remotes[0])}. Make sure that nobody else can read it", fix)
    else:
        r.add("INFO", "Privacy", f"git keeps personal files ({some}). Never send this folder to a public place")


def everybody_can_read(remote: str) -> bool:
    """Ask the page of the repository without a sign-in. Only its address goes out, to the place it belongs to."""
    m = re.match(r"(?:https?://(?:[^/@]*@)?|ssh://git@|git@)([\w.-]+)[:/](.+?)(?:\.git)?/?$", remote)
    if not m or m.group(1).lower() not in ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org"):
        return False
    from urllib.request import Request, urlopen
    try:
        with urlopen(Request(f"https://{m.group(1)}/{m.group(2)}", method="HEAD", headers={"User-Agent": "wayseeker-doctor"}), timeout=8) as answer:
            return answer.status == 200 and "sign_in" not in answer.geturl() and "/login" not in answer.geturl()
    except OSError:
        return False


# --- all together ---------------------------------------------------------------------------------------

CHECKS = {"computer": check_system, "folder": check_folder, "disk": check_disk, "python": check_python, "git": check_git, "latex": check_latex,
          "browser": check_browser, "hooks": check_hooks, "setup": check_setup, "settings": check_settings, "privacy": check_public}


def examine(quick: bool, only: str = "", say=lambda text: None) -> Report:
    r = Report(quick)
    for name in [only] if only else CHECKS:
        if name == "latex" and not quick:
            say("... testing LaTeX with two small PDFs; the first time this can take some minutes")
        try:
            CHECKS[name](r)
        except Exception as e:  # noqa: BLE001  one broken check must not hide the others
            r.add("FAIL", name, f"the check itself broke ({type(e).__name__}: {str(e)[:200]})", AGAIN)
    return r


def main(argv) -> int:
    only = ""
    if "--only" in argv[:-1]:
        at = argv.index("--only")
        only, argv = argv[at + 1].lower(), argv[:at] + argv[at + 2:]
    if any(a not in ("--quick", "--json") for a in argv) or only and only not in CHECKS:
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    quick, as_json = "--quick" in argv, "--json" in argv
    r = examine(quick, only, (lambda text: None) if as_json else (lambda text: print(text, flush=True)))
    if as_json:
        print(json.dumps({"ok": r.ok, "quick": quick, "checks": r.rows}, ensure_ascii=False, indent=1))
        return 0 if r.ok else 1
    for row in r.rows:
        if quick and not only and row["state"] == "OK":
            continue
        print(f"{row['state']:5} {row['name']}: {row['text']}" + (f"\n      What helps: {row['fix']}" if row["fix"] else ""))
    fails, open_ = (sum(row["state"] == s for row in r.rows) for s in ("FAIL", "LATER"))
    if only:
        return 0 if r.ok else 1
    if fails:
        print(f"NOT READY: {fails} thing(s) have to be repaired")
    elif open_:
        print("READY SO FAR: the programs work, the setup goes on")
    else:
        print("READY")
    return 0 if r.ok else 1


if __name__ == "__main__":
    paths.run(main)
