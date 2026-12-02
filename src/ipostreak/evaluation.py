"""Scoring rules and statistical comparisons for ordinal class forecasts.

All metrics are computed per IPO first (vectors), so that any comparison between two models can be made on
paired per-IPO score differences with a cluster bootstrap over listing weeks.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score


# ----------------------------------------------------------------------------- per-observation scores

def rps(probs: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Ranked probability score per observation (Epstein 1969), normalised by K-1 so that 0 <= RPS <= 1.
    probs: (n, K) class probabilities; y: (n,) integer class labels 0..K-1."""
    probs = np.asarray(probs, dtype=float)
    n, k = probs.shape
    cdf_pred = np.cumsum(probs, axis=1)
    cdf_obs = (np.arange(k)[None, :] >= np.asarray(y)[:, None]).astype(float)
    return np.sum((cdf_pred - cdf_obs) ** 2, axis=1) / (k - 1)


def exceed_prob(probs: np.ndarray, k: int) -> np.ndarray:
    """P(y > k) implied by the class probabilities (thresholds between classes k and k+1)."""
    return np.asarray(probs)[:, k + 1:].sum(axis=1)


def brier_threshold(probs: np.ndarray, y: np.ndarray, k: int) -> np.ndarray:
    p = exceed_prob(probs, k)
    o = (np.asarray(y) > k).astype(float)
    return (p - o) ** 2


def log_loss_vec(probs: np.ndarray, y: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    p = np.clip(np.asarray(probs)[np.arange(len(y)), np.asarray(y)], eps, 1)
    return -np.log(p)


# ----------------------------------------------------------------------------- summaries

def summarise(probs: np.ndarray, y: np.ndarray, n_classes: int) -> dict:
    """Aggregate metrics used in the result tables."""
    probs = np.asarray(probs)
    y = np.asarray(y)
    pred = probs.argmax(axis=1)
    out = {
        "rps": float(rps(probs, y).mean()),
        "log_loss": float(log_loss_vec(probs, y).mean()),
        "accuracy": float((pred == y).mean()),
        "adjacent_accuracy": float((np.abs(pred - y) <= 1).mean()),
        "macro_f1": float(f1_score(y, pred, average="macro", labels=list(range(n_classes)), zero_division=0)),
        "mae_class": float(np.abs(pred - y).mean()),
    }
    for k in range(n_classes - 1):
        o = (y > k).astype(int)
        p = exceed_prob(probs, k)
        out[f"brier_gt{k}"] = float(brier_threshold(probs, y, k).mean())
        out[f"base_rate_gt{k}"] = float(o.mean())
        if 0 < o.sum() < len(o):
            out[f"pr_auc_gt{k}"] = float(average_precision_score(o, p))
            out[f"roc_auc_gt{k}"] = float(roc_auc_score(o, p))
    return out


def calibration_table(prob: np.ndarray, outcome: np.ndarray, bins: int = 5) -> pd.DataFrame:
    """Reliability table for a binary event probability (quantile bins)."""
    q = pd.qcut(prob, bins, duplicates="drop")
    df = pd.DataFrame({"prob": prob, "outcome": outcome, "bin": q})
    g = df.groupby("bin", observed=True).agg(n=("prob", "size"), mean_prob=("prob", "mean"), event_rate=("outcome", "mean"))
    return g.reset_index()


# ----------------------------------------------------------------------------- comparisons

def listing_month(dates: pd.Series) -> np.ndarray:
    """Coarser cluster id = calendar month of the first trading day (a check on dependence between adjacent weeks)."""
    d = pd.to_datetime(dates)
    return (d.dt.year.astype(int) * 100 + d.dt.month.astype(int)).to_numpy()


def listing_week(dates: pd.Series) -> np.ndarray:
    """Cluster id = ISO year-week of the first trading day (IPOs listed in the same week share conditions)."""
    d = pd.to_datetime(dates)
    iso = d.dt.isocalendar()
    return (iso.year.astype(int) * 100 + iso.week.astype(int)).to_numpy()


def cluster_bootstrap_diff(score_a: np.ndarray, score_b: np.ndarray, clusters: np.ndarray, n_boot: int = 2000,
                           seed: int = 0) -> dict:
    """Paired mean difference (A - B) of per-IPO scores with a cluster bootstrap over listing weeks.
    Negative = A is better (lower score). Returns the point estimate, percentile 95% CI, a two-sided
    bootstrap p-value and the bootstrap probability that A beats B."""
    d = np.asarray(score_a, dtype=float) - np.asarray(score_b, dtype=float)
    cl = np.asarray(clusters)
    uniq, inv = np.unique(cl, return_inverse=True)
    sums = np.bincount(inv, weights=d)                    # per-cluster sum of differences
    counts = np.bincount(inv).astype(float)               # per-cluster number of IPOs
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot)
    step = 5000                                           # draw whole clusters with replacement, in chunks
    for start in range(0, n_boot, step):
        pick = rng.integers(0, len(uniq), size=(min(step, n_boot - start), len(uniq)))
        means[start:start + len(pick)] = sums[pick].sum(axis=1) / counts[pick].sum(axis=1)
    est = d.mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    p_two = 2 * min((means <= 0).mean(), (means >= 0).mean())
    return {"diff": float(est), "ci_low": float(lo), "ci_high": float(hi), "p_boot": float(min(1.0, p_two)),
            "prob_a_better": float((means < 0).mean()), "n": int(len(d)), "n_clusters": int(len(uniq))}


def dm_test(loss_a: np.ndarray, loss_b: np.ndarray, h: int = 1) -> dict:
    """Diebold-Mariano test on the loss differential d = loss_a - loss_b with Newey-West variance (lags h-1)
    and the Harvey-Leybourne-Newbold small-sample correction (t distribution with n-1 df).
    The observations must be in time order."""
    d = np.asarray(loss_a, dtype=float) - np.asarray(loss_b, dtype=float)
    n = len(d)
    mean = d.mean()
    gamma0 = np.mean((d - mean) ** 2)
    var = gamma0
    for lag in range(1, h):
        cov = np.mean((d[lag:] - mean) * (d[:-lag] - mean))
        var += 2 * (1 - lag / h) * cov
    if var <= 0 or n < 3:
        return {"dm": float("nan"), "p_value": float("nan"), "n": n}
    dm = mean / np.sqrt(var / n)
    hln = dm * np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    p = 2 * (1 - stats.t.cdf(abs(hln), df=n - 1))
    return {"dm": float(dm), "dm_hln": float(hln), "p_value": float(p), "n": n}


def permutation_paired(score_a: np.ndarray, score_b: np.ndarray, n_perm: int = 5000, seed: int = 0) -> float:
    """Two-sided sign-flip permutation p-value for the mean paired difference."""
    d = np.asarray(score_a) - np.asarray(score_b)
    rng = np.random.default_rng(seed)
    obs = abs(d.mean())
    flips = rng.choice([-1, 1], size=(n_perm, len(d)))
    perm = np.abs((flips * d).mean(axis=1))
    return float((np.sum(perm >= obs) + 1) / (n_perm + 1))


def permutation_cluster(score_a: np.ndarray, score_b: np.ndarray, clusters: np.ndarray, n_perm: int = 5000,
                        seed: int = 0) -> float:
    """Two-sided sign-flip permutation p-value where whole listing weeks flip sign together."""
    d = np.asarray(score_a, dtype=float) - np.asarray(score_b, dtype=float)
    cl = np.asarray(clusters)
    uniq, inv = np.unique(cl, return_inverse=True)
    sums = np.bincount(inv, weights=d)  # per-week sums of differences
    rng = np.random.default_rng(seed)
    obs = abs(sums.sum())
    flips = rng.choice([-1.0, 1.0], size=(n_perm, len(uniq)))
    perm = np.abs(flips @ sums)
    return float((np.sum(perm >= obs - 1e-12) + 1) / (n_perm + 1))


def rpss(rps_model: float, rps_reference: float) -> float:
    """Ranked probability skill score relative to a reference forecast (1 = perfect, 0 = no skill)."""
    return float(1 - rps_model / rps_reference) if rps_reference > 0 else float("nan")


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    adj, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, (m - i) * p)
        adj[k] = min(1.0, running)
    return adj
