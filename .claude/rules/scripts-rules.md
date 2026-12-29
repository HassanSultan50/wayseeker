---
paths:
  - "scripts/**"
  - ".claude/hooks/**"
  - "tests/**"
---

# Working on scripts and hooks

Loaded by itself when you touch code. Rules by number in `RULEBOOK.md`.

- **Check before and after** (132): `python scripts/validation/run_all_checks.py --tests` (with the unit tests of `tests/`) and `python scripts/self_test.py`.
- **Never weaken a check to get something through.** A check that is wrong is repaired with a test that shows why, and the person is told in plain words what it no longer stops.
- **Hooks, permissions and settings** are changed only when the person asks for it. Say first what the change opens.
- **Two settings files.** `.claude/settings.json` holds only what is the same for everybody; it is public. The hooks stand in `.claude/settings.local.json`, because they need the full path of this computer's Python; git leaves that file out. Only `python scripts/setup/enable_hooks.py` writes the block (`--check` looks and changes nothing). A new hook or another matcher is changed in that script; then run it and open a new session.
- **No batch scripts** (141): nothing that loops over companies, people or addresses to fetch, message or apply. Nothing that sends.
- **State files** (133) are written through `scripts/lib/safe_json.py` and the scripts that own them, one row per call.
- **Settings** come from `scripts/lib/settings.py`: no name, country, lane or language in the code.
- **Every system**: Python 3.10 or newer, the standard library first; paths with `pathlib`; UTF-8 for every file; commands that work in PowerShell and in Bash.
- **No secrets, no personal data** (68), not in code, tests or messages. Test people are invented.
- **No network** in the validators and hooks.
