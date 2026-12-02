"""Leakage-free validation of the forecasts of ANALYSIS_PLAN.md on the data set (v5).

One function call runs every forecast of the plan at both decision times and returns one row per test IPO, forecast
and information set, so that the script (`scripts/run_baseline.py`) and the notebook (`notebooks/baseline_validation.ipynb`)
show exactly the same numbers.

Design (plan sections 2-5; deviations in docs/DEVIATIONS.md):
- Rolling origin, expanding window, test windows of half a year from 2023-01-01 by the first trading day; IPOs listed
  on the same day are always in the same window.
- A training IPO must have its class settled (close of its 10th trading day, column `label_known_at`) before the
  EARLIEST decision time (t0 or t1) of the window's test IPOs: nothing the forecaster could not have known enters.
- Per window, fitted on the training rows only: the 30 % sparse-feature rule, imputation and scaling (inside each model),
  the demand terciles of the demand rule.
- Values outside the data set's plausibility bounds are treated as missing in the model (the plan's rule), although
  the data set publishes the ones verified on the page.
- Fixed hyper-parameters (`models.FIXED_HP`), no tuning; seed 0.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import evaluation as ev
from . import models as M

K = 5
BOUNDS_CLASSES = (0, 3, 6, 9)
FIRST_ORIGIN = "2023-01-01"

# ---- the features of each block (v5 column selection; one place to change it)
O_COLS = ["o_price", "o_offer_size_tl", "o_free_float_pct", "o_share_existing_pct", "o_has_additional_sale",
          "o_valuation_discount_pct", "o_price_stabilisation", "o_proceeds_invest_pct", "o_proceeds_debt_pct",
          "o_proceeds_wc_pct", "o_lead_ipos_365d"]
C_COLS = ["c_firm_age_years", "c_mcap_tl", "c_profit_margin_pct", "c_revenue_growth_pct", "c_roe_pct",
          "c_equity_to_assets_pct", "c_pe", "c_ev_ebitda", "c_pb", "c_netdebt_ebitda", "c_peg"]
D_COLS = ["d_participants", "d_participants_retail", "d_demand_multiple", "d_demand_multiple_retail",
          "d_demand_multiple_inst", "d_alloc_retail_pct", "d_pe_post", "d_pb_post"]
R_COLS = ["r_n_ipos_90d", "r_n_ipos_30d", "r_last10_mean_obs_streak", "r_n_running_streaks", "r_days_since_last_ipo",
          "r_mkt_ret_20d", "r_mkt_vol_20d", "r_n_scheduled_offerings", "r_regime_equal_alloc"]
# heavy-tailed positive amounts and counts enter as log(1 + x) (sign kept); fixed before any model was run
LOG_COLS = {"o_price", "o_offer_size_tl", "o_lead_ipos_365d", "c_firm_age_years", "c_mcap_tl", "c_pe", "c_pb",
            "c_ev_ebitda", "c_peg", "d_participants", "d_participants_retail", "d_demand_multiple",
            "d_demand_multiple_retail", "d_demand_multiple_inst", "d_pe_post", "d_pb_post"}
# the data set's plausibility bounds (dataset_v4/s5_assemble.BOUNDS); outside -> missing in the model
DATA_BOUNDS = {"c_peg": (0.0005, 100), "c_pe": (0.2, 1000), "c_pb": (0.02, 500), "c_ev_ebitda": (0.2, 1000),
               "d_pe_post": (0.2, 1000), "d_pb_post": (0.02, 500), "c_netdebt_ebitda": (-100, 200),
               "c_profit_margin_pct": (-1000, 1000), "c_revenue_growth_pct": (-100, 5000), "c_roe_pct": (-1000, 2000),
               "c_equity_to_assets_pct": (-200, 100.5), "o_free_float_pct": (1, 100), "o_share_existing_pct": (0, 100),
               "o_valuation_discount_pct": (0, 60), "d_alloc_retail_pct": (0, 100), "d_demand_multiple": (0.01, 2000)}

LADDER = {  # information set -> (decision time, blocks)
    "t0: C+O": ("t0", "CO"), "t0: C+O+R": ("t0", "COR"), "t1: C+O+D": ("t1", "COD"), "t1: C+O+D+R": ("t1", "CODR")}
FAMILIES = ["ordinal_logit", "threshold_logit", "stacked_gbm", "hazard_logit", "hurdle_nb", "random_forest"]
EXTRA = ["mlp"]                                  # course coverage, not in ENS
REFERENCES = {"most frequent class": "rule_mode", "climatology": "rule_all", "last-10 rule": "rule_recent",
              "point-in-time recency rule": "rule_recent_pit"}
DEMAND_COL = "x_log_participants_per_mn_tl"


def prepare(df: pd.DataFrame, panel_path=None) -> pd.DataFrame:
    """Add the two derived columns the validation needs, if the data set does not carry them:
    `label_known_at` (close of the 10th trading day: the class is settled whatever the streak; needs the exchange
    calendar) and the demand logit's variable, log participants per million TL offered at the final price."""
    df = df.copy()
    if "label_known_at" not in df.columns:
        from . import features
        from .paths import INTERIM
        panel = pd.read_parquet(panel_path or (INTERIM / "bist_equity_panel.parquet"), columns=["date", "volume_shares"])
        vol = panel.groupby("date").volume_shares.sum()
        cal = np.sort(vol[vol > 0].index.to_numpy())
        df["label_known_at"] = features.class_known_date(df.first_day, cal)
    if DEMAND_COL not in df.columns:
        size_mn = df.x_price_final * df.x_shares_offered_nominal / 1e6
        df[DEMAND_COL] = np.log(df.d_participants / size_mn)
    return df


def block_columns(blocks: str, when: str, columns) -> list[str]:
    cols = []
    for b in blocks:
        if b == "C":
            cols += C_COLS
        elif b == "O":
            cols += O_COLS
        elif b == "D":
            cols += D_COLS
        elif b == "R":
            cols += [f"{r}_{when}" for r in R_COLS]
    return [c for c in cols if c in columns]


def model_matrix(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Raw columns -> model inputs: bounds -> missing, log of heavy-tailed amounts. Row-wise, nothing learned."""
    X = df[cols].astype(float).copy()
    for c in cols:
        base = c.rsplit("_t", 1)[0] if c.startswith("r_") else c
        if base in DATA_BOUNDS:
            lo, hi = DATA_BOUNDS[base]
            X.loc[(X[c] < lo) | (X[c] > hi), c] = np.nan
        if base in LOG_COLS:
            X[c] = np.sign(X[c]) * np.log1p(X[c].abs())
    return X


def sparse_ok(X: pd.DataFrame, tr: np.ndarray) -> list[str]:
    """The plan's rule: a feature is used in a window only if observed for >= 30 % of its training IPOs (and not constant)."""
    sub = X.iloc[tr]
    return [c for c in X.columns if sub[c].notna().mean() >= 0.30 and sub[c].nunique(dropna=True) > 1]


@dataclass
class Fold:
    name: str
    when: str
    train: np.ndarray
    test: np.ndarray
    cutoff: pd.Timestamp


def folds(df: pd.DataFrame, when: str, first_origin: str = FIRST_ORIGIN, freq: str = "6MS") -> list[Fold]:
    """Half-yearly test windows by first trading day; training IPOs settled before the earliest decision time."""
    fd = pd.to_datetime(df.first_day)
    dec = pd.to_datetime(df[when])
    known = pd.to_datetime(df.label_known_at)
    starts = pd.date_range(first_origin, fd.max() + pd.Timedelta(days=1), freq=freq)
    out = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else fd.max() + pd.Timedelta(days=1)
        te = np.where((fd >= s) & (fd < e))[0]
        if len(te) == 0:
            continue
        cut = dec.iloc[te].min()
        tr = np.where((fd < s) & (known < cut))[0]
        if len(tr) >= 20:
            out.append(Fold(f"{s:%Y-%m}", when, tr, te, cut))
    return out


def _fit_predict(name: str, X: pd.DataFrame, meta: pd.DataFrame, y: np.ndarray, yc: np.ndarray, tr, te, seed: int = 0):
    hp = dict(M.FIXED_HP.get(name, {}))
    if name in ("stacked_gbm", "random_forest", "mlp"):
        hp["seed"] = seed
    m = M.make_model(name, K, BOUNDS_CLASSES, demand_column=DEMAND_COL, **hp)
    if name == "random_forest":                      # this machine: at most 4 cores
        m.m_.set_params(randomforestclassifier__n_jobs=4)
    m.fit(X.iloc[tr].to_numpy(), y[tr], y_count=yc[tr], meta=meta.iloc[tr])
    return m.predict_proba(X.iloc[te].to_numpy(), meta=meta.iloc[te])


def run(df: pd.DataFrame, sets: dict = LADDER, families: list[str] = FAMILIES, extra: list[str] = EXTRA,
        permute_seed: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """Every forecast at every information set; one row per (test IPO, information set, forecast).
    ``permute_seed``: the leakage control of the plan (targets permuted across IPOs before anything is fitted)."""
    df = df.reset_index(drop=True).copy()
    y = df.streak_class.astype(int).to_numpy()
    yc = df.streak.astype(int).to_numpy()
    if permute_seed is not None:
        perm = np.random.default_rng(permute_seed).permutation(len(df))
        y, yc = y[perm], yc[perm]
    rows = []
    t_start = time.time()
    for set_name, (when, blocks) in sets.items():
        X_all = model_matrix(df, block_columns(blocks, when, df.columns))
        meta = df[["first_day", DEMAND_COL] + [c for c in df.columns if c.startswith(("r_pit_share_c", "r_pitall_share_c")) and c.endswith(when)]].copy()
        meta.columns = [c[:-3] if c.endswith(("_t0", "_t1")) and c.startswith("r_pit") else c for c in meta.columns]
        for f in folds(df, when):
            cols = sparse_ok(X_all, f.train)
            X = X_all[cols]
            preds = {}
            for label, rule in REFERENCES.items():
                preds[label] = _fit_predict(rule, X, meta, y, yc, f.train, f.test)
            if "D" in blocks:
                preds["demand tercile rule"] = M.DemandLevelRule(K, DEMAND_COL).fit(X.iloc[f.train], y[f.train], meta=meta.iloc[f.train]).predict_proba(X.iloc[f.test], meta=meta.iloc[f.test])
                preds["demand logit"] = _fit_predict("demand_logit", X, meta, y, yc, f.train, f.test)
            fam = []
            for name in families + extra:
                p = _fit_predict(name, X, meta, y, yc, f.train, f.test)
                preds[name] = p
                if name in families:
                    fam.append(p)
            preds["ENS"] = np.mean(fam, axis=0)
            for label, P in preds.items():
                r = ev.rps(P, y[f.test])
                for j, i in enumerate(f.test):
                    rows.append({"set": set_name, "when": when, "fold": f.name, "code": df.code[i], "first_day": df.first_day[i],
                                 "forecast": label, "y": int(y[i]), "rps": float(r[j]), **{f"p{k}": float(P[j, k]) for k in range(K)},
                                 "n_train": len(f.train), "n_features": len(cols)})
        if verbose:
            print(f"{set_name}: done ({time.time() - t_start:.0f}s)", flush=True)
    return pd.DataFrame(rows)


def summary(per: pd.DataFrame) -> pd.DataFrame:
    """Mean RPS per information set and forecast, RPSS relative to climatology."""
    s = per.groupby(["set", "forecast"]).rps.agg(["mean", "count"]).rename(columns={"mean": "RPS", "count": "n"}).reset_index()
    clim = s[s.forecast == "climatology"].set_index("set").RPS
    s["RPSS vs climatology"] = 1 - s.RPS / s.set.map(clim)
    return s.sort_values(["set", "RPS"]).reset_index(drop=True)


def paired(per: pd.DataFrame, a: tuple[str, str], b: tuple[str, str], n_boot: int = 5000, seed: int = 0) -> dict:
    """Paired per-IPO RPS difference A - B (negative = A better) with the plan's listing-week cluster bootstrap."""
    A = per[(per.set == a[0]) & (per.forecast == a[1])].set_index("code").rps
    B = per[(per.set == b[0]) & (per.forecast == b[1])].set_index("code").rps
    idx = A.index.intersection(B.index)
    fd = per.drop_duplicates("code").set_index("code").first_day.loc[idx]
    res = ev.cluster_bootstrap_diff(A.loc[idx].to_numpy(), B.loc[idx].to_numpy(), ev.listing_week(fd), n_boot=n_boot, seed=seed)
    return {"A": f"{a[1]} @ {a[0]}", "B": f"{b[1]} @ {b[0]}", **res}


def tests(per: pd.DataFrame) -> pd.DataFrame:
    """H1 and H2 (primary), H3 (secondary, Holm within the group)."""
    T1, T0 = "t1: C+O+D+R", "t0: C+O+R"
    rows = [{"hypothesis": "H1", **paired(per, (T1, "ENS"), (T0, "ENS"))},
            {"hypothesis": "H2", **paired(per, (T1, "ENS"), (T1, "point-in-time recency rule"))}]
    h3 = [{"hypothesis": "H3", **paired(per, (T1, "ENS"), (T1, "demand logit"))}]
    for fam in FAMILIES:
        for ref in REFERENCES:
            if ref == "most frequent class":
                continue
            h3.append({"hypothesis": "H3", **paired(per, (T1, fam), (T1, ref))})
    h3.append({"hypothesis": "H3", **paired(per, (T0, "ENS"), ("t0: C+O", "ENS"))})
    h3.append({"hypothesis": "H3", **paired(per, (T1, "ENS"), ("t1: C+O+D", "ENS"))})
    adj = ev.holm({i: r["p_boot"] for i, r in enumerate(h3)})
    for i, r in enumerate(h3):
        r["p_holm"] = adj[i]
    return pd.DataFrame(rows + h3)
