#!/usr/bin/env python3
"""Copy everything that belongs to the person: documents, facts, settings, applications, contacts, lists, answers.

    python scripts/setup/backup.py "D:/Backup/wayseeker-backup.zip"    (one file; a file that is there already is never replaced)
    python scripts/setup/backup.py <folder>                            (new and changed files go there, nothing is deleted there;
                                                                        for example a clone of your own PRIVATE repository)
    python scripts/setup/backup.py --list                              (only shows what belongs to it)

The programs, the rules and the templates are not in it, they come from the public repository. Nothing is sent anywhere.
Bringing it back: set Wayseeker up again, unpack the file into the new folder, then type /setup.
"""
import json
import os
import shutil
import sys
import zipfile
from datetime import datetime
from fnmatch import fnmatch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "lib")]
import paths  # noqa: E402
import safe_json  # noqa: E402

# Everything that .gitignore names as personal, and the list of job boards, which the setup adapts.
WHAT = ("master-cv", "reference-docs", "cvs", "interviews", "state", "profile-updates.md", "knowledge/never-claim.txt", "knowledge/company-*.md",
        "search-and-apply/*.json", "search-and-apply/*.md", "search-and-apply/*/")
# Leftovers, and what is true only for this computer or this moment.
NOT = (f"reference-docs/{paths.DOCUMENTS_NOTE}", "state/tmp/*", "state/run.json", "state/.*", "*.lock", "*.part", "*.bak", "*.aux", "*.log", "*.out", "*/.DS_Store", "*/Thumbs.db", "*/desktop.ini")
THIS_COMPUTER = ("python", "latex")
AGAIN_ELSEWHERE = ("1", "2", "3", "4", "5")   # the steps of the setup that another computer needs as well


def personal_files() -> list:
    """All files of the person, as paths from the root."""
    found = set()
    for pattern in WHAT:
        for p in sorted(paths.ROOT.glob(pattern.rstrip("/"))):
            if pattern.endswith("/") and not p.is_dir():
                continue
            for f in p.rglob("*") if p.is_dir() else [p]:
                name = f.relative_to(paths.ROOT).as_posix()
                if f.is_file() and not any(fnmatch(name, n) for n in NOT):
                    found.add(name)
    return sorted(found)


def content(name: str) -> bytes:
    """The bytes for the copy. In state/setup.json the paths of this computer and its first five steps are left out, so that
    the setup on another computer begins with the installation and keeps the rest."""
    data = (paths.ROOT / name).read_bytes()
    if name == "state/setup.json":
        try:
            d = json.loads(data.decode("utf-8"))
            d = {k: v for k, v in d.items() if k not in THIS_COMPUTER}
            d["steps"] = {k: v for k, v in (d.get("steps") or {}).items() if k not in AGAIN_ELSEWHERE}
            data = (json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        except (ValueError, AttributeError):
            pass
    return data


def free_name(target: Path) -> Path:
    """The wished name, or the same one with the date: an older backup may be the only good one."""
    if not target.exists():
        return target
    now = datetime.now()
    for stamp in (now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d-%H%M%S")):
        other = target.with_name(f"{target.stem}-{stamp}{target.suffix}")
        if not other.exists():
            return other
    raise paths.PipelineError(f"{target} exists already; choose another name")


def to_zip(target: Path, names: list) -> Path:
    target = free_name(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for name in names:
                info = zipfile.ZipInfo.from_file(paths.ROOT / name, name, strict_timestamps=False)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, content(name))
        with zipfile.ZipFile(part) as z:
            broken = z.testzip()
        if broken:
            raise paths.PipelineError(f"the copy of {broken} is damaged; is the disk full?")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return target


def to_folder(target: Path, names: list) -> int:
    """Copy new and changed files; the number of them."""
    refuse_public(target)
    changed = 0
    for name in names:
        data, there = content(name), target / name
        if there.is_file() and there.read_bytes() == data:
            continue
        there.parent.mkdir(parents=True, exist_ok=True)
        part = there.with_name(there.name + ".part")
        part.write_bytes(data)
        shutil.copystat(paths.ROOT / name, part)
        os.replace(part, there)
        changed += 1
    return changed


def refuse_public(target: Path) -> None:
    """A clone of a repository that everybody can read is no place for a backup."""
    import doctor
    git = doctor.find_git() if any((p / ".git").exists() for p in (target, *target.parents)) else None
    if not git:
        return
    _, said = doctor.call([git, "-C", str(target), "remote", "-v"])
    for remote in sorted({line.split()[1] for line in said.splitlines() if len(line.split()) > 1}):
        if doctor.everybody_can_read(remote):
            raise paths.PipelineError(f"everybody can read {remote}. Nothing was copied. Make that repository private first, or take another folder")


def main(argv) -> int:
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    names = personal_files()
    if argv[0] == "--list":
        print("\n".join(names) if names else "there is nothing of the person here yet")
        return 0
    if not (paths.MASTER_CV.exists() or paths.PROFILE.exists() or paths.APPLICATIONS.exists()):
        raise paths.PipelineError("there is nothing to save here yet: no facts, no settings, no applications")
    target = Path(argv[0]).expanduser()
    target = (target if target.is_absolute() else Path.cwd() / target).resolve()
    if target == paths.ROOT or paths.ROOT in target.parents:
        raise paths.PipelineError("a backup inside the Wayseeker folder gets lost together with it; choose another place, for example another disk or your home folder")
    size = sum((paths.ROOT / n).stat().st_size for n in names)
    if target.suffix.lower() == ".zip":
        done = to_zip(target, names)
        print(f"saved: {len(names)} files, {size / 1e6:.1f} MB before packing, in {done}")
    else:
        changed = to_folder(target, names)
        print(f"saved: {changed} new or changed files of {len(names)}, {size / 1e6:.1f} MB in all, in {target}")
        if (target / ".git").exists():
            print("now commit and push there")
    print("It holds your whole job search. Keep it where only you can read it.")
    return 0


if __name__ == "__main__":
    paths.run(main)
