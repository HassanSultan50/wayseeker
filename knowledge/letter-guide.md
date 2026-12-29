# Letter guide

> For every `cover_letter.tex` (Rules 152.5 to 152.7, 153, 155). Read it before writing. The CV has its own rules: `knowledge/cv-rules.md`.

The CV shows that the person can do the job. The letter shows who is talking, that they looked at this employer, and how they think about the work. If a sentence would fit another company, it does not belong here.

## 1. The language

- The language of the advert, when the person writes and works in that language (`languages` in `profile.json`, and the row "Languages for applications" in `config.md`).
- Otherwise English, when the advert is in English or says that English is fine.
- Otherwise the job fails the language gate and there is no letter (Rule 136).

CV and letter are in the same language. A translation must read as if it had been written in that language: short sentences, the usual words of the trade, the usual form of address of that country. When you are not sure about a phrase, show it to the person.

## 2. The shape

One page, 250 to 420 words, from `templates/letter-template.tex`. Short and true is better than full: a sentence that only makes it longer goes. Date, employer with the named contact, a bold line `Re: <job title as the advert writes it>, <city> (<type>)`, greeting, then:

| Paragraph | What it says | Length |
|---|---|---|
| 1. **Who** | The person's name, what they are by trade or training, how long they have done it, and which job they apply for | 2 or 3 sentences |
| 2. **Why this employer** | One true, specific thing this employer builds, sells or does, from a page opened for this letter, and why that is the work the person wants to do | 2 to 4 |
| 3. **The best proof** | The most relevant thing they did, told as a short story: the problem, what they did, what came of it | 3 to 5 |
| 4. **How they work** | The way they work, or the second story, with one example | 3 or 4 |
| 5. **The first weeks**, only when a fact carries it | Where they would start and why, out of something they did in the same situation before, or said about this job. An expectation, never a fact about the employer. No such fact: leave this paragraph out. A plan that nobody voiced is invented | 2 to 4 |
| 6. **Practical** | What they want to learn next, once, and only when they have said it; the right to work, when they can start, moving in half a sentence if the city is another one | 2 or 3 |
| 7. **Last line** | One plain sentence that offers a talk | 1 |

Then the sign-off and the name.

## 3. The first paragraph

Plain words, in the order in which one introduces oneself at a door:

> My name is Sam Example. I am a payroll specialist with four years in two manufacturing companies, and I hold a diploma in accounting. I am applying for the payroll job in your team in Turku.

Not "I am writing to apply for the position of". Not a sentence about what the employer is looking for: everybody else read the same advert. Not a compliment.

## 4. The second paragraph

The fact comes from the page you noted in `knowledge/company-<company>.md`, and you opened it for this letter. Good facts: a product and who uses it, a new building, a merger that puts two systems side by side, a service with a special client group, a public report. Then one sentence why this is interesting work for this person, true and checked against what the master CV says about them.

Weak: "Your company is a leading and innovative player." Strong: "You took over the payroll of three subsidiaries this year, so three sets of pay rules now meet in one system. Bringing such rules together without a wrong payslip is the part of my work I like best."

If nothing connects honestly, an exact observation about their work is enough.

**Wishes, reasons, feelings, habits and lessons learned are facts too.** They stand in the master CV or in `search-and-apply/questions.md`, or the person said them about this job. Otherwise ask, or leave them out. "I want to go deeper into budgeting", "your training was a good reason for me" or "many clients taught me to keep deadlines", from somebody who never said so, is invented, and the interviewer will ask about it.

**No page of the employer to open?** An agency hides the name, a small firm has no site, the advert came as text. Then the fact comes from the advert, in your own words, and `meta-data.md` names this as a weakness.

## 5. The story

One situation, not a list. What was the problem, what did the person do, what happened. The result in percent or in plain words, complete: what was measured, where, by whom, and what else changed, if something did (Rule 153). "On our test system" stays in the sentence. "Nothing else changed at the same time" sounds like a defence and stays out. With others: say so (Rule 149). Facts only from the master CV. Do not repeat a sentence of the CV.

## 6. Tone

- Short sentences. The words the person would use when talking.
- No general truths ("People who use a tool every day notice at once when it is slow"). Every sentence is about this person or this employer.
- Nothing that can be read as work for this employer: not "I have worked on the workflows in GitHub Actions", but "at my present company I moved nine workflows to GitHub Actions".
- Modest: "I think I can help with", "I would like to learn". In many countries, the Nordic ones among them, praise of oneself works against the writer.
- No banned phrase (Rule 152.6), no long dash (Rule 2), no confession (Rule 152.7), no sentence out of the advert.
- The product names of tools stand in the CV. In the letter say what was done with them, except for the one or two tools the job is about.
- One name for one thing, all the way through.

## 7. Practical points

- Address a named person when the advert or the team page names one; otherwise the team: "Dear <Company> team,".
- The right to work in one clause, only when it is a real question for this employer and only as it stands in `config.md`.
- Salary only when the advert asks for it in the letter, exactly as in `config.md`.
- When a form has a text field and no upload for the letter: paste the approved text from the greeting to the name, without date, address block and `Re:` line. Look at the line breaks afterwards.
- Some forms ask for "a few words" instead of a letter. That text stands in `form-answers.md`, is written in the same way (who, why here, best proof) and is approved with the pack.

## 8. Before you call it finished

1. One page, 250 to 420 words, no line past the margin (`python scripts/build_pdf.py cvs/<company>/<role>/cover_letter.tex`).
2. The first sentence says who the person is.
3. The second paragraph would be wrong for any other employer.
4. Every fact stands in the master CV or on the page you opened, and every wish, plan and reason was said by the person.
5. No six words in a row from the advert.
6. Employer, job title and contact are spelled exactly.
7. Read it aloud. What sounds written is said more simply.
