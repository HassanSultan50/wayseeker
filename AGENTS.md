# Wayseeker, for coding agents other than Claude Code

Claude Code reads `CLAUDE.md`. If you are another agent (Codex, Cursor, Gemini CLI, Copilot or similar), start here.

1. **Read `CLAUDE.md` completely and follow it.** Everything in it holds for you too. The rules it cites stand in `RULEBOOK.md`.
2. **Setup.** If `state/setup.json` is missing or a step is open, follow `SETUP.md` step by step. It finds out the system first (Windows, macOS, Linux).
3. **Skills and agents are plain texts for you.** When a text says "run the skill", read `.claude/skills/<name>/SKILL.md` and do it. When it names an agent, read `.claude/agents/<name>.md` and do that step yourself, or give the file to a helper of yours. The reviewer must not be the one who built the application: use a fresh helper or a new session.
4. **Path rules.** Before you work in `cvs/`, `state/connections-drafts/`, `interviews/`, `search-and-apply/` or `scripts/`, read the matching file in `.claude/rules/`.

## The hooks do not run for you

In Claude Code small programs stop a wrong upload or message by force; the setup switches them on in `.claude/settings.local.json` (`python scripts/setup/enable_hooks.py`). Another agent does not read that file. Nobody stops you, so you do the same checks yourself, every time:

| Before | Run | Go on only when |
|---|---|---|
| every upload and every submit | `python scripts/validation/application_gate.py cvs/<company>/<role>` | the answer begins with `OK` |
| every message on LinkedIn, and every email draft | `python scripts/validation/outreach_gate.py check --to "<recipient>" --body-file <file>` | the answer begins with `OK` |
| writing `cv.tex` or `cover_letter.tex` | read `search-and-apply/<company>/checkpoint.md` | it says `GATE STATUS: PASSED` |
| every change to the master CV | `python scripts/validation/profile_gaps.py promote` | the person said yes to the shown lines |
| calling an application finished | `python scripts/validation/validate_application.py cvs/<company>/<role>` | it says pass |

Approvals are the person's own words, entered with the options of these two gates. Never approve anything yourself, and never edit the files in `state/` by hand.

## Without a browser or a mailbox

You may lack Claude in Chrome or the Gmail connector. Then the person submits by hand with `form-answers.md` and the PDFs, and sends the approved texts from their own mail (`knowledge/shortlist-method.md`, "Mail: connected or not"). You record what they tell you.
