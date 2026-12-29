#!/usr/bin/env python3
"""The daily queue, the discovery watermarks and the run marker (Rules 156, 162, 165, 167, 168, 169).

Every posting a run touches is one row of state/queue.json with its stage. Every source and lane has a watermark in
state/discovery-watermark.json: the time up to which it was read. Both are written the moment something happens, so
a run that stops halfway leaves them right and the next run continues from them. One row per call (Rule 141).

    python scripts/lib/day_queue.py add --json-file state/tmp/candidate.json
        {"company": "...", "role": "...", "url": "...", "source": "<id of sources.md>", "lane": "<lane>", "region": "home",
         "posted_at": "YYYY-MM-DD", "deadline": "YYYY-MM-DD",
         "post_url": "<the LinkedIn post, Rule 167>", "poster": {"name": "...", "profile_url": "https://www.linkedin.com/in/..."}}
        An advert that the person brought as text, without a link: leave "url" out and write "source": "person". The row is then
        called pasted:<company>/<role>; set --new-url <url> gives it its address once the person has found it.
    python scripts/lib/day_queue.py set --url <url> --stage scored --score 7.5 --reason "..."
        more options: --pack cvs/<company>/<role> --deadline YYYY-MM-DD --gates "language:no;on-site:other city" --posted-at YYYY-MM-DD
        --region <region> --new-url <url> --post-url <url> --poster-name "..." --poster-url <profile url>
    python scripts/lib/day_queue.py list --stage found --lane <lane> --region <region> --source <id> --today --ordered --json
        (--ordered: the order of work, Rules 44, 167 and 169: hiring posts first, then the home country and region by region, newest first)
    python scripts/lib/day_queue.py watermark get --source <id> --lane <lane>
    python scripts/lib/day_queue.py watermark set --source <id> --lane <lane> --value 2030-01-31T12:00:00Z
    python scripts/lib/day_queue.py summary --date YYYY-MM-DD
    python scripts/lib/day_queue.py run start --scheduled
    python scripts/lib/day_queue.py run end
    python scripts/lib/day_queue.py run status

--json '<...>' works instead of --json-file, but quotes get lost in some shells; a file in state/tmp/ is deleted after reading.
Stages: found, gated, scored, building, validated, reviewed, then waiting_facts or ready, approved, submitted, confirmed.
Side exits: your_call (between the two floors), skipped (below them, or a gate), withdrawn (the person said no), closed
(the advert is gone). Lanes and regions are the ids of search-and-apply/profile.json; the region "home" is the default.
run start --scheduled marks a scheduled run in state/run.json for at most six hours: while it is active nothing can be
approved or submitted. run end closes it.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import registry  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools  # noqa: E402

STAGES = ("found", "gated", "scored", "building", "validated", "reviewed", "waiting_facts", "ready",
          "your_call", "skipped", "approved", "submitted", "confirmed", "withdrawn", "closed")
# Names that need no row in sources.md: the application systems behind an advert, and postings the person brings along.
SOURCES_HINT = ("linkedin", "linkedin_post", "greenhouse", "lever", "ashby", "workable", "personio", "teamtailor", "recruitee",
                "smartrecruiters", "workday", "successfactors", "company_site", "person", "other")
# A hiring post (Rule 167) carries `linkedin_post`, or the registry id `linkedin_posts`; both come first.
POST_SOURCES = ("linkedin_post", "linkedin_posts")
SOURCE_RANK = {"linkedin_post": 0, "linkedin_posts": 0, "linkedin_jobs": 1, "linkedin": 1, "linkedin_remote": 3}
ID_PARAMS = {"jk", "vjk", "currentjobid", "gh_jid", "jobid", "job_id", "jid", "id", "vacancyid", "postingid"}


def order_key(row: dict):
    """The order of work (Rules 167, 169): hiring posts first, then region by region, newest first, higher score first."""
    posted = re.sub(r"\D", "", str(row.get("posted_at") or "")[:10])
    return (SOURCE_RANK.get(row.get("source"), 2), settings.region_rank(row.get("region") or "home"),
            -int(posted or 0), -(row.get("score") or 0))


def norm_url(url) -> str:
    """The key of a posting: no scheme, www, fragment or tracking parameters, but the parameters that name the
    posting stay. Without them every advert of a board that uses one page (viewjob?jk=...) would be the same row."""
    u = re.sub(r"^https?://", "", str(url or "").strip(), flags=re.I)
    u = re.sub(r"^www\.", "", u, flags=re.I)
    base, _, query = u.split("#", 1)[0].partition("?")
    keep = sorted(p.lower() for p in query.split("&") if p.split("=", 1)[0].lower() in ID_PARAMS and "=" in p)
    return base.rstrip("/").lower() + ("?" + "&".join(keep) if keep else "")


def load() -> dict:
    q = safe_json.load(paths.QUEUE, {"version": 1, "candidates": {}})
    q.setdefault("version", 1)
    q.setdefault("candidates", {})
    return q


def save(q: dict) -> None:
    safe_json.atomic_save(paths.QUEUE, q, backup=True)


def seen_elsewhere(company, role, key) -> None:
    """Say so when the same role stands in the queue under another address, or an application to the employer is on
    record. Advice, never a refusal: another role at the same employer carries on (Rules 48, 138)."""
    import tracker
    for k, r in load()["candidates"].items():
        if k != key and text_tools.same_company(r.get("company"), company) and text_tools.fold(r.get("role")) == text_tools.fold(role):
            print(f"CHECK: the queue has {r['company']} / {r['role']} already, at stage {r['stage']}, under {r['url']}. "
                  "When it is the same posting, set this one to skipped")
    for r in tracker.load_rows():
        if text_tools.same_company(r.get("company"), company):
            print(f"CHECK: an application to {r.get('company')} is on record: {r.get('position')} "
                  f"({r.get('status')}, {str(r.get('applied_at') or '')[:10] or 'no date'}). The same role is never applied for twice (Rule 48)")


def pasted_name(cand: dict) -> str:
    """The name of an advert without an address, "" while company or role is missing."""
    company, role = (str(cand.get(k) or "").strip() for k in ("company", "role"))
    return f"pasted:{text_tools.company_slug(company)}/{text_tools.slug(role)}" if company and role else ""


@safe_json.exclusive(lambda: paths.QUEUE)
def add(cand: dict) -> int:
    pasted = not str(cand.get("url") or "").strip() and str(cand.get("source") or "").strip().lower() == "person"
    if pasted:
        cand = {**cand, "url": pasted_name(cand)}
    missing = [k for k in ("company", "role", "url", "source", "lane") if not str(cand.get(k) or "").strip()]
    if missing:
        print("REFUSED: missing " + ", ".join(missing) + (". An advert that the person pasted as text needs no url: write \"source\": \"person\"" if missing == ["url"] else "")); return 1
    lane, region = str(cand["lane"]).strip(), str(cand.get("region") or "home").strip().lower()
    if lane not in settings.lane_ids():
        print(f"REFUSED: lane {lane!r} is not one of {', '.join(settings.lane_ids())} (profile.json, Rule 165)"); return 1
    if region not in settings.regions():
        print(f"REFUSED: region {region!r} is not one of {', '.join(settings.regions())} (profile.json, Rule 169)"); return 1
    src = str(cand["source"]).strip().lower()
    known = registry.ids()
    if known and src not in known and src not in SOURCES_HINT:
        print(f"REFUSED: source {src!r} is not a row of search-and-apply/sources.md (Rule 168); add the board there first"); return 1
    poster = cand.get("poster") or None
    if poster and not isinstance(poster, dict):
        print("REFUSED: poster must be an object with name and profile_url"); return 1
    q = load()
    key = norm_url(cand["url"])
    if key in q["candidates"]:
        row = q["candidates"][key]
        print(f"exists: {row['company']} / {row['role']} [{row['lane']}] stage {row['stage']} (found {settings.local_day(row['found_at'])})")
        return 0
    ts = settings.now_iso()
    row = {"company": text_tools.nfc(cand["company"]).strip(), "role": text_tools.nfc(cand["role"]).strip(), "url": str(cand["url"]).strip(),
           "source": src, "lane": lane, "region": region, "posted_at": cand.get("posted_at"), "deadline": cand.get("deadline"),
           "post_url": cand.get("post_url"), "poster": poster, "found_at": ts, "stage": "found", "score": None, "gates": [],
           "reason": "", "pack_dir": None, "updated_at": ts, "history": [{"stage": "found", "at": ts}]}
    q["candidates"][key] = row
    save(q)
    print(f"added: {row['company']} / {row['role']} [{row['lane']}/{row['region']}] from {row['source']}" + (f" (post by {poster.get('name')})" if poster else ""))
    if pasted:
        print(f"no address: its name here is {row['url']}, use that with set --url. It is judged and built like any other. Before anything can be submitted the person "
              "has to say where the form is: set --new-url <url>")
    seen_elsewhere(row["company"], row["role"], key)
    return 0


@safe_json.exclusive(lambda: paths.QUEUE)
def set_stage(url, stage: str, **fields) -> int:
    """Move a posting to a stage and note what became known about it; a field given as None stays as it is."""
    if stage not in STAGES:
        print(f"REFUSED: stage {stage!r} is not one of {', '.join(STAGES)}"); return 1
    q = load()
    row, new = q["candidates"].get(norm_url(url)), fields.pop("new_url", None)
    if row is None:
        print(f"REFUSED: no posting with the address {url} in the queue; add it first"); return 1
    if new is not None:
        if not re.fullmatch(r"https?://\S+", new.strip(), re.I):
            print("REFUSED: --new-url needs a whole address that begins with https://"); return 1
        if q["candidates"].get(norm_url(new), row) is not row:
            print(f"REFUSED: the queue has another posting under {new}"); return 1
        q["candidates"][norm_url(new)] = q["candidates"].pop(norm_url(url))
        row["url"] = new.strip()
    for k, v in fields.items():
        if v is None:
            continue
        if k == "gates":
            row["gates"] = [g.strip() for g in str(v).split(";") if g.strip()]
        elif k == "score":
            row["score"] = float(v)
        elif k == "region":
            if v not in settings.regions():
                print(f"REFUSED: region {v!r} is not one of {', '.join(settings.regions())} (profile.json, Rule 169)"); return 1
            row["region"] = v
        elif k in ("poster_name", "poster_url"):
            row["poster"] = dict(row.get("poster") or {})
            row["poster"]["name" if k == "poster_name" else "profile_url"] = v
        elif k == "pack_dir":
            row["pack_dir"] = paths.rel(paths.locate(v))
        else:
            row[k] = v
    row["stage"] = stage
    row["updated_at"] = settings.now_iso()
    row["history"].append({"stage": stage, "at": row["updated_at"], **({"score": row["score"]} if row.get("score") is not None else {})})
    save(q)
    print(f"{row['company']} / {row['role']} [{row['lane']}] -> {stage}" + (f" (score {row['score']:g})" if row.get("score") is not None else ""))
    return 0


def rows(stage=None, lane=None, today=False, on_date=None, region=None, source=None) -> list:
    day = on_date or (settings.today() if today else None)
    out = []
    for row in load()["candidates"].values():
        row.setdefault("region", "home")
        if any(want and row.get(k) != want for k, want in (("stage", stage), ("lane", lane), ("region", region), ("source", source))):
            continue
        if day and day not in (settings.local_day(row.get("found_at")), settings.local_day(row.get("updated_at"))):
            continue
        out.append(row)
    return sorted(out, key=lambda r: (str(r.get("lane")), str(r.get("stage")), text_tools.fold(r.get("company"))))


def list_cmd(a) -> int:
    sel = rows(a.stage, a.lane, a.today, region=a.region, source=a.source)
    if a.ordered:
        sel = sorted(sel, key=order_key)
    if a.json:
        print(json.dumps(sel, ensure_ascii=False, indent=1)); return 0
    for r in sel:
        poster = (r.get("poster") or {}).get("name")
        print(f"[{r['lane']}/{r['region']}] {r['stage']:<13} {r['company']} / {r['role']}  score={r.get('score')}  {r['source']}  {r['url']}"
              + (f"  post by {poster}" if poster else ""))
    print(f"{len(sel)} posting(s)")
    return 0


def summary(on_date=None) -> dict:
    """The counts of one day, for the day report of the packet."""
    day = on_date or settings.today()
    out = {"date": day, "found": {}, "by_stage": {}, "lanes": {}, "by_region": {}, "posts_found": 0}
    for r in load()["candidates"].values():
        found = settings.local_day(r.get("found_at")) == day
        touched = settings.local_day(r.get("updated_at")) == day
        if found:
            k = f"{r['source']}|{r['lane']}"
            out["found"][k] = out["found"].get(k, 0) + 1
            region = r.get("region") or "home"
            out["by_region"][region] = out["by_region"].get(region, 0) + 1
            out["posts_found"] += r.get("source") in POST_SOURCES
        if found or touched:
            lane = out["lanes"].setdefault(r["lane"], {"found": 0, "scored": 0, "fits": 0, "your_call": 0, "skipped": 0, "built": 0,
                                                       "ready": 0, "approved": 0, "submitted": 0})
            lane["found"] += found
            if r.get("score") is not None:
                lane["scored"] += 1
                lane["fits"] += r["score"] >= settings.fit_floor()
            st = r.get("stage")
            box = {"your_call": "your_call", "skipped": "skipped", "building": "built", "validated": "built", "reviewed": "built",
                   "waiting_facts": "built", "ready": "ready", "approved": "approved", "submitted": "submitted", "confirmed": "submitted"}.get(st)
            if box:
                lane[box] += 1
            out["by_stage"][st] = out["by_stage"].get(st, 0) + 1
    return out


@safe_json.exclusive(lambda: paths.WATERMARKS)
def watermark(action: str, source: str, lane: str, value=None) -> int:
    if lane not in settings.lane_ids():
        print(f"REFUSED: lane {lane!r} is not one of {', '.join(settings.lane_ids())} (profile.json, Rule 165)"); return 1
    marks = safe_json.load(paths.WATERMARKS, {})
    key = f"{source.strip().lower()}|{lane}"
    if action == "get":
        print(marks[key]["value"] if key in marks else "none")
        return 0
    if not value:
        print("REFUSED: watermark set needs --value, the time up to which the source was read"); return 1
    when = settings.parse_time(value)
    if when is None:
        print(f"REFUSED: --value {value!r} is not a time; write it like 2030-01-31T12:00:00Z"); return 1
    if when > datetime.now(timezone.utc) + timedelta(minutes=5):
        print(f"REFUSED: {value} lies in the future; the watermark is the time the source was read, or postings get lost"); return 1
    marks[key] = {"value": value, "updated_at": settings.now_iso()}
    safe_json.atomic_save(paths.WATERMARKS, marks)
    print(f"{key} = {value}")
    return 0


def _clock(value) -> str:
    dt = settings.parse_time(value)
    return dt.astimezone(settings.tz()).strftime("%Y-%m-%d %H:%M") if dt else "?"


def _a_run(r: dict) -> str:
    return "a scheduled run" if r.get("kind") == "scheduled" else "an interactive run"


@safe_json.exclusive(lambda: paths.RUN)
def run_marker(action: str, scheduled: bool = False) -> int:
    """state/run.json says whether a run is active. One run at a time; a run that broke off expires after six hours."""
    now = settings.active_run()
    if action == "status":
        if now is None:
            print("no run is active")
        else:
            print(f"active: {_a_run(now)} since {_clock(now.get('started_at'))} (it expires {_clock(now.get('expires_at'))})")
        return 0
    if action == "start":
        if now is not None:
            print(f"REFUSED: {_a_run(now)} is active since {_clock(now.get('started_at'))}. Two runs at the same time disturb each "
                  "other: stop here. When that run broke off and nothing works on it any more, close it first: python scripts/lib/day_queue.py run end")
            return 1
        start = datetime.now(timezone.utc)
        kind = "scheduled" if scheduled else "interactive"
        safe_json.atomic_save(paths.RUN, {"kind": kind, "started_at": start.isoformat(timespec="seconds"),
                                          "expires_at": (start + timedelta(hours=settings.RUN_HOURS)).isoformat(timespec="seconds")})
        print(f"started: {_a_run({'kind': kind})}" + (". Nothing can be approved or submitted until it ends" if scheduled else ""))
        return 0
    if now is None:
        print("no run is active"); return 0
    safe_json.atomic_save(paths.RUN, {**now, "ended_at": settings.now_iso()})
    print(f"ended: the {now.get('kind')} run that started {_clock(now.get('started_at'))}")
    return 0


def number(text: str) -> float:
    """A score as people write it: 7.5, 7,5 or 7.5/10."""
    try:
        return float(str(text).split("/")[0].strip().replace(",", "."))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="day_queue.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="put one posting into the queue")
    p.add_argument("--json")
    p.add_argument("--json-file")
    p = sub.add_parser("set", help="move a posting to a stage and note what is known")
    p.add_argument("--url", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--score", type=number)
    for opt in ("--reason", "--pack", "--deadline", "--gates", "--posted-at", "--region", "--new-url", "--post-url", "--poster-name", "--poster-url"):
        p.add_argument(opt)
    p = sub.add_parser("list", help="show postings")
    for opt in ("--stage", "--lane", "--region", "--source"):
        p.add_argument(opt)
    for opt in ("--today", "--ordered", "--json"):
        p.add_argument(opt, action="store_true")
    p = sub.add_parser("watermark", help="how far a source was read")
    p.add_argument("action", choices=("get", "set"))
    p.add_argument("--source", required=True)
    p.add_argument("--lane", required=True)
    p.add_argument("--value")
    p = sub.add_parser("summary", help="the counts of one day")
    p.add_argument("--date")
    p = sub.add_parser("run", help="mark the start and the end of a run")
    p.add_argument("action", choices=("start", "end", "status"))
    p.add_argument("--scheduled", action="store_true")
    return ap


def main(argv) -> int:
    a = parser().parse_args(argv)
    if a.cmd == "add":
        return add(paths.json_argument(a.json, a.json_file))
    if a.cmd == "set":
        return set_stage(a.url, a.stage, score=a.score, reason=a.reason, pack_dir=a.pack, deadline=a.deadline, gates=a.gates,
                         posted_at=a.posted_at, region=a.region, new_url=a.new_url, post_url=a.post_url, poster_name=a.poster_name, poster_url=a.poster_url)
    if a.cmd == "list":
        return list_cmd(a)
    if a.cmd == "watermark":
        return watermark(a.action, a.source, a.lane, a.value)
    if a.cmd == "run":
        return run_marker(a.action, a.scheduled)
    print(json.dumps(summary(a.date), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    paths.run(main)
