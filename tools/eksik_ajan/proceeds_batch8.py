"""Batch 8 of the use-of-proceeds coding (2 Dec 2026): the gaps.

Two new coders (A, B) coded the 24 IPOs whose proceeds columns were empty or withheld, independently, on the page
images (data/v4/verification/gap_agent/proceeds_gap_coding_a.csv, _b.csv). Only the EMPTY categories of the data set
are touched: for each such category where the two new codings agree within 2 points (the rule of step 3g), the
value goes into both manual coding files (A's value into proceeds_coding_a.csv, B's into _b.csv), so that step 3g
publishes their mean with status A. Categories already published are left as they are. A category on which the new
coders disagree stays as it was. The rows before the change are kept in proceeds_batches/replaced_by_batch8_*.csv.

A 0 written by both coders means: the passage names no use of that category, and any remainder without a share is
named and belongs to another category (rule 14 of proceeds_coding_rules.md).

    uv run python tools/eksik_ajan/proceeds_batch8.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
MAN = ROOT / "data" / "manual"
GA = ROOT / "data" / "v4" / "verification" / "gap_agent"
CATS = {"o_proceeds_invest_pct": "invest_pct", "o_proceeds_debt_pct": "debt_pct", "o_proceeds_wc_pct": "wc_pct"}


def main() -> None:
    gap = pd.read_csv(GA / "proceeds_batch.csv")
    na = pd.read_csv(GA / "proceeds_gap_coding_a.csv").set_index("code")
    nb = pd.read_csv(GA / "proceeds_gap_coding_b.csv").set_index("code")
    fa, fb = pd.read_csv(MAN / "proceeds_coding_a.csv"), pd.read_csv(MAN / "proceeds_coding_b.csv")
    (MAN / "proceeds_batches").mkdir(exist_ok=True)
    fa[fa.code.isin(gap.code)].to_csv(MAN / "proceeds_batches" / "replaced_by_batch8_coding_a.csv", index=False)
    fb[fb.code.isin(gap.code)].to_csv(MAN / "proceeds_batches" / "replaced_by_batch8_coding_b.csv", index=False)
    na.reset_index().to_csv(MAN / "proceeds_batches" / "coding_a_batch8.csv", index=False)
    nb.reset_index().to_csv(MAN / "proceeds_batches" / "coding_b_batch8.csv", index=False)
    log = []
    for _, g in gap.iterrows():
        code = g.code
        for col in str(g["columns"]).split(";"):
            cat = CATS[col]
            va, vb = na.at[code, cat], nb.at[code, cat]
            if pd.isna(va) or pd.isna(vb) or abs(float(va) - float(vb)) > 2.0:
                log.append((code, cat, va, vb, "not filled (new coders disagree or no share)"))
                continue
            for f, v, new in ((fa, va, na), (fb, vb, nb)):
                if code not in set(f.code):
                    f.loc[len(f)] = {"code": code}
                i = f.index[f.code == code][0]
                f.at[i, cat] = float(v)
                f.at[i, "note"] = (str(f.at[i, "note"]) if pd.notna(f.at[i, "note"]) else "") + \
                    f" | batch 8 (2 Dec 2026, gap coders): {cat} {float(v):g} from {new.at[code, 'file']} p{new.at[code, 'page']}"
            log.append((code, cat, va, vb, "filled"))
    fa.to_csv(MAN / "proceeds_coding_a.csv", index=False, encoding="utf-8")
    fb.to_csv(MAN / "proceeds_coding_b.csv", index=False, encoding="utf-8")
    out = pd.DataFrame(log, columns=["code", "category", "coder_a", "coder_b", "outcome"])
    out.to_csv(GA / "proceeds_batch8_log.csv", index=False)
    print(out.to_string())


if __name__ == "__main__":
    main()
