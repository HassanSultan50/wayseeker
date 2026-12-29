#!/usr/bin/env python3
"""Fact check while a pack is written (Rules 1, 91, 98): only what the person can stand behind gets into a file for an employer.

Runs before Write and Edit on the files of a pack (cvs/<company>/<role>/) and on message drafts. Two checks, with the
same functions as the validators (scripts/lib/facts.py, scripts/validation/validate_application.py):
  skills       every item of the skills section and every licence of cv.tex stands in the master CV
  never-claim  no term of knowledge/never-claim.txt is claimed in a CV, a letter, a message or a form answer; a form may
               ask about it, and a No is the right answer
Internal notes (posting.md, jd.md, meta-data.md, reach.md, ats-terms.txt) may name what is missing; they are not checked.

Only new problems stop an edit, so that a file can be repaired step by step. The validators check the finished pack
again. When this hook breaks it says so and lets the writing happen.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for part in ("validation", "lib"):
    sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts" / part))
import hooklib as h  # noqa: E402

INTERNAL = {"posting.md", "jd.md", "meta-data.md", "reach.md", "ats-terms.txt"}
LICENCES = ["Licences and Certificates", "Licenses and Certificates", "Licences", "Licenses", "Certificates", "Certifications"]
NO = re.compile(r"[\W_]*(?:no|none|not|never|0|nein|kein|non|ei|nej|nie|geen|nao|não)\b(?!\s*\.\s*\d)", re.I)
YES = re.compile(r"[\W_]*(?:yes|true|x\b|checked|\d*[1-9]\d*|kyllä|ja|oui|sí|si|sim|tak|basic|good|advanced|expert|fluent)\b", re.I)


# --- the skills of a CV -----------------------------------------------------------------------------

def section(tex: str, headings: list) -> str:
    """The LaTeX below the headings of these names."""
    import text_tools
    names = {text_tools.fold(name) for name in headings}
    parts = re.split(r"\\section\*?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", text_tools.tex_body(tex))
    return "\n\n".join(below for heading, below in zip(parts[1::2], parts[2::2]) if text_tools.fold(text_tools.tex_to_text(heading)) in names)


def unknown(tex: str, master) -> tuple:
    """(entries that the master CV does not hold, number of all entries). Of a licence only the name counts, not who gave it."""
    import settings
    from types import SimpleNamespace
    from validate_application import in_master, skill_items
    found = skill_items(section(tex, settings.cv_headings()["skills"]))
    for line in re.split(r"\n\s*\n|\\\\(?:\[[^\]]*\])?|\\item\b|\\resumeItem\b", section(tex, LICENCES)):
        found += skill_items(line)[:1]
    return [i for i in found if not in_master(SimpleNamespace(master=master), i)], len(found)


# --- the never-claim list ---------------------------------------------------------------------------

def answers(md: str):
    """(question, answer) pairs of a form-answers.md: table rows, "### Q ..." blocks, and lines such as "- Question? **Answer**"."""
    question = ""
    for line in md.splitlines():
        if re.match(r"\s*(?:\|[\s:|-]+\|\s*$|```|$)", line):
            continue
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            yield cells[0], cells[-1] if len(cells) > 1 else ""
        elif line.lstrip().startswith("#"):
            question = line
        else:
            m = re.match(r"(.*?(?:\?|:))[*_\s]+(\S.*)$", line)
            if m and not re.match(r"\W*(?:answer|a)\W*$", m.group(1), re.I):
                yield m.group(1), m.group(2)
            else:
                yield question, m.group(2) if m else line


def claimed(rel: str, text: str, terms: list) -> list:
    """The never-claim terms that this text presents as the person's own."""
    import facts
    import text_tools
    if not terms:
        return []
    if not rel.endswith("/form-answers.md"):
        return facts.claimed_terms(text_tools.tex_to_text(text) if rel.endswith(".tex") else text, terms)
    found = set()
    for question, answer in answers(text):
        if not NO.match(answer):
            found.update(facts.claimed_terms(answer, terms))
            if YES.match(answer):
                found.update(facts.claimed_terms(question, terms))
    return [t for t in terms if t in found]


# --- the hook ---------------------------------------------------------------------------------------

def main(data: dict) -> None:
    tool, inp = h.tool_of(data)
    raw = inp.get("file_path")
    rel = h.inside(raw, data.get("cwd") or str(h.ROOT)) if raw else None
    if rel is None:
        return
    low, name = rel.casefold(), rel.rsplit("/", 1)[-1].casefold()
    pack = h.pack_of(low)
    if not (pack or low.startswith("state/connections-drafts/")) or name in INTERNAL or not name.endswith((".tex", ".md", ".txt")):
        return
    import facts
    before = h.current_text(h.ROOT / rel)
    after = h.text_after(tool, inp, before)

    terms = facts.never_claim()
    old = claimed(low, before, terms)
    new = [t for t in claimed(low, after, terms) if t not in old]
    if new:
        h.block(f"{', '.join(new)}: on the list of what the person never claims (knowledge/never-claim.txt, Rule 98). Take it out. "
                "What is missing is named in meta-data.md, never in a text for the employer (Rule 152.7).")

    if not (pack and name == "cv.tex" and facts.paths.MASTER_CV.exists()):
        return
    master = facts.master_cv()
    missing, total = unknown(after, master)
    old = unknown(before, master)[0]
    missing = [m for m in missing if m not in old]
    if missing:
        shown = ", ".join(missing[:8]) + (" and more" if len(missing) > 8 else "")
        language = re.search(r"\*\*language:\*\*\s*([\w-]+)", h.current_text(h.ROOT / pack[0] / "meta-data.md"), re.I)
        if language and not language.group(1).lower().startswith("en") and len(missing) * 2 > total:
            h.warn(f"the skills of this CV stand in another language than the master CV, so they were not compared: {shown}. Check each one by hand.")
        h.block(f"not in the master CV: {shown} (Rules 1, 91). Write each skill in the words of master-cv/master-cv-v1.md, or leave it out. "
                "If the person has it, the question goes to profile-updates.md.")


if __name__ == "__main__":
    h.run_hook(main, closed=False)
