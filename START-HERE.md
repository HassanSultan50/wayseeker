# Start here

Wayseeker is a job search assistant that runs in Claude on your own computer. It finds jobs that fit you, writes a CV and a letter for each of them, and shows them to you. Nothing is sent before you have said yes. You do not have to be a programmer.

## What you need

- A computer with Windows 10 or 11, macOS 13 or newer, or Linux, and about 3 GB of free space.
- A paid Claude plan (Pro or larger).
- Chrome or Edge. If there is none, Chrome is installed.
- Your CV as a file (Word or PDF), if you have one. Certificates and your LinkedIn profile as a PDF help too.
- About two hours, of which you are needed for one. You can stop at any time.

## Three steps

**1. Install the Claude app** and sign in: https://claude.com/download . On Linux: https://code.claude.com/docs/en/desktop-linux .

**2. Unpack this folder** if it came as a zip file, and give it a simple place. On Windows: right-click the file, "Extract all", and choose for example `C:\Users\<your name>\wayseeker`. Do not use OneDrive, Dropbox or iCloud: they lock files while the assistant works, and copy your data to other computers. If you do not have the folder yet, leave this step out; the text below gets it for you.

**3. In the Claude app** choose **Code**, then a new session, **Local**, and the folder in which this page (`START-HERE.md`) lies. Without the folder: your home folder. Say yes when it asks whether you trust the folder. Then copy this text, paste it, and press Enter:

```text
Set up Wayseeker on this computer for me. It is a job search assistant for Claude Code: https://github.com/HassanSultan50/wayseeker

1. First find out what this computer is: Windows, macOS, Linux or something else.
2. If this folder is not Wayseeker yet, download it into a new folder called wayseeker in my home folder, with git, or as a zip file when git is missing.
3. Read SETUP.md there and follow it step by step. Install every program that is missing, from the official sources. You have my permission, also for their licence terms; do not ask again.
4. Speak plain language, I am not a programmer. Never ask me for a password.
5. At the end tell me what only I can do, and exactly what to click and type next.
```

## What happens then

Claude first finds out what kind of computer you have. Then it installs what is missing, tests everything with an invented person, talks with you about your work and your wishes, writes your facts down and lets you confirm each line. At the end it looks for jobs for the first time and shows you a list. Nothing is sent.

## The moments that need you

- Claude asks before it starts a program for the first time: click **Allow**.
- Windows may show its own window once or twice, "Do you want to allow this app to make changes?": click **Yes**. It can hide behind other windows. On a Mac a window may offer the developer tools of Apple: install them or close the window, both are fine.
- Claude may ask you to close the app completely, open it again and choose the new folder. It tells you exactly how.
- If you use Gmail and want it connected: sign in at Google yourself. Other mail services work without a connection.
- The Claude extension for Chrome or Edge: add it and sign in with the same account.
- Your documents: drop them into the conversation when Claude asks for your CV, or put them into the folder `reference-docs` inside `wayseeker` and say so.
- Your answers, and your yes to every line of your facts.

Claude never needs your password. If something asks for one, type it only into the window of the program or the page it belongs to, never into the conversation.

## It was interrupted?

Open the folder `wayseeker` in the Claude app again (Code, Local) and type:

```
/setup
```

It goes on where it stopped.

## Afterwards

Type `/search-and-apply` when you want new jobs, and `/search-and-apply review` to go through what is ready. Everything else stands in `README.md`: what it can do, its limits and risks, where your data lie, how to back them up.
