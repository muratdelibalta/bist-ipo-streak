"""Step 3b - the offer AS REALISED: how many new shares were actually issued (input of the post-offer ratios of block D).

The sale announcement (t0) states the plan: new shares from a capital increase, existing shareholders' shares, and
often an additional sale ("ek satış") if demand exceeds the offer. The result announcement (t1) states what happened.
The two differ in 35 of 232 offers: an additional sale was made, or part of the offer was not sold and cancelled.
Only new shares change the company: the capital after the offer and the cash it receives. So:

    new shares realised = planned new shares
                          - new shares whose sale was cancelled
                          + additional-sale shares, if (and only if) the additional sale is a capital increase

Readings, each from the documents themselves:
  R1  the result announcement states the capital after the offer ("sermayesi 45.000.000 TL'den 63.456.982 TL'ye
      artırılacak"; MERCN);
  R2  it states that part of the capital increase was cancelled ("sermaye artırımı yoluyla halka arzı planlanan
      128.600.000 TL ... 15.600.000 TL ... kısmının satışı iptal"; SERNT);
  R3  it states that the capital increase was sold in full ("sermaye artırımı yoluyla halka arz edilen 37.500.000 TL
      nominal değerli pay ..."; VEYAS);
  R4  the shares sold (distributed nominal, step 2) against the planned offer: equal = nothing cancelled, nothing
      added; more = an additional sale, whose source (an existing shareholder's shares or new shares) is read from the
      sale announcement; less = a cancellation, which is attributed to the new shares only when the offer had no
      existing shares (ENDAE), otherwise it must be stated (R2).
Readings that agree give status A (two or more) or the status of the planned figure (one); readings that disagree
withhold the value (X). Where the documents do not settle it, the value stays EMPTY: the post-offer ratios are never
computed from the plan (the user's decision of 29 November 2026).

Usage:  uv run python dataset_v4/s3b_realised.py [--codes A,B] [--show]
Output: data/v4/out/realised_wide.csv
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, fold, page_text, tr_number  # noqa: E402

AMT = r"(\d{1,3}(?:[.,]\d{3})+(?:,\d{1,2})?)"
TL = r"\s*(?:tl|try)?\s*['’]?\s*"
R1 = re.compile(r"sermaye\w*\s+" + AMT + TL + r"(?:den|dan)\s+" + AMT + TL + r"(?:ye|ya)\s+(\w+)")
R2 = re.compile(r"sermaye artirimi yoluyla halka arz\w* planlanan\s+" + AMT + r"\s*tl.{0,60}?" + AMT + r"\s*tl nominal degerli kism\w*\s+(?:\w+\s+){0,2}iptal")
R2_ANY = re.compile(r"planlanan\s+(?:toplam\s+)?" + AMT + r"\s*tl nominal degerli paylar\w*\s*" + AMT + r"\s*tl nominal degerli kism\w*\s+(?:\w+\s+){0,2}iptal")
R3 = re.compile(r"sermaye artirimi yoluyla halka arz edilen\s+" + AMT + r"\s*tl nominal degerli pay")
ADD_WINDOW = re.compile(r"fazla olmasi halinde|ek satis")


def num(s: str) -> float | None:
    v = tr_number(s)
    return v if (v is not None and v > 0) else None


def text_of(code: str, kind: str, index: int | None = None) -> str:
    out = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != kind or (index is not None and int(disc["index"]) != int(index)):
            continue
        for _, d in docs.file_docs(code, disc):
            for p in d["pages"][:4]:
                out.append(fold(page_text(p)))
    return re.sub(r"\s+", " ", " ".join(out))


OWNED = re.compile(r"\bait\b|sahi(?:p|bi) oldugu|\bpaylarindan\b|mevcut (?:pay sahip|pay sahib|ortak|ortag)\w*")
NEW = re.compile(r"sermaye artirim\w*|artirilacak|ihrac edilecek")
CLAUSE = re.compile(r"fazla olmas\w*(?: ve gerekli gorulmesi)? halinde")
OWNER_AMT = re.compile(r"(?:\bait\b|sahi(?:p|bi) oldugu)\s+(?:toplam\s+)?" + AMT + r"\s*(?:,-)?\s*tl")


def ocr_digits(t: str) -> str:
    """Letters that OCR puts in place of digits inside a number ("3.0oo.oo0", "5.o00.000")."""
    while True:                                       # "3.0oo.oo0": each pass turns the letters next to a digit
        u = re.sub(r"(?<=[\d.])[o]|[o](?=[\d.]\d)|(?<=\d)[o](?=[o.])", "0", t)
        if u == t:
            return u
        t = u


def additional_source(tssd: str, add: float) -> tuple[str, str]:
    """Where the additional-sale shares come from: 'existing', 'new' or ''.

    The sale announcement states it in the additional-sale clause: "toplanan kesin talebin satışa sunulan pay
    miktarından fazla olması halinde, mevcut ortak Metin Barokas'a ait 3.400.000 TL nominal değerli ... payın ...
    eklenmesi planlanmaktadır". The clause runs from "fazla olması halinde" to "eklenmesi / planlanmaktadır".
      existing: the clause names shares that existing shareholders own ("... 'a ait", "... sahip olduğu"), says nothing
                of a capital increase, and the amount of the additional sale stands in it - either as one number or as
                the sum of the shareholders' amounts ("Doğanlar'a ait 2.500.000 TL ile Maven'e ait 2.500.000 TL").
      new:      the clause speaks of a capital increase, names no shareholder, and the amount stands in it.
    Where no clause can be found (OCR damage), a mention of the amount preceded within 300 characters by "halinde"
    and within 110 characters by an owner ("ait", "sahip olduğu") counts the same way. Every reading must agree;
    otherwise the source stays unknown and the realised new shares are left empty."""
    t = ocr_digits(tssd)
    amt = f"{add:,.0f}".replace(",", ".")
    amt_re = re.compile(r"(?<![\d.])" + re.escape(amt) + r"(?![\d])")
    found = []
    for m in CLAUSE.finditer(t):
        c = t[m.end():m.end() + 1200]
        cut = re.search(r"planlanmakta|eklenmesi", c)
        c = c[:cut.start() + 12] if cut else c[:500]
        owned, newc = OWNED.search(c), NEW.search(c)
        vals = [v for x in OWNER_AMT.finditer(c) if (v := num(x.group(1)))]
        has_amt = bool(amt_re.search(c)) or (vals and abs(sum(vals) - add) < 1)
        if owned and not newc and has_amt:
            found.append(("existing", c[:240]))
        elif newc and not owned and has_amt:
            found.append(("new", c[:240]))
    if not found:
        for m in amt_re.finditer(t):
            before = t[max(0, m.start() - 110):m.start()]
            if "halinde" not in t[max(0, m.start() - 300):m.start()]:
                continue
            if OWNED.search(before) and not NEW.search(before):
                found.append(("existing", t[max(0, m.start() - 110):m.end() + 40]))
            elif NEW.search(before) and not OWNED.search(before):
                found.append(("new", t[max(0, m.start() - 110):m.end() + 40]))
    kinds = {k for k, _ in found}
    if len(kinds) == 1:
        return found[0]
    return "", ""


def one_ipo(code: str, off: pd.Series, res: pd.Series) -> dict:
    rec: dict = {"code": code}
    n_plan, e_plan, base = off.get("new_shares"), off.get("existing_shares"), off.get("offered_base")
    cb, ca_plan = off.get("capital_before"), off.get("capital_after")
    n_plan = None if pd.isna(n_plan) else float(n_plan)
    e_plan = None if pd.isna(e_plan) else float(e_plan)
    base = None if pd.isna(base) else float(base)
    cb = None if pd.isna(cb) else float(cb)
    ca_plan = None if pd.isna(ca_plan) else float(ca_plan)
    if n_plan is None and e_plan is not None and base and abs(e_plan - base) < 1:
        n_plan = 0.0                                  # only existing shareholders sell: no capital increase planned
    sold = res.get("nom_dist_total")
    sold = None if pd.isna(sold) else float(sold)
    doc = res.get("t1_doc")
    sonuc = text_of(code, "sonuc", None if pd.isna(doc) else int(doc))
    tssd = text_of(code, "tssd")
    cands: list[tuple[float, str, str]] = []          # (new shares realised, reading, quote)

    # R1: capital after the offer stated in the result announcement
    for m in R1.finditer(sonuc):
        a, b = num(m.group(1)), num(m.group(2))
        if a and b and b > a and (cb is None or abs(a - cb) < 1):
            cands.append((b - a, "R1 capital stated in the result announcement", sonuc[max(0, m.start() - 30):m.end() + 60]))
    r1 = [c for c in cands if c[1].startswith("R1")]
    if len({round(v) for v, _, _ in r1}) > 1 and n_plan is not None:
        # the plan restated ("sermayesinin 45.000.000 TL'den 65.000.000 TL'ye artırılması nedeniyle ...") next to the
        # realised capital ("... 63.456.982 TL'ye artırılacak olup ... iptal edilecektir"): the realised one counts
        cands = [c for c in cands if not (c[1].startswith("R1") and abs(c[0] - n_plan) < 1)]
    # R2: cancelled part of the capital increase
    for m in R2.finditer(sonuc):
        n, z = num(m.group(1)), num(m.group(2))
        if n and z and z < n:
            cands.append((n - z, "R2 part of the capital increase cancelled", sonuc[max(0, m.start() - 30):m.end() + 30]))
    if not any(c[1].startswith("R2") for c in cands) and e_plan is not None and e_plan == 0:
        for m in R2_ANY.finditer(sonuc):
            n, z = num(m.group(1)), num(m.group(2))
            if n and z and z < n and n_plan and abs(n - n_plan) < 1:
                cands.append((n - z, "R2 part of an offer of new shares only cancelled", sonuc[max(0, m.start() - 30):m.end() + 30]))
    # R3: capital increase sold in full
    for m in R3.finditer(sonuc):
        n = num(m.group(1))
        if n and n_plan and abs(n - n_plan) < 1 and "iptal" not in sonuc[m.end():m.end() + 120]:
            cands.append((n, "R3 capital increase sold in full", sonuc[max(0, m.start() - 30):m.end() + 60]))
    # R4: shares sold against the plan
    if n_plan is not None and base and sold:
        if abs(sold - base) <= 0.005 * base:
            cands.append((n_plan, "R4 sold as planned", f"sold {sold:,.0f} = planned {base:,.0f}"))
        elif sold > base:
            src, q = additional_source(tssd, sold - base)
            add = sold - base
            rec["additional_sale"], rec["additional_source"] = add, src or "unknown"
            if src == "existing":
                cands.append((n_plan, "R4 additional sale from an existing shareholder", q))
            elif src == "new":
                cands.append((n_plan + add, "R4 additional sale by capital increase", q))
        else:
            rec["cancelled"] = base - sold
            if e_plan is not None and e_plan == 0:
                cands.append((sold, "R4 offer of new shares only, sold in part", f"sold {sold:,.0f} of {base:,.0f}"))
    vals = sorted({round(v) for v, _, _ in cands})
    rec["readings"] = " | ".join(f"{h}: {v:,.0f}" for v, h, _ in cands)
    rec["quote"] = next((q for _, h, q in cands if not h.startswith("R4 sold")), "")[:240]
    if not cands:
        rec["new_shares_realised"], rec["new_shares_realised__st"] = None, ""
        rec["notes"] = "realised new shares not settled by the documents" + (f" (planned new {n_plan:,.0f}, sold {sold:,.0f} of {base:,.0f})" if n_plan and sold and base else "")
    elif len(vals) == 1:
        v = float(vals[0])
        kinds = {h.split()[0] for _, h, _ in cands}
        st = "A" if len(kinds) >= 2 else ("B" if not (len(kinds) == 1 and "R4" in kinds and off.get("new_shares__st") == "A" and abs(v - (n_plan or -1)) < 1) else "A")
        rec["new_shares_realised"], rec["new_shares_realised__st"] = v, st
    else:
        rec["new_shares_realised"], rec["new_shares_realised__st"] = None, "X"
        rec["notes"] = "readings disagree: " + rec["readings"]
    if rec.get("new_shares_realised") is not None and cb is not None:
        rec["capital_after_realised"] = cb + rec["new_shares_realised"]
    rec["new_shares_planned"], rec["capital_after_planned"] = n_plan, ca_plan
    return rec


def run(codes: list[str] | None = None, show: bool = False) -> pd.DataFrame:
    off = pd.read_csv(OUT / "offer_wide.csv").set_index("code")
    res = pd.read_csv(OUT / "results_wide.csv").set_index("code")
    uni = docs.universe()
    if codes:
        uni = uni[uni.code.isin(codes)]
    recs = []
    for _, u in uni.iterrows():
        rec = one_ipo(u.code, off.loc[u.code] if u.code in off.index else pd.Series(dtype=object),
                      res.loc[u.code] if u.code in res.index else pd.Series(dtype=object))
        recs.append(rec)
        if show:
            print(rec)
    w = pd.DataFrame(recs)
    if not codes:
        w.to_csv(OUT / "realised_wide.csv", index=False, encoding="utf-8")
    return w


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    w = run(args.codes.split(",") if args.codes else None, args.show)
    st = w["new_shares_realised__st"].fillna("")
    print(f"IPOs: {len(w)}; realised new shares settled: {int(w.new_shares_realised.notna().sum())} (A {int((st == 'A').sum())}, B {int((st == 'B').sum())}); "
          f"withheld (readings disagree): {int((st == 'X').sum())}; not settled: {int((w.new_shares_realised.isna() & (st != 'X')).sum())}")
    dev = w[w.new_shares_realised.notna() & w.new_shares_planned.notna() & ((w.new_shares_realised - w.new_shares_planned).abs() >= 1)]
    print(f"realised differs from planned: {len(dev)}")
    if len(dev):
        print(dev[["code", "new_shares_planned", "new_shares_realised", "new_shares_realised__st", "readings"]].to_string(index=False, max_colwidth=120))


if __name__ == "__main__":
    main()
