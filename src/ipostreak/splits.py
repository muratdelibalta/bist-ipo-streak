"""Leakage-free, time-ordered validation (rolling origin by listing date).

A test window is a calendar period (half-year by default). ``rolling_origin`` puts into the training set the IPOs
that started trading before the window and whose ``known_date`` precedes the window start. In the pipeline the known
date is ``features.class_known_date`` (close of the 10th trading day after listing, the moment the class is fixed
whatever the streak), so the rule does not depend on the outcome; step 10 further keeps only training IPOs known
before the EARLIEST decision time (t0 or t1) of the window's test IPOs, because some decision times precede the
window start. Hyper-parameters are fixed (models.FIXED_HP); ``inner_validation`` is used only by the tuned
robustness variant. ``label_known_date`` is the older outcome-dependent rule (end of the streak or top class), kept
for the unit test of ``rolling_origin`` and not used by the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Fold:
    name: str
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    train_idx: np.ndarray
    test_idx: np.ndarray


def label_known_date(first_day: pd.Series, streak: pd.Series, top_class_min: int, trading_days=None) -> pd.Series:
    """Date on which the class label of each IPO became known: the first non-limit close, or the day the
    streak reached the top class. Approximated with calendar days when the trading calendar is not given
    (1 trading day ~ 1.45 calendar days)."""
    days = np.where(streak >= top_class_min, top_class_min, streak + 1)
    if trading_days is None:
        return pd.to_datetime(first_day) + pd.to_timedelta(np.ceil(days * 1.45), unit="D")
    cal = np.asarray(sorted(trading_days))
    out = []
    for d0, k in zip(pd.to_datetime(first_day), days):
        pos = np.searchsorted(cal, np.datetime64(d0)) + int(k) - 1
        out.append(pd.Timestamp(cal[min(pos, len(cal) - 1)]))
    return pd.Series(out, index=first_day.index)


def rolling_origin(first_day: pd.Series, known_date: pd.Series, first_test_start: str, freq: str = "6MS",
                   end: str | None = None) -> list[Fold]:
    """Expanding-window folds. ``freq`` is a pandas offset alias: '6MS' half-years, 'YS' years, 'QS' quarters."""
    fd = pd.to_datetime(first_day)
    kd = pd.to_datetime(known_date)
    last = pd.Timestamp(end) if end else fd.max() + pd.Timedelta(days=1)
    starts = pd.date_range(first_test_start, last, freq=freq)
    folds = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else last + pd.Timedelta(days=1)
        test = np.where((fd >= s) & (fd < e))[0]
        train = np.where((fd < s) & (kd < s))[0]
        if len(test) == 0 or len(train) < 20:
            continue
        folds.append(Fold(f"{s:%Y-%m}", s, e - pd.Timedelta(days=1), train, test))
    return folds


def inner_validation(train_idx: np.ndarray, first_day: pd.Series, frac: float = 0.25) -> tuple[np.ndarray, np.ndarray]:
    """Split a training set into fit / validation by time: the latest ``frac`` of IPOs form the validation window."""
    fd = pd.to_datetime(first_day).iloc[train_idx]
    order = np.argsort(fd.to_numpy())
    cut = int(round(len(order) * (1 - frac)))
    return train_idx[order[:cut]], train_idx[order[cut:]]
