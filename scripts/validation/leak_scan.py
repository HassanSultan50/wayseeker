#!/usr/bin/env python3
"""Leak scan (Rule 68): no secret lies in this folder, and nothing about a person goes into the public repository.

    python scripts/validation/leak_scan.py                      (all files)
    python scripts/validation/leak_scan.py --public             (and: does git hold a personal file?)
    python scripts/validation/leak_scan.py --denylist <file>    (and: does one of these terms stand in a file?)
    python scripts/validation/leak_scan.py --git-log            (every commit as well: author, message and change)
    --root <folder> looks at another folder

In every file, the person's own ones included: keys and tokens, private keys, passwords, card numbers, bank accounts.
In the files that git holds or would take: the path of somebody's home folder, email addresses (addresses of example.com and
no-reply addresses are fine), the terms of the denylist, and hooks with the full path of a program in .claude/settings.json;
those belong into .claude/settings.local.json, which stays on this computer. The tests have invented people: Ana, Inês, Sam.
A denylist has one term per line; a line that begins with re: is a regular expression, # begins a comment. Keep it OUTSIDE this folder.
A finding shows only the ends of the term. Exit 0: clean. Exit 1: findings.
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import shipped  # noqa: E402

VALUE = r"[^\s<>{}()\[\]$%]"   # what a password is made of; a bracket or a $ means code or a placeholder
SECRETS = [
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-style-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9]{32,}\b")),
    ("stripe-secret-key", re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("card-number", re.compile(r"(?<![\w-])(?:(?:\d{4}[ -]){3}\d{1,4}|3[47]\d{2}[ -]\d{6}[ -]\d{5})(?![\w-])")),
    ("card-number", re.compile(r"(?<![\w/=.-])(?:4\d{15}|5[1-5]\d{14}|2[2-7]\d{14}|3[47]\d{13})(?![\w-])")),
    ("bank-account", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")),
    ("password", re.compile(r"\b(?:password|passwd|pwd|passcode|kennwort|passwort|salasana|lösenord|contraseña|senha|mot de passe|hasło|wachtwoord)\b[*_`\"' ]*"
                            rf"(?:[:=]|\bis\b)[*_`\"' ]*(?={VALUE}*\d)(?={VALUE}*[^\W\d_]){VALUE}{{6,}}", re.I)),
    ("key", re.compile(rf"\b(?:api[_ -]?key|access[_ -]?(?:key|token)|client[_ -]?secret|auth[_ -]?token|secret[_ -]?key)\b[*_`\"' ]*[:=][*_`\"' ]*"
                       rf"(?={VALUE}*\d)(?={VALUE}*[A-Za-z])[A-Za-z0-9_+/=.-]{{20,}}", re.I)),
    ("password", re.compile(r"://[^/\s:@<>{}$]+:[^/\s@<>{}$]{4,}@")),
]
ABOUT_PEOPLE = [
    ("home-path", re.compile(r"(?<![A-Za-z]:)/(?:Users|home)/(?P<account>[^/\\:*?\"'<>|`$(){}\s][^/\\:*?\"'<>|`$(){}\n]*)/")),
    ("home-path", re.compile(r"\b[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)(?P<account>[^/\\:*?\"'<>|`$(){}\s][^/\\:*?\"'<>|`$(){}\n]*)[\\/]", re.I)),
    ("email", re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
]
NOBODY = {"you", "user", "username", "name", "me", "example", "shared", "public", "runner", "runneradmin", "linuxbrew"}   # accounts that name nobody
INVENTED = {"ana", "inês", "ines", "sam"}   # the invented people of the folder tests/
PROGRAM_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|/|~|\\\\)")


def email_allowed(address: str) -> bool:
    local, _, domain = address.lower().rpartition("@")
    return (local in ("noreply", "no-reply") or domain.endswith("noreply.github.com")
            or re.fullmatch(r"(?:[\w-]+\.)*example\.(?:com|org|net)", domain) is not None
            or domain.endswith((".example", ".test", ".invalid", ".localhost")) or address.lower() in ("git@github.com", "git@gitlab.com"))


def luhn(number: str) -> bool:
    """Whether digits can be a card number: the last one follows from the others."""
    digits = [int(c) for c in number if c.isdigit()]
    total = sum(d if n % 2 == 0 else sum(divmod(2 * d, 10)) for n, d in enumerate(reversed(digits)))
    return 13 <= len(digits) <= 19 and digits[0] in (2, 3, 4, 5, 6) and total % 10 == 0


def iban(number: str) -> bool:
    s = number.replace(" ", "")
    return 15 <= len(s) <= 34 and int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def is_finding(kind: str, m, where: str) -> bool:
    if kind == "email":   # what stands before the @ of a web address is no mailbox (and may be a password)
        return not email_allowed(m.group(0)) and not re.search(r"://[^\s/]*$", m.string[:m.start()])
    if kind == "home-path":
        account = unicodedata.normalize("NFC", unquote(m.group("account"))).lower()
        return account not in NOBODY and not (where.startswith("tests/") and account in INVENTED)
    if kind == "card-number":
        return luhn(m.group(0))
    return iban(m.group(0)) if kind == "bank-account" else True


def mask(term: str) -> str:
    """The ends of a term, so that the report itself holds no secret."""
    term = term.strip()
    if len(term) <= 4:
        return term[:1] + "*" * (len(term) - 1)
    keep = 2 if len(term) < 12 else 4
    return term[:keep] + "*" * (len(term) - 2 * keep) + term[-keep:]


def scan_line(where: str, line: str, rules: list) -> list:
    out = []
    for kind, pattern in rules:
        for m in pattern.finditer(line):
            if is_finding(kind, m, where):
                out.append(f"{where}: [{kind}] " + ("(the value is not shown)" if kind in ("password", "key") else mask(m.group(0))))
    return out


def load_denylist(path) -> list:
    out = []
    for raw in paths.read_text(path).splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(("denylist", re.compile(line[3:] if line.startswith("re:") else re.escape(line), re.I)))
    return out


def shared_hooks(root: Path) -> list:
    """Hooks in the settings file that everybody gets, started with a program path of one computer."""
    f = root / ".claude" / "settings.json"
    try:
        hooks = json.loads(paths.read_text(f)).get("hooks") if f.is_file() else None
    except (ValueError, AttributeError):
        return [".claude/settings.json: [settings] is not valid JSON"]

    def commands(value):
        if isinstance(value, dict):
            yield from (str(v) for k, v in value.items() if k == "command")
            value = list(value.values())
        for v in value if isinstance(value, list) else []:
            yield from commands(v)
    if any(PROGRAM_PATH.match(c.strip().strip('"')) for c in commands(hooks)):
        return [".claude/settings.json: [hooks] started with the full path of a program of this computer; they belong into .claude/settings.local.json. "
                "Take them out here, then: python scripts/setup/enable_hooks.py"]
    return []


def in_git(root: Path) -> list:
    """Personal files that git holds although they must stay on the computer."""
    names = shipped.tracked(root)
    return [f"{n}: [personal file] git holds it. Take it out, it stays on the computer: git rm --cached \"{n}\"" for n in names or [] if shipped.personal(n)]


def git_log(root: Path) -> list:
    said = shipped.git(root, "log", "--all", "-p", "--no-color", "--format=commit %H%nauthor %an <%ae>%ncommitter %cn <%ce>%n%n%B") or ""
    commit, out = "?", []
    for line in said.splitlines():
        if re.fullmatch(r"commit [0-9a-f]{40}", line):
            commit = line[7:19]
        else:
            out.append((f"git log {commit}", line))
    return out


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="leak_scan.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(paths.ROOT), metavar="FOLDER")
    ap.add_argument("--denylist", metavar="FILE", help="private terms, one per line, kept outside this folder")
    ap.add_argument("--public", action="store_true", help="also: does git hold a personal file")
    ap.add_argument("--git-log", action="store_true", help="also: every commit")
    a = ap.parse_args(argv)
    root = Path(a.root).expanduser().resolve()
    if a.denylist and not Path(a.denylist).expanduser().is_file():
        print(f"REFUSED: the denylist {a.denylist} does not exist")
        return 2
    deny = load_denylist(Path(a.denylist).expanduser()) if a.denylist else []
    public = set(shipped.files(root))
    every = sorted(public | set(shipped.tree(root)) | set(shipped.tracked(root) or []))
    found = shared_hooks(root) + (in_git(root) if a.public else [])
    held = set(shipped.tracked(root) or [])
    for name in every:
        open_to_all = name in public or name in held
        if open_to_all:
            found += scan_line(f"{name} (path)", name, deny)
        for n, line in enumerate((shipped.text_of(root / name) or "").splitlines(), 1):
            found += scan_line(f"{name}:{n}", line, SECRETS + (ABOUT_PEOPLE + deny if open_to_all else []))
    if a.git_log:
        for where, line in git_log(root):
            found += scan_line(where, line, SECRETS + ABOUT_PEOPLE + deny)
    more = (", git log" if a.git_log else "") + (f", {len(deny)} denylist term(s)" if deny else "")
    if found:
        print("\n".join(found))
        print(f"FAIL: {len(found)} finding(s) in {len(every)} file(s){more} (Rule 68)")
        return 1
    print(f"PASS: nothing found in {len(every)} file(s){more} (Rule 68)" + ("" if not a.public else "; git holds no personal file" if held else "; there is no git here, so nothing can be published by it"))
    return 0


if __name__ == "__main__":
    paths.run(main)
