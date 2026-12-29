#!/usr/bin/env python3
"""The hard checks on one message, before the person reads it for approval (Rule 158).

    python scripts/validation/validate_outreach.py --kind linkedin --to "<First Last>" --company <company> --body-file <file>
    python scripts/validation/validate_outreach.py --kind email --to <address> --subject "<subject>" --company <company> --body-file <file>

    --followup    the one follow-up of Rule 111, or an answer in an open thread
    --warm        the company knows the person already: an interview, a rejection, an answer (Rule 84)
    --formal      an address the advert names for applications (Rules 33, 77)
    --note        the note that goes with a LinkedIn request (Rule 9); without it, linkedin means the opener after acceptance
    --body "<text>" works instead of --body-file; quotes get lost in some shells

The file holds the message alone, exactly as it will be sent; it stands in state/connections-drafts/. The result goes to
state/outreach-reviews/<company>__<kind>__<hash>.json. A text that was checked before and has not changed keeps its approval.
Exit 0: pass. Exit 1: fail, every reason is printed. Exit 2: usage, or a file is missing.

A FAIL has to be repaired: too short or too long (Rules 9, 36); a list, a long dash, a bar, a placeholder (Rules 2, 20, 41);
a banned phrase, a confession (Rule 152.6, 152.7); an employer, a skill or a number the person cannot prove (Rules 1, 91, 96, 98,
107); "I applied" without a submitted application (Rule 80); a general address (Rule 33); a CV nobody asked for (Rule 81);
somebody who was written to before (Rules 46, 111); a company with interviews, without --warm (Rule 84); a first message
without a question (Rule 109); a subject line against Rule 146. A WARNING is read and decided.
Word lists are English; a message in another language is checked for everything else.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import connections  # noqa: E402
import facts  # noqa: E402
import messages  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402
import text_tools as tt  # noqa: E402
import tracker  # noqa: E402
from validate_application import (AT, BANNED, CONFESSIONS, GENERAL_CONTACTS, NO_PLACE_OF_WORK, PLACEHOLDERS, Findings, in_master,  # noqa: E402
                                  unproven)

WORDS, WARM_MOST, NOTE_CHARS = (50, 90), 160, 290
SUBJECT_WORDS, SUBJECT_CHARS, SUBJECT_DAYS = (4, 7), 50, 60

GENERAL = set("""careers career jobs job recruitment recruiting recruiter recruiters hr people peopleops humanresources talent talents hiring apply
application applications info information contact contacts hello hallo hei hi office admin mail email post support help team teams welcome service press
cv resume staff staffing work vacancies vacancy
rekry rekrytointi ura tyopaikat avoimettyopaikat toimisto asiakaspalvelu bewerbung bewerbungen karriere personal personalabteilung kontakt emploi
recrutement carriere candidature candidatures rh empleo trabajo seleccion rrhh recursoshumanos lavoro risorseumane selezione candidati vagas emprego
recrutamento carreiras carreira talentos rekrytering karriar praca rekrutacja kadry kariera vacature vacatures werkenbij sollicitatie prace nabor""".split())
NOBODY = re.compile(r"^(?:no|do|not|ne)[-_.]?(?:t[-_.]?)?(?:reply|respond|pas[-_.]?repondre)|^mailer-daemon|^postmaster", re.I)

GREETING = re.compile(
    r"^\s*(?:hi|hello|hey|dear|good (?:morning|afternoon|evening)|hei|heippa|moi|terve|hyvä|arvoisa|hej|hejsan|bästa|kjære|kære|hallo|guten (?:tag|morgen)|"
    r"liebe[r]?|sehr geehrte[r]?|bonjour|cher|chère|madame|monsieur|olá|ola|oi|car[oa]|exm[oa]\.?|hola|estimad[oa]|buenos días|ciao|buongiorno|gentile|"
    r"cześć|dzień dobry|szanown[ya]|tere|sveiki|labas|ahoj|dobrý den|beste|geachte)\b[ ,]*([^,!.:;?\n]{0,60})[,!.:]?[ \t]*", re.I)
CLOSING = re.compile(
    r"(?:(?:with )?(?:best|kind|warm|many)(?:est)? (?:regards|wishes|thanks)|regards|best|thanks|many thanks|thank you|cheers|sincerely|yours(?: (?:sincerely|faithfully|truly))?|"
    r"ystävällisin terveisin|parhain terveisin|terveisin|yst\.? ?terv\.?|(?:mit )?(?:freundlichen|besten|herzlichen) grüßen|(?:viele|beste|liebe|herzliche) grüße|"
    r"(?:bien )?cordialement|bien à vous|(?:com os melhores |melhores |com )?cumprimentos|atenciosamente|(?:un |cordiales )?saludos?|(?:cordiali|distinti) saluti|"
    r"pozdrawiam|z poważaniem|(?:med )?vänliga? hälsning(?:ar)?|mvh|(?:med )?venlig hilsen|hilsen|(?:met )?vriendelijke groet(?:en)?|lugupidamisega)[ ,.!]*", re.I)
TEMPLATE = re.compile(r"\bI hope (?:this|you)\b[^.?!]{0,40}\b(?:finds? you|(?:are|is) (?:doing )?(?:well|fine|great))\b|\bhope you['’]re (?:doing )?(?:well|fine)\b"
                      r"|\bI (?:just |recently )?(?:came|stumbled) (?:across|upon|on) your\b|\bdear (?:sir|madam|hiring|recruit\w+|team|talent)\b"
                      r"|\bpick your brain\b|\btouch(?:ing)? base\b", re.I)
POLITE = re.compile(r"\b(?:happy|glad|great|nice|pleased|delighted) to (?:be )?connect(?:ed)?\b|\b(?:would|['’]d) (?:love|like) to connect\b|\bappreciate connecting\b"
                    r"|\blook(?:ing)? forward to connecting\b|\blet['’]?s connect\b", re.I)
PRAISE = re.compile(r"\b(?:impress(?:ed|ive)|admir(?:e|ed|able)|amazing|inspir(?:ed|ing)|awesome|incredible|(?:huge|big) fan)\b", re.I)
CV_SENT = re.compile(r"\b(?:attach(?:ed|ment|ing)?|enclosed)\b|\bmy (?:CV|r[eé]sum[eé]|curriculum(?: vitae)?|Lebenslauf)\b", re.I)
WANTS = re.compile(r"\b(?:jobs?|roles?|positions?|openings?|vacanc\w+|hir(?:e|es|ed|ing)|appl(?:y|ied|ication)|join|looking for|your team|opportunit\w+)\b", re.I)
WHO = re.compile(r"\bmy name is\b|\bI(?:['’]m| am) (?:an?|the|currently|now|[A-Z])|\bI (?:currently )?(?:work|run|lead|teach|build|manage|do)\b|\b[Aa]s an? \w+", re.I)
_BEFORE = r"(?<!\bsend )(?<!\bsending )(?<!\bsubmit )(?<!\bwrite )(?<!\bwriting )(?<!\bfinish )(?<!\bprepare )(?<!\bpreparing )"
APPLIED = re.compile(r"\bI(?:['’]ve| have)?(?: just| already| recently| also| now)*(?: applied (?:for|to (?:the|your|a|this|you)|through|via|on|at|with|today|yesterday|last|this)\b"
                     r"| applied(?=\s*[.,;!?])| (?:submitted|sent(?: in| you)?|handed in) (?:my|an|the|our) (?:[\w&'’/-]+ ){0,5}application\b)"
                     rf"|{_BEFORE}\bmy (?:[\w&'’/-]+ ){{0,6}}application\b", re.I)
# What a sentence says about the person starts with I or my; these beginnings only ask, read or wish.
NEUTRAL = re.compile(r"\bI(?:['’]ve| have|['’]d| would|['’]m| am)?(?: \w+ly| just| also| like| love)* (?:to )?(?:read|saw|see|seen|noticed|heard|hear|watched|found|find|understand|learned"
                     r"|learnt|learn|know|ask|interested in|curious|wonder(?:ing)?|(?:applied|apply|applying) (?:for|to))\b|\b(?:may|can|could|might|shall|should) I\b", re.I)
NAME = r"(?!I\b)[A-ZÀ-ÞĀ-Ž][\w&.'’-]*(?:\s+(?:&\s+)?(?!I\b)[A-ZÀ-ÞĀ-Ž][\w&.'’-]*)*"
WORKED_FOR = re.compile(rf"\b[Ww]ork(?:ed|ing|s)?\s+for\s+({NAME})")
JOB_WORDS = re.compile(r"\b(?:work(?:ed|ing|s)?|jobs?|roles?|positions?|employ\w*|years?|present|currently|now|today|joined|since|team|until)\b", re.I)
ENGLISH = {"the", "and", "my", "you", "your", "with", "of", "have", "is", "are", "to", "this", "that", "would", "from", "for", "am", "was", "how", "at"}
CALENDAR = {fold for fold in "monday tuesday wednesday thursday friday saturday sunday english finnish swedish german french spanish portuguese italian dutch polish "
            "linkedin zoom teams google meet cv phd msc bsc ba ma mba it i ok".split()} | set(facts.MONTHS)
READ = re.compile(r"\bI(?:['’]ve| have)?(?: just| also)? (?:read|saw|seen|heard|noticed|found|learned|learnt)\b", re.I)
# Words that stand in a message to anybody.
GENERIC = set(facts.words("about advert advertisement also application apply applied background call career chat company contact could culture experience find found forward "
                          "great growth happy have hear heard hello help here impressive innovative interest interested interesting into join know leading learn learned like "
                          "linkedin look looking love meet mission more much need next noticed offer open opening opportunity opportunities page person please position post "
                          "posted posting profile question read really role saw seen should skill some somebody soon speak success talk team thank thanks that their them there "
                          "these they think this time today value very want website week what when where which with work working would write year your"))


class Message:
    """One message with everything the checks compare it with."""

    def __init__(self, a, body: str):
        self.kind, self.note, self.formal, self.warm, self.followup = a.kind, a.note, a.formal, a.warm, a.followup
        self.first = not (a.warm or a.followup)
        self.to, self.to_name = recipient_of(a.to)
        self.subject = re.sub(r"\s+", " ", tt.nfc(a.subject)).strip()
        self.company = tt.nfc(a.company).strip()
        self.body = tt.nfc(body).strip()
        self.person = settings.person()
        m = GREETING.match(self.body)
        self.greets = m.group(1).strip() if m else ""
        self.text = without_signature(self.body[m.end():] if m else self.body, self.person)
        ws = [w.casefold() for w in re.findall(r"[^\W\d_]+", self.text)]
        self.english = len(ws) < 12 or sum(w in ENGLISH for w in ws) >= 0.12 * len(ws)
        self.sentences = facts.sentences(re.sub(r"[ \t]*\n[ \t]*", " ", re.sub(r"\n\s*\n", "\n\n", self.text)))
        folder = next((d for d in sorted(paths.CVS.iterdir()) if d.is_dir() and tt.same_company(d.name, self.company)), None) if paths.CVS.is_dir() else None
        self.packs = [d for d in sorted(folder.iterdir()) if d.is_dir()] if folder else []
        self.adverts = "\n".join(paths.read_text(d / "posting.md") for d in self.packs if (d / "posting.md").exists())
        self.notes = packs.company_notes(folder.name if folder else "", self.company)
        self.titles = [t for d in self.packs for t in packs.title(d)]
        self.master, self.never = facts.master_cv(), facts.never_claim()

    def claims(self) -> list:
        """The sentences that say something about the person, without those that only ask or say what was read."""
        return [s for s in self.sentences if re.search(r"\b(?:I|[Mm]y|[Ww]e|[Oo]ur)\b", NEUTRAL.sub(" ", s))]


def recipient_of(to: str) -> tuple:
    """(address or name, name): "Maija Meikäläinen <maija@example.org>" gives both."""
    to = tt.nfc(to).strip().strip('"')
    m = re.match(r"^\s*\"?([^<\"]*?)\"?\s*<\s*([^<>\s]+@[^<>\s]+)\s*>\s*$", to)
    return (m.group(2), m.group(1).strip()) if m else (to, "" if "@" in to else to)


def without_signature(text: str, person: dict) -> str:
    """The text without the closing words, name, phone number and address at its end."""
    lines, own = text.rstrip().split("\n"), {tt.fold(person[k]) for k in ("name", "first") if person[k]}

    def signature(line):
        flat = line.strip()
        return (not flat or CLOSING.fullmatch(flat) or tt.fold(flat) in own or re.fullmatch(r"\+?[\d ()/.-]{7,}", flat)
                or re.fullmatch(r"\S+@\S+\.\w+|(?:https?://)?(?:www\.)?(?:[a-z]{2}\.)?linkedin\.com/\S+", flat, re.I))
    while len(lines) > 1 and signature(lines[-1]):
        lines.pop()
    return "\n".join(lines).strip()


# --- the text ----------------------------------------------------------------------------------------

def check_shape(m: Message, out: Findings) -> int:
    """Length and form (Rules 2, 9, 20, 36, 41). Returns the number of words."""
    for line in m.body.splitlines():
        if re.match(r"\s*(?:#{1,6}\s|```|-{3,}\s*$|(?:to|subject|recipient|from|cc|bcc|aihe|betreff|assunto|objet|asunto)\s*:)", line, re.I):
            out.fail(f"the file holds more than the message ('{line.strip()[:40]}'): only the words that will be sent, the subject goes into --subject")
        if re.match(r"\s*(?:[-*•‣·]|\d{1,2}[.)])\s+\S", line):
            out.fail(f"a list ('{line.strip()[:40]}'): a message is prose from one person to another (Rules 36, 41)")
    count, chars = len(re.sub(r"\s[–—-]\s", " ", m.text).split()), len(messages.norm(m.body))
    if m.note:
        if chars > NOTE_CHARS:
            out.fail(f"the note has {chars} characters, LinkedIn takes at most {NOTE_CHARS} (Rule 9)")
    elif count < WORDS[0] and m.first:
        out.fail(f"{count} words; a first message has {WORDS[0]} to {WORDS[1]} without greeting and signature (Rule 36)"
                 + ("; the note of a request is checked with --note" if m.kind == "linkedin" and chars <= NOTE_CHARS else ""))
    elif count > (WARM_MOST if m.warm else WORDS[1]):
        out.fail(f"{count} words; at most {WARM_MOST if m.warm else WORDS[1]} without greeting and signature (Rule 36)")
    elif count > WORDS[1]:
        out.warn(f"{count} words, more than {WORDS[1]} (Rule 36): is every sentence an answer to what they asked?")
    for hit in PLACEHOLDERS.finditer(messages.norm(m.body + " " + m.subject)):
        out.fail(f"'{hit.group(0)[:60]}' is still open (Rule 20): the person fills it in, then the text is checked")
    for hit in re.finditer(r"\[(?:[A-Z][A-Za-z ]{1,30}|\.\.\.)\]", m.body):
        out.fail(f"'{hit.group(0)}' is a placeholder (Rule 20)")
    if "—" in m.body + m.subject or re.search(r"(?<!\d)\s(?:–|--)\s(?!\d)", m.text + " " + m.subject):
        out.fail("a long dash (Rule 2): use a comma, a colon or 'and'")
    if "|" in m.body + m.subject:
        out.fail("a bar | (Rule 2): write a sentence")
    return count


def check_words(m: Message, out: Findings) -> None:
    """What nobody would say aloud (Rules 81, 109, 152.6, 152.7)."""
    flat = messages.norm(m.body)
    if m.english:
        for pattern, why in ((BANNED, "a banned phrase (Rule 152.6)"), (TEMPLATE, "the sentence of a mass mailing (outreach-brief.md section 7)"),
                             (POLITE, "a polite end without a question (Rule 109)"), (CONFESSIONS, "a sentence that says what is missing (Rule 152.7)")):
            for hit in pattern.finditer(flat):
                out.fail(f"'{flat[max(0, hit.start() - 15):hit.end() + 25].strip()}': {why}")
        for hit in PRAISE.finditer(flat):
            out.warn(f"'{hit.group(0)}' is praise (outreach-brief.md section 7): say what you saw, not how good it is")
    hit = CV_SENT.search(flat)
    if hit and not m.formal:
        out.add(not m.warm, f"'{hit.group(0)}': a CV goes only to somebody who asked for it (Rule 81)")
    if re.search(r"https?://|\bwww\.", m.text) and m.first and not m.formal:
        out.warn("a link in a first message looks like advertising; leave it out unless the text needs it")
    asks = [i for i, s in enumerate(m.sentences) if re.search(r"[?？;؟]\s*[\"'”’)]*\s*$", s)]
    if m.first and not m.formal and not asks:
        out.fail("no question: the message ends with one question that leads on (Rule 109)")
    elif m.first and not m.formal and asks[-1] < len(m.sentences) - 2:
        out.warn("the question does not stand at the end (Rule 109)")
    if len(asks) > 2:
        out.warn(f"{len(asks)} questions; one gets an answer more easily (outreach-brief.md section 2)")
    if m.first and m.english and not m.note and not m.formal:
        if not WHO.search(m.text) and not (m.person["first"] and facts.contains(facts.phrase(m.text), m.person["first"])):
            out.warn("nothing says who is writing: name and trade in one sentence (outreach-brief.md section 2)")
        if not WANTS.search(m.text):
            out.warn("nothing says what the person wants: the job or the kind of job by name (Rule 109)")


def check_facts(m: Message, out: Findings) -> None:
    """Rules 1, 80, 91, 96, 98, 107: every claim stands in the master CV."""
    claims, shown, own = m.claims(), set(), set()
    for term in facts.claimed_terms(m.text, m.never, m.titles):
        said = [s for s in claims if term in facts.claimed_terms(s, [term])]
        if said and m.english:
            out.fail(f"claims {term}, which stands in knowledge/never-claim.txt (Rule 98)")
        else:
            out.warn(f"names {term}, which stands in knowledge/never-claim.txt (Rule 98); is the sentence about their work, not about the person's?")
        shown.add(tt.fold(term))
    proof = SimpleNamespace(master=m.master)
    listed = [t for d in m.packs if (d / "ats-terms.txt").exists() for _, t in packs.terms(paths.read_text(d / "ats-terms.txt"))]
    listed = [t for t in dict.fromkeys(listed) if not in_master(proof, t) and tt.fold(t) not in shown and not facts.contains(facts.phrase(" ".join(m.titles)), t)]
    names, _ = unproven(" ".join(claims), listed, m.adverts)
    if names:
        out.add(m.english, f"names {', '.join(names)} in a sentence about the person; the master CV does not show it (Rules 1, 91)")
    if m.english:
        for hit in re.finditer(r"\bexpertise in\b([^.?!:]*)", messages.norm(m.text)):
            for item in re.split(r",\s*(?:and\s+)?|\s+and\s+", hit.group(1)):
                item = re.sub(r"^(?:the|a|an)\s+", "", item.strip())
                if item and not in_master(proof, item) and tt.fold(item) not in shown and item not in names:
                    tool = re.search(r"[A-Z0-9+#]", item)
                    out.add(bool(tool), f"expertise in '{item}': the master CV does not show it" + (" (Rules 1, 91)" if tool else " in these words; is the same work behind it?"))
        known = facts.phrase("\n".join((m.master.text, m.adverts, m.notes, m.company, m.to_name)))
        for s in claims:
            for hit in [*AT.finditer(s), *WORKED_FOR.finditer(s)]:
                name = re.sub(r"[.,'’-]+$", "", hit.group(1)).strip()
                if name.casefold() in NO_PLACE_OF_WORK or facts.contains(known, name) or m.master.jobs_at(name):
                    continue
                out.add(bool(JOB_WORDS.search(s)), f"'{hit.group(0)}': no employer of the master CV (Rule 96)")
            for n, words in facts.years_claims(s):
                wrong, why = m.master.years_problem(n) if m.master.work_years else (True, "")
                if why:
                    out.add(wrong, f"'{words}': {why}")
                own |= set() if wrong else {f"{n:g}"}   # the dates carry these years
    rows = [r for r in tracker.find_rows(tracker.load_rows(), m.company) if r.get("status_norm") in ("submitted", "confirmed", "interview", "rejected")]
    said = APPLIED.search(messages.norm(m.body))
    if said and not rows and not m.formal:
        out.fail(f"'{said.group(0)}', but no application to {m.company} stands in the tracker as submitted or confirmed (Rule 80)")
    own |= facts.numbers("\n".join((m.adverts, m.notes, "\n".join(settings.standing_answers().values())))) | m.master.numbers
    strange = sorted(facts.numbers(without_times(m.text)) - own)
    if strange:
        out.add(m.english, f"numbers that stand neither in the master CV nor in the advert or your notes: {', '.join(strange)} (Rule 1)")


def without_times(text: str) -> str:
    """Times of day, days and lengths of a call are no claims."""
    t = re.sub(r"\b\d{1,2}[:.]\d{2}\b(?!\s?%)|\b\d{1,2}\.\d{1,2}\.(?!\d)|\b\d{1,2}\s?(?:am|pm|a\.m\.|p\.m\.|o['’]clock|uhr|h)\b", " ", text, flags=re.I)
    t = re.sub(r"\b(?:at|between|around|before|after|until|till|from|klo|um|kl|às|as|a las|à)\s+\d{1,2}\b(?:\s*(?:and|to|or|-|–|und|bis|ja|e|y|et)\s*\d{1,2}\b)?(?!\s?%)", " ", t, flags=re.I)
    return re.sub(r"\b\d{1,3}(?:\s?(?:-|–|to|or)\s?\d{1,3})?[ -]?(?:min\b|minut\w*|minuut\w*|Minuten)", " ", t, flags=re.I)


def check_specific(m: Message, out: Findings) -> None:
    """One thing about their work, by name; and no name of another employer from an earlier message."""
    whole = m.body + "\n" + m.subject
    known = facts.phrase("\n".join((m.master.text, m.adverts, m.notes, m.company)))
    rows = {str(r.get("company") or "") for r in tracker.load_rows()}
    rows |= {str(p.get("company") or "") for p in connections.people()} | {str(d.get("company") or "") for _, d in messages.reviews([])}
    for other in sorted(rows):
        if len(other) > 4 and other[:1].isupper() and not tt.same_company(other, m.company) and not facts.contains(known, other):
            if re.search(rf"(?<!\w){re.escape(other)}(?!\w)", whole):
                out.warn(f"names {other}, another employer of your list; was this text copied?")
    if not m.first or not m.english or m.formal:
        return
    leave_out = set(facts.words(" ".join((m.company, m.to_name, m.greets, m.person["name"], *m.titles, settings.home()["country"], settings.home()["city"]))))
    for s in m.sentences:
        for w in re.findall(r"(?<![.!?] )(?<!^)\b[A-ZÀ-ÞĀ-Ž][\w'’-]*|\b\d+\b", s):
            if not set(facts.words(w)) <= leave_out and w.casefold() not in CALENDAR and not m.master.has(w):
                return
    advert, own = set(facts.words(m.adverts + " " + m.notes)), set(facts.words(m.master.text))
    for s in m.sentences:
        read = READ.search(s)
        if not read and re.search(r"\b(?:I|my|me)\b", s) and not re.search(r"\byou", s, re.I):
            continue   # a sentence about the person only
        said = {w for w in facts.words(s) if len(w) > 3} - GENERIC - leave_out
        if len(said & advert - own) >= 2 or len(said & advert) >= 3 or read and len(said) >= 2:
            return
    out.warn("nothing in it names one specific thing about their work, with the word they use for it (outreach-brief.md section 2)")


# --- the person ----------------------------------------------------------------------------------------

def check_recipient(m: Message, out: Findings) -> None:
    """Rules 33, 46, 84, 111, and the list of config.md."""
    if m.kind == "email":
        if not re.fullmatch(r"[^\s@<>,;]+@[^\s@<>,;]+\.[^\W\d_]{2,}", m.to):
            out.fail(f"--to {m.to!r} is not one email address; one message goes to one person")
        else:
            local = tt.plain(m.to.split("@", 1)[0]).lower()
            parts = [x for x in re.split(r"[^a-z]+", local) if x]
            if NOBODY.match(local):
                out.fail(f"nobody reads {m.to}")
            elif parts and (parts[0] in GENERAL or "".join(parts) in GENERAL):
                if not m.formal:
                    out.fail(f"{m.to} is a general address (Rule 33): write to a person; --formal only when the advert names it for applications")
                elif m.to.lower() not in m.adverts.lower():
                    out.warn(f"{m.to} does not stand in the saved advert (Rule 77): where does the address come from? (Rule 134)")
    elif "@" in m.to or "/" in m.to:
        out.fail(f"--to {m.to!r}: for LinkedIn give the name of the person, \"<First Last>\"")
    elif GENERAL_CONTACTS.match(m.to) or tt.same_company(m.to, m.company):
        out.fail(f"{m.to} is not a person (Rule 33)")
    elif len(m.to.split()) < 2:
        out.warn(f"--to {m.to!r} is only one name; the first and the last name find earlier contacts")
    own = " ".join(re.findall(r"[^\W\d_]{2,}", tt.fold(m.greets)))
    name = tt.fold(m.to_name) or tt.fold(m.to.split("@", 1)[0])
    if own and name and not any(w in name or name in w for w in own.split() if w not in ("there", "all", "everybody", "herr", "frau", "mr", "ms", "mrs", "dr", "prof")):
        if m.to_name:
            out.fail(f"the greeting says '{m.greets}', but the message goes to {m.to_name}")
        elif not GENERAL_CONTACTS.match(m.greets):
            out.warn(f"the greeting says '{m.greets}' and the address is {m.to}; the same person?")
    never = packs.section(paths.read_text(paths.CONFIG), "Never, whatever the advert says") if paths.CONFIG.exists() else ""
    never = " ".join(tt.fold(re.sub(r"<[^<>]*>", " ", never or "")).split())
    if tt.fold(m.company) and re.search(rf"\b{re.escape(_core(m.company))}\b", never):
        out.fail(f"{m.company} stands in config.md under 'Never, whatever the advert says': nobody there is written to")
    full = tt.fold(m.to_name) or (tt.fold(m.greets) if len(m.greets.split()) > 1 else "")
    if full and re.search(rf"\b{re.escape(full)}\b", never):
        out.fail(f"{m.to_name or m.greets} stands in config.md under 'Never, whatever the advert says'")
    warm = connections.interview_folder(m.company)
    if warm and not m.warm:
        out.fail(f"{warm} exists, so they know the person (Rule 84): read it, write without an introduction, and check with --warm")
    check_contact(m, out)


def _core(company: str) -> str:
    """The name without its legal form, in words: "Mäkelä Metalli Oy" is "makela metalli"."""
    key, words = tt.company_key(company), tt.fold(company).split()
    while len(words) > 1 and len("".join(words)) > len(key):
        words.pop()
    return " ".join(words)


def check_contact(m: Message, out: Findings) -> None:
    """Rules 46, 111, 166: nobody is written to twice, except once more on the date, or in an open thread."""
    name = m.to_name or (m.greets if len(m.greets.split()) > 1 else "")
    first = tt.fold(m.greets or m.to_name).split()[:1]

    def same(other, company):
        flat = tt.fold(other)
        return bool(flat) and (flat == tt.fold(name) or (not name and first and flat.split()[0] == first[0])) and connections.same_company(company, m.company)
    person = next((p for p in connections.people() if same(p.get("name"), p.get("company"))), None)
    state = person["state"] if person else ""
    who = person["name"] if person else m.to_name or m.greets or m.to
    if state in ("withdrawn", "declined", "blocked"):
        out.fail(f"{who} did not accept the request ({state} in state/connections.json): nobody is written to twice (Rule 46)")
    elif state == "opener_skipped" and m.first:
        out.fail(f"the person decided to write nothing to {who} ({person.get('notes') or 'opener_skipped'}); only their new word changes that (Rule 158)")
    elif state in ("opener_sent", "replied", "handed_over") and m.first:
        out.fail(f"{who} got a message before ({state} in state/connections.json, Rule 46): an answer or the one follow-up is checked with --followup or --warm")
    elif m.kind == "linkedin" and not m.note and state in ("", "requested", "request_due", "request_cancelled") and m.first:
        out.warn(f"{who} has not accepted a request according to state/connections.json; the opener comes after the acceptance (Rule 166)")
    elif m.note and state and state != "request_due":
        out.fail(f"{who} was asked before ({state} in state/connections.json, Rule 46)")
    this = messages.body_hash(m.body)
    for f, d in messages.reviews([]):
        if d.get("to") and tt.fold(d["to"]) == tt.fold(m.to) and d["body_sha256"] != this and messages.approved(d) and m.first:
            out.warn(f"another text to {who} was approved on {settings.local_day(d['approval'].get('approved_at'))} ({paths.rel(f)}). If it went out, this one is a second message (Rule 46)")
    if state in ("accepted", "opener_skipped"):   # an open thread: the note on the tracker row is this very contact
        return
    before = []
    for r in tracker.load_rows():
        c = r.get("contact_made")
        if isinstance(c, dict) and tracker.parse_date(c.get("date")) and (same(c.get("who"), r.get("company")) or ("@" in m.to and m.to.lower() in json.dumps(c, ensure_ascii=False).lower())):
            before.append((r, f"state/applications.json: {r.get('company')} / {r.get('position')}, {c.get('who')}, {c.get('channel') or 'channel not noted'}, {tracker.parse_date(c.get('date'))}"))
    if before and m.first:
        out.fail(f"{who} was written to before (Rule 46): {before[0][1]}. The one follow-up is checked with --followup")
    done = next((r for r, _ in before if tracker.parse_date(r.get("followup_sent"))), None)
    if m.followup and done and not done.get("reply_received"):
        out.fail(f"the one follow-up to {who} went out on {tracker.parse_date(done['followup_sent'])}; there is no second one (Rule 111)")


def check_subject(m: Message, out: Findings) -> None:
    """Rule 146."""
    s = m.subject
    if m.kind != "email":
        return
    if not s:
        out.fail("an email needs --subject (Rule 146)")
        return
    if re.match(r"(?:re|vs|aw|sv|odp|r)\s*:", s, re.I):
        if m.first:
            out.fail(f"the subject '{s}' answers a mail that does not exist (Rule 146); in an open thread check with --followup or --warm")
        return
    if m.formal:   # an application by email, the only place where the word belongs
        return
    count = len(s.split())
    if not SUBJECT_WORDS[0] <= count <= SUBJECT_WORDS[1] or len(s) >= SUBJECT_CHARS:
        out.fail(f"the subject '{s}' has {count} words and {len(s)} characters; {SUBJECT_WORDS[0]} to {SUBJECT_WORDS[1]} words, under {SUBJECT_CHARS} characters (Rule 146)")
    if re.match(r"(?:quick question|following up|follow[- ]up|touching base|just checking in|reaching out|hi from|hello(?: there)?\b|question about$|question$|regarding$)", s, re.I):
        out.fail(f"the subject '{s}' opens like every mass mailing (Rule 146): name one thing of theirs")
    hit = re.search(r"\b(?:applications?|inquir(?:y|ies)|enquir(?:y|ies)|roles|opportunit(?:y|ies))\b", s, re.I)
    if hit:
        out.fail(f"'{hit.group(0)}' does not belong into a subject line (Rule 146)")
    if m.english and not re.search(r"[A-ZÀ-ÞĀ-Ž0-9]", s[1:]) and not re.match(r"your (?:post|article|talk|text|video|book|page|report|interview)\b", s, re.I):
        out.warn(f"the subject '{s}' names nothing of theirs: a product, a site, a project, a piece of news (Rule 146)")
    since = datetime.now(timezone.utc) - timedelta(days=SUBJECT_DAYS)
    for f, d in messages.reviews([]):
        if messages.approved(d) and tt.fold(d.get("subject")) == tt.fold(s) and messages.recipient(d) != ("email", tt.fold(m.to)) and messages.approved_at(d) >= since:
            out.fail(f"the subject '{s}' was used for {d.get('to')} on {settings.local_day(d['approval']['approved_at'])}; the same words not twice in {SUBJECT_DAYS} days (Rule 146)")
            break


def check_signature(m: Message, out: Findings) -> None:
    if m.kind != "email" or not m.first:
        return
    if not GREETING.match(m.body):
        out.warn("the email has no greeting")
    end = m.body[-400:]
    missing = [what for what, there in (("name", not m.person["name"] or tt.fold(m.person["name"]) in tt.fold(end)),
                                        ("phone number", not m.person["phone"] or re.sub(r"\D", "", m.person["phone"])[-7:] in re.sub(r"\D", "", end)),
                                        ("email address", not m.person["email"] or m.person["email"].lower() in end.lower())) if not there]
    if missing:
        out.warn(f"the signature lacks the {' and the '.join(missing)}: three lines, name, phone, email (outreach-brief.md section 2)")


# --- the record ------------------------------------------------------------------------------------------

def record(m: Message, block: dict, source) -> tuple:
    """Write the review record; (its path, what happened to an earlier approval of the same text)."""
    sha = messages.body_hash(m.body)
    path, note = messages.review_path(m.company, m.kind, sha), ""
    with safe_json.locked(path):
        old = safe_json.load(path, {})
        keep = messages.approved(old) and block["status"] == "pass" and messages.recipient(old) == (m.kind, tt.fold(m.to)) and (old.get("subject") or "") == m.subject
        if old.get("approval") and not keep:
            note = "the approval is gone: " + ("the text no longer passes" if block["status"] != "pass" else "the recipient or the subject is another one, so the person approves it again")
        data = {k: v for k, v in old.items() if keep or k in ("awaiting_user", "notes", "reviewer")}
        data.update({"kind": m.kind, "to": m.to, "to_name": m.to_name, "subject": m.subject or None, "company": m.company, "source_file": source,
                     "body": m.body, "body_sha256": sha, "situation": [k for k in ("note", "followup", "warm", "formal") if getattr(m, k)], "validator": block,
                     "status": old["status"] if keep else "validated" if block["status"] == "pass" else "validation_failed"})
        if data["status"] != "validated":
            data.pop("awaiting_user", None)
        messages.save(path, data)
    return path, note


def validate(m: Message) -> tuple:
    out = Findings()
    count = check_shape(m, out)
    check_recipient(m, out)
    check_subject(m, out)
    check_words(m, out)
    check_facts(m, out)
    check_specific(m, out)
    check_signature(m, out)
    return out, count


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="validate_outreach.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", required=True, choices=messages.KINDS)
    ap.add_argument("--to", required=True, metavar="NAME_OR_ADDRESS")
    ap.add_argument("--company", required=True)
    ap.add_argument("--subject", default="")
    text = ap.add_mutually_exclusive_group(required=True)
    text.add_argument("--body-file")
    text.add_argument("--body")
    for flag in ("--followup", "--warm", "--formal", "--note"):
        ap.add_argument(flag, action="store_true")
    a = ap.parse_args(argv)
    if a.note and a.kind != "linkedin":
        raise paths.PipelineError("--note is for the note of a LinkedIn request, so it goes with --kind linkedin")
    source, body = None, a.body
    if a.body_file:
        f = paths.locate(a.body_file)
        if not f.is_file():
            raise paths.PipelineError(f"{a.body_file} does not exist; write the message there first (state/connections-drafts/ is the place)")
        source, body = paths.rel(f), paths.read_text(f)
    if not body.strip():
        raise paths.PipelineError("the message is empty")
    if not a.to.strip() or not a.company.strip():
        raise paths.PipelineError("--to and --company must name the person and the company")
    m = Message(a, body)
    out, count = validate(m)
    block = {"status": "fail" if out.fails else "pass", "checked_at": settings.now_iso(), "words": count, "characters": len(messages.norm(m.body)),
             "fails": out.fails, "warnings": out.warnings}
    path, note = record(m, block, source)
    print(json.dumps({"status": block["status"], "to": m.to, "words": count, "characters": block["characters"], "fails": out.fails, "warnings": out.warnings,
                      "review_file": paths.rel(path), "body_sha256": messages.body_hash(m.body), **({"note": note} if note else {})}, indent=2, ensure_ascii=False))
    return 1 if out.fails else 0


if __name__ == "__main__":
    paths.run(main)
