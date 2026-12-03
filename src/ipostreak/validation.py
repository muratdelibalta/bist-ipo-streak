"""Leakage-free validation of the forecasts of ANALYSIS_PLAN.md on the data set (v5).

One function call runs every forecast of the plan at both decision times and returns one row per test IPO, forecast
and information set, so that the script (`scripts/run_baseline.py`) and the notebook (`notebooks/baseline_validation.ipynb`)
show exactly the same numbers.

Design (plan sections 2-5; deviations in docs/DEVIATIONS.md):
- Rolling origin, expanding window, test windows of half a year from 2023-01-01 by the first trading day; IPOs listed
  on the same day are always in the same window.
- A training IPO must have its class settled (close of its 10th trading day, column `label_known_at`) before the
  EARLIEST decision time (t0 or t1) of the window's test IPOs: nothing the forecaster could not have known enters.
- Warm-up (the author's decision of 3 Dec 2026, made before any result on the current data set): the IPOs whose
  recent-market windows at t0 reach back before the sample start (fewer than 10 earlier IPOs, or t0 less than 90 days
  after 1 Jan 2021: the first 11 IPOs, to 6 May 2021) are never training rows, for any forecast (learned models and
  reference rules alike). They stay in the data set as history: their streaks enter the R block of later IPOs.
- Per window, fitted on the training rows only: imputation and scaling (inside each model), the demand terciles of the
  demand rule. Every input is used in every window. The plan's 30 % sparse-feature rule was removed on 3 Dec 2026
  (the author's decision): after the warm-up no model input is missing in any training or test row, so the rule never
  removed an input and the results are the same without it (docs/DEVIATIONS.md, E.14).
- The plan's rule that treats values outside the data set's plausibility bounds as missing was removed on 3 Dec 2026
  together with the 30 % rule: no value of a v5 model input lies outside those bounds, so it never acted (E.14).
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
# warm-up: the longest look-back windows of the R block (features.recent_market_block): the last 10 IPOs and the
# IPOs of the last 90 days. The sample has no IPO listed before SAMPLE_START, so these windows are complete only from
# the 11th IPO and from 90 days after it on (3 Dec 2026)
SAMPLE_START = "2021-01-01"
WARMUP_MIN_EARLIER = 10
WARMUP_DAYS = 90

# ---- the features of each block: the v5 column selection (data/manual/v5_feature_selection.csv, decision "keep").
# The plan's blocks C (company) and O (offer) always enter together, so v5 reports them as one block O (offer and
# company, known at t0); the column names keep their v4 prefixes.
O_COLS = ["o_price", "o_free_float_pct", "o_share_existing_pct", "o_has_additional_sale", "o_valuation_discount_pct",
          "o_price_stabilisation", "c_firm_age_years", "c_mcap_tl"]
D_COLS = ["d_participants", "d_demand_multiple", "d_alloc_retail_pct"]
R_COLS = ["r_n_ipos_90d", "r_n_ipos_30d", "r_last10_mean_obs_streak", "r_n_running_streaks", "r_days_since_last_ipo",
          "r_mkt_ret_20d", "r_mkt_vol_20d", "r_n_scheduled_offerings"]
# heavy-tailed positive amounts and counts enter as log(1 + x) (sign kept); fixed before any model was run and
# confirmed by the author on 3 Dec 2026
LOG_COLS = {"o_price", "c_firm_age_years", "c_mcap_tl", "d_participants", "d_demand_multiple"}

LADDER = {  # information set -> (decision time, blocks); the plan's C+O is block O here
    "t0: O": ("t0", "O"), "t0: O+R": ("t0", "OR"), "t1: O+D": ("t1", "OD"), "t1: O+D+R": ("t1", "ODR")}
FAMILIES = ["ordinal_logit", "threshold_logit", "stacked_gbm", "hazard_logit", "hurdle_nb", "random_forest"]
EXTRA = ["mlp"]                                  # course coverage, not in ENS
# the classifier group (the author's decision of 3 Dec 2026): nominal multi-class classifiers next to the ordinal
# families, outside ENS, fixed settings (models.FIXED_HP), to show whether the order of the classes helps
CLASSIFIERS = list(M.CLASSIFIERS)
# the two groups of the report (the author's decision of 3 Dec 2026): the ordinal models and the nominal classifiers,
# the plan's random forest among the latter; the small MLP is reported apart. ENS is the equal-weight mean of the five
# ordinal models (the author's decision of 3 Dec 2026; the plan's ENS also held the random forest). The H3 comparisons
# keep the plan's six FAMILIES, the random forest included.
ORDINAL_GROUP = ["ordinal_logit", "threshold_logit", "stacked_gbm", "hazard_logit", "hurdle_nb"]
CLASSIFIER_GROUP = ["random_forest"] + CLASSIFIERS
ENS_MEMBERS = list(ORDINAL_GROUP)
REFERENCES = {"most frequent class": "rule_mode", "climatology": "rule_all", "last-10 rule": "rule_recent",
              "point-in-time recency rule": "rule_recent_pit"}
DEMAND_COL = "x_log_participants_per_mn_tl"


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add the demand logit's variable (log participants per million TL offered at the final price, known at t1).
    v5 carries `label_known_at` (the close of the 10th trading day), which the training rule needs."""
    df = df.copy()
    if "label_known_at" not in df.columns:
        raise KeyError("the data set lacks label_known_at (data set v5 carries it)")
    if DEMAND_COL not in df.columns:
        size_mn = df.x_price_final * df.x_shares_offered_nominal / 1e6
        df[DEMAND_COL] = np.log(df.d_participants / size_mn)
    return df


def block_columns(blocks: str, when: str, columns) -> list[str]:
    cols = []
    for b in blocks:
        if b == "O":
            cols += O_COLS
        elif b == "D":
            cols += D_COLS
        elif b == "R":
            cols += [f"{r}_{when}" for r in R_COLS]
        else:
            raise ValueError(f"unknown block {b!r}")
    missing = [c for c in cols if c not in set(columns)]
    if missing:
        raise KeyError(f"the data set lacks the feature columns {missing}")
    return cols


def model_matrix(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Raw columns -> model inputs: log(1 + x) of the heavy-tailed amounts. Row-wise, nothing learned."""
    X = df[cols].astype(float).copy()
    for c in cols:
        base = c.rsplit("_t", 1)[0] if c.startswith("r_") else c
        if base in LOG_COLS:
            X[c] = np.sign(X[c]) * np.log1p(X[c].abs())
    return X


@dataclass
class Fold:
    name: str
    when: str
    train: np.ndarray
    test: np.ndarray
    cutoff: pd.Timestamp


def warmup(df: pd.DataFrame) -> np.ndarray:
    """True for the IPOs of the warm-up: at their t0 fewer than WARMUP_MIN_EARLIER IPOs of the sample had listed, or
    t0 falls less than WARMUP_DAYS after SAMPLE_START, so a window of the R block reaches back before the sample.
    Judged at t0 (the earlier decision time) so that both decision times train on the same IPOs."""
    fd = pd.to_datetime(df.first_day).to_numpy()
    t0 = pd.to_datetime(df.t0)
    earlier = np.array([(fd < t).sum() for t in t0.to_numpy()])
    return (earlier < WARMUP_MIN_EARLIER) | (t0 < pd.Timestamp(SAMPLE_START) + pd.Timedelta(days=WARMUP_DAYS)).to_numpy()


def folds(df: pd.DataFrame, when: str, first_origin: str = FIRST_ORIGIN, freq: str = "6MS") -> list[Fold]:
    """Half-yearly test windows by first trading day; training IPOs settled before the earliest decision time and
    outside the warm-up."""
    fd = pd.to_datetime(df.first_day)
    dec = pd.to_datetime(df[when])
    known = pd.to_datetime(df.label_known_at)
    warm = warmup(df)
    starts = pd.date_range(first_origin, fd.max() + pd.Timedelta(days=1), freq=freq)
    out = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else fd.max() + pd.Timedelta(days=1)
        te = np.where((fd >= s) & (fd < e))[0]
        if len(te) == 0:
            continue
        cut = dec.iloc[te].min()
        tr = np.where((fd < s) & (known < cut) & ~warm)[0]
        if len(tr) >= 20:
            out.append(Fold(f"{s:%Y-%m}", when, tr, te, cut))
    return out


def _fit_predict(name: str, X: pd.DataFrame, meta: pd.DataFrame, y: np.ndarray, yc: np.ndarray, tr, te, seed: int = 0):
    hp = dict(M.FIXED_HP.get(name, {}))
    if name in ("stacked_gbm", "random_forest", "mlp", "svm", "hist_gbm", "lgbm_multiclass"):
        hp["seed"] = seed
    m = M.make_model(name, K, BOUNDS_CLASSES, demand_column=DEMAND_COL, **hp)
    if name == "random_forest":                      # this machine: at most 4 cores
        m.m_.set_params(randomforestclassifier__n_jobs=4)
    m.fit(X.iloc[tr].to_numpy(), y[tr], y_count=yc[tr], meta=meta.iloc[tr])
    return m.predict_proba(X.iloc[te].to_numpy(), meta=meta.iloc[te])


def run(df: pd.DataFrame, sets: dict = LADDER, families: list[str] = FAMILIES, extra: list[str] = EXTRA + CLASSIFIERS,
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
        meta = df[["first_day", DEMAND_COL] + [c for c in df.columns if c.startswith("r_pit_share_c") and c.endswith(when)]].copy()
        meta.columns = [c[:-3] if c.endswith(("_t0", "_t1")) and c.startswith("r_pit") else c for c in meta.columns]
        for f in folds(df, when):
            cols = list(X_all.columns)
            X = X_all
            preds = {}
            for label, rule in REFERENCES.items():
                preds[label] = _fit_predict(rule, X, meta, y, yc, f.train, f.test)
            if "D" in blocks:
                preds["demand tercile rule"] = M.DemandLevelRule(K, DEMAND_COL).fit(X.iloc[f.train], y[f.train], meta=meta.iloc[f.train]).predict_proba(X.iloc[f.test], meta=meta.iloc[f.test])
                preds["demand logit"] = _fit_predict("demand_logit", X, meta, y, yc, f.train, f.test)
            for name in dict.fromkeys(families + extra):
                preds[name] = _fit_predict(name, X, meta, y, yc, f.train, f.test)
            preds["ENS"] = np.mean([preds[name] for name in ENS_MEMBERS], axis=0)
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
    T1, T0 = "t1: O+D+R", "t0: O+R"
    rows = [{"hypothesis": "H1", **paired(per, (T1, "ENS"), (T0, "ENS"))},
            {"hypothesis": "H2", **paired(per, (T1, "ENS"), (T1, "point-in-time recency rule"))}]
    h3 = [{"hypothesis": "H3", **paired(per, (T1, "ENS"), (T1, "demand logit"))}]
    for fam in FAMILIES:
        for ref in REFERENCES:
            if ref == "most frequent class":
                continue
            h3.append({"hypothesis": "H3", **paired(per, (T1, fam), (T1, ref))})
    h3.append({"hypothesis": "H3", **paired(per, (T0, "ENS"), ("t0: O", "ENS"))})
    h3.append({"hypothesis": "H3", **paired(per, (T1, "ENS"), ("t1: O+D", "ENS"))})
    adj = ev.holm({i: r["p_boot"] for i, r in enumerate(h3)})
    for i, r in enumerate(h3):
        r["p_holm"] = adj[i]
    return pd.DataFrame(rows + h3)


def exploratory(per: pd.DataFrame) -> pd.DataFrame:
    """Does the order of the classes help? Three comparisons fixed on 3 Dec 2026 before the run on the current data
    set (exploratory, Holm within the three), at t1: O+D+R: the per-IPO mean RPS of the five ordinal models against
    that of the five classifiers; the proportional-odds model against the multinomial logit; the ordinal stacked
    LightGBM against the multi-class LightGBM with the same settings."""
    T1 = "t1: O+D+R"
    per = per.copy()
    extra = []
    for label, group in (("ordinal models (mean RPS)", ORDINAL_GROUP), ("classifiers (mean RPS)", CLASSIFIER_GROUP)):
        g = per[per.forecast.isin(group)].groupby(["set", "code"], as_index=False).agg(rps=("rps", "mean"), first_day=("first_day", "first"))
        g["forecast"] = label
        extra.append(g)
    per = pd.concat([per[["set", "code", "first_day", "forecast", "rps"]]] + extra, ignore_index=True)
    rows = [{"hypothesis": "E", **paired(per, (T1, "ordinal models (mean RPS)"), (T1, "classifiers (mean RPS)"))},
            {"hypothesis": "E", **paired(per, (T1, "ordinal_logit"), (T1, "multinomial_logit"))},
            {"hypothesis": "E", **paired(per, (T1, "stacked_gbm"), (T1, "lgbm_multiclass"))}]
    adj = ev.holm({i: r["p_boot"] for i, r in enumerate(rows)})
    for i, r in enumerate(rows):
        r["p_holm"] = adj[i]
    return pd.DataFrame(rows)


def group_means(per: pd.DataFrame) -> pd.DataFrame:
    """Mean RPS of each group per information set (the mean over its models of their mean RPS)."""
    s = summary(per)
    out = {}
    for label, group in (("ordinal models", ORDINAL_GROUP), ("classifiers", CLASSIFIER_GROUP)):
        out[label] = s[s.forecast.isin(group)].groupby("set").RPS.mean()
    return pd.DataFrame(out)
