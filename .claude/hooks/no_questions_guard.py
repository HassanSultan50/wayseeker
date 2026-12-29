#!/usr/bin/env python3
"""No questions in a scheduled run (Rule 148): nobody is there to answer, and a question would stop everything.

Runs before the question tool. In a live session it does nothing.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as h  # noqa: E402


def main(data: dict) -> None:
    if h.scheduled():
        h.block("this is a scheduled run and nobody is there to answer (Rule 148). Decide from the standing answers in search-and-apply/config.md and "
                "questions.md and go on. A missing fact goes to profile-updates.md, a decision to state/needs-user-review.md. "
                "If the person started this session, close the run first: python scripts/lib/day_queue.py run end")


if __name__ == "__main__":
    h.run_hook(main, closed=False)
