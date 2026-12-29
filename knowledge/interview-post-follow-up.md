# After the interview

> For the skill `interview-prep` and the `email-handler`. Every message here is a draft that the person sends (Rules 42, 142, 158).

## 1. Within the hour

Write into `interviews/<company>/<role>/notes.md` while it is fresh: who was there, what they asked, what you answered, what they stressed twice, what you want to say better, every date and promise. The next round starts from these notes.

## 2. The thank-you, the same day or the next morning

To the person who led the talk; the others in copy if you have their addresses. 50 to 90 words:

1. Thanks for the time, with the name of the job.
2. One specific point out of the talk, and one sentence about it.
3. What you promised to send, if you did, attached or on its way.
4. The date they named for the next step.

> Hello Anna,
>
> thank you for the talk about the ward this morning. What you said about handing over between the shifts stayed with me: in my last ward we used one written page for it, and it saved us many phone calls. I would like to help with that. I have sent the two certificates to the address you gave me. I look forward to hearing from you by Friday.

No second application, no list of what you forgot to say. One correction is fine if an answer was wrong.

## 3. When to ask

| They said | Ask |
|---|---|
| a date | two working days after it |
| "soon", or nothing | after seven working days |
| nothing after your question | once more after another week, then close it in your mind and go on |

One or two sentences: "I wanted to ask where the process stands. I am still very interested in the job."

Write what comes next, with its day, into the field `next_action` of the tracker row ("ask Anna on Friday, 14 March"). The daily packet shows every running interview with this line. The status stays `interview` until there is an answer.

## 4. An offer

Say thank you, and say when you will answer. One or two days are normal. Do not agree on the phone. Get it in writing. Then look at:

- the employer in the contract (the company itself or an agency), permanent or for a time, trial period;
- pay, extra pay for shifts or overtime, when it is raised;
- hours, place, travel, remote days, holidays;
- pension, insurance, training, tools;
- notice period, and any clause about later work for others;
- the start, and what must be ready by then (permit, certificates, extracts from registers).

One question or one wish at a time, with a reason. Other processes that still run are told politely once the contract is signed, not before. The person decides; you prepare the comparison and the questions, and you give no legal advice. A union or a lawyer reads contracts.

## 5. A rejection

Thank them in two sentences. Ask for one thing: "What would have made my application stronger?" Say which kind of job they may think of you for. No arguing.

Then record it the same day (Rule 139): tracker, `state/rejections.md`, and one line in `state/learnings.md`. Waiting messages to that company are cancelled. After 30 days the company is open again for another job (Rule 138).

## 6. No answer at all

After the second question and another two weeks the row is closed: `python scripts/lib/tracker.py set --company "<c>" --position "<p>" --field outcome --value no_response`. It is not about you; many employers never write.
