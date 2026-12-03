"""Step 4 — build the IPO universe from first-trading-day rows and the KAP disclosure index.

Inputs : data/interim/bist_first_days.csv (step 3), data/interim/kap_index.csv (step 2),
         data/manual/universe_overrides.csv (optional: code, decision[include|exclude], reason, tssd_index, ...)
Outputs: data/interim/universe_auto.csv  (all candidates with match scores)
         data/processed/universe.csv     (included IPOs after overrides)
         results/universe_review.md      (what needs a human look: unmatched or low-score candidates)

Usage:
    uv run python scripts/04_build_universe.py [--since 2021-01-01]
"""

from __future__ import annotations

import argparse
import logging

import pandas as pd

from ipostreak.paths import DATA, INTERIM, LOGS, PROCESSED, RESULTS
from ipostreak.universe import build_universe


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2021-01-01")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "04_universe.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    first = pd.read_csv(INTERIM / "bist_first_days.csv", parse_dates=["date"])
    first = first[(first.date >= args.since) & first.is_new_code].copy()
    idx = pd.read_csv(INTERIM / "kap_index.csv", parse_dates=["publish_ts"])
    uni = build_universe(first, idx, min_score=0.6)
    uni.to_csv(INTERIM / "universe_auto.csv", index=False, encoding="utf-8")

    # Rule: a new code is an IPO only if an SPK-approved offering document (sale announcement, prospectus,
    # price report or Borsa Istanbul primary-market announcement) was published on KAP in the 75 days before
    # the first trading day. New codes without one are market transfers, renamings, demergers or re-listings.
    manual_path = DATA / "manual" / "universe_overrides.csv"
    decisions = {}
    if manual_path.exists():
        ov = pd.read_csv(manual_path, dtype=str).fillna("")
        for _, r in ov.iterrows():
            decisions[r.code] = r
    uni["decision"] = uni.apply(lambda r: (decisions[r.code].decision if r.code in decisions
                                           else ("include" if r.has_offering_doc else "exclude_no_offering_doc")), axis=1)
    for code, r in decisions.items():  # manual fixes of disclosure indices
        for col in ("tssd_index", "ftr_index", "izahname_index", "birincil_index", "sonuc_index", "name_kap"):
            # only columns of the universe table; disclosure indices are numeric there (pandas >= 3 refuses a string;
            # 3 Dec 2026, first override with indices: HATSN)
            if col in r and col in uni.columns and str(r[col]).strip():
                uni.loc[uni.code == code, col] = float(r[col]) if col.endswith("_index") else r[col]
    inc = uni[uni.decision == "include"].sort_values("first_day")
    inc.to_csv(PROCESSED / "universe.csv", index=False, encoding="utf-8")

    rev = uni[uni.decision == "exclude_no_offering_doc"]
    weak = inc[(inc.tssd_score < 1) & (inc.izahname_score < 1) & (inc.ftr_score < 1)]
    lines = ["# Universe construction report", "",
             f"New equity codes since {args.since}: {len(uni)}; included as IPOs: {len(inc)}; "
             f"excluded (no offering document on KAP within 75 days): {len(rev)}; manual overrides: {len(decisions)}", "",
             "## Excluded new codes (not IPOs: market transfers, renamings, demergers, re-listings)", "",
             "| code | bulletin name | first day | ref. price | best tssd score | best izahname score |", "|---|---|---|---|---|---|"]
    for _, r in rev.iterrows():
        lines.append(f"| {r.code} | {r.name_bist} | {r.first_day} | {r.ipo_price} | {r.tssd_score} | {r.izahname_score} |")
    lines += ["", "## Included IPOs matched by company name only (no ticker in the disclosure): verify", "",
              "| code | bulletin name | first day | tssd | izahname | ftr | matched text |", "|---|---|---|---|---|---|---|"]
    for _, r in weak.iterrows():
        lines.append(f"| {r.code} | {r.name_bist} | {r.first_day} | {r.tssd_score} | {r.izahname_score} | {r.ftr_score} | {str(r.get('name_kap', ''))[:60]} |")
    (RESULTS / "universe_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    logging.info("universe: %d included, %d excluded (no offering doc), %d name-only matches to verify",
                 len(inc), len(rev), len(weak))
    logging.info("per year: %s", inc.first_day.str[:4].value_counts().sort_index().to_dict())


if __name__ == "__main__":
    main()
