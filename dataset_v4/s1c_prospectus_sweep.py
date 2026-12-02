"""Step 1c-sweep - scanned prospectus pages to read when the table of contents could not place items 26 and 28
(1 Dec 2026, the user's decision: "1. adımı yap").

For 81 IPOs the price-stabilisation sentence (item 26.5) and for 56 the use-of-proceeds passage (item 28.2) were not
found because the pages holding them are scans that were never OCR'd (about 22,000 pages; the table of contents of
these prospectuses could not be read or placed, so the targeted listing of steps 1g-1j found nothing). This step lists
the unread scanned pages of the prospectus parts known at t0 (kinds izahname and izahm) of every IPO for which step 3d
found no stabilisation statement or no proceeds passage.

    --round 1: the pages between 35 % and 90 % of the IPO's main text (items 26-28 stand in the second half of a
               prospectus); read first, then step 3d is run again
    --round 2: all remaining unread scanned pages of the IPOs still without the statement or the passage
    --round 3: for the IPOs without a founding year (step 3f) that rounds 1-2 did not cover, the pages between 5 % and
               50 % of the main text, where item 6.1.3 "İhraççının kuruluş tarihi ve süresi" stands
    --round 4 / 5: the scans that rounds 1-3 left out because they carry a text layer of 20 words or more (taken as read),
               for the IPOs still without the statement or the passage (4) or without a founding year (5). Some scanners
               write that layer with the words out of order (ISVEA's item 26.5, 1 Dec 2026). Read with --keep-text-main.

Output: data/v4/out/ocr_sweep_round<N>.csv (code, file, page), read by s1_pages.py --ocr-pages.
Run: uv run python dataset_v4/s1c_prospectus_sweep.py --round 1
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, read_pages  # noqa: E402
from dataset_v4.s3e_toc import readable  # noqa: E402

BAND = (0.35, 0.90)
BAND_FOUNDED = (0.05, 0.50)


def targets() -> list[str]:
    """IPOs whose prospectus is held and for which step 3d found no stabilisation statement or no proceeds passage."""
    pf = pd.read_csv(OUT / "prospectus_facts.csv")
    no_stab = set(pf[pf.stabilisation.isna()].code)
    pp = OUT / "proceeds_passages.csv"
    with_pass = set(pd.read_csv(pp).code) if pp.exists() else set()
    out = []
    for code in docs.universe().code:
        held = [d for d in docs.index(code)["disclosures"] if d["kind"] in ("izahname", "izahm") and docs.known_at_t0(code, d)]
        if held and (code in no_stab or code not in with_pass):
            out.append(code)
    return out


def unread_pages(code: str) -> list[tuple[str, int, float]]:
    """(file, page, relative position in the main text) of every scanned page without a reading, parts in KAP order."""
    discs = sorted([d for d in docs.index(code)["disclosures"] if d["kind"] in ("izahname", "izahm") and docs.known_at_t0(code, d)],
                   key=lambda d: int(d["index"]))
    seq = []
    for d in discs:
        for f in sorted(d.get("files", []), key=lambda f: f["n"]):
            if not f["file"].lower().endswith(".pdf"):
                continue
            pages = read_pages(code, f["file"].rsplit(".", 1)[0])
            if pages is None:
                continue
            for p in pages["pages"]:
                seq.append((f["file"], p["n"], not readable(p) and bool(p.get("scan") or not p.get("text"))))
    n = max(1, len(seq))
    return [(f, pg, i / n) for i, (f, pg, todo) in enumerate(seq) if todo]


def textlayer_scans(code: str) -> list[tuple[str, int]]:
    """Scans with a text layer of 20 words or more and no OCR reading, in the prospectus parts known at t0."""
    out = []
    for d in docs.index(code)["disclosures"]:
        if d["kind"] not in ("izahname", "izahm") or not docs.known_at_t0(code, d):
            continue
        for f in d.get("files", []):
            if not f["file"].lower().endswith(".pdf"):
                continue
            pages = read_pages(code, f["file"].rsplit(".", 1)[0])
            for p in (pages or {"pages": []})["pages"]:
                if p.get("scan") and "ocr" not in p and len(p.get("text") or []) >= 20:
                    out.append((f["file"], p["n"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, choices=(1, 2, 3, 4, 5), required=True)
    args = ap.parse_args()
    rows = []
    codes = targets()
    if args.round in (3, 5):
        fa = pd.read_csv(OUT / "firm_age.csv")
        codes = [c for c in fa[fa.founded.isna()].code if args.round == 5 or c not in set(codes)]
    n_codes = len(codes)
    if args.round in (4, 5):
        for code in codes:
            rows += [{"code": code, "file": f, "page": pg} for f, pg in textlayer_scans(code)]
        codes = []
    for code in codes:
        for f, pg, r in unread_pages(code):
            if args.round == 2 or (args.round == 1 and BAND[0] <= r <= BAND[1]) or (args.round == 3 and BAND_FOUNDED[0] <= r <= BAND_FOUNDED[1]):
                rows.append({"code": code, "file": f, "page": pg})
    out = OUT / f"ocr_sweep_round{args.round}.csv"
    pd.DataFrame(rows, columns=["code", "file", "page"]).to_csv(out, index=False, encoding="utf-8")
    print(f"round {args.round}: {n_codes} IPOs without " + ("a founding year" if args.round in (3, 5) else "the stabilisation statement or the proceeds passage") + "; "
          f"{len(rows)} scanned pages to read -> {out.name}")


if __name__ == "__main__":
    main()
