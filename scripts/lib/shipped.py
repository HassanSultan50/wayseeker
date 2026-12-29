"""Which files belong to Wayseeker itself, and which ones to the person.

The checks of the texts look only at the first kind, and git may hold only the first kind: everything PERSONAL stays on the
person's computer. The list says the same as .gitignore on purpose, so that a mistake in one of them is found by the other.
"""
from __future__ import annotations

import os
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path

PERSONAL = (
    "master-cv/*", "reference-docs/*", "knowledge/never-claim.txt", "knowledge/company-*.md", "search-and-apply/profile.json", "search-and-apply/config.md",
    "search-and-apply/lanes.md", "search-and-apply/questions.md", "search-and-apply/*/*", "cvs/*", "interviews/*", "profile-updates.md",
    "state/*", ".claude/settings.local.json", "claude.local.md", ".mcp.json", ".env", ".env.*", "*/.env", "*.pdf", "*.doc", "*.docx", "*.odt", "*.rtf", "*.pages",
)
OURS = {"reference-docs/put-your-documents-here.txt"}   # the note that says what the folder is for
SKIP_FOLDERS = {".git", ".venv", "venv", ".tools", "node_modules", "__pycache__", ".playwright-mcp", ".idea", ".vscode"}
BINARY = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".ico", ".pdf", ".zip", ".gz", ".tgz", ".woff", ".woff2", ".ttf", ".otf", ".mp4",
          ".webm", ".pyc", ".docx", ".doc", ".odt", ".pages", ".sqlite", ".db"}


def personal(name: str) -> bool:
    """Whether a path from the root, with forward slashes, belongs to the person. Capitals do not matter, as on Windows and macOS."""
    return name.lower() not in OURS and any(fnmatchcase(name.lower(), pattern) for pattern in PERSONAL)


def tree(root: Path) -> list:
    """Every file below the root as a path with forward slashes, without the folders of git, Python and other programs."""
    out = []
    for folder, below, files in os.walk(root):
        here = Path(folder).relative_to(root)
        below[:] = sorted(d for d in below if d not in SKIP_FOLDERS and (here / d).as_posix() not in ("state/tmp", ".claude/worktrees"))
        out += [(here / f).as_posix() for f in sorted(files)]
    return out


def git(root: Path, *args):
    """The answer of a git command as text; None without git, or when the root is not the top of a repository itself. A
    repository in a folder above, for example one around all documents, does not count, and git is told not to look there."""
    root = Path(root).resolve()
    if not (root / ".git").exists():
        return None
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(root.parent)}
    try:
        done = subprocess.run(["git", "-C", str(root), *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=120, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def tracked(root: Path):
    """The files git holds; None without a repository."""
    said = git(root, "ls-files", "-z", "--cached")
    return None if said is None else sorted(n for n in said.split("\0") if n)


def files(root: Path) -> list:
    """The files of Wayseeker itself: what git holds or would take, else everything that is not personal."""
    said = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    names = tree(root) if said is None else sorted(n for n in said.split("\0") if n and not SKIP_FOLDERS.intersection(n.split("/")))
    return [n for n in names if not personal(n) and (Path(root) / n).is_file()]


def text_of(path: Path):
    """The text of a file, or None for a picture, a PDF and the like."""
    if path.suffix.lower() in BINARY:
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return None
    from paths import decode
    return decode(data)
