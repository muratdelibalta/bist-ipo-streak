"""Feature blocks and decision times.

Decision times
  t0 = publication timestamp of the LAST offer document (sale announcement, prospectus, price report, exchange
       primary-market announcement) published before t1, i.e. when company and offer terms are fully public;
  t1 = publication timestamp of the IPO result announcement (fallback: the trading day before listing, 18:00),
       i.e. when demand became public; always before the first trade.

Blocks (column prefixes)
  c_  company: size, profitability, leverage, valuation at the offer price      (from KAP documents)
  o_  offer: size, structure, allocation, sale and distribution method           (from KAP documents + BIST)
  d_  demand: participants and oversubscription                                  (from result announcements)
  r_  recent market: earlier IPOs' streaks as known at the decision time, IPO pace, market return
      (computed from our own labels and the bulletin panel; strictly time-stamped)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TOP_CLASS_MIN = 10  # streak >= 10 trading days is the top class; the label is known once this is reached


def decision_times(universe: pd.DataFrame, docs: pd.DataFrame | None) -> pd.DataFrame:
    """t0/t1 per IPO from disclosure timestamps (``docs``: code, kind, publish_ts)."""
    out = universe[["code", "first_day"]].copy()
    out["first_day"] = pd.to_datetime(out.first_day)
    t0 = pd.Series(pd.NaT, index=out.index, dtype="datetime64[ns]")
    t1 = pd.Series(pd.NaT, index=out.index, dtype="datetime64[ns]")
    if docs is not None and len(docs):
        d = docs.copy()
        d["publish_ts"] = pd.to_datetime(d.publish_ts)
        first_by = d.groupby(["code", "kind"]).publish_ts.min().unstack()
        if "sonuc" in first_by:
            t1 = out.code.map(first_by["sonuc"])
    if "t1_document_ts" in universe.columns:  # first result document whose text names the IPO (step 7)
        t1 = pd.to_datetime(universe["t1_document_ts"], errors="coerce").where(lambda s: s.notna(), t1)
        # t0 = publication of the LAST offer document (sale announcement, prospectus, price report, exchange
        # announcement) published before t1 / the first trade: every C and O input is public at t0
        offer_docs = d[d.kind.isin(("tssd", "izahname", "ftr", "birincil"))].merge(
            out[["code", "first_day"]].assign(t1=t1.values), on="code")
        cutoff = offer_docs.t1.fillna(offer_docs.first_day)
        offer_docs = offer_docs[offer_docs.publish_ts < cutoff]
        t0 = out.code.map(offer_docs.groupby("code").publish_ts.max())
        out["t_offer_first"] = out.code.map(offer_docs.groupby("code").publish_ts.min())
    # fallbacks: 10 trading days (~14 calendar days) before listing for t0; the evening before listing for t1
    out["t0"] = t0.fillna(out.first_day - pd.Timedelta(days=14))
    out["t1"] = t1.fillna(out.first_day - pd.Timedelta(days=1) + pd.Timedelta(hours=18))
    # t1 must be before the first trade and not before t0
    bad = out.t1 >= out.first_day + pd.Timedelta(hours=9, minutes=55)
    out.loc[bad, "t1"] = out.loc[bad, "first_day"] - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
    out["t0"] = np.minimum(out.t0, out.t1)
    if "t_offer_first" not in out:
        out["t_offer_first"] = pd.NaT
    out["t_offer_first"] = pd.to_datetime(out.t_offer_first).fillna(out.t0)
    out["t0_source"] = np.where(t0.notna(), "disclosure", "fallback")
    out["t1_source"] = np.where(t1.notna(), "disclosure", "fallback")
    return out


# ----------------------------------------------------------------------------- recent-market block

def market_proxy(panel: pd.DataFrame) -> pd.Series:
    """Daily cross-sectional median return of all ordinary shares: a market index proxy that needs no
    external index data. Index = date, value = log return."""
    p = panel[["date", "code", "close", "prev_close"]].dropna()
    p = p[(p.close > 0) & (p.prev_close > 0)]
    r = np.log(p.close / p.prev_close)
    return r.groupby(p.date).median().sort_index()


CLOSE_HOUR = 18.25  # a trading day's close is treated as public from 18:15: continuous trading ends at 18:00 and the
# closing auction fixes the close a few minutes later (v3; the first version used 18:00)


def observed_closes(first_day: pd.Timestamp, t: pd.Timestamp, calendar: np.ndarray) -> int:
    """Number of trading-day closes of an IPO listed on ``first_day`` that were public at time ``t``."""
    start = np.searchsorted(calendar, np.datetime64(pd.Timestamp(first_day).normalize()))
    last_public_day = (t - pd.Timedelta(hours=CLOSE_HOUR)).normalize()
    end = np.searchsorted(calendar, np.datetime64(last_public_day), side="right")
    return max(0, int(end - start))


def pit_state(streak: int, n_obs: int) -> tuple[int, bool]:
    """(observed limit-up closes, ended?) of an IPO given its final streak and the closes public so far."""
    if streak < n_obs:          # the first non-limit close is already public
        return streak, True
    return n_obs, False         # still at the limit on every public close: at least n_obs


def class_spread(lower: int, ended: bool, bounds=(0, 3, 6, 9)) -> np.ndarray:
    """Class vector of one IPO at a decision time: one-hot if its class is determined, otherwise uniform over the
    classes a streak of at least ``lower`` days can still reach."""
    k = len(bounds) + 1
    cls = int(sum(lower > b for b in bounds))
    v = np.zeros(k)
    if ended or cls == k - 1:
        v[cls] = 1.0
    else:
        v[cls:] = 1.0 / (k - cls)
    return v


def recent_market_block(code: str, t: pd.Timestamp, labels: pd.DataFrame, calendar: np.ndarray,
                        mkt: pd.Series, universe: pd.DataFrame) -> dict:
    """Recent-market features as they were public at time ``t``: earlier IPOs enter with the closes observed by t
    only (a running streak counts as 'at least k'); market returns use closes before t."""
    # sorted by first day, then by code: IPOs listed on the same day (14 days in the sample) must enter the last-5 and
    # last-10 windows in the same order whatever the row order of the input (3 Dec 2026: adding HATSN reordered the rows
    # and swapped TERA/AHGAZ, both 22.12.2022, at the edge of the window of EKSUN and AKFYE)
    lab = labels[(pd.to_datetime(labels.first_day) < t) & (labels.code != code)].sort_values(["first_day", "code"], kind="stable")
    states = [pit_state(int(s), observed_closes(pd.Timestamp(fd), t, calendar)) for s, fd in zip(lab.streak, lab.first_day)]
    obs = np.array([s[0] for s in states]) if states else np.array([])
    ended = np.array([s[1] for s in states]) if states else np.array([], dtype=bool)
    fds = pd.to_datetime(lab.first_day)
    last10 = slice(max(0, len(lab) - 10), len(lab))
    last5 = slice(max(0, len(lab) - 5), len(lab))
    out = {
        "r_n_ipos_90d": int((fds >= t - pd.Timedelta(days=90)).sum()),
        "r_n_ipos_30d": int((fds >= t - pd.Timedelta(days=30)).sum()),
        # observed streak so far (a lower bound for running streaks)
        "r_last5_mean_obs_streak": float(obs[last5].mean()) if len(obs) else np.nan,
        "r_last10_mean_obs_streak": float(obs[last10].mean()) if len(obs) else np.nan,
        "r_last10_share_obs_ge5": float((obs[last10] >= 5).mean()) if len(obs) else np.nan,
        "r_last10_share_zero": float(((obs[last10] == 0) & ended[last10]).mean()) if len(obs) else np.nan,
        "r_last10_share_running": float((~ended[last10]).mean()) if len(obs) else np.nan,
        "r_n_running_streaks": int((~ended[-30:]).sum()) if len(obs) else 0,
        "r_days_since_last_ipo": float((t - fds.max()).days) if len(fds) else np.nan,
    }
    shares = np.mean([class_spread(int(o), bool(e)) for o, e in zip(obs[last10], ended[last10])], axis=0) if len(obs) else np.full(5, np.nan)
    for k, v in enumerate(shares):
        out[f"r_pit_share_c{k}"] = float(v)
    # climatology at the decision time: class shares of ALL earlier IPOs with their state public at t
    allsh = np.mean([class_spread(int(o), bool(e)) for o, e in zip(obs, ended)], axis=0) if len(obs) else np.full(5, np.nan)
    for k, v in enumerate(allsh):
        out[f"r_pitall_share_c{k}"] = float(v)
    # market return over the 20 trading days before t
    m = mkt[mkt.index < t.normalize()]
    out["r_mkt_ret_20d"] = float(m.tail(20).sum()) if len(m) else np.nan
    out["r_mkt_ret_60d"] = float(m.tail(60).sum()) if len(m) else np.nan
    out["r_mkt_vol_20d"] = float(m.tail(20).std()) if len(m) >= 5 else np.nan
    # offerings already scheduled at t: IPOs whose t0 <= t and first day > t (publicly announced, not yet listed)
    u = universe
    # first offer document public by t, not yet listed (offerings that were later withdrawn are not in the sample)
    sched = u[(pd.to_datetime(u.t_offer_first) <= t) & (pd.to_datetime(u.first_day) > t) & (u.code != code)]
    out["r_n_scheduled_offerings"] = int(len(sched))
    # regime marker known at t: equal allocation of the retail tranche mandatory from 30 March 2023 (SPK i-SPK.128.21)
    out["r_regime_equal_alloc"] = float(t >= pd.Timestamp("2023-03-30"))
    return out


def class_known_date(first_day: pd.Series, calendar: np.ndarray, top: int = TOP_CLASS_MIN) -> pd.Series:
    """Date after which the 5-class label of an IPO is determined for sure, whatever its outcome: the close of its
    ``top``-th trading day (a streak either ended before or reached the top class). Outcome-independent, so the
    training rule 'class known before the forecast origin' cannot select on the target."""
    out = []
    for d0 in pd.to_datetime(first_day):
        pos = np.searchsorted(calendar, np.datetime64(d0.normalize())) + top - 1
        out.append(pd.Timestamp(calendar[min(pos, len(calendar) - 1)]) + pd.Timedelta(hours=CLOSE_HOUR))
    return pd.Series(out, index=first_day.index)


# ----------------------------------------------------------------------------- company / offer / demand blocks

def _num(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


T0_DOCS = ("tssd", "ftr", "izahname", "birincil")


def _t0(row: pd.Series, field: str) -> float:
    """Value of a parsed field only if it comes from a document public at t0 (offer documents or a manual
    correction of one); values parsed from the result announcement are t1 information and are ignored here."""
    src = str(row.get(f"{field}__src", ""))
    if src in T0_DOCS or src.startswith("manual"):
        return _num(row.get(field))
    return np.nan


def _ratio(a: float, b: float) -> float:
    return a / b if (not np.isnan(a) and not np.isnan(b) and b != 0) else np.nan


def offer_and_company_block(row: pd.Series) -> dict:
    """Offer (o_) and company (c_) features, from documents public at t0 only. The offer price is the reference
    price of the first bulletin day, which equals the announced fixed price; six 2021 IPOs were sold with a price
    range, for which the final price within the published range is used (flag o_price_range)."""
    price = _num(row.get("ipo_price"))
    shares = _t0(row, "shares_offered_nominal")
    new = _t0(row, "new_shares_nominal")
    existing = _t0(row, "existing_shares_nominal")
    cap_after = _t0(row, "capital_after")
    cap_before = _t0(row, "capital_before")
    if np.isnan(cap_after) and not np.isnan(cap_before) and not np.isnan(new):
        cap_after = cap_before + new
    size_tl = price * shares if not (np.isnan(price) or np.isnan(shares)) else np.nan
    mcap = price * cap_after if not (np.isnan(price) or np.isnan(cap_after)) else np.nan
    profit, profit_prev = _t0(row, "net_profit"), _t0(row, "net_profit_prev")
    revenue, revenue_prev = _t0(row, "revenue"), _t0(row, "revenue_prev")
    equity, assets = _t0(row, "equity"), _t0(row, "total_assets")
    ff = _t0(row, "free_float_pct")
    method = str(row.get("sale_method_text", "")).lower() if str(row.get("sale_method_text__src", "")) in T0_DOCS else ""
    out = {
        "o_log_offer_size_tl": np.log(size_tl) if size_tl and size_tl > 0 else np.nan,
        "o_log_price": np.log(price) if price and price > 0 else np.nan,
        "o_free_float": ff / 100 if not np.isnan(ff) else _ratio(shares, cap_after),
        "o_share_existing": _ratio(existing, shares),
        "o_has_additional_sale": float(not np.isnan(_t0(row, "additional_sale_nominal"))),
        "o_sale_on_exchange": float(bool(row.get("sold_on_exchange", False))),
        "o_star_market": float(str(row.get("listing_market", "")).startswith("Yıldız")) if pd.notna(row.get("listing_market")) else np.nan,
        "o_price_range": float(_num(row.get("price_range_offer")) == 1),
        "c_log_mcap": np.log(mcap) if mcap and mcap > 0 else np.nan,
        "c_valuation_discount_pct": _t0(row, "valuation_discount_pct"),
        # ratios between lines of the same financial table are unit-free (TL vs thousand TL does not matter)
        "c_loss": float(profit < 0) if not np.isnan(profit) else np.nan,
        "c_profit_margin": _ratio(profit, revenue),
        "c_revenue_growth": np.log(revenue / revenue_prev) if (revenue > 0 and revenue_prev > 0) else np.nan,
        "c_profit_growth_sign": float(np.sign(profit - profit_prev)) if not (np.isnan(profit) or np.isnan(profit_prev)) else np.nan,
        "c_roe": _ratio(profit, equity) if equity and equity > 0 else np.nan,
        "c_equity_to_assets": _ratio(equity, assets),
    }
    return _bounded(out)


SIZE_MIN, SIZE_MAX = 2e7, 1e11  # plausible offer size in liras (the smallest IPO of the period raised about 40 million)

BOUNDS = {"o_log_offer_size_tl": (np.log(SIZE_MIN), np.log(SIZE_MAX)), "x_log_offer_size_tl": (np.log(SIZE_MIN), np.log(SIZE_MAX)),
          "o_free_float": (0.01, 1.0), "o_share_existing": (0.0, 1.0), "c_valuation_discount_pct": (0.0, 60.0),
          "c_profit_margin": (-5.0, 5.0), "c_revenue_growth": (-3.0, 3.0), "c_roe": (-5.0, 5.0),
          "c_equity_to_assets": (-1.0, 1.0), "o_log_price": (0.0, np.log(5000)),
          "d_log_participants": (np.log(100), np.log(1e8)), "d_log_participants_retail": (np.log(100), np.log(1e8)),
          "d_log_participants_per_mn_tl": (-1.0, 11.0), "d_alloc_retail_pct": (1.0, 100.0)}


def _bounded(out: dict) -> dict:
    """Plausibility bounds fixed from domain knowledge (not from outcomes): a value outside is a parsing error
    and is set to missing (e.g. a free float above 100% or a retail head count below 100)."""
    for k, (lo, hi) in BOUNDS.items():
        if k in out and not np.isnan(out[k]) and not (lo <= out[k] <= hi):
            out[k] = np.nan
    return out


def demand_block(row: pd.Series, offer: dict) -> dict:
    total = _num(row.get("participants_total"))
    retail = _num(row.get("participants_retail"))
    if not np.isnan(retail) and not np.isnan(total) and retail > total * 1.001:
        retail = np.nan  # v3: an investor group cannot exceed the total (a nominal amount was read as a head count)
    if np.isnan(retail):
        retail = total
    # v3: the denominator of the demand ratios is the realised offer size stated in the result announcement itself
    # (t1 information); the size computed from the offer documents is only the fallback. The audit against the
    # commercial table showed the former to be right for 96.5% and the latter for 89% of the IPOs.
    size_tl = _num(row.get("offer_size_tl"))
    if not (SIZE_MIN <= size_tl <= SIZE_MAX):
        size_tl = np.exp(offer["o_log_offer_size_tl"]) if not np.isnan(offer["o_log_offer_size_tl"]) else np.nan
    out = {
        # realised offer size (t1 information). Not part of the pre-specified demand block: it belongs to the
        # additional v3 block X (prefix x_), so that D keeps its pre-specified definition
        "x_log_offer_size_tl": np.log(size_tl) if (not np.isnan(size_tl) and size_tl > 0) else np.nan,
        "d_log_participants": np.log(total) if total and total > 0 else np.nan,
        "d_log_participants_retail": np.log(retail) if retail and retail > 0 else np.nan,
        "d_log_participants_per_mn_tl": np.log(total / (size_tl / 1e6)) if (total and size_tl and size_tl > 0) else np.nan,
        "d_log_demand_multiple": np.log(_num(row.get("demand_multiple_total"))) if _num(row.get("demand_multiple_total")) > 0 else np.nan,
        "d_log_demand_multiple_retail": np.log(_num(row.get("demand_multiple_retail"))) if _num(row.get("demand_multiple_retail")) > 0 else np.nan,
        "d_log_demand_multiple_inst": np.log(_num(row.get("demand_multiple_inst_dom"))) if _num(row.get("demand_multiple_inst_dom")) > 0 else np.nan,
        # retail share of the offer as reported in the result announcement (t1 information)
        "d_alloc_retail_pct": _num(row.get("alloc_pct_retail")),
        # no result announcement published before the first trade (known at t1)
        "d_result_missing": float(np.isnan(total) and np.isnan(_num(row.get("demand_multiple_total")))),
    }
    return _bounded(out)


BLOCKS = {"C": "c_", "O": "o_", "D": "d_", "R": "r_"}


def block_columns(columns, blocks: str) -> list[str]:
    prefixes = tuple(BLOCKS[b] for b in blocks)
    return [c for c in columns if c.startswith(prefixes)]
