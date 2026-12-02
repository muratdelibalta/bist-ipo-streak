"""Baseline results under the leakage-free validation of ANALYSIS_PLAN.md (see src/ipostreak/validation.py).

    uv run python scripts/run_baseline.py [--data data/dataset/v5/dataset_v5.csv] [--out results/baseline]

Runs every forecast of the plan on the information ladder (t0: O, t0: O+R, t1: O+D, t1: O+D+R; O is the plan's C+O), then the
plan's leakage control (the same pipeline with the targets permuted across IPOs, seed 0), prints every table and writes
per_ipo.csv, summary.csv, tests.csv, folds.csv and the same three files for the permuted run.
The notebook notebooks/baseline_validation.ipynb runs the same functions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from ipostreak import validation as V  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "dataset" / "v5" / "dataset_v5.csv"))
    ap.add_argument("--out", default=str(ROOT / "results" / "baseline"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200)
    data = Path(args.data)
    sha = hashlib.sha256(data.read_bytes()).hexdigest()
    df = V.prepare(pd.read_csv(data))
    print(f"data set: {data} ({len(df)} IPOs), sha256 {sha}")

    fl = []
    for when in ("t0", "t1"):
        for f in V.folds(df, when):
            fl.append({"when": when, "window": f.name, "n_train": len(f.train), "n_test": len(f.test), "training cut-off": f.cutoff})
    folds = pd.DataFrame(fl)
    print("\nvalidation windows\n", folds.to_string(index=False))
    folds.to_csv(out / "folds.csv", index=False)

    for tag, seed in (("", None), ("permuted_", 0)):
        print(f"\n===== {'real targets' if seed is None else 'leakage control: targets permuted (seed 0)'}")
        per = V.run(df, permute_seed=seed)
        s, t = V.summary(per), V.tests(per)
        per.to_csv(out / f"{tag}per_ipo.csv", index=False)
        s.to_csv(out / f"{tag}summary.csv", index=False)
        t.to_csv(out / f"{tag}tests.csv", index=False)
        print("\nmean RPS (lower is better) and RPSS relative to climatology\n", s.round(4).to_string(index=False))
        print("\npaired tests (difference A - B; negative = A better; listing-week cluster bootstrap, 5,000 draws)\n",
              t[["hypothesis", "A", "B", "diff", "ci_low", "ci_high", "p_boot"] + (["p_holm"] if "p_holm" in t else [])].round(4).to_string(index=False))
    (out / "run.json").write_text(json.dumps({"data": str(data), "sha256": sha, "n_ipos": len(df)}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
