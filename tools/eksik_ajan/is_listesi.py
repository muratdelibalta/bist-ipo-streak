"""Work list for the gap-assessment agents (2 Dec 2026). Not a build step: it reads the outputs of the last build.

For every (IPO, missing input) whose cause is "printed but not read", "withheld" or "unread scans", it writes one row
with the target period (fiscal year, balance-sheet date), the inputs already read for that IPO (so a value read by
hand comes from the same table column), the candidate pages found by qa_gaps, and the IPO's documents with their
t0 flag. Also a document list per IPO (docs.csv) used by sayfa.py.

    uv run python tools/eksik_ajan/is_listesi.py
Output: data/v4/verification/gap_agent/worklist.csv, docs.csv
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dataset_v4 import docs as D  # noqa: E402
from dataset_v4.common import OUT, read_pages  # noqa: E402

GA = ROOT / "data" / "v4" / "verification" / "gap_agent"
GA.mkdir(parents=True, exist_ok=True)

KEEP = ("input not read", "withheld", "input not on any read page")
FIN = ["x_fiscal_year", "x_balance_sheet_date", "x_revenue", "x_revenue_prev", "x_net_profit", "x_net_profit_prev",
       "x_operating_profit", "x_depreciation", "x_ebitda", "x_ebitda_src", "x_equity", "x_total_assets", "x_net_debt",
       "x_new_shares_nominal", "x_new_shares_realised", "x_capital_after_realised"]


def main() -> None:
    gl = pd.read_csv(OUT / "gaps_long.csv")
    gi = pd.read_csv(OUT / "gaps_inputs.csv")
    ds = pd.read_csv(OUT / "dataset_v4.csv").set_index("code")
    fw = pd.read_csv(OUT / "fin_wide_final.csv").set_index("code")
    g = gl[gl.cause.str.startswith(KEEP)].copy()
    g["inputs_missing"] = g.inputs_missing.fillna("check")
    rows = []
    for (code, inp, cause), grp in g.groupby(["code", "inputs_missing", "cause"]):
        for one in inp.split(";"):
            e = gi[(gi.code == code) & (gi.input == one)]
            ev = e.evidence.iloc[0] if len(e) else ""
            prob = e.reader_problems.iloc[0] if len(e) else ""
            cand = sorted(set(re.findall(r"\[(\w+) (\S+\.pdf) p(\d+)\]", str(ev))))
            r = {"code": code, "input": one, "cause": cause, "columns": ";".join(sorted(grp.column)),
                 "status": ";".join(sorted(set(grp.status.dropna()))),
                 "candidate_pages": " ".join(f"{f}:p{p}" for _, f, p in cand),
                 "reader_problems": prob}
            for c in FIN:
                r[c] = ds.at[code, c] if c in ds.columns else None
            for it in ("cash", "debt_short", "debt_short_ltpart", "debt_long"):
                r["x_" + it] = fw.at[code, it] if (code in fw.index and it in fw.columns) else None
            rows.append(r)
    w = pd.DataFrame(rows).drop_duplicates(["code", "input"])
    w.to_csv(GA / "worklist.csv", index=False, encoding="utf-8")
    # documents of these IPOs (all kinds; t0 flag as the readers use it)
    drows = []
    for code in sorted(w.code.unique()):
        for disc in D.index(code)["disclosures"]:
            t0ok = D.known_at_t0(code, disc)
            for f in disc.get("files", []):
                if not f["file"].lower().endswith(".pdf"):
                    continue
                pdf = ROOT / "data" / "raw" / "kap" / code / f["file"]
                pc = read_pages(code, f["file"].rsplit(".", 1)[0])
                drows.append({"code": code, "kind": disc["kind"], "file": f["file"], "publishDate": disc.get("publishDate"),
                              "known_at_t0": t0ok, "pdf_exists": pdf.exists(), "n_pages": pc["n_pages"] if pc else None,
                              "name": f.get("name"), "summary": disc.get("summary")})
    pd.DataFrame(drows).to_csv(GA / "docs.csv", index=False, encoding="utf-8")
    print(len(w), "gaps,", w.code.nunique(), "IPOs")
    print(w.groupby(["input", "cause"]).size().to_string())


if __name__ == "__main__":
    main()
