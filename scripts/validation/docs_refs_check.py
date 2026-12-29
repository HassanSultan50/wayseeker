#!/usr/bin/env python3
"""Do the texts name only what exists (Rule 132)? A renamed file or option leaves instructions behind that nobody can follow.

    python scripts/validation/docs_refs_check.py

Looks at every file of Wayseeker itself, not at the person's own files:
- a path such as knowledge/fit-rubric.md or scripts/lib/tracker.py exists, and so does the target of every link, with its heading;
- a file name without a folder in the .md files, such as `tracker.py`, belongs to a file that exists;
- a command "python scripts/..." names a script, a sub-command and options that exist.
Names with a placeholder (<company>, *) and personal files, which exist only after the setup, are left out.
Exit 0: everything exists. Exit 1: one line for each name that does not.
"""
import argparse
import ast
import functools
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import shipped  # noqa: E402

KINDS = (".md", ".py", ".sh", ".ps1", ".yml", ".json", ".tex", ".txt")
ENDINGS = r"(?:md|py|sh|ps1|json|txt|tex|yml|pdf)"
PATH = re.compile(rf"(?<![\w/<>*.\\$}}-])(?:\./|\.\\)?((?:\.claude|\.github|scripts|knowledge|templates|example|search-and-apply|tests)[/\\][\w./\\-]*\.{ENDINGS})(?![\w<>*/\\-])")
NAME = re.compile(rf"`([\w.-]+\.{ENDINGS})`")
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(<?([^)\s>]+)>?\)")
COMMAND = re.compile(r"\bpython3?\s+(scripts/[\w/]+\.py)([^`\n]*)")
# Names the texts use without a folder for files that a pack, an interview or the state folder gets.
OTHERS = {"cv.pdf", "cover_letter.pdf", "prep.md", "notes.md", "learnings.md", "rejections.md", "queue.json", "applications.json", "connections.json",
          "settings.local.json", "setup.json", "row.json", "run.json"}


@functools.lru_cache(None)
def words_of(script: str) -> set:
    """Every text constant of a script: sub-commands and options stand there word for word."""
    tree = ast.parse(paths.read_text(paths.ROOT / script))
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


@functools.lru_cache(None)
def headings(name: str) -> set:
    """The addresses GitHub gives the headings of a file."""
    out = set()
    for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", shipped.text_of(paths.ROOT / name) or "", re.M):
        slug = re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")
        out.add(slug if slug not in out else f"{slug}-{sum(1 for x in out if re.fullmatch(re.escape(slug) + r'(-[0-9]+)?', x))}")
    return out


def command_problems(line: str) -> list:
    out = []
    for script, rest in COMMAND.findall(line):
        if not (paths.ROOT / script).is_file():
            continue   # named already as a missing path
        known = words_of(script)
        rest = re.split(r"\s\(|\s#|[;)|]|\.\s|,\s", rest + " ", maxsplit=1)[0]
        first = re.match(r"\s+([a-z][a-z-]+)(?=\s)", rest)
        if first and "add_subparsers" in paths.read_text(paths.ROOT / script) and first.group(1) not in known:
            out.append(f"{script} has no command {first.group(1)!r}")
        out += [f"{script} has no option {o}" for o in re.findall(r"(?<![\w-])--[a-z][a-z-]*", rest) if o not in known and o != "--help"]
    return out


def link_problem(name: str, target: str) -> str:
    if re.match(r"[a-z][a-z0-9+.-]*:|//", target, re.I):
        return ""
    file, _, anchor = target.partition("#")
    here = Path(name).parent
    try:
        aim = (paths.ROOT / here / file).resolve().relative_to(paths.ROOT.resolve()).as_posix() if file else name
    except ValueError:
        return f"the link {target} leads out of this folder"
    if shipped.personal(aim):
        return ""
    if not (paths.ROOT / aim).exists():
        return f"the link {target} leads to nothing"
    return "" if not anchor or not aim.endswith(".md") or anchor.lower() in headings(aim) else f"the link {target} names a heading that does not exist"


def check(name: str, names: set) -> list:
    out = []
    for n, line in enumerate((shipped.text_of(paths.ROOT / name) or "").splitlines(), 1):
        found = []
        for hit in PATH.findall(line):
            path = re.sub(r"[\\/]+", "/", hit)
            if not shipped.personal(path) and "YYYY" not in path and not (paths.ROOT / path).exists():
                found.append(f"{path} does not exist")
        found += command_problems(line)
        if name.endswith(".md"):
            found += [f"no file has the name {x}" for x in NAME.findall(line) if x not in names and "YYYY" not in x]
            found += [p for p in (link_problem(name, t) for t in LINK.findall(line)) if p]
        out += [f"{name}:{n}: {f}" for f in dict.fromkeys(found)]
    return out


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="docs_refs_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.parse_args(argv)
    files = [f for f in shipped.files(paths.ROOT) if f.endswith(KINDS) and not f.startswith("tests/")]
    names = {f.rsplit("/", 1)[-1] for f in shipped.files(paths.ROOT)} | OTHERS
    names |= {n.replace(".template.", ".") for n in names}   # what the setup makes from a template
    problems = [p for f in files for p in check(f, names)]
    for p in problems:
        print(f"  PROBLEM: {p}")
    if problems:
        print(f"FAIL: {len(problems)} name(s) of something that does not exist, in {len(files)} files")
        return 1
    print(f"PASS: {len(files)} files name only files, commands and options that exist")
    return 0


if __name__ == "__main__":
    paths.run(main)
