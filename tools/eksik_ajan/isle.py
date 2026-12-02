"""Enter the agreed gap readings into data/manual/fin_manual.csv (2 Dec 2026).

Takes data/v4/verification/gap_agent/agreed.csv (two independent readings, the same number; tools/eksik_ajan/
karsilastir.py) and resolved.csv (a disagreement settled by a third reading on the page image). Only financial items of
fin_manual.csv; rows held for a decision (column `hold`) are skipped unless their code+item is in RELEASE (checked by
hand: the hold came from a word in the notes, e.g. "USD bank", not from a currency or a short year). An existing
fin_manual row for the same code+item is never overwritten here (the corrections of existing values go through their
own double reading). Appends rows with status M, the document, page and both readers' notes shortened.

    uv run python tools/eksik_ajan/isle.py [--dry]
"""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
GA = ROOT / "data" / "v4" / "verification" / "gap_agent"
MAN = ROOT / "data" / "manual" / "fin_manual.csv"
ITEMS = {"revenue", "revenue_prev", "net_profit", "net_profit_prev", "operating_profit", "depreciation", "equity",
         "total_assets", "cash", "debt_short", "debt_short_ltpart", "debt_long"}
# checked by hand on 2 Dec 2026: BIGEN and GWIND lines as printed (leases inside, as the pipeline reads such lines; the
# hold was the word "USD bank"); OZYSR (the hold was "USD" for another EBITDA); PCILT (the hold was "pro forma": the
# readers used the audited set and explicitly not the pro forma); PENTA ltpart 0 in both currencies
RELEASE = {("BIGEN", "debt_short_ltpart"), ("BIGEN", "debt_long"), ("GWIND", "debt_short_ltpart"),
           ("OZYSR", "depreciation"), ("PCILT", "equity"), ("PENTA", "debt_short_ltpart")}


def short(s, n=180):
    s = "" if pd.isna(s) else str(s).replace("\n", " ")
    return s if len(s) <= n else s[: n - 3] + "..."


def main() -> None:
    dry = "--dry" in sys.argv
    ag = pd.read_csv(GA / "agreed.csv")
    rs = pd.read_csv(GA / "resolved.csv")
    man = pd.read_csv(MAN)
    have = set(zip(man.code, man["item"]))
    fw = pd.read_csv(ROOT / "data" / "v4" / "out" / "fin_wide_final.csv").set_index("code")
    new, skipped, corr = [], [], []
    for _, r in ag.iterrows():
        key = (r.code, r["item"])
        if r["item"] not in ITEMS:
            skipped.append((*key, "not a financial item"))
            continue
        if isinstance(r.hold, str) and r.hold and key not in RELEASE:
            skipped.append((*key, "held: " + r.hold))
            continue
        if r.verdict_a not in ("FOUND", "ZERO_LINE"):
            skipped.append((*key, f"verdict {r.verdict_a}: a correction of an existing value, handled separately"))
            continue
        if key in have:
            skipped.append((*key, "already in fin_manual.csv"))
            continue
        cur = fw.at[r.code, r["item"]] if (r.code in fw.index and r["item"] in fw.columns) else None
        if cur is not None and pd.notna(cur):
            if abs(float(cur) - float(r.value_a)) < 0.5:
                skipped.append((*key, "existing value confirmed"))
            else:
                skipped.append((*key, f"existing value {float(cur):,.0f} differs from the reading {float(r.value_a):,.0f}: correction list"))
                corr.append({"code": r.code, "item": r["item"], "current": cur, "read": r.value_a, "period": r.period,
                             "document": r.document, "page": r.page, "note_a": r.note_a, "note_b": r.note_b})
            continue
        unit = " (thousand-TL table x1000)" if "thousand" in str(r.unit_a) else ""
        new.append({"code": r.code, "item": r["item"], "value": float(r.value_a), "document": r.document, "unit": "1000" if unit else "",
                    "page": str(r.page).replace(".0", ""),
                    "note": f"gap agents 2 Dec 2026, two independent readings on the page image agree ({r.period}{unit}): "
                            f"'{short(r.row_label, 60)}'; A: {short(r.note_a)}; B: {short(r.note_b)}"})
        have.add(key)
    for _, r in rs.iterrows():
        key = (r.code, r["item"])
        if key in have:
            continue
        new.append({"code": r.code, "item": r["item"], "value": float(r.value), "document": r.document, "page": str(r.page),
                    "note": f"gap agents 2 Dec 2026 ({r.period}): {r.how}"})
        have.add(key)
    out = pd.DataFrame(new)
    pd.DataFrame(corr).to_csv(GA / "corrections_from_gaps.csv", index=False)
    print(f"new rows {len(out)}; skipped {len(skipped)}")
    for s in skipped:
        if not s[2].startswith("existing value confirmed"):
            print("  skip", *s)
    print("  existing values confirmed:", sum(s[2].startswith("existing value confirmed") for s in skipped))
    if not dry and len(out):
        pd.concat([man, out], ignore_index=True).to_csv(MAN, index=False, encoding="utf-8")
        print("written:", MAN)


if __name__ == "__main__":
    main()
