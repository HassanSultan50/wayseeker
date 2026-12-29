# Setup, step by step

> For Claude, and for other coding agents. The person's own page is `START-HERE.md`. Follow this page from the first step that is still open. It works on Windows 10 and 11, macOS and Linux, and it may be interrupted anywhere: `state/setup.json` remembers what is finished, and `python scripts/setup/progress.py` shows it.

## How to do this

**The person** is often not a programmer and can have any occupation, in any country. Speak their language, in short, plain sentences. Say what you do and why, one thing at a time. Explain a technical word in five words or leave it out. Leave out names of files and commands, numbers of rules, and words of this page such as "lane", unless they have to type them. At most three questions in one message; a long list comes alone. Never paste long program output: say what it means.

**Their permission.** The first prompt of `README.md` allows you to install the programs of step 2 from their official sources and to accept their licence terms. If the person came another way and a program is missing, ask once for all of them together. Then go on without asking again.

**Not yours, whatever happens:** asking for, reading or typing a password or a one-time code; creating an account; accepting any other terms; typing a card, bank or identity number; switching off a virus scanner or another protection; going around the rules of a company computer.

**Nothing leaves the computer** during the setup: no application, no message, no email.

**Folders.** All commands start in the Wayseeker folder. A session that was opened in another folder jumps back there after each command, so write full paths then: `"<folder>/scripts/..."`.

**The word `python`.** Until step 3 is done it may mean nothing, or an old Python. Then write the full path that the installer prints in its last line; it also stands in `state/setup.json`, entry `python`. In PowerShell: `& "<path>" scripts/...`.

**After every step:** `python scripts/setup/progress.py done <number>`. It looks first whether the result is really there, and says what is missing.

| Step | What | How long, and who |
|---|---|---|
| 1 | look at the computer | a minute |
| 2 | install what is missing | 10 to 30 minutes, without the person |
| 3 | open Wayseeker in Claude | a minute, the person clicks |
| 4 | test with an invented person | a few minutes |
| 5 | connect mail, calendar, browser | 10 minutes, the person clicks |
| 6 | the talk about them and their wishes | 30 minutes together |
| 7 | the master CV, every line confirmed | 30 minutes together |
| 8 | the settings | 10 minutes |
| 9 | all checks | a few minutes |
| 10 | a first look at open jobs | 10 to 20 minutes |
| 11 | work at fixed times, if they want that | 5 minutes |

## Step 1. Look at the computer

Find out the system **before** you do anything else. In Bash: `uname -sm`. In PowerShell: `[Environment]::OSVersion.VersionString`.

| Answer | System | Installer |
|---|---|---|
| `Microsoft Windows ...`, or `MINGW...`, `MSYS...` | Windows | `scripts/setup/install_windows.ps1` |
| `Darwin ...` | macOS | `scripts/setup/install_mac.sh` |
| `Linux ...` | Linux. When `uname -r` contains `microsoft`, it runs inside Windows (WSL) | `scripts/setup/install_linux.sh` |
| anything else | | section "Another system" below |

Then look at the place of the folder. In OneDrive, Dropbox, iCloud Drive or Google Drive files get locked, and the person's data is copied to another computer all the time. Copy the folder to the home folder, for example `C:\Users\<name>\wayseeker`, and go on there. In WSL say at once that Claude cannot use the browser there, so that forms are filled in by hand; Wayseeker on Windows itself is the better way.

Tell the person in two sentences what kind of computer this is and what comes next.

## Step 2. Install what is missing

Say first: what comes (Python, a program that makes PDFs, Git, and Chrome when there is no Chrome or Edge), how much (up to 2 GB, 10 to 30 minutes), that these programs are free and that their licence terms are accepted with the installation, and that Windows may show **its own permission window** once or twice. They click Yes there; the window can hide behind others, then its sign blinks in the task bar.

| System | Command |
|---|---|
| Windows | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup/install_windows.ps1` |
| macOS | `sh scripts/setup/install_mac.sh` |
| Linux | `sh scripts/setup/install_linux.sh` |

With `-DryRun` (Windows) or `--dry-run` it only says what it would do.

- **Run it in the background**, because a command in the foreground is stopped after ten minutes. Look at its output now and then; the details stand in `state/tmp/install.log`. Never start it twice at the same time. In your report say only what its lines say: `there` was on the computer before, `installed` is new.
- While it runs, ask the person to look for their CV as a file (step 6).
- It installs only what is missing, into the person's own folders where that is possible, and may be repeated at any time.
- Install nothing by a second way beside it (Homebrew, an app store): then programs are there twice, and the checks look at the wrong one.

The last line decides:

| Last line | What to do |
|---|---|
| `RESULT: OK. Python for Claude: <path>` | go on |
| `RESULT: OK, RESTART NEEDED. ...` | go on; in step 3 the app has to be closed completely |
| `RESULT: NOT FINISHED. ...` | read the list "Not done", use the table "When something does not work", then start the installer again. After three tries say plainly what is missing and what the person can do |

"What only you can do" near the end is a list for the person: give it to them in your own words. The installer marks steps 1 and 2 as done itself.

## Step 3. Open Wayseeker in Claude

The safety checks (hooks), the word `python` and the commands such as `/search-and-apply` work only in a session that was started **in this folder, after the installation**. So this step is needed nearly always. Tell the person exactly this, in their language, with the real path:

1. Only after `RESTART NEEDED`: close the Claude app completely. On Windows: the small sign of Claude at the bottom right beside the clock, right-click, Quit. On a Mac: Cmd+Q. Then start it again.
2. In the app: Code, new session, Local, choose the folder `<path>`, and confirm that you trust it. Leave Worktree off.
3. Below the text box choose "Accept edits". Then Claude does not ask about every file; the safety checks stay on.
4. Type `/setup` and press Enter.

In a terminal: `cd <path>`, then `claude`, then `/setup`.

**In the new session, prove that it works:**

- `python --version` answers 3.10 or newer. If not: write the full path, as described above, and go on.
- `python scripts/setup/progress.py` runs without a question to the person. Does every command ask, or is it refused? Then the folder is not trusted yet: see "When something does not work".
- Try to write the file `state/hook-check.json` with the content `{}` with the Write tool. It must be refused with a text that contains `BLOCKED`. That is the proof that the safety checks run here, and the only one: a command that is refused for another reason says nothing about them.
- The file was written after all? Delete it and look: `python scripts/setup/enable_hooks.py --check`. Is this session really in the Wayseeker folder, and was the folder trusted? Repair that, then a new session. Do not go on without this proof.

`python scripts/setup/progress.py done 3`

## Step 4. Test everything with an invented person

1. `python scripts/doctor.py` looks at everything and makes two test PDFs; the first time this can take some minutes. `READY SO FAR` is right at this point. For each FAIL do what stands behind "What helps".
2. `python scripts/self_test.py` runs an application of the invented Sam Example through all checks, in a temporary copy. Nothing is sent.
3. `python scripts/build_pdf.py example/pack/cv.tex example/pack/cover_letter.tex`, and give the person links to the two PDFs beside these files: this is how an application looks here.

`python scripts/setup/progress.py done 4`

## Step 5. Connect mail, calendar and browser

All three are voluntary. The person signs in; you never see a password. Say in one sentence what each connection lets you do.

**Mail.** Ask which mail service they use for applications.

- *Gmail:* in the app click + beside the text box, Connectors (or Add connectors), choose Gmail, Connect, and sign in at Google. Or on the page https://claude.ai/customize/connectors. You can then find receipts and answers and put drafts into their mailbox. You never send: a safety check stops that. Look whether tools for searching mail are there now; if not, they come with the next session. Then `python scripts/setup/progress.py set mail gmail`.
- *Everything else* (Outlook, Hotmail, Yahoo, a mailbox at work): nothing to connect, and that is fine. Drafts stay as text files that they copy into their own mail, and they tell you when an answer came. `python scripts/setup/progress.py set mail none`. Never propose a new address or a forwarding rule.

**Calendar.** Google Calendar in the same way, only for interview dates: `python scripts/setup/progress.py set calendar google`, else `none`.

**Browser.** With the extension "Claude" you can read job pages that need a browser, and fill in forms while the person looks on.

1. Chrome or Edge: https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn, "Add", then sign in with the **same** Claude account.
2. In the desktop app allow Claude in Chrome in the settings when it asks. In a terminal: `/chrome`, or start with `claude --chrome`.
3. Prove it: open a harmless page, for example https://example.com, and read it. Then `python scripts/setup/progress.py set browser chrome`.

It does not work, or they do not want it: `python scripts/setup/progress.py set browser none` (or `builtin` for the browser inside the desktop app). Then you prepare everything, and they fill in and send each form themselves, with your list beside it. Keep to that in everything you say later.

`python scripts/setup/progress.py done 5`

## Step 6. The talk about the person and their wishes

**First** `python scripts/setup/progress.py files`. It makes the person's files from the templates and never touches one that is there already. **Write every answer into its file as soon as you have it**, then nothing is lost when the talk stops. An answer that is still missing keeps its `<...>`. If a file cannot be written, everything goes word for word into `state/tmp/setup-answers.md`; the next session is told to read it, and moves it into the files. Never ask the person to keep their answers themselves.

Seven small groups, one after the other, never all at once unless they ask for it, and at most three questions in one message. What stayed open comes back before the next group begins. Offer choices where you can, and give the example, so that they see how exact an answer should be. "I do not know" and "later" are good answers, except in the groups marked as needed.

**Group 1, needed: CV and direction.**
First `python scripts/setup/read_cv.py reference-docs`: perhaps they have put documents into that folder already. Then say what you found, and ask only for what is missing. Nothing there:
"Drop your CV into this window, or put it into the folder `reference-docs` and tell me. Older versions, certificates and the PDF of your LinkedIn profile help too. And in two sentences: what work are you looking for?" Give the full path of the folder on their computer.
*Example: "I do payroll and want to stay in it, but in a company with normal hours."*
The same command reads everything in the folder and says which pictures you look at yourself. A file that lies elsewhere: `python scripts/setup/read_cv.py "<file>" --out state/tmp/cv-1.txt`. The originals stay where and as they are. A passport, permit, bank or tax paper among them: leave it unread and say that it is not needed. What the CV says you do not ask again: read it out and ask whether it is still right. No CV at all: that is fine, step 7 is then a longer talk.

**Group 2, needed: name and contact.**
First name and last name as in the passport, and which is which; the email address they read every day; phone with country code; city and country. Street and postal code only if they like: some forms demand them. Addresses of LinkedIn and of a page of their own.
*Example: "First name Maria João, last name Silva Costa."*
Goes to `config.md`.

**Group 3, needed: the right to work.**
"May you work in <country> without the help of an employer? Until when? In which other countries?"
*Example: "Permanent permit, any employer. Nowhere else."*
Goes to `config.md` in their words, because it goes into forms like this. You give no legal advice; when they are not sure, they look at their card, and the answer stays open until then.

**Group 4, needed: the kind of job.**
One kind of job is a **lane**. Most people need one, some two. For each:

- the titles: propose six to ten that adverts in their country really use, in the languages of the adverts; they strike out and add;
- the level: what they are now, what is one step above, what is too far away;
- what they want to do all day, what is a good sign in an advert, what they never want;
- five to twenty employers they would like to work for.

*Example: "Payroll Specialist, Palkanlaskija. Not payroll for clients by the hour."*
Goes to `lanes.md` and `profile.json`.

**Group 5: place, time, money.**
First message: city and how far they travel every day; days at home; remote; places they would move to; full-time or part-time, permanent or not. Shifts, nights, weekends, travelling and a driving licence only where their work knows such things.
Second message: the lowest and the highest wish, per month or per year, before tax; the earliest start and the notice period. Propose one sentence for forms that ask for a wish without insisting on a number, for example "negotiable, depending on the tasks".
*Example: "3,200 to 3,700 euros a month. One month notice. Two days a week in the office are fine."*
They do not know what is usual? Look it up (statistics office, collective agreement), show the source, and let them decide. Goes to `config.md`.

**Group 6, needed: languages.**
Each language with an honest level, in words they understand: A2 simple things. B1 can follow a meeting when people speak slowly. B2 can do the job in it. C1 can write reports and discuss. Then: in which languages may applications be written? Only those they can work in. Goes to `profile.json` (`languages`) and `config.md`.

**Group 7, needed: what must never happen.**

- The present employer: no application, no message there, the name is never given to a recruiter. Also customers, former bosses, whole fields.
- What they can **not** do, in a message of its own: name eight to ten things that adverts in their field often ask for, and let them say yes, no or a little. Each no goes to `knowledge/never-claim.txt`. "A little": ask what exactly. A course or a trial at home is not experience.
- Questions about birth date, gender, origin, health: the table in `config.md` says "ask me" or "prefer not to say". They may change that. Tax, passport and bank numbers are never written down here.
- LinkedIn: "It does not allow programs that act for a member, and reading it with a program is against its terms too. It can limit or close an account for that. That is why everything with LinkedIn is off. Shall I read its job search in your browser all the same, slowly?" Only after a clear yes: in `search-and-apply/sources.md` set `Cadence` to `run` and `Status` to `browser` in the rows whose id begins with `linkedin_`. No, or not sure: nothing to do, they stay off, and the other job boards are enough to start. The modes `draft` and `live` are explained in Rule 166; do not advertise them.

The questions of `questions.md` (about yourself, why do you leave, a gap) may wait until a form asks them. If there is time, take the first three.

`python scripts/setup/progress.py done 6`

## Step 7. The master CV

`master-cv/master-cv-v1.md` holds every fact about the person once. Every application is built from it and from nothing else, so it is worth the half hour.

1. **Fill it from their CV**, section by section, and the licences and courses from their certificates: exact name, who gave it, when; no birth date and no identity number. Take facts, leave out praise such as "motivated team player". What an employer does comes from them or from the employer's page, never from the name. Section 4 needs this form, because the scripts read it: `### 4.1 <Job title> -- <Employer>`, then `- Dates: Mar 2024 -- Present`.
2. **Ask about each job**, three questions: What did you do most of the day? What is better because of your work, and how do you know? Who else was part of it?
   *Example: "On our test system the search took eight seconds, after my change one. I measured it myself."*
3. **Keep the size.** "Helped" stays "helped". What a colleague did is not theirs. A number stands there only when they can explain it; an estimate is called one. **Where it was measured stands in the same sentence**: on a test system, in one shop, over one month. Ask for it. A result from a test is never written as if it were so every day.
4. **Every skill needs a place** where they used it. In their old CV, but only from a tutorial? It leaves section 6, and when adverts ask for it often, it goes to `never-claim.txt`. A wish ("I would like to do more of that") and a tool they only moved away from are no skills either. The other way round, every "yes" from group 7 goes into section 6 with its place; no place known: ask.
5. **Dates that do not fit, two versions that differ, a gap:** ask, never smooth over. Work beside the studies and part-time work are named as what they were. When you add up years, say the full-time ones and the part-time ones apart: "2 years and 9 months full time, before that 1 year and 9 months part time".
6. **Confirm.** Show each section in the conversation, not the whole file, and ask: "Is every line true, and could you explain it in an interview?" Correct at once. What they are not sure about goes to section 13. Write into section 0 what they confirmed and when.
7. Take out lines of the template that stay empty.

`python scripts/setup/progress.py done 7` refuses while a `<...>` is left, and shows which jobs and how many years the scripts read. From now on the file changes only with the person's yes (`/update-profile`).

## Step 8. The settings

1. **`search-and-apply/profile.json`**, read by the scripts:

| Field | What to write |
|---|---|
| `candidate.file_name` | the name for the PDF files, plain letters and hyphens: `Maria-Silva` |
| `home` | `country` in English, `code` with two letters (`pt`), `city`, `timezone` such as `Europe/Lisbon` |
| `regions` | `home` first, then in the order in which remote jobs from there are welcome; only `home` when none are |
| `lanes` | for each lane a short `id`, a `name`, the `titles` of `lanes.md`, and `families`: one to three short words for the trade |
| `languages` | name and level: A1, A2, B1, B2, C1, C2 or native |
| `linkedin.mode` | `off`, unless they decided otherwise in their own words |
| `fit_floor`, `your_call_floor`, `cv_max_pages`, `schedule` | leave them as they are |

2. **`search-and-apply/sources.md`**: does the home country have its own table? If not, make one as section 3 of that file says; five to eight boards are enough. When no lane is about IT, switch off the rows marked "IT only". Then `python scripts/validation/sources_registry_check.py`.
3. **`search-and-apply/lanes.md`**: the level table, the three proofs from the master CV that lead, and the employers to watch with their career pages. Open each page once.
4. `python scripts/lib/settings.py` must end with `profile: ok`.
5. **Read it back** in about ten plain sentences: which jobs, where, for how much, what is never claimed, who is never contacted, and that every application and every message waits for their yes. Correct what is wrong.

`python scripts/setup/progress.py done 8` names what is still needed.

## Step 9. All checks

`python scripts/validation/run_all_checks.py`, then `python scripts/doctor.py`. A mistake in the person's files you repair with them. A mistake in the pipeline itself: table "When something does not work".

`python scripts/setup/progress.py done 9`

## Step 10. A first look at open jobs

Say: "Now I look for jobs for the first time. I read the job boards, judge what I find and show you a list. I build nothing and send nothing." Then `/search-and-apply look`.

Go through the list together: which would you really take, which not, and why? The answers correct titles, level and signs in `lanes.md`, titles also in `profile.json`. The floor of the fit stays where it is. When the list was poor, look once more.

`python scripts/setup/progress.py done 10`. Then offer the best way to understand everything: build one application for the job they like most, `/search-and-apply for <url>`. It takes about half an hour, sometimes more, and they can do something else meanwhile.

## Step 11. Work at fixed times

"Do you want me to look for new jobs by myself, for example on weekdays at half past seven? The computer has to be on and the app open. I only prepare; nothing is sent, and it uses part of your Claude plan."

- Yes: `scripts/schedule/README.md`, then `python scripts/setup/progress.py done 11`.
- No or later: `python scripts/setup/progress.py skip 11`. They can ask for it at any time.

## At the end

Tell them in a few sentences: what is ready, what is still open, and what they do from now on.

| They want | They type or say |
|---|---|
| new jobs found and applications prepared | `/search-and-apply` |
| to go through what is ready, and approve | `/search-and-apply review` |
| one certain job | `/search-and-apply for <address of the advert>` |
| to know where things stand | `/search-and-apply status`, or "what is waiting for me?" |
| new answers handled | `/check-responses` |
| to prepare an interview | `/interview-prep <company>` |
| to change facts or wishes | `/update-profile` |

And one piece of advice: a backup now and then (`README.md`, "Back up").

## When the person wants something else

| They say | What you answer |
|---|---|
| "Just apply to everything, I do not want to read it." | That does not exist here. The letter and the answers in free text are new for every job, and one look at them is what keeps wrong claims out of their name. It takes a few minutes. What helps: several applications can be approved in one sentence, and the list of the day starts with the most important one. |
| "Write that I speak fluent German, nobody checks that." | No: only true statements. The first interview question would show it. The honest level goes in, and jobs that do not need German come first. |
| "Send the messages for me." | You write them, they press Send. |
| "Here is my password." | Do not use it and do not repeat it. They sign in themselves, and should change a password they have shown. |
| "Can we skip the tests?" | They run by themselves and take a few minutes, and there is nothing to do for the person. They show that the safety checks stop what they should. |
| "Can we skip the questions?" | Yes, all but the needed groups. The rest is asked when a form wants it. |
| "Will somebody see that I am looking?" | Their files stay on this computer; what you read while you work goes to Anthropic, as in every conversation with Claude. Nothing goes to an employer without their yes, and nothing at all to the present one. |

## When something does not work

| What you see | What helps |
|---|---|
| The script may not run ("disabled on this system", group policy), or the computer belongs to a company or a school | Do not go around it. The person asks the IT department, or takes their own computer. |
| winget, the package program of Windows, is missing, old or blocked | Nothing to do. The installer takes Python, LaTeX and Chrome directly from their makers and checks their signatures. Only Git is left out then, and it is not needed. |
| A download fails again and again | Internet connection, VPN, company network, or a wrong clock. Try the address in the browser. |
| "Access denied", or a virus scanner removes a file | Say which file. The person allows it in their scanner or not; nothing is switched off. |
| LaTeX: the first PDF takes minutes | Normal: missing parts are fetched once. |
| LaTeX still fails after three tries | `state/tmp/install.log`, then by hand: https://miktex.org/download on Windows, https://tug.org/mactex/ on a Mac, the packages of the system on Linux. Then the installer again. |
| `python` means nothing in the new session | The app was not closed completely. Until then use the full path. |
| Every command asks for permission, or is refused | The folder was not trusted, or the session was opened in another folder. A new session in exactly this folder, yes to trust, then "Accept edits". Add no permission rules for that, and do not let the person type the commands. |
| The safety checks do not run | `python scripts/setup/enable_hooks.py`, then a new session in this folder. After moving the folder: the installer again. |
| The Gmail tools are not there | Connected with the same Claude account as the app? Then a new session. |
| Claude in Chrome does not answer | Is the browser open, the extension signed in with the same account, allowed in the app? Restart the browser. Not possible in WSL. |
| A script stops with an error of its own | Run it once more. Then the newest version (below). Still there: note the exact text; a report at https://github.com/HassanSultan50/wayseeker/issues helps everybody, **without** names, employers or anything from the person's files, and only when they agree. |

## Another system

Not Windows, macOS or a usual Linux? This is all that is needed; help to install it by hand:

1. Python 3.10 or newer, with the package `pymupdf` (and `tzdata` when the system has no time zones).
2. LaTeX with `pdflatex`, better also `xelatex`, and the packages geometry, iftex, cmap, lm, microtype, titlesec, enumitem, parskip, xcolor, hyperref, fontspec.
3. Git, if possible. Chrome, Edge or Chromium for the forms.

Then `python scripts/setup/enable_hooks.py`, `python scripts/doctor.py`, `python scripts/setup/progress.py done 1`, `python scripts/setup/progress.py done 2`, and on with step 3.

## Later: a new version, another computer

**A new version.** First a backup: `python scripts/setup/backup.py "<home folder>/wayseeker-backup.zip"`. Then:

- *With git:* `git status --short` shows what was changed here, usually only `search-and-apply/sources.md`. Keep it with `git -c user.name=me -c user.email=me@localhost commit -a -m "My changes"`, then `git -c user.name=me -c user.email=me@localhost pull --no-rebase --no-edit`. When both sides changed the list of boards: take the new one, then put back the person's own rows and what they set in `Cadence`, `Status` and `Checked`.
- *Without git:* download https://github.com/HassanSultan50/wayseeker/archive/refs/heads/main.zip, unpack it beside this folder, and copy everything over this folder **except** `search-and-apply/sources.md`: there you add the new rows by hand. The new version holds no personal file, so none is overwritten.

Claude Code asks the person before parts of the pipeline change; they allow it. Then the installer again, `python scripts/self_test.py`, `python scripts/validation/run_all_checks.py`, and a new session.

**Another computer, or after a loss.** Get Wayseeker with the first prompt. When step 2 is through, unpack the backup into the new folder, `python -m zipfile -e "<backup file>" "<folder>"`; it replaces files of the same name. Then `python scripts/setup/progress.py`: steps 1 to 5 are open again, because they belong to this computer; the facts, the settings and the applications are there.
