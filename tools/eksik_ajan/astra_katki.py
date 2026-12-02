"""What the second model's data set (AIE683-paper/dataset_astra.csv, 2 Dec 2026 08:36) adds, after checking (2 Dec 2026).

A cell-by-cell comparison with data/v4/out/dataset_v4.csv (38 IPOs differ or are filled only by Astra) was checked
against the page images. Entered here into data/manual/fin_manual.csv (status M, document and page):

1. AHGAZ FY2021 income statement and depreciation. Our first reader held them back as AMBIGUOUS because the 2021 column
   is restated ("Yeniden düzenlenmiş") in the audited 30.06.2022 report; Astra read the same restated figures, and so
   did I on the page image (izahname_1086495_1 p9, cash flow p12). The restated column is the latest audited version
   known at t0 and the one the price report uses (ftr_1086510_1 p21, our reader's note); the pipeline takes such columns
   elsewhere too (FZLGY). Depreciation = the named cash-flow line "Amortisman ve itfa gideri ile ilgili düzeltmeler"
   91.011.727 (the right-of-use line 5.765.242 is separate), as everywhere in the data set.
2. LXGYO FY2025 depreciation 12.439.431 (izahname_1560469_1 p12, a low-resolution scan our reader called unreadable):
   OCR, Astra and my reading at zoom 5 agree, and the reconciliation block adds up to the printed total within 1 TL
   (12.439.431 + 396.663 - 66.081.589 + 101.275.820 - 100.368.173 = -52.337.848; printed -52.337.847); an "8" in
   place of the "3" would miss by 49 TL.
3. Period fields (x_fiscal_year, x_balance_sheet_date) of IPOs whose financial items were entered by hand: taken from
   the period of the manual rows themselves (one period per IPO and kind, checked); they equal Astra's where Astra has
   one. GLRMK's balance-sheet date 2024-12 was wrong: its balance-sheet values are those of 30.09.2024 (our gap readers
   and Astra). These fields are descriptive: no ratio uses them.

Rejected after checking (our value stays): PENTA (Astra used the USD table), PSGYO (Astra x1000), UNLU (Astra rounded
to thousands), CONSE equity (Astra's 207.186.687 is "Toplam Dönen Varlıklar"), ODINE equity (two readers: total
equity incl. NCI 690.741.867), FZLGY revenue 2021 (570.551.827 in three documents), GZNMI/SMRTG/MCARD (Astra kept an
older fiscal year; two period readers agree on ours), ONRYT founding 1980 (blind check of 1 Dec). Left for the user's
decision: BASGZ/KZBGY/BALSU demand multiple 1.0, YIGIT/BALSU founding year, PRDGS short first year, BETAE (TMS 29
basis), KLSER depreciation (only in the prospectus EBITDA table, no cash-flow statement), EBITDA stated vs computed
(ENSRI, GUNDG, ISKPL).

    uv run python tools/eksik_ajan/astra_katki.py [--dry]
"""

import re
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "data" / "manual" / "fin_manual.csv"
FLOW = ["revenue", "net_profit", "operating_profit", "depreciation"]
STOCK = ["equity", "total_assets", "cash", "debt_short", "debt_short_ltpart", "debt_long"]
NOTE_AHGAZ = ("Astra check 2 Dec 2026 (FY2021, restated column of the audited 30.06.2022 report, the latest audited version at "
              "t0 and the one the price report uses): read on the page image by our reader A (held as AMBIGUOUS for the "
              "restatement only), by Astra and by me; '{label}'")
VALUES = [
    ("AHGAZ", "revenue", 3700025016, "izahname_1086495_1.pdf", "9", "Hasılat"),
    ("AHGAZ", "revenue_prev", 2689962540, "izahname_1086495_1.pdf", "9", "Hasılat, 31 Aralık 2020"),
    ("AHGAZ", "net_profit", 154769296, "izahname_1086495_1.pdf", "9", "DÖNEM KARI (NCI 24.008.299 inside)"),
    ("AHGAZ", "operating_profit", 395344724, "izahname_1086495_1.pdf", "9", "Esas faaliyet karı"),
    ("AHGAZ", "depreciation", 91011727, "izahname_1086495_1.pdf", "12",
     "Amortisman ve itfa gideri ile ilgili düzeltmeler (right-of-use line 5.765.242 separate)"),
]


def period(note: str):
    m = re.search(r"\((FY\d{4}|\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4})", str(note))
    if not m:
        return None
    s = m.group(1)
    if s.startswith("FY"):
        return "fy", f"{s[2:]}-12"
    if "." in s:
        d, mo, y = s.split(".")
        return "bs_date", f"{y}-{mo}"
    return "bs_date", s[:7]


def main() -> None:
    dry = "--dry" in sys.argv
    man = pd.read_csv(MAN, dtype=str)
    have = set(zip(man.code, man["item"]))
    new = []
    for code, item, v, doc, page, label in VALUES:
        if (code, item) not in have:
            new.append({"code": code, "item": item, "value": str(float(v)), "document": doc, "page": page,
                        "note": NOTE_AHGAZ.format(label=label), "unit": ""})
    if ("LXGYO", "depreciation") not in have:
        new.append({"code": "LXGYO", "item": "depreciation", "value": "12439431.0", "document": "izahname_1560469_1.pdf", "page": "12",
                    "note": "Astra check 2 Dec 2026 (FY2025): 'Amortisman ve İtfa Gideri ile İlgili Düzeltmeler' 12.439.431 on a low-resolution "
                            "scan; OCR, Astra and my reading at zoom 5 agree; the reconciliation block adds up to the printed total "
                            "-52.337.847 within 1 TL (an 8 in place of the 3 would miss by 49 TL)", "unit": ""})
    out = pd.read_csv(ROOT / "data" / "v4" / "out" / "dataset_v4.csv").set_index("code")
    allrows = pd.concat([man, pd.DataFrame(new)], ignore_index=True)
    for code in sorted(set(allrows.code)):
        m = allrows[allrows.code == code]
        for key, items, col in (("fy", FLOW, "x_fiscal_year"), ("bs_date", STOCK, "x_balance_sheet_date")):
            if (code, key) in have:
                continue
            ps = {p[1] for p in (period(n) for n in m[m["item"].isin(items)].note) if p and p[0] == key}
            cur = out.at[code, col] if code in out.index else None
            if len(ps) != 1 or (pd.notna(cur) and (code, key) != ("GLRMK", "bs_date")):
                continue
            p = ps.pop()
            if pd.notna(cur) and str(cur) == p:
                continue
            new.append({"code": code, "item": key, "value": p, "document": "", "page": "",
                        "note": "PERIOD (Astra check 2 Dec 2026): the period of the manual rows of this IPO"
                                + (" (the 2024-12 shown before was wrong: the balance-sheet values are those of 30.09.2024)" if code == "GLRMK" else ""),
                        "unit": ""})
    df = pd.DataFrame(new)
    print(df[["code", "item", "value", "page"]].to_string())
    if not dry and len(df):
        shutil.copy2(MAN, MAN.with_name("fin_manual_before_astra_check.csv"))
        pd.concat([man, df], ignore_index=True).to_csv(MAN, index=False, encoding="utf-8")
        print("written:", MAN, len(df), "rows")


if __name__ == "__main__":
    main()
