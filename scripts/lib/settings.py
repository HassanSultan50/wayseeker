#!/usr/bin/env python3
"""The person's settings: search-and-apply/profile.json (written by setup from templates/profile.template.json).

    python scripts/lib/settings.py            (shows what the scripts read, and every mistake in the file; exit 1 on a mistake)

Lanes and role families (Rule 165), regions with the home country first (Rules 44, 169), the fit floor (Rule 135), the page
limit (Rule 100), the LinkedIn mode and caps (Rule 166) and the time zone differ from person to person, so no script holds
them: every script asks here. A setting that is missing has a default. A
setting that is wrong stops the script with a plain message, because a silent default would hide the mistake.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import safe_json  # noqa: E402
from paths import CONFIG, PROFILE, RUN, SETUP, PipelineError, read_text, rel, run  # noqa: E402

DEFAULTS = {
    "schema": 1,
    "candidate": {"file_name": ""},
    "home": {"country": "", "code": "", "city": "", "timezone": ""},
    "regions": ["home", "eu", "us", "row"],
    "lanes": [{"id": "main", "name": "Main lane", "titles": [], "families": ["other"]}],
    "fit_floor": 7.0,
    "your_call_floor": 5.0,
    "cv_max_pages": 1,
    "languages": [],
    "linkedin": {"mode": "off", "per_run": 3, "per_day": 5, "per_week": 20, "openers_per_day": 5,
                 "withdraw_after_days": 21, "people_per_posting": 1, "window": ["07:00", "18:00"]},
    "schedule": {"enabled": False, "times": ["08:00"], "weekdays_only": True},
    "cv_headings": {"skills": ["Technical Skills", "Skills"],
                    "experience": ["Work Experience", "Research Experience", "Experience", "Employment"],
                    "education": ["Education"]},
}
# The usual titles in other languages, so that nobody has to teach them to the checks. The person's own names come first.
OTHER_LANGUAGES = {
    "skills": ["Competências", "Competências Técnicas", "Competencias", "Habilidades", "Aptitudes", "Compétences", "Compétences Techniques", "Kenntnisse",
               "Fachkenntnisse", "Kenntnisse und Fähigkeiten", "Fähigkeiten", "Kompetenzen", "Competenze", "Competenze Tecniche", "Vaardigheden", "Kompetenser",
               "Kompetens", "Färdigheter", "Ferdigheter", "Kompetanse", "Kompetencer", "Færdigheder", "Osaaminen", "Taidot", "Umiejętności", "Dovednosti",
               "Zručnosti", "Készségek", "Competențe", "Oskused", "Prasmes", "Įgūdžiai", "Beceriler", "Yetenekler", "Δεξιότητες", "Навички", "Навыки", "Умения"],
    "experience": ["Experiência Profissional", "Experiência", "Experiencia Profesional", "Experiencia Laboral", "Experiencia", "Expérience Professionnelle",
                   "Expériences Professionnelles", "Expérience", "Expériences", "Berufserfahrung", "Beruflicher Werdegang", "Esperienza Professionale",
                   "Esperienze Professionali", "Esperienza Lavorativa", "Werkervaring", "Arbetslivserfarenhet", "Yrkeserfarenhet", "Arbeidserfaring",
                   "Yrkeserfaring", "Erhvervserfaring", "Työkokemus", "Doświadczenie Zawodowe", "Doświadczenie", "Pracovní Zkušenosti", "Pracovné Skúsenosti",
                   "Munkatapasztalat", "Szakmai Tapasztalat", "Experiență Profesională", "Töökogemus", "Darba Pieredze", "Darbo Patirtis", "İş Deneyimi",
                   "Επαγγελματική Εμπειρία", "Досвід Роботи", "Опыт Работы", "Професионален Опит"],
    "education": ["Formação", "Formação Académica", "Formação Acadêmica", "Educação", "Formación", "Formación Académica", "Educación", "Formation", "Formations",
                  "Ausbildung", "Ausbildung und Studium", "Studium und Ausbildung", "Studium", "Bildungsweg", "Istruzione", "Istruzione e Formazione",
                  "Formazione", "Opleiding", "Opleidingen", "Utbildning", "Utdanning", "Utdannelse", "Uddannelse", "Koulutus", "Wykształcenie", "Vzdělání",
                  "Vzdelanie", "Tanulmányok", "Végzettség", "Educație", "Studii", "Haridus", "Izglītība", "Išsilavinimas", "Eğitim", "Εκπαίδευση", "Освіта",
                  "Образование"],
}
LINKEDIN_MODES = ("off", "draft", "live")
LEVELS = ("a1", "a2", "b1", "b2", "c1", "c2", "native")
ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
RUN_HOURS = 6

_cache: dict = {"key": None, "value": None}


class SettingsError(PipelineError):
    """profile.json holds something the scripts cannot use."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def problems(p: dict) -> list:
    """Every mistake in a profile, one plain sentence each."""
    bad = []

    def number(value, name, low, high, whole=False):
        kind = int if whole else (int, float)
        if isinstance(value, bool) or not isinstance(value, kind) or not low <= value <= high:
            bad.append(f"{name} must be a {'whole ' if whole else ''}number from {low} to {high} (found {value!r})")

    def text_list(value, name, need_one=True):
        if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value) or (need_one and not value):
            bad.append(f"{name} must be a list of words, for example [\"...\"] (found {value!r})")
            return False
        return True

    for key in ("candidate", "home", "linkedin", "schedule", "cv_headings"):
        if not isinstance(p.get(key), dict):
            bad.append(f"{key} must be an object {{...}}")
    if bad:
        return bad
    name = p["candidate"].get("file_name")
    if not isinstance(name, str) or (name and not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", name)):
        bad.append(f"candidate.file_name must be the name for the PDF files, plain letters and hyphens only, like Sam-Example (found {name!r})")
    for key in ("country", "code", "city", "timezone"):
        if not isinstance(p["home"].get(key, ""), str):
            bad.append(f"home.{key} must be text")
    if isinstance(p["home"].get("code"), str) and p["home"]["code"] and not re.fullmatch(r"[A-Za-z]{2}", p["home"]["code"]):
        bad.append(f"home.code must be the two-letter country code (found {p['home']['code']!r})")
    if text_list(p.get("regions"), "regions"):
        regions_ = p["regions"]
        if regions_[0] != "home":
            bad.append("regions must start with \"home\": the person's own country is always first")
        if len(set(regions_)) != len(regions_) or any(not ID.fullmatch(r) for r in regions_):
            bad.append(f"regions must be different short ids in small letters (found {regions_!r})")
    lanes_ = p.get("lanes")
    if not isinstance(lanes_, list) or not lanes_ or any(not isinstance(lane, dict) for lane in lanes_):
        bad.append("lanes must be a list with at least one lane {\"id\", \"name\", \"titles\", \"families\"}")
    else:
        ids = [lane.get("id") for lane in lanes_]
        for lane in lanes_:
            lid = lane.get("id")
            if not isinstance(lid, str) or not ID.fullmatch(lid):
                bad.append(f"a lane id must be a short word in small letters, like \"qa\" (found {lid!r})")
                continue
            if not isinstance(lane.get("name"), str) or not lane["name"].strip():
                bad.append(f"lane {lid}: name must be text")
            text_list(lane.get("titles"), f"lane {lid}: titles", need_one=False)
            if text_list(lane.get("families"), f"lane {lid}: families") and any(not ID.fullmatch(f) for f in lane["families"]):
                bad.append(f"lane {lid}: families must be short ids in small letters (found {lane['families']!r})")
        if len(set(map(str, ids))) != len(ids):
            bad.append(f"every lane needs its own id (found {ids!r})")
    number(p.get("fit_floor"), "fit_floor", 0, 10)
    number(p.get("your_call_floor"), "your_call_floor", 0, 10)
    if not bad and p["your_call_floor"] > p["fit_floor"]:
        bad.append(f"your_call_floor ({p['your_call_floor']}) must not be above fit_floor ({p['fit_floor']})")
    number(p.get("cv_max_pages"), "cv_max_pages", 1, 10, whole=True)
    langs = p.get("languages")
    if not isinstance(langs, list) or any(not isinstance(x, dict) or not str(x.get("name", "")).strip() for x in langs):
        bad.append("languages must be a list like [{\"name\": \"English\", \"level\": \"C1\"}]")
    else:
        for x in langs:
            if str(x.get("level", "")).lower() not in LEVELS:
                bad.append(f"language {x['name']}: level must be A1, A2, B1, B2, C1, C2 or native (found {x.get('level')!r})")
    li = p["linkedin"]
    if li.get("mode") not in LINKEDIN_MODES:
        bad.append(f"linkedin.mode must be off, draft or live (found {li.get('mode')!r})")
    for key in ("per_run", "per_day", "per_week", "openers_per_day"):
        number(li.get(key), f"linkedin.{key}", 0, 200, whole=True)
    number(li.get("withdraw_after_days"), "linkedin.withdraw_after_days", 1, 365, whole=True)
    number(li.get("people_per_posting"), "linkedin.people_per_posting", 1, 5, whole=True)
    window = li.get("window")
    if not isinstance(window, list) or len(window) != 2 or any(not CLOCK.fullmatch(str(w)) for w in window) or window[0] >= window[1]:
        bad.append(f"linkedin.window must be two times like [\"07:00\", \"18:00\"] (found {window!r})")
    s = p["schedule"]
    if not isinstance(s.get("enabled"), bool) or not isinstance(s.get("weekdays_only"), bool):
        bad.append("schedule.enabled and schedule.weekdays_only must be true or false")
    if not isinstance(s.get("times"), list) or any(not CLOCK.fullmatch(str(t)) for t in s["times"]):
        bad.append(f"schedule.times must be a list of times like [\"07:30\"] (found {s.get('times')!r})")
    for key in ("skills", "experience", "education"):
        text_list(p["cv_headings"].get(key), f"cv_headings.{key}")
    return bad


def raw() -> dict:
    """The profile with the defaults filled in, not checked. Keys that start with an underscore are notes."""
    data = safe_json.load(PROFILE, {})
    if not isinstance(data, dict):
        raise SettingsError(f"{rel(PROFILE)} must hold one object {{...}}")
    return _merge(DEFAULTS, {k: v for k, v in data.items() if not str(k).startswith("_")})


def load() -> dict:
    """The profile with the defaults filled in, checked. Read again only when the file changed."""
    try:
        st = PROFILE.stat()
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if _cache["value"] is None or _cache["key"] != key:
        p = raw()
        bad = problems(p)
        if bad:
            raise SettingsError(f"{rel(PROFILE)} needs a correction: " + "; ".join(bad))
        _cache.update(key=key, value=p)
    return _cache["value"]


# --- lanes, families, regions, limits ---------------------------------------------------------

def lanes() -> list:
    return load()["lanes"]


def lane_ids() -> list:
    return [lane["id"] for lane in lanes()]


def families() -> list:
    """Every role family of every lane, in order, and "other" for the rest."""
    out = []
    for lane in lanes():
        out += [f for f in lane["families"] if f not in out]
    return out + ([] if "other" in out else ["other"])


def lane_of_family(family):
    return next((lane["id"] for lane in lanes() if family in lane["families"]), None)


def regions() -> list:
    """The region ids in processing order; "home" is always first (Rule 169)."""
    return load()["regions"]


def region_rank(region) -> int:
    ids = regions()
    return ids.index(region) if region in ids else len(ids)


def home() -> dict:
    return load()["home"]


def fit_floor() -> float:
    return float(load()["fit_floor"])


def your_call_floor() -> float:
    return float(load()["your_call_floor"])


def cv_max_pages() -> int:
    return load()["cv_max_pages"]


def languages() -> list:
    return load()["languages"]


def file_name() -> str:
    """The person's name as it stands in PDF file names, or "" before setup."""
    return load()["candidate"]["file_name"]


def cv_headings() -> dict:
    """The names of the CV's sections: the person's own (cv_headings), the English ones and the usual ones of other languages."""
    own, english = load()["cv_headings"], DEFAULTS["cv_headings"]
    return {k: list(dict.fromkeys(own[k] + english[k] + OTHER_LANGUAGES[k])) for k in english}


def standing_answers() -> dict:
    """The answers of every table in config.md that has an Answer column, or two columns: {label in small letters: answer}.
    An answer with <...> in it is not decided yet, so it does not count."""
    out = {}
    if not CONFIG.exists():
        return out
    column = None
    for line in read_text(CONFIG).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else []
        if len(cells) < 2:
            column = None
        elif column is None:   # the header row of a table
            column = next((i for i, c in enumerate(cells) if i and "answer" in c.lower()), 1 if len(cells) == 2 else 0)
        elif column and column < len(cells) and not set("".join(cells)) <= set("-: "):
            answer = re.sub(r"^[*_`]+|[*_`]+$", "", cells[column]).strip()
            if answer and not re.search(r"<[^<>@]*>", answer) and not re.fullmatch(r"\{[^}]*\}|\[[^\]]*\]|-|\?|TODO|TBD", answer):
                out[re.sub(r"[*_`]", "", cells[0]).strip().lower()] = answer
    return out


def standing(pattern: str) -> str:
    """The first standing answer whose label matches the pattern, else ""."""
    return next((a for label, a in standing_answers().items() if re.search(pattern, label, re.I)), "")


def person() -> dict:
    """Name, email address and phone number as the standing answers of config.md give them; the name falls back to file_name."""
    first, last = standing(r"^(?:first|given|fore)[ -]?names?\b"), standing(r"^(?:last|sur|family)[ -]?names?\b")
    name = standing(r"^(?:full name|name)\b") or f"{first} {last}".strip()
    mail = re.search(r"[^\s<>()\[\]]+@[^\s<>()\[\]]+\.\w+", standing(r"\be-?mail\b"))
    return {"name": name or file_name().replace("-", " "), "first": first, "last": last,
            "email": mail.group(0) if mail else "", "phone": standing(r"\b(?:phone|mobile|telephone)\b")}


def linkedin() -> dict:
    return load()["linkedin"]


def linkedin_mode() -> str:
    return linkedin()["mode"]


# --- time -------------------------------------------------------------------------------------

def tz():
    """The person's time zone; the computer's own when it is not set or Windows does not know the name."""
    name = str(raw().get("home", {}).get("timezone") or "")
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception:  # noqa: BLE001  no zone data on this computer (Windows without the tzdata package), or a wrong name
            pass
    return datetime.now().astimezone().tzinfo


def now_local() -> datetime:
    return datetime.now(tz())


def today() -> str:
    return now_local().date().isoformat()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_time(value):
    """A stored timestamp as an aware datetime, or None."""
    try:
        dt = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def local_day(value) -> str:
    """The person's own calendar day of a stored time, so a run after midnight counts for the right day."""
    s = str(value or "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    dt = parse_time(s)
    return dt.astimezone(tz()).date().isoformat() if dt else s[:10]


def valid_day(value) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
        return False
    try:
        date.fromisoformat(str(value))
        return True
    except ValueError:
        return False


# --- the running run, and the mailbox -----------------------------------------------------------

def active_run():
    """The run that state/run.json names, or None when none is active (ended, or older than six hours)."""
    try:
        r = safe_json.load(RUN, {})
    except PipelineError:
        return None
    if not isinstance(r, dict) or r.get("ended_at") or not r.get("started_at"):
        return None
    end = parse_time(r.get("expires_at"))
    if end is None:
        start = parse_time(r.get("started_at"))
        end = start + timedelta(hours=RUN_HOURS) if start else None
    return r if end and datetime.now(timezone.utc) < end else None


def scheduled_run() -> bool:
    """True inside a scheduled run: nobody is there to approve anything, so nothing can be approved (Rule 155)."""
    if os.environ.get("WAYSEEKER_SCHEDULED") == "1":
        return True
    r = active_run()
    return bool(r and r.get("kind") == "scheduled")


def mail_connected() -> bool:
    """False when setup noted "mail": "none": then only the person can say that a receipt arrived."""
    try:
        s = safe_json.load(SETUP, {})
    except PipelineError:
        return True
    return not (isinstance(s, dict) and str(s.get("mail", "")).strip().lower() in ("none", "no", "off"))


def main(argv) -> int:
    if argv:
        print(__doc__)
        return 0 if argv[0] in ("-h", "--help") else 2
    if not PROFILE.exists():
        print(f"{rel(PROFILE)} does not exist yet: the defaults count until setup writes it (say: continue the setup)")
        return 0
    p = raw()
    bad = problems(p)
    if bad:
        print(f"{rel(PROFILE)} needs a correction:")
        for b in bad:
            print(f"  - {b}")
        return 1
    zone = p["home"]["timezone"]
    known = getattr(tz(), "key", None) == zone
    print(json.dumps({"home": p["home"], "regions": p["regions"], "lanes": {lane["id"]: lane["families"] for lane in p["lanes"]},
                      "fit_floor": p["fit_floor"], "your_call_floor": p["your_call_floor"], "cv_max_pages": p["cv_max_pages"],
                      "linkedin": p["linkedin"]["mode"], "local_time": now_local().strftime("%Y-%m-%d %H:%M")},
                     ensure_ascii=False, indent=1))
    if zone and not known:
        print(f"note: this computer does not know the time zone {zone}, so its own clock counts "
              "(on Windows the package tzdata adds the zones: python -m pip install tzdata)")
    print("profile: ok")
    return 0


if __name__ == "__main__":
    run(main)
