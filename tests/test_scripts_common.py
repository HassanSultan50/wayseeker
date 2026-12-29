"""What the tests of the scripts share: an invented person with one finished application, in a temporary folder.

Inês Gonçalves, her employers and the company with the job do not exist. The folder has a space and an accent in its name,
because real folders have them. Every script runs as its own program, the way a person or Claude starts it. No LaTeX is
needed: make_pdf() puts the text of a .tex file into a small PDF and writes the record that build_pdf.py would write.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
if str(SCRIPTS / "lib") not in sys.path:
    sys.path.insert(0, str(SCRIPTS / "lib"))
import text_tools as tt  # noqa: E402

try:
    import pymupdf
except ImportError:
    pymupdf = None

PACK = "cvs/aurora-textil/payroll-specialist"
SLUG = "aurora-textil/payroll-specialist"
RECORD = "state/application-reviews/aurora-textil__payroll-specialist.json"
JOB = "https://example.com/jobs/payroll-specialist-1187"
SCORES = {"evidence_fit": 4, "specificity": 5, "own_voice": 4, "honesty_consistency": 5, "skim_test": 4, "letter_insight": 4, "ats_coverage": 5}

PROFILE = {
    "schema": 1, "candidate": {"file_name": "Ines-Goncalves"},
    "home": {"country": "Finland", "code": "fi", "city": "Tampere", "timezone": "Europe/Helsinki"},
    "regions": ["home", "eu", "us", "row"],
    "lanes": [{"id": "payroll", "name": "Payroll", "titles": ["Payroll Specialist", "Palkanlaskija"], "families": ["payroll"]},
              {"id": "books", "name": "Bookkeeping", "titles": ["Bookkeeper", "Accountant"], "families": ["accounting", "tax"]}],
    "fit_floor": 7.0, "your_call_floor": 5.0, "cv_max_pages": 1,
    "languages": [{"name": "Portuguese", "level": "native"}, {"name": "English", "level": "C1"}, {"name": "Finnish", "level": "B1"}],
    "linkedin": {"mode": "live", "per_run": 3, "per_day": 4, "per_week": 6, "openers_per_day": 2, "withdraw_after_days": 21},
    "schedule": {"enabled": False, "times": ["07:30"], "weekdays_only": True}}

FILES = {
    "search-and-apply/config.md": """# Settings for applications: Inês Gonçalves

## Application Form Standing Answers

| Field | Answer |
|---|---|
| Full name | Inês Gonçalves |
| First name | Inês |
| Last name | Gonçalves |
| Email | ines.goncalves@example.org |
| Phone | +358 00 555 0123 |
| City | Tampere |
| Citizenship | do not say, ask me if it is required |
| Right to work in the home country | Yes, any employer, no end date |
| Needs sponsorship in the home country | No |
| Right to work in other EU countries | Yes |
| Right to work in the USA | No |
| Salary band | 3,200 to 3,900 euros per month before tax |
| Earliest start | 1 March 2030 |
| Notice period | <none, or how long> |
| Driving licence | none |
| Years: total work experience | 10 |
| Years: payroll | 4 |
| Talent pool, newsletter, other jobs | No |
| Birth date | do not say, ask me if it is required |
| Tax, passport or social security number | never; I type it myself |

## Never, whatever the advert says

- **My present employer:** Mäkelä Metalli Oy.

## LinkedIn Rate Limit Status

- **Status:** ACTIVE
""",
    "master-cv/master-cv-v1.md": """# Master CV: Inês Gonçalves

## 1. You

- Name: Inês Gonçalves
- Email: ines.goncalves@example.org
- Phone: +358 00 555 0123

## 4. Work

### 4.1 Payroll Specialist -- Mäkelä Metalli Oy

- Dates: Mar 2023 -- Present
- Monthly payroll of about 140 employees in two companies, with the collective agreement of the metal industry.
- Checked every payslip of two sites when they moved to one payroll system; no wrong payment in the first month.
- Payroll system Mepco, Excel reports for the management.
- Cut the time for the monthly absence report by 40 percent with one Excel file.

### 4.2 Accounting Assistant -- Sousa & Filhos Lda

- Dates: Sep 2019 -- Feb 2023
- Month-end closing for three companies, VAT returns, bank reconciliation.
- Trained two new colleagues.

## 6. Skills

- Professional: payroll, collective agreements, VAT returns, month-end closing, bank reconciliation, absence reporting
- Tools and systems: Mepco, Excel, Power Query

### Confirmed via profile-updates.md

(The scripts add confirmed skills here.)

## 8. Education

- Licenciatura in Accounting, Universidade do Minho | Sep 2016 -- Jun 2019

## 9. Languages

| Language | Level |
|---|---|
| Portuguese | native |
| English | C1 |
| Finnish | B1 |

## 12. CONFIRMED ADDITIONS (profile-updates.md)

(The scripts write here.)

## 13. Waiting for your answer

- Has Inês ever used Netvisor?
""",
    "knowledge/never-claim.txt": "# One term per line.\nSAP\nWorkday\nCertified Public Accountant\n",
    "knowledge/company-aurora-textil.md": "# Aurora Têxtil\n\n- The laundry works in three towns: Tampere, Lahti and Kuopio. (https://example.com/about)\n",
    f"{PACK}/posting.md": f"""{JOB}
Saved: 2030-01-03. Source: company_pages.

# Payroll Specialist, Aurora Têxtil Oy, Tampere

Aurora Têxtil makes work clothes for hospitals. We are moving the payroll of three sites to one system this year and we are looking for a
Payroll Specialist who takes responsibility for the monthly payroll of about 200 employees.

You will run the monthly payroll from the first absence report to the payslip, answer the questions of our employees, and take part in the
move to the new system. We expect experience in payroll, knowledge of Finnish collective agreements, good spreadsheet skills and English.
Finnish is an advantage. Knowledge of SAP is a plus, and so is Netvisor.

You can work two days a week from home. Send your application by 31 January 2030 through the form. Questions: Kaisa Lindström, payroll manager.
""",
    f"{PACK}/jd.md": """# Analysis

| Requirement | Kind | Best proof (master CV section) | Strength |
|---|---|---|---|
| monthly payroll | must-have | payroll of 140 employees, 4.1 | strong |
| collective agreements | must-have | daily work, 4.1 | strong |
| move to a new payroll system | differentiator | checked payslips of two sites, 4.1 | strong |
| SAP | advantage | none | gap |
""",
    f"{PACK}/ats-terms.txt": "T1: Payroll Specialist\nmonthly payroll\ncollective agreements\nAurora Têxtil\nT2: payroll system\nT3: Excel\nSAP\nNetvisor\nT4: English\n",
    f"{PACK}/meta-data.md": f"""# Payroll Specialist at Aurora Têxtil

> **honest_match_score:** 8/10
> **honest_match_reason:** runs the same payroll today; no SAP
> **submission_blockers:** []
> **ceiling_reason:** none
> **rubric:** must_haves 4/4 · differentiators 1.5/2 · seniority 2/2 · warm_path 0.5/1 · evidence 0/1 · penalties 0 → 8
> **user_directed:** no
> **lane:** payroll
> **region:** home
> **language:** en
> **apply_route:** portal, {JOB}/apply
> **deadline:** 2030-01-31

## Weakest point

No experience with SAP, which the advert calls a plus.

## What would fix it

A short course, or one true sentence about a system of the same size.
""",
    f"{PACK}/reach.md": "# Reach\n\n## Warm path\n\n- Contact: Kaisa Lindström, payroll manager (named in the advert)\n- Channel: LinkedIn\n",
    f"{PACK}/form-answers.md": """# Form answers: Payroll Specialist at Aurora Têxtil

| Field (form label) | Required | Answer |
|---|---|---|
| First name | yes | Inês |
| Last name | yes | Gonçalves |
| Email | yes | ines.goncalves@example.org |
| Phone | yes | +358 00 555 0123 |
| Do you have the right to work in Finland? | yes | Yes |
| Salary request, euros a month | no | 3,600 |
| Years of experience in payroll | yes | 4 |
| Your level of Finnish | yes | B1 |

### Q1. Why do you want to work with us? (at most 400 characters, required)

**Answer:** I run the monthly payroll of two companies today, and I like the weeks when two systems become one. You are bringing three sites
together this year, and I would like to help with that.
""",
}

CV_BODY = r"""
\begin{document}
\begin{center}
  {\Large\textbf{In\^{e}s Gon\c{c}alves}}\\[3pt]
  Payroll Specialist $|$ Monthly Payroll, Collective Agreements and System Moves\\
  Tampere, Finland $|$ \href{mailto:ines.goncalves@example.org}{ines.goncalves@example.org} $|$ +358 00 555 0123
\end{center}
\section{Profile}
Payroll specialist with years of monthly payroll and accounting, at home in collective agreements and Excel. I checked every payslip of two
sites when they moved to one payroll system, and no payment was wrong in the first month. At Aurora Têxtil I would like to do the same for three sites.
\section{Skills}
Payroll, collective agreements, Mepco, Excel, Power Query, VAT returns, month-end closing, bank reconciliation
\section{Work Experience}
\resumeSubHeadingListStart
  \resumeSubheading
    {Payroll Specialist}{Mar 2023 -- Present}
    {M\"akel\"a Metalli Oy}{Tampere}
  \resumeItemListStart
    \resumeItem{Run the monthly payroll of two companies, from the absence reports to the payslips.}
    \resumeItem{Checked every payslip of two sites during their move to one payroll system, with no wrong payment in the first month.}
    \resumeItem{Cut the time for the absence report by 40\% with one Excel file in Power Query.}
  \resumeItemListEnd
  \resumeSubheading
    {Accounting Assistant}{Sep 2019 -- Feb 2023}
    {Sousa \& Filhos Lda}{Braga}
  \resumeItemListStart
    \resumeItem{Did the month-end closing, VAT returns and bank reconciliation for three companies.}
  \resumeItemListEnd
\resumeSubHeadingListEnd
\section{Education}
Licenciatura in Accounting, Universidade do Minho $|$ Sep 2016 -- Jun 2019
\section{Languages}
Portuguese native, English C1, Finnish B1
\end{document}
"""

LETTER_BODY = r"""
\begin{document}
\raggedright

4 January 2030

Aurora Têxtil Oy\\
Kaisa Lindström, payroll manager

\textbf{Re: Payroll Specialist, Tampere (full-time)}

Dear Kaisa Lindström,

My name is Inês Gonçalves. I am a payroll specialist with years in payroll and accounting, first in Braga and since 2023 in Tampere, and I hold a
degree in accounting. I am applying for the job of Payroll Specialist in your team.

I read on your page that your laundry works in Tampere, Lahti and Kuopio, and that the payroll of all three comes into one system this year, while the
hospitals still get their clothes every week. Three sets of habits then meet in one place. That is the part of my work I like best: finding out why
the same word means two things on two payslips, and writing down one answer for both.

In my present job at Mäkelä Metalli I went through such a move with two sites. The old and the new system ran side by side for two months, and I
compared every payslip of both. Most differences came from evening work, which one site had always counted by hand. I wrote the rule down with
the shift manager, we corrected it once, and in the first month with the new system no payment was wrong.

I work with lists and I talk to people. When an employee asks about a payslip, I look at it with them, line by line, and I note the question. After
half a year the notes showed that most questions were about absences, so I built one Excel file that shows every absence with its date and its
effect. The report that used to take me a day now takes a morning.

In the first weeks with you I would expect to find three ways of reporting absences. I would start there, with one person from each site, before
anybody touches the new system. A clean list at the beginning saves many corrections at the end.

I use Finnish at work every day and I take the next course this spring. I have the right to work in Finland, I can start on 1 March, and I live in
Tampere, so the days at the office are easy.

I would be glad to tell you more about the move in my present job, and to hear how the three sites report their absences today.

Kind regards,

Inês Gonçalves
\end{document}
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def make_person(root: Path) -> None:
    """The invented person with one application that is written but not built."""
    write(root / "search-and-apply/profile.json", json.dumps(PROFILE, ensure_ascii=False, indent=2))
    for name, text in FILES.items():
        write(root / name, text)
    shutil.copytree(REPO / "templates", root / "templates")
    for name, template, body in (("cv.tex", "cv-template.tex", CV_BODY), ("cover_letter.tex", "letter-template.tex", LETTER_BODY)):
        start = (REPO / "templates" / template).read_text(encoding="utf-8").split("\n\\begin{document}")[0]
        write(root / PACK / name, start + body)
    (root / "state" / "tmp").mkdir(parents=True)


def make_pdf(root: Path, name: str, pages: int = 1, overfull=()) -> None:
    """The PDF of <pack>/<name>.tex with its named copy and its build record, without LaTeX."""
    tex, pdf = root / PACK / f"{name}.tex", root / PACK / f"{name}.pdf"
    text = tt.tex_to_text(tex.read_text(encoding="utf-8")).replace("•", "*").replace("–", "-").replace("’", "'")
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page()
        if n == 0 and page.insert_textbox(pymupdf.Rect(30, 30, 565, 810), re.sub(r"\n\s*\n\s*", "\n\n", text), fontsize=7.5, fontname="helv") < 0:
            raise AssertionError("the test text does not fit on the page")
    data = doc.tobytes(garbage=4, no_new_id=True)
    copy = "Ines-Goncalves-CV-Payroll-Specialist.pdf" if name == "cv" else "Ines-Goncalves-Cover-Letter-Aurora-Textil.pdf"
    for target in (pdf, root / PACK / copy):
        target.write_bytes(data)
    record = root / "state" / "builds.json"
    builds = json.loads(record.read_text(encoding="utf-8")) if record.exists() else {}
    builds[f"{PACK}/{name}.pdf"] = {"tex_sha256": hashlib.sha256(tex.read_bytes()).hexdigest(), "pdf_sha256": hashlib.sha256(data).hexdigest(),
                                    "pages": pages, "overfull": list(overfull), "epoch": 1893456000, "built_at": "2030-01-04T08:00:00+00:00", "with": "test"}
    write(record, json.dumps(builds))


class Folder(unittest.TestCase):
    """A test with its own Wayseeker folder of the invented person."""
    built = False   # True: the pack has its two PDFs
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        if cls.built and pymupdf is None:
            raise unittest.SkipTest("the package pymupdf is not installed")
        cls._base = Path(tempfile.mkdtemp(prefix="wayseeker-test-"))
        make_person(cls._base / "person")
        if cls.built:
            for name in ("cv", "cover_letter"):
                make_pdf(cls._base / "person", name)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._base, ignore_errors=True)

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="folder of Inês ", dir=self._base))
        shutil.copytree(self._base / "person", self.root, dirs_exist_ok=True)

    # --- files ---
    def path(self, name) -> Path:
        return self.root / name

    def read(self, name) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def data(self, name):
        return json.loads(self.read(name))

    def write(self, name, text) -> Path:
        return write(self.root / name, text if isinstance(text, str) else json.dumps(text, ensure_ascii=False))

    def change(self, name, old, new) -> None:
        text = self.read(name)
        self.assertIn(old, text, f"{name} does not hold the text this test wants to change")
        self.write(name, text.replace(old, new))

    def edit(self, name, change) -> None:
        """Change a JSON file with a function that gets the parsed data."""
        data = self.data(name)
        change(data)
        self.write(name, data)

    # --- scripts ---
    def run_script(self, script, *args, stdin=None, **env) -> subprocess.CompletedProcess:
        clean = {k: v for k, v in os.environ.items() if not k.startswith("WAYSEEKER_")}
        clean.update(WAYSEEKER_ROOT=str(self.root), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        clean.update({k: str(v) for k, v in env.items()})
        done = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=self.root, env=clean, timeout=300,
                              input=(stdin or "").encode("utf-8"), capture_output=True)
        done.out, done.err = (b.decode("utf-8", "replace").replace("\r\n", "\n") for b in (done.stdout, done.stderr))   # Windows ends its lines with two signs
        self.assertNotIn("Traceback", done.err, f"{script} {args}\n{done.err}")
        return done

    def ok(self, script, *args, says="", **more) -> str:
        """Run it; it must end with 0 (and say something). Returns what it printed."""
        done = self.run_script(script, *args, **more)
        self.assertEqual(done.returncode, 0, f"{script} {args}\n{done.out}{done.err}")
        self.assertIn(says, done.out)
        return done.out

    def refused(self, script, *args, code=1, says="", **more) -> str:
        """Run it; it must refuse with this exit code (and say why). Returns everything it printed."""
        done = self.run_script(script, *args, **more)
        self.assertEqual(done.returncode, code, f"{script} {args}\n{done.out}{done.err}")
        self.assertIn(says, done.out + done.err)
        return done.out + done.err

    def verdict(self, script, *args) -> dict:
        """The JSON answer of a validator; exit 0 goes with pass, exit 1 with fail."""
        done = self.run_script(script, *args)
        self.assertIn(done.returncode, (0, 1), done.out + done.err)
        answer = json.loads(done.out)
        self.assertEqual(answer["status"], "fail" if done.returncode else "pass")
        return answer

    # --- the pack ---
    def build(self, name="cv", **more) -> None:
        make_pdf(self.root, name, **more)

    def review(self, verdict="pass", **scores) -> None:
        """What the application-reviewer agent writes into the record."""
        self.edit(RECORD, lambda d: d.update(reviewer={"round": 1, "reviewed_at": "2030-01-04T09:00:00+00:00", "scores": {**SCORES, **scores}, "verdict": verdict,
                                                       "top_fixes": ["[optional] Name the reporting system in the first line."], "unsupported_claims": [],
                                                       "profile_gaps": {"skill_gaps": [{"name": "Netvisor", "importance": "plus", "posting_says": "and so is Netvisor"}],
                                                                        "missing_evidence": [{"name": "Training colleagues", "question": "Whom did you train, and in what?",
                                                                                              "why": "the advert wants help for the team"}]}}))

    def ready_pack(self) -> None:
        """Checked by both validators and passed by the reviewer: only the person's approval is missing."""
        self.assertEqual(self.verdict("validation/validate_form_answers.py", PACK)["fails"], [])
        self.assertEqual(self.verdict("validation/validate_application.py", PACK)["fails"], [])
        self.review()

    def approve(self, words="Yes, send the one to Aurora Têxtil") -> str:
        return self.ok("validation/application_gate.py", PACK, "--approve-from-chat", words)
