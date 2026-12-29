---
name: check-responses
description: "Looks for answers from employers in the mailbox and on LinkedIn, records them, and prepares a reply for each one that the person approves and sends. Use when the person says: any news, check my mail, did they answer, I got a reply from, or when a run reaches its last stage. Never sends anything."
argument-hint: "[company]"
user-invocable: true
---

# Check responses

You read, record and prepare. The person sends (Rules 42, 142).

1. **Which way?** `state/setup.json`: `"mail": "gmail"` means that you read the mailbox through the Gmail connector. `"mail": "none"` means that you ask the person to paste what came, or to say it. LinkedIn only when `linkedin.mode` in `search-and-apply/profile.json` is `draft` or `live`.
2. **Read.** The agent `email-handler` for the mailbox (since the last scan; a company name as argument narrows it), the agent `connection-agent` for acceptances and replies on LinkedIn.
3. **Record** every result in the same turn, with `python scripts/lib/tracker.py set` and `python scripts/lib/connections.py set`. Receipts make `submitted` to `confirmed`. Rejections go to the agent `feedback-loop`. An invitation starts the skill `interview-prep`.
4. **Show the person**, first what has a date:

   | Company, job | What they wrote, in one sentence | Until when | What I suggest |
   |---|---|---|---|

5. **Draft** the replies (agent `outreach-crafter`, or `email-handler` for short answers in a thread). Show the exact text of each. Change it until the person is content.
6. **Approval** in their own words, then `python scripts/validation/outreach_gate.py approve <review.json> --user-approved "<their words>"`. Then the draft in the mailbox, or the text to copy (`knowledge/shortlist-method.md`, "Mail: connected or not"). They send it and say so; you record the date (`reply_received`, `followup_sent` or `contact_made` on the tracker row, or the state in the ledger).
7. **Close.** What waits for whom, and until when. Rows whose follow-up was 14 days ago without an answer become `no_response` (Rule 111).

In a scheduled run: steps 1 to 3, drafts proposed for the packet with `python scripts/validation/outreach_gate.py propose <review.json>`, and no step 6.

Nothing new is a result too: say it in one sentence.
