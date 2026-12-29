"""The job boards of search-and-apply/sources.md (Rule 168), read the same way by the queue and by the check."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

COLUMNS = ["id", "Board", "Region", "Lanes", "Access", "Query or URL pattern", "Cadence", "Status", "Checked", "Notes"]


def rows(text: str) -> tuple:
    """(the rows of every table whose first column is id, mistakes in the form of these tables)."""
    out, problems, inside, code = [], [], False, False
    for n, line in enumerate(text.splitlines(), 1):
        code ^= line.lstrip().startswith("```")
        if code or not line.lstrip().startswith("|"):
            inside = False
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if cells[0].lower() == "id":
            inside = True
            if cells != COLUMNS:
                problems.append(f"line {n}: the columns are {', '.join(cells)}; they must be {', '.join(COLUMNS)}")
        elif inside and not set("".join(cells)) <= set("-: "):
            if len(cells) == len(COLUMNS):
                out.append({**dict(zip(COLUMNS, cells)), "id": cells[0].strip("`"), "line": n})
            else:
                problems.append(f"line {n}, {cells[0]}: {len(cells)} cells instead of {len(COLUMNS)} (a | inside a cell is written \\|)")
    return out, problems


def ids() -> set:
    """Every id of the list, in small letters; empty when the file is missing."""
    return {r["id"].lower() for r in rows(paths.read_text(paths.SOURCES))[0]} if paths.SOURCES.exists() else set()
