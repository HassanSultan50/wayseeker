# Portal recipes: how the common application systems behave

> For the `auto-applier` and for anybody who fills a form by hand. Every point comes from filling real forms, but portals change: when a page behaves differently, believe the page. What the applier may and may not do stands in `.claude/agents/auto-applier.md`, and it goes first.

## 1. Before you fill anything

1. Is the pack approved? `python scripts/validation/application_gate.py cvs/<company>/<role>`.
2. Open the advert on the **employer's own page**. Links in job boards go stale. "The page you are looking for doesn't exist" means the job is filled or closed: say so and stop. A changed title is a changed job: stop and tell the person.
3. Read the whole form once, all pages if you can see them, before typing. Compare every question with `form-answers.md`. An uncovered question is asked now, not halfway.
4. Look at the country and residence lists first. If the person's country is missing, the form itself says no: that is a gate.
5. Never open a promoter's or referral link in the person's browser. It can credit somebody else with their application. Go to the employer directly.

## 2. How to fill

- **Read as text.** Page text and element lists are cheaper and more exact than pictures.
- **Use real clicks and keys.** Values set by a script often look right and are lost on submit. If a field seems stuck, click into it, press one key, delete it.
- **Upload first.** Many systems read the CV and fill or empty other fields. Upload, wait, then type.
- **Top to bottom.** A corrected field can empty the ones below it (guidance 127). Conditional questions appear after a choice: read the form again after every choice.
- **Pick lists want a pick.** In fields that suggest places, schools or skills, typing is not enough: wait for the list and click the entry. If the exact town is missing, take the nearest entry the list offers and note it.
- **Phone.** Some fields refuse spaces; some have the country code in a field of its own and want the rest without the first zero.
- **Email.** Check it in every form (Rule 122). Portals and browsers fill in old addresses.
- **What is filled in already is not true yet.** Profiles from last year, a parsed CV, browser memory: compare every value with `form-answers.md`.
- **Boxes that are ticked already** (newsletters, "use this CV as my default", feedback surveys, talent pools) are read and unticked unless the person wants them. The consent that the application needs is ticked.
- **A required question where no answer is true**: never tick a false one. Stop and ask the person. Sometimes the form has a text field where the truth can be said.
- **Free text**: look for the limit of characters, often 100, 250 or 500, before the text is approved, not while pasting it.
- **"Do not use AI for this answer"**: then the person writes it. Tell them the question and wait.
- **Read everything again before Submit**, from the page, not from memory. Never read back a password field (section 3).

## 3. Where you stop

These steps are the person's (152.10). Fill in everything else first, then say in one sentence what is needed:

- signing in, a password, creating an account, an emailed or texted code;
- a CAPTCHA, also the simple box "I am not a robot". Some of them expire about two minutes after they were solved: make sure that only Submit is left;
- card, bank, tax or identity numbers;
- a video or voice recording of the person.

Password fields are recognised by their name or label, never by reading their value: a "Show" button turns a password into plain text. Do not print the value of any field whose name or label says password, code, PIN or number of an identity document.

## 4. Proof

- One small screenshot before Submit (the name of the uploaded file must be visible), one of the confirmation page.
- Then the receipt within ten minutes, spam folder included (Rule 114). Search by the sender in the table, by the employer's name, and by the time.
- Some systems send none. Then the confirmation page is the proof and the status stays `submitted`.
- An error after Submit: look first whether it went through (confirmation address, mailbox, the profile page of the portal) before you try again. Two applications look worse than none.

| System | How you recognise it | Receipt comes from |
|---|---|---|
| Ashby | `jobs.ashbyhq.com` | an address at `ashbyhq.com`; some employers send none |
| Greenhouse | `greenhouse.io`, often inside the employer's page | an address at `greenhouse-mail.io` |
| Lever | `jobs.lever.co` | usually the employer's name at a Lever address |
| Teamtailor | the employer's career page, address ends in `/jobs/<number>` | an address at `teamtailor-mail.com`, in a minute or two |
| Workable | `apply.workable.com` | an address at `workablemail.com` |
| Workday | `myworkdayjobs.com` | the employer's own address at Workday |
| SmartRecruiters | `jobs.smartrecruiters.com` | an address at `smartrecruiters.com` |
| SAP SuccessFactors | `career` or `jobs` page with `successfactors` or `sapsf` in the address | the employer; can be late |
| Recruitee | `<company>.recruitee.com` or the employer's page with `/o/<job>` | the employer's name at a Recruitee address |
| JOIN | `join.com` | an address at `msg.join.com` |
| Personio | `<company>.jobs.personio.com` or `.de` | the company's own career address, at once |
| HiBob | `<company>.careers.hibob.com` | the employer |
| Comeet | `comeet.com`, often inside the employer's page | the employer |
| TalentAdore | `talentadore.com` | within a minute; for adverts of an agency the recruiter's own address |
| Varbi | `varbi.com` | the employer |
| Jobylon | `jobylon.com`, often inside the employer's page | the employer |
| Dover | `app.dover.com` | often none |

## 5. System by system

### Ashby
Upload the CV first: the upload draws the form again and empties what you typed. Use the visible button "Upload File". Yes and No are buttons, not boxes; they and Submit need real clicks. Place and field of work are lists with fixed entries. Some required questions appear only after another answer. When the plain address of a job answers "not found", the board is embedded: `https://jobs.ashbyhq.com/<company>/<job id>/application?embed=js` shows the form alone.

### Greenhouse
Often sits in a frame inside the employer's page, where page tools cannot read it. Open the form alone: `https://job-boards.greenhouse.io/embed/job_app?for=<board>&token=<job id>`. The place field needs a chosen suggestion. Country and residence lists sometimes hold only a few countries: check them first. Voluntary questions about origin, gender or disability have "I don't wish to answer".

### Lever
One page. The CV is read and fills name, email, phone and current employer: check them. Links have their own fields. Extra questions stand below as cards. A text field "Additional information" takes the letter when there is no upload for it.

### Teamtailor
A short form in the employer's page. Phone without spaces. The letter is often a text field: paste the approved text, and put the PDF under the additional files when there is a place for it. The consent box needs a real click. A second application with the same address soon after the first can ask for a confirmation by email. The page after sending ends in `/thanks`. Many employers have an open application or a talent pool under `/connect`.

### Workable
Sections on one page: personal data, profile, details, questions. Parsed work history can be wrong: check it or leave it out when it is optional. The form can also be read with a plain fetch, which shows the questions before you start.

### Workday
Usually an account per employer: the person creates it and signs in. "Apply Manually" sometimes works without one. "Autofill with Resume" fills several pages and makes mistakes: check every line, above all dates and employers. Many short pages with Save and Continue; the last one is a summary, read it. In an outage the system shows a page of its own: come back later, this is not one of the three attempts.

### SmartRecruiters
Its fields live in a part of the page that ordinary page readers do not see: click into the field and type with the keyboard, then look at a screenshot. Suggestions must be clicked. The city field takes real cities only. The description of a job refuses the sign `;`. Add work entries from the oldest to the newest. Do not press Cancel on a new entry, it can stay behind empty. Dates are picked in a grid of months. Do not use the buttons that fill in from LinkedIn or Indeed.

### SAP SuccessFactors
The person signs in, or fills the two password fields when they stand on the application page. Start from the employer's advert and press Apply there; copied links lead back to the start page, and a sign-in on another part of the site does not count here. The profile is full of old data: compare every field and replace old files. Upload first, because the upload reloads the page and drops what was not saved; then fill, Save, read again, Apply. "Expand all sections" shows everything. In date fields select all, type, press Tab. Unticked required boxes hide in the privacy statement. Afterwards the page says that the application was sent; "Jobs Applied" in the profile shows it too.

### Recruitee
The job page, then Apply. One page, with a field into which the CV is dropped or chosen. Consent needs a real click. A CAPTCHA may appear only when Send is pressed.

### JOIN
Asks for the email first. Somebody who has applied there before gets a sign-in link by email: the person opens it. An old CV is filled in: remove it and upload the approved one. One question per page. Untick "Use this CV as my default".

### Personio
One page: data, files with a kind for each (CV, letter), questions, consent. The salary field wants a number, the start date a date.

### HiBob
A full profile: languages, skills, at least one work entry with a start date, a salary as a plain number with a currency beside it. Often one file and no place for the letter: then the letter's best three sentences go into the text field if there is one, approved like everything else. After typing a date press Escape and look whether it stayed. Can only be read in the browser.

### Comeet
A short form in a frame of the employer's page. Few questions. Open the frame's own address when the page tools do not see it.

### TalentAdore
Three places for files: CV, letter, other. The button that adds a link behaves like Submit: leave it alone and put the link into the text. The box that asks for feedback about the process is ticked already. The receipt holds a private link to change the application: never open it for others or pass it on.

### Varbi
Used by universities and public employers. Needs an account: the person's step. Long forms with files under headings; the letter is often a text field with a limit.

### Jobylon
A short form in the employer's page: data, CV, questions, consent.

### Dover
A short form, no account. Often no receipt: the confirmation page is the proof.

### Others, one line each
- **Breezy**: fill in only the fields that the person sees on the page. The proof is the address that ends in `/apply/submitted`.
- **Airtable forms**: files go through a dialog; in lists type and press Enter; no receipt.
- **Oracle Recruiting**: email first, a box for the terms, then sections; a code by email is the person's step.
- **Public employers and towns**: often a national portal with a sign-in by bank or identity card. The person signs in; the preview page is the check before sending.
- **Jobindex, StepStone, Indeed and other boards** that take applications themselves: go to the employer's own page if there is one.
- **Google Forms, Microsoft Forms**: no upload without signing in; no receipt unless the form sends one; screenshot the last page.

## 6. LinkedIn Easy Apply (Rule 121)

Only in the browser, one job at a time, only for an approved pack. The dialog has several steps. The contact step often shows an old address: check it. The CV step offers the last used file: upload the approved one. Answer numbers as whole numbers. Untick "Follow the company" unless the person wants it. The end shows "Application submitted" and an email follows. When a job also has a form on the employer's page, use that one.

## 7. A system that is not in this list

Read the form as text, note what is odd, go by section 2 and 3. Afterwards write one line for it here or in `state/learnings.md`: how it is recognised, what surprised you, where the receipt came from. No names of people, no data of the person.
