#!/usr/bin/env python3
"""The review packet: the one file the person reads each day (Rule 161).

    python scripts/validation/review_packet.py build
        Writes state/review-packets/<today>.md from the queue, the reviews, the tracker, the contacts and the open
        questions. --date YYYY-MM-DD for another day, --run "<name>" writes the name of the run into the title.
        What the person typed stays; lines of an earlier packet that nobody entered yet come along.
    python scripts/validation/review_packet.py check
        Is every entry of the newest packet still open? Exit 1 with one line for each that is not: build it again.
    python scripts/validation/review_packet.py read
        The person's lines of the newest packet as JSON.
    python scripts/validation/review_packet.py apply-answers
        Enters the lines of the newest packet where they belong and prints what is left to do:
          answer:       into profile-updates.md (then profile_gaps.py promote)
          reject:       the job is withdrawn with the reason and an approval is gone; it never comes back
          tick: yes     your call: the job goes to the stage building, with the person's direction; a learning idea is wanted
          tick: no      the job is withdrawn; the learning idea is not shown again
          ok: yes       this exact message is approved (outreach_gate.py; never in a scheduled run)
          sent: yes     the person sent the answer, the request or the opener: the contact moves on
          instruction:  is printed, a session carries it out
        check, read and apply-answers take --date YYYY-MM-DD for an older packet.

Sections: per lane A ready to approve, B waits for something, C your call, D skipped today; then E learning, F answers and
follow-ups (Rule 111), H connections and messages, G the day in numbers. Only what is open is listed: a job that is out, over,
withdrawn or closed is not. The packet counts and lists, it sets no target (Rule 156), and it approves nothing by itself:
each pack and each message has its own yes (Rules 155, 158). Exit 2: usage, or there is no packet.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import application_gate  # noqa: E402
import connections  # noqa: E402
import day_queue  # noqa: E402
import messages  # noqa: E402
import outreach_gate  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import profile_gaps  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402
import tracker  # noqa: E402
import validate_form_answers  # noqa: E402

LABELS = ("answer", "instruction", "tick", "reject", "ok", "sent")
MARK = re.compile(r"<!--\s*((?:pack|cand|learn|conn|ask|opener|msg):\S+?)\s*-->")
YES = ("yes", "y", "ok", "okay", "approved", "approve", "send", "send it", "go", "sent", "done", "x", "✓")
NO = ("no", "n", "-")
OUT_OF_QUEUE = ("withdrawn", "closed")
SENT_STAGES = ("submitted", "confirmed")
DONE_STATUSES = ("submitted", "confirmed", "interview", "rejected")
CARRY_DAYS = 14   # lines of a packet this old still come along when nobody entered them
OF_NOTE = re.compile(r"salary|compensation|start|notice|permit|authori|right to work|sponsor|relocat|travel|years|level|shift|licen[cs]e", re.I)
RECEIPT_DAYS = 14


def packet_path(day: str) -> Path:
    return paths.PACKETS / f"{day}.md"


def packet_days() -> list:
    return sorted(p.stem for p in paths.PACKETS.glob("????-??-??.md") if settings.valid_day(p.stem)) if paths.PACKETS.is_dir() else []


# --- the person's lines ---------------------------------------------------------------------------------

def typed_lines(day: str) -> dict:
    """{(label, entry, question id or ""): text} of everything the person typed into one packet."""
    path = packet_path(day)
    out, entry, question, last = {}, None, "", None
    for line in paths.read_text(path).splitlines() if path.exists() else []:
        mark, qid = MARK.search(line), re.search(r"<!--\s*id:(\S+?)\s*-->", line)
        if mark:
            entry, question, last = mark.group(1), "", None
            continue
        if qid:
            question, last = qid.group(1), None
            continue
        m = re.match(rf"\s*(?:[-*]\s+)?\**({'|'.join(LABELS)})\**\s*:\s*\**\s*(.*)$", line, re.I)
        if m and entry:
            last = (m.group(1).lower(), entry, question if m.group(1).lower() == "answer" else "")
            if m.group(2).strip():
                out[last] = m.group(2).strip()
        elif last and line.strip() and not re.match(r"\s*(?:[-*#>|]|```|<!--)", line):   # typed below the label
            out[last] = f"{out.get(last, '')} {line.strip()}".strip()
        else:
            last = None
    return out


def _fingerprint(key: tuple, text: str) -> str:
    return hashlib.sha256("\x1f".join((*key, text)).encode("utf-8")).hexdigest()[:24]


def _applied_file() -> Path:
    return paths.STATE / "packet-lines-entered.json"


def applied() -> dict:
    return safe_json.load(_applied_file(), {})


def carried(day: str) -> dict:
    """The lines a new packet starts with: its own ones, and those of earlier packets that were never entered."""
    out, seen = {}, applied()
    since = (date.fromisoformat(day) - timedelta(days=CARRY_DAYS)).isoformat()
    for d in (d for d in packet_days() if since <= d < day):
        out.update({k: v for k, v in typed_lines(d).items() if _fingerprint(k, v) not in seen})
    out.update(typed_lines(day))
    return out


# --- which jobs are open -----------------------------------------------------------------------------------

def tracker_done(rows: list) -> dict:
    """{pack folder, or (company, role): tracker row} of every application that is out or over; the newest one counts."""
    out = {}
    for r in sorted(rows, key=lambda r: str(r.get("applied_at"))):
        if r.get("status_norm") in DONE_STATUSES:
            out[(tt.company_key(r.get("company")), tt.fold(r.get("position")))] = r
            if tracker.pack_of(r):
                out[tracker.pack_of(r)] = r
    return out


def queue_stages() -> dict:
    """{pack folder: the stages of the queue rows that name it}."""
    out = {}
    for row in day_queue.load()["candidates"].values():
        if row.get("pack_dir"):
            out.setdefault(str(row["pack_dir"]).rstrip("/"), set()).add(row.get("stage"))
    return out


def not_open(job: str, review: dict, stages: dict, done: dict) -> str:
    """Why a pack is no longer listed, or "" while it is open."""
    if (review.get("withdrawn") or {}).get("at"):
        return "withdrawn by the person"
    st = stages.get(job) or set()
    if st and st <= set(OUT_OF_QUEUE):
        return f"{' and '.join(sorted(st))} in the queue"
    if st & set(SENT_STAGES):
        return f"{' and '.join(sorted(st & set(SENT_STAGES)))} in the queue"
    folder = paths.ROOT / job
    company, role = packs.title(folder)
    row = done.get(job) or done.get((tt.company_key(company), tt.fold(role)))
    if row and tracker.over(row) and settings.local_day((review.get("validator") or {}).get("checked_at")) > str(row.get("applied_at")):
        return ""   # the old application is over, and this pack was built after it
    return f"{row['status_norm']} in the tracker" if row else ""


def section_of(job_dir: Path, review: dict, m: dict) -> tuple:
    """(A, B, C or D; what the pack still waits for)."""
    score, approval = m["score"], review.get("approval") or {}
    if score is not None and score < settings.your_call_floor():
        return "D", []
    if score is not None and score < settings.fit_floor() and not m["user_directed"]:
        return "C", []
    if review.get("status") == "approved":
        if approval.get("sha256") == packs.hashes(job_dir):
            stops = application_gate.in_the_way(job_dir)
            return ("B" if stops else "A"), stops
        return "B", ["a file changed after your approval, so it is void: check, review and approve again"]
    problems, _, _ = application_gate.readiness_problems(job_dir, review, "asked at the approval" if m["user_directed"] else None)
    return ("B" if problems else "A"), problems


# --- the blocks ----------------------------------------------------------------------------------------------

def _deadline(text) -> str:
    day = tracker.parse_date(text)
    if not day:
        return f"deadline {text}" if str(text or "").strip() else "no deadline stated"
    left = (date.fromisoformat(day) - date.fromisoformat(settings.today())).days
    return f"deadline {day}, " + ("passed" if left < 0 else "today" if left == 0 else "tomorrow" if left == 1 else f"{left} days left")


def _rank(deadline, score) -> tuple:
    return (tracker.parse_date(deadline) or "9999", -(score or 0))


def _cut(text, n: int = 300) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " ..."


def _line(label: str, key: tuple, typed: dict, indent: str = "- ") -> str:
    return f"{indent}{label}: {typed.get(key, '')}".rstrip()


def answers_to_read(job_dir: Path) -> list:
    """The answers of the form the person should see before saying yes: money, dates, permits, levels, free text."""
    p = job_dir / packs.ANSWERS
    if not p.exists():
        return []
    rows = [(q, a) for q, a, _ in validate_form_answers.pairs(paths.read_text(p))]
    short = [f"{_cut(q, 60)}{'' if q.endswith('?') else ':'} {_cut(a, 60)}" for q, a in rows if OF_NOTE.search(q) and len(a.split()) <= validate_form_answers.FREE_TEXT and a.strip()]
    texts = sum(1 for _, a in rows if len(a.split()) > validate_form_answers.FREE_TEXT)
    return short[:7] + ([f"{texts} free text{'s' if texts > 1 else ''}, written for this form"] if texts else [])


def contact_line(job_dir: Path) -> str:
    text = paths.read_text(job_dir / "reach.md") if (job_dir / "reach.md").exists() else ""
    part = re.sub(r"[*_`]", "", packs.section(text, "Warm path") or "")
    who, how = (re.search(rf"\b{k}\s*:\s*(.+)", part, re.I) for k in ("contact", "channel"))
    name = "cvs/" + packs.slug(job_dir)
    known = "; ".join(f"{p['name']}: {p['state'].replace('_', ' ')}" for p in connections.people() if p.get("pack") == name)
    return " · ".join(x for x in (_cut(who.group(1), 120) if who else "", _cut(how.group(1), 120) if how else "", f"LinkedIn: {known}" if known else "") if x)


def pack_block(n: int, job_dir: Path, review: dict, m: dict, section: str, waits: list, typed: dict) -> list:
    company, role = packs.title(job_dir)
    name = "cvs/" + packs.slug(job_dir)
    key, up = f"pack:{name}", "../../" + name
    url, r = packs.posting_url(job_dir, m), review.get("reviewer") or {}
    score = "not scored" if m["score"] is None else f"{m['score']:g} of 10"
    out = [f"#### {n}. {role} at {company} <!-- {key} -->", "",
           f"- Fit {score} · region {m['region'] or 'home'} · {_deadline(m['deadline'])}" + (f" · [advert]({url})" if url else "")]
    for label, value in (("Why this score", m["reason"]), ("Weakest point", m["weakest"]), ("What would fix it", m["fix"])):
        if value:
            out.append(f"- {label}: {_cut(value)}")
    files = [f"[{label}]({up}/{f})" for label, f in (("CV", packs.CV), ("letter", packs.LETTER), ("all form answers", packs.ANSWERS)) if (job_dir / f).exists()]
    out.append("- Read: " + (", ".join(files) if files else "nothing is built yet"))
    if section in "AB" and answers_to_read(job_dir):
        out.append("- Look at these answers: " + " · ".join(answers_to_read(job_dir)))
    if contact_line(job_dir):
        out.append(f"- Contact: {contact_line(job_dir)}")
    if r.get("verdict"):
        marks = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in (r.get("scores") or {}).items())
        out.append(f"- Reviewer, round {r.get('round', 1)}: **{r['verdict']}** ({marks})")
        fixes = [_cut(f, 200) for f in (r.get("top_fixes") or []) if str(f).strip()] if isinstance(r.get("top_fixes"), list) else []
        if fixes and review.get("status") != "approved":
            out.append("- " + ("Ideas for later: " if section == "A" else "The reviewer asks: ") + " | ".join(fixes[:3]))
    for fix in r.get("optional_fixes") or []:
        out.append(f"- Changed after the review: {_cut(fix.get('what'), 200)}")
    out += [f"- NOTE: {_cut(x)}" for x in application_gate.notes(job_dir)]
    if waits:
        out.append("- Waits for: " + " | ".join(_cut(w, 260) for w in waits[:4]))
    questions = [(k, v) for k, v in profile_gaps.open_items() if v["type"] == profile_gaps.FACT and packs.slug(job_dir) in v["jobs"]]
    if questions:
        out.append("- Your answer would make it stronger. Write it behind `answer:`; \"about\" is fine, `no` when it is not true:")
        for k, v in questions:
            out += [f"  - **{v['name']}**: {_cut(v.get('question') or v['name'])} <!-- id:{k} -->", _line("answer", ("answer", key, k), typed, "    ")]
    out.append(_line("instruction", ("instruction", key, ""), typed))
    if section == "C":
        out.append(_line("tick", ("tick", key, ""), typed))
    out.append(_line("reject", ("reject", key, ""), typed))
    if review.get("status") == "approved" and section == "A":
        out.append(f"- **You approved it** on {settings.local_day((review.get('approval') or {}).get('approved_at'))}. It is not sent yet.")
    elif section == "A":
        more = ' --user-directed "<your reason>"' if m["score"] is not None and m["score"] < settings.fit_floor() else ""
        out.append(f"- To approve: tell Claude in your own words, or type in a terminal opened in this folder: `{paths.typed('scripts/validation/application_gate.py', name, '--approve')}{more}`")
    return out + [""]


def job_block(n: int, c: dict, typed: dict) -> list:
    """A your-call job of the queue, not built yet."""
    key = f"cand:{day_queue.norm_url(c['url'])}"
    score = f"{c['score']:g} of 10" if c.get("score") is not None else "not scored"
    out = [f"#### {n}. {c['role']} at {c['company']} <!-- {key} -->", "",
           f"- Fit {score} · region {c.get('region') or 'home'} · {_deadline(c.get('deadline'))} · [advert]({c['url']})"]
    if c.get("reason"):
        out.append(f"- Why: {_cut(c['reason'])}")
    if c.get("gates"):
        out.append("- Gates: " + "; ".join(c["gates"]))
    if (c.get("poster") or {}).get("name"):
        out.append(f"- Hiring post by {c['poster']['name']}" + (f" · [post]({c['post_url']})" if c.get("post_url") else ""))
    return out + [_line("tick", ("tick", key, ""), typed), _line("reject", ("reject", key, ""), typed), ""]


def learning_block(typed: dict) -> list:
    out = []
    for k, item, jobs in profile_gaps.learning():
        key = f"learn:{k}"
        out += [f"- **{item['name']}**: {len(jobs)} adverts in {profile_gaps.LEARN_DAYS} days asked for it ({', '.join(jobs[-3:])}) <!-- {key} -->",
                "  A small project or a short course would show it." + (" You said yes to it; the next session plans it with you." if item.get("learning") == "yes" else ""),
                _line("tick", ("tick", key, ""), typed, "  - ")]
    return out or ["(no skill was missing in three or more adverts within 30 days)"]


# --- section H: messages and contacts ----------------------------------------------------------------------------

def _stamp(p: dict, field: str) -> str:
    return re.sub(r"\D", "", str(p.get(field) or ""))[:14]


def message_key(path: Path, review: dict) -> str:
    return f"msg:{path.name}#{review['body_sha256'][:12]}"


def messages_waiting() -> dict:
    """The drafts that wait for the person's OK, the approved openers nobody sent yet, and accepted people without a draft."""
    rows, people = messages.reviews([]), connections.people()
    out, seen = {"drafts": [], "approved": [], "undrafted": []}, set()
    said_no = {tt.fold(p["name"]): settings.parse_time(p["opener_skipped_at"]) for p in people if p.get("opener_skipped_at")}
    for p in sorted((p for p in people if p["state"] == "accepted"), key=lambda p: str(p.get("accepted_at"))):
        yes, draft = messages.latest_approved(p["name"], rows=rows), messages.latest_draft(p["name"], rows=rows)
        if yes[0] is not None and (draft[0] is None or messages.approved_at(yes[1]) >= messages.drafted_at(draft[1])):
            out["approved"].append((p, *yes))
        elif draft[0] is not None:
            out["drafts"].append((p, *draft))
            seen.add(draft[0].name)
        else:
            out["undrafted"].append(p)
    for path, review in messages.awaiting(rows):
        at = said_no.get(tt.fold(review.get("to")))
        if path.name not in seen and not (review.get("kind") == "linkedin" and at and messages.drafted_at(review) <= at):
            out["drafts"].append((None, path, review))
    return out


def _person(p: dict) -> str:
    return f"{p['name']} · {p.get('title') or p.get('relation')} · {p['company']}"


def _links(p: dict) -> str:
    return (f" · [profile]({p['profile_url']})" if p.get("profile_url") else "") + (f" · pack `{p['pack']}`" if p.get("pack") else "")


def quoted(text: str) -> list:
    return ["", *(f"  > {line}".rstrip() for line in str(text or "").strip().splitlines()), ""]


def contacts_block(day: str, typed: dict) -> list:
    caps, c, mode, hold = connections.caps_from_config(), connections.counts(on=day), connections.connection_mode(), connections.linkedin_hold()
    items, wait = connections.packet_items(day), messages_waiting()
    out = []
    if mode == "off":
        out.append("LinkedIn is off: no requests and no messages go out there. You change that in `search-and-apply/profile.json` (`linkedin.mode`).")
    else:
        out.append(f"LinkedIn: mode {mode} · requests today {c['day']} of {caps['per_day']}, this week {c['week']} of {caps['per_week']} · openers today {c['openers_day']} of "
                   f"{caps['openers_per_day']} · {c['pending']} requests without an answer")
    if hold:
        out.append(connections.hold_line(hold))
    out += ["", "### Messages for your OK", "", "Nothing goes out before you said yes to exactly this text. Write `yes` behind `ok:`, or the change behind `instruction:`.", ""]
    for n, (p, path, review) in enumerate(wait["drafts"], 1):
        key = message_key(path, review)
        what = f"Opener to {_person(p)}" if p else f"{'Email' if review['kind'] == 'email' else 'LinkedIn message'} to {review.get('to_name') or review.get('to')} · {review.get('company')}"
        out += [f"#### M{n}. {what} <!-- {key} -->", ""]
        if p:
            out.append(f"- Accepted your request on {settings.local_day(p.get('accepted_at'))}{_links(p)}")
        elif (review.get("awaiting_user") or {}).get("note"):
            out.append(f"- {_cut(review['awaiting_user']['note'])}")
        if review["kind"] == "email":
            out += [f"- To: {review.get('to')}", f"- Subject: {review.get('subject')}"]
        for w in (review.get("validator") or {}).get("warnings") or []:
            out.append(f"- Look at this: {_cut(w)}")
        out += [f"- Text, {len(review['body'].split())} words:", *quoted(review["body"]), _line("ok", ("ok", key, ""), typed), _line("instruction", ("instruction", key, ""), typed), ""]
    if not wait["drafts"]:
        out += ["(none)", ""]
    if wait["undrafted"]:
        out += ["Accepted, the opener is written next: " + "; ".join(f"{p['name']} ({p['company']})" for p in wait["undrafted"]), ""]
    if wait["approved"]:
        out += ["### Approved, not sent yet", ""]
        for p, path, review in wait["approved"]:
            key = f"opener:{p['id']}#{review['body_sha256'][:12]}"
            out += [f"- Opener to {_person(p)}{_links(p)} <!-- {key} -->"]
            out += ([*quoted(review["body"]), "  You send it: copy the text, then write `yes` behind `sent:`.", _line("sent", ("sent", key, ""), typed, "  - ")] if mode != "live"
                    else ["  - The connection agent sends it in the next run inside the hours and the caps."])
        out.append("")
    out += ["### They answered you", "", "You send the answer yourself, then write `yes` behind `sent:`.", ""]
    for n, p in enumerate(sorted(items["replies"], key=lambda p: str(p.get("replied_at"))), 1):
        key = f"conn:{p['id']}#{_stamp(p, 'replied_at')}"
        out += [f"#### H{n}. {_person(p)} <!-- {key} -->", "", f"- Answered on {settings.local_day(p.get('replied_at'))}{_links(p)}"]
        if p.get("thread_excerpt"):
            out.append(f"- They wrote: {_cut(p['thread_excerpt'], 600)}")
        out += ["- A draft for you, change what you like:", *quoted(p["draft_reply"])] if p.get("draft_reply") else ["- The draft of an answer is written next"]
        out += [_line("sent", ("sent", key, ""), typed), ""]
    if not items["replies"]:
        out += ["(nobody waits for an answer)", ""]
    if items["due"] and mode != "off":
        out += ["### Requests that wait", ""]
        if mode == "draft":
            out += ["You click Connect on the profile, without a note, then write `yes` behind `sent:`.", ""]
        for p in items["due"]:
            late = " · **overdue**" if connections.is_overdue(p) else ""
            if mode == "draft":
                key = f"ask:{p['id']}#{_stamp(p, 'due_at')}"
                out += [f"- {_person(p)}{_links(p)}{late} <!-- {key} -->", f"  Why: {_cut(p.get('due_reason'), 160)}", _line("sent", ("sent", key, ""), typed, "  - ")]
            else:
                out.append(f"- {_person(p)}{_links(p)} · since {settings.local_day(p.get('due_at'))}{late}: {_cut(p.get('due_reason'), 160)}")
        out.append("")
    names = [(label, "; ".join(f"{p['name']} ({p['company']})" for p in items[k])) for label, k in
             (("Accepted today", "accepted_today"), ("Requests sent today", "requested_today"), ("Openers sent today", "openers_today"), ("Withdrawn today", "withdrawn_today"))]
    out += [f"- {label}: {value}" for label, value in names if value]
    if items["stale"]:
        out.append(f"- No answer for more than {caps['withdraw_after_days']} days, to be withdrawn: " + "; ".join(p["name"] for p in items["stale"][:12]) + (" ..." if len(items["stale"]) > 12 else ""))
    return out


# --- sections F and G, and the first lines ----------------------------------------------------------------------

def answers_block(rows: list, day: str) -> list:
    out = []
    week = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
    for r in rows:
        job = f"{r.get('position')} at {r.get('company')}"
        got = tracker.parse_date(r.get("reply_received"))
        if r.get("status_norm") == "interview" and not r.get("closed_at"):
            out.append(f"- **Interview**: {job}. Next: {_cut(r.get('next_action'), 160)}")
        elif got and week <= got <= day:
            out.append(f"- Answer on {got}: {job} ({r.get('status_norm')})")
    for d in tracker.due(day):
        r = d["row"]
        who = (r.get("contact_made") or {}).get("who") if isinstance(r.get("contact_made"), dict) else ""
        job = f"{r.get('position')} at {r.get('company')}, applied {r.get('applied_at')}"
        out.append(f"- Follow up since {d['since']}: {job}. Contact: {who or 'nobody named'}. Next: {_cut(r.get('next_action'), 160)}" if d["what"] == "follow up"
                   else f"- No answer after the follow-up of {r.get('followup_sent')}: {job}. The row can be closed")
    since = (date.fromisoformat(day) - timedelta(days=RECEIPT_DAYS)).isoformat()
    for r in rows:
        if r.get("status_norm") == "submitted" and r.get("outcome") == "open" and since <= str(r.get("applied_at")) <= day:
            out.append(f"- {r.get('position')} at {r.get('company')}, sent on {r.get('applied_at')}: " + receipt_words())
    return out or ["(nothing is due, and nobody answered in the last seven days)"]


def receipt_words() -> str:
    return "no receipt found yet; look for it in the mailbox, the spam folder too" if settings.mail_connected() else "waiting for your word that the receipt arrived"


def day_block(day: str, rows: list) -> list:
    s = day_queue.summary(day)
    names, out = {lane["id"]: lane["name"] for lane in settings.lanes()}, []
    for lane, name in names.items():
        x = s["lanes"].get(lane, {})
        out.append(f"- {name}: found {x.get('found', 0)}, scored {x.get('scored', 0)}, at the floor or above {x.get('fits', 0)}, in the works {x.get('built', 0)}, ready {x.get('ready', 0)}, "
                   f"your call {x.get('your_call', 0)}, skipped {x.get('skipped', 0)}, submitted {x.get('submitted', 0)}")
    if s["found"]:
        out.append("- Found today: " + ", ".join(f"{k.replace('|', ' for ')} {v}" for k, v in sorted(s["found"].items())))
    if s["by_region"]:
        out.append("- By region: " + ", ".join(f"{k} {v}" for k, v in sorted(s["by_region"].items(), key=lambda kv: settings.region_rank(kv[0]))) + f"; hiring posts {s['posts_found']}")
    waiting = [c for c in day_queue.rows("scored") if (c.get("score") or 0) >= settings.fit_floor()]
    if waiting:
        out.append("- Good fits that are not built yet: " + "; ".join(f"{c['role']} at {c['company']} ({c['score']:g})" for c in sorted(waiting, key=day_queue.order_key)[:10]))
    given = [d for _, d in packs.reviews([]) if settings.local_day((d.get("approval") or {}).get("approved_at")) == day]
    out.append(f"- You approved {len(given)} today; {sum(1 for r in rows if r.get('applied_at') == day)} went out today")
    since = (date.fromisoformat(day) - timedelta(days=30)).isoformat()
    for lane, name in names.items():
        sel = [r for r in rows if r.get("status_norm") in DONE_STATUSES and since <= str(r.get("applied_at")) <= day and r.get("lane") == lane]
        out.append(f"- Last 30 days, {name}: {len(sel)} applications, {sum(bool(r.get('reply_received')) or r.get('outcome') in ('interview', 'rejected') for r in sel)} answers, "
                   f"{sum(bool(r.get('interviewed_at')) for r in sel)} interviews")
    return out


def open_entries() -> list:
    """The open entries of state/needs-user-review.md: [(title, what the person has to do)], as they stand, the newest on top."""
    text = paths.read_text(paths.NEEDS_REVIEW) if paths.NEEDS_REVIEW.exists() else ""
    out = []
    for part in re.split(r"^##[ \t]+(?=\d{4}-\d{2}-\d{2})", text, flags=re.M)[1:]:
        if not re.search(r"^\W*done\W*:", part, re.M | re.I):
            you = re.search(r"^\W*you\W*:\W*(.+)$", part, re.M | re.I)
            out.append((part.splitlines()[0].strip(), _cut(you.group(1).strip(" *"), 200) if you else ""))
    return out


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def first_lines(sections: dict, calls: int, replies: int, entries: list) -> list:
    """What the person should do, the most urgent first."""
    out, wait = [], messages_waiting()
    ready = [x for x in sections["A"] if x[1].get("status") != "approved"]
    if replies:
        out.append(f"- **{_count(replies, 'person', 'people')} answered you** and {'waits' if replies == 1 else 'wait'} for your reply (section H)")
    if wait["drafts"]:
        out.append(f"- {_count(len(wait['drafts']), 'message waits', 'messages wait')} for your OK (section H)")
    if ready:
        job, _, m, _ = min(ready, key=lambda x: _rank(x[2]["deadline"], x[2]["score"]))
        company, role = packs.title(job)
        out.append(f"- **{_count(len(ready), 'application is', 'applications are')} ready** for your yes (section A); first: {role} at {company}, {_deadline(m['deadline'])}")
    if len(sections["A"]) > len(ready):
        out.append(f"- {_count(len(sections['A']) - len(ready), 'approved application waits', 'approved applications wait')} to be sent: say \"apply now\" when you sit at the computer")
    if calls:
        out.append(f"- {_count(calls, 'job waits', 'jobs wait')} for your decision (section C): `yes` behind `tick:` gets it built, `no` drops it")
    if sections["B"]:
        out.append(f"- {_count(len(sections['B']), 'application waits', 'applications wait')} for an answer or a repair (section B)")
    for title, you in entries[:5]:
        out.append(f"- From `state/needs-user-review.md`: {title}" + (f". You: {you}" if you else ""))
    if len(entries) > 5:
        out.append(f"- and {len(entries) - 5} more in `state/needs-user-review.md`")
    return out or ["- Nothing waits for you today"]


# --- build ------------------------------------------------------------------------------------------------------

def collect() -> tuple:
    """({"A": [(folder, review, meta, what it waits for)], ...}, queue rows for C, queue rows for D, tracker rows)."""
    rows = tracker.load_rows()
    done, stages, out, listed = tracker_done(rows), queue_stages(), {k: [] for k in "ABCD"}, set()
    for _, review in packs.reviews([]):
        job = review["job_dir"]
        folder = paths.ROOT / job
        if not folder.is_dir() or not_open(job, review, stages, done):
            continue
        m = packs.meta(folder)
        section, waits = section_of(folder, review, m)
        out[section].append((folder, review, m, waits))
        listed.add(job)
        company, role = packs.title(folder)
        listed.add((tt.company_key(company), tt.fold(role)))

    def loose(c):
        return str(c.get("pack_dir")) not in listed and (tt.company_key(c["company"]), tt.fold(c["role"])) not in listed
    calls = sorted((c for c in day_queue.rows("your_call") if loose(c)), key=lambda c: _rank(c.get("deadline"), c.get("score")))
    return out, calls, [c for c in day_queue.rows("skipped") if loose(c)], rows


HOW_TO = ("Write behind the words that end with a colon, and leave the rest as it is. `answer:` your facts · `instruction:` what should be different · `tick:` `yes` or `no` · "
          "`reject:` the reason, and the job is gone for good · `ok:` `yes` to send exactly this text · `sent:` `yes` when you sent it. Or just say it to Claude. "
          "Then say \"let us go through the packet\". Nothing is submitted and nothing is sent without your yes.")


def build(day: str, run: str = "") -> int:
    typed = carried(day)
    sections, calls, skipped, rows = collect()
    skipped = [c for c in skipped if settings.local_day(c.get("updated_at")) == day]
    replies, entries = [p for p in connections.people() if p["state"] == "replied"], open_entries()
    top = first_lines(sections, len(sections["C"]) + len(calls), len(replies), entries)
    out = [f"# Review packet {day}" + (f" ({run})" if run else ""), "", *top, "", f"> {HOW_TO}", ""]
    n = 0
    ids = settings.lane_ids()
    for lane in settings.lanes():
        def mine(x, lid=lane["id"]):
            return (x if x in ids else ids[0]) == lid   # a pack without a valid lane shows up in the first one
        out += [f"## {lane['name']}", ""]
        empty = []
        for letter, title in (("A", "Ready to approve"), ("B", "Waits for something"),
                              ("C", f"Your call (fit {settings.your_call_floor():g} up to {settings.fit_floor():g}; built only if you say so)")):
            here = sorted((x for x in sections[letter] if mine(x[2]["lane"])), key=lambda x: _rank(x[2]["deadline"], x[2]["score"]))
            loose = [c for c in calls if mine(c["lane"])] if letter == "C" else []
            if not here and not loose:
                empty.append(letter)
                continue
            out += [f"### {letter}. {title}", ""]
            for folder, review, m, waits in here:
                n += 1
                out += pack_block(n, folder, review, m, letter, waits, typed)
            for c in loose:
                n += 1
                out += job_block(n, c, typed)
        low = [f"- {packs.title(f)[1]} at {packs.title(f)[0]}: {m['score']:g}, {_cut(m['reason'], 160)}" for f, _, m, _ in sections["D"] if mine(m["lane"])]
        low += [f"- {c['role']} at {c['company']}: " + (f"{c['score']:g}, " if c.get("score") is not None else "") + f"{_cut(c.get('reason') or '; '.join(c.get('gates') or []), 160)} · [advert]({c['url']})"
                for c in skipped if mine(c["lane"])]
        if low:
            out += ["### D. Skipped today", "", *low, ""]
        else:
            empty.append("D")
        if empty:
            out += [f"(nothing in {', '.join(empty)})", ""]
    out += ["## E. What would be worth learning", "", *learning_block(typed), ""]
    out += ["## F. Answers and follow-ups", "", *answers_block(rows, day), ""]
    out += ["## H. Connections and messages", "", *contacts_block(day, typed), ""]
    out += ["## G. The day in numbers", "", *day_block(day, rows), ""]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out))
    lost = [(k, v) for k, v in typed.items() if v not in text]
    if lost:   # typed for an entry that is no longer listed: shown once more, so that nothing disappears silently
        text += "\n## Your lines for entries that are no longer listed\n\n" + "\n".join(f"- {label}: {v} ({entry.split(':', 1)[1]})" for (label, entry, _), v in lost) + "\n"
    safe_json.atomic_write_text(packet_path(day), text)
    size = {k: len(v) for k, v in sections.items()}
    print(f"written: {paths.rel(packet_path(day))}  A {size['A']}  B {size['B']}  C {size['C'] + len(calls)}  D {size['D'] + len(skipped)}  messages {len(messages_waiting()['drafts'])}  replies {len(replies)}")
    print("\n".join(top))
    return 0


# --- check, read, apply-answers ------------------------------------------------------------------------------------

def newest(day) -> str:
    """The packet somebody means: the day given, else the newest one."""
    days = packet_days()
    if day and not settings.valid_day(day):
        raise paths.PipelineError(f"--date {day!r} is not a day; write YYYY-MM-DD")
    if day and day not in days or not days:
        raise paths.PipelineError(f"there is no packet{f' of {day}' if day else ' yet'}; write one: python scripts/validation/review_packet.py build")
    return day or days[-1]


def stale_entries(day: str) -> list:
    """Entries of a written packet that are no longer open, and your-call jobs it does not name."""
    text = paths.read_text(packet_path(day))
    done, stages, out = tracker_done(tracker.load_rows()), queue_stages(), []
    people, queue = {p["id"]: p for p in connections.people()}, day_queue.load()["candidates"]
    drafts = {message_key(path, review) for _, path, review in messages_waiting()["drafts"]}
    marks = list(dict.fromkeys(MARK.findall(text)))
    for mark in marks:
        kind, name = mark.split(":", 1)
        why = ""
        if kind == "pack":
            review = packs.load_review(paths.ROOT / name) if (paths.ROOT / name).is_dir() else {}
            why = not_open(name, review, stages, done) if review else "its folder is gone"
        elif kind == "cand":
            stage = (queue.get(name) or {}).get("stage", "gone")
            why = "" if stage == "your_call" else f"{stage} in the queue"
        elif kind == "msg":
            why = "" if mark in drafts else "approved, replaced, declined or changed since"
        elif kind in ("conn", "ask", "opener"):
            who = people.get(name.rsplit("#", 1)[0]) or {}
            want = {"conn": "replied", "ask": "request_due", "opener": "accepted"}[kind]
            why = "" if who.get("state") == want else f"{who.get('name') or name}: {who.get('state', 'gone').replace('_', ' ')}"
        if why:
            out.append(f"NO LONGER OPEN: {name}: {why}")
    for c in day_queue.rows("your_call"):
        if f"cand:{day_queue.norm_url(c['url'])}" not in marks and f"pack:{c.get('pack_dir')}" not in marks:
            out.append(f"MISSING: {c['role']} at {c['company']} waits for the person's decision and is not in the packet")
    return out


def check(day: str) -> int:
    lines = stale_entries(day)
    for line in lines:
        print(line)
    if lines:
        print(f"FAIL: {_count(len(lines), 'difference', 'differences')} in {paths.rel(packet_path(day))}; build it again: python scripts/validation/review_packet.py build")
        return 1
    print(f"OK: everything in {paths.rel(packet_path(day))} is still open")
    return 0


def read(day: str) -> int:
    out = {"date": day, **{k: [] for k in ("answers", "instructions", "ticks", "rejects", "oks", "sent")}}
    for (label, entry, question), text in typed_lines(day).items():
        if label == "answer":
            out["answers"].append({"pack": entry, "id": question, "answer": text})
        else:
            out["sent" if label == "sent" else label + "s"].append({"target": entry, "text": text})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def withdraw(entry: str, reason: str) -> None:
    """The person said no to a job: queue row and review record say so, and an approval is gone."""
    kind, name = entry.split(":", 1)
    queue = day_queue.load()["candidates"]
    for r in [queue[name]] if kind == "cand" and name in queue else [r for r in queue.values() if kind == "pack" and r.get("pack_dir") == name]:
        if r["stage"] not in OUT_OF_QUEUE + SENT_STAGES:
            day_queue.set_stage(r["url"], "withdrawn", reason=reason)
    folder = paths.ROOT / name
    if kind == "pack" and folder.is_dir():
        with safe_json.locked(packs.review_path(folder)):
            review = packs.load_review(folder)
            if review and not (review.get("withdrawn") or {}).get("at"):
                review["withdrawn"] = {"at": settings.now_iso(), "reason": reason}
                if review.pop("approval", None):
                    review["status"] = "validated"
                packs.save_review(folder, review)
                print(f"{name}: withdrawn ({reason})")


def _yes(text: str) -> bool:
    return text.strip().lower().rstrip(".! ") in YES


def _no(text: str) -> bool:
    return text.strip().lower().rstrip(".! ") in NO


def apply_answers(day: str) -> int:
    """Enter every line once. What a session has to do by hand is printed last."""
    log, todo, problems, facts_in = applied(), [], 0, 0
    for key, text in typed_lines(day).items():
        (label, entry, question), mark = key, _fingerprint(key, text)
        if mark in log:
            continue
        kind, name = entry.split(":", 1)
        entered = True
        if label == "answer":
            if profile_gaps.answer(question, text):
                facts_in += 1
            else:
                print(f"answer to {question}: the question is closed already, nothing was changed")
        elif label == "reject" or (label == "tick" and _no(text) and kind in ("cand", "pack")):
            withdraw(entry, "the person said no" if _no(text) or _yes(text) else text)
        elif label == "tick" and kind == "learn":
            if _yes(text) or _no(text):
                profile_gaps.set_learning(name, _yes(text))
            if _yes(text):
                todo.append(f"learning: plan a small project or course for {name.split(':', 1)[1]} with the person (Rule 164)")
        elif label == "tick" and _yes(text) and kind == "cand":
            row = day_queue.load()["candidates"].get(name) or {}
            if row.get("stage") == "your_call":
                day_queue.set_stage(row["url"], "building", reason=f"{row.get('reason') or ''} | the person's direction: tick yes in the packet of {day}".strip(" |"))
                todo.append(f"build {row['role']} at {row['company']} with user_directed: yes ({row['url']}, Rule 163)")
        elif label == "tick" and _yes(text):
            todo.append(f"{name}: write user_directed: yes into meta-data.md, then validate and review it (Rule 163)")
        elif label == "tick":
            todo.append(f"{name}: '{text}' behind tick: is neither yes nor no; ask the person")
        elif label == "ok" and not _yes(text):
            todo.append(f"message {name}: '{text}' behind ok: is not a yes, so it is not approved; change the text or ask")
        elif label == "ok":
            file, _, sha = name.rpartition("#")
            code = outreach_gate.approve(paths.OUTREACH_REVIEWS / file, f"ok: {text}", packet=day, expect=sha)
            entered = code != outreach_gate.SCHEDULED   # a live session enters it later
            problems += code != 0
        elif label == "sent" and _yes(text):
            entered = _sent(kind, name)
            problems += not entered
        elif label == "instruction":
            todo.append(f"change {name}: {text}")
        if entered:
            log[mark] = {"at": settings.now_iso(), "packet": day}
    safe_json.atomic_save(_applied_file(), log)
    if facts_in:
        todo.insert(0, f"{_count(facts_in, 'answer stands', 'answers stand')} in profile-updates.md: python scripts/validation/profile_gaps.py promote, show the person the lines, then --apply")
    print("\n".join(["to do:", *(f"- {t}" for t in todo)]) if todo else "nothing else to do from this packet")
    return 1 if problems else 0


def _sent(kind: str, name: str) -> bool:
    """The person sent an answer, a request or an opener on LinkedIn themselves. What moved on already stays as it is."""
    pid, _, stamp = name.rpartition("#")
    p = connections.load()["people"].get(pid) or {}
    if kind == "conn" and p.get("state") == "replied" and _stamp(p, "replied_at") == stamp:
        return connections.set_state(pid, "handed_over") == 0
    if kind == "ask" and p.get("state") == "request_due":
        return connections.set_state(pid, "requested") == 0
    if kind == "opener" and p.get("state") == "accepted":
        path, review = messages.latest_approved(p["name"])
        return path is not None and review["body_sha256"].startswith(stamp) and connections.set_state(pid, "opener_sent", opener_review=paths.rel(path)) == 0
    return True


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="review_packet.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, text in (("build", "write the packet"), ("check", "is the packet still true"), ("read", "the person's lines as JSON"), ("apply-answers", "enter the person's lines")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--date", metavar="YYYY-MM-DD")
        if name == "build":
            p.add_argument("--run", default="", metavar="NAME")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        if a.date and not settings.valid_day(a.date):
            raise paths.PipelineError(f"--date {a.date!r} is not a day; write YYYY-MM-DD")
        return build(a.date or settings.today(), re.sub(r"\s+", " ", a.run).strip())
    day = newest(a.date)
    return {"check": check, "read": read, "apply-answers": apply_answers}[a.cmd](day)


if __name__ == "__main__":
    paths.run(main)
