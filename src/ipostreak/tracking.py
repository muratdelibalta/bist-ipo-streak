"""MLflow helpers. The tracking store is a local file store under the repository (``mlruns/``), so the whole
history travels with the code. Every number in the paper's tables is written from a run and carries its run id.
"""

from __future__ import annotations

import json
import tempfile
from contextlib import contextmanager
from pathlib import Path

import mlflow
import pandas as pd

from .paths import MLRUNS, RESULTS, ROOT

DB_PATH = ROOT / "mlflow.db"


def tracking_uri() -> str:
    """SQLite tracking database in the repository root (MLflow 3 no longer accepts the plain file store)."""
    return "sqlite:///" + DB_PATH.resolve().as_posix()


def setup(experiment: str) -> str:
    mlflow.set_tracking_uri(tracking_uri())
    MLRUNS.mkdir(parents=True, exist_ok=True)
    if mlflow.get_experiment_by_name(experiment) is None:
        mlflow.create_experiment(experiment, artifact_location=(MLRUNS / experiment).resolve().as_uri())
    mlflow.set_experiment(experiment)
    return mlflow.get_tracking_uri()


@contextmanager
def run(name: str, params: dict | None = None, tags: dict | None = None):
    with mlflow.start_run(run_name=name) as r:
        if params:
            mlflow.log_params({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items()})
        if tags:
            mlflow.set_tags(tags)
        yield r


def log_metrics(metrics: dict, prefix: str = "", step: int | None = None) -> None:
    clean = {f"{prefix}{k}": float(v) for k, v in metrics.items() if v is not None and pd.notna(v)}
    mlflow.log_metrics(clean, step=step)


def log_frame(df: pd.DataFrame, name: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / name
        if name.endswith(".parquet"):
            df.to_parquet(p, index=False)
        else:
            df.to_csv(p, index=False, encoding="utf-8")
        mlflow.log_artifact(str(p))


def log_json(obj, name: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / name
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        mlflow.log_artifact(str(p))


def export_runs(experiment: str, path: Path | None = None) -> pd.DataFrame:
    """All runs of an experiment as a flat table (params, metrics, tags, run ids) for the paper appendix."""
    mlflow.set_tracking_uri(tracking_uri())
    exp = mlflow.get_experiment_by_name(experiment)
    df = mlflow.search_runs(experiment_ids=[exp.experiment_id]) if exp else pd.DataFrame()
    path = path or RESULTS / f"mlflow_runs_{experiment}.csv"
    df.to_csv(path, index=False, encoding="utf-8")
    return df


def provenance(permuted_seed: int | None = None) -> dict:
    """Hashes tagged on every run: the analysis plan (SHA-256 of the file bytes), the modelling table actually used
    (dataset.csv, or the label-permuted parquet of the leakage control) and the code (file names and bytes of
    src/ipostreak/*.py and scripts/*.py, sorted)."""
    import hashlib
    from .paths import PROCESSED, ROOT

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "missing"
    data = PROCESSED / (f"dataset_permuted_s{permuted_seed}.parquet" if permuted_seed is not None else "dataset.csv")
    h = hashlib.sha256()
    for p in sorted(list((ROOT / "src" / "ipostreak").glob("*.py")) + list((ROOT / "scripts").glob("*.py"))):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return {"analysis_plan_sha256": sha(ROOT / "ANALYSIS_PLAN.md"), "dataset_sha256": sha(data), "code_sha256": h.hexdigest()}
