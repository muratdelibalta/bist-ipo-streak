"""Step 3 — build the equity panel from the downloaded bulletins and list first-trading-day rows.

Reads every ``thb`` (trading) and ``thm`` (price limit) zip under data/raw/bist, keeps ordinary equity
rows (codes ending in ``.E``), converts numbers and merges the two bulletins on (date, code).

Outputs
  data/interim/bist_equity_panel.parquet   one row per share and trading day (all shares, 2020-12 .. today)
  data/interim/bist_first_days.csv         shares whose row has an EMPTY previous close = first trading day
                                           candidates for the IPO universe (checked against KAP in step 5)

Usage:
    uv run python scripts/03_build_bist_panel.py
"""

from __future__ import annotations

import logging

import pandas as pd

from ipostreak import bist
from ipostreak.paths import INTERIM, LOGS


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "03_bist_panel.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    panel = bist.build_equity_panel()
    logging.info("panel: %d rows, %d shares, %s .. %s", len(panel), panel.code.nunique(),
                 panel.date.min().date(), panel.date.max().date())
    panel.to_parquet(INTERIM / "bist_equity_panel.parquet", index=False)

    # first trading day: previous close is empty in the trading bulletin
    first = panel[panel.prev_close.isna()].copy()
    # a share can have several such rows (e.g. after a long suspension); keep the earliest per code
    first = first.sort_values("date").drop_duplicates("code", keep="first")
    # days the code was present before (if any) -> a true new listing has none
    earliest = panel.groupby("code").date.min().rename("earliest_in_panel")
    first = first.merge(earliest, on="code")
    first["is_new_code"] = first.date == first.earliest_in_panel
    cols = ["code", "name", "date", "market", "method", "reference_price", "lower_limit", "upper_limit", "open",
            "low", "high", "close", "best_bid", "best_ask", "volume_tl", "volume_shares", "gross_settlement",
            "halt", "is_new_code", "earliest_in_panel"]
    first = first[[c for c in cols if c in first.columns]].sort_values("date")
    first.to_csv(INTERIM / "bist_first_days.csv", index=False, encoding="utf-8")
    logging.info("first-day rows: %d (new codes: %d)", len(first), int(first.is_new_code.sum()))


if __name__ == "__main__":
    main()
