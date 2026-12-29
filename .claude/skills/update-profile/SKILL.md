---
name: update-profile
description: "Brings new facts about the person into the master CV and the settings: a finished course, a new job, a skill the adverts keep asking for, a new address, salary, language level, a lane that is added or dropped, LinkedIn mode, schedule. Every fact is confirmed by the person and shown word for word before it is written. Use when the person says: update my CV, I have finished, I can also, change my salary, look for other jobs too, turn LinkedIn on."
argument-hint: "[what is new]"
user-invocable: true
---

# Update the profile

Two kinds of things change: **facts** (master CV) and **settings** (what the scripts and agents read). Facts are the harder part: every application is built on them (Rules 1, 150, 152.8).

No pack is being built while you change the master CV. If one is, finish or pause it first.

## 1. Facts

1. Open `profile-updates.md`. It holds what adverts asked for and the master CV does not show, sorted by how many adverts asked, and questions about things the person may have done. Take the first five, not all of them.
2. Ask in small groups, with choices where possible. For each yes ask one more question, so that the line can stand in an interview: where, when, what exactly, how large, with whom.
3. A new job, course, licence or project the person tells you about goes the same way: ask for dates, names, tasks, results, what they did themselves and what others did (Rule 149). A new document in `reference-docs/`, for example a certificate: `python scripts/setup/read_cv.py reference-docs` reads the folder; what the master CV does not know yet you ask about.
4. Write each confirmed answer into `profile-updates.md`: `[x]` and the sentence behind `evidence:`; `[-]` for "no, never".
5. `python scripts/validation/profile_gaps.py promote` shows the lines that will enter the master CV. Show them to the person, word for word. Read each one with them as an interviewer would: is it true, is it complete, is it yours?
6. After their yes: `python scripts/validation/profile_gaps.py promote --apply`.
7. `[-]` on a skill puts it into `knowledge/never-claim.txt` by itself. Another term that must never be claimed (a degree, a licence, a wrong job title) is written there by hand, one per line.
8. A mistake in the master CV (`promote` only adds lines, it never changes one): show the old and the new line and ask. After their yes correct that one line in `master-cv/master-cv-v1.md` with the Edit tool, here in the conversation, never through an agent; Claude Code shows the person the change once more. Say which open packs contain the old line; they are built again before anybody approves them.

"I have read about it", "I would like to" and "I could learn it in a week" are not facts for the CV. They are the direction of growth: a line in `lanes.md`, not in the master CV.

## 2. Settings

| What | Where | Look out for |
|---|---|---|
| Address, phone, salary, start, permit, languages for applications | `search-and-apply/config.md` | open packs have the old answer in `form-answers.md`; a permit or a language level needs its proof in the person's words |
| Country, regions, floors, lanes, language levels, LinkedIn mode and caps, schedule | `search-and-apply/profile.json` | then `python scripts/lib/settings.py`, it names every mistake |
| What a lane looks for: titles, words, level, employers to watch | `search-and-apply/lanes.md` | the titles stand in `profile.json` too; keep both the same |
| Answers to questions that come again and again | `search-and-apply/questions.md` | only answers the person gave |
| Boards | `search-and-apply/sources.md` | a new board gets its row first |

- **A new lane**: a short id, a name, the titles, the level, three proofs from the master CV. If there are not three, say so; perhaps a course or a project comes first. Then `/search-and-apply look` to see what the market offers.
- **LinkedIn from `off` to `draft` or `live`**: tell the person first that LinkedIn does not allow programs that act for a member and can limit the account, and what each mode does (Rule 166). They decide in their own words.
- **The schedule**: `scripts/schedule/README.md`.

## 3. The end

`python scripts/validation/run_all_checks.py`. Then say in a few sentences what changed, which open packs are touched, and which jobs from section C of the packet may now be above the floor.
