"""Coverage of block C against what could be read at all: for every IPO, is there a price report, is it in the page
cache, and did step 4 find a balance sheet and an income statement in it? Separates "the report was not read yet"
from "the report was read and holds no usable statement".

Usage:  uv run python dataset_v4/qa_coverage.py
Output: data/v4/out/c_coverage.csv (one row per IPO), data/v4/out/c_coverage.json (counts)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, PAGES, read_pages  # noqa: E402


def main() -> None:
    w = pd.read_csv(OUT / "fin_wide.csv").set_index("code")
    rows = []
    for _, u in docs.universe().iterrows():
        names = [(f["file"] if isinstance(f, dict) else f) for d in docs.index(u.code)["disclosures"] if d["kind"] == "ftr" for f in d.get("files", [])]
        names = [n for n in names if n.lower().endswith(".pdf")]
        cached, pages, scanned = 0, 0, 0
        for n in names:
            if (PAGES / u.code / (Path(n).stem + ".json.gz")).exists():
                cached += 1
                d = read_pages(u.code, Path(n).stem)
                pages += d["n_pages"]
                scanned += sum(p["main"] == "ocr" for p in d["pages"])
        r = w.loc[u.code] if u.code in w.index else None

        def has(k: str) -> bool:
            return r is not None and pd.notna(r.get(k))
        state = "no price report" if not names else ("read" if cached == len(names) else ("partly read" if cached else "not read yet"))
        rows.append({"code": u.code, "first_day": str(u.first_day)[:10], "report_files": len(names), "files_cached": cached, "pages": pages,
                     "scanned_pages": scanned, "state": state, "tables": int(r.n_tables) if r is not None else 0,
                     "balance_sheet": has("equity"), "income_statement": has("revenue"), "ebitda": has("ebitda"), "discount": has("discount_pct"),
                     "bs_date": r.get("bs_date") if r is not None else None, "fiscal_year": r.get("fy") if r is not None else None,
                     "notes": (str(r.get("notes")) if has("notes") else "")})
    d = pd.DataFrame(rows)
    d.to_csv(OUT / "c_coverage.csv", index=False, encoding="utf-8")
    out = {"n": len(d)}
    for state, g in d.groupby("state"):
        out[state] = {"ipos": int(len(g)), "balance_sheet": int(g.balance_sheet.sum()), "income_statement": int(g.income_statement.sum()),
                      "both": int((g.balance_sheet & g.income_statement).sum()), "neither": int((~g.balance_sheet & ~g.income_statement).sum()),
                      "ebitda": int(g.ebitda.sum()), "discount": int(g.discount.sum()), "no_statement_row_at_all": int((g.tables == 0).sum()),
                      "pages": int(g.pages.sum()), "scanned_pages": int(g.scanned_pages.sum())}
    (OUT / "c_coverage.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    main()
