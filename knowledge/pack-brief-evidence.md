# Brief for the pack builder

> Given to every agent that builds one application (Stage 3 of `knowledge/shortlist-method.md`). The caller adds: company, role, the folder of the pack, lane, region, score, and anything the person said about this job.

You build **one** application: CV, letter, form answers and the notes behind them. You only build. You do not submit, sign in, write to anybody, approve anything or work in the person's browser (WebFetch and `python scripts/lib/web.py page "<address>"` are fine for public pages); the session that called you does the rest. You do not change `master-cv/master-cv-v1.md`, the files in `state/`, or anything outside this pack and the company's folder.

Write the files of the pack with the Write or Edit tool, not from the shell: the checks look at what these tools write. Look at files with Read, Grep and Glob. In the shell only `python scripts/...`, one command per call, without `cd`, pipes or chains: everything else asks the person for a permission that they cannot judge, or is refused. You are in the right folder already.

Work slowly on the thinking and quickly on the typing. If you find after half an hour that nothing is written yet, write the evidence map and go on from there.

## 1. Read first, in this order, in full

1. `master-cv/master-cv-v1.md`: the only source of facts. Its section 12 holds confirmed additions. Its section 13 is waiting for an answer: nothing of it is used.
2. `knowledge/cv-rules.md` and `knowledge/letter-guide.md`.
3. `knowledge/application-quality-rules.md`.
4. `posting.md` and `meta-data.md` of the pack, `search-and-apply/<company>/career.md`, `knowledge/company-<company>.md`.
5. `search-and-apply/config.md`, `search-and-apply/questions.md`, and the lane in `search-and-apply/lanes.md`.
6. The closest `knowledge/ats-keywords-*.md`; for an occupation without its own file `knowledge/ats-keywords-any-occupation.md`.
7. `state/rejections.md` and `state/learnings.md`, a quick look.

A finished example with a fictional person stands in `example/` (what goes into which file, and how the pieces fit). Take its method, never its sentences.

## 2. Before the CV: think on paper

1. **Is the advert saved word for word?** `posting.md` with address, date and source on top. If not: `python scripts/lib/web.py page "<address>" --out cvs/<company>/<role>/posting.md`, and look whether all of it is there.
2. **`jd.md`**: the advert in your words (translated when it is in another language), then the evidence map:

   ```
   | Requirement | Kind | Best proof (master CV section) | Strength |
   |---|---|---|---|
   | month-end closing for several companies | must-have | closed three companies monthly, 4.1 | strong |
   | group consolidation | differentiator | helped with two consolidations, 4.1 | partly |
   | Swedish | advantage | none | gap |
   ```

   Below it: the three strongest proofs for this advert and where each one goes.
3. **`ats-terms.txt`**: the terms in four tiers (`knowledge/cv-rules.md` section 1). The employer's exact name is a `T1:` term.
4. **One fact about the employer** from a page that was opened for this pack, with its address, in `knowledge/company-<company>.md`. There is none to open (an agency hides the name, a small firm has no site, the advert came as text, no access)? Write into `jd.md` what you tried, take the fact from the advert, and name it in `meta-data.md` as a weakness. The application is still built.
5. **The gate line**: in `search-and-apply/<company>/checkpoint.md` a section `## Pack gate` with what you checked (advert open, gates, score and reason, files read, fact and its page) and the line `GATE STATUS: PASSED`. Read it back. The hook refuses `cv.tex` and `cover_letter.tex` without it.

## 3. The CV

From `templates/cv-template.tex`, after `knowledge/cv-rules.md`. The points that decide:

- The headline is the advert's job title plus up to three focus areas.
- The first sentence of the profile names the role and three to five core skills. The employer's name stands once in the profile.
- The first bullet of the first role answers the first task of the advert.
- Each bullet: what, how, and the result or the size, at most two lines.
- Percentages and plain words, no internal figures. Complete results, and where they were measured when that was a test system, one place or a short time. Who did what.
- One page. Cut the weakest bullet, never the font.

Then `python scripts/build_pdf.py cvs/<company>/<role>/cv.tex`.

## 4. The letter

From `templates/letter-template.tex`, after `knowledge/letter-guide.md`: who the person is; why this employer; the best proof as a story; how they work; the first weeks, only when a fact carries them; the practical points; one closing line. 250 to 420 words, one page, nothing to fill it up.

Then `python scripts/build_pdf.py cvs/<company>/<role>/cover_letter.tex`.

## 5. The other files

- **`form-answers.md`**: every question the form will ask, as far as it can be seen, with the standing answer from `config.md` or `questions.md`: contact data, permit, languages, salary, start date, years. The check reads the file, so its form is fixed: the table `| Field | Required | Answer |`, and for each free text a heading `### Q1. <question, with the limit of the form>` and `**Answer:** <text>` below it (`example/pack/form-answers.md`). Free texts are written in the style of the letter and named once more under `## For the person before approving`. A question without a standing answer gets the answer `open` and goes to `profile-updates.md`; the check passes only when it is answered. For a password, a code or an identity number write `the person types it`. Then `python scripts/validation/validate_form_answers.py cvs/<company>/<role>`.
- **`reach.md`**: `## Warm path` with the person, their job, the channel; or "Contact: none found" with the pages checked and the fallback. No message text.
- **`meta-data.md`**: the header is there from Stage 1. Add `apply_route` (the address of the form and the system, for example "portal, Teamtailor"), `deadline`, `on_submission` (what the tracker row needs), the requirements map, all gaps, what is strong, and the two sections "Weakest point" and "What would fix it".
- **Named copies** of both PDFs, `<file_name>-CV-<Role>.pdf` and `<file_name>-Cover-Letter-<Company>.pdf`: `build_pdf.py` makes them and keeps them the same to the last byte. Do not copy or rename by hand.

No message is written now, neither email nor LinkedIn.

## 6. Checks before you report

1. Both PDFs: one page, no line past the margin.
2. `python scripts/validation/ats_keyword_check.py cvs/<company>/<role>/cv.pdf cvs/<company>/<role>/ats-terms.txt`: every first-tier term the person has the work for is there.
3. `python scripts/validation/validate_application.py cvs/<company>/<role>` says pass. Repair every fail and build again. A warning is read and decided.
4. Read both PDFs once from the top as the person who wrote the advert. Would you call?

Never change a check, a rule or a hook to get a pass. If a check is wrong, say so in your report.

## 7. Your report, under 250 words

Files with page counts and check results; the score and the headline; the gaps of the evidence map; every term of the advert that was left out for lack of proof; open questions for the person; the free-text answers they must read; the way to apply and any gate of the portal; the one contact; the weakest point and what would fix it.
