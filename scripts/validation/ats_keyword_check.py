#!/usr/bin/env python3
"""Which terms of the advert a machine finds in the finished CV (Rule 150).

    python scripts/validation/ats_keyword_check.py cvs/<company>/<role>/cv.pdf cvs/<company>/<role>/ats-terms.txt
        --min-overall 85     also fail when fewer than this many percent of all terms are there (for information otherwise)

The terms file: one term per line; "T1:" to "T4:" in front set the tier; # begins a comment. The text comes out of the PDF
itself, so the check also proves that a machine can read it. A first-tier term that the master CV proves, the job title and
the employer's name must be in the CV: otherwise the check fails. A term that is not in the master CV is a gap: it stays
out of the CV and belongs in meta-data.md. The total is for information; do not chase it.
Exit 0: every first-tier term with proof is there. Exit 1: one is missing, or the PDF cannot be read. Exit 2: usage.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import facts  # noqa: E402
import packs  # noqa: E402
import paths  # noqa: E402
import text_tools as tt  # noqa: E402


def other_form(term: str, text_words: set) -> bool:
    """For languages that bend their words: every long word of the term is there with another ending."""
    ws = [w for w in facts.words(term) if len(w) > 5]
    return bool(ws) and all(any(t.startswith(w[:max(5, len(w) - 3)]) for t in text_words) for w in ws)


def compare(pdf: Path, terms_file: Path) -> dict:
    """{"tiers": {tier: (found, all)}, "missing", "gaps", "other_form", "characters", "pages"}"""
    text = tt.pdf_text(pdf)
    seen, words = facts.phrase(text), set(facts.words(text))
    master = facts.master_cv()
    pack = terms_file.parent
    names = packs.title(pack) if (pack / "meta-data.md").exists() else ("", "")
    english = packs.english(packs.meta(pack))
    out = {"tiers": {}, "missing": [], "gaps": [], "other_form": [], "characters": len(text), "pages": tt.pdf_pages(pdf)}
    for tier, term in packs.terms(paths.read_text(terms_file)):
        hit = facts.contains(seen, term)
        if not hit and not english and other_form(term, words):
            hit = True
            out["other_form"].append(term)
        found, every = out["tiers"].get(tier, (0, 0))
        out["tiers"][tier] = (found + hit, every + 1)
        if hit:
            continue
        always = any(n and (tt.fold(term) == tt.fold(n) or tt.same_company(term, n)) for n in names)   # the title and the employer need no proof
        (out["missing"] if always or master.has(term) else out["gaps"]).append((tier, term))
    return out


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="ats_keyword_check.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", metavar="cv.pdf")
    ap.add_argument("terms", metavar="ats-terms.txt")
    ap.add_argument("--min-overall", type=float, metavar="PERCENT")
    a = ap.parse_args(argv)
    pdf, terms_file = paths.locate(a.pdf), paths.locate(a.terms)
    for p in (pdf, terms_file):
        if not p.is_file():
            raise paths.PipelineError(f"{paths.rel(p)} does not exist")
    r = compare(pdf, terms_file)
    if r["characters"] < 300:
        print(f"RESULT: FAIL. A machine reads almost no text in {paths.rel(pdf)}; build it from the template (Rule 82)")
        return 1
    if not r["tiers"]:
        print(f"RESULT: FAIL. {paths.rel(terms_file)} holds no term")
        return 1
    for tier in sorted(r["tiers"]):
        found, every = r["tiers"][tier]
        print(f"{tier}: {found}/{every} ({100 * found / every:.0f}%)")
    if r["missing"]:
        print("MISSING (the master CV has it, or it is the job title or the employer, so it belongs into the CV):")
        for tier, term in r["missing"]:
            print(f"  {tier}  {term}")
    if r["gaps"]:
        print("GAP (not in the master CV, so it stays out of the CV; name it in meta-data.md, and ask the person if they may have it):")
        for tier, term in r["gaps"]:
            print(f"  {tier}  {term}")
    if r["other_form"]:
        print("found with another ending: " + ", ".join(r["other_form"]))
    found, every = (sum(v[i] for v in r["tiers"].values()) for i in (0, 1))
    overall = 100 * found / every
    core = [term for tier, term in r["missing"] if tier == "T1"]
    print(f"pages: {r['pages']} | all terms: {overall:.0f}% (information) | characters read: {r['characters']}")
    low = a.min_overall is not None and overall < a.min_overall
    print("RESULT: " + (f"FAIL, first-tier term(s) with proof are missing: {', '.join(core)}" if core
                        else f"FAIL, {overall:.0f}% is below --min-overall {a.min_overall:g}" if low else "OK"))
    return 1 if core or low else 0


if __name__ == "__main__":
    paths.run(main)
