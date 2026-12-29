# The safety checks (hooks)

Small programs that Claude Code starts by itself before an action. Instructions can be forgotten or misread; a hook looks at the action itself and stops the wrong one. They work offline, in well under a second, and never print personal data.

**Switched on** by the installer: `python scripts/setup/enable_hooks.py` writes them into `.claude/settings.local.json` with the full path of the Python on this computer. That file is ignored by git. `python scripts/setup/enable_hooks.py --check` says whether they are switched on; `python scripts/doctor.py` also calls each one with an invented action that it has to stop. After the folder was moved, run the first command again and open a new session.

| Hook | Runs before | What it stops | Rules | When it breaks |
|---|---|---|---|---|
| `session_start.py` | the start of a session | nothing: it says how Python is started here, where the setup stands and what waits for the person | 170 | goes on |
| `pre_apply_review_gate.py` | uploads in every browser tool, code that puts a file into a page, shell commands that send a document | every file that is not part of a pack the person approved, or that changed since; every upload in a scheduled run | 120, 121, 135, 155, 159 | **stops** |
| `pre_linkedin_send.py` | every browser action, and after it to remember which page a tab shows | on LinkedIn: requests and messages unless `linkedin.mode` is `live`, the caps allow them and the person approved the exact text; reactions, comments, posts and following always | 42, 158, 166 | **stops** |
| `pre_send_guard.py` | mail, message and calendar tools, webmail pages, shell commands | everything that sends in the person's name. Drafts pass; a draft with a file is shown to the person first | 42, 77, 81, 142 | **stops** |
| `pre_write_guard.py` | Write, Edit, shell commands that change files | changes past the scripts (master CV, `state/*.json`, review packets, approvals), a CV before the pack gate, stray and temporary files; asks the person before a change to rules, scripts, hooks, the LinkedIn mode or a document in `reference-docs/`, and before deleting | 1, 82, 88, 90, 98, 133, 141, 144, 150, 152, 161 | goes on and says so |
| `facts_guard.py` | Write and Edit in `cvs/` and `state/connections-drafts/` | skills and licences that the master CV does not hold; terms of `knowledge/never-claim.txt` | 1, 91, 98 | goes on and says so |
| `no_questions_guard.py` | questions to the person | questions in a scheduled run | 148, 162 | goes on and says so |

`hooklib.py` holds what they share. The three gates in front of an upload or a message stop the action when they break themselves; the others let it happen and show one line, because the validators and the gates look at everything once more.

## When a hook blocks you

1. Read the text after `BLOCKED:`. It names the rule and the next step.
2. Do that step. Do not look for another way to the same action: another tool, a script or a shell command is still the same action.
3. If the hook is wrong, say so to the person with the exact text and stop there. Nobody switches a hook off to get something done.

A hook that **asks** shows the person a question of Claude Code with Allow and Deny. Only their click counts.

## What the hooks do not see

- The file window of the operating system, other programs, and clicks on the screen outside a browser tool. A file chosen there, or a message typed there, is not checked: Claude does not use these ways for an upload or a message.
- What the person does. Their own clicks are never stopped.
- Other coding agents (`AGENTS.md`): the hooks run only in Claude Code. There the agent runs the gates itself before each upload and message.

They are a safety net. The rules hold without them as well.

## Adding or changing a hook

Only when the person asks. Write `.claude/hooks/<name>.py` with `hooklib.run_hook`, enter it in the table `HOOKS` of `scripts/setup/enable_hooks.py` and in the table above, name it under the rule it enforces, add a call that must be stopped and one that must pass to `tests/test_hooks.py`, then run `python scripts/validation/run_all_checks.py` and `python scripts/setup/enable_hooks.py`.
