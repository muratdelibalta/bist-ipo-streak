"""Target definition: the limit-up streak of a newly listed share.

The streak is the number of consecutive trading days, counted from the first trading day, on which the
share closed at its upper price limit. It ends on the first day with a close below the limit.

Rules, decided before modelling and documented in the paper:

* The upper limit is taken from Borsa Istanbul's price-limit bulletin (``upper_limit``), never recomputed,
  so tick-size rounding cannot create false negatives.
* A day counts as a limit-up close when ``close == upper_limit`` (exact, after float parsing with a 1e-6
  tolerance). A day with NO trades at all (``volume_shares == 0``) but with the best bid resting at the
  upper limit is also a limit-up day: the book was locked at the ceiling with no seller.
* ``locked_all_day`` additionally requires ``low == high == upper_limit`` (the price never left the ceiling).
* Days on which the share could not trade at all (temporary-halt flag or market closure, no trade, empty book; e.g.
  the 8-14 Feb 2023 closure) neither extend nor end the streak; they are counted in ``halts_in_streak``.
* If the data end while the share is still at the limit, the streak is right-censored (``censored=True``).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

TOL = 1e-6
DEFAULT_BOUNDS = (0, 3, 6, 9)  # classes: 0 | 1-3 | 4-6 | 7-9 | 10+
CLASS_NAMES = ("0", "1-3", "4-6", "7-9", "10+")


@dataclass
class StreakResult:
    code: str
    first_day: pd.Timestamp
    streak: int
    censored: bool
    locked_days: int
    n_days_observed: int
    halts_in_streak: int
    first_free_day: pd.Timestamp | None
    first_free_close: float | None
    ipo_price: float | None
    day1_close: float | None
    first_free_return: float | None  # first_free_close / ipo_price - 1
    notes: str


def is_closed_day(row: pd.Series) -> bool:
    """A day on which the share could not trade at all: halted (temporary-halt flag) or market closed, with no
    trade and an empty book (e.g. the 8-14 Feb 2023 closure after the earthquakes). Such days neither extend nor
    end a streak."""
    vol = row.get("volume_shares")
    no_trade = vol is None or (isinstance(vol, float) and np.isnan(vol)) or vol == 0
    halt = str(row.get("halt", "0")).strip() not in ("", "0", "0.0", "nan", "None")
    bid = row.get("best_bid")
    ask = row.get("best_ask")
    empty_book = (bid is None or np.isnan(bid) or bid == 0) and (ask is None or np.isnan(ask) or ask == 0)
    return bool(no_trade and (halt or empty_book))


def is_limit_up(row: pd.Series) -> bool:
    ul = row.get("upper_limit")
    if ul is None or np.isnan(ul):
        return False
    close = row.get("close")
    if close is not None and not np.isnan(close) and close > 0:
        return abs(close - ul) < TOL
    # no trade: locked book at the ceiling
    vol = row.get("volume_shares")
    bid = row.get("best_bid")
    return bool((vol is None or np.isnan(vol) or vol == 0) and bid is not None and not np.isnan(bid) and abs(bid - ul) < TOL)


def streak_for(panel: pd.DataFrame, code: str, first_day: pd.Timestamp, ipo_price: float | None = None,
               max_days: int = 60) -> StreakResult:
    """Compute the limit-up streak of one share from the daily panel (rows of that code, sorted by date)."""
    g = panel[(panel.code == code) & (panel.date >= first_day)].sort_values("date").head(max_days)
    notes = []
    if g.empty:
        return StreakResult(code, first_day, 0, True, 0, 0, 0, None, None, ipo_price, None, None, "no rows")
    if ipo_price is None:
        ipo_price = float(g.iloc[0].get("reference_price")) if not np.isnan(g.iloc[0].get("reference_price", np.nan)) else None
    streak, locked, halts = 0, 0, 0
    ended, first_free_day, first_free_close = False, None, None
    for _, row in g.iterrows():
        if is_closed_day(row):  # halted / market closed with no trade: skip, the streak continues afterwards
            halts += 1
            continue
        if is_limit_up(row):
            streak += 1
            if (not np.isnan(row.get("low", np.nan)) and not np.isnan(row.get("high", np.nan))
                    and abs(row.low - row.upper_limit) < TOL and abs(row.high - row.upper_limit) < TOL):
                locked += 1
        else:
            ended = True
            first_free_day = row.date
            first_free_close = float(row.close) if not np.isnan(row.close) else None
            break
    if not ended:
        notes.append("censored: still at the limit on the last observed day")
    day1_close = float(g.iloc[0].close) if not np.isnan(g.iloc[0].close) else None
    ffr = (first_free_close / ipo_price - 1) if (first_free_close and ipo_price) else None
    return StreakResult(code, first_day, streak, not ended, locked, len(g), halts, first_free_day, first_free_close,
                        ipo_price, day1_close, ffr, "; ".join(notes))


def streak_class(streak: int, bounds=DEFAULT_BOUNDS) -> int:
    """Ordinal class index: number of thresholds the streak exceeds (0..len(bounds))."""
    return int(sum(streak > b for b in bounds))


def to_frame(results: list[StreakResult]) -> pd.DataFrame:
    df = pd.DataFrame([asdict(r) for r in results])
    df["streak_class"] = df.streak.apply(streak_class)
    df["streak_class_name"] = df.streak_class.apply(lambda k: CLASS_NAMES[k])
    return df
