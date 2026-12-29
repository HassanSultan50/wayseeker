---
paths:
  - "cvs/**"
---

# Working in cvs/

Loaded by itself when you touch a pack. Rules by number in `RULEBOOK.md`; how: `knowledge/pack-brief-evidence.md`.

- **Gate first** (88): `cv.tex` and `cover_letter.tex` only when `search-and-apply/<company>/checkpoint.md` says `GATE STATUS: PASSED`.
- **Facts** (1, 91, 94 to 99, 149): only `master-cv/master-cv-v1.md`, section 13 excepted. Who did what. Nothing of the never-claim list.
- **Files** (78): `posting.md`, `jd.md`, `meta-data.md`, `ats-terms.txt`, `cv.tex`, `cv.pdf`, `cover_letter.tex`, `cover_letter.pdf`, `reach.md`, `form-answers.md`, two named copies. No messages, no review files, no scripts, no temporary files.
- **CV** (82, 100, 102, 103, 107, 137, 153): `templates/cv-template.tex`, one page, headings in order, first sentence names the role, first bullet answers the first task, percentages and plain words. `knowledge/cv-rules.md`.
- **Letter** (152.5 to 152.7): who the person is, why this employer, the proof as a story, how they work; the first weeks only when a fact carries them. One page, 250 to 420 words. `knowledge/letter-guide.md`.
- **Advert** (152.4, 155): `posting.md` is never changed. Its terms yes, its sentences no.
- **After any change**: `python scripts/build_pdf.py <file.tex>` (it refreshes the named copy too), then `python scripts/validation/validate_application.py cvs/<company>/<role>`. A changed file voids the approval.
- **Write and Edit tools**, not the shell, for the text files of a pack: the checks look at what these tools write.
- **Never touch a pack that was submitted.** It is the record of what the employer has.
