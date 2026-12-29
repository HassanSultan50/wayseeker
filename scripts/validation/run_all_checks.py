#!/usr/bin/env python3
"""Every check in one call (Rule 132): before and after a change of rules, hooks, agents, scripts or settings.

    python scripts/validation/run_all_checks.py
    python scripts/validation/run_all_checks.py --strict        (warnings count as well)
    python scripts/validation/run_all_checks.py --quiet         (one line)
    python scripts/validation/run_all_checks.py --tests         (the unit tests of the folder tests/ too, some minutes)
    --root <folder> looks at another Wayseeker folder with the scripts of this one

Rulebook, names in the texts, secrets and personal files, settings, job boards, applications, LinkedIn ledger, state files, and
whether the safety checks (hooks) are switched on. In a fresh copy the last one waits for the setup and is no mistake.
Exit 0: all is well. Exit 1: at least one FAIL, each with what is wrong. Nothing is changed.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CODE / "scripts" / "lib"))
import paths  # noqa: E402

CHECKS = [   # name, script and its arguments, does it know --strict
    ("rulebook", ["scripts/validation/rulebook_check.py"], False),
    ("names in the texts", ["scripts/validation/docs_refs_check.py"], False),
    ("secrets and personal files", ["scripts/validation/leak_scan.py", "--public"], False),
    ("settings", ["scripts/lib/settings.py"], False),
    ("job boards", ["scripts/validation/sources_registry_check.py"], True),
    ("applications", ["scripts/validation/applications_schema_check.py"], True),
    ("LinkedIn ledger", ["scripts/validation/connections_ledger_check.py"], True),
]
HOOKS = ("safety checks", ["scripts/setup/enable_hooks.py", "--check"], False)
TESTS = ("unit tests", ["-m", "unittest", "discover", "-s", "tests"], False)


def run(check: tuple, root: Path, strict: bool) -> tuple:
    """(name, passed, the lines it printed)."""
    name, args, knows_strict = check
    command = [sys.executable, *(args if args[0].startswith("-") else [str(CODE / args[0]), *args[1:]]), *(["--strict"] if strict and knows_strict else [])]
    env = {**os.environ, "WAYSEEKER_ROOT": str(root), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    if check is TESTS:
        env.pop("WAYSEEKER_ROOT")
    try:
        done = subprocess.run(command, cwd=CODE, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=1800 if check is TESTS else 300)
    except (OSError, subprocess.TimeoutExpired) as e:
        return name, False, [f"could not run: {type(e).__name__}"]
    said = (done.stdout + b"\n" + done.stderr).decode("utf-8", "replace")
    return name, done.returncode == 0, [line.rstrip() for line in said.splitlines() if line.strip()]


def hooks(root: Path) -> tuple:
    """The hooks block belongs to one computer, so a copy without a setup does not have it yet."""
    name, ok, lines = run(HOOKS, root, False)
    if not ok and not (root / "state" / "setup.json").exists():
        return name, True, ["not switched on yet, the setup does it (START-HERE.md). Until then nothing may be submitted or sent"]
    return name, ok, lines


def state_files(root: Path) -> tuple:
    """Every state file is readable; a broken one stops the scripts, and its copy stands beside it as .bak."""
    bad, n = [], 0
    folder = root / "state"
    for p in sorted(folder.rglob("*")) if folder.is_dir() else []:
        if p.suffix not in (".json", ".jsonl") or (folder / "tmp") in p.parents or p.name.startswith("."):
            continue
        n += 1
        try:
            text = paths.read_text(p)
            for part in text.splitlines() if p.suffix == ".jsonl" else [text]:
                if part.strip():
                    json.loads(part)
        except (OSError, ValueError) as e:
            more = f"; the version before stands in {p.name}.bak" if p.with_name(p.name + ".bak").exists() else ""
            bad.append(f"{p.relative_to(root).as_posix()} cannot be read ({e}){more}")
    return "state files", not bad, bad or [f"{n} file(s) readable" if n else "none yet"]


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="run_all_checks.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true", help="warnings count as well")
    ap.add_argument("--quiet", action="store_true", help="one line")
    ap.add_argument("--tests", action="store_true", help="the unit tests too")
    ap.add_argument("--root", metavar="FOLDER", default=str(paths.ROOT))
    a = ap.parse_args(argv)
    root = Path(a.root).expanduser().resolve()
    if not (root / "RULEBOOK.md").exists():
        print(f"FAIL: {root} is no Wayseeker folder (RULEBOOK.md is missing)")
        return 1
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(run, c, root, a.strict) for c in CHECKS] + [pool.submit(state_files, root), pool.submit(hooks, root)]
        results = [j.result() for j in jobs] + ([run(TESTS, root, False)] if a.tests else [])
    failed = [name for name, ok, _ in results if not ok]
    if not a.quiet:
        for name, ok, lines in results:
            last = (lines or ["no answer"])[-1]
            print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f": {last.removeprefix('PASS: ')}" if ok else ""))
            print("".join(f"      {line.strip()}\n" for line in lines if not ok or line.lstrip().startswith("WARN")), end="")
    print(f"{'FAIL' if failed else 'PASS'}: {len(results) - len(failed)} of {len(results)} checks passed" + (f"; not passed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    paths.run(main)
