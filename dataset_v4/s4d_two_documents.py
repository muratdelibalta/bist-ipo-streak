"""Step 4d - the company's figures from two documents: the price report (step 4, fin_wide.csv) and the audited
financial statements of the prospectus (step 4 with --source bdr, fin_wide_bdr.csv). Added 30 Nov 2026.

The price report copies the audited statements, so the same line of the same period must carry the same amount in
both. Per IPO and line:
  * both documents, same period, same amount (within the rounding of the coarser table) -> the amount, status "A2"
    (two documents agree; stronger than "A", which is two tables of one report);
  * both documents, same period, different amounts -> withheld ("X") and listed in fin_compare.csv; a misread digit,
    another table, another unit or a restated figure cannot be told apart without looking at the pages;
  * the documents give different periods -> the newer period that the listing-date rules of step 4 allow (each source
    applied them already) is taken, with its own status; the other source does not confirm it;
  * one document only -> its amount and status (B+, B, or A inside that document).
Flow lines follow the fiscal year (fy), stock lines the balance-sheet date (bs_date). The report's own EBITDA and net
debt come from the price report only.

Output: data/v4/out/fin_wide_final.csv (same columns as fin_wide.csv plus <item>__src), fin_compare.csv.
Run: uv run python dataset_v4/s4d_two_documents.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4.common import MANUAL, read_pages  # noqa: E402

OUT = ROOT / "data" / "v4" / "out"
PAGE_COL = {**{it: "is_page" for it in ("revenue", "revenue_prev", "gross_profit", "gross_profit_prev", "operating_profit",
                                        "operating_profit_prev", "net_profit", "net_profit_prev")},
            **{it: "bs_page" for it in ("total_assets", "equity", "cash", "debt_short", "debt_short_ltpart", "debt_long")},
            "depreciation": "depreciation_page"}
_MAIN: dict[tuple[str, str, int], str] = {}
RA: dict[tuple[str, str, str], set[float]] = {}          # price report: amounts read per (code, item, period)
RB: dict[tuple[str, str, str], set[float]] = {}          # audit report


def page_main(code: str, ref) -> str:
    """'text' (the PDF's own text layer) or 'ocr' for a page reference "file.pdf pN"; '' if unknown."""
    if not isinstance(ref, str) or " p" not in ref:
        return ""
    f, n = ref.rsplit(" p", 1)
    key = (code, f, int(n))
    if key not in _MAIN:
        doc = read_pages(code, f.rsplit(".", 1)[0]) or {"pages": []}
        _MAIN.update({(code, f, p["n"]): p.get("main", "") for p in doc["pages"]})
    return _MAIN.get(key, "")


def one_digit_apart(a: float, b: float) -> bool:
    """The same number of digits, one digit different: an OCR slip (CWENE: 1.383.577.476 for 1.383.677.476)."""
    x, y = str(int(round(abs(a)))), str(int(round(abs(b))))
    return len(x) == len(y) and sum(p != q for p, q in zip(x, y)) == 1 and (a < 0) == (b < 0)


def readings(name: str) -> dict[tuple[str, str, str], set[float]]:
    """Every amount the reader saw for (code, item, period), on any line of that item (fin_readings*.csv)."""
    p = OUT / name
    out: dict[tuple[str, str, str], set[float]] = {}
    if p.exists():
        r = pd.read_csv(p, usecols=["code", "item", "period", "value", "unit"])
        for x in r.itertuples():
            u = x.unit if isinstance(x.unit, float) and x.unit and not pd.isna(x.unit) else 1.0
            out.setdefault((x.code, x.item, str(x.period)), set()).add(float(x.value) * u)
    return out


def printed_in(vals: set[float], v: float) -> bool:
    return any(abs(v - w) <= max(10.0, 1e-7 * abs(v)) for w in vals)
FLOW = ("revenue", "revenue_prev", "gross_profit", "gross_profit_prev", "operating_profit", "operating_profit_prev",
        "net_profit", "net_profit_prev", "depreciation")
STOCK = ("total_assets", "equity", "cash", "debt_short", "debt_short_ltpart", "debt_long")


def num(x) -> float | None:
    return None if x is None or (isinstance(x, float) and pd.isna(x)) else float(x)


def unit_of(rec: pd.Series, item: str) -> float:
    u = num(rec.get(item + "__unit"))
    return 1.0 if not u else u


def main() -> None:
    ftr = pd.read_csv(OUT / "fin_wide.csv").set_index("code")
    p = OUT / "fin_wide_bdr.csv"
    bdr = pd.read_csv(p).set_index("code") if p.exists() else pd.DataFrame()
    final = ftr.copy()
    comp = []
    global RA, RB
    RA, RB = readings("fin_readings.csv"), readings("fin_readings_bdr.csv")
    for code in ftr.index.union(bdr.index):
        a = ftr.loc[code] if code in ftr.index else pd.Series(dtype=object)
        b = bdr.loc[code] if code in bdr.index else pd.Series(dtype=object)
        if code not in final.index:
            final.loc[code] = pd.Series(dtype=object)
        for items, per_key in ((FLOW, "fy"), (STOCK, "bs_date")):
            pa, pb = a.get(per_key), b.get(per_key)
            pa = pa if isinstance(pa, str) else None
            pb = pb if isinstance(pb, str) else None
            kept_older = False
            if pa and pb and pa != pb:
                use = "ftr" if pa > pb else "bdr"
                # the newer balance sheet must be read reliably: equity or total assets read once by OCR (status B) and
                # more than twice or less than half the other document's older figure is a misread page: the balance
                # sheet is withheld (REEDR, 1 Dec 2026: equity 12,554,286 read from a scan whose amounts stand one line
                # below their labels, against 1,294,860,652 three months earlier; the blind readers read 1,519,335,990)
                if per_key == "bs_date":
                    new, old = (a, b) if use == "ftr" else (b, a)
                    for it in ("equity", "total_assets"):
                        vn, vo = num(new.get(it)), num(old.get(it))
                        if (vn and vo and new.get(it + "__st") == "B" and vo > 0
                                and not 0.5 <= vn / vo <= 2.0):
                            kept_older = True              # (the name stays; the newer period is kept and withheld)
                            break
            else:
                use = None
            per = max(x for x in (pa, pb) if x) if (pa or pb) else None
            if use == "bdr" or (pa is None and pb):
                final.loc[code, per_key] = pb
                final.loc[code, "is_page" if per_key == "fy" else "bs_page"] = b.get("is_page" if per_key == "fy" else "bs_page")
            grp = []
            for it in items:
                va, vb = num(a.get(it)), num(b.get(it))
                sa, sb = a.get(it + "__st"), b.get(it + "__st")
                row = {"code": code, "item": it, "period_ftr": pa, "period_bdr": pb, "ftr": va, "bdr": vb, "st_ftr": sa, "st_bdr": sb}
                alt = None
                if use == "ftr" or (pb is None):
                    val, st, src = va, sa, "ftr" if va is not None else ""
                    row["outcome"] = "price report only" if vb is None or pb is None else "price report (newer period)"
                elif use == "bdr" or pa is None:
                    val, st, src = vb, sb, "bdr" if vb is not None else ""
                    row["outcome"] = "audit report only" if va is None or pa is None else "audit report (newer period)"
                elif va is not None and vb is not None:
                    # rounding of the coarser table, or a few liras (GRTRK: 421,752,496 and 421,752,492), is the same amount
                    tol = max(0.6 * max(unit_of(a, it), unit_of(b, it)) + 1.0, 10.0, 1e-7 * max(abs(va), abs(vb)))
                    if abs(va - vb) <= tol:
                        val, st, src = (vb if unit_of(b, it) <= unit_of(a, it) else va), "A2", "both"
                        row["outcome"] = "same in both"
                    else:
                        val, st, src = None, "X", "both"
                        row["outcome"] = "DIFFERENT: withheld"
                        # two disagreements that the documents themselves settle (1 Dec 2026):
                        # * one document prints the other's amount on another line of the same item and period: the
                        #   reader took a group line or a sub-line (KOTON: "Kısa Vadeli Borçlanmalar 2.238.204.736", the
                        #   group with leases, above "Kısa Vadeli Borçlanmalar 12 1.091.519.875", the price report's
                        #   line); both documents print that amount for the item -> it, "A2";
                        # * one digit apart, one reading from the PDF's own text layer, the other from OCR: the OCR slipped
                        #   (CWENE equity 1.383.677.476 in the audit report's text, 1.383.577.476 read in the scan).
                        base = it[:-5] if it.endswith("_prev") else it
                        per_it = pa if per_key == "bs_date" or not it.endswith("_prev") else f"{int(pa[:4]) - 1}{pa[4:]}"
                        in_b = printed_in(RB.get((code, base, per_it), set()), va)
                        in_a = printed_in(RA.get((code, base, per_it), set()), vb)
                        kinds = (page_main(code, a.get(PAGE_COL.get(it, ""))), page_main(code, b.get(PAGE_COL.get(it, ""))))
                        # applied below, unless one factor across the period's lines explains the disagreement
                        if in_b != in_a:
                            alt = ((va, "A2", "both") if in_b else (vb, "A2", "both"),
                                   "same in both: the audit report prints the price report's amount on another line of the item"
                                   if in_b else "same in both: the price report prints the audit report's amount on another line of the item")
                        elif one_digit_apart(va, vb) and sorted(kinds) == ["ocr", "text"]:
                            alt = ((va, sa, "ftr") if kinds[0] == "text" else (vb, sb, "bdr"),
                                   f"one digit apart: the {'price report' if kinds[0] == 'text' else 'audit report'}'s text layer kept")
                elif vb is not None:
                    val, st, src = vb, sb, "bdr"
                    row["outcome"] = "audit report only (not read in the price report)"
                else:
                    val, st, src = va, sa, "ftr" if va is not None else ""
                    row["outcome"] = "price report only (not read in the audit report)" if va is not None else "neither"
                if val is None and st != "X" and va is None and vb is None:
                    row["outcome"] = "neither"
                if sa == "X" and sb != "X" and vb is not None and st != "X":
                    row["outcome"] += " (price report withheld it)"
                if kept_older:
                    # the older balance sheet is not the latest one before the listing (the review of 1 Dec 2026): the
                    # balance sheet is withheld rather than taken from an older date
                    val, st, src = None, "X", ""
                    row["outcome"] = "newer balance sheet read once and far from the older one: withheld"
                grp.append({"it": it, "val": val, "st": st, "src": src, "row": row, "va": va, "vb": vb, "sa": sa, "sb": sb, "alt": alt})
            # disagreements that share one factor across the period's lines are not misreadings (1 Dec 2026):
            #   factor 1000 (or 1/1000) on two or more lines: one document's thousand-TL table was read as TL; the larger
            #   amounts are kept (ENTRA, RGYAS, VEYAS before the page-unit rule);
            #   one factor within 0.3 % on three or more lines, not 1: the same statements restated in another purchasing
            #   power (TMS 29; AHSGY x1.1506, BKRGY x0.9345); the larger amounts (the later purchasing power) are kept.
            diffs = [g for g in grp if g["row"]["outcome"].startswith("DIFFERENT") and g["va"] and g["vb"]]
            ratios = [g["va"] / g["vb"] for g in diffs]
            kind = ""
            if len(ratios) >= 2:
                med = sorted(ratios)[len(ratios) // 2]
                if all(abs(r / med - 1) <= 0.003 for r in ratios):
                    if abs(med - 1000) < 0.5 or abs(med - 0.001) < 5e-7:
                        kind = "unit"
                    elif len(ratios) >= 3 and not 0.995 <= med <= 1.005:
                        kind = "restated"
            if kind:
                take = "ftr" if abs(med) > 1 else "bdr"
                for g in diffs:
                    g["val"], g["st"], g["src"] = (g["va"], g["sa"], "ftr") if take == "ftr" else (g["vb"], g["sb"], "bdr")
                    g["row"]["outcome"] = (f"{'unit factor 1000' if kind == 'unit' else 'restated (factor %.4f)' % med}: "
                                           f"{'price report' if take == 'ftr' else 'audit report'} kept")
            else:
                for g in grp:
                    if g["alt"] and g["it"] != "depreciation" and g["row"]["outcome"].startswith("DIFFERENT"):
                        (g["val"], g["st"], g["src"]), g["row"]["outcome"] = g["alt"]
            for g in grp:
                if g["it"] == "depreciation" and g["row"]["outcome"].startswith("DIFFERENT") and g["vb"] is not None:
                    # EBITDA is defined with the depreciation line of the cash-flow statement: the audit report's (AKHAN:
                    # price report 6,023,216 from a partial line, audit report 112,775,376, in line with the reported EBITDA)
                    g["val"], g["st"], g["src"] = g["vb"], g["sb"], "bdr"
                    g["row"]["outcome"] = "DIFFERENT: the audit report's cash-flow line kept"
            for g in grp:
                it, val, st, src, row, sa = g["it"], g["val"], g["st"], g["src"], g["row"], g["sa"]
                final.loc[code, it] = val
                final.loc[code, it + "__st"] = st if (val is not None or st == "X") else (sa if isinstance(sa, str) else None)
                final.loc[code, it + "__src"] = src
                if src == "bdr":
                    final.loc[code, it + "__unit"] = b.get(it + "__unit")
                comp.append(row)
    # manual entries: a disagreement read on both pages and decided there (data/manual/fin_manual.csv: code, item, value,
    # document, page, note); status "M"
    man = MANUAL / "fin_manual.csv"
    if man.exists():
        for x in pd.read_csv(man, dtype={"value": str}).itertuples():
            if x.item in ("fy", "bs_date"):
                # the period of the values (2 Dec 2026): a later audited year or balance sheet among the t0 documents
                # that the reader missed (GZNMI, SMRTG, MCARD); the values of that period are manual rows too
                final.loc[x.code, x.item] = str(x.value)
                continue
            final.loc[x.code, x.item] = float(x.value)
            final.loc[x.code, x.item + "__st"] = "M"
            final.loc[x.code, x.item + "__src"] = "manual"
            # the value is always in liras; the optional column `unit` (2 Dec 2026) says the table it was read from was
            # printed in thousands (1000), so that step 5's unit test pairs it with the other items of that table
            u = getattr(x, "unit", None)
            final.loc[x.code, x.item + "__unit"] = float(u) if (u is not None and pd.notna(u) and str(u).strip()) else 1.0
            for r in comp:
                if r["code"] == x.code and r["item"] == x.item:
                    r["outcome"] = f"manual: {x.document} p{x.page}: {x.note}"
    final.reset_index().to_csv(OUT / "fin_wide_final.csv", index=False, encoding="utf-8")
    c = pd.DataFrame(comp)
    c.to_csv(OUT / "fin_compare.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(c[c.outcome != "neither"].groupby(["item", "outcome"]).size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    main()
