"""Blind list for the second reader (2 Dec 2026): from a first reader's CSV (readA_batchK.csv), the rows with a value
(FOUND, ZERO_LINE, WRONG_INPUT, CORRECT_INPUTS with a value) WITHOUT the value, so that the second reader reads it
again on the page without seeing the first reading.

    uv run python tools/eksik_ajan/b_listesi.py K
Output: data/v4/verification/gap_agent/blind_batchK.csv (code, input, item, period, document, page, unit_hint)
"""

import sys
from pathlib import Path

import pandas as pd

GA = Path(__file__).resolve().parents[2] / "data" / "v4" / "verification" / "gap_agent"

k = sys.argv[1]
a = pd.read_csv(GA / f"readA_batch{k}.csv")
a = a[a.value.notna() & (a.value.astype(str).str.strip() != "")]
b = a[["code", "input", "item", "period", "document", "page"]].copy()
b["unit_hint"] = a["unit"].where(a["unit"].astype(str).str.contains("thousand", na=False), "")
b.to_csv(GA / f"blind_batch{k}.csv", index=False)
print(len(b), "rows")
