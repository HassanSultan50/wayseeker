#!/usr/bin/env python3
"""What adverts ask for and the master CV does not say yet (Rules 150, 152.8, 155, 161, 164).

    python scripts/validation/profile_gaps.py record cvs/<company>/<role>
        Takes what the reviewer missed for this job (reviewer.profile_gaps) into profile-updates.md. A job counts once.
    python scripts/validation/profile_gaps.py report
        Writes profile-updates.md again. The person's ticks, evidence and own lines stay as they are.
    python scripts/validation/profile_gaps.py promote
        Shows the exact lines that the answers in profile-updates.md would add. Changes nothing.
    python scripts/validation/profile_gaps.py promote --apply
        Writes exactly the lines that were shown, after the person said yes to them. Lines nobody has seen are refused.

Answers in profile-updates.md:  [x] and a sentence behind "evidence:" is a yes, [-] is a no, [ ] stays open.
A yes enters section 12 of master-cv/master-cv-v1.md with its evidence, a skill also section 6. A no is never asked again
and never claimed: a skill goes into knowledge/never-claim.txt, a fact as "NOT TRUE, never claim" into section 12. A
question written into profile-updates.md by hand counts like all others. The master CV before the change is kept in
state/archive/.
Exit 0: done, or nothing to do. 1: refused, with the reason. 2: usage. 5: a scheduled run, where nobody can say yes.
"""
import argparse
import hashlib
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import facts  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402

REFUSED, SCHEDULED = 1, 5
SKILL, FACT = "skill_gap", "missing_evidence"
HEADINGS = {SKILL: "## Skills postings ask for that the master CV does not show (learning backlog)",
            FACT: "## Facts you may have that the master CV does not record"}
HEAD = """# Profile updates: what the master CV does not say yet

> `[x]` and a sentence behind `evidence:` means yes, this is true. `[-]` means no: it is never asked again and never claimed. `[ ]` stays open.
> Then `python scripts/validation/profile_gaps.py promote` shows the lines that would go into the master CV, and only after your yes `promote --apply` writes them.
"""
EMPTY = re.compile(r"^\s*[(_]*(?:empty until the first review|nothing (?:is )?open|none open|nothing yet|the scripts (?:add|write)\b.*)[.)_]*\s*$", re.I)
NO_WORDS = ("no", "n", "drop", "not true", "false", "never", "-")
LEARN_JOBS, LEARN_DAYS = 3, 30


# --- the ledger ------------------------------------------------------------------------------------

def load() -> dict:
    d = safe_json.load(paths.GAP_LEDGER, {"schema": 1, "items": {}})
    d.setdefault("items", {})
    return d


def key_of(kind: str, name: str) -> str:
    return f"{'skill' if kind == SKILL else 'fact'}:{tt.slug(name)}"


def add_item(ledger: dict, kind: str, name: str, question: str = "", why: str = "", source: str = "review") -> str:
    """The id of the item with this name; a new one is open, unless the person has said no to it before."""
    key = key_of(kind, name)
    item = ledger["items"].get(key)
    if item is None:
        never = kind == SKILL and any(tt.fold(t) == tt.fold(name) for t in facts.never_claim())
        item = ledger["items"][key] = {"name": name, "type": kind, "status": "rejected" if never else "open", "jobs": {}, "question": question, "why": why,
                                       "source": source, "first_seen": settings.today(), **({"resolved": settings.today()} if never else {})}
    if question:
        item["question"] = question
    if why and not item.get("why"):
        item["why"] = why
    return key


def learning() -> list:
    """Rule 164: the missing skills that three or more adverts of the last 30 days ask for: [(id, item, jobs)]."""
    since = (date.fromisoformat(settings.today()) - timedelta(days=LEARN_DAYS)).isoformat()
    out = []
    for key, item in load()["items"].items():
        jobs = [j for j, d in item["jobs"].items() if d.get("date", "") >= since]
        if item["type"] == SKILL and item["status"] != "confirmed" and item.get("learning") != "no" and len(jobs) >= LEARN_JOBS:
            out.append((key, item, jobs))
    return sorted(out, key=lambda x: (-len(x[2]), x[1]["name"]))


def set_learning(key: str, wanted: bool) -> bool:
    with safe_json.locked(paths.GAP_LEDGER):
        ledger = load()
        if key not in ledger["items"]:
            return False
        ledger["items"][key]["learning"] = "yes" if wanted else "no"
        safe_json.atomic_save(paths.GAP_LEDGER, ledger)
    return True


# --- profile-updates.md ------------------------------------------------------------------------------

def _mark(text) -> str:
    """x, - or "" from what a person types between the brackets."""
    t = (text or "").strip().lower()
    return "x" if t in ("x", "v", "✓", "✔", "y", "yes") else "-" if t in ("-", "–", "—", "n", "no") else ""


def _section(line: str):
    """The kind of a generated section, "own" for any other second-level heading, None for another line."""
    if not re.match(r"##\s", line):
        return None
    head = tt.fold(line)
    return next((k for k, h in HEADINGS.items() if head[:28] == tt.fold(h)[:28]), "own")


def _item(kind: str, lines: list) -> dict:
    """One entry of a generated section: its first line and the lines below it."""
    m = re.match(r"[-*]\s+(?:\[(.{0,3}?)\]\s*)?(.*)$", lines[0])
    mark, rest = (m.group(1), m.group(2)) if m else (None, lines[0].strip())
    given = re.search(r"<!--\s*id:(\S+?)\s*-->", rest)
    rest = re.sub(r"\s*<!--.*?-->", "", rest).strip()
    bold = re.match(r"\*\*(.+?)\*\*\s*:?\s*(.*)$", rest)
    name, question = bold.groups() if bold else (rest.split(": ", 1) + [""])[:2]
    evidence, more, inside = [], [], False
    for line in lines[1:]:
        e = re.match(r"\s*(?:[-*]\s+)?\**(?:evidence|answer|proof)\**\s*:\s*\**\s*(.*)$", line, re.I)
        if e:
            inside = True
            evidence.append(e.group(1))
        elif re.match(r"\s+[-*]\s+(?:the advert says|why it helps|wanted by)\s*:", line, re.I):
            inside = False
        elif line.strip():
            (evidence if inside else more).append(line.strip().lstrip("-* "))
    text = " ".join(" ".join(evidence).split()) or " ".join(" ".join(more).split())   # an answer without the word evidence: counts too
    return {"kind": kind, "id": given.group(1) if given else "", "name": name.strip().rstrip("?:. ")[:120] or "question", "question": question.strip(),
            "whole": rest, "mark": _mark(mark), "evidence": text}


def read_report() -> dict:
    """The file as the person left it: the text above the lists, every entry, and sections that no script wrote."""
    if not paths.PROFILE_UPDATES.exists():
        template = paths.CODE / "templates" / "profile-updates.template.md"
        text = paths.read_text(template) if template.exists() else HEAD
    else:
        text = paths.read_text(paths.PROFILE_UPDATES)
    head, own, entries, kind, block = [], [], [], None, []

    def close():
        if block:
            entries.append(_item(kind, list(block)))
            block.clear()
    for line in text.splitlines():
        s = _section(line)
        if s:
            close()
            kind = s
            if s == "own":
                own.append(line)
        elif kind is None:
            head.append(line)
        elif kind == "own":
            own.append(line)
        elif not line.strip():
            if block and not re.search(r"evidence\s*:\s*$", block[-1], re.I):
                close()
        elif EMPTY.match(line) and not block:
            continue
        elif re.match(r"[-*]\s", line) or not block:
            close()
            block.append(line)
        else:
            block.append(line)
    close()
    return {"head": "\n".join(head).strip(), "own": "\n".join(own).strip(), "entries": entries}


def adopt(ledger: dict, report: dict) -> dict:
    """{id: {"mark", "evidence"}}; an entry written by hand gets its place in the ledger first."""
    out = {}
    for e in report["entries"]:
        key = e["id"] if e["id"] in ledger["items"] else add_item(ledger, e["kind"], e["name"], e["question"] or (e["whole"] if tt.fold(e["whole"]) != tt.fold(e["name"]) else ""), source="by hand")
        if e["mark"] or e["evidence"] or key not in out:
            out[key] = {"mark": e["mark"], "evidence": e["evidence"]}
    return out


def write_report(ledger: dict, report: dict, answers: dict) -> None:
    out = [report["head"] or HEAD.strip(), ""]
    for kind, heading in HEADINGS.items():
        out += [heading, ""]
        rows = [(k, v) for k, v in ledger["items"].items() if v["type"] == kind and v["status"] == "open"]
        rows.sort(key=lambda kv: (-len(kv[1]["jobs"]), -sum(bool(j.get("must_have")) for j in kv[1]["jobs"].values()), tt.fold(kv[1]["name"])))
        for key, item in rows:
            given, jobs = answers.get(key) or {}, item["jobs"]
            must = sum(bool(j.get("must_have")) for j in jobs.values())
            asked = f"{len(jobs)} advert{'' if len(jobs) == 1 else 's'}" + (f", a must for {must}" if must else "") + f" ({', '.join(list(jobs)[-3:])})" if jobs else ""
            text = "" if kind == SKILL else item.get("question") or ""
            out.append(f"- [{given.get('mark') or ' '}] **{item['name']}**" + (f": {text}" if text else "") + f" <!-- id:{key} -->")
            for label, value in (("wanted by", asked), ("the advert says", item.get("question") if kind == SKILL else ""), ("why it helps", item.get("why"))):
                if value:
                    out.append(f"  - {label}: {value}")
            out.append(f"  evidence: {given.get('evidence') or ''}".rstrip())
        out += ["" if rows else "(nothing open)\n"]
    if report["own"]:
        out += [report["own"], ""]
    safe_json.atomic_write_text(paths.PROFILE_UPDATES, "\n".join(out).rstrip("\n") + "\n")


def open_items() -> list:
    """The questions that still wait for an answer: [(id, item)]."""
    return [(k, v) for k, v in load()["items"].items() if v["status"] == "open"]


def answer(key: str, text: str) -> bool:
    """Put an answer the person gave elsewhere (the packet) into profile-updates.md; "no" marks [-]."""
    with safe_json.locked(paths.GAP_LEDGER):
        ledger, report = load(), read_report()
        answers = adopt(ledger, report)
        if ledger["items"].get(key, {}).get("status") != "open":
            return False
        no = text.strip().lower().rstrip(".!") in NO_WORDS
        answers[key] = {"mark": "-" if no else "x", "evidence": "" if no else " ".join(text.split())}
        safe_json.atomic_save(paths.GAP_LEDGER, ledger)
        write_report(ledger, report, answers)
    return True


# --- commands -------------------------------------------------------------------------------------------

def stamp(job_dir: Path) -> None:
    """The time of the review comes from the clock and not from the reviewer, once in every round."""
    if not packs.review_path(job_dir).is_file():
        return
    with safe_json.locked(packs.review_path(job_dir)):
        review = packs.load_review(job_dir)
        r = review.get("reviewer")
        if isinstance(r, dict) and r and r.get("stamped_round") != (r.get("round") or 1):
            r["reviewed_at"], r["stamped_round"] = settings.now_iso(), r.get("round") or 1
            packs.save_review(job_dir, review)


def record(job_dir: Path) -> int:
    stamp(job_dir)
    job = packs.slug(job_dir)
    gaps = (packs.load_review(job_dir).get("reviewer") or {}).get("profile_gaps")
    if not isinstance(gaps, dict):
        print(f"nothing to record: the review of cvs/{job} has no profile_gaps (the application-reviewer writes them, Rule 155)")
        return REFUSED
    master = facts.master_cv()
    new, known = 0, []
    with safe_json.locked(paths.GAP_LEDGER):
        ledger, report = load(), read_report()
        answers = adopt(ledger, report)
        for kind, field in ((SKILL, "skill_gaps"), (FACT, "missing_evidence")):
            entries = gaps.get(field) or []
            for e in entries if isinstance(entries, list) else [entries]:
                e = e if isinstance(e, dict) else {"name": e}
                name = tt.nfc(e.get("name") or "").strip()[:120]
                if not name:
                    continue
                if kind == SKILL and master.has(name):
                    known.append(name)
                    continue
                key = add_item(ledger, kind, name, str(e.get("question") or e.get("posting_says") or "").strip(), str(e.get("why") or "").strip())
                if job not in ledger["items"][key]["jobs"]:
                    ledger["items"][key]["jobs"][job] = {"date": settings.today(), "must_have": str(e.get("importance") or "").lower().startswith("must")}
                    new += 1
        safe_json.atomic_save(paths.GAP_LEDGER, ledger)
        write_report(ledger, report, answers)
    print(f"recorded {new} open point(s) of cvs/{job} in profile-updates.md" + (f"; the master CV shows already: {', '.join(known)}" if known else ""))
    return 0


def report_cmd() -> int:
    with safe_json.locked(paths.GAP_LEDGER):
        ledger, report = load(), read_report()
        answers = adopt(ledger, report)
        safe_json.atomic_save(paths.GAP_LEDGER, ledger)
        write_report(ledger, report, answers)
    rows = [v for v in ledger["items"].values() if v["status"] == "open"]
    ready = sum(1 for k, a in answers.items() if a["mark"] and ledger["items"][k]["status"] == "open")
    print(f"profile-updates.md: {sum(v['type'] == SKILL for v in rows)} skills and {sum(v['type'] == FACT for v in rows)} facts open"
          + (f", {ready} answered: python scripts/validation/profile_gaps.py promote" if ready else ""))
    return 0


def _insert(text: str, number: int, line: str, below: str = "", heading: str = "") -> str:
    """The text with `line` at the end of "## <number>", or of its sub-section whose heading holds `below`. A missing part is made."""
    m = re.search(rf"^##[ \t]*{number}\b[^\n]*\n.*?(?=^##[ \t]|\Z)", text, re.M | re.S)
    if not m:
        nxt = re.search(rf"^##[ \t]*(?:{'|'.join(str(n) for n in range(number + 1, number + 8))})\b", text, re.M)
        at = nxt.start() if nxt else len(text)
        return text[:at].rstrip("\n") + f"\n\n{heading}\n\n{line}\n" + ("\n" + text[at:] if nxt else "")
    start, body = m.start(), m.group(0)
    if below:
        sub = re.search(rf"^###[^\n]*{re.escape(below)}[^\n]*\n.*?(?=^###[ \t]|\Z)", body, re.M | re.S)
        if not sub:
            return text[:start] + body.rstrip("\n") + f"\n\n### Confirmed via {below}\n\n{line}\n\n" + text[start + len(body):]
        start, body = start + sub.start(), sub.group(0)
    end = start + len(body)
    lines = [x for x in body.rstrip("\n").split("\n") if not EMPTY.match(x)]
    while len(lines) > 1 and (not lines[-1].strip() or lines[-1].strip() == "---"):
        lines.pop()
    rule = "---\n\n" if re.search(r"\n---\s*\Z", body) else ""
    gap = [] if lines[-1].lstrip().startswith(("-", "*")) else [""]
    return text[:start] + "\n".join(lines + gap + [line]) + "\n\n" + rule + text[end:]


def plan(ledger: dict, answers: dict) -> dict:
    """What the answers would change, line by line."""
    day = settings.today()
    p = {"six": [], "twelve": [], "never": [], "yes": [], "no": [], "skipped": []}
    listed = {tt.fold(t) for t in facts.never_claim()}
    for key, a in answers.items():
        item = ledger["items"].get(key)
        if not item or item["status"] != "open" or not a["mark"]:
            continue
        if a["mark"] == "x" and not a["evidence"]:
            p["skipped"].append(f"{item['name']} (ticked, but no sentence behind evidence:)")
        elif a["mark"] == "x":
            p["yes"].append((key, a["evidence"]))
            p["twelve"].append(f"- {item['name']}: {a['evidence']} (confirmed by you on {day})")
            if item["type"] == SKILL:
                p["six"].append(f"- {item['name']}, confirmed on {day}")
        else:
            p["no"].append((key, ""))
            if item["type"] == FACT:
                p["twelve"].append(f"- NOT TRUE, never claim: {item['name']} ({day})")
            elif tt.fold(item["name"]) not in listed:
                p["never"].append(item["name"])
    p["sha"] = hashlib.sha256(repr((sorted(p["yes"]), sorted(p["no"]))).encode("utf-8")).hexdigest()
    return p


def show(p: dict) -> None:
    for title, lines in (("master-cv/master-cv-v1.md, section 6", p["six"]), ("master-cv/master-cv-v1.md, section 12", p["twelve"]), ("knowledge/never-claim.txt", p["never"])):
        if lines:
            print(f"{title}:")
            print("\n".join(f"  + {line}" for line in lines))
    if p["skipped"]:
        print("left open: " + "; ".join(p["skipped"]))


def promote(apply: bool) -> int:
    if apply and settings.scheduled_run():
        print("REFUSED: a scheduled run is active; the master CV changes only after the person said yes to the shown lines (Rule 152.8)")
        return SCHEDULED
    facts.master_cv()   # stops with a plain message when the file is missing
    with safe_json.locked(paths.GAP_LEDGER), safe_json.locked(paths.MASTER_CV):
        ledger, report = load(), read_report()
        answers = adopt(ledger, report)
        p = plan(ledger, answers)
        if not p["yes"] and not p["no"]:
            print("no answer in profile-updates.md that could enter the master CV" + (f"; left open: {'; '.join(p['skipped'])}" if p["skipped"] else ""))
            return 0
        shown = (ledger.get("shown") or {}).get("sha256") == p["sha"]
        if not apply or not shown:
            ledger["shown"] = {"sha256": p["sha"], "at": settings.now_iso()}
            safe_json.atomic_save(paths.GAP_LEDGER, ledger)
            show(p)
            if apply:
                print("REFUSED: these lines were not shown yet, or an answer changed since. Nothing was written. Show the person exactly these lines; after their yes run the same command again")
                return REFUSED
            print("Nothing is changed yet. Show the person exactly these lines (Rule 152.8); after their yes: python scripts/validation/profile_gaps.py promote --apply")
            return 0
        before = paths.read_text(paths.MASTER_CV)
        after = before
        for line in p["twelve"]:
            after = _insert(after, 12, line, heading="## 12. CONFIRMED ADDITIONS (profile-updates.md)")
        for line in p["six"]:
            after = _insert(after, 6, line, below="profile-updates.md", heading="## 6. Skills")
        stamp = settings.now_local().strftime("%Y%m%d-%H%M%S")
        safe_json.atomic_write_text(paths.STATE / "archive" / f"master-cv-v1-{stamp}.md", before)
        safe_json.atomic_write_text(paths.MASTER_CV, after)
        if p["never"]:
            old = paths.read_text(paths.NEVER_CLAIM).rstrip("\n") if paths.NEVER_CLAIM.exists() else "# One term per line: adverts ask for it, and it is not true for you."
            safe_json.atomic_write_text(paths.NEVER_CLAIM, "\n".join([old, *p["never"]]) + "\n")
        for status, keys in (("confirmed", p["yes"]), ("rejected", p["no"])):
            for key, evidence in keys:
                ledger["items"][key].update({"status": status, "resolved": settings.today(), **({"evidence": evidence} if evidence else {})})
        ledger.pop("shown", None)
        safe_json.atomic_save(paths.GAP_LEDGER, ledger)
        write_report(ledger, report, answers)
    show(p)
    print(f"written: {len(p['yes'])} confirmed, {len(p['no'])} refused. The version before is state/archive/master-cv-v1-{stamp}.md. Packs that need the new facts are built and reviewed again")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="profile_gaps.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("record", help="take the open points of one review")
    p.add_argument("pack", metavar="cvs/<company>/<role>")
    sub.add_parser("report", help="write profile-updates.md again")
    p = sub.add_parser("promote", help="show, or with --apply write, the confirmed lines")
    p.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "record":
        return record(packs.find(a.pack))
    return report_cmd() if a.cmd == "report" else promote(a.apply)


if __name__ == "__main__":
    paths.run(main)
