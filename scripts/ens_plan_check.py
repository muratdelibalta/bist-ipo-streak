"""The plan's ENS (five ordinal models + random forest) against the ENS of the report (five ordinal models).

The analysis plan defined ENS as the equal-weight mean of six learned families, the random forest included; on
3 Dec 2026 the author made it the mean of the five ordinal models (docs/DEVIATIONS.md, E.15). This script fits
nothing: it averages the saved class probabilities of the six families in results/baseline/per_ipo.csv and repeats
the primary tests (H1, H2) and two secondary ones with both definitions, with the same cluster bootstrap.

    uv run python scripts/ens_plan_check.py [results/baseline]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ipostreak import evaluation as ev  # noqa: E402
from ipostreak import validation as V  # noqa: E402

P = ["p0", "p1", "p2", "p3", "p4"]
PLAN = "ENS (plan: 5 ordinal + RF)"


def plan_ens(per: pd.DataFrame) -> pd.DataFrame:
    """Per-IPO RPS of the plan's ENS, from the saved probabilities of its six members."""
    members = V.ORDINAL_GROUP + ["random_forest"]
    rows = []
    for s, g in per[per.forecast.isin(members)].groupby("set"):
        by = g.groupby("code")
        if not (by.size() == len(members)).all():
            raise ValueError(f"{s}: an IPO lacks a member forecast")
        pr, y = by[P].mean(), by.y.first()
        rows.append(pd.DataFrame({"set": s, "code": pr.index, "first_day": by.first_day.first().to_numpy(),
                                  "forecast": PLAN, "rps": ev.rps(pr.to_numpy(), y.to_numpy())}))
    return pd.concat(rows, ignore_index=True)


def main(res: Path) -> None:
    per = pd.read_csv(res / "per_ipo.csv")
    per = pd.concat([per[["set", "code", "first_day", "forecast", "rps"]], plan_ens(per)], ignore_index=True)
    sets = ["t0: O", "t0: O+R", "t1: O+D", "t1: O+D+R"]
    print("Mean RPS on the test IPOs")
    print(per[per.forecast.isin([PLAN, "ENS"])].pivot_table(index="forecast", columns="set", values="rps")[sets]
          .round(3).to_string())
    T1, T0 = "t1: O+D+R", "t0: O+R"
    print("\nPaired differences A - B (negative: A better), 95% interval, two-sided p (cluster bootstrap, 5,000 draws)")
    for ens in (PLAN, "ENS"):
        for lab, a, b in [("H1  t1 vs t0", (T1, ens), (T0, ens)),
                          ("H2  vs point-in-time rule", (T1, ens), (T1, "point-in-time recency rule")),
                          ("H3  vs demand logit", (T1, ens), (T1, "demand logit")),
                          ("H3  t1: O+D+R vs O+D", (T1, ens), ("t1: O+D", ens))]:
            r = V.paired(per, a, b)
            print(f"{ens:27s} {lab:27s} {r['diff']:+.3f} [{r['ci_low']:+.3f}, {r['ci_high']:+.3f}]  p {r['p_boot']:.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "baseline")
