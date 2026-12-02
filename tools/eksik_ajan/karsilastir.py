"""Compare the first (A) and the blind second (B) readings of the gap agents (2 Dec 2026).

A value is AGREED when both readers give the same number (to the lira; a thousands table: the same thousands) for the
same IPO, item and period, A's verdict is FOUND or ZERO_LINE and B's FOUND, ZERO_LINE or FOUND_ELSEWHERE. A "-"
read as 0 by one reader and as ZERO_LINE by the other counts as the same 0.

Some agreed values are still NOT taken automatically (they need a decision; column `hold`):
  - revenue 0 (a "-" in the revenue line: margin and growth are then undefined, not 0);
  - realised new shares (the result announcements do not split new and existing shares; the readers deduced them);
  - a note that says the period is a short first fiscal year, a pro forma, or another currency.

    uv run python tools/eksik_ajan/karsilastir.py 2 3 4 5 6 [1]
Output: data/v4/verification/gap_agent/agreed.csv, disagreed.csv
"""

import re
import sys
from pathlib import Path

import pandas as pd

GA = Path(__file__).resolve().parents[2] / "data" / "v4" / "verification" / "gap_agent"
OK_A = {"FOUND", "ZERO_LINE"}
OK_B = {"FOUND", "ZERO_LINE", "FOUND_ELSEWHERE"}
HOLD_NOTE = re.compile(r"short (first )?(fiscal|period|year)|pro ?forma|usd|dollar|eur\b", re.I)


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


agreed, dis = [], []
for k in sys.argv[1:]:
    a = pd.read_csv(GA / f"readA_batch{k}.csv", dtype=str)
    pb = GA / f"readB_batch{k}.csv"
    if not pb.exists():
        print(f"batch {k}: no second reading yet")
        continue
    b = pd.read_csv(pb, dtype=str)
    a = a[a.value.notna() & (a.value.str.strip() != "")]
    for _, ra in a.iterrows():
        m = b[(b.code == ra.code) & (b["item"] == ra["item"]) & (b.period.astype(str) == str(ra.period))]
        if m.empty:
            m = b[(b.code == ra.code) & (b["item"] == ra["item"])]
        rec = {"batch": k, "code": ra.code, "input": ra.input, "item": ra["item"], "period": ra.period,
               "value_a": ra.value, "verdict_a": ra.verdict, "unit_a": ra.unit, "document": ra.document, "page": ra.page,
               "row_label": ra.row_label, "note_a": ra.note}
        if m.empty:
            rec.update(value_b=None, verdict_b="not read by B", note_b="")
            dis.append(rec)
            continue
        rb = m.iloc[0]
        rec.update(value_b=rb.value, verdict_b=rb.verdict, unit_b=rb.unit, document_b=rb.document, page_b=rb.page, note_b=rb.note)
        va, vb = num(ra.value), num(rb.value)
        same = va is not None and vb is not None and abs(va - vb) < 0.5
        if same and ra.verdict in OK_A and rb.verdict in OK_B:
            hold = ""
            if ra["item"] in ("revenue", "revenue_prev") and va == 0:
                hold = "revenue 0 ('-'): margin and growth undefined"
            elif ra["item"] in ("new_shares_realised",):
                hold = "realised shares deduced, not printed"
            elif HOLD_NOTE.search(str(ra.note) + " " + str(rb.note)):
                hold = "note: short first year / pro forma / currency"
            rec["hold"] = hold
            agreed.append(rec)
        else:
            dis.append(rec)
ag, di = pd.DataFrame(agreed), pd.DataFrame(dis)
ag.to_csv(GA / "agreed.csv", index=False)
di.to_csv(GA / "disagreed.csv", index=False)
print(f"agreed {len(ag)} (of which held {int((ag.hold != '').sum()) if len(ag) else 0}), disagreed {len(di)}")
if len(di):
    print(di[["code", "item", "period", "value_a", "verdict_a", "value_b", "verdict_b"]].to_string())
if len(ag):
    print(ag[ag.hold != ""][["code", "item", "value_a", "hold"]].to_string())
