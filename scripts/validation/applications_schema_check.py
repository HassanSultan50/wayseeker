#!/usr/bin/env python3
"""Is every row of the tracker state/applications.json complete (Rules 160, 113, 48, 157)?

    python scripts/validation/applications_schema_check.py
    python scripts/validation/applications_schema_check.py --strict      (warnings count as well)

FAIL: a missing or unknown value; a status that is no answer (Rule 113); a submission without follow-up date and next action
(Rules 111, 152.1), without a contact or "none found" (Rule 157) or without a score (Rule 135); a submission in the future.
WARN: the same job twice while both are open (Rule 48); a CV or a screenshot that is named but not there (Rules 119, 120).
Exit 0: in order. Exit 1: at least one FAIL, each with what is missing. A row is changed with python scripts/lib/tracker.py set.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import paths  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402
import tracker  # noqa: E402

SHOWN = 25


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="applications_schema_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strict", action="store_true", help="warnings count as well")
    a = ap.parse_args(argv)
    if not paths.APPLICATIONS.exists():
        print("PASS: no applications yet (state/applications.json appears with the first one)")
        return 0
    rows, fails, warnings, open_ = tracker.load_rows(), [], [], {}
    for n, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            fails.append(f"row {n} is no object")
            continue
        job = f"row {n}, {r.get('company')} / {r.get('position')}"
        fails += [f"{job}: {p}" for p in tracker.validate_row(r)]
        if str(r.get("applied_at") or "") > settings.today():
            fails.append(f"{job}: applied_at {r['applied_at']} lies in the future")
        warnings += [f"{job}: {p} (Rule 119)" for p in tracker.proofs(r) if p.endswith("does not exist")]
        if tracker.sent(r):
            open_.setdefault((tt.company_key(r.get("company")), tt.fold(r.get("position"))), []).append(n)
    warnings += [f"rows {' and '.join(map(str, ns))}: the same job, twice open: {rows[ns[0] - 1]['company']} / {rows[ns[0] - 1]['position']} (Rule 48)" for ns in open_.values() if len(ns) > 1]
    for label, found in (("FAIL", fails), ("WARN", warnings)):
        for line in found[:SHOWN]:
            print(f"  {label}: {line}")
        if len(found) > SHOWN:
            print(f"  {label}: and {len(found) - SHOWN} more")
    if fails or (a.strict and warnings):
        print(f"FAIL: {len(fails)} mistake(s), {len(warnings)} warning(s) in {len(rows)} application(s) (Rule 160)")
        return 1
    print(f"PASS: {len(rows)} application(s) complete" + (f", {len(warnings)} warning(s)" if warnings else "") + " (Rule 160)")
    return 0


if __name__ == "__main__":
    paths.run(main)
