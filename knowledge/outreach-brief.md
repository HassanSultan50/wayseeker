# Outreach brief: whom to write to, what, and when

> For every email, LinkedIn message and follow-up (Rules 33, 36, 41, 46, 52, 80, 84, 109, 111, 134, 142, 146, 147, 157, 158, 166). The texts are drafts until the person approves the exact words. No agent answers for them.

A message starts a conversation with one human being about one thing. It is not an application, not a CV and not a mailing.

## 1. Whom

In this order: the person who wrote the hiring post; the contact named in the advert; the hiring manager or team lead; a colleague in the same team; a recruiter only when the advert names them. Not HR in general, they send everybody to the portal (guidance 40). Not a general address (Rule 33).

Before you write to anybody:

1. `interviews/<company>/` exists? Then everybody there knows the person: read it, no introduction (Rule 84).
2. `python scripts/lib/connections.py check-contact --name "<First Last>" --company "<company>"` (or `--url "<profile address>"`), and the tracker. Contacted before: stop, unless it is the one follow-up or an open thread (Rule 46).
3. Read everything that was written to and from this company and this person, sent messages included (Rules 52, 147).
4. Is the address found or given, not guessed (Rule 134)? Otherwise LinkedIn or the phone number in the advert.

One person per job. A second one only when the person asks for it.

## 2. The email

50 to 90 words, greeting and signature not counted, prose, no attachment, no list (Rules 36, 41, 81). Five parts:

1. **Who**: name and trade in one sentence.
2. **What they can**: one plain line with about five skills that the advert names and the master CV supports.
3. **One specific thing about their work**, from a page or post you opened.
4. **One thing the person did** that fits it, with its result.
5. **One question** that leads on: a short call, who leads the hiring for this job, what the first months look like.

Then name, phone, email on three lines. "I applied" only when the tracker says so (Rule 80).

> Hello Maija Meikäläinen,
>
> my name is Sam Example and I am a payroll specialist. I work with monthly payroll, collective agreements, absence reports, reconciliation and Excel. I read that your home care team records its hours at the client's door, and payroll has them the same evening. Last year I compared every payslip of two sites when the system changed, and the first month closed without a wrong payment. I have applied for the payroll job in Turku. May I call you this week to hear how the work is shared?

## 3. The subject line (Rule 146)

Four to seven words, under 50 characters, with one name in it: their product, site, project, team or news. Never used in the last 60 days. Patterns that work:

| Pattern | Example |
|---|---|
| thing + angle | `Payroll move at the Turku site` |
| their news | `Your new warehouse in Vantaa` |
| a real question | `Who tests the Aurora release?` |
| their text + detail | `Your post on night shifts` |

Banned openings and words stand in Rule 146. If the subject could stand above a hundred other emails, write another one.

## 4. LinkedIn

- **The request goes without a note.** Many accounts have only a few notes a month, and a request without one is normal. If the person wants a note: at most 290 characters, one name out of their work, the intent, one question (Rules 9, 109).
- **The opener after acceptance** is the real message, 50 to 90 words: thanks in two words at most; who the person is in one clause; the role by name; one specific line about their work; the question to learn more about the role and the team, or a short call.
- Then the conversation is the person's. You draft, they send (Rule 42).
- What the agent may do on LinkedIn depends on `linkedin.mode` and the caps (Rule 166, `.claude/agents/connection-agent.md`).

## 5. Which situation is it?

| Situation | Opening | Question |
|---|---|---|
| Accepted request | who I am, the role you posted | how the team works, a short call |
| Before applying | who I am, the thing about their work | whether my background fits what they need |
| Right after applying | who I am, I applied for X | ten minutes to hear about the first months |
| Reply in an open thread | answer their question first, no introduction | the next step they offered |
| Follow-up on the date | one sentence back to the first message, one new thing | where the process stands |
| Rejection | thanks, one sentence what was good | to be thought of for a named kind of job |
| After an interview | thanks, one point out of the talk | nothing, or the date they named |

- "Please send your application": send it through the way they named, then two sentences: it is sent, and thanks. Do not ask for more in the same message.
- Somebody who knows the person is never told again who they are.

## 6. When

- Emails Tuesday to Thursday between 7 and 10 in the morning where the reader lives, unless a deadline is near.
- LinkedIn on weekdays between 7:00 and 18:00 in the home time zone (`linkedin.window`).
- One follow-up on `followup_due`, to the same person. 14 days of silence after it closes the row (Rule 111).

## 7. Tone

Modest and direct (152.6). Human sentences the person would really say. No "I came across your profile", no "I hope this finds you well", no praise, no idioms, no long dashes, no confession, nothing copied from an earlier message. If the text would work for another company with the name exchanged, start again.

## 8. The way out (Rule 158)

1. The body alone, exactly as it will be sent, in `state/connections-drafts/<company>-<name>.md`.
2. Check it:
   - LinkedIn: `python scripts/validation/validate_outreach.py --kind linkedin --to "<First Last>" --company <company> --body-file <file>`
   - Email: `python scripts/validation/validate_outreach.py --kind email --to <address> --subject "<subject>" --company <company> --body-file <file>`
   - `--followup` for the one follow-up and for an answer in an open thread; `--warm` when the company knows the person already, after an interview or an answer (then up to 160 words); `--formal` for an address the advert names for applications; `--note` for the note of a LinkedIn request.
   - A fail is repaired. A warning is read and decided: the check knows words, not meaning.
3. Show the person the exact text and the subject. In a live session: in the conversation. In a scheduled run: `python scripts/validation/outreach_gate.py propose <review.json> --note "<what and when>"`, and it appears in section H of the packet.
4. Their words of approval: `python scripts/validation/outreach_gate.py approve <review.json> --user-approved "<their words>"`. A changed word means steps 1 to 4 again.
5. Email: create a draft in their mailbox with exactly this text, and tell them it is there. They press Send. Without a connected mailbox: `knowledge/shortlist-method.md`, section "Mail: connected or not".
   LinkedIn: in `live` mode the `connection-agent` sends the approved opener; otherwise the person sends it.
6. Record it: `contact_made` on the tracker row, or the state in the ledger. Only after it was really sent.

## 9. Learn

Before writing read `state/learnings.md`. After every reply one line: what was written, to whom, what came back, what to keep or change (Rule 38). Three messages in a row without an answer: look at the first sentence and the question, not at the number of messages.
