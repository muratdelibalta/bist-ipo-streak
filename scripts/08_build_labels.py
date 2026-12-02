"""Step 8 — limit-up streak labels for every IPO in the universe, from the bulletin panel.

Usage:
    uv run python scripts/08_build_labels.py [--max-days 60]
Outputs: data/processed/labels.csv  (code, first_day, streak, censored, locked_days, classes, ...)
         data/processed/ipo_daily.parquet (the first ``max_days`` trading days of every IPO: audit trail)
         results/label_summary.md    (yearly distribution of streaks and classes)
"""

from __future__ import annotations

import argparse
import logging

import pandas as pd

from ipostreak import labels
from ipostreak.paths import INTERIM, LOGS, PROCESSED, RESULTS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-days", type=int, default=60)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "08_labels.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    panel = pd.read_parquet(INTERIM / "bist_equity_panel.parquet")
    uni = pd.read_csv(PROCESSED / "universe.csv", parse_dates=["first_day"])
    results, daily = [], []
    for _, u in uni.iterrows():
        r = labels.streak_for(panel, u.code, u.first_day, ipo_price=u.ipo_price if pd.notna(u.ipo_price) else None,
                              max_days=args.max_days)
        results.append(r)
        g = panel[(panel.code == u.code) & (panel.date >= u.first_day)].sort_values("date").head(args.max_days).copy()
        g["day_no"] = range(1, len(g) + 1)
        g["limit_up_close"] = g.apply(labels.is_limit_up, axis=1)
        daily.append(g)
    lab = labels.to_frame(results)
    lab.to_csv(PROCESSED / "labels.csv", index=False, encoding="utf-8")
    pd.concat(daily, ignore_index=True).to_parquet(PROCESSED / "ipo_daily.parquet", index=False)

    lab["year"] = pd.to_datetime(lab.first_day).dt.year
    summ = lab.groupby("year").agg(n=("code", "size"), day1_limit=("streak", lambda s: int((s >= 1).sum())),
                                   ge5=("streak", lambda s: int((s >= 5).sum())), ge10=("streak", lambda s: int((s >= 10).sum())),
                                   mean=("streak", "mean"), median=("streak", "median"), max=("streak", "max"),
                                   censored=("censored", "sum"))
    cls = pd.crosstab(lab.year, lab.streak_class_name)
    lines = ["# Limit-up streak labels", "", f"IPOs: {len(lab)}; censored (still at the limit at data end): {int(lab.censored.sum())}",
             "", "## By listing year", "", summ.round(2).to_markdown(), "", "## Class distribution by year", "", cls.to_markdown()]
    (RESULTS / "label_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    logging.info("labels for %d IPOs; mean streak %.2f; censored %d", len(lab), lab.streak.mean(), int(lab.censored.sum()))
    print(summ.round(2).to_string())


if __name__ == "__main__":
    main()
