"""Results of the progress report under the leakage-free validation of ANALYSIS_PLAN.md (src/ipostreak/validation.py),
logged to MLflow.

    uv run python scripts/run_baseline.py [--data data/dataset/v5/dataset_v5.csv] [--out results/baseline]

Runs every forecast on the information ladder (t0: O, t0: O+R, t1: O+D, t1: O+D+R; O is the plan's C+O): the reference
rules, the ordinal models, the classifiers, ENS and the small perceptron; then the plan's leakage control (the same
pipeline with the targets permuted across IPOs, seed 0). Prints every table and writes per_ipo.csv, summary.csv,
tests.csv, exploratory.csv, group_means.csv, brier.csv, folds.csv (and the permuted_ files) to --out.

MLflow (local SQLite store `mlflow.db` in the repository root, artifacts under `mlruns/`; both git-ignored), experiment
`progress_report_v5`: one parent run per execution with the data set's SHA-256, the code's SHA-256, the git commit and
whether the working tree had uncommitted changes, the validation design and every fixed hyper-parameter as parameters,
the primary and exploratory comparisons as metrics and every result file as an artifact; one nested run per forecast
and target kind (real, permuted) with the mean RPS, RPSS and Brier scores per information set and the RPS per window.
The parent run id is written to run.json, next to the numbers of the paper. View: `uv run mlflow ui --backend-store-uri
sqlite:///mlflow.db`. The notebook notebooks/baseline_validation.ipynb runs the same functions (without MLflow).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "4")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mlflow  # noqa: E402
import pandas as pd  # noqa: E402

from ipostreak import evaluation as ev  # noqa: E402
from ipostreak import models as M  # noqa: E402
from ipostreak import tracking as TR  # noqa: E402
from ipostreak import validation as V  # noqa: E402

EXPERIMENT = "progress_report_v5"
SET_KEY = {"t0: O": "t0_O", "t0: O+R": "t0_OR", "t1: O+D": "t1_OD", "t1: O+D+R": "t1_ODR"}


def group_of(forecast: str) -> str:
    if forecast in V.ORDINAL_GROUP:
        return "ordinal model"
    if forecast in V.CLASSIFIER_GROUP:
        return "classifier"
    if forecast == "ENS":
        return "ensemble (mean of the five ordinal models)"
    if forecast in V.EXTRA:
        return "small perceptron"
    return "reference rule"


def code_sha256() -> str:
    """File names and bytes of src/ipostreak/*.py and this script, sorted."""
    h = hashlib.sha256()
    for p in sorted(list((ROOT / "src" / "ipostreak").glob("*.py")) + [Path(__file__).resolve()]):
        h.update(p.relative_to(ROOT).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def git_state() -> tuple[str, bool]:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip())
        return head, dirty
    except (OSError, subprocess.CalledProcessError):
        return "unknown", True


def log_forecasts(per: pd.DataFrame, s: pd.DataFrame, b: pd.DataFrame, targets: str) -> None:
    """One nested run per forecast: mean RPS, RPSS and Brier scores per information set, RPS per window."""
    for forecast in sorted(per.forecast.unique()):
        with mlflow.start_run(run_name=f"{forecast} ({targets})", nested=True):
            mlflow.log_params({"forecast": forecast, "group": group_of(forecast), "targets": targets,
                               "hyper_parameters": json.dumps(M.FIXED_HP.get(forecast, {}), sort_keys=True)})
            m = {}
            for set_name, k in SET_KEY.items():
                row = s[(s.set == set_name) & (s.forecast == forecast)]
                if row.empty:
                    continue
                m[f"rps_{k}"] = row.RPS.iloc[0]
                m[f"rpss_vs_climatology_{k}"] = row["RPSS vs climatology"].iloc[0]
                br = b[(b.set == set_name) & (b.forecast == forecast)]
                m[f"brier_gt0_{k}"] = br.brier_gt0.iloc[0]
                m[f"brier_gt6_{k}"] = br.brier_gt6.iloc[0]
                for fold, v in per[(per.set == set_name) & (per.forecast == forecast)].groupby("fold").rps.mean().items():
                    m[f"rps_{k}_window_{fold}"] = v
            TR.log_metrics(m)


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

    TR.setup(EXPERIMENT)
    head, dirty = git_state()
    plan = ROOT / "ANALYSIS_PLAN.md"
    params = {
        "data_file": data.resolve().relative_to(ROOT).as_posix() if data.resolve().is_relative_to(ROOT) else str(data),
        "data_sha256": sha, "n_ipos": len(df), "n_warmup": int(V.warmup(df).sum()),
        "warmup_rule": f"fewer than {V.WARMUP_MIN_EARLIER} earlier IPOs at t0 or t0 < {V.SAMPLE_START} + {V.WARMUP_DAYS} days",
        "first_origin": V.FIRST_ORIGIN, "windows": "half-yearly, expanding training set, refit per window",
        "n_windows": int(folds[folds.when == "t0"].shape[0]), "n_test": int(folds[folds.when == "t0"].n_test.sum()),
        "training_rule": "class settled (close of 10th trading day) before the window's earliest decision time",
        "information_sets": list(V.LADDER), "ens_members": V.ENS_MEMBERS, "h3_families": V.FAMILIES, "classifiers": V.CLASSIFIERS,
        "extra": V.EXTRA, "references": list(V.REFERENCES.values()) + ["rule_demand", "demand_logit"],
        "log_columns": sorted(V.LOG_COLS), "fixed_hyper_parameters": M.FIXED_HP,
        "tuning": "none", "seed": 0, "bootstrap": "listing-week cluster bootstrap, 5000 draws", "score": "RPS (K = 5)",
    }
    tags = {"git_commit": head, "git_uncommitted_changes": str(dirty), "code_sha256": code_sha256(),
            "analysis_plan_sha256": hashlib.sha256(plan.read_bytes()).hexdigest() if plan.exists() else "missing"}
    with TR.run(f"v5 {sha[:8]}", params=params, tags=tags) as parent:
        for tag, seed in (("", None), ("permuted_", 0)):
            targets = "real" if seed is None else "permuted (seed 0)"
            print(f"\n===== {'real targets' if seed is None else 'leakage control: targets permuted (seed 0)'}")
            per = V.run(df, permute_seed=seed)
            s, t = V.summary(per), V.tests(per)
            per.to_csv(out / f"{tag}per_ipo.csv", index=False)
            s.to_csv(out / f"{tag}summary.csv", index=False)
            t.to_csv(out / f"{tag}tests.csv", index=False)
            print("\nmean RPS (lower is better) and RPSS relative to climatology\n", s.round(4).to_string(index=False))
            print("\npaired tests (difference A - B; negative = A better; listing-week cluster bootstrap, 5,000 draws)\n",
                  t[["hypothesis", "A", "B", "diff", "ci_low", "ci_high", "p_boot"] + (["p_holm"] if "p_holm" in t else [])].round(4).to_string(index=False))
            # the ordinal models against the classifiers (exploratory, fixed on 3 Dec 2026 before the first run)
            e, g = V.exploratory(per), V.group_means(per)
            e.to_csv(out / f"{tag}exploratory.csv", index=False)
            g.to_csv(out / f"{tag}group_means.csv")
            print("\nordinal models vs classifiers: mean RPS per group\n", g.round(4).to_string())
            print("\nexploratory comparisons at t1: O+D+R (Holm within the three)\n",
                  e[["A", "B", "diff", "ci_low", "ci_high", "p_boot", "p_holm"]].round(4).to_string(index=False))
            # Brier scores of P(streak > 0) and P(streak > 6): at least one limit-up close, at least seven
            P = per[[f"p{k}" for k in range(V.K)]].to_numpy()
            b = per[["set", "forecast"]].copy()
            b["brier_gt0"] = ev.brier_threshold(P, per.y.to_numpy(), 0)
            b["brier_gt6"] = ev.brier_threshold(P, per.y.to_numpy(), 2)
            b = b.groupby(["set", "forecast"], as_index=False)[["brier_gt0", "brier_gt6"]].mean()
            b.to_csv(out / f"{tag}brier.csv", index=False)

            log_forecasts(per, s, b, targets)
            pre = "" if seed is None else "permuted_"
            m = {}
            for name, r in (("h1", t.iloc[0]), ("h2", t.iloc[1])):
                m.update({f"{pre}{name}_diff": r["diff"], f"{pre}{name}_ci_low": r.ci_low, f"{pre}{name}_ci_high": r.ci_high,
                          f"{pre}{name}_p": r.p_boot})
            for i, r in e.reset_index(drop=True).iterrows():
                m.update({f"{pre}exploratory{i + 1}_diff": r["diff"], f"{pre}exploratory{i + 1}_p": r.p_boot,
                          f"{pre}exploratory{i + 1}_p_holm": r.p_holm})
            learned = s[s.forecast.isin(V.FAMILIES + V.CLASSIFIERS + V.EXTRA + ["ENS"])]
            m[f"{pre}max_rpss_learned"] = learned["RPSS vs climatology"].max()
            TR.log_metrics(m)
        (out / "run.json").write_text(json.dumps({"data": params["data_file"], "sha256": sha, "n_ipos": len(df),
                                                  "mlflow_experiment": EXPERIMENT, "mlflow_run_id": parent.info.run_id,
                                                  "mlflow_tracking_uri": "sqlite:///mlflow.db (repository root)",
                                                  "git_commit": head, "git_uncommitted_changes": dirty,
                                                  "code_sha256": tags["code_sha256"]}, indent=1), encoding="utf-8")
        for p in sorted(out.glob("*")):
            if p.is_file():
                mlflow.log_artifact(str(p), artifact_path="results")
        print(f"\nMLflow: experiment {EXPERIMENT}, parent run {parent.info.run_id}")


if __name__ == "__main__":
    main()
