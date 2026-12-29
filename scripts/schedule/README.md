# Work at fixed times

> For Claude, when the person wants Wayseeker to look for jobs by itself. The schedule is off until they ask for it, and it can be stopped at any time. It uses the scheduled tasks of the Claude desktop app; nothing else is installed.

## What a scheduled run does

It finds new jobs, judges them, builds applications for the real fits, has them reviewed, reads answers, and writes the review packet of the day. **It asks nothing, approves nothing and submits nothing** (Rules 148, 155, 162), and it sends nothing either (Rule 158); the safety checks and the gates enforce that. One exception, and only when the person has chosen it: in the LinkedIn mode `live` it sends connection requests, and openers whose text they approved before (Rule 166). What it did lies in `state/review-packets/`, and what only the person can do in `state/needs-user-review.md`.

Say this to the person before they decide:

- The computer has to be on and awake, and the Claude app open. If it was asleep, the app makes up for the last missed run as soon as it is awake again.
- A run can take some hours and uses part of the Claude plan. With a small plan one run a day is enough, and `high` instead of `max` for the pack builders (`search-and-apply/config.md`).
- It works with the browser of this computer: it opens tabs in Chrome or Edge while they work.

## Switch it on

Only in the **desktop app**, in a **local session of this folder** (not in the cloud, not in a terminal), after the steps 1 to 9 of the setup, and best after a first run together.

1. Ask for the times. Proposal: once on weekdays at 08:00. A second run at 14:00 only when there are many adverts and the plan is large.
2. Write it into `search-and-apply/profile.json`: `"schedule": {"enabled": true, "times": ["08:00"], "weekdays_only": true}`, then `python scripts/lib/settings.py`.
3. Create the task with your tool for scheduled tasks, one for each time:

| Field | Value |
|---|---|
| name (id) | `wayseeker-day-run`, a second one `wayseeker-day-run-2` |
| title | Wayseeker day run |
| description | Finds new jobs, prepares applications and writes the review packet. Submits nothing. |
| prompt | `/search-and-apply day --scheduled` |
| time | `0 8 * * 1-5` (minute, hour, then Monday to Friday, in the time of this computer); every day: `0 8 * * *` |

   No such tool here? Then the person does it in the app: Code, **Scheduled** (in some versions **Routines**) in the sidebar, New task, on this computer, with the values above.
4. Let the person open the task in the sidebar under **Scheduled** and look at three things: the folder is this one, **Worktree** is off, the permission mode is **Accept edits** (or **Auto**, when it is offered).
5. **Run now**, once, while they are there. When Claude Code asks for something the run needs every day, they choose "always allow"; without that a later run waits for an answer nobody gives. Then look at the packet together.
6. In the settings of the app they can switch on **Keep computer awake**. A closed laptop sleeps all the same.

## Change it or stop it

- Pause, other times, delete: in the sidebar under **Scheduled**, or the person tells you.
- Afterwards the setting in `profile.json` must say the same: `"enabled": false` when it is off.
- A run that is going on: the person opens its session and presses Stop. Then `python scripts/lib/day_queue.py run end`, otherwise the folder counts as "in a scheduled run" for up to six hours, and nothing can be approved.

## When a run did not work

| What you see | What it was |
|---|---|
| No packet, no session | The computer was off or asleep, or the app was closed. The history of the task says why. |
| The session waits for an answer | A permission was missing: answer it there with "always allow". |
| An entry in `state/needs-user-review.md` | The run says itself what was wrong (Rule 170). Do what it says. |
| It stopped in the middle | Usually the limit of the plan. Nothing is lost: the next run goes on where this one stopped. |

There is no other way to run it by itself: no entry in the task planner of the system, no cron, no program that starts it again (Rule 162). In a terminal the person starts a run with `claude` and `/search-and-apply day`.
