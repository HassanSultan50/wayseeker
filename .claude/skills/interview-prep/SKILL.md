---
name: interview-prep
description: "Prepares the person for an interview at one company: who they will meet, what the company does and needs, answers from the person's real work, questions to ask, salary with sources, a one-page sheet for the day. Afterwards: notes, thank-you draft, next steps. Use when an invitation came, or the person says: I have an interview, prepare me, practise with me, how did it go."
argument-hint: "[company] [role] [round]"
user-invocable: true
---

# Interview preparation

An interview is the measure of this whole system. Take the time.

From the moment there is an invitation, the company is warm (Rules 84, 145): no cold message to anybody there, no other application there, until the process is over.

## 1. Set up

1. The tracker row to `interview`: `python scripts/lib/tracker.py set --company "<c>" --position "<p>" --field status --value interview`.
2. The folder `interviews/<company>/<role>/`. Everything about this process goes there.
3. The date in the calendar, if it is connected: time, time zone, link or address, names. Ask before you create an entry.
4. Read: `posting.md`, both PDFs of the pack, `meta-data.md` with the weakest point, `career.md`, `knowledge/company-<company>.md`, all messages with the company, `master-cv/master-cv-v1.md`, and the four files `knowledge/interview-behavioral-best-practices.md`, `knowledge/interview-hr-best-practices.md`, `knowledge/interview-questions-to-ask.md`, `knowledge/interview-post-follow-up.md`.

## 2. Find out

One page after the other, sources written beside each fact, nothing about private life.

- **The company**: what it does and earns with, what is new this year, what is difficult now, words they use.
- **The people**: job, what they answer for, talks or articles about their work. What will each of them want to know?
- **The job**: what must be better after half a year? Which three things of the advert will they test, and how?
- **The form**: phone, video, on site, test, how long, which language, who.
- **Pay**: `knowledge/interview-hr-best-practices.md` section 5, with sources and dates.

What you cannot find you name as open; the person can ask it.

## 3. Write `interviews/<company>/<role>/prep.md`

1. **The one-page sheet**, on top: date, way, names with one line each; the three proofs that fit this job best; the sentence for "tell me about yourself"; the sentence for "why us"; the salary; three questions to ask.
2. **Their probable questions** with an answer in key words, each from the master CV with its section: about the work, about behaviour (STAR), the standard ones.
3. **The hard questions**: the weakest point of the application first. The true answer, one sentence, then forward. What the person has not done is said as that (Rule 152.7).
4. **The work itself**: what a specialist will ask in detail about every line of the CV. Can the person explain it? Where not, it is better to know now.
5. **Questions to ask**, five, with the reason.
6. **The day**: way and time, papers, what to have on the table, phone number if the line breaks.

Rules for all answers: only what the master CV or the person says (Rules 1, 91). Who did what (Rule 149). Never an invented story. In the person's words; short; to be spoken, not read.

## 4. Practise

Offer it: you ask one question at a time as the interviewer would, wait for the answer, then say what was strong, what was missing, how to make it shorter. Five to eight questions are enough. When the interview is in another language, practise in that language.

## 5. Afterwards

1. Ask the person right after it: who was there, what was asked, what went well, what did not, what was agreed. Write `interviews/<company>/<role>/notes.md`.
2. The thank-you draft by `knowledge/interview-post-follow-up.md`, through the gate of Rule 158. The person sends it.
3. What comes next, with its day, into `next_action` of the tracker row; the daily packet shows it for every running interview.
4. New true facts that came up go to `profile-updates.md`.
5. One lesson to `state/learnings.md`.

A second round gets its own section in the same file and starts from the notes of the first.
