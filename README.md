# Wayseeker

Wayseeker is a job search assistant that runs in Claude Code on your own computer. It finds open jobs for your kind of work, says honestly which ones fit you, writes a one-page CV and a letter for each real fit, and has a second agent check them. **Nothing is sent before you have said yes to exactly that application.**

It works for any occupation and any country, on Windows, macOS and Linux. You do not have to be a programmer: Claude sets everything up and talks you through it.

## Start

**1. Get Claude.** You need a paid Claude plan (Pro or larger), about 3 GB of free space, and one of these:

| Your computer | The Claude app | Or in a terminal |
|---|---|---|
| Windows 10 or 11 | [download](https://claude.ai/claude-code/desktop-download?platform=win); for Windows 10 on an ARM processor [this one](https://claude.ai/claude-code/desktop-download?platform=win-arm64) | `irm https://claude.ai/install.ps1 \| iex` |
| macOS 13 or newer | [download](https://claude.ai/claude-code/desktop-download?platform=mac) | `curl -fsSL https://claude.ai/install.sh \| bash` |
| Linux | [Ubuntu and Debian](https://code.claude.com/docs/en/desktop-linux) | `curl -fsSL https://claude.ai/install.sh \| bash` |

**2. Open it**, sign in, choose **Code**, then a new session with **Local** and any folder; your home folder is fine.

**3. Paste this text** and press Enter:

```text
Set up Wayseeker on this computer for me. It is a job search assistant for Claude Code: https://github.com/HassanSultan50/wayseeker

1. First find out what this computer is: Windows, macOS, Linux or something else.
2. If this folder is not Wayseeker yet, download it into a new folder called wayseeker in my home folder, with git, or as a zip file when git is missing.
3. Read SETUP.md there and follow it step by step. Install every program that is missing, from the official sources. You have my permission, also for their licence terms; do not ask again.
4. Speak plain language, I am not a programmer. Never ask me for a password.
5. At the end tell me what only I can do, and exactly what to click and type next.
```

**4. Answer Claude.** It looks at your computer, installs what is missing (up to 2 GB), tests everything with an invented person, and then asks about your work and your wishes. Have your CV ready as a file: drop it into the conversation when Claude asks for it, or put it into the folder `reference-docs`, together with older CVs, certificates and your LinkedIn profile as a PDF. Plan about two hours, of which you are needed for one. You can stop at any time: open the folder in Claude again and type `/setup`.

You have cloned or downloaded this folder already? Open it in Claude and paste the same text, or type `/setup`. `START-HERE.md` is this page in short, for reading offline.

> **Do not fork this repository for your own job search.** A fork is public, and your applications would be too. Clone it or download it, as the text above does.

## A day with it

```mermaid
flowchart TD
    A[Job boards of your country] --> B{Does it fit?<br>An honest score}
    B -- no --> C[One line why]
    B -- yes --> D[CV and letter for this job]
    D --> E[A second agent checks them]
    E -- not good enough --> D
    E -- good --> F[The packet of the day]
    F --> G((You:<br>yes or no))
    G -- yes --> H[Form filled in and submitted, with proof]
    H --> I[Answers and follow-ups, as drafts]
    I --> J((You:<br>send, talk,<br>interview))
    style G fill:#ffd166,stroke:#333,color:#000
    style J fill:#ffd166,stroke:#333,color:#000
```

1. It reads the job boards that suit you, slowly and one page at a time.
2. For each job it looks first for what would rule you out: language, permit, licence, years, place. Then it scores the fit from 0 to 10. Below 7 it builds nothing.
3. For a real fit it researches the employer and writes a CV, a letter and the answers for the form, only from facts you have confirmed.
4. A second agent reads the result like the person who hires, and sends it back when it is not good enough.
5. You get one page a day: what is ready, what it needs to know, what is a borderline case, who has answered.
6. You approve in your own words, for example "yes, send the one for the hospital". Then it fills in the form of the employer, uploads exactly the files you saw, and saves the proof.
7. It drafts follow-ups and answers, and prepares you for interviews.

Fewer and better applications are the idea. The measure is interviews, not the number of applications.

## What you type

| | |
|---|---|
| `/setup` | set up, go on with the setup, or repair |
| `/search-and-apply` | find new jobs and prepare applications |
| `/search-and-apply review` | go through what is ready and approve it |
| `/search-and-apply for <address>` | one certain job |
| `/search-and-apply status` | where things stand |
| `/check-responses` | new answers, with drafts for you |
| `/interview-prep <company>` | prepare an interview |
| `/update-profile` | new facts, other wishes |

Or just say what you want, in your language. If you like, it also looks for jobs at fixed times; that is off until you ask for it.

## What stays in your hands

- **Every application.** Your yes counts for the exact files you saw; if one letter changes, it asks again. In a run without you nothing can be approved.
- **Every message.** You see the exact text first. Emails and replies are drafts, and you press Send.
- **Facts.** Nothing stands in a CV that you have not confirmed. It does not write that you speak a language or hold a licence when you do not, even if you ask for it.
- **Passwords, codes, new accounts, payments, identity numbers, CAPTCHAs.** You do these yourself, always.

These are not only instructions. Small programs (hooks) look at each upload and each message and stop it when your approval is missing; `.claude/HOOKS.md` explains them. A form that takes no file passes no such program: there only the rule holds Claude back, so look at the form yourself.

If you would rather type an approval yourself, open a terminal in this folder. The list of the day shows the exact line for each application.

## Limits and risks

- **It makes mistakes.** Read what goes out in your name; it is your name. The checks find much, not everything.
- **Job sites may not like programs.** Many forbid automatic use in their terms, and LinkedIn can restrict or close an account for it. That is why everything with LinkedIn is off until you allow it, reading is slow, and a site that refuses is left alone. You can switch off each board in `search-and-apply/sources.md`. What you allow is your decision and your risk.
- **It uses your Claude plan**, and building an application uses the most. With a small plan: one kind of job, one run a day, and the setting `high` instead of `max` in `search-and-apply/config.md`.
- **No promise.** It cannot promise interviews or a job, and it gives no legal advice about permits or contracts.
- **It works only while your computer is on** and Claude is open.

## Your data

- Your documents, facts, applications, answers and contacts lie **in this folder on your computer**. This project has no server and no copy of them. `.gitignore` keeps them out of git, and `python scripts/doctor.py` warns you if one of them was added all the same.
- The project collects nothing: no telemetry, no account, no server.
- What Claude reads while it works goes to Anthropic, as in every session with Claude; your plan and your settings there decide what happens with it ([privacy settings](https://claude.ai/settings/data-privacy-controls)). If you connect Gmail, Claude can read your mail during a session.
- Employers get what you approved, nothing else.

## Back up

Say to Claude: "Make a backup of my Wayseeker data." Or type:

```
python scripts/setup/backup.py "D:/Backup/wayseeker-backup.zip"
```

It packs only your own files, not the programs. Keep the file in a place that only you can read: it holds your whole job search. If you use GitHub, make a **private** repository, clone it, and give its folder instead of a zip file; then commit and push there. To restore: set up Wayseeker again, unpack the backup into the new folder, and type `/setup`.

## Update

Say to Claude: "Update Wayseeker." It makes a backup, gets the new version, keeps your files and your list of job boards, and runs all checks. The steps stand in `SETUP.md`, "Later: a new version, another computer".

## Remove

1. If you had set fixed times: delete the task in the Claude app under **Scheduled**.
2. Disconnect Gmail and Calendar at https://claude.ai/customize/connectors, and take the extension out of the browser, if you do not use them for anything else.
3. Delete the folder. All your applications are in it, so make a backup first if you may need them.
4. Programs you no longer need: on Windows under Settings, Apps (MiKTeX, Git, Python, Chrome). On a Mac the folder `Library/TinyTeX` and on Linux `.TinyTeX` in your home folder; Python was inside the Wayseeker folder. `state/tmp/install.log` says what was installed.

## Other tools like Claude

Codex, Cursor, Gemini CLI and similar agents can use this folder too: `AGENTS.md` tells them how. The hooks run only in Claude Code, so there the agent itself has to run the two checks before every upload and every message.

## For the curious

- `RULEBOOK.md` holds all rules with their reasons, `knowledge/` the method and the guides, `example/` a finished application of an invented person.
- The scripts need only Python and one package (`pymupdf`). The tests run with `python -m unittest discover -s tests`, everything together with `python scripts/validation/run_all_checks.py`, on Windows, macOS and Linux at every change.
- Ideas and mistakes are welcome at https://github.com/HassanSultan50/wayseeker/issues. **Never put personal data there**: no CV, no employer, no name, no log with your paths.

MIT licence, see `LICENSE`. Wayseeker is an independent project. It is not made or endorsed by Anthropic, LinkedIn or any other company named here.
