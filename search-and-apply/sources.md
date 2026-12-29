# Source registry (Rule 168)

> Every job board the runs read, one row each. A day run reads the active rows at their rhythm, one page at a time (Rule 141), and keeps a watermark per board and lane (`python scripts/lib/day_queue.py watermark get --source <id> --lane <lane>`). The order of a run: LinkedIn posts, LinkedIn jobs, the boards of the home country, the large collections, the remote boards (Rules 167, 169). `python scripts/validation/sources_registry_check.py` checks the tables.

## How to read the tables

The columns, in this order:

- **id**: the name used in the queue (`source`) and in the watermark; small letters, digits and `_`.
- **Board**: its name.
- **Region**: where the board is useful: `any`, `eu`, `us`, `row`, or a country code such as `fi`. A row with a country code is read only when it is the person's home country (`home.code` in `profile.json`).
- **Lanes**: `any`, or lane ids of `profile.json`, separated by spaces.
- **Access**: `curl` is a plain request without a browser (WebFetch, or one request in the shell), `browser` is Claude in Chrome, `mcp` is a connector.
- **Query or URL pattern**: where and how to search.
- **Cadence**: `run` in every day run, `daily`, `weekly`, `monthly`, `off`.
- **Status**: `live`, `browser` and `mcp` are active. `recheck`: try it once a month. `listing-only`: not read by the runs, because it gives no way to apply or was switched off for this person. `dead`: gone, stays as a reminder, with the day it was found dead in the next column.
- **Checked**: the day you last read it successfully, `never` in a fresh copy.
- **Notes**: what to know before reading it.

In the patterns `<term>` is a job title of the lane, `<Country>` the home country, both written for a web address (`%20` for a space, `%22` for a quote).

**Read a site like a visitor**: few pages, slowly, and stop when it answers 403 or 429 or shows a CAPTCHA. That is the end of this board for the run, never a reason for a trick. Some sites do not want automatic reading and say so in their terms; the person decides and can switch off any row. Feeds that ask for it are named as the source, and the application goes to the employer's own page.

**IT only**: rows whose note begins like this are for lanes in software, data and testing. For everybody else setup switches them off: `Cadence` to `off`, `Status` to `listing-only`.

## 1. Everywhere

| id | Board | Region | Lanes | Access | Query or URL pattern | Cadence | Status | Checked | Notes |
|---|---|---|---|---|---|---|---|---|---|
| linkedin_posts | LinkedIn posts | any | any | browser | `https://www.linkedin.com/search/results/content/?keywords=<query>&datePosted=%22past-24h%22&sortBy=%22date_posted%22` | off | listing-only | never | First in every run (Rule 167), once the person has allowed it. `<query>` is a title in quotes with the home country, then the title alone. Needs the person's sign-in. Details below. |
| linkedin_jobs | LinkedIn jobs, home country | any | any | browser | `https://www.linkedin.com/jobs/search/?keywords=<term>&location=<Country>&f_TPR=r86400&sortBy=DD` | off | listing-only | never | Past 24 hours. |
| linkedin_remote | LinkedIn jobs, remote | any | any | browser | `https://www.linkedin.com/jobs/search/?keywords=<term>&location=European%20Union&f_WT=2&f_TPR=r86400&sortBy=DD` | off | listing-only | never | Then `location=United%20States` and `location=Worldwide`, as far as the regions of the person allow. Keep only adverts open to somebody in the home country (Rule 44). |
| indeed | Indeed | any | any | mcp | the Indeed connector: search with each title of the lane and the home country | run | mcp | never | Only when the person connected it (claude.ai, Connectors). Ten results per search, not sorted by date, so use every title. Reading only; apply on the employer's page. |
| hiring_cafe | hiring.cafe | any | any | browser | `https://hiringcafe.com/` with `<term>`, first with the home country, then remote | run | browser | never | Collects the career pages of many companies; the address hiring.cafe leads to it. Only readable in the browser. Details below. |
| company_pages | Career pages of chosen employers | any | any | curl | the list "Employers to watch" in `search-and-apply/lanes.md` | weekly | live | never | Adverts that never reach a board. Addresses by system below. |
| eures | EURES, the job portal of the EU | eu | any | curl | POST `https://europa.eu/eures/api/jv-searchengine/public/jv-search/search` | weekly | live | never | Holds the adverts of the public employment services of Europe, every occupation. Body below. Daily for a country whose own service has no better page. |
| workable_search | Workable job search | any | any | curl | `https://jobs.workable.com/api/v1/jobs?query=<term>&location=<Country>&day_range=30` | weekly | live | never | Add `&workplace=remote` for remote jobs. At most eight requests a run, five seconds apart. The country shown is sometimes only a system field: read the text. |
| arbeitnow | Arbeitnow | eu | any | curl | `https://www.arbeitnow.com/api/job-board-api` | weekly | live | never | Germany and neighbours, many jobs in English. Filter titles yourself. |
| himalayas | Himalayas | any | any | curl | `https://himalayas.app/jobs/api/search?q=<term>&sort=recent` | daily | live | never | Remote, all occupations; `locationRestrictions` says who may apply. |
| jobicy | Jobicy | any | any | curl | `https://jobicy.com/api/jobs?count=100&geo=europe` | weekly | live | never | Remote; `geo` also takes a country; `jobGeo` says who may apply. |
| weworkremotely | We Work Remotely | any | any | curl | `https://weworkremotely.com/remote-jobs.rss` | daily | live | never | Remote, the newest hundred. The region field is often only a default: read the advert. |
| remoteok | Remote OK | any | any | curl | `https://remoteok.com/api` | daily | live | never | Remote, the newest hundred, mostly IT, some sales and support. Its terms ask for a link back to the advert. |
| euremotejobs | EU Remote Jobs | eu | any | curl | `https://euremotejobs.com/jm-ajax/get_listings/?per_page=100` | daily | live | never | Remote inside the EU, newest first. Search words are ignored: filter titles yourself. |
| remote_rocketship | Remote Rocketship | any | any | browser | `https://www.remoterocketship.com/remote-jobs/?page=1&sort=DateAdded&jobTitle=<term>&locations=<Country>` | daily | browser | never | Marks jobs that are not on LinkedIn, so fewer people apply. Its date is the day it was found; take the real date from the employer's page. |
| workingnomads | Working Nomads | any | any | curl | `https://www.workingnomads.com/api/exposed_jobs/` | weekly | live | never | Remote, many marketplaces among them. |
| hn_whoishiring | Hacker News, "Who is hiring?" | any | any | curl | `https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=3` | monthly | live | never | IT only. One thread a month, written by the people who hire. Details below. |
| ycombinator_jobs | Y Combinator jobs | any | any | curl | `https://www.ycombinator.com/jobs/location/europe` | weekly | live | never | IT only, start-ups. Also `/jobs/location/remote`; many of those mean the United States only. |
| justjoinit | Just Join IT | eu | any | curl | `https://justjoin.it/api/candidate-api/offers?categories=<category>&remoteWorkOptions=remote&sortBy=publishedAt&orderBy=descending&from=0&itemsCount=100` | weekly | live | never | IT only. Poland and neighbours; many are contracts for people in Poland. Categories such as `testing`, `ai`, `python`, `data`. |
| python_org | Python.org jobs | any | any | curl | `https://www.python.org/jobs/feed/rss/` | weekly | live | never | IT only. Small employers with a direct contact. |
| qaanywhere | QAAnywhere | any | any | curl | `https://qaanywhere.com/feed.xml` | daily | live | never | IT only, remote testing jobs. |
| ministry_of_testing | Ministry of Testing jobs | any | any | browser | `https://www.ministryoftesting.com/jobs` | weekly | browser | never | IT only, testing jobs, many in the United Kingdom. |

## 2. Finland: a worked example of a country set

| id | Board | Region | Lanes | Access | Query or URL pattern | Cadence | Status | Checked | Notes |
|---|---|---|---|---|---|---|---|---|---|
| duunitori | Duunitori | fi | any | curl | `https://duunitori.fi/tyopaikat?haku=<term>&order_by=date_posted` | run | live | never | The largest Finnish board; carries most adverts of the others. Search with Finnish and English titles. |
| tyomarkkinatori | Työmarkkinatori | fi | any | curl | POST `https://tyomarkkinatori.fi/api/jobpostingfulltext/search/v2/search` | daily | live | never | The public employment service, every occupation. Body below. |
| jobly | Jobly | fi | any | browser | `https://www.jobly.fi/tyopaikat?search=<term>` | daily | browser | never | 20 cards a page, `&page=<n>` counts from 0, no strict order by date. |
| workinfinland | Work in Finland | fi | any | curl | `https://www.workinfinland.com/api/jobs/` | daily | live | never | Jobs in English, all in one list. No posting date; filter titles yourself. |
| thehub | The Hub | fi | any | curl | `https://thehub.io/jobs?countryCode=FI&page=<n>` | weekly | live | never | Start-ups. Applying there needs an account: go to the company's own page. |
| kuntarekry | Kuntarekry | fi | any | curl | `https://www.kuntarekry.fi/fi/tyopaikat/sivu<n>/?limit=48` | weekly | live | never | Towns, schools, care, hospitals. Finnish is nearly always required. Applying needs the person's sign-in. |
| valtiolle | Valtiolle.fi | fi | any | curl | `https://valtiolle.fi/fi/tyopaikat/sivu<n>/?limit=48` | weekly | live | never | State jobs. Closing times to the minute, language law (Rule 136). |
| academicwork | Academic Work | fi | any | curl | `https://www.academicwork.fi/avoimet-tyopaikat` | weekly | live | never | Staffing agency, first and second jobs. Look for the client behind the advert. |
| barona | Barona | fi | any | browser | `https://www.barona.fi/tyopaikat/` | weekly | browser | never | Staffing agency: logistics, industry, care, office. |

Oikotie Työpaikat has closed, and Monster Finland is Jobly now.

## 3. The boards of another country

During setup, when the home country has no table here, you make one with the person, in a quarter of an hour:

1. **Start with these three**: the public employment service (almost every country has one, open and without an account), the largest private board, and the board of the trade (nurses, teachers, building, IT). Ask the person where people in their trade look. The list below gives names to begin with.
2. **Try each one** with one title of the person: does a plain request show the adverts, or only the browser? Can it sort by date? Is the posting date shown?
3. **Write a row** for each that works, `Region` with the country code, `Checked` with the date of today, in a table of the same ten columns under its own heading, "Germany" for example. What does not work gets `recheck`.
4. **Five to eight boards are enough.** Most adverts stand on several.
5. `python scripts/validation/sources_registry_check.py`.

Names to begin with (look each one up before you rely on it):

| Country | Boards |
|---|---|
| Austria | AMS "alle jobs" (public), karriere.at |
| Belgium | VDAB, Actiris, Le Forem (public) |
| Czechia, Slovakia | Jobs.cz, Prace.cz, Profesia.sk |
| Denmark | Jobnet (public), Jobindex |
| Estonia, Latvia, Lithuania | Töötukassa (public), CV Keskus, CV.ee; CV.lv; Užimtumo tarnyba (public), CVbankas |
| France | France Travail (public), Apec, HelloWork |
| Germany | Jobsuche of the Bundesagentur für Arbeit (public), StepStone |
| Ireland | JobsIreland (public), IrishJobs |
| Italy, Spain, Portugal | EURES first; InfoJobs; Net-Empregos |
| Netherlands | werk.nl (public), Nationale Vacaturebank |
| Norway | Arbeidsplassen (public), FINN.no |
| Poland | ePraca (public), Pracuj.pl |
| Sweden | Platsbanken (public); its open feed is `https://jobsearch.api.jobtechdev.se/search?q=<term>&sort=pubdate-desc&limit=100` |
| Switzerland | Job-Room (public), jobs.ch |
| United Kingdom | Find a job (public), Reed, Totaljobs, NHS Jobs for health care |
| Canada, United States | Job Bank (public), USAJOBS for federal jobs, Indeed |
| Australia, New Zealand | Workforce Australia (public), SEEK |
| India, the Gulf | National Career Service (public), Naukri; Bayt, GulfTalent |
| Singapore, South Africa | MyCareersFuture (public); PNet |

## 4. Details of single rows

**LinkedIn.** The three rows are off until the person says yes in the setup (step 6, group 7); then `Cadence` becomes `run` and `Status` becomes `browser`. At least 20 seconds between two searches, one search at a time, only in the hours of `linkedin.window`. A page that says the search is paused, a warning or a CAPTCHA ends all LinkedIn reading of the run; write it into `config.md`, section "LinkedIn Rate Limit Status". Only the person lifts it. Most results are not offers; Rule 167 says what counts.

**hiring.cafe.** Type the title into the search box, choose place or "Remote", "past 24 hours" and "newest first", then read the page text. The address of the page keeps the search, so the next run can open it directly. If a check of the browser appears, stop.

**Career pages.** Most run on one of a few systems, and some of them have a public list: Ashby `https://api.ashbyhq.com/posting-api/job-board/<company>`; Greenhouse `https://boards-api.greenhouse.io/v1/boards/<company>/jobs`; Recruitee `https://<company>.recruitee.com/api/offers/`; Teamtailor: the page `/jobs` of the career site. For the others open the page.

**EURES**, body of the request:

```json
{"resultsPerPage": 50, "page": 1, "sortSearch": "BEST_MATCH", "keywords": [{"keyword": "<term>", "specificSearchCode": "EVERYWHERE"}], "publicationPeriod": "LAST_WEEK", "occupationUris": [], "skillUris": [], "requiredExperienceCodes": [], "positionScheduleCodes": [], "sectorCodes": [], "educationAndQualificationLevelCodes": [], "positionOfferingCodes": [], "locationCodes": ["<country code>"], "euresFlagCodes": [], "otherBenefitsCodes": [], "requiredLanguages": [], "minNumberPost": null, "requestLanguage": "en"}
```

`sortSearch` works only with `BEST_MATCH`; look at `creationDate` yourself.

**Työmarkkinatori**, body of the request, `Content-Type: application/json`:

```json
{"query": "<term>", "filters": {"publishedAfter": "YYYY-MM-DDT00:00:00Z", "freeTextOperator": "AND"}, "paging": {"pageNumber": 0, "pageSize": 30}, "sorting": "LATEST"}
```

One advert with employer and address for applying: `https://tyomarkkinatori.fi/api/jobposting-new/v1/public/jobpostings/<id>`.

**Hacker News.** The request gives the number of the newest thread; `https://hn.algolia.com/api/v1/items/<number>` gives its posts. Keep those that say REMOTE together with the home country, Europe, EMEA, worldwide or anywhere. Many want an application by email: that is a draft the person sends (Rule 77).

## 5. Keeping it current

- After reading a board, write the date of today into `Checked` once a week at least.
- A board that fails twice in a row becomes `recheck`, with one line why. On the first run of a month try every `recheck` and `dead` row once.
- A new board gets its row before it is read for the first time. The queue refuses a source that has no row (Rule 168).
- Boards that brought nothing in three months go from `run` to `weekly`, from `weekly` to `monthly`. `python scripts/validation/funnel_report.py --all` and the queue show where the good ones came from.
