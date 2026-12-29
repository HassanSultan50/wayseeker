#!/usr/bin/env python3
"""Is the list of job boards search-and-apply/sources.md in order (Rule 168)?

    python scripts/validation/sources_registry_check.py
    python scripts/validation/sources_registry_check.py --ids           (only the ids, one per line)
    python scripts/validation/sources_registry_check.py --strict        (warnings count as well)

The file may hold several tables; every one that begins with the column id has the ten columns id, Board, Region, Lanes, Access,
Query or URL pattern, Cadence, Status, Checked, Notes. Region is any, a region of profile.json or a country code; Lanes is any or
lane ids of profile.json. An active row (live, browser, mcp) has a pattern and a rhythm. When hiring posts on LinkedIn are read
(the row linkedin_posts), they are read in every run, because the run starts with them (Rule 167).
WARN: no board of the person's own country, or a board that a run has not read for a long time.
Exit 0: in order. Exit 1: mistakes. Exit 2: the file is missing.
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import registry  # noqa: E402
import settings  # noqa: E402

ACCESS = ("plain", "script", "browser", "mcp")
CADENCE = {"run": 7, "daily": 14, "weekly": 45, "monthly": 100, "off": None}   # days after which "Checked" is old
STATUS = ("live", "browser", "mcp", "recheck", "listing-only", "dead")
ACTIVE = ("live", "browser", "mcp")


def check(found: list) -> tuple:
    """(mistakes, warnings)."""
    problems, warnings, seen = [], [], set()
    lanes, home = settings.lane_ids(), settings.home()["code"].lower()
    regions = {"any", *settings.regions(), "eu", "us", "row"} - {"home"}
    for r in found:
        i = r["id"]

        def bad(text, name=i, line=r["line"]):
            problems.append(f"line {line}, {name}: {text}")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", i):
            bad("the id has only small letters, digits and _")
        if i in seen:
            bad("this id stands there twice")
        seen.add(i)
        strange = [x for x in r["Region"].split() if x not in regions and not re.fullmatch(r"[a-z]{2}", x)]
        if strange or not r["Region"]:
            bad(f"Region {r['Region']!r} is neither any, one of {', '.join(sorted(regions - {'any'}))}, nor a country code in two small letters")
        strange = [x for x in r["Lanes"].split() if x != "any" and x not in lanes]
        if strange or not r["Lanes"]:
            bad(f"Lanes {r['Lanes']!r} is neither any nor lanes of profile.json ({', '.join(lanes)})")
        for column, allowed in (("Access", ACCESS), ("Cadence", tuple(CADENCE)), ("Status", STATUS)):
            if r[column] not in allowed and (column, r[column]) != ("Access", "curl"):   # the word for plain in version 1.0; people keep their rows
                bad(f"{column} {r[column]!r} is not one of {', '.join(allowed)}")
        checked = r["Checked"]
        if checked != "never" and (not settings.valid_day(checked) or checked > settings.today()):
            bad(f"Checked {checked!r} is neither a day of the past (YYYY-MM-DD) nor never")
            continue
        if r["Status"] in ACTIVE:
            if not r["Query or URL pattern"]:
                bad("an active board needs an address or a search pattern")
            if i == "linkedin_posts" and r["Cadence"] not in ("run", "off"):
                bad(f"the run starts with these posts (Rule 167), so Cadence is run, not {r['Cadence']}; or switch the row off")
            if r["Cadence"] == "off":
                bad(f"Status {r['Status']} says it is read, Cadence off says it is not; to switch a board off write off and listing-only")
            limit = CADENCE.get(r["Cadence"])
            if limit and checked != "never" and (date.fromisoformat(settings.today()) - date.fromisoformat(checked)).days > limit:
                warnings.append(f"{i}: read last on {checked}; a run reads it {'every time' if r['Cadence'] == 'run' else r['Cadence']}, or it gets the status recheck")
        elif r["Status"] == "dead" and checked == "never":
            bad("a dead board needs the day it was found dead in Checked")
    if home and found and not any(r["Region"].split() == [home] and r["Status"] in ACTIVE for r in found):
        warnings.append(f"no board of the home country ({home}) is active: five to eight rows make the difference (sources.md, section 3)")
    return problems, warnings


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="sources_registry_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", action="store_true", help="only the ids")
    ap.add_argument("--strict", action="store_true", help="warnings count as well")
    a = ap.parse_args(argv)
    if not paths.SOURCES.exists():
        print("FAIL: search-and-apply/sources.md is missing; take it from the newest version of Wayseeker (README.md)")
        return 2
    found, problems = registry.rows(paths.read_text(paths.SOURCES))
    if a.ids:
        print("\n".join(r["id"] for r in found))
        return 0
    if not found and not problems:
        problems.append("no table with the column id was found")
    more, warnings = check(found)
    problems += more
    for label, lines in (("PROBLEM", problems), ("WARN", warnings)):
        for line in lines:
            print(f"  {label}: {line}")
    active = [r["id"] for r in found if r["Status"] in ACTIVE]
    if problems or (a.strict and warnings):
        print(f"FAIL: {len(problems)} mistake(s), {len(warnings)} warning(s) in search-and-apply/sources.md (Rule 168)")
        return 1
    print(f"PASS: {len(found)} job boards, {len(active)} active" + (f", {len(warnings)} warning(s)" if warnings else "") + " (Rule 168)")
    return 0


if __name__ == "__main__":
    paths.run(main)
