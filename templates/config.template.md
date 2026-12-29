# Settings for applications: <Full Name>

> Read by the agents, and the tables also by the scripts. Setup fills this file with you. Change it with the skill `/update-profile`, or by hand.
> It holds personal data. It stays on this computer; `.gitignore` keeps it out of git. Only the answers you approve with an application ever leave it.
> Settings that the scripts calculate with (country, lanes, floors, LinkedIn caps, schedule) stand in `search-and-apply/profile.json`.

## Application Form Standing Answers

The same question gets the same true answer in every form (Rules 50, 159). `validate_form_answers.py` compares every form with this table. An answer in `<...>` is not decided yet: the agents ask you before they use it.

| Field | Answer |
|---|---|
| Full name | <as in your passport or identity card> |
| First name | <...> |
| Last name | <...> |
| Email | <the address you read every day> |
| Phone | <with country code, +000 00 000 0000> |
| Street address | <only for forms that demand it> |
| Postal code | <...> |
| City | <...> |
| Country | <...> |
| LinkedIn | <address, or none> |
| Website | <address, or none> |
| Citizenship | <...> |
| Right to work in the home country | <Yes, citizen. Or: Yes, permit until <date>, any employer. Or: No> |
| Needs sponsorship in the home country | <No. Or: Yes, ...> |
| Right to work in other EU countries | <...> |
| Right to work in the USA | <...> |
| Salary | <what you say when no number is demanded, for example: open, depends on the tasks> |
| Salary band | <lowest> to <highest> <currency> per month before tax |
| Earliest start | <...> |
| Notice period | <none, or how long> |
| Employment types | <full-time, part-time, temporary, freelance> |
| Working hours | <day work, shifts, nights, weekends: yes or no for each> |
| On-site work | <city and how far you travel to work each day> |
| Relocation | <which cities or countries, or no> |
| Travel for work | <how much> |
| Remote work and time zones | <...> |
| Driving licence | <class, or none> |
| Languages | <as in profile.json, for example: Finnish native, English C1> |
| Years: total work experience | <counted from the dates in the master CV, rounded down; part-time years said apart> |
| Years: <main skill or field> | <counted the same way> |
| Years: <second skill or field> | <...> |
| How did you hear about us | the place where the advert was found |
| Consent to use the data for this application | Yes |
| Talent pool, newsletter, other jobs | No |
| Birth date | do not say, ask me if it is required |
| Gender, origin, religion, disability, union | prefer not to say |
| Tax, passport or social security number | never; I type it myself |
| References | on request; ask me before you name anybody |

A question that is not in this table: `search-and-apply/questions.md`. Not there either: the form waits and you are asked.

## How applications are built

| Setting | Value |
|---|---|
| Languages for applications | <languages you write and work in, for example: Finnish, English> |
| Effort for pack builders | max |

Effort: `max` gives the best packs and uses most of your plan. `high` is a good choice when you often reach the limit of your plan.

## Never, whatever the advert says

- **My present employer:** <name, or none>. No application, no message to anybody there, and its name is never given to a recruiter. People who still have a job do not want it known that they are looking.
- **Employers and fields I do not want:** <names, fields, reasons if you like>
- **People who must not be written to:** <names, or none>

## What runs alone, and what waits for you

| Step | Scheduled run | You are there |
|---|---|---|
| Find, check, score, build, review | alone | alone |
| Requests on LinkedIn | as `linkedin.mode` allows | as `linkedin.mode` allows |
| Approve an application | never | you, in your own words |
| Submit | never | after your approval, one at a time |
| Emails and messages | drafted | you approve the exact text; emails are sent by you |
| Replies | drafted | you send them |
| Passwords, codes, new accounts, payments, identity numbers, CAPTCHA | never | you |
| A new fact in the master CV | never | after you have seen the line |

This table describes the pipeline, it does not switch anything. The limits are built into the hooks and the gates.

## LinkedIn

The mode (`off`, `draft`, `live`) and the caps stand in `profile.json`. LinkedIn does not allow programs that act for a member and can limit an account; that is why the mode is `off` until you change it: no request, no message. Whether its job search is read is a separate choice, the rows `linkedin_...` in `sources.md`.

- Note with a connection request: no
- Kind of account: <free, premium>

## LinkedIn Rate Limit Status

- **Status:** ACTIVE

Any other word than ACTIVE stops all searches and requests on LinkedIn. The agents write a hold here when LinkedIn shows a warning. Only you set it back to ACTIVE, usually not before the next month.
