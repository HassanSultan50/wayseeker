#!/usr/bin/env python3
"""Where the setup stands (state/setup.json), so that it goes on after a restart at the step where it stopped.

    python scripts/setup/progress.py                        (shows the eleven steps and what comes next)
    python scripts/setup/progress.py start 6
    python scripts/setup/progress.py done 6                 (looks first whether what the step makes is really there)
    python scripts/setup/progress.py skip 11                (only for the steps a person may leave out)
    python scripts/setup/progress.py files                  (makes the person's files from templates/; what is there already stays)
    python scripts/setup/progress.py set mail gmail         (or: none, for every other mail service)
    python scripts/setup/progress.py set calendar google    (or: none)
    python scripts/setup/progress.py set browser chrome     (or: builtin, playwright, none)
    python scripts/setup/progress.py latex <folder>         (the installer: this LaTeX comes before others on the computer)
"""
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import safe_json  # noqa: E402

# number, title, may be left out
STEPS = [
    (1, "look at the computer", False),
    (2, "install what is missing", False),
    (3, "open Wayseeker in Claude", True),
    (4, "test everything with an invented person", False),
    (5, "connect mail, calendar and browser", False),
    (6, "the talk about you and your wishes", False),
    (7, "your master CV, every line confirmed", False),
    (8, "your settings", False),
    (9, "all checks", False),
    (10, "a first look at open jobs, nothing is sent", True),
    (11, "work alone at fixed times, if you want that", True),
]
CHOICES = {"mail": ("gmail", "none"), "calendar": ("google", "none"), "browser": ("chrome", "builtin", "playwright", "none")}
PERSONAL = (paths.PROFILE, paths.CONFIG, paths.SEARCH / "lanes.md", paths.SEARCH / "questions.md", paths.NEVER_CLAIM, paths.PROFILE_UPDATES, paths.NEEDS_REVIEW)
TEMPLATES = {"master-cv.template.md": paths.MASTER_CV, "profile.template.json": paths.PROFILE, "config.template.md": paths.CONFIG,
             "lanes.template.md": paths.SEARCH / "lanes.md", "questions.template.md": paths.SEARCH / "questions.md",
             "never-claim.template.txt": paths.NEVER_CLAIM, "profile-updates.template.md": paths.PROFILE_UPDATES,
             "needs-user-review.template.md": paths.NEEDS_REVIEW}
OPEN = re.compile(r"<[^<>\n]{1,90}>")
NO_OPEN = re.compile(r"<!--.*?-->|<https?://[^>]*>|<[^<>\s]+@[^<>\s]+>", re.S)
# Without these no form can be filled in; everything else may wait until a form asks for it.
NEEDED_ANSWERS = ("Full name", "First name", "Last name", "Email", "Phone", "City", "Country", "Right to work in the home country")


def load() -> dict:
    data = safe_json.load(paths.SETUP, {})
    if not isinstance(data, dict):
        raise paths.PipelineError(f"{paths.rel(paths.SETUP)} must hold one object {{...}}")
    if not isinstance(data.get("steps"), dict):
        data["steps"] = {}
    return data


def status(data: dict, n: int) -> str:
    entry = data["steps"].get(str(n))
    return str(entry.get("status") if isinstance(entry, dict) else entry or "open")


def closed(data: dict, n: int) -> bool:
    return status(data, n) in ("done", "skipped")


def next_step(data: dict):
    return next(((n, title) for n, title, _ in STEPS if not closed(data, n)), None)


def update(change) -> dict:
    """Read, change and write state/setup.json in one go."""
    with safe_json.locked(paths.SETUP):
        data = load()
        change(data)
        safe_json.atomic_save(paths.SETUP, data)
    return data


def mark(data: dict, n: int, how: str) -> None:
    entry = data["steps"].get(str(n))
    entry = entry if isinstance(entry, dict) else {}
    data["steps"][str(n)] = dict(entry, status=how, **{"started_at" if how == "started" else "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})


def missing_for(data: dict, n: int) -> list:
    """What a step should have made and what is not there, in plain words."""
    out = []
    if n == 5 and data.get("mail") not in CHOICES["mail"]:
        out.append("the mail choice is not noted: python scripts/setup/progress.py set mail gmail   (or none)")
    if n == 7:
        if not paths.MASTER_CV.exists():
            return [f"{paths.rel(paths.MASTER_CV)} does not exist yet: python scripts/setup/progress.py files"]
        text = paths.read_text(paths.MASTER_CV)
        left = open_places(text)
        if left:
            out.append(f"{paths.rel(paths.MASTER_CV)} still holds {len(left)} open places of the template (fill them or take the line out): {', '.join(left[:4])}")
        out += [f"the heading \"{j['title']}\" does not name the employer; the form is: ### 4.1 <Job title> -- <Employer>" for j in master(text).jobs if not j["employer"]]
    if n == 8:
        out += [f"{paths.rel(p)} does not exist yet: python scripts/setup/progress.py files" for p in PERSONAL if not p.exists()]
        if paths.PROFILE.exists():
            import settings
            p = settings.raw()
            bad = settings.problems(p)
            out += bad
            if not bad:
                out += [f"{paths.rel(paths.PROFILE)}: {key} is still empty" for key, value in
                        (("candidate.file_name", p["candidate"]["file_name"]), ("home.country", p["home"]["country"]), ("home.code", p["home"]["code"]),
                         ("home.city", p["home"]["city"]), ("home.timezone", p["home"]["timezone"]), ("languages", p["languages"])) if not value]
                out += [f"{paths.rel(paths.PROFILE)}: lane {lane['id']} has no job titles" for lane in p["lanes"] if not lane["titles"]]
            if paths.CONFIG.exists():
                known = settings.standing_answers()
                out += [f"{paths.rel(paths.CONFIG)}: the answer \"{label}\" is still open" for label in NEEDED_ANSWERS if label.lower() not in known]
    if n >= 9:
        out += [f"step {k} ({title}) is still open" for k, title, _ in STEPS if k < min(n, 10) and not closed(data, k)]
    return out


def open_places(text: str) -> list:
    """The places <...> of a template that nobody has filled in yet."""
    return sorted(set(OPEN.findall(NO_OPEN.sub("", text))))


def master(text: str):
    """The master CV as all other scripts read it."""
    import facts
    return facts.MasterCV(text)


def reading(text: str) -> str:
    """What the scripts understood, so that a wrong heading or date is seen now and not in the first application."""
    cv = master(text)
    jobs = "; ".join(f"{j['title']} at {j['employer']}" for j in cv.jobs) or "none"
    return f"The scripts read these jobs: {jobs}. Together about {cv.work_years:.1f} years of work. If that is wrong, correct the headings and the dates of section 4."


def make_files() -> int:
    """Copy every template to its place. A file that is there already holds answers, so it stays as it is."""
    lost = 0
    for name, target in TEMPLATES.items():
        source = paths.CODE / "templates" / name
        if target.exists():
            print(f"there already: {paths.rel(target)}")
        elif source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            safe_json.atomic_write_text(target, paths.read_text(source))
            print(f"made: {paths.rel(target)}")
        else:
            lost += 1
            print(f"MISSING: templates/{name}. Unpack the newest version over this folder (README.md, Update)")
    return 1 if lost else 0


def show(data: dict) -> int:
    signs = {"done": "x", "skipped": "-", "started": ">"}
    for n, title, _ in STEPS:
        print(f"[{signs.get(status(data, n), ' ')}] {n:2}. {title}")
    for key in ("mail", "calendar", "browser"):
        if data.get(key):
            print(f"{key}: {data[key]}")
    step = next_step(data)
    print(f"next: step {step[0]}, {step[1]} (SETUP.md)" if step else "the setup is finished")
    return 0


def main(argv) -> int:
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if not argv or argv == ["show"]:
        return show(load())
    word, rest = argv[0], argv[1:]
    if argv == ["files"]:
        return make_files()
    if word == "set" and len(rest) == 2 and rest[0] in CHOICES:
        if rest[1] not in CHOICES[rest[0]]:
            raise paths.PipelineError(f"{rest[0]} is one of: {', '.join(CHOICES[rest[0]])}")
        update(lambda d: d.__setitem__(rest[0], rest[1]))
        print(f"{rest[0]}: {rest[1]}")
        return 0
    if word == "latex" and len(rest) == 1:
        folder = Path(rest[0]).expanduser()
        if not folder.is_dir():
            raise paths.PipelineError(f"{folder} is not a folder")
        update(lambda d: d.update(latex=str(folder)))
        print(f"LaTeX: {folder}")
        return 0
    if word in ("start", "done", "skip") and len(rest) == 1 and rest[0].isdigit() and 1 <= int(rest[0]) <= len(STEPS):
        n = int(rest[0])
        title, optional = STEPS[n - 1][1:]
        if word == "skip" and not optional:
            raise paths.PipelineError(f"step {n} ({title}) cannot be left out")
        if word == "done":
            gaps = missing_for(load(), n)
            if gaps:
                print(f"step {n} ({title}) is not finished:")
                for gap in gaps:
                    print(f"  - {gap}")
                return 1
        data = update(lambda d: mark(d, n, {"start": "started", "done": "done", "skip": "skipped"}[word]))
        step = next_step(data)
        if n == 7 and word == "done":
            print(reading(paths.read_text(paths.MASTER_CV)))
        print(f"step {n} ({title}): {status(data, n)}." + (f" Next: step {step[0]}, {step[1]}." if step else " The setup is finished."))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    paths.run(main)
