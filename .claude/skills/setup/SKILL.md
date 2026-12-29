---
name: setup
description: "Sets Wayseeker up on this computer, or goes on where the setup stopped: finds out the system (Windows, macOS, Linux), installs what is missing, tests everything with an invented person, connects mail and browser, asks the person about their work and wishes, writes the master CV with them, takes a first look at open jobs and offers a schedule. Also repairs an installation that no longer works. Use when the person says: set up, install, start, continue the setup, it does not work any more, I have a new computer, update Wayseeker, or when a check says that a step of the setup is open."
argument-hint: "[nothing | number of a step | repair | update]"
user-invocable: true
---

# Setup

The work itself stands in `SETUP.md`, step by step, for all systems. This page says where to begin.

1. **Read `SETUP.md`**: "How to do this", then the step you are at.
2. **Where does it stand?** `python scripts/setup/progress.py`.
   - `python` means nothing, or is older than 3.10: take the path in `state/setup.json`, entry `python`. No such file, or that Python is gone too: begin with step 1. Tell the person in one sentence that you look at the computer first.
   - Otherwise go on with the step it names. Finished steps are not repeated, and what the person has already answered is not asked again: look first into their files, and into `state/tmp/setup-answers.md` when it is there.
3. **In a new session** prove once that the safety checks run (`SETUP.md`, step 3), also when a later step is next.
4. Say in two sentences where you are and what comes now. Then do it.
5. After each step: `python scripts/setup/progress.py done <number>`. It refuses when something is missing; then finish that first.

| Argument | What to do |
|---|---|
| none | the next open step |
| a number | that step, also when it was finished before |
| `repair` | `python scripts/doctor.py`, do what stands behind "What helps", if necessary the installer of this system again (step 2) |
| `update` | `SETUP.md`, "Later: a new version, another computer" |

Everything is finished? Then say so, name what is still possible (steps 10 and 11), and show the table "At the end" of `SETUP.md`.

**Always:** no password and no code, no invented fact, nothing is sent. The person's language, plain words, one thing at a time. When they stop in the middle, say what is saved and that `/setup` goes on from there.
