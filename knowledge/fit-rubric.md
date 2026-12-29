# Fit rubric: how the score is made

> Rules 135, 136, 139, 163, 169. Used in Stage 1 of `knowledge/shortlist-method.md`, before anything is built. The number answers one question: **would the person who hires call after reading this CV?** It does not say whether a machine would find the right words in it.

## 1. Five components, 10 points

| Component | Points | How to score |
|---|---|---|
| **Must-haves** | 0 to 4 | List every must-have of the advert: tasks, tools, years, training, licence, language, field. For each, look for the best proof in `master-cv/master-cv-v1.md`: strong = 1, partly or something close = 0.5, nothing = 0. Points = 4 × sum ÷ number of must-haves. |
| **Differentiators** | 0 to 2 | The two to four things that make this job different from others with the same title: the heart of the tasks, a named system, a special client group. Same scale. Points = 2 × sum ÷ number. The one who hires looks here first. |
| **Level** | 0 to 2 | The table "Level" of the lane in `search-and-apply/lanes.md` decides: a level the person holds = 2; one step above = 1; further away, above or below = 0. |
| **A person to talk to** | 0 to 1 | A named manager or team lead with a way to reach them = 1. Only a team page or a recruiter = 0.5. Nobody = 0. |
| **Something to show** | 0 to 1 | A result in this field that the person can show or tell in detail: a piece of work, a reference, a finished project, a published result = 1. Something in a neighbouring field = 0.5. Nothing = 0. |

**Strong, partly, nothing.** Strong: the person did this task, in a job or a real project, and the master CV says so. Partly: did something close to it (another system of the same kind, the task on a smaller scale, during training). Nothing: read about it, or would like to do it.

Search the master CV, the confirmed additions of its section 12 included, before you write "nothing". And do not read more into a line than it says.

### Example: a payroll job

Must-haves in the advert: payroll for more than 100 employees, a payroll system, the local employment law, spreadsheets, spoken and written local language.

| Must-have | Proof in the master CV | Value |
|---|---|---|
| payroll for more than 100 employees | two years, 140 employees | 1 |
| a payroll system | another system of the same kind | 0.5 |
| local employment law | daily work, one course | 1 |
| spreadsheets | monthly reports | 1 |
| local language | B2, working language | 1 |

Sum 4.5 of 5, so 4 × 0.9 = 3.6 points.

## 2. Gates: the ceiling

A gate does not take points away, it limits the score. Write each one down with the advert's own words (Rule 136).

| Gate | Ceiling |
|---|---|
| The job needs a language above the person's level, or application papers in a language they do not work in | 5 |
| Work permit, residence, citizenship, security clearance or a licence they do not have and cannot get in time | 3 |
| The advert asks for a number of years more than two above theirs | 5 |
| A consulting firm that sells people by the day, and the person has under five years | 6 |
| Remote, but only for people who live in one other country | 3 |

"Advantage", "nice to have" and "or willing to learn" are not gates. When the advert does not say what language the job needs, its own language, the team page and the client group usually do; note that it is your reading.

A gate that the person could clear with a true answer you do not know (for example a licence they may hold) is a question for `profile-updates.md`, not a guess in either direction.

## 3. Penalties: place and history

| What | Points |
|---|---|
| On-site or hybrid outside the person's city, and they are ready to move or travel (`config.md`) | minus 1, and one clear sentence about it in the letter and the form |
| An automatic rejection for the same gate at a similar company in `state/rejections.md` | minus 1 |
| An earlier rejection by this company, more than 30 days ago | minus 0.5 |
| A rejection by this company in the last 30 days, or an interview running there | do not build (Rules 138, 145) |

**Score = the smaller of (sum of the components) and (ceiling), minus the penalties, rounded to the nearest 0.5.**

The region changes the order of work, not the score (Rule 169).

## 4. Write it down

The first lines of `meta-data.md`, in exactly this form (Rule 89). The scripts read them.

```
# <Role> at <Company>

> **honest_match_score:** 7.5/10
> **honest_match_reason:** <one line: what carries the score and what limits it>
> **submission_blockers:** []
> **ceiling_reason:** none
> **rubric:** must_haves 3.5/4 · differentiators 1.5/2 · seniority 2/2 · warm_path 1/1 · evidence 0.5/1 · penalties -1.0 → 7.5
> **user_directed:** no
> **lane:** <lane id from profile.json>
> **region:** home
> **language:** en
```

`submission_blockers` lists what makes the application impossible, for example `["licence: not held"]`. As long as it is not empty nothing is built, whatever the score. `user_directed: yes` only when the person decided for this job by name. `language` is the language of the CV and the letter (`en`, `fi`, `de` and so on).

After the header: the requirements map, all gaps in full, and the two closing sections "Weakest point" and "What would fix it" (Rule 152.2).

## 5. Decide, and learn from the results

- **At or above `fit_floor`** (standard 7): build.
- **Between `your_call_floor` and `fit_floor`** (standard 5 to 6.99): the person decides (Rule 163).
- **Below `your_call_floor`**: never, whatever anybody says. Say it in one line and go to the next.

The floor is the point of the whole system. When there are few fits, look at more sources, more titles or a second lane, never at the floor.

Every three months, or after 30 applications, compare the scores with the answers: `python scripts/validation/funnel_report.py --all`. If interviews come from jobs that scored high on one component, that component deserves more weight in this lane. Change the table above together with the person and write one line here with the reason.
