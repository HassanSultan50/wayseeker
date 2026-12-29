---
paths:
  - "state/connections-drafts/**"
  - "state/outreach-reviews/**"
  - "interviews/**"
---

# Working on messages

Loaded by itself when you touch a draft or an interview folder. Rules by number in `RULEBOOK.md`; how: `knowledge/outreach-brief.md`.

- **Read first** (52, 147): the whole thread, everything with this company, the interview folder.
- **Nobody twice** (46, 84): `python scripts/lib/connections.py check-contact`. An interview company is warm.
- **Text** (2, 36, 41, 80, 109, 152.6, 152.7): 50 to 90 words, prose, one achievement, one question, "I applied" only when true, no confession.
- **Subject** (146): four to seven words, one name in it.
- **To whom** (33, 134): a named person, an address you saw.
- **Out** (42, 142, 158): `validate_outreach.py`, then the person approves the exact text, then a draft. They send it. You never send and never approve.
- One file per message, the body alone, as it will be read.
