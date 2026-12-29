# CV rules

> Read this in full before writing any `cv.tex` (Rules 88, 150). It holds for every occupation. Examples from single trades are examples, nothing more. The letter has its own guide: `knowledge/letter-guide.md`.

A CV has two readers. A machine looks for the advert's terms. A human looks for proof, for a few seconds. Every rule below serves one of them without annoying the other.

## 1. The advert's terms, in four tiers

Before writing, make `ats-terms.txt` in the pack: one term per line, `T1:` to `T4:` in front, `#` for comments.

| Tier | What | Examples |
|---|---|---|
| `T1` | The core: the job title, the main tasks, the tools and rules the job cannot be done without, the employer's exact name | bookkeeper, month-end closing, VAT returns · registered nurse, medication administration, triage · Python, REST APIs |
| `T2` | What makes this job different and most applicants miss | group consolidation · wound care · test automation in a hardware lab |
| `T3` | Every other tool, method and system the advert names, in its order | a payroll system, forklift licence, Power BI |
| `T4` | How they work: reporting to clients, shift work, own responsibility, English in the team | |

- Terms, never sentences. Write each one the way the advert writes it, British or American spelling included.
- An abbreviation stands once with its long form, in the language of the CV: "ERP (enterprise resource planning)". Then both forms are found. Not for words that everybody in that trade and country knows: an accountant in Portugal writes "IVA" and nothing behind it.
- A term belongs in the CV only when the person has the work behind it. A first-tier term without work behind it is a gap: it goes to `meta-data.md` and, as a question, to `profile-updates.md`.
- Terms count where a machine reads them: in the profile, in the skills section, inside the bullets. Never in tables, text boxes, pictures or columns.

`python scripts/validation/ats_keyword_check.py <cv.pdf> <ats-terms.txt>` says what is missing. Every first-tier term the person can prove must be there. The total is for information; do not chase it.

## 2. Proof, not a mirror

1. Sort the advert into **must-haves**, **differentiators** and **advantages**.
2. Write the **evidence map** in `jd.md`: requirement, best proof from the master CV with its section, strength (strong, partly, gap).
3. Choose the **three strongest proofs for this advert**. They lead the profile, the first role and the letter.
4. Put a term inside a result: "closed the books for three companies every month within four days", not the word "closing" in a list.
5. Never use the advert's sentences. Six words in a row that also stand in `posting.md` are rewritten. The person who reads the CV wrote those sentences.

## 3. Headings and their order

One list, in this order. A section with nothing in it is left out.

1. **Profile**
2. **Technical Skills** or **Skills**: the first for technical jobs, the second for all others. Both are right.
3. **Work Experience**
4. **Research Experience**: only for research jobs, which stand in section 4 of the master CV like every other job. In a lane that is close to research this section may stand before the work experience. A thesis is named as a thesis and stands under the projects or the education.
5. **Projects**
6. **Education**
7. **Licences and Certificates**: only real ones that the job asks for or that carry weight in the trade. When the advert demands one (nurse, electrician, driver, teacher), the section stands directly below the skills.
8. **Awards**: scholarships, grants, prizes
9. **Languages**

People at the start of their working life, or whose degree is the main requirement, put Education directly below the skills.

Never: "Additional Information", "Key Projects", "Selected Projects", "Notable Projects", "Relevant Projects", "References on request", a list of hobbies. Publications and referees only when the advert asks for them.

**A CV in another language** uses the usual headings of that language. The checks find the skills, the experience and the education by these names and know the usual ones of most European languages. Only when a check does not find a section, add its name to `search-and-apply/profile.json`, for example `"cv_headings": {"skills": ["Was ich kann"]}`; the known ones stay valid.

## 4. Form

- Copy `templates/cv-template.tex`. Change the text, not the preamble. Single column, A4 (fine in the USA and Canada too, printers fit it to their paper), 10 point, text left aligned. No icons, pictures, columns, coloured boxes.
- **One page** (`cv_max_pages` in `profile.json`). Too long: cut the weakest bullet or a project. Never a smaller font or narrower margins. Too short: it ends where the proof ends; do not fill.
- **Header**: name; headline; city and country, email, phone; links that help (LinkedIn, a portfolio). The city is where the person lives now, whatever the city of the job; moving is a sentence in the letter. No permit, language or availability lines, no birth date, no photo, no family status.
- **Headline**: the advert's job title, then up to three focus areas of this advert: `Payroll Specialist | Monthly Payroll, Employment Law and Reporting`. A title that the advert writes in two forms, such as `Contabilista Certificado(a)` or `Entwickler (m/w/d)`, stands in the one form the person uses. Ask once and note the answer in section 1 of the master CV; never guess it from the name.
- **Build** with `python scripts/build_pdf.py cvs/<company>/<role>/cv.tex`. It prints the number of pages and of lines past the margin: 1 and 0.
- Dates in one form in the whole CV: `Mar 2023 -- Aug 2025`, `Mar 2023 -- Present`. In another language the month is best a word of that language, short or full: `maalis 2023 -- elo 2025`. Figures are fine where they are usual: `3/2023 -- 8/2025`, `03.2023 -- 08.2025`.
- In LaTeX write `\&`, `\%`, `\#`, `\_` and `\$` for these signs. Letters with accents are typed as they are.

## 5. What stands in each section

- **Profile**, three or four lines. The first sentence names the role and three to five core skills. Then the strongest proof with its measure. Then the link to this employer; name the employer once, spelled exactly. No study mechanics, no grade averages, no adjectives about character.
- **Skills**, one to three lines, separated by commas, the most important for this advert first. Only what stands in the master CV. Groups with a bold name only when the advert needs them. No remarks such as "basic knowledge" in a heading.
- **Experience**, newest first. The job title is the one of section 4 of the master CV, in another language its plain translation. A licence or a protected title (chartered accountant, registered nurse, electrician) stands in its own section and never makes a job title bigger. The role closest to the advert gets up to six bullets, the others one to three, about eleven to thirteen in all. Each bullet at most two lines: what the person did, how, and what came of it or how large it was. The first bullet of the first role answers the first task of the advert (Rule 137). The order of the bullets follows the advert, not the calendar. One short line of context under a role is allowed ("Part-time beside studies").
- **Projects**, two or three, one bullet each, only when they prove something the roles do not.
- **Education**, one line per degree or training. Nothing about credits, courses or grades, unless the advert asks. A thesis or final project belongs to Projects when it proves something.
- **Languages**, one line with honest levels: "Finnish native, English C1, Swedish B1".

## 6. Wording

- Every bullet starts with a verb and says something that could be checked. No remarks beside the matter ("most of my work", "with nothing else changed").
- **A change is a percentage, a size is plain words** (Rule 153). "Cut the closing time by about a third." "Several hundred deliveries a day." Not the internal figure of an old employer. A number is never invented; when a real one is missing, ask the person in `profile-updates.md` and write the bullet without it.
- **Tell a result completely**: what was measured, where, by whom or with what, and what else changed, if something did. A result from a test system, one place or a short time says so in the same line. "Errors in the monthly report fell by about half after we changed the template and I checked the entries weekly" names both causes. "I cut errors by half" does not. An estimate says so once, in two or three words ("by my own estimate"); a remark that nobody else measured it is not added.
- **Say who did what** (Rule 149). "Built", "led" and "designed" only for what the person themselves built, led or designed. With others: "with a team of four", "took part in". What a tool, an AI assistant, a template or a bought service did is "set up", "used" or "checked".
- Tools the person works with are skills and stay. Names of products that only sit inside a result are replaced by what they do.
- Say the thing under the advert's name when the work is the same: "stock control" and "inventory management" are one task. When it is not the same, it is a neighbouring skill and is called what it was.
- Years never add up to more than the dates in the master CV.

## 7. Nothing missing, nothing invented

- No sentence that confesses (Rule 152.7). What the person does not have does not appear, or once, in the letter, as the direction in which they are growing.
- What does not stand in the master CV is not written, however likely it is (Rules 1, 91). The hook `facts_guard` compares every item of the skills section with the master CV, and every file of the pack with the never-claim list.
- Before you leave out a term of the advert for lack of proof, tell the person: "not claimed: X, Y; tell me if you have done this". Caution also costs jobs.
- No heading or line that lowers the person: "academic only", "basic", "some exposure to".

## 8. The text inside the PDF

A machine reads the text layer, not the picture. The template takes care of it (`cmap`, T1 fonts, real space characters). After building, look at the text once:

- the employer's name with its accents is whole;
- no two words run together, no word is broken in half;
- the email address and the phone number are readable;
- a term that is plainly in the PDF but reported missing is a sign of a broken text layer, not of a missing term.

## 9. Before you call it finished

1. One page, no line past the margin.
2. The headline carries the advert's title; the first sentence names the role.
3. The first bullet answers the first task.
4. All first-tier terms with proof are there.
5. No six words in a row from the advert.
6. Every number, employer, date and tool stands in the master CV.
7. No long dash, no placeholder, no banned phrase, no confession.
8. The named copy is identical to `cv.pdf`.
9. `python scripts/validation/validate_application.py cvs/<company>/<role>` says pass. Then the reviewer.
