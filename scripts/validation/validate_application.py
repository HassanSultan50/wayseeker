#!/usr/bin/env python3
"""The hard checks on one application pack, before the reviewer and before the person approves (Rule 155).

    python scripts/validation/validate_application.py cvs/<company>/<role>
    python scripts/validation/validate_application.py cvs/<company>/<role> --optional-fixes "<what was changed>"
                                                       (after a pass: keeps the review, Rule 155.3; never for a corrected claim)

It compares the pack with the advert, the master CV, the never-claim list, the templates and the settings, and writes
the block "validator" of state/application-reviews/<company>__<role>.json. When a PDF changed since the last check, the
review of the old one no longer counts and the approval is gone; an unchanged pack keeps both.
Exit 0: pass. Exit 1: fail, every reason is printed. Exit 2: the pack or something it needs is missing.

A FAIL has to be repaired: a missing file or a PDF that was not built from its .tex; too many pages or a line past the
margin; a name or an address no machine can read; an employer, title, date, number, skill or tool the master CV does not
hold; a term of the never-claim list; years that add up to less; a heading outside the list; a placeholder, a long dash,
a bar in a sentence, a banned phrase, a confession; passages copied from the advert; a score below the floor, an open
blocker, a missing line in meta-data.md; nobody named in reach.md. A WARNING is read and decided.

Word lists (banned phrases, confessions, claims of years) are English and count only for an English pack: the line
"> **language:** fi" in meta-data.md turns them off. Everything else is checked in every language; the
usual section names of other languages are known (scripts/lib/settings.py).
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import facts  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402

LETTER_WORDS = (250, 420)
RUN = 6             # this many shared words in a row are a copied passage (Rule 155)
RUN_TOO_LONG = 10   # one of this length fails
RUNS_TOO_MANY = 3   # so do this many shorter ones
HEADINGS = ("Profile", "Technical Skills", "Skills", "Work Experience", "Research Experience", "Projects", "Education",
            "Licences and Certificates", "Licenses and Certificates", "Awards", "Languages")
ON_REQUEST = {"publications": r"publication", "references": r"referee|reference", "referees": r"referee|reference"}
DETERMINERS = {"a", "an", "the", "our", "your", "its", "their", "my", "his", "her", "this", "that", "these", "those"}
SQUEEZED = r"\\(?:small|footnotesize|scriptsize|tiny|linespread|setstretch|fontsize|enlargethispage|scalebox|resizebox)(?![A-Za-z])"

# In every language. The last line catches what stands in the templates and has to be replaced.
PLACEHOLDERS = re.compile(
    r"\[(?:ADD|CONFIRM|TODO|TBD|INSERT|FILL)[^\]]*\]|\bTODO\b|\bTBD\b|\bXXX+\b|[Ll]orem ipsum|<<[^<>]*>>|<(?:\d\.\s)?[A-Z][^<>\n]{2,200}>|(?<![\\\w])\{[a-z_]{2,30}\}"
    r"|\bFull Name\b|Job Title of the Advert|\bFocus Area\b|\bCity, Country\b|you@example\.com|\+000 00 000 0000|linkedin\.com/in/your-name|\bMon YYYY\b")
BANNED = re.compile(r"\bpassionate about\b|\bdelv(?:e|es|ing)\b|\bleverag(?:e|es|ed|ing)\b|\bexcited (?:to|about|by)\b|\bthrilled\b|\bworld[- ]class\b|\bcutting[- ]edge\b"
                    r"|\bideal candidate\b|\bI am writing to (?:apply|express)\b|\bto whom it may concern\b", re.I)
CONFESSIONS = re.compile(
    r"\bI (?:still )?lack\b|\bI have (?:not|never)\b(?! (?:only|just|missed|had (?:a|an) (?:wrong|error|accident)))|\bI haven['’]t\b|\bI do not (?:yet )?(?:have|know|speak)\b|\bI don['’]t (?:yet )?(?:have|know|speak)\b"
    r"|\bnever (?:worked|used|done)\b|\bto be honest\b|\bnot yet (?:used|worked|done|learned)\b|\b(?:although|though|while) I (?:have no|lack|am not)\b"
    r"|\b(?:no|little|limited) (?:professional |commercial |direct |hands-on )?experience (?:with|in|of)\b|\bonly (?:basic|a course|from a course|academic)\b"
    r"|\bunfortunately\b|\bmy (?:only )?weakness\b|\bgrowing interest in\b", re.I)
LOWERS = re.compile(r"\bacademic only\b|\bsome exposure to\b|\bbasic (?:knowledge|understanding|skills)\b|\bfamiliar(?:ity)? with\b", re.I)
STUDY = re.compile(r"\bECTS\b|\bGPA\b|\bgrade average\b|\bcredit points?\b|\bsemesters?\b", re.I)
GENERAL_CONTACTS = re.compile(r"^(?:the |our |a )?(?:hiring|recruit\w*|hr|human resources?|people|talent|application|contact|team|company|unknown|nobody|none|n/?a|tbd|not found|to be found)\b", re.I)


class Findings:
    def __init__(self):
        self.fails, self.warnings = [], []

    def fail(self, text):
        self.fails += [text] if text not in self.fails else []

    def warn(self, text):
        self.warnings += [text] if text not in self.warnings else []

    def add(self, hard, text):
        (self.fail if hard else self.warn)(text)


class Pack:
    """Everything the checks compare."""

    def __init__(self, job_dir: Path):
        self.dir = job_dir
        self.meta = packs.meta(job_dir)
        self.english = packs.english(self.meta)
        self.company, self.role = packs.title(job_dir)
        self.role = re.sub(r"\s*\([^()]*\)", "", self.role).strip() or self.role   # (m/f/d), (full-time)
        self.master, self.never = facts.master_cv(), facts.never_claim()
        self.person = settings.person()
        self.posting = self._read("posting.md") or self._read("jd.md")
        self.notes = packs.company_notes(job_dir.parent.name, self.company)
        self.tex = {name: self._read(name.replace(".pdf", ".tex")) for name in (packs.CV, packs.LETTER)}
        self.raw, self.text = {}, {}

    def _read(self, name: str) -> str:
        p = self.dir / name
        return paths.read_text(p) if p.is_file() else ""

    def sections(self) -> list:
        """The sections of cv.tex: [(heading, LaTeX below it)]."""
        body = tt.tex_body(self.tex[packs.CV])
        parts = re.split(r"\\section\*?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", body)
        return [(re.sub(r"\s+", " ", tt.tex_to_text(h)).strip(), t) for h, t in zip(parts[1::2], parts[2::2])]

    def cv_header(self) -> str:
        return tt.tex_to_text(re.split(r"\\section\*?\s*\{", tt.tex_body(self.tex[packs.CV]))[0])

    def letter_body(self) -> str:
        """The letter from the greeting on: what stands below its bold subject line."""
        body = tt.tex_body(self.tex[packs.LETTER])
        subject = re.search(r"\\textbf\s*\{", body)
        if not subject:
            return tt.tex_to_text(body)
        depth, i = 1, subject.end()
        while i < len(body) and depth:
            i += 2 if body[i] == "\\" else 1
            depth += {"{": 1, "}": -1}.get(body[i - 1], 0) if body[i - 2:i - 1] != "\\" else 0
        return tt.tex_to_text(body[i:])


# --- the files, the header of meta-data.md, the notes ------------------------------------------------

def check_files(p: Pack, out: Findings) -> None:
    for name in packs.FILES:
        if not (p.dir / name).is_file():
            hint = {"posting.md": "save the advert word for word (Rule 152.4)", "reach.md": "name the person behind the role (Rule 157)",
                    packs.ANSWERS: "write the answers of the form (Rule 50)", packs.CV: "build it with python scripts/build_pdf.py",
                    packs.LETTER: "build it with python scripts/build_pdf.py"}.get(name, "Rule 78")
            out.fail(f"{name} is missing: {hint}")
    known = set(packs.FILES)
    for f in sorted(p.dir.iterdir()):
        if f.name in known or f.name.startswith(".") or f.name.lower() in ("thumbs.db", "desktop.ini") or f.suffix.lower() == ".pdf":
            continue
        out.warn(f"{f.name} does not belong into a pack (Rule 78): messages stand in state/connections-drafts/, temporary files in state/tmp/")
    for name in (packs.CV, packs.LETTER):
        main = p.dir / name
        named = packs.copies(p.dir, name)
        for copy in named:
            if main.exists() and packs.sha(copy) != packs.sha(main):
                out.fail(f"{copy.name} is not identical to {name} (Rule 78): build {name.replace('.pdf', '.tex')} again, the build renews its copy")
        if main.exists() and not named and settings.file_name():
            out.warn(f"the named copy of {name} is missing (Rule 78): build {name.replace('.pdf', '.tex')} again, the build makes {packs.copy_name(p.dir, name)}")
    if (p.dir / "ats-terms.txt").exists() and not any(tier == "T1" for tier, _ in packs.terms(p._read("ats-terms.txt"))):
        out.fail("ats-terms.txt has no term under T1: (Rule 150: the terms of the advert in four tiers, one per line)")
    if (p.dir / "posting.md").exists():
        advert = p._read("posting.md")
        if not packs.posting_url(p.dir) and not re.search(r"\bpasted\b", advert[:600], re.I):
            out.warn("posting.md does not show the address of the advert on top (Rule 152.4: address, date, source; without an address: \"pasted by the person\" and the date)")
        if len(advert) < 500:
            out.warn("posting.md is very short: it must hold the whole advert word for word, not a summary (Rule 152.4)")
    if (p.dir / "jd.md").exists() and len(re.findall(r"^\s*\|.*\|.*\|", p._read("jd.md"), re.M)) < 4:
        out.warn("jd.md has no evidence map (Rule 155.1): the table | Requirement | Kind | Best proof | Strength |")


def check_meta(p: Pack, out: Findings) -> dict:
    """Rules 89, 135, 152.2, 165, 169: the header of meta-data.md. Returns the "fit" block of the review record."""
    m, floor, never = p.meta, settings.fit_floor(), settings.your_call_floor()
    fit = {"score": m["score"], "user_directed": m["user_directed"], "rubric": {}, "blockers": m["blockers"]}
    if not m["exists"]:
        return fit
    if not re.search(r"^#[ \t]+.+[ \t]at[ \t]+\S", m["text"], re.M):
        out.warn("meta-data.md does not begin with '# <Role> at <Company>'; the copies of the PDFs take their names from this line")
    if m["score"] is None:
        out.fail("meta-data.md: honest_match_score is missing (Rule 89; how: knowledge/fit-rubric.md)")
    for name, value in (("honest_match_reason", m["reason"] or None), ("submission_blockers", m["blockers"]), ("ceiling_reason", m["ceiling"])):
        if value is None:
            out.fail(f"meta-data.md: {name} is missing (Rule 89)")
    if m["blockers"] and m["blockers"].strip().lower() not in ("[]", "[ ]", "none", "no"):
        out.fail(f"meta-data.md: submission_blockers is not empty ({m['blockers']}), so this application is not possible (Rules 135, 136)")
    for name, allowed, rule in (("lane", settings.lane_ids(), 165), ("region", settings.regions(), 169)):
        if not m[name]:
            out.warn(f"meta-data.md: {name} is missing (Rule {rule}): > **{name}:** {' | '.join(allowed)}")
        elif m[name] not in allowed:
            out.fail(f"meta-data.md: {name} {m[name]!r} is not one of {', '.join(allowed)} (profile.json, Rule {rule})")
        else:
            fit[name] = m[name]
    if not m["rubric"]:
        out.fail("meta-data.md: the rubric line is missing (Rule 89; form: knowledge/fit-rubric.md section 4)")
    else:
        for part, most in packs.RUBRIC:
            hit = re.search(rf"{part}\s*:?\s*(\d+(?:[.,]\d+)?)\s*/\s*{most}\b", m["rubric"], re.I)
            if not hit:
                out.fail(f"meta-data.md: the rubric does not say {part} n/{most}")
                continue
            fit["rubric"][part] = float(hit.group(1).replace(",", "."))
            if fit["rubric"][part] > most:
                out.fail(f"meta-data.md: {part} {hit.group(1)}/{most} is more than there is to get")
        hit = re.search(r"penalt(?:y|ies)\s*:?\s*[-−–]?\s*(\d+(?:[.,]\d+)?)", m["rubric"], re.I)
        fit["rubric"]["penalties"] = -float(hit.group(1).replace(",", ".")) if hit else 0.0
        if m["score"] is not None and len(fit["rubric"]) == len(packs.RUBRIC) + 1:
            total = sum(fit["rubric"].values())
            if m["score"] > total + 0.26:   # the score is rounded to the nearest half point
                out.fail(f"meta-data.md: the score {m['score']:g} is higher than its components add up to ({total:g}); a ceiling can lower it, nothing can raise it")
            elif m["score"] < total - 0.51 and (m["ceiling"] or "none").strip().lower() in ("", "none", "no", "-"):
                out.warn(f"meta-data.md: the components add up to {total:g}, the score is {m['score']:g}: name the gate in ceiling_reason")
    if m["score"] is not None:
        if m["score"] < never:
            out.fail(f"the score {m['score']:g} is below {never:g}: such a pack is never built, whoever asks (Rule 135)")
        elif m["score"] < floor and not m["user_directed"]:
            out.fail(f"the score {m['score']:g} is below the floor of {floor:g}: only when the person decided for this job by name, then user_directed: yes (Rules 135, 163)")
    for heading in ("Weakest point", "What would fix it"):
        found = re.findall(rf"^#{{1,4}}[ \t]*{heading}", m["text"], re.M | re.I)
        if not found or not (packs.section(m["text"], heading) or "").strip():
            out.fail(f"meta-data.md: the section '## {heading}' is missing or empty (Rule 152.2)")
        elif len(found) > 1:
            out.warn(f"meta-data.md: '## {heading}' stands there {len(found)} times; one point, not a list (Rule 152.2)")
    return fit


def check_reach(p: Pack, out: Findings) -> None:
    """Rule 157: reach.md names the person behind the role, or says that nobody was found and where that was looked up."""
    text = p._read("reach.md")
    if not text:
        return
    part = packs.section(text, "Warm path")
    if part is None:
        out.fail("reach.md has no section '## Warm path' (Rule 157): 'Contact: <First Last>, <job>' and 'Channel: ...', or 'Contact: none found' with "
                 "the pages checked and the fallback")
        return
    plain = re.sub(r"[*_`]", "", part)
    if re.search(r"\b(?:contact|person|name)\s*:\s*none found", plain, re.I):
        if not re.search(r"https?://|\b(?:page|site|source|linkedin|advert|checked|searched|looked)\b", re.sub(r"none found", "", plain, flags=re.I), re.I):
            out.fail("reach.md says that nobody was found, but not which pages were checked (Rule 157)")
        else:
            out.warn("reach.md: nobody was found for the warm path; the fallback has to do (Rule 157)")
        return
    who = re.search(r"\b(?:contact|person|name)\s*:\s*(.+)", plain, re.I)
    name = re.split(r"[,(;·|]|\s-{1,2}\s|\s[–—]\s", who.group(1), maxsplit=1)[0].strip() if who else ""
    if not name or name.startswith("<") or GENERAL_CONTACTS.match(name) or name[:1].islower() or "@" in name:
        out.fail("reach.md names nobody under '## Warm path' (Rule 157): write 'Contact: <First Last>, <job>', or 'Contact: none found' with the pages checked")
    elif not re.search(r"\bchannel\s*:", plain, re.I):
        out.fail("reach.md has no line 'Channel:' under '## Warm path' (Rule 157): email, LinkedIn or phone")


# --- the PDFs ----------------------------------------------------------------------------------------

def check_pdf(p: Pack, name: str, out: Findings) -> None:
    """Pages, the build, and what a machine reads (Rules 82, 100, 103, 150)."""
    path, tex = p.dir / name, name.replace(".pdf", ".tex")
    if not path.exists():
        return
    pages = tt.pdf_pages(path)
    p.raw[name] = tt.pdf_raw_text(path)
    p.text[name] = tt.clean_pdf_text(p.raw[name])
    most = settings.cv_max_pages() if name == packs.CV else 1
    if pages > most:
        out.fail(f"{name} has {pages} pages, the limit is {most} (Rule 100): take out the weakest lines, never a smaller font or margin")
    if p.tex[name]:
        built = safe_json.load(paths.BUILDS, {}).get(paths.rel(path)) or {}
        again = f"python scripts/build_pdf.py {paths.rel(p.dir / tex)}"
        if built.get("pdf_sha256") != packs.sha(path):
            out.fail(f"{name} was not built with {again} (Rule 82), so nobody knows whether it shows the present text; run it")
        elif built.get("tex_sha256") != packs.sha(p.dir / tex):
            out.fail(f"{tex} was changed after {name} was built; run {again}")
        elif built.get("overfull"):
            out.fail(f"{name}: {len(built['overfull'])} line(s) run past the margin (Rule 100): " + " | ".join(built["overfull"][:3]))
        source = tt.tex_body(p.tex[name])
        if "\\raggedright" not in p.tex[name]:
            out.fail(f"{tex} has lost \\raggedright (Rule 103): copy the first part of the template again")
        squeezed = re.search(SQUEEZED, source)
        if squeezed:
            out.fail(f"{tex} uses {squeezed.group(0)} (Rule 100: never a smaller font or tighter lines): take out text instead")
        template = paths.ROOT / "templates" / ("cv-template.tex" if name == packs.CV else "letter-template.tex")
        for what, pattern in (("the font size", r"\\documentclass\s*\[[^\]]*\]"), ("the margins", r"\\usepackage\s*\[[^\]]*\]\s*\{geometry\}")):
            ours, theirs = (re.search(pattern, t) for t in (p.tex[name], paths.read_text(template) if template.exists() else ""))
            if theirs and re.sub(r"\s", "", ours.group(0) if ours else "") != re.sub(r"\s", "", theirs.group(0)):
                out.fail(f"{tex} changes {what} of the template (Rule 100)")
    flat = tt.fold(p.text[name])
    if len(flat) < 200:
        out.fail(f"{name} holds almost no text a machine can read; build it from the template (Rule 82)")
        return
    if p.person["name"] and tt.fold(p.person["name"]) not in flat:
        out.fail(f"{name}: the name {p.person['name']} (config.md) cannot be read in the PDF")
    if name == packs.CV:
        squashed = re.sub(r"\s", "", p.text[name])
        if p.person["email"] and p.person["email"].lower() not in squashed.lower():
            out.fail(f"{name}: the email address {p.person['email']} (config.md) cannot be read in the PDF")
        digits = re.sub(r"\D", "", p.person["phone"])
        if digits and digits[-7:] not in re.sub(r"\D", "", p.text[name]):
            out.warn(f"{name}: the phone number of config.md is not in the CV")
    if re.search("[ﬀ-ﬆ]", p.raw[name]):
        out.fail(f"{name}: joined letters such as ﬁ stand in the text, which breaks words for a machine; copy the first part of the template again (Rule 150)")
    if tt.join_accents(p.raw[name]) != p.raw[name] or "\ufffd" in p.raw[name] or "(cid:" in p.raw[name]:
        out.fail(f"{name}: letters with accents fall apart when a machine reads the PDF; copy the first part of the template again (Rule 150)")
    if p.tex[name]:
        read = set(facts.words(p.text[name]))
        lost = [w for w in dict.fromkeys(facts.words(tt.tex_to_text(p.tex[name]))) if len(w) > 4 and w not in read]
        if len(lost) > 0.25 * max(1, len(read)):
            out.fail(f"{name}: a machine cannot read many words of {tex}: {', '.join(lost[:8])}")
        elif len(lost) > 3:
            out.warn(f"{name}: words of {tex} that a machine does not find in the PDF: {', '.join(lost[:8])}")


# --- the CV ------------------------------------------------------------------------------------------

def check_headings(p: Pack, out: Findings) -> dict:
    """Rules 101, 102. Returns {"skills": LaTeX, "experience": [LaTeX, ...]} for the next checks."""
    own = settings.cv_headings()
    kinds = {k: {tt.fold(h) for h in own[k]} for k in own}
    allowed = {tt.fold(h) for h in HEADINGS} | set().union(*kinds.values())
    found, strange = {"skills": [], "experience": [], "education": []}, []
    for heading, tex in p.sections():
        key = tt.fold(heading)
        for kind, names in kinds.items():
            if key in names:
                found[kind].append(tex)
        if key not in allowed and not (key in ON_REQUEST and re.search(ON_REQUEST[key], p.posting, re.I)):
            strange.append(heading)
    if strange and p.english:   # a CV in another language has the usual headings of that language
        out.fail(f"cv.tex: {', '.join(strange)} is not on the list of headings (Rules 101, 102): Profile, Technical Skills or Skills, Work Experience, "
                 "Research Experience, Projects, Education, Licences and Certificates, Awards, Languages")
    if p.tex[packs.CV]:
        for kind, need in (("skills", True), ("experience", False), ("education", False)):
            if not found[kind]:
                out.add(need, f"cv.tex has no section for the {kind} under a known name ({', '.join(own[kind][:3])}); the usual names of other languages are known, any other name goes into cv_headings of profile.json (Rule 102)")
    return found


def check_jobs(p: Pack, found: dict, out: Findings) -> None:
    """Rules 94, 97, 99: every employer, title and date of the CV as the master CV has them."""
    for tex in found["experience"]:
        for args in tt.tex_arguments(tex, "resumeSubheading"):
            title, when, employer = (re.sub(r"\s+", " ", tt.tex_to_text(a)).strip() for a in (args + ["", "", ""])[:3])
            if not employer:
                out.warn(f"cv.tex: '{title}' names no employer")
                continue
            jobs = p.master.jobs_at(employer)
            if not jobs:
                out.fail(f"cv.tex: the employer '{employer}' does not stand in section 4 of the master CV (Rules 94, 99): ### 4.N <Title> -- <Employer>")
                continue
            if title and not p.master.same_title(title, jobs):
                named = any(facts.contains(facts.phrase(j["text"]), title) for j in jobs)
                if not named:
                    out.add(p.english, f"cv.tex: the title '{title}' at {employer} is not the one of the master CV ({'; '.join(j['title'] for j in jobs)}) (Rule 94)"
                            + ("" if p.english else "; is it a true translation?"))
            text = "\n".join(j["text"] for j in jobs)
            theirs = facts.month_years(text)
            wrong = sorted(facts.month_years(when, words=p.english) - theirs) if theirs else []
            if wrong:
                out.fail(f"cv.tex: {', '.join(f'{m}/{y}' for y, m in wrong)} at {employer} is not a date of the master CV (Rule 97)")
            if p.english and re.search(facts.NOW, when) and not re.search(facts.NOW, text):
                out.fail(f"cv.tex: '{when}' at {employer}, but in the master CV this job has ended (Rule 97)")
            years = sorted(facts.years_in(when) - facts.years_in(text))
            if years:
                out.fail(f"cv.tex: {', '.join(years)} at {employer} does not stand in the master CV (Rule 97)")


def skill_items(tex: str) -> list:
    """The entries of a skills section: split at commas, semicolons, dots and line ends, without a label such as Tools:."""
    out = []
    for line in re.split(r"\n\s*\n|\\\\(?:\[[^\]]*\])?|\\item\b|\\resumeItem\b", tex):
        line = re.sub(r"\(([^)]*)\)", r", \1,", re.sub(r"\s+", " ", tt.tex_to_text(line)))
        for part in re.split(r"[,;|•·]|\s[–—-]\s", re.sub(r"^[^:,]{1,40}:\s+", "", line.strip())):
            part = re.sub(r"^[^:]{1,40}:\s+", "", part).strip().rstrip(".").strip()
            if re.search(r"[^\W\d_]", part):
                out.append(part)
    return list(dict.fromkeys(out))


def in_master(p: Pack, item: str) -> bool:
    if p.master.has(item):
        return True
    parts = [x.strip() for x in re.split(r"\s+(?:and|&|or|with)\s+|/|\s*\+\s+", item) if x.strip()]
    return len(parts) > 1 and all(p.master.has(x) for x in parts)


def check_skills(p: Pack, found: dict, out: Findings) -> None:
    """Rules 1, 91: every entry of the skills section stands in the master CV."""
    items = [i for tex in found["skills"] for i in skill_items(tex)]
    missing = [i for i in items if not in_master(p, i)]
    if not missing:
        return
    if not p.english and len(missing) * 2 > len(items):
        out.warn("cv.tex: the skills are written in another language than the master CV, so they could not be compared; check each one by hand: " + ", ".join(missing[:10]))
        return
    out.fail(f"cv.tex: skills that the master CV does not show: {', '.join(missing[:10])} (Rules 1, 91). Take the master CV's own words, leave it out, or put the question into profile-updates.md")


def check_terms(p: Pack, out: Findings) -> None:
    """The never-claim list (Rule 98), and names of tools from ats-terms.txt that only the advert knows (Rules 1, 149)."""
    own_names = (p.company, p.role)
    for name, text in p.text.items():
        hits = facts.claimed_terms(text, p.never, own_names)
        if hits:
            out.fail(f"{name}: {', '.join(hits)} stands in knowledge/never-claim.txt (Rule 98); take it out, or name it as what the person wants to learn next")
    listed = list(dict.fromkeys(t for _, t in packs.terms(p._read("ats-terms.txt"))))
    terms = [t for t in listed if not facts.contains(facts.phrase(" ".join(own_names)), t) and not in_master(p, t) and t not in p.never]
    for name in (packs.CV, packs.LETTER):
        claimed, rest = unproven(p.text.get(name, ""), terms, p.posting)
        if claimed:
            out.add(name == packs.CV and p.english, f"{name}: names {', '.join(claimed)}, which the master CV does not show (Rules 1, 91)")
        if rest and name == packs.CV and p.english:
            out.warn(f"{name}: words of the advert that the master CV puts differently: {', '.join(rest[:8])}. Is the same work behind them?")


def unproven(text: str, terms: list, advert: str) -> tuple:
    """What a text takes from terms the master CV does not show: (names of tools and the like it claims, ordinary words)."""
    seen, advert = facts.phrase(text), re.sub(r"\s+", " ", advert)
    used = [t for t in terms if facts.contains(seen, t)]
    names = [t for t in used if re.search(r"[A-Z][a-z]*[A-Z]|\d|[+#]", t) or re.search(rf"[a-z,] {re.escape(t)}\b", advert) and t[:1].isupper()]
    claimed = [t for t in names if any(facts.contains(facts.phrase(s), t) and not facts.LEARNING.search(s) for s in facts.sentences(text))]
    return claimed, [t for t in used if t not in names]


# --- the words of CV and letter -------------------------------------------------------------------------

def check_words(p: Pack, out: Findings) -> None:
    """Rules 2, 20, 152.6, 152.7, 153: what never stands in a text for an employer."""
    for name, text in p.text.items():
        flat = re.sub(r"\s+", " ", text)
        for m in PLACEHOLDERS.finditer(flat):
            out.fail(f"{name}: '{m.group(0)[:60]}' is a placeholder (Rule 20)")
        if "—" in text or re.search(r"(?<![\d\s])\s–\s(?!\d)|(?<=\d) – (?=[a-zà-ÿ])", re.sub(r"[ \t]+", " ", _without_dates(text))):
            out.fail(f"{name}: a long dash in a sentence (Rule 2): use a comma, a colon or 'and'")
        if not p.english:
            continue
        for pattern, why in ((BANNED, "a banned phrase (Rule 152.6)"), (CONFESSIONS, "a sentence that says what is missing (Rule 152.7)")):
            for m in pattern.finditer(flat):
                out.fail(f"{name}: '{_around(flat, m)}': {why}")
        if re.search(r"\betc\b\.?", flat):
            out.fail(f"{name}: 'etc.' (Rule 20): name the things or leave them out")
        for m in LOWERS.finditer(flat):
            out.warn(f"{name}: '{_around(flat, m)}' makes the person smaller than they are (cv-rules.md section 7)")
    sections = p.sections()
    sentences = [tt.tex_to_text(t) for _, t in sections[:1]]   # the profile comes first, whatever its name
    sentences += [tt.tex_to_text(arg) for _, t in sections for args in tt.tex_arguments(t, "resumeItem") for arg in args]
    if any("|" in t for t in sentences) or "|" in p.letter_body():
        out.fail("a bar | in a sentence (Rule 2): it separates the items of the CV header and the date of a line, nothing else")
    if p.english:
        profile = next((tt.tex_to_text(t) for h, t in sections if tt.fold(h) == "profile"), "")
        if STUDY.search(profile):
            out.warn(f"cv.pdf: '{STUDY.search(profile).group(0)}' in the profile; the profile speaks about the work (Rule 153)")


def _without_dates(text: str) -> str:
    """Date ranges in any language keep their dash: 2023 – 2025, Mar 2023 – Present, syyskuu 2019 –."""
    return re.sub(r"\d{4}\s*–\s*(?:[^\W\d_]+\.?\s*)?(?:\d{4})?", " ", text)


def _around(text: str, m) -> str:
    return text[max(0, m.start() - 20):m.end() + 30].strip()


def own_years(p: Pack, name: str, text: str) -> list:
    """Every "<n> years of ..." that the person says about themselves: [(n, the words, (wrong for sure, why))] (Rule 107)."""
    out = []
    for sentence in facts.sentences(re.sub(r"\s+", " ", text)) if p.english and p.master.work_years and name in (packs.CV, packs.LETTER) else ():
        if name == packs.LETTER and (not re.search(r"\b(?:I|my|me)\b", sentence) or re.search(r"\byours?\b|\byou\b", sentence, re.I)):
            continue   # a sentence about the employer
        out += [(n, words, p.master.years_problem(n)) for n, words in facts.years_claims(sentence)]
    return out


def check_numbers(p: Pack, out: Findings) -> None:
    """Rules 1, 153: every number stands in the master CV or in the advert, for the letter also on the employer's page or in the standing answers.
    Years of work are counted from the dates (Rule 107) or stand in a row "Years: ..." of config.md."""
    advert = facts.numbers(p.posting)
    standing = settings.standing_answers()
    answers = "\n".join(standing.values())
    cv = "\n".join(tt.tex_to_text(t) for _, t in p.sections())
    texts = {packs.CV: (cv, facts.numbers("\n".join(v for k, v in standing.items() if re.match(r"years?\b", k, re.I)))),
             packs.LETTER: (p.letter_body(), facts.numbers(p.notes) | facts.numbers(answers) | facts.numbers(p.role))}
    texts.update({name: (text, facts.numbers(answers)) for name, text in p.text.items() if name not in texts})
    for name, (text, more) in texts.items():
        claims = own_years(p, name, text)
        for _, words, (wrong, why) in claims:
            if why:
                out.add(wrong, f"{name}: '{words}': {why}")
        counted = {f"{n:g}" for n, _, (wrong, _) in claims if not wrong}
        unknown = sorted(facts.numbers(text) - p.master.numbers - advert - more - counted, key=lambda n: float(n) if re.fullmatch(r"\d+(\.\d+)?", n) else 0)
        if unknown:
            out.fail(f"{name}: numbers that stand neither in the master CV nor in the advert: {', '.join(unknown)} (Rule 1)")
    years = sorted(facts.years_in(cv) - p.master.years)
    if years:
        out.fail(f"cv.pdf: years that do not stand in the master CV: {', '.join(years)} (Rule 97)")
    now = settings.now_local().year
    years = sorted(facts.years_in(p.letter_body()) - p.master.years - facts.years_in(p.posting + p.notes) - {str(now), str(now + 1)})
    if years:
        out.warn(f"cover_letter.pdf: {', '.join(years)} stands neither in the master CV nor on the employer's page; is it right?")
    raw = [n for n in facts.numbers(cv) if re.fullmatch(r"\d{3,}", n) and not re.search(rf"\b(?:ISO|EN|DIN|SFS|IFRS|IAS|§)\s*{n}", cv)]
    if raw:
        out.warn(f"cv.pdf: raw figures ({', '.join(sorted(raw, key=int))}): a size is said in plain words, a change as a percentage (Rule 153)")


# --- the letter and the advert ----------------------------------------------------------------------------

AT = re.compile(r"\b[Aa]t ((?:(?!I\b)[A-ZÀ-ÞĀ-Ž][\w&.'’-]*)(?:\s+(?:&|of|de|da|do|la|for|the|(?!I\b)[A-ZÀ-ÞĀ-Ž][\w&.'’-]*))*)")
NO_PLACE_OF_WORK = {"christmas", "easter", "midsummer", "new year", "home", "school", "university", "level", "ramadan", "eid", "monday", "tuesday",
                    "wednesday", "thursday", "friday", "saturday", "sunday", "night", "first"}


def check_letter(p: Pack, out: Findings) -> None:
    """Rules 95, 152.5: the right employer, no invented one, the length."""
    body, whole = p.letter_body(), p.text.get(packs.LETTER, "")
    if not whole or not body.strip():
        return
    key = tt.company_key(p.company)
    squashed = tt.fold(whole).replace(" ", "")
    if key and key not in squashed:
        out.fail(f"cover_letter.pdf does not name {p.company}; is it the letter to another employer?")
    if key and key not in tt.fold(p.text.get(packs.CV, "")).replace(" ", "") and packs.CV in p.text:
        out.warn(f"cv.pdf does not name {p.company}: once in the profile, spelled exactly (cv-rules.md section 5)")
    for other in other_employers(p):
        if re.search(rf"(?<!\w){re.escape(other)}(?!\w)", whole):
            out.warn(f"cover_letter.pdf names {other}, another employer of your list; is that meant?")
    if p.english:
        known = facts.phrase(p.master.text + "\n" + p.company + "\n" + p.posting + "\n" + p.notes)
        for sentence in facts.sentences(re.sub(r"\s+", " ", body)):
            if not re.search(r"\b(?:I|my|we)\b", sentence):
                continue
            for m in AT.finditer(sentence):
                name = re.sub(r"[.,'’-]+$", "", m.group(1)).strip()
                if name.casefold() not in NO_PLACE_OF_WORK and not facts.contains(known, name) and not p.master.jobs_at(name):
                    out.fail(f"cover_letter.pdf: 'at {name}', which is no employer of the master CV (Rule 95)")
    lines = [part for part in re.split(r"\n\s*\n", body) if len(part.split()) > 7]
    count = sum(len(part.split()) for part in lines)
    if not LETTER_WORDS[0] <= count <= LETTER_WORDS[1]:
        out.warn(f"cover_letter.pdf: {count} words between greeting and sign-off; the letter has {LETTER_WORDS[0]} to {LETTER_WORDS[1]} (letter-guide.md section 2)")


def other_employers(p: Pack) -> list:
    """Employers of the queue and the tracker that have nothing to do with this pack: a copied letter still names them."""
    import day_queue
    import tracker
    names = {str(r.get("company") or "") for r in list(day_queue.load()["candidates"].values()) + tracker.load_rows()}
    known = facts.phrase("\n".join((p.master.text, p.posting, p.notes, p.company)))
    return sorted(n for n in names if len(n) > 4 and n[:1].isupper() and not tt.same_company(n, p.company) and not facts.contains(known, n))


def shared_runs(doc: list, advert: list, n: int = RUN) -> list:
    """Every run of n or more words that stands in both texts."""
    grams = {tuple(advert[i:i + n]) for i in range(len(advert) - n + 1)}
    hit = [False] * len(doc)
    for i in range(len(doc) - n + 1):
        if None not in doc[i:i + n] and tuple(doc[i:i + n]) in grams:
            hit[i:i + n] = [True] * n
    out, i = [], 0
    while i < len(doc):
        j = i
        while j < len(doc) and hit[j]:
            j += 1
        if j > i:
            out.append(" ".join(doc[i:j]))
        i = max(j, i + 1)
    return out


def _tokens(text: str, leave_out: list, small_words: bool) -> list:
    """The words of a text; the job title and the employer's name become None, so that no run goes over them."""
    ws = [w for w in facts.words(text) if small_words or w not in DETERMINERS]
    for phrase in leave_out:
        k = [w for w in facts.words(phrase) if small_words or w not in DETERMINERS]
        i = 0
        while k and i <= len(ws) - len(k):
            if ws[i:i + len(k)] == k:
                ws[i:i + len(k)] = [None]
            i += 1
    return ws


def check_copied(p: Pack, out: Findings) -> dict:
    """Rule 155.1: the advert's terms, never its sentences."""
    report, leave_out = {}, [p.role, p.company]
    for name, text in p.text.items():
        if name not in (packs.CV, packs.LETTER):   # an essay may repeat the question it answers
            text = " ".join(s for s in re.split(r"(?<=[.?!])\s+", text) if not s.strip().endswith("?"))
        elif name == packs.LETTER and p.tex[name]:
            text = p.letter_body()
        runs = shared_runs(_tokens(text, leave_out, True), _tokens(p.posting, leave_out, True))
        if p.english:   # and once without the small words, so that "your" for "our" hides nothing
            seen = " | ".join(" ".join(w for w in r.split() if w not in DETERMINERS) for r in runs)
            runs += [r for r in shared_runs(_tokens(text, leave_out, False), _tokens(p.posting, leave_out, False)) if r not in seen]
        report[name] = runs
        shown = " | ".join(f'"{r}"' for r in runs[:6])
        if any(len(r.split()) >= RUN_TOO_LONG for r in runs) or len(runs) >= RUNS_TOO_MANY:
            out.fail(f"{name}: {len(runs)} passage(s) copied from the advert (Rule 155). Keep its terms, write your own sentences: {shown}")
        elif runs:
            out.warn(f"{name}: six words or more in a row that also stand in the advert (Rule 155), write them differently: {shown}")
    return report


def check_language(p: Pack, out: Findings) -> None:
    """The word lists are English; say so when the CV is not and meta-data.md does not tell."""
    if p.meta["language"] or not p.text.get(packs.CV):
        return
    ws = re.findall(r"[^\W\d_]+", p.text[packs.CV].casefold())
    small = sum(w in ("the", "and", "of", "in", "to", "for", "with", "a", "on", "from", "by") for w in ws)
    if len(ws) > 60 and small < 0.04 * len(ws):
        out.warn("the CV does not look English: add the line '> **language:** <code>' (fi, de, pt ...) to the header of meta-data.md, so that the right checks run")


# --- the record --------------------------------------------------------------------------------------------

def save_block(job_dir: Path, block: dict, optional_fixes: str) -> str:
    """Write the block "validator" and decide what the review and the approval are still worth. Returns a note for the reader."""
    path = packs.review_path(job_dir)
    note = ""
    with safe_json.locked(path):
        data = packs.load_review(job_dir)
        old = data.get("validator") or {}
        answers = old.get("form_answers")
        if answers and answers.get("sha256") == block["files"].get(packs.ANSWERS):
            block["form_answers"] = answers
        data["validator"] = block
        data.pop("withdrawn", None)   # somebody builds it again, so the person wants it after all

        def pdfs(files):
            return {k: v for k, v in (files or {}).items() if k.endswith(".pdf")}
        same_pdfs = pdfs(old.get("files")) == pdfs(block["files"]) and bool(old.get("files"))
        reviewer = data.get("reviewer")
        if reviewer and not same_pdfs:
            if optional_fixes and packs.passed_review(reviewer):
                reviewer.setdefault("optional_fixes", []).append({"what": optional_fixes, "at": settings.now_iso()})
                note = "the review stays valid: only optional fixes, noted for the person"
            else:
                data.setdefault("review_history", []).append(data.pop("reviewer"))
                note = "the PDFs changed, so the review of the old ones no longer counts: the application-reviewer reads this pack again"
        approval = data.get("approval")
        if approval and (approval.get("sha256") != block["files"] or block["status"] != "pass"):
            data.pop("approval")
            note += ("; " if note else "") + "the approval is gone, the person approves the new files"
        reviewed = packs.passed_review(data.get("reviewer") or {})
        data["status"] = ("validation_failed" if block["status"] != "pass" else "approved" if data.get("approval") else "reviewed" if reviewed else "validated")
        packs.save_review(job_dir, data)
    return note


def validate(job_dir: Path) -> dict:
    """Run every check; returns the block "validator" without writing it."""
    out, p = Findings(), Pack(job_dir)
    check_files(p, out)
    fit = check_meta(p, out)
    check_reach(p, out)
    for name in (packs.CV, packs.LETTER):
        check_pdf(p, name, out)
    shas = {packs.sha(p.dir / n) for n in (packs.CV, packs.LETTER) if (p.dir / n).exists()}
    for f in sorted(p.dir.glob("*.pdf")):
        if f.name not in (packs.CV, packs.LETTER) and f not in packs.copies(p.dir, packs.CV) + packs.copies(p.dir, packs.LETTER) and packs.sha(f) not in shas:
            p.text[f.name] = tt.pdf_text(f)   # an essay or another document the form asks for
    check_language(p, out)
    found = check_headings(p, out)
    check_jobs(p, found, out)
    check_skills(p, found, out)
    check_terms(p, out)
    check_words(p, out)
    check_numbers(p, out)
    check_letter(p, out)
    echo = check_copied(p, out)
    if len(p.text) > 2:
        same = set.intersection(*(set(re.findall(r"\d+(?:[.,]\d+)?\s?%", t)) for t in p.text.values()))
        if same:
            out.warn(f"the same figure in every document ({', '.join(sorted(same))}): tell another part of the story in each")
    return {"status": "fail" if out.fails else "pass", "checked_at": settings.now_iso(), "fails": out.fails, "warnings": out.warnings,
            "jd_echo": echo, "fit": fit, "files": packs.hashes(job_dir)}


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="validate_application.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", metavar="cvs/<company>/<role>")
    ap.add_argument("--optional-fixes", default="", metavar="WHAT", help="only optional fixes were made after a pass; the review stays valid")
    a = ap.parse_args(argv)
    job_dir = packs.find(a.pack)
    if not (job_dir / "posting.md").exists() and not (job_dir / "jd.md").exists():
        print(f"STOPPED: {paths.rel(job_dir)} has neither posting.md nor jd.md; save the advert word for word first (Rule 152.4)", file=sys.stderr)
        return 2
    block = validate(job_dir)
    note = save_block(job_dir, block, a.optional_fixes.strip())
    shown = {"status": block["status"], "fails": block["fails"], "warnings": block["warnings"], "review_file": paths.rel(packs.review_path(job_dir))}
    print(json.dumps({**shown, **({"note": note} if note else {})}, indent=2, ensure_ascii=False))
    return 0 if block["status"] == "pass" else 1


if __name__ == "__main__":
    paths.run(main)
