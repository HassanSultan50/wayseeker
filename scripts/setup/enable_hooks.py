#!/usr/bin/env python3
"""Switch the safety checks on: write the hooks of .claude/hooks/ into .claude/settings.local.json.

    python scripts/setup/enable_hooks.py              (the installer does it; again after the folder was moved)
    python scripts/setup/enable_hooks.py --check      (changes nothing; exit 1 when they are not switched on as they should be)

Claude Code starts a hook with the program that is named there, so the full path of the Python that runs this script is
written down. That is why the hooks stand in the local settings file, which git ignores, and not in the shared one: the path is
different on every computer and holds the name of the account. Everything else in the file stays as it is.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import safe_json  # noqa: E402

LOCAL = paths.ROOT / ".claude" / "settings.local.json"
FOLDER = "${CLAUDE_PROJECT_DIR}/.claude/hooks/"
SHELLS = "Bash|PowerShell|Monitor"
BROWSERS = "^mcp__.*([Cc]hrome|[Bb]rowser|[Pp]laywright|[Pp]uppeteer|[Dd]evtools).*__"

# event, script and its arguments, what it runs for, seconds, what happens when it cannot run
HOOKS = [
    ("SessionStart", ["session_start.py"], None, 30, None),
    ("PreToolUse", ["pre_apply_review_gate.py"],
     f"^({SHELLS})$|^mcp__.*__(.*[Uu]pload.*|browser_drop|browser_batch|browser_run_code.*|browser_evaluate|javascript_tool|evaluate_script|"
     "computer|browser_click|click)$", 60, "block"),
    ("PreToolUse", ["pre_linkedin_send.py"], BROWSERS, 60, "block"),
    ("PreToolUse", ["pre_send_guard.py"],
     f"^({SHELLS})$|^mcp__.*__.*([Ss]end|[Rr]epl|[Ff]orward|[Rr]espond|[Rr]svp|[Dd]raft|[Ee]vent|[Ii]nvit|[Cc]alendar)|"
     "^mcp__.*__(computer|browser_click|click|browser_press_key|press_key|browser_batch|browser_type|type_text)$", 60, "block"),
    ("PreToolUse", ["pre_write_guard.py"], f"Write|Edit|MultiEdit|NotebookEdit|{SHELLS}", 30, "continue"),
    ("PreToolUse", ["facts_guard.py"], "Write|Edit|MultiEdit", 30, "continue"),
    ("PreToolUse", ["no_questions_guard.py"], "AskUserQuestion", 30, "continue"),
    ("PostToolUse", ["pre_linkedin_send.py", "--after"], BROWSERS, 30, None),
]


def wanted(python: str) -> dict:
    """The hooks block for this interpreter."""
    block = {}
    for event, script, matcher, seconds, failure in HOOKS:
        hook = {"type": "command", "command": python, "args": [FOLDER + script[0], *script[1:]], "timeout": seconds}
        if failure:
            hook["onFailure"] = failure
        block.setdefault(event, []).append({**({"matcher": matcher} if matcher else {}), "hooks": [hook]})
    return block


def ours(group) -> bool:
    """Whether an entry of the settings starts one of the scripts in .claude/hooks/."""
    hooks = group.get("hooks") if isinstance(group, dict) else None
    return any(".claude/hooks/" in " ".join(map(str, [x.get("command", ""), *(x.get("args") or [])])).replace("\\", "/") for x in hooks or [] if isinstance(x, dict))


def merged(settings: dict, python: str) -> dict:
    """The settings with our hooks renewed; hooks of the person stay."""
    out, block = dict(settings), {}
    old = settings.get("hooks") if isinstance(settings.get("hooks"), dict) else {}
    new = wanted(python)
    for event in [*old, *(e for e in new if e not in old)]:
        groups = [g for g in (old.get(event) if isinstance(old.get(event), list) else []) if not ours(g)] + new.get(event, [])
        if groups:
            block[event] = groups
    out["hooks"] = block
    return out


def problems() -> list:
    """What keeps the hooks from running, in plain words; empty when all is well."""
    settings = safe_json.load(LOCAL, {})
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    entries = [x for groups in (hooks or {}).values() if isinstance(groups, list) for g in groups if ours(g) for x in g.get("hooks") or []]
    if not entries:
        return ["the safety checks are not switched on"]
    out = []
    if settings.get("disableAllHooks"):
        out.append("the settings switch all hooks off (disableAllHooks)")
    python = str(entries[0].get("command") or "")
    if not Path(python).is_file():
        out.append(f"the Python that starts the safety checks is gone: {python}")
    if merged(settings, python) != settings:
        out.append("the safety checks in the settings are not those of this version")
    out += [f".claude/hooks/{script[0]} is missing" for _, script, *_ in HOOKS if not (paths.ROOT / ".claude" / "hooks" / script[0]).is_file()]
    return list(dict.fromkeys(out))


def main(argv) -> int:
    if argv and argv != ["--check"]:
        print(__doc__)
        return 0 if argv[0] in ("-h", "--help") else 2
    if argv:
        found = problems()
        for p in found:
            print(f"  - {p}")
        print("run: python scripts/setup/enable_hooks.py" if found else "the safety checks are switched on")
        return 1 if found else 0

    python = str(Path(sys.executable))
    settings = safe_json.load(LOCAL, {})
    if not isinstance(settings, dict):
        raise paths.PipelineError(f"{paths.rel(LOCAL)} must hold one object {{...}}")
    new = merged(settings, python)
    if new != settings:
        safe_json.atomic_save(LOCAL, new)
    import progress
    progress.update(lambda d: d.update(python=python))
    print(f"the safety checks are {'switched on' if new != settings else 'already switched on'} ({len(HOOKS)} hooks, started with {python})")
    return 0


if __name__ == "__main__":
    paths.run(main)
