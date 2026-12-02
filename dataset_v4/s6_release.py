"""Step 6 - the released data set (v5): the columns of the v4 build that this project uses.

v4 is the complete data set (every IPO, every column collected). v5 keeps the columns used in the progress report and
the IISEC 2027 paper, as decided by the author without looking at the target. The decisions and their reasons are in
data/manual/v5_feature_selection.csv (column, block_v4, block_v5, decision, reason):
  keep       model input; block_v5 is its block in v5 (C and O are merged into one block O: offer and company, t0)
  reference  kept in the file but not a model input (class shares used by the reference forecasts)
  drop       not in v5
Identity, timing and target columns and the raw inputs x_* are kept. Adds `label_known_at`, the close of each IPO's
10th trading day (from then on its class is settled whatever the streak; the validation trains only on IPOs settled
before the decision time), so that the validation needs no exchange data.

Usage:  uv run python dataset_v4/s6_release.py [source_dir]     (default data/v4/out, the build's output; if it does
        not exist, the published data/dataset/v4_build22)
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
FEATURE_PREFIXES = ("o_", "c_", "d_", "r_")


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else (OUT if (OUT / "dataset_v4.csv").exists() else DATA / "dataset" / "v4_build22")
    sel = pd.read_csv(MANUAL / "v5_feature_selection.csv")
    bad = set(sel.decision) - {"keep", "reference", "drop"}
    if bad:
        raise SystemExit(f"v5_feature_selection.csv: unknown decisions {sorted(bad)}")
    d = pd.read_csv(src / "dataset_v4.csv")
    src_sha = hashlib.sha256((src / "dataset_v4.csv").read_bytes()).hexdigest()
    unknown = set(sel.column) - set(d.columns)
    undecided = [c for c in d.columns if c.startswith(FEATURE_PREFIXES) and c not in set(sel.column)]
    if unknown or undecided:
        raise SystemExit(f"v5_feature_selection.csv: unknown columns {sorted(unknown)}; feature columns without a decision {undecided}")
    drop = set(sel[sel.decision == "drop"].column)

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

    block = sel.set_index("column").block_v5
    cols = pd.read_csv(src / "dataset_v4_columns.csv")
    cols = cols[~cols.column.isin(drop)].copy()
    cols.insert(list(cols.columns).index("block") + 1, "block_v5", cols.column.map(block))
    cols.to_csv(REL / "dataset_v5_columns.csv", index=False, encoding="utf-8", lineterminator="\n")
    st = pd.read_csv(src / "dataset_v4_status.csv")
    st[[c for c in st.columns if c not in drop]].to_csv(REL / "dataset_v5_status.csv", index=False, encoding="utf-8", lineterminator="\n")
    g = pd.read_csv(src / "gaps_long.csv")
    g[~g.column.isin(drop)].to_csv(REL / "gaps_long.csv", index=False, encoding="utf-8", lineterminator="\n")
    shutil.copy2(src / "problems.csv", REL / "problems.csv")
    shutil.copy2(MANUAL / "v5_feature_selection.csv", REL / "feature_selection.csv")

    model = sel[sel.decision == "keep"]
    cod = [c for c in model.column if not c.startswith("r_")]
    print(f"source: {src.relative_to(ROOT).as_posix()}/dataset_v4.csv (sha256 {src_sha[:16]}...)")
    print(f"data set v5: {len(v5)} IPOs, {v5.shape[1]} columns ({len(drop)} dropped)")
    print("model inputs:", {b: int(n) for b, n in model.block_v5.value_counts().sort_index().items()},
          f"(R: {(model.block_v5 == 'R').sum() // 2} variables x t0/t1); reference-only columns: {(sel.decision == 'reference').sum()}")
    print(f"empty cells in the O/D model inputs: {int(v5[cod].isna().sum().sum())}")
    print(f"sha256 {digest}")


if __name__ == "__main__":
    main()
