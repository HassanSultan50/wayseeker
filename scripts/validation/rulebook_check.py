#!/usr/bin/env python3
"""Is RULEBOOK.md whole (Rule 132)? Every rule has a reason and a file that enforces it, and every rule somebody cites exists.

    python scripts/validation/rulebook_check.py

A rule is a heading "### Rule <number>. <title>" with a line "*Why:*" and a line "*Enforced by:*" that names files in backticks.
FAIL: a number that is used twice; a rule without one of the two lines; a file that does not exist; a number from section C
(not in use, merged, retired) that is a rule again; a number from 171 to 499, which later versions of Wayseeker need (own
rules start at 500); a citation such as Rule 155 or Rule 152.7 in any file of Wayseeker that no rule and no guidance stands behind.
Exit 0: whole. Exit 1: one line for each problem.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import shipped  # noqa: E402

RULE = re.compile(r"^### Rule (\d+)\. (.+)$", re.M)
FILE = re.compile(r"`((?:\.claude|scripts|knowledge|templates|search-and-apply)/[^`\s<>*]+)`")
NUMBER = r"\d{1,3}(?:\.\d{1,2})?(?![\d%]|[.,]\d)"
CITED = re.compile(rf"\b[Rr]ules?:? ({NUMBER}(?:(?:, (?:and |or )?| and | or | to |/){NUMBER})*)")
SHORT = re.compile(rf"\(({NUMBER}(?:, {NUMBER})*)\)")   # (155, 162), the way CLAUDE.md and .claude/rules/ write it
SHORT_FILES = re.compile(r"CLAUDE\.md|AGENTS\.md|\.claude/rules/[^/]+\.md")
FREE = range(171, 500)
SKILLS = (".md", ".py", ".txt", ".tex", ".json", ".sh", ".ps1", ".yml")


def part(text: str, letter: str) -> str:
    """The section "## B. ..." of the rulebook."""
    m = re.search(rf"^## {letter}\. .*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def bodies(text: str) -> dict:
    """{number: text below the heading}, up to the next heading."""
    found = list(RULE.finditer(text))
    out = {}
    for m, following in zip(found, [*found[1:], None]):
        body = text[m.end():following.start() if following else len(text)]
        out.setdefault(int(m.group(1)), re.split(r"^## ", body, maxsplit=1, flags=re.M)[0])
    return out


def out_of_use(section: str) -> set:
    """The numbers of section C: all of "not used" and "retired", and those before "into" of "merged"."""
    out = set()
    for kind, rest in re.findall(r"^- (Not used in this version|Merged|Retired): (.+)$", section, re.M):
        for piece in rest.split(";"):
            out |= {int(n) for n in re.findall(r"\d+", piece.split(" into ")[0] if kind == "Merged" else piece)}
    return out


def check_rules(text: str) -> list:
    problems, rules = [], bodies(text)
    if not rules:
        return ["no rules found; a rule begins with a heading like ### Rule 1. Never invent"]
    numbers = [int(m.group(1)) for m in RULE.finditer(text)]
    problems += [f"Rule {n} stands there twice" for n in sorted({n for n in numbers if numbers.count(n) > 1})]
    problems += [f"Rule {n} was given up (section C); a number is never used again" for n in sorted(out_of_use(part(text, "C")) & set(numbers))]
    problems += [f"Rule {n}: the numbers 171 to 499 are kept for later versions of Wayseeker; own rules start at 500" for n in sorted(set(numbers) & set(FREE))]
    for n, body in rules.items():
        if "*Why:*" not in body:
            problems.append(f"Rule {n} has no line *Why:*")
        enforced = re.search(r"^\*Enforced by:\*(.*?)(?=\n\s*\n|\Z)", body, re.M | re.S)
        if not enforced:
            problems.append(f"Rule {n} has no line *Enforced by:* (what nothing enforces is guidance and stands in part B)")
            continue
        files = FILE.findall(enforced.group(1))
        if not files:
            problems.append(f"Rule {n} names no file behind *Enforced by:*")
        problems += [f"Rule {n}: {f} does not exist" for f in files if not (paths.ROOT / f).exists()]
    return problems


def known(text: str) -> set:
    """Every number that may be cited: the rules, their points (152.7), and the guidance of part B."""
    rules, out = bodies(text), set()
    for n, body in rules.items():
        points = re.findall(rf"^- \*\*{n}\.(\d+)\*\*|^(\d+)\. ", body, re.M)
        out |= {str(n)} | {f"{n}.{a or b}" for a, b in points}
    for group in re.findall(r"\((\d+(?:, \d+)*)\)", part(text, "B")):
        out |= set(group.split(", "))
    return out


def citations(name: str, text: str) -> list:
    """[(line, number)] of every rule the text names; "91 to 99" counts with both ends."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        groups = CITED.findall(line) + (SHORT.findall(line) if SHORT_FILES.fullmatch(name) else [])
        out += [(n, x) for group in groups for x in re.findall(NUMBER, group)]
    return out


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="rulebook_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.parse_args(argv)
    book = paths.ROOT / "RULEBOOK.md"
    if not book.exists():
        print("FAIL: RULEBOOK.md is missing")
        return 1
    text = paths.read_text(book)
    problems, may, cited = check_rules(text), known(text), 0
    for name in shipped.files(paths.ROOT):
        if not name.endswith(SKILLS):
            continue
        for line, number in citations(name, shipped.text_of(paths.ROOT / name) or ""):
            cited += 1
            if number not in may:
                problems.append(f"{name}:{line} names Rule {number}, which does not exist in this version")
    for p in problems:
        print(f"  PROBLEM: {p}")
    if problems:
        print(f"FAIL: {len(problems)} problem(s) in the rulebook")
        return 1
    print(f"PASS: {len(bodies(text))} rules, each with its reason and a file that enforces it; {cited} citations, all known")
    return 0


if __name__ == "__main__":
    paths.run(main)
