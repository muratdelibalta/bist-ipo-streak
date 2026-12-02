"""Step 6 - the released data set (v5): the v4 build minus the columns dropped by the author's feature selection.

Reads data/v4/out (step 5) and data/manual/v5_feature_selection.csv (column, decision = keep | drop, reason; written
by hand, decided without looking at the target, see docs/DEVIATIONS.md). Adds `label_known_at`, the close of each IPO's
10th trading day (from then on its class is settled whatever the streak; the validation trains only on IPOs settled
before the decision time), so that the validation needs no exchange data. Columns used only by a reference forecast
(the point-in-time class shares r_pit_share_c*, r_pitall_share_c*) and the raw inputs x_* are kept.

Usage:  uv run python dataset_v4/s6_release.py
Output: data/dataset/v5/dataset_v5.csv, .parquet, .sha256, dataset_v5_columns.csv, dataset_v5_status.csv,
        gaps_long.csv, problems.csv, feature_selection.csv
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from dataset_v4.common import DATA, MANUAL, OUT  # noqa: E402

REL = DATA / "dataset" / "v5"


def main() -> None:
    sel = pd.read_csv(MANUAL / "v5_feature_selection.csv")
    drop = set(sel[sel.decision == "drop"].column)
    d = pd.read_csv(OUT / "dataset_v4.csv")
    unknown = drop - set(d.columns)
    if unknown:
        raise SystemExit(f"v5_feature_selection.csv names columns that do not exist: {sorted(unknown)}")
    from ipostreak import features
    panel = pd.read_parquet(DATA / "interim" / "bist_equity_panel.parquet", columns=["date", "volume_shares"])
    vol = panel.groupby("date").volume_shares.sum()
    cal = np.sort(vol[vol > 0].index.to_numpy())
    pos = list(d.columns).index("censored") + 1
    d.insert(pos, "label_known_at", features.class_known_date(d.first_day, cal).astype(str))
    v5 = d[[c for c in d.columns if c not in drop]]
    REL.mkdir(parents=True, exist_ok=True)
    v5.to_csv(REL / "dataset_v5.csv", index=False, encoding="utf-8", lineterminator="\n")
    v5.to_parquet(REL / "dataset_v5.parquet", index=False)
    digest = hashlib.sha256((REL / "dataset_v5.csv").read_bytes()).hexdigest()
    (REL / "dataset_v5.sha256").write_text(digest + "  dataset_v5.csv\n", encoding="utf-8")
    cols = pd.read_csv(OUT / "dataset_v4_columns.csv")
    cols[~cols.column.isin(drop)].to_csv(REL / "dataset_v5_columns.csv", index=False, encoding="utf-8")
    st = pd.read_csv(OUT / "dataset_v4_status.csv")
    st[[c for c in st.columns if c not in drop]].to_csv(REL / "dataset_v5_status.csv", index=False, encoding="utf-8")
    g = pd.read_csv(OUT / "gaps_long.csv")
    g[~g.column.isin(drop)].to_csv(REL / "gaps_long.csv", index=False, encoding="utf-8")
    shutil.copy2(OUT / "problems.csv", REL / "problems.csv")
    shutil.copy2(MANUAL / "v5_feature_selection.csv", REL / "feature_selection.csv")
    model_cols = [c for c in cols.column if c not in drop]
    print(f"data set v5: {len(v5)} IPOs, {v5.shape[1]} columns ({len(drop)} dropped: {sorted(drop)}); "
          f"C/O/D model columns {len(model_cols)}, empty cells {int(v5[model_cols].isna().sum().sum())}")
    print(f"sha256 {digest}")


if __name__ == "__main__":
    main()
