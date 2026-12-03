"""Model families that output probabilities over the ordered streak classes.

Common interface: ``fit(X, y_class, y_count=None, meta=None)`` and ``predict_proba(X, meta=None) -> (n, K)``.
``meta`` is a DataFrame aligned with X carrying ``first_day`` (for recency baselines) and the demand
variable used by the demand-level rule. Every learned model is a scikit-learn pipeline with median
imputation (and scaling where it matters) fitted on the training rows only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, special, stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

EPS = 1e-4


def _normalise(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), EPS, 1.0)
    return p / p.sum(axis=1, keepdims=True)


def exceed_to_class(exceed: np.ndarray) -> np.ndarray:
    """(n, K-1) probabilities P(y>k) -> (n, K) class probabilities, after enforcing monotonicity."""
    ex = np.minimum.accumulate(np.clip(exceed, 0, 1), axis=1)  # P(y>k) must not increase with k
    n, km1 = ex.shape
    cls = np.empty((n, km1 + 1))
    cls[:, 0] = 1 - ex[:, 0]
    for k in range(1, km1):
        cls[:, k] = ex[:, k - 1] - ex[:, k]
    cls[:, km1] = ex[:, km1 - 1]
    return _normalise(cls)


# ----------------------------------------------------------------------------- non-learned rules

class FrequencyRule:
    """Class frequencies of the training IPOs ('all') or of the ``n_recent`` most recent ones ('recent')."""

    def __init__(self, n_classes: int, kind: str = "all", n_recent: int = 10, alpha: float = 0.5):
        self.K, self.kind, self.n_recent, self.alpha = n_classes, kind, n_recent, alpha

    def fit(self, X, y_class, y_count=None, meta=None):
        y = np.asarray(y_class)
        if self.kind == "recent":
            order = np.argsort(pd.to_datetime(meta["first_day"]).to_numpy())
            y = y[order][-self.n_recent:]
        counts = np.bincount(y, minlength=self.K) + self.alpha
        self.p_ = counts / counts.sum()
        return self

    def predict_proba(self, X, meta=None):
        return np.tile(self.p_, (len(X), 1))


class MostFrequentRule(FrequencyRule):
    def fit(self, X, y_class, y_count=None, meta=None):
        counts = np.bincount(np.asarray(y_class), minlength=self.K)
        p = np.full(self.K, EPS)
        p[counts.argmax()] = 1.0
        self.p_ = p / p.sum()
        return self


class DemandLevelRule:
    """Class frequencies by demand level (terciles of the demand variable fixed on the training rows)."""

    def __init__(self, n_classes: int, column: str, n_bins: int = 3, alpha: float = 0.5):
        self.K, self.column, self.n_bins, self.alpha = n_classes, column, n_bins, alpha

    def fit(self, X, y_class, y_count=None, meta=None):
        v = pd.Series(np.asarray(meta[self.column], dtype=float))
        self.edges_ = np.nanquantile(v, np.linspace(0, 1, self.n_bins + 1)[1:-1])
        bins = np.digitize(v.fillna(v.median()), self.edges_)
        y = np.asarray(y_class)
        self.tables_ = {}
        for b in range(self.n_bins):
            counts = np.bincount(y[bins == b], minlength=self.K) + self.alpha
            self.tables_[b] = counts / counts.sum()
        self.fallback_ = (np.bincount(y, minlength=self.K) + self.alpha) / (len(y) + self.alpha * self.K)
        return self

    def predict_proba(self, X, meta=None):
        v = pd.Series(np.asarray(meta[self.column], dtype=float))
        bins = np.digitize(v, self.edges_)
        out = np.vstack([self.tables_[b] if not np.isnan(val) else self.fallback_ for b, val in zip(bins, v)])
        return out


# ----------------------------------------------------------------------------- ordinal logistic (proportional odds, L2)

class OrdinalLogit:
    """Cumulative-logit (proportional odds) model with an L2 penalty on the coefficients, fitted by L-BFGS."""

    def __init__(self, n_classes: int, l2: float = 1.0):
        self.K, self.l2 = n_classes, l2

    def _unpack(self, theta, p):
        beta = theta[:p]
        cuts = np.cumsum(np.concatenate([[theta[p]], np.exp(theta[p + 1:])]))  # ordered thresholds
        return beta, cuts

    def _probs(self, eta, cuts):
        cdf = special.expit(cuts[None, :] - eta[:, None])  # P(y <= k)
        cdf = np.concatenate([cdf, np.ones((len(eta), 1))], axis=1)
        p = np.diff(np.concatenate([np.zeros((len(eta), 1)), cdf], axis=1), axis=1)
        return _normalise(p)

    def fit(self, X, y_class, y_count=None, meta=None):
        self.prep_ = make_pipeline(SimpleImputer(strategy="median"), StandardScaler()).fit(X)
        Z = self.prep_.transform(X)
        y = np.asarray(y_class)
        n, p = Z.shape
        freq = np.bincount(y, minlength=self.K) + 0.5
        cum = np.cumsum(freq)[:-1] / freq.sum()
        start_cuts = special.logit(np.clip(cum, 0.02, 0.98))
        theta0 = np.concatenate([np.zeros(p), [start_cuts[0]], np.log(np.maximum(np.diff(start_cuts), 1e-2))])

        def nll(theta):
            beta, cuts = self._unpack(theta, p)
            pr = self._probs(Z @ beta, cuts)
            return -np.log(pr[np.arange(n), y]).sum() + self.l2 * np.sum(beta ** 2)

        res = optimize.minimize(nll, theta0, method="L-BFGS-B")
        self.theta_, self.p_ = res.x, p
        return self

    def predict_proba(self, X, meta=None):
        Z = self.prep_.transform(X)
        beta, cuts = self._unpack(self.theta_, self.p_)
        return self._probs(Z @ beta, cuts)

    @property
    def coef_(self):
        return self._unpack(self.theta_, self.p_)[0]


# ----------------------------------------------------------------------------- per-threshold decomposition (Frank & Hall)

class ThresholdLogistic:
    def __init__(self, n_classes: int, C: float = 1.0):
        self.K, self.C = n_classes, C

    def fit(self, X, y_class, y_count=None, meta=None):
        y = np.asarray(y_class)
        self.models_ = []
        for k in range(self.K - 1):
            t = (y > k).astype(int)
            if t.min() == t.max():  # degenerate threshold in a small training window
                self.models_.append(float(t.mean()))
                continue
            m = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                              LogisticRegression(C=self.C, max_iter=2000))
            self.models_.append(m.fit(X, t))
        return self

    def predict_proba(self, X, meta=None):
        ex = np.column_stack([np.full(len(X), m) if isinstance(m, float) else m.predict_proba(X)[:, 1]
                              for m in self.models_])
        return exceed_to_class(ex)


class ThresholdGBM:
    def __init__(self, n_classes: int, n_estimators: int = 200, learning_rate: float = 0.03, num_leaves: int = 5,
                 min_child_samples: int = 10, seed: int = 0):
        self.K = n_classes
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=min_child_samples, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, reg_lambda=1.0, random_state=seed, verbose=-1, n_jobs=1)

    def fit(self, X, y_class, y_count=None, meta=None):
        import lightgbm as lgb
        y = np.asarray(y_class)
        self.models_ = []
        for k in range(self.K - 1):
            t = (y > k).astype(int)
            if t.min() == t.max():
                self.models_.append(float(t.mean()))
                continue
            self.models_.append(lgb.LGBMClassifier(**self.params).fit(X, t))
        return self

    def predict_proba(self, X, meta=None):
        ex = np.column_stack([np.full(len(X), m) if isinstance(m, float) else m.predict_proba(X)[:, 1]
                              for m in self.models_])
        return exceed_to_class(ex)


# ----------------------------------------------------------------------------- hurdle count model

class HurdleNB:
    """Two stages: L2-penalised logistic P(streak > 0), then a negative-binomial regression for streak - 1 given
    streak > 0, fitted with statsmodels fit_regularized (an L1 penalty of weight l2_count - the name is historical -
    that also shrinks the intercept). Class probabilities are the implied count masses over each class range."""

    def __init__(self, n_classes: int, bounds=(0, 3, 6, 9), C: float = 1.0, l2_count: float = 0.5):
        self.K, self.bounds, self.C, self.l2_count = n_classes, bounds, C, l2_count

    def fit(self, X, y_class, y_count=None, meta=None):
        import statsmodels.api as sm
        y = np.asarray(y_count, dtype=float)
        self.prep_ = make_pipeline(SimpleImputer(strategy="median"), StandardScaler()).fit(X)
        Z = self.prep_.transform(X)
        self.zero_ = LogisticRegression(C=self.C, max_iter=2000).fit(Z, (y > 0).astype(int))
        pos = y > 0
        # columns without variation among the positive streaks (e.g. a regime marker that is 0 in every training IPO
        # of the first window) make the negative-binomial Hessian singular; the count stage drops them
        self.keep_ = Z[pos].std(axis=0) > 1e-8
        Zp = sm.add_constant(Z[pos][:, self.keep_], has_constant="add")
        # shifted count (streak - 1) so that the positive part starts at 0
        model = sm.NegativeBinomial(y[pos] - 1, Zp)
        try:
            self.count_ = model.fit_regularized(alpha=self.l2_count, disp=0, maxiter=500)
        except Exception:
            try:
                self.count_ = model.fit(disp=0, maxiter=500)
            except Exception:  # last resort: intercept-only count stage
                self.keep_ = np.zeros(Z.shape[1], dtype=bool)
                self.count_ = sm.NegativeBinomial(y[pos] - 1, np.ones((int(pos.sum()), 1))).fit(disp=0, maxiter=500)
        return self

    def predict_proba(self, X, meta=None):
        Z = self.prep_.transform(X)
        p_pos = self.zero_.predict_proba(Z)[:, 1]
        Zc = np.column_stack([np.ones(len(Z)), Z[:, self.keep_]])
        params = np.asarray(self.count_.params)
        mu = np.exp(Zc @ params[:-1])
        alpha = max(float(params[-1]), 1e-6)
        size = 1.0 / alpha
        prob_nb = size / (size + mu)
        out = np.zeros((len(Z), self.K))
        out[:, 0] = 1 - p_pos
        top = self.bounds[-1]
        for k in range(1, self.K):
            lo = self.bounds[k - 1] + 1
            hi = self.bounds[k] if k < self.K - 1 else None
            cdf_hi = stats.nbinom.cdf(hi - 1, size, prob_nb) if hi is not None else 1.0  # shifted by 1
            cdf_lo = stats.nbinom.cdf(lo - 2, size, prob_nb) if lo >= 2 else 0.0
            out[:, k] = p_pos * (cdf_hi - cdf_lo)
        return _normalise(out)


# ----------------------------------------------------------------------------- tree ensemble & neural network

class RandomForestOrdinal:
    """Nominal multi-class random forest. The pre-specified version uses class_weight='balanced_subsample', which
    reweights rare classes and therefore shifts the predicted probabilities; balanced=False is the unweighted
    robustness variant."""

    def __init__(self, n_classes: int, n_estimators: int = 500, min_samples_leaf: int = 3, seed: int = 0,
                 balanced: bool = True):
        self.K = n_classes
        self.m_ = make_pipeline(SimpleImputer(strategy="median"),
                                RandomForestClassifier(n_estimators=n_estimators, min_samples_leaf=min_samples_leaf,
                                                       class_weight="balanced_subsample" if balanced else None,
                                                       random_state=seed, n_jobs=-1))

    def fit(self, X, y_class, y_count=None, meta=None):
        self.classes_seen_ = np.unique(y_class)
        self.m_.fit(X, y_class)
        return self

    def predict_proba(self, X, meta=None):
        p = np.full((len(X), self.K), EPS)
        p[:, self.classes_seen_] = self.m_.predict_proba(X)
        return _normalise(p)


class NominalClassifier:
    """The classifier group (the author's decision of 3 Dec 2026): standard nominal multi-class classifiers that ignore
    the order of the classes, reported next to the ordinal families and outside ENS, to show whether using the order
    helps. Median imputation (fitted on the training rows), scaling where the model needs it, fixed settings, no
    tuning, no class weights; the probabilities of classes absent from a training window are EPS."""

    def __init__(self, n_classes: int, estimator, scale: bool):
        self.K = n_classes
        steps = [SimpleImputer(strategy="median")] + ([StandardScaler()] if scale else []) + [estimator]
        self.m_ = make_pipeline(*steps)

    def fit(self, X, y_class, y_count=None, meta=None):
        self.classes_seen_ = np.unique(y_class)
        self.m_.fit(X, y_class)
        return self

    def predict_proba(self, X, meta=None):
        p = np.full((len(X), self.K), EPS)
        p[:, self.classes_seen_] = self.m_.predict_proba(X)
        return _normalise(p)


class SmallMLP:
    def __init__(self, n_classes: int, hidden: int = 16, alpha: float = 1e-2, seed: int = 0):
        self.K = n_classes
        self.m_ = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                MLPClassifier(hidden_layer_sizes=(hidden,), alpha=alpha, max_iter=2000,
                                              early_stopping=False, random_state=seed))

    def fit(self, X, y_class, y_count=None, meta=None):
        self.classes_seen_ = np.unique(y_class)
        self.m_.fit(X, y_class)
        return self

    def predict_proba(self, X, meta=None):
        p = np.full((len(X), self.K), EPS)
        p[:, self.classes_seen_] = self.m_.predict_proba(X)
        return _normalise(p)


# ----------------------------------------------------------------------------- point-in-time recency rule

class RecentPITRule:
    """Class shares among the 10 IPOs listed most recently before the decision time, using only what was
    observable then: a streak still running after k observed limit-up closes counts as 'at least k' and its
    mass is spread uniformly over the classes it can still reach. The shares are pre-computed per IPO in the
    dataset (columns ``r_pit_share_c0..c4_<t>``) and passed through ``meta``."""

    def __init__(self, n_classes: int, prefix: str = "r_pit_share_c", alpha: float = 0.25, scale: float | None = 10):
        self.K, self.prefix, self.alpha, self.scale = n_classes, prefix, alpha, scale

    def fit(self, X, y_class, y_count=None, meta=None):
        return self

    def predict_proba(self, X, meta=None):
        cols = [c for c in meta.columns if c.startswith(self.prefix)]
        # shares of 10 IPOs -> counts with light smoothing; all-history shares are used as they are
        p = meta[cols].to_numpy(dtype=float) * (self.scale or 1.0) + (self.alpha if self.scale else 1e-3)
        p = np.nan_to_num(p, nan=self.alpha)
        # v3 correction: these are pseudo-counts (up to 10.25), not probabilities. The earlier version passed them
        # through _normalise, which clips at 1 BEFORE normalising, so every class seen among the last ten IPOs got
        # the same weight and the rule became nearly uniform. Normalise the counts directly.
        p = p / p.sum(axis=1, keepdims=True)
        return _normalise(p)


# ----------------------------------------------------------------------------- simple learned reference

class DemandLogit(OrdinalLogit):
    """Ordinal logit on one pre-specified demand variable (the 'one-number' learned reference)."""

    def __init__(self, n_classes: int, column: str, l2: float = 1.0):
        super().__init__(n_classes, l2)
        self.column = column

    def fit(self, X, y_class, y_count=None, meta=None):
        return super().fit(meta[[self.column]].astype(float), y_class)

    def predict_proba(self, X, meta=None):
        return super().predict_proba(meta[[self.column]].astype(float))


# ----------------------------------------------------------------------------- stacked monotone threshold GBM

class StackedThresholdGBM:
    """One LightGBM model on the stacked data {(x, k) -> 1[y > k]} with the threshold k as a feature carrying a
    decreasing monotone constraint, so P(y > k) cannot increase with k and thresholds share strength."""

    def __init__(self, n_classes: int, bounds=(0, 3, 6, 9), n_estimators: int = 300, learning_rate: float = 0.03,
                 num_leaves: int = 7, min_child_samples: int = 15, seed: int = 0):
        self.K, self.bounds = n_classes, bounds
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=min_child_samples, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                           reg_lambda=1.0, random_state=seed, verbose=-1, n_jobs=1)

    def _stack(self, X):
        Xn = np.asarray(X, dtype=float)
        rows = [np.column_stack([Xn, np.full(len(Xn), b, dtype=float)]) for b in self.bounds]
        return np.vstack(rows)

    def fit(self, X, y_class, y_count=None, meta=None):
        import lightgbm as lgb
        y = np.asarray(y_class)
        Z = self._stack(X)
        t = np.concatenate([(y > k).astype(int) for k in range(self.K - 1)])
        mono = [0] * np.asarray(X).shape[1] + [-1]
        self.m_ = lgb.LGBMClassifier(**self.params, monotone_constraints=mono).fit(Z, t)
        return self

    def predict_proba(self, X, meta=None):
        n = len(X)
        p = self.m_.predict_proba(self._stack(X))[:, 1].reshape(len(self.bounds), n).T
        return exceed_to_class(p)


# ----------------------------------------------------------------------------- discrete-time hazard

class DiscreteHazard:
    """Discrete-time hazard model fitted by penalized logistic regression on person-day data.
    For trading day j = 1..J (J = top-class threshold + 1 = 10) the hazard h_j(x) = P(day j is NOT a limit-up
    close | days 1..j-1 were), with day-specific intercepts (days >= 7 pooled) and common slopes. An IPO with
    streak y contributes days 1..min(y+1, J); streaks of J or more days are right-censored at day J.
    Class probabilities follow from the implied survival curve: P(y = k) = S(k) h_{k+1}, P(y >= J) = S(J)."""

    def __init__(self, n_classes: int, bounds=(0, 3, 6, 9), C: float = 1.0, pool_from: int = 7):
        self.K, self.bounds, self.C, self.pool_from = n_classes, bounds, C, pool_from
        self.J = bounds[-1] + 1

    DAY_SCALE = 10.0  # day dummies are scaled up so that the L2 penalty on their coefficients is negligible:
    # the baseline hazards are effectively unpenalised and only the covariate slopes are shrunk

    def _day_dummies(self, j: np.ndarray) -> np.ndarray:
        levels = list(range(1, self.pool_from)) + [self.pool_from]
        jj = np.minimum(j, self.pool_from)
        return self.DAY_SCALE * np.column_stack([(jj == lv).astype(float) for lv in levels])

    def fit(self, X, y_class, y_count=None, meta=None):
        self.prep_ = make_pipeline(SimpleImputer(strategy="median"), StandardScaler()).fit(X)
        Z = self.prep_.transform(X)
        y = np.asarray(y_count, dtype=int)
        rows, days, events = [], [], []
        for i in range(len(Z)):
            last = min(y[i] + 1, self.J)
            for j in range(1, last + 1):
                rows.append(i)
                days.append(j)
                events.append(int(j == y[i] + 1))
        rows, days, events = np.array(rows), np.array(days), np.array(events)
        D = np.column_stack([self._day_dummies(days), Z[rows]])
        self.m_ = LogisticRegression(C=self.C, max_iter=5000, fit_intercept=False).fit(D, events)
        return self

    def predict_proba(self, X, meta=None):
        Z = self.prep_.transform(X)
        n = len(Z)
        h = np.empty((n, self.J))
        for j in range(1, self.J + 1):
            D = np.column_stack([self._day_dummies(np.full(n, j)), Z])
            h[:, j - 1] = self.m_.predict_proba(D)[:, 1]
        surv = np.cumprod(1 - h, axis=1)  # S(j) = P(y >= j)
        pmf = np.empty((n, self.J + 1))
        pmf[:, 0] = h[:, 0]
        for k in range(1, self.J):
            pmf[:, k] = surv[:, k - 1] * h[:, k]
        pmf[:, self.J] = surv[:, self.J - 1]
        out = np.zeros((n, self.K))
        edges = [-1] + list(self.bounds) + [self.J]
        for c in range(self.K):
            lo, hi = edges[c] + 1, edges[c + 1]
            out[:, c] = pmf[:, lo:hi + 1].sum(axis=1) if c < self.K - 1 else pmf[:, lo:].sum(axis=1)
        return _normalise(out)


# ----------------------------------------------------------------------------- registry

def make_model(name: str, n_classes: int, bounds=(0, 3, 6, 9), demand_column: str | None = None, **hp):
    if name == "rule_all":
        return FrequencyRule(n_classes, "all")
    if name == "rule_recent":
        return FrequencyRule(n_classes, "recent", n_recent=hp.get("n_recent", 10))
    if name == "rule_mode":
        return MostFrequentRule(n_classes)
    if name == "rule_demand":
        return DemandLevelRule(n_classes, demand_column)
    if name == "rule_recent_pit":
        return RecentPITRule(n_classes)
    if name == "random_forest_nw":
        return RandomForestOrdinal(n_classes, min_samples_leaf=hp.get("min_samples_leaf", 3), seed=hp.get("seed", 0),
                                   balanced=False)
    if name == "demand_logit":
        return DemandLogit(n_classes, demand_column, l2=hp.get("l2", 1.0))
    if name == "stacked_gbm":
        return StackedThresholdGBM(n_classes, bounds, num_leaves=hp.get("num_leaves", 7),
                                   n_estimators=hp.get("n_estimators", 300), seed=hp.get("seed", 0))
    if name == "hazard_logit":
        return DiscreteHazard(n_classes, bounds, C=hp.get("C", 1.0))
    if name == "ordinal_logit":
        return OrdinalLogit(n_classes, l2=hp.get("l2", 1.0))
    if name == "threshold_logit":
        return ThresholdLogistic(n_classes, C=hp.get("C", 1.0))
    if name == "threshold_gbm":
        return ThresholdGBM(n_classes, n_estimators=hp.get("n_estimators", 200), num_leaves=hp.get("num_leaves", 5),
                            learning_rate=hp.get("learning_rate", 0.03), seed=hp.get("seed", 0))
    if name == "hurdle_nb":
        return HurdleNB(n_classes, bounds, C=hp.get("C", 1.0), l2_count=hp.get("l2_count", 0.5))
    if name == "random_forest":
        return RandomForestOrdinal(n_classes, min_samples_leaf=hp.get("min_samples_leaf", 3), seed=hp.get("seed", 0))
    if name == "mlp":
        return SmallMLP(n_classes, hidden=hp.get("hidden", 16), alpha=hp.get("alpha", 1e-2), seed=hp.get("seed", 0))
    # the classifier group (3 Dec 2026): settings of the course (W4, W5) and, for the two boosting models, those of
    # the ordinal stacked LightGBM, so that the ordinal and the nominal version of the same learner are comparable
    if name == "multinomial_logit":
        from sklearn.linear_model import LogisticRegression as _LR
        return NominalClassifier(n_classes, _LR(C=hp.get("C", 1.0), max_iter=5000), scale=True)
    if name == "svm":
        # class probabilities by Platt scaling fitted inside the training rows (course W7: CalibratedClassifierCV with
        # ensemble=False; SVC(probability=True) is deprecated in scikit-learn 1.9); 3 folds, because the first
        # window has only 4 training IPOs in class 10+
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.svm import SVC
        return NominalClassifier(n_classes, CalibratedClassifierCV(
            SVC(kernel="rbf", C=hp.get("C", 1.0), gamma="scale", random_state=hp.get("seed", 0)),
            method="sigmoid", cv=3, ensemble=False), scale=True)
    if name == "hist_gbm":
        from sklearn.ensemble import HistGradientBoostingClassifier
        return NominalClassifier(n_classes, HistGradientBoostingClassifier(
            learning_rate=hp.get("learning_rate", 0.03), max_iter=hp.get("n_estimators", 300),
            max_leaf_nodes=hp.get("num_leaves", 7), early_stopping=False, random_state=hp.get("seed", 0)), scale=False)
    if name == "lgbm_multiclass":
        import lightgbm as lgb
        return NominalClassifier(n_classes, lgb.LGBMClassifier(
            objective="multiclass", n_estimators=hp.get("n_estimators", 300), learning_rate=hp.get("learning_rate", 0.03),
            num_leaves=hp.get("num_leaves", 7), verbose=-1, random_state=hp.get("seed", 0), n_jobs=2), scale=False)
    raise KeyError(name)


# small tuning grids searched on the inner validation window (RPS)
GRIDS = {
    "ordinal_logit": [{"l2": v} for v in (0.1, 1.0, 10.0)],
    "threshold_logit": [{"C": v} for v in (0.1, 1.0, 10.0)],
    "threshold_gbm": [{"num_leaves": nl, "n_estimators": ne} for nl in (3, 7) for ne in (100, 300)],
    "hurdle_nb": [{"C": c, "l2_count": a} for c in (0.3, 3.0) for a in (0.1, 1.0)],
    "random_forest": [{"min_samples_leaf": v} for v in (2, 5)],
    "mlp": [{"alpha": v} for v in (1e-3, 1e-1)],
}
RULES = ("rule_mode", "rule_all", "rule_recent", "rule_recent_pit", "rule_demand")  # rule_all_pit removed with r_pitall (3 Dec 2026)
ROBUSTNESS_MODELS = ("random_forest_nw",)
SIMPLE = ("demand_logit",)
LEARNED = ("ordinal_logit", "threshold_logit", "stacked_gbm", "hazard_logit", "hurdle_nb", "random_forest", "mlp")
CLASSIFIERS = ("multinomial_logit", "svm", "hist_gbm", "lgbm_multiclass")   # nominal, outside ENS (3 Dec 2026)
# fixed hyper-parameters for the pre-registered runs (no tuning on the small time windows)
FIXED_HP = {"ordinal_logit": {"l2": 1.0}, "threshold_logit": {"C": 0.3}, "stacked_gbm": {"num_leaves": 7, "n_estimators": 300},
            "hazard_logit": {"C": 0.3}, "hurdle_nb": {"C": 0.3, "l2_count": 0.5}, "random_forest": {"min_samples_leaf": 3},
            "mlp": {"hidden": 16, "alpha": 1e-1}, "demand_logit": {"l2": 1.0},
            "random_forest_nw": {"min_samples_leaf": 3},
            "multinomial_logit": {"C": 1.0}, "svm": {"C": 1.0},
            "hist_gbm": {"num_leaves": 7, "n_estimators": 300, "learning_rate": 0.03},
            "lgbm_multiclass": {"num_leaves": 7, "n_estimators": 300, "learning_rate": 0.03}}
