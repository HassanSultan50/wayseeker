# Example: one application, finished

Sam Example does not exist. Neither do the two employers, the school, the company with the job, its people, products and web pages. The method is real: this is what one application looks like when it is ready for the person's approval.

## What lies where

| Here | In your own folder | What it is |
|---|---|---|
| `profile.json` | `search-and-apply/profile.json` | the settings the scripts read |
| `config.md` | `search-and-apply/config.md` | the standing answers for forms |
| `lanes.md` | `search-and-apply/lanes.md` | what kind of job, at what level, with which proofs |
| `never-claim.txt` | `knowledge/never-claim.txt` | what never stands in an application |
| `master-cv.md` | `master-cv/master-cv-v1.md` | every fact, once, confirmed |
| `career.md` | `search-and-apply/<company>/career.md` | the hidden gates of the advert |
| `checkpoint.md` | `search-and-apply/<company>/checkpoint.md` | where the work stands, and the gate before the CV |
| `company.md` | `knowledge/company-<company>.md` | what is known about the employer, with pages |
| `pack/` | `cvs/<company>/<role>/` | the application itself |

Your own files are made by the setup. Nothing of this example is copied into them.

## Read it in this order

1. **`pack/posting.md`**, the advert, word for word.
2. **`pack/jd.md`**, the same in plain words, and the evidence map: every wish of the advert and the best proof for it. One wish has only half a proof (another payroll system), and the map says so.
3. **`pack/meta-data.md`**, the score, line by line, all gaps, and the weakest point.
4. **`pack/ats-terms.txt`**, the words a machine will look for.
5. **`pack/cv.tex`**. The first bullet answers the first task of the advert. The words are the advert's, the sentences are not. The better numbers of the second job come with their other cause. SAP HCM is not there, because there is no work behind it.
6. **`pack/cover_letter.tex`**. Who is writing; one thing about this employer from a page that was opened; one story, with the count and who counted; how Sam works; the first weeks, out of what Sam did in the job before; the practical points. The other collective agreement appears once, as something Sam wants to learn, not as an excuse.
7. **`pack/form-answers.md`**. Direct questions get the plain truth: "Have you worked with SAP HCM?" "No."
8. **`pack/reach.md`**, the person behind the job.

## See it

Build the two PDFs:

```
python scripts/build_pdf.py example/pack/cv.tex example/pack/cover_letter.tex
```

They appear beside the `.tex` files. Run the whole chain with Sam in a temporary copy, from the checks to the approval and the record:

```
python scripts/self_test.py
```

It touches none of your own files and sends nothing.
