#!/usr/bin/env python3
"""The answers for the employer's form, held against the standing answers and the master CV (Rules 50, 159).

    python scripts/validation/validate_form_answers.py cvs/<company>/<role>

It reads form-answers.md of the pack: the table "| Field | Required | Answer |", the blocks "### Q1. <question>" with
"**Answer:** <text>", and lines such as "- <question>? **<answer>**". The person's answers come from the tables of
search-and-apply/config.md, languages from profile.json, facts from master-cv/master-cv-v1.md. The result goes into
state/application-reviews/<company>__<role>.json; application_gate.py approves nothing without a pass for this version.

FAIL: a question that is still open, or a required one without an answer; another name, email address or phone number than
in config.md; a language level above the one in profile.json; a right to work, a sponsorship or a talent pool answered
against config.md, or without an answer there; more years than config.md or the dates of the master CV give; a term of the
never-claim list that is not answered with No; a free text with a confession, a banned phrase, an unknown number or more
characters than the form takes; a password, an identity number or a bank number written into the file.
WARNING: a salary outside the band, a smaller answer than the person could give, and what the script cannot compare.
Exit 0: pass. Exit 1: fail. Exit 2: usage, or the file is missing.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(1, str(Path(__file__).resolve().parent))
import facts  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402
from validate_application import BANNED, CONFESSIONS, Findings, shared_runs, unproven  # noqa: E402

FREE_TEXT = 20   # an answer with more words than this is a text, not a value

YES = re.compile(r"[\W_]*(?:yes|y|true|i do|i am|i have|i can|kyllä|joo|ja|oui|sí|si|sim|tak|igen|ano|áno|da|jah|jā|taip|да|так|evet|ναι|نعم|是|はい|네)(?!\w)", re.I)
NO = re.compile(r"[\W_]*(?:no|n|none|not|never|false|ei|en (?:ole|osaa|puhu|halua|tarvitse)|eivät|nej|nein|kein\w*|non|não|nao|nie|nee|geen|nem|ne|нет|ні|hayır|όχι|لا|否|いいえ|아니요)(?!\w)", re.I)
OPEN = re.compile(r"[\W_]*(?:open(?: question)?|to be (?:decided|asked|confirmed|filled)\b.*|not (?:yet )?(?:decided|answered)\b.*|ask (?:me|the person|them)\b.*|waiting for\b.*)[\W_]*", re.I)
EMPTY = re.compile(r"[\W_]*(?:leave (?:it )?(?:empty|blank)|empty|blank|n/?a|not applicable|skip)?[\W_]*", re.I)
BY_HAND = re.compile(r"\b(?:person|themselves|myself|yourself|by hand)\b", re.I)
SMALL = set("a an and any are at by do for from have how i in is it long many much of on or our the this to we what when which with work year years you your experience "
            "professional previous relevant total number please".split())


def says(answer: str):
    """True for a yes, False for a no, None when the answer is neither."""
    return False if NO.match(answer) else True if YES.match(answer) else None


# --- reading the file ----------------------------------------------------------------------------------

def pairs(md: str) -> list:
    """[(question, answer, required)] in the order of the file."""
    out, header, block, fence = [], None, None, False

    def clean(text):
        return re.sub(r"\s+", " ", re.sub(r"\*\*|__|`", "", text)).strip()

    def close():
        nonlocal block
        if block:
            answer = "\n".join(block["answer"] if block["seen"] else block["question"][1:]).strip()
            question = " ".join(block["question"] if block["seen"] else block["question"][:1])
            out.append((clean(question), re.sub(r"\*\*|`", "", answer).strip(), bool(re.search(r"\brequired\b|\*\s*$", block["question"][0], re.I))))
        block = None

    for line in md.splitlines():
        s = line.strip()
        if s.startswith("```"):
            fence = not fence
            if fence and block:
                block["seen"] = True   # a fenced text is the answer
            continue
        if not fence and re.match(r"#{1,6}\s", s):
            close()
            header = None
            if re.match(r"#{2,6}\s*(?:Q\s*\d*\b|\d+\s*[.)])", s):
                block = {"question": [re.sub(r"^#+\s*(?:Q\s*\d*|\d+)?\s*[.):]?\s*", "", s)], "answer": [], "seen": False}
            continue
        if not fence and s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if header is None:
                header = [c.lower() for c in cells]
            elif len(cells) > 1 and not set("".join(cells)) <= set("-: "):
                at = next((i for i, h in enumerate(header) if i and re.search(r"\banswer\b|\bvalue\b", h)), len(cells) - 1)
                needed = next((i for i, h in enumerate(header) if re.search(r"\brequired\b|\bmandatory\b", h)), None)
                required = cells[0].endswith("*") or needed is not None and needed < len(cells) and says(cells[needed]) is True
                out.append((clean(cells[0]).rstrip("* "), clean(cells[min(at, len(cells) - 1)]), bool(required)))
            continue
        header = None
        if block:
            m = re.match(r"\**\s*Answer\s*:?\s*\**\s*:?\s*(.*)$", s, re.I)
            if m and not block["seen"]:
                block["seen"] = True
                block["answer"].append(m.group(1))
            elif not s.startswith(">"):   # a quoted line is a note for the person
                block["answer" if block["seen"] else "question"].append(line)
            continue
        m = re.match(r"[-*]\s+(.*\?)\s+\*\*(.+?)\*\*\s*$", s) or re.match(r"[-*]\s+\*\*(.+?\?)\*\*\s*(\S.*)$", s)
        if m:
            out.append((clean(m.group(1)), clean(m.group(2)), False))
    close()
    return out


UNIT = r"(characters?|chars?|signs|merkkiä|zeichen|tecken|caracteres|caractères|znak\w*|words?|sanaa|wörter|ord|palavras|palabras|mots|słów)\b"


def limit(question: str):
    """(number, "characters" or "words") when the question names the most it takes."""
    m = re.search(r"(?<!\d)(\d[\d .,]*)\s*" + UNIT, question, re.I)
    if not m or re.search(r"(?:min\w*\.?|at least|vähintään|mindestens|au moins|al menos|pelo menos|co najmniej)\s*$", question[:m.start()], re.I):
        return None
    n = re.sub(r"\D", "", m.group(1))
    return int(n), "words" if re.match(r"word|sana|wört|ord|pala|mots|słów", m.group(2), re.I) else "characters"


# --- languages -------------------------------------------------------------------------------------------

LANGUAGES = {
    "english": r"englanti|englannin|engelska|englisch\w*|inglês|ingl[eé]s|anglais|angielsk\w*|engels|inglese",
    "finnish": r"suomi|suomen|suomea|finska|finnisch\w*|finlandês|finland[eé]s|finnois|fińsk\w*",
    "swedish": r"ruotsi|ruotsin|ruotsia|svenska|schwedisch\w*|sueco|suédois|szwedzk\w*",
    "german": r"saksa|saksan|saksaa|tyska|deutsch\w*|alemão|alem[aá]n|allemand|niemieck\w*|duits|tedesco",
    "french": r"ranska|ranskan|ranskaa|franska|französisch\w*|francês|franc[eé]s|français|francusk\w*|frans|francese",
    "spanish": r"espanja|espanjan|espanjaa|spanska|spanisch\w*|espanhol|español|espagnol|hiszpańsk\w*|spaans|spagnolo",
    "portuguese": r"portugali|portugalin|portugisiska|portugiesisch\w*|portugu[eê]s|portugais|portugalsk\w*",
    "italian": r"italia|italian|italienska|italienisch\w*|italiano|italien|włosk\w*",
    "dutch": r"hollanti|hollannin|nederländska|niederländisch\w*|holand[eê]s|néerlandais|niderlandzk\w*|nederlands",
    "polish": r"puola|puolan|polska|polnisch\w*|polaco|polonais|polsk\w*",
    "norwegian": r"norja|norjan|norska|norwegisch\w*|norsk", "danish": r"tanska|tanskan|dansk\w*|dänisch\w*",
    "estonian": r"viro|viron|eesti|estniska|estnisch\w*", "russian": r"venäjä|venäjän|ryska|russisch\w*|russo|ruso|russe|rosyjsk\w*|русск\w*",
    "ukrainian": r"ukraina|ukrainan|ukrainisch\w*|українськ\w*", "romanian": r"rumänisch\w*|română|romeno|rumano|roumain", "hungarian": r"unkari|ungarisch\w*|magyar",
    "czech": r"tšekki|tschechisch\w*|čeština|česk\w*", "greek": r"kreikka|griechisch\w*|ελληνικ\w*", "turkish": r"turkki|türkisch\w*|türkçe",
    "arabic": r"arabia|arabisch\w*|العربية", "hindi": "", "urdu": "", "bengali": "bangla", "punjabi": "", "persian": "farsi", "vietnamese": "", "thai": "",
    "tagalog": "filipino", "somali": "", "chinese": "mandarin|cantonese|中文|kiina", "japanese": "日本語|japani", "korean": "한국어|korea", "latvian": "",
    "lithuanian": "", "slovak": "", "bulgarian": "", "serbian": "", "croatian": "",
}
# "Finnish employment law" is not a question about the language
NOT_THE_LANGUAGE = r"(?!\s+(?:law|labou?r|employment|tax|market|legislat|regulat|custom|bank|citizen|national|address|phone|social|account|gaap|standard|compan|authorit|kitchen|cuisine|food))"
LEVEL = {"a1": 1, "a2": 2, "b1": 3, "b2": 4, "c1": 5, "c2": 6, "native": 7}
LEVEL_WORDS = (
    (7, r"native(?! speakers)|mother tongue|first language|bilingual|äidinkieli|modersmål|muttersprach\w*|l[íi]ngua materna|lengua materna|langue maternelle|ojczyst\w*|madrelingua"),
    (5, r"fluent\w*|advanced|excellent|full professional|proficient|sujuv\w*|erinomai\w*|flytande|fließend\w*|verhandlungssicher|courante?|biegł\w*|perfect\w*"),
    (4, r"upper[- ]intermediate|professional(?: working)?|working (?:language|level|proficiency)|business|very good|kiitettävä|sehr gut"),
    (3, r"intermediate|conversational|good|hyvä|gute?|god|bom|buen[oa]|satisfactory|tyydyttävä|średni\w*"),
    (1, r"basic\w*|elementary|beginner|limited|some|alkeet|perus\w*|grund\w*|básic\w*|débutant|podstaw\w*"),
)
ASKS_LEVEL = re.compile(r"level|fluen|proficien|skill|speak|spoken|know|command|native|mother tongue|\bread\b|writ|how (?:well|good)|language|\b[abc][12]\b|taito|taso|osaa|puhu|sujuv|kiel|"
                        r"kenntnis|niveau|spr[ei]ch|sprach|nível|fala|idioma|hablas?|nivel|parl|langue|poziom|znajomo|język|språk|1\s*(?:-|–|to)\s*5", re.I)


def languages_in(text: str) -> list:
    """[(language in English, start, end)] for every language a text names."""
    names = dict(LANGUAGES)
    names.update({tt.fold(x["name"]): names.get(tt.fold(x["name"]), "") for x in settings.languages()})
    out = []
    for name, others in names.items():
        m = re.search(rf"(?<!\w)(?:{re.escape(name)}{'|' + others if others else ''})(?!\w){NOT_THE_LANGUAGE}", text, re.I)
        if m:
            out.append((name, m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def level_in(text: str):
    """The highest language level a text claims, 0 for none at all, or None."""
    found = [LEVEL[c.lower()] for c in re.findall(r"(?<!\w)([ABCabc][12])(?!\w)", text)]
    if not found:
        found = [rank for rank, pattern in LEVEL_WORDS if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", text, re.I)][:1]
    return max(found) if found else 0 if says(text) is False else None


def check_language(question: str, answer: str, out: Findings) -> bool:
    """Rules 50, 152.7: never a level above the one the person has. True when this was a question about languages."""
    asked, own = languages_in(question), {tt.fold(x["name"]): str(x["level"]).lower() for x in settings.languages()}
    if not (ASKS_LEVEL.search(question) or asked and len(question.split()) < 4):
        return False
    named, codes = languages_in(answer), re.findall(r"(?<!\w)([ABCabc][12])(?!\w)", answer)
    has, claims, short = {name: LEVEL.get(level, 0) for name, level in own.items()}, [], question[:70]
    if named and not (len(asked) == 1 and [n for n, _, _ in named] == [asked[0][0]]):   # "English C1, Finnish B2", or "Which languages do you speak?"
        for i, (name, start, _) in enumerate(named):
            claims.append((name, level_in(answer[start:named[i + 1][1] if i + 1 < len(named) else len(answer)]) or (0 if name in own else 1)))
    elif not asked:
        return False
    elif len(asked) > 1 and len(codes) == len(asked):   # "Finnish and English?" "B2 and C1"
        claims = [(name, LEVEL[code.lower()]) for (name, _, _), code in zip(asked, codes)]
    else:
        said, level, wanted = says(answer), level_in(answer), level_in(question)
        for name, _, _ in asked:
            if said is True and level is None:
                claims.append((name, wanted or 3))
            elif level is None:
                out.warn(f"'{short}': '{answer[:40]}' names no level; profile.json says {name.title()} {own[name].upper() if name in own else 'nothing'}")
            else:
                claims.append((name, level))
                if has.get(name, 0) > level + 1 and not (level == 0 and wanted and has[name] < wanted):
                    out.warn(f"'{short}' is answered with less than the person has ({name.title()} {own[name].upper()})")
    for name, claimed in claims:
        if claimed > has.get(name, 0):
            code = next(k for k, v in LEVEL.items() if v == claimed)
            out.fail(f"'{short}': '{answer[:50]}' claims {name.title()} at about {code.upper()}, profile.json says "
                     f"{own[name].upper() if name in own else 'nothing about this language'} (Rules 50, 152.7)")
    return True


# --- what config.md decides ---------------------------------------------------------------------------------

SPONSOR = re.compile(r"sponsor|(?:need|require|tarvits|benötig|brauch|necesit|necessit|precisa|besoin|potrzebuj)\w*[^?]*(?:visa|work permit|permit|työlu|arbeitserlaubnis|permis|autoriza|pozwoleni)", re.I)
PERMIT = re.compile(r"right to work|work (?:permit|authori[sz]ation|visa|rights?)|authori[sz]ed to work|eligib\w+ to work|(?:legally|allowed|permitted|entitled)\b[^?]*\bwork|työlu[pv]a|"
                    r"työnteko-?oikeu|oikeu\w+ työskennellä|oleskelulu|arbetstillstånd|arbeitserlaubnis|aufenthaltstitel|autoriza[çc][ãa]o de (?:trabalho|residência)|permiso de trabajo|"
                    r"permis de travail|pozwoleni\w+ na prac|permesso di lavoro|werkvergunning", re.I)
NO_NEED = re.compile(r"not (?:needed|required|necessary)|no need|do not need|don't need|citizen", re.I)
POOL = re.compile(r"talent (?:pool|community|network|bank)|newsletter|job alert|marketing|uutiskirje|rekrytointipoo|talentpool", re.I)
OTHER_JOBS = re.compile(r"\b(?:other|future|similar|weitere|andere|outras|otras|autres|muihin|andra|inne)\b[^?]{0,30}\b(?:jobs?|positions?|vacanc\w+|openings?|roles?|opportunit\w+|stellen|vagas|ofertas|offres|tehtäv\w+|tjänster|ofert\w*)\b", re.I)
KEEP = re.compile(r"\bkeep|\bstor|\bsav|\bcontact|\bconsider|\bjoin|\breceiv|\bsubscrib|\binform|\bnotif|\bdata\b|\bdaten\b|\bdados\b|\bdatos\b|\bdonnées\b|\btieto\w*|\bdane\b", re.I)
CITIZEN = re.compile(r"citizen|nationalit|kansalaisu|medborgar|staatsangehör|nacionalidad|nationalité|nacionalidade|cidadania|obywatel|cittadinanza", re.I)
DRIVE = re.compile(r"driv\w+ licen[cs]e|driver'?s licen[cs]e|ajokort|körkort|führerschein|carta de condução|carn[eé]t? de conducir|permis de conduire|prawo jazdy|patente di guida|rijbewijs", re.I)
SALARY = re.compile(r"salary|compensation|remunerat|wage|expected pay|pay expect|palkka|löneanspråk|\blön\b|gehalt|salár|salario|sueldo|salaire|prétention|wynagrodz|stipendio|salaris", re.I)
YEARS = re.compile(r"\byears?\b|how long|\bvuo(?:tta|sia|si|den)\w*|\bjahre\b|wie lange|\baños\b|\banos\b|\bannées\b|\bans\b|\blata?\b|\bår\b|\banni\b|\bjaar\b|\bjaren\b", re.I)
AGE = re.compile(r"\bold\b|\bage\b|\bborn\b|birth|graduat|what year|which year|year of|täyttänyt|alt sind|notice|contract", re.I)
TOTAL = re.compile(r"\btotal\b|overall|altogether|work experience|working life|professional experience|yhteensä|työkokemu|insgesamt|berufserfahrung|profissional|profesional|professionnelle|łącznie", re.I)
SECRET = re.compile(r"social security|personal (?:identity|identification) (?:code|number)|national (?:id|identity|insurance)|identity (?:card |document )?(?:number|no)|\bid (?:card )?number|"
                    r"passport (?:number|no)|tax(?:payer)? (?:id|number|identification)|henkilötunnu|\bhetu\b|personnummer|sozialversicherungs|steuer-?(?:id|nummer)|\bssn\b|\bnif\b|\bcpf\b|"
                    r"\bpesel\b|sécurité sociale|codice fiscale|\bburgerservice|\biban\b|bank account|account number|tilinumero|(?:credit |debit )?card number", re.I)
PASSWORD = re.compile(r"password|passcode|salasana|lösenord|passwort|kennwort|senha|contraseña|mot de passe|hasło|wachtwoord|one[- ]time|verification code|security code|\bpin\b", re.I)


def place_of(question: str, m: dict) -> str:
    """Which country a question about work permits means: "home", "eu", "usa", another name of config.md, or the region of the pack."""
    code, country = settings.home()["code"].lower(), settings.home()["country"]
    names = {"us": r"\bUSA?\b|\bU\.S\.|United States", "gb": r"\bUK\b|United Kingdom|Britain|England"}
    if country and re.search(rf"(?<!\w){re.escape(country)}", question, re.I) or code in names and re.search(names[code], question):
        return "home"
    if re.search(names["us"], question):
        return "usa"
    for label in settings.standing_answers():
        other = re.match(r"right to work in (?:the )?(.+)$", label)
        if other and other.group(1) not in ("home country", "other eu countries", "usa") and tt.fold(other.group(1)) in tt.fold(question):
            return other.group(1)
    if re.search(r"\bEU\b|\bEEA\b|\bE\.U\.|European (?:Union|Economic)|Schengen", question, re.I):
        return "eu"
    return {"home": "home", "us": "usa", "eu": "eu"}.get(m["region"], "home" if not m["region"] else "")


def right_to_work(place: str) -> str:
    """The standing answer about the right to work in this place."""
    label = {"home": r"right to work.*home|^(?:right to work|work (?:permit|authori[sz]ation))$", "eu": r"right to work.*\b(?:eu|europe\w*)\b", "usa": r"right to work.*\b(?:usa?|united states)\b"}
    return settings.standing(label.get(place, rf"right to work in (?:the )?{re.escape(place)}$")) if place else ""


def check_permit(question: str, answer: str, m: dict, out: Findings) -> bool:
    asks_sponsor = bool(SPONSOR.search(question))
    if not asks_sponsor and not PERMIT.search(question):
        return False
    place = place_of(question, m)
    own, where = right_to_work(place), {"home": "the home country", "eu": "other EU countries", "usa": "the USA", "": "this country"}.get(place, place)
    expected, said = says(own) if own else None, says(answer)
    if asks_sponsor:
        direct = settings.standing(r"sponsor") if place == "home" else ""
        own, expected = (direct, says(direct)) if direct else (own, None if expected is None else not expected)
    elif NO_NEED.search(answer):
        said = True   # "a permit is not needed, I am a citizen"
    if expected is None:
        out.fail(f"'{question[:80]}': config.md has no clear answer about {'sponsorship' if asks_sponsor else 'the right to work'} in {where}. Never guess it (Rule 50): ask the person and write the answer there")
    elif said is None:
        out.warn(f"'{question[:80]}': '{answer[:40]}' is neither yes nor no; config.md says: {own}")
    elif said != expected:
        out.fail(f"'{question[:80]}' is answered '{answer[:40]}', but config.md says for {where}: {own} (Rule 159)")
    return True


def span(text: str):
    """(least, most) years that an answer or an option of a form means, or None."""
    a = re.sub(r"(\d),(\d)", r"\1.\2", text)
    unit = 12 if re.search(r"\b(?:months?|kuukau\w*|monate?|meses|mois|miesi\w+)\b", a, re.I) and not re.search(r"\byears?|vuotta|jahre", a, re.I) else 1
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|to|bis|a|à|do|till)\s*(\d+(?:\.\d+)?)", a)
    if m:
        return float(m.group(1)) / unit, float(m.group(2)) / unit
    m = re.search(r"\d+(?:\.\d+)?|\b(?:" + "|".join(facts.NUMBER_WORDS) + r")\b", a, re.I)
    if not m:
        return None
    n = float(facts.NUMBER_WORDS.get(m.group(0).lower(), m.group(0))) / unit
    if re.search(r"less than|under|below|<|\balle\b|weniger|menos de|moins de|mindre|poniżej", a, re.I):
        return 0.0, n
    if re.search(r"more than|over|at least|minimum|\d\s*\+|>|\byli\b|vähintään|mehr als|mindestens|über|mais de|más de|plus de|mer än|ponad", a, re.I):
        return n, 99.0
    return n, n


def years_row(question: str) -> tuple:
    """(row of config.md, years) for the skill or the total a question asks about; ("", None) when there is no such row."""
    ws, rows = set(facts.words(question)), {k: v for k, v in settings.standing_answers().items() if re.match(r"years?\b", k)}
    for row, value in rows.items():
        topic = [w for w in facts.words(re.sub(r"^years?\b[^:]*:|^years?\b(?: of| in| with)?", "", row)) if w not in SMALL]
        if topic and all(w in ws for w in topic):
            return row, packs.number(value)
    if TOTAL.search(question):
        for row, value in rows.items():
            if re.search(r"\btotal\b|work experience|overall|all work", row):
                return row, packs.number(value)
    return "", None


def check_years(question: str, answer: str, master, out: Findings) -> bool:
    """Rules 50, 107: years come from config.md, or from the dates of the master CV."""
    if not YEARS.search(question) or AGE.search(question):
        return False
    said, claimed, asked = says(answer), span(answer), span(question)
    if claimed is None and asked and said is not None:   # "Do you have at least three years of ...?" "Yes"
        claimed = (asked[0], 99.0) if said else (0.0, asked[0])
    if claimed is None:
        return False
    row, own = years_row(question)
    if own is not None:
        if claimed[0] > own:
            out.fail(f"'{question[:70]}' is answered '{answer[:30]}', but config.md says '{row}': {own:g} (Rule 159)")
        elif claimed[1] < own:
            out.warn(f"'{question[:70]}' is answered '{answer[:30]}', config.md gives more ('{row}': {own:g})")
    elif master.years_problem(claimed[0])[1]:
        wrong, why = master.years_problem(claimed[0])
        out.add(wrong, f"'{question[:70]}' is answered '{answer[:30]}': {why}")
    elif claimed[0] > 0:
        out.warn(f"'{question[:70]}' is answered '{answer[:30]}': config.md has no row 'Years: <this>'. Count it from the dates of the master CV, and add the row when the person agrees")
    return True


def check_salary(question: str, answer: str, out: Findings) -> bool:
    if not SALARY.search(question):
        return False
    row = settings.standing(r"^salary band")

    def amounts(text):
        return [float(n) for n in facts.numbers(re.sub(r"(\d)\s?[kK]\b", r"\g<1>000", text)) if float(n) >= 5]
    values, band = amounts(answer), sorted(amounts(row))
    if values and len(band) < 2:
        out.warn(f"'{question[:60]}': a number is given, but config.md has no 'Salary band'; the person decides whether it is right")
    yearly = bool(re.search(r"year|annual|vuosi|vuode|jahr|anual|annuel|rocz", row, re.I))
    factors = (1, 1 / 12, 1 / 12.5, 1 / 13, 1 / 14) if yearly else (1, 12, 12.5, 13, 14)
    for v in values if len(band) >= 2 else []:
        if not any(band[0] * k * 0.98 <= v <= band[-1] * k * 1.02 for k in factors):
            out.warn(f"'{question[:60]}': {v:g} lies outside the salary band of config.md ({row}); the person decides (Rule 159)")
    return True


def check_contact(question: str, answer: str, out: Findings) -> bool:
    """Rule 122: name, email address and phone number as in config.md."""
    q, person = tt.fold(question), settings.person()
    if re.search(r"\be ?mail\b|sahkoposti|\be post\b|correo", q) and "@" in answer:
        if not person["email"]:
            out.fail("config.md has no email address (Rule 122): ask the person and write it there")
        elif person["email"].lower() not in answer.lower():
            out.fail(f"'{question[:50]}' is {answer[:60]}, but config.md says {person['email']} (Rule 122)")
        return True
    if re.match(r"(?:mobile |cell |your )?(?:phone|mobile|cell|telephone|puhelin\w*|telefon\w*|handy\w*|telemovel|numer telefonu)\b", q) and len(re.findall(r"\d", answer)) > 5:
        ours, theirs = (re.sub(r"\D", "", x) for x in (person["phone"], answer))
        if ours and theirs[-7:] != ours[-7:]:
            out.fail(f"'{question[:50]}' is {answer[:30]}, but config.md says {person['phone']}")
        return True
    for pattern, key, label in ((r"(?:legal |your )?(?:first|given|fore) ?names?\b|etunim\w*|vorname|fornamn|nome proprio|prenom|imie$", "first", "First name"),
                                (r"(?:legal |your )?(?:last|sur|family) ?names?\b|sukunim\w*|nachname|efternamn|apelido|apellidos?|nom de famille|nazwisko$", "last", "Last name"),
                                (r"(?:your |full |legal )*names?$|(?:full|legal) name\b|nimi$|nome completo|nombre completo", "name", "Full name")):
        if re.match(pattern, q):
            own = person[key]
            a, b = set(tt.fold(answer).split()), set(tt.fold(own).split())
            if own and not (a and a <= b or b <= a):
                out.fail(f"'{question[:50]}' is {answer[:50]}, but config.md says {label}: {own}")
            return True
    return False


ASK_FIRST = {r"birth|geburtsdatum|syntymä|nascimento|nacimiento|naissance": r"birth",
             r"\bgender\b|\bsex\b|ethnic|\brace\b|religio|disabilit|trade union|union member|pronoun|sexual|veteran|sukupuol|geschlecht": r"gender"}


def check_standing(question: str, answer: str, out: Findings) -> None:
    """The other rows of config.md: a clear contradiction fails where a wrong answer binds the person, everything else is a warning."""
    said, short = says(answer), question[:70]
    if POOL.search(question) or OTHER_JOBS.search(question) and KEEP.search(question):
        own = settings.standing(r"talent pool|newsletter")
        if own and said is True and says(own) is False:
            out.fail(f"'{short}' is answered Yes, but config.md says {own} for talent pools, newsletters and other jobs (Rule 159)")
        return
    if CITIZEN.search(question):
        own = settings.standing(r"citizenship|nationality")
        if not own or re.search(r"\bask me\b|do not say", own, re.I):
            out.warn(f"'{short}': config.md {'says: ' + own if own else 'has no answer'}; only the person can have given this answer")
        elif said is not None:
            out.warn(f"'{short}' is answered '{answer[:20]}'; compare it with config.md: {own}")
        elif not set(tt.fold(answer).split()) & set(tt.fold(own).split()):
            out.fail(f"'{short}' is answered '{answer[:40]}', but config.md says {own} (Rule 159)")
        return
    if DRIVE.search(question):
        own = settings.standing(r"driving licen[cs]e")
        if own and said is not None and said == (says(own) is False):
            out.add(said, f"'{short}' is answered {'Yes' if said else 'No'}, but config.md says {own} (Rule 159)")
        return
    for pattern, row in ASK_FIRST.items():
        if re.search(pattern, question, re.I):
            own = settings.standing(row)
            if not re.search(r"prefer not|do not|don't|not say|no answer|rather not|en halua|keine angabe", answer, re.I) and tt.fold(own) != tt.fold(answer):
                out.warn(f"'{short}': config.md says: {own or 'nothing'}. Only the person decides to answer this")
            return
    key = tt.fold(re.sub(r"\([^)]*\)", "", question))
    for label, own in settings.standing_answers().items():
        if key and key == tt.fold(re.sub(r"\([^)]*\)", "", label)) and not label.startswith("how did you hear") \
                and tt.fold(own) not in tt.fold(answer) and tt.fold(answer) not in tt.fold(own):
            out.warn(f"'{short}' is answered '{answer[:40]}', config.md says: {own[:60]}")
            return
    for pattern, row in ((r"when can you (?:start|begin)|(?:earliest|possible) start|start date|available from|availab", r"\bstart\b"),
                         (r"notice period|irtisanomisaik|kündigungsfrist", r"notice")):
        if re.search(pattern, question, re.I):
            own = settings.standing(row)
            if own and not set(facts.words(answer)) & set(facts.words(own)):
                out.warn(f"'{short}' is answered '{answer[:40]}', config.md says: {own[:60]}")


# --- free text ---------------------------------------------------------------------------------------------------

class Known:
    """What a free text is held against."""

    def __init__(self, job_dir: Path, master):
        def text(path):
            return paths.read_text(path) if path.is_file() else ""
        self.master, self.posting = master, text(job_dir / "posting.md")
        self.company, self.role = packs.title(job_dir)
        self.numbers = master.numbers | facts.numbers(self.posting) | facts.numbers("\n".join(settings.standing_answers().values()))
        self.numbers |= facts.numbers(packs.company_notes(job_dir.parent.name, self.company))
        names = facts.phrase(f"{self.company} {self.role}")
        self.terms = [t for t in dict.fromkeys(t for _, t in packs.terms(text(job_dir / "ats-terms.txt"))) if not master.has(t) and not facts.contains(names, t)]


def check_text(question: str, answer: str, known: Known, english: bool, out: Findings) -> None:
    """Rules 1, 91, 152.6, 152.7, 155.1 for an answer that is a text."""
    q, flat, counted = question[:60], re.sub(r"\s+", " ", answer), set()
    if english:
        for pattern, why in ((CONFESSIONS, "says what is missing (Rule 152.7): tell what is there"), (BANNED, "is a banned phrase (Rule 152.6)")):
            m = pattern.search(flat)
            if m:
                out.fail(f"'{q}': '{flat[max(0, m.start() - 15):m.end() + 25]}' {why}")
        for n, words in facts.years_claims(flat):
            wrong, why = known.master.years_problem(n)
            if why:
                out.add(wrong, f"'{q}': '{words}': {why}")
            counted |= set() if wrong else {f"{n:g}"}
    if "—" in flat:
        out.fail(f"'{q}': a long dash in a sentence (Rule 2): use a comma, a colon or 'and'")
    unknown = sorted(facts.numbers(flat) - known.numbers - facts.numbers(question) - counted)
    if unknown:
        out.fail(f"'{q}': the number(s) {', '.join(unknown)} stand neither in the master CV nor in the advert (Rule 1)")
    claimed, _ = unproven(flat, known.terms, known.posting)
    if claimed:
        out.fail(f"'{q}': the text names {', '.join(claimed)}, which the master CV does not show (Rules 1, 91)")
    runs = shared_runs(facts.words(flat), facts.words(known.posting))
    if runs:
        out.warn(f"'{q}': words of the advert in a row (Rule 155), write them differently: " + " | ".join(f'"{r}"' for r in runs[:3]))


def check(job_dir: Path) -> tuple:
    """(findings, number of answers)."""
    out, m, master, never = Findings(), packs.meta(job_dir), facts.master_cv(), facts.never_claim()
    known, found = Known(job_dir, master), pairs(paths.read_text(job_dir / packs.ANSWERS))
    if not found:
        out.fail("no question with an answer was found: use the table | Field | Required | Answer |, and '### Q1. <question>' with '**Answer:** <text>' for free texts")
    for question, answer, required in found:
        q, short = question[:80], len(answer.split()) <= FREE_TEXT
        if PASSWORD.search(question) or SECRET.search(question) and len(re.findall(r"\d", answer)) >= 4:
            if says(answer) is None and not BY_HAND.search(answer) and not EMPTY.fullmatch(answer):
                out.fail(f"'{q}': passwords, codes, identity and bank numbers never stand in a file (Rules 68, 152.10). Delete the value and write: the person types it")
            continue
        if OPEN.fullmatch(answer) or re.search(r"<<[^<>]*>>|<[^<>@]{2,}>|\bTODO\b|\bTBD\b", answer) or answer == "?":
            out.fail(f"'{q}' is still open: ask the person, and write the answer here{' and into config.md' if short else ''} (Rule 50)")
            continue
        if EMPTY.fullmatch(answer):
            if required and not re.search(r"only (?:shown|after|if|when)|shown only|\bif (?:yes|no)\b", question, re.I):
                out.fail(f"'{q}' is required and has no answer (Rule 159)")
            continue
        most = limit(question)
        size = 0 if not most else len(answer) if most[1] == "characters" else len(answer.split())
        if most and size > most[0]:
            out.fail(f"'{q}': {size} {most[1]}, the form takes {most[0]}")
        for name in re.findall(r"(?<![\w/@.])\w[\w-]*\.(?:pdf|docx?|odt|rtf)\b", answer, re.I):
            if not (job_dir / name).is_file():
                out.fail(f"'{q}' names {name}, which is not in the pack")
        no = says(answer) is False
        terms = [t for t in never if facts.contains(facts.phrase(question), t)]
        if terms and not no:
            out.fail(f"'{q}': {', '.join(terms)} stands in knowledge/never-claim.txt, so the honest answer is No (Rules 98, 152.7)")
        said_no = re.split(r"(?<=[.!?])\s+", answer, maxsplit=1)[1:] if no else [answer]   # "No." needs no proof, what follows does
        hits = facts.claimed_terms(" ".join(said_no), never, (question,))
        if hits:
            out.fail(f"'{q}': the answer claims {', '.join(hits)}, which stands in knowledge/never-claim.txt (Rule 98)")
        if not short:
            check_text(question, answer, known, packs.english(m), out)
        elif not (check_contact(question, answer, out) or check_permit(question, answer, m, out) or check_salary(question, answer, out)
                  or check_years(question, answer, master, out) or check_language(question, answer, out)):
            check_standing(question, answer, out)
    return out, len(found)


def save_block(job_dir: Path, block: dict) -> str:
    """Write the block and drop an approval that was given for other answers. Returns a note for the reader."""
    path, note = packs.review_path(job_dir), ""
    with safe_json.locked(path):
        data = packs.load_review(job_dir)
        data.setdefault("validator", {})["form_answers"] = block
        approval = data.get("approval")
        if approval and (block["status"] != "pass" or (approval.get("sha256") or {}).get(packs.ANSWERS) != block["sha256"]):
            data.pop("approval")
            data["status"] = "reviewed" if packs.passed_review(data.get("reviewer") or {}) else "validated"
            note = "the approval is gone, the person approves the new answers"
        data.setdefault("status", "unchecked")   # validate_application.py has not seen the pack yet
        packs.save_review(job_dir, data)
    return note


def main(argv) -> int:
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    job_dir = packs.find(argv[0])
    file = job_dir / packs.ANSWERS
    if not file.is_file():
        raise paths.PipelineError(f"{paths.rel(file)} does not exist; write the questions of the form and the answers first (Rule 50)")
    digest = packs.sha(file)
    out, count = check(job_dir)
    block = {"status": "fail" if out.fails else "pass", "checked_at": settings.now_iso(), "sha256": digest, "pairs": count, "fails": out.fails, "warnings": out.warnings}
    note = save_block(job_dir, block)
    print(json.dumps({"status": block["status"], "pairs": count, "fails": out.fails, "warnings": out.warnings,
                      "review_file": paths.rel(packs.review_path(job_dir)), **({"note": note} if note else {})}, indent=2, ensure_ascii=False))
    return 0 if block["status"] == "pass" else 1


if __name__ == "__main__":
    paths.run(main)
