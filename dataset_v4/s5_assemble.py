"""Step 5 - the data set: one row per IPO, raw units, with a status for every value.

Blocks (definitions in COLUMNS below, written to dataset_v4_columns.csv):
  O  offer terms known at t0            C  company, at the offer price and BEFORE the offer
  D  demand and post-offer ratios (t1)  R  recent market at t0 and t1 (definitions of the 12 November run, recomputed
                                           on the corrected universe and decision times; no model is trained here)
Values are stored as they are read: liras, persons, per cent, multiples. No logarithms.

Usage:  uv run python dataset_v4/s5_assemble.py
Output: data/v4/out/dataset_v4.csv / .parquet, dataset_v4_status.csv, dataset_v4_columns.csv, problems.csv,
        extraction_report.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import DATA, OUT, fold  # noqa: E402
from dataset_v4.qa_gaps import FIN_FIRM  # noqa: E402

COLUMNS = [  # (column, block, unit, Turkish label, definition, source)
    ("o_price", "O", "TL", "Arz fiyatı", "Offer price per share of 1 TL nominal known at t0; for the 4 offers sold with a price range (x_price_range = 1) the midpoint of the range (the final price, t1 information, is x_price_final); the market value and every C ratio use this price", "exchange bulletin (reference price of the first day), sale and result announcements; price ranges: data/manual/price_range_manual.csv"),
    ("o_offer_size_tl", "O", "TL", "Arz büyüklüğü", "Offer price x nominal of the shares offered, additional sale excluded", "sale announcement, result announcement, exchange page"),
    ("o_free_float_pct", "O", "%", "Halka açıklık", "Shares offered (additional sale excluded) / paid-in capital after the offer", "sale announcement, result announcement"),
    ("o_share_existing_pct", "O", "%", "Ortak satışı payı", "Existing shareholders' shares / all shares offered (the rest is newly issued)", "sale announcement, result announcement"),
    ("o_has_additional_sale", "O", "0/1", "Ek satış öngörülmüş mü", "1 if the sale announcement provides for an additional sale", "sale announcement"),
    ("o_valuation_discount_pct", "O", "%", "Halka arz iskontosu", "Discount to the estimated value stated in the price determination report; for a price-range offer the midpoint of the discounts printed for the floor and the ceiling (t0)", "price determination report"),
    ("o_price_stabilisation", "O", "0/1", "Fiyat istikrarı planlanmış mı", "1 if the prospectus (item 26.5, its sub-items 26.5.1-26.5.3 filled in, or its summary) or the price report says that price stabilisation is planned (the daily purchase programme, 'günlük alım uygulaması', is a different commitment and does not count); 0 if it says stabilisation is not planned (also '26.5 ...: Yoktur'); lock-up clauses that merely mention stabilisation do not count", "prospectus, price report"),
    ("o_proceeds_invest_pct", "O", "%", "Fon kullanımı: yatırım", "Share of the company's net proceeds planned for investment (capital expenditure, acquisitions, R&D investment); two independent codings of the prospectus passage must agree; 0 when the coded uses include none", "prospectus (item 28.2), coded twice"),
    ("o_proceeds_debt_pct", "O", "%", "Fon kullanımı: borç ödeme", "Share of the company's net proceeds planned for repaying debt; two independent codings must agree; 0 when the coded uses include none", "prospectus (item 28.2), coded twice"),
    ("o_proceeds_wc_pct", "O", "%", "Fon kullanımı: işletme sermayesi", "Share of the company's net proceeds planned for working capital; two independent codings must agree; 0 when the coded uses include none", "prospectus (item 28.2), coded twice"),
    ("o_lead_ipos_365d", "O", "IPOs", "Aracı kurumun son 1 yıldaki arz sayısı", "IPOs of this data set that the lead manager (publisher of the sale announcement) brought to the market in the 365 days before t0; too low for offers before 28 Jan 2022 (the data set starts in 2021)", "KAP publisher of the sale / result announcement"),
    ("c_firm_age_years", "C", "years", "Firma yaşı", "Year of the listing minus the founding year of the issuer (audited statements' note 1, price report or prospectus; a change of legal form is not a founding)", "audit report, price report, prospectus"),
    ("c_mcap_tl", "C", "TL", "Piyasa değeri (arz öncesi)", "Offer price x paid-in capital BEFORE the offer", "sale / result announcement"),
    ("c_profit_margin_pct", "C", "%", "Net kâr marjı", "Net profit / revenue of the last fiscal year (negative for a loss)", "price report and/or the audited statements of the prospectus (the source of each value: fin_wide_final.csv; status A2 = the same in both)"),
    ("c_revenue_growth_pct", "C", "%", "Hasılat büyümesi", "Revenue of the last fiscal year / revenue of the year before - 1", "price report and/or the audited statements of the prospectus (the source of each value: fin_wide_final.csv; status A2 = the same in both)"),
    ("c_roe_pct", "C", "%", "Özkaynak kârlılığı", "Net profit of the last fiscal year / equity at the last balance sheet (equity > 0)", "price report and/or the audited statements of the prospectus (the source of each value: fin_wide_final.csv; status A2 = the same in both)"),
    ("c_equity_to_assets_pct", "C", "%", "Özkaynak / toplam varlık", "Equity / total assets at the last balance sheet", "price report and/or the audited statements of the prospectus (the source of each value: fin_wide_final.csv; status A2 = the same in both)"),
    ("c_pe", "C", "x", "F/K (arz öncesi)", "Market value before the offer / net profit of the last fiscal year (profit > 0)", "computed"),
    ("c_ev_ebitda", "C", "x", "FD/FAVÖK (arz öncesi)", "(Market value before the offer + net debt) / EBITDA of the last fiscal year (EBITDA > 0)", "computed"),
    ("c_pb", "C", "x", "PD/DD (arz öncesi)", "Market value before the offer / equity at the last balance sheet (equity > 0)", "computed"),
    ("c_netdebt_ebitda", "C", "x", "Net borç / FAVÖK", "Net debt (borrowings - cash) / EBITDA of the last fiscal year (EBITDA > 0)", "computed"),
    ("c_peg", "C", "x", "PEG", "F/K / growth of net profit in per cent (both years profitable, growth > 0)", "computed"),
    ("d_participants", "D", "persons", "Pay alan yatırımcı", "Investors who received shares, all groups", "result announcement"),
    ("d_participants_retail", "D", "persons", "Pay alan yurt içi bireysel yatırımcı", "Domestic retail investors who received shares: the retail tranche plus, since August 2021, the high-application retail tranche (yüksek başvurulu bireysel)", "result announcement"),
    ("d_demand_multiple", "D", "x", "Talep katı (toplam)", "Demanded nominal / planned nominal (the offer without any additional sale), all groups; the stated multiple where the announcement gives no demanded amount", "result announcement"),
    ("d_demand_multiple_retail", "D", "x", "Talep katı (yurt içi bireysel)", "The same for domestic retail (retail plus high-application retail tranche); exists only when the offer was split into tranches", "result announcement"),
    ("d_demand_multiple_inst", "D", "x", "Talep katı (yurt içi kurumsal)", "The same for the domestic institutional tranche; exists only when the offer was split into tranches", "result announcement"),
    ("d_alloc_retail_pct", "D", "%", "Bireysele dağıtılan pay", "Share of the distributed shares that went to domestic retail investors (retail plus high-application retail tranche)", "result announcement"),
    ("d_pe_post", "D", "x", "F/K (arz sonrası)", "Offer price x capital after the offer AS REALISED (capital before + new shares actually issued, result announcement) / net profit of the last fiscal year (profit > 0)", "computed"),
    ("d_pb_post", "D", "x", "PD/DD (arz sonrası)", "Market value after the offer as realised / (equity + cash the company received for the new shares actually issued)", "computed"),
]
BOUNDS = {"c_peg": (0.0005, 100), "c_pe": (0.2, 1000), "c_pb": (0.02, 500), "c_ev_ebitda": (0.2, 1000), "d_pe_post": (0.2, 1000), "d_pb_post": (0.02, 500), "c_netdebt_ebitda": (-100, 200), "c_profit_margin_pct": (-1000, 1000), "c_revenue_growth_pct": (-100, 5000),
          "c_roe_pct": (-1000, 2000), "c_equity_to_assets_pct": (-200, 100.5), "o_free_float_pct": (1, 100), "o_share_existing_pct": (0, 100),
          "o_valuation_discount_pct": (0, 60), "d_alloc_retail_pct": (0, 100), "d_demand_multiple": (0.01, 2000)}
RANK = {"A2": 4, "A": 3, "B+": 2, "M": 2, "B": 1}   # A2: the same amount in two documents (price report and audit report);
#                                                  M: entered by hand from a cited document page (data/manual)


def worst(*sts: str | None) -> str:
    """Status of a value computed from several inputs: the weakest input decides."""
    s = [x for x in sts if isinstance(x, str) and x]
    if not s or any(x not in RANK for x in s):
        return "B" if s else ""
    return min(s, key=lambda x: RANK[x])


def compare_with_v3(df: pd.DataFrame) -> None:
    """How the new values differ from the data set of the 12 November run (same IPOs, same quantities)."""
    import json
    p = DATA / "processed" / "dataset_v3.parquet"
    if not p.exists():
        return
    new = df.set_index("code")
    old = pd.read_parquet(p).set_index("code").reindex(new.index)
    pairs = [("Pay alan yatırımcı", np.exp(old.d_log_participants), new.d_participants, 0.005, 0),
             ("Pay alan bireysel yatırımcı", np.exp(old.d_log_participants_retail), new.d_participants_retail, 0.005, 0),
             ("Toplam talep katı", np.exp(old.d_log_demand_multiple), new.d_demand_multiple, 0.07, 2),
             ("Arz fiyatı (TL)", np.exp(old.o_log_price), new.o_price, 0.002, 2),
             ("Arz büyüklüğü (mn TL)", np.exp(old.o_log_offer_size_tl) / 1e6, new.o_offer_size_tl / 1e6, 0.005, 1),
             ("Halka açıklık (%)", 100 * old.o_free_float, new.o_free_float_pct, 0.01, 1),
             ("Ortak satışı payı (%)", 100 * old.o_share_existing, new.o_share_existing_pct, 0.01, 1),
             ("Halka arz iskontosu (%)", old.c_valuation_discount_pct, new.o_valuation_discount_pct, 0.01, 1)]
    out = []
    for name, a, b, tol, nd in pairs:
        both = a.notna() & b.notna()
        diff = both & ((a - b).abs() > tol * b.abs().clip(lower=1e-9) + 1e-9)
        size = ((a[diff] - b[diff]).abs() / b[diff].abs().clip(lower=1e-9)).sort_values(ascending=False)
        out.append({"field": name, "old_filled": int(a.notna().sum()), "new_filled": int(b.notna().sum()), "both": int(both.sum()),
                    "changed": int(diff.sum()), "changed_10pct": int((size > 0.10).sum()), "new_only": int((a.isna() & b.notna()).sum()),
                    "old_only": int((a.notna() & b.isna()).sum()),
                    "examples": [{"code": c, "old": round(float(a[c]), nd), "new": round(float(b[c]), nd)} for c in size.index[:4]]})
    t1 = ((pd.to_datetime(new.t1) - pd.to_datetime(old.t1)).dt.total_seconds().abs() > 3600)
    t0 = ((pd.to_datetime(new.t0) - pd.to_datetime(old.t0)).dt.total_seconds().abs() > 3600)
    (OUT / "compare_v3_v4.json").write_text(json.dumps({"n": int(len(new)), "fields": out, "t1_changed": int(t1.sum()), "t0_changed": int(t0.sum())},
                                                       ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    uni = docs.universe()
    lab = pd.read_csv(DATA / "processed" / "labels.csv").set_index("code")
    res = pd.read_csv(OUT / "results_wide.csv").set_index("code")
    off = pd.read_csv(OUT / "offer_wide.csv").set_index("code")
    # the company's figures from both documents (step 4d) when the audit reports were read, else the price reports alone
    fin_path = OUT / "fin_wide_final.csv" if (OUT / "fin_wide_final.csv").exists() else OUT / "fin_wide.csv"
    fin = pd.read_csv(fin_path).set_index("code")
    real = pd.read_csv(OUT / "realised_wide.csv").set_index("code")
    lead = pd.read_csv(OUT / "lead_wide.csv").set_index("code") if (OUT / "lead_wide.csv").exists() else pd.DataFrame()
    age = pd.read_csv(OUT / "firm_age.csv").set_index("code") if (OUT / "firm_age.csv").exists() else pd.DataFrame()
    pfacts = pd.read_csv(OUT / "prospectus_facts.csv").set_index("code") if (OUT / "prospectus_facts.csv").exists() else pd.DataFrame()
    proc = pd.read_csv(OUT / "proceeds_coded.csv").set_index("code") if (OUT / "proceeds_coded.csv").exists() else pd.DataFrame()
    # IPOs sold with a price range (the user's decision of 2 Dec 2026, option A, after Hanley 1993, Lowry and Schwert
    # 2004 and Tutuncu 2020): the final price is fixed only after book-building, i.e. it is t1 information. Block O and C
    # (t0) use the MIDPOINT of the range and the midpoint of the two discounts the price report prints for the floor and
    # the ceiling; the post-offer ratios (block D, t1) and x_mcap_post_* use the final price. Bounds, discounts,
    # documents and pages: data/manual/price_range_manual.csv.
    prange_path = DATA / "manual" / "price_range_manual.csv"
    prange = pd.read_csv(prange_path).set_index("code") if prange_path.exists() else pd.DataFrame()
    # (2 Dec 2026, the check of ChatGPT's proposals) values outside BOUNDS whose inputs were verified on the page image
    # (a tiny but real profit or base): published, listed in problems; and use-of-proceeds codings entered by hand
    bv_path = DATA / "manual" / "bounds_verified.csv"
    bounds_ok = set(map(tuple, pd.read_csv(bv_path)[["code", "column"]].values)) if bv_path.exists() else set()
    pm_path = DATA / "manual" / "proceeds_manual.csv"
    proc_man = pd.read_csv(pm_path).set_index("code") if pm_path.exists() else pd.DataFrame()
    rm_path = DATA / "manual" / "realised_manual.csv"
    real_man = pd.read_csv(rm_path).set_index("code") if rm_path.exists() else pd.DataFrame(columns=["new_shares_realised"])
    # (3 Dec 2026, Astra's review) demand and allocation values decided on the page image, each with its document, page
    # and evidence: demand multiples the equality rule below would withhold, retail shares of a table that splits the
    # retail group into natural and legal persons, an applicant count the readers could not settle
    dm_path = DATA / "manual" / "demand_manual.csv"
    dem_man = {(r.code, r.column): r for r in pd.read_csv(dm_path).itertuples()} if dm_path.exists() else {}
    rows, status, problems = [], [], []

    def manual(code: str, col: str, value, st: str):
        """The value of data/manual/demand_manual.csv for (code, col) with status M, else the given one."""
        m = dem_man.get((code, col))
        if m is None:
            return value, st
        problems.append({"code": code, "column": col, "problem": f"entered by hand from {m.document} p. {m.page}: {m.value:g} "
                         f"(computed or read: {'none' if value is None else f'{value:g}'}); {m.note}"})
        return float(m.value), "M"

    def g(tab: pd.DataFrame, code: str, col: str):
        if code in tab.index and col in tab.columns:
            v = tab.loc[code, col]
            return None if pd.isna(v) else v
        return None

    for _, u in uni.iterrows():
        c = u.code
        row: dict = {"code": c, "name_bist": u.name_bist, "first_day": u.first_day.date().isoformat()}
        st: dict = {"code": c}

        def put(col: str, value, stat: str = "") -> None:
            if value is not None and not (isinstance(value, float) and (np.isnan(value) or np.isinf(value))):
                lo, hi = BOUNDS.get(col, (-np.inf, np.inf))
                if not (lo <= float(value) <= hi) and (c, col) in bounds_ok:
                    problems.append({"code": c, "column": col, "problem": f"value {float(value):.4g} outside the plausible range [{lo}, {hi}], "
                                     "inputs verified on the page image (data/manual/bounds_verified.csv): published"})
                elif not (lo <= float(value) <= hi):
                    problems.append({"code": c, "column": col, "problem": f"value {float(value):.4g} outside the plausible range [{lo}, {hi}]: withheld"})
                    row[col], st[col] = np.nan, "X"
                    return
                row[col], st[col] = float(value), stat or "B"
            else:
                row[col], st[col] = np.nan, ("X" if stat == "X" else st.get(col, ""))

        # ---- decision times
        t1 = pd.to_datetime(g(res, c, "t1")) if g(res, c, "t1") else pd.NaT
        if pd.isna(t1):
            t1 = u.first_day - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
            problems.append({"code": c, "column": "t1", "problem": "no result announcement: t1 set to 18:00 on the day before listing"})
        offer_ts = [docs.publish_ts(d) for d in docs.index(c)["disclosures"] if d["kind"] in ("tssd", "ftr", "izahname", "birincil")]
        offer_ts = [t for t in offer_ts if pd.notna(t) and t < t1]
        t0 = max(offer_ts) if offer_ts else u.first_day - pd.Timedelta(days=14)
        # The readers keep prospectus parts, audit and price reports published by the DAY of t0 (docs.known_at_t0); some
        # were published later that same day (KRPLS 10 s, ZERGY 3 h 50 min: Astra's check of 2 Dec 2026). By the plan's
        # definition t0 is the publication of the last offer document before t1, so t0 is moved to the latest such
        # document of that day: the documents read are unchanged and every one of them is now dated before t0.
        if offer_ts:
            same_day = [docs.publish_ts(d) for d in docs.index(c)["disclosures"] if d["kind"] in docs.DATED_KINDS]
            same_day = [t for t in same_day if pd.notna(t) and t > t0 and t.normalize() == t0.normalize() and t < t1]
            if same_day:
                problems.append({"code": c, "column": "t0", "problem": f"t0 moved from {t0} to {max(same_day)}: a prospectus part / audit or price "
                                 "report read for the C and O blocks was published later on the day of t0"})
                t0 = max(same_day)
        if not offer_ts:
            problems.append({"code": c, "column": "t0", "problem": "no offer document before t1: t0 set to 14 days before listing"})
        row.update({"t0": t0, "t1": t1, "t_offer_first": min(offer_ts) if offer_ts else t0})
        for k in ("streak", "streak_class", "streak_class_name", "censored"):
            row[k] = lab.loc[c, k] if c in lab.index else np.nan

        # ---- O
        price, base, ca, cb = g(off, c, "price"), g(off, c, "offered_base"), g(off, c, "capital_after"), g(off, c, "capital_before")
        new, existing = g(off, c, "new_shares"), g(off, c, "existing_shares")
        # the sale announcement names the selling shareholders and no capital increase (step 3 note): no new shares, 0
        # rather than empty (2 Dec 2026: 13 IPOs; KTSKR's realised new shares were left empty for the same reason)
        no_new = "no capital increase" in str(g(off, c, "notes") or "")
        if new is None and no_new:
            new = 0.0
        s_price, s_base = g(off, c, "price__st"), g(off, c, "offered_base__st")
        s_ca, s_cb, s_new = g(off, c, "capital_after__st"), g(off, c, "capital_before__st"), g(off, c, "new_shares__st")
        if no_new and s_new is None:
            s_new = "B"                     # one reading of the sale announcement; the status of o_share_existing_pct stays B
        # price_final: the price the shares were sold at (t1 for a price-range offer); price: the price known at t0
        price_final, s_price_final = price, s_price
        p_lo = g(prange, c, "price_low") if len(prange) else None
        p_hi = g(prange, c, "price_high") if len(prange) else None
        disc_t0 = None
        if p_lo and p_hi:
            price, s_price = (p_lo + p_hi) / 2, "M"
            d_lo, d_hi = g(prange, c, "discount_at_low_pct"), g(prange, c, "discount_at_high_pct")
            disc_t0 = (d_lo + d_hi) / 2 if (d_lo is not None and d_hi is not None) else None
        put("o_price", price, s_price or "")
        put("o_offer_size_tl", price * base if price and base else None, worst(s_price, s_base))
        put("o_free_float_pct", 100 * base / ca if base and ca else None, worst(s_base, s_ca))
        # where the new shares were not read, "existing" is what is left of the offer: an inference, never status A
        put("o_share_existing_pct", 100 * existing / base if (existing is not None and base) else None, worst(s_base, s_new) if new is not None else "B")
        # A where the second reading of 3 Dec 2026 read the same flag, M for a manual correction (s3_offer.py)
        put("o_has_additional_sale", g(off, c, "has_additional_sale"), g(off, c, "has_additional_sale__st") or "B")
        if disc_t0 is not None:
            put("o_valuation_discount_pct", disc_t0, "M")
        else:
            put("o_valuation_discount_pct", g(fin, c, "discount_pct"), g(fin, c, "discount_pct__st") or "")
        put("o_lead_ipos_365d", g(lead, c, "lead_ipos_365d"), (g(lead, c, "lead_manager__st") or "B") if g(lead, c, "lead_manager") else "")
        put("o_price_stabilisation", g(pfacts, c, "stabilisation"), g(pfacts, c, "stabilisation__st") or "")
        for col, key in (("o_proceeds_invest_pct", "invest_pct"), ("o_proceeds_debt_pct", "debt_pct"), ("o_proceeds_wc_pct", "wc_pct")):
            vm = g(proc_man, c, key) if len(proc_man) else None
            if vm is not None:
                put(col, vm, "M")
            else:
                put(col, g(proc, c, key), g(proc, c, key + "__st") or "")
        put("c_firm_age_years", g(age, c, "firm_age_years"), g(age, c, "founded__st") or "")

        # ---- company financials (liras) of the last fiscal year / last balance sheet in the price report
        f = {k: g(fin, c, k) for k in ("revenue", "revenue_prev", "net_profit", "net_profit_prev", "ebitda", "equity", "total_assets", "cash",
                                         "debt_short", "debt_short_ltpart", "debt_long", "net_debt_stated", "operating_profit", "depreciation")}
        fs = {k: g(fin, c, k + "__st") for k in f}
        fu = {k: g(fin, c, k + "__unit") for k in f}

        def same_unit(*keys: str) -> bool:
            """True if the items were printed under the same unit. A table without a stated unit (0) is read as
            liras and goes together with tables in liras; thousand-lira and million-lira tables must not be mixed
            with them: the ratio would be wrong by a factor of 1,000 and still look plausible."""
            # an amount found the same in two documents (A2) has a checked unit: it does not take part in this test
            us = {(1.0 if (fu[k] in (None, 0, 0.0, 1, 1.0)) else float(fu[k])) for k in keys if f[k] is not None and fs.get(k) != "A2"}
            if len(us) > 1:
                problems.append({"code": c, "column": "/".join(keys), "problem": "items printed under different units "
                                 f"({', '.join(f'{k}: {fu[k]:g}' for k in keys if f[k] is not None and fu[k] is not None)}): ratio withheld"})
                return False
            return True

        if f["equity"] is not None and f["total_assets"] is not None and f["equity"] > 1.02 * f["total_assets"] > 0:
            problems.append({"code": c, "column": "equity/total_assets", "problem": f"equity {f['equity']:,.0f} above total assets {f['total_assets']:,.0f}: both withheld"})
            f["equity"] = f["total_assets"] = None
        # Net debt = short-term borrowings + current portion of long-term borrowings + long-term borrowings - cash, all
        # from the one balance-sheet table. It is computed only when cash and BOTH main borrowing lines were read: a
        # sum over the lines that happened to be readable would understate the debt and still look plausible.
        # Where the report states its own net debt for the same date, the two must agree (2 %), else it is withheld.
        debt_parts = [f[k] for k in ("debt_short", "debt_short_ltpart", "debt_long") if f[k] is not None]
        net_debt, s_nd = None, ""
        stated = f["net_debt_stated"]
        if f["cash"] is not None and f["debt_short"] is not None and f["debt_long"] is not None:
            net_debt = sum(debt_parts) - f["cash"]
            s_nd = worst(fs["cash"], *[fs[k] for k in ("debt_short", "debt_short_ltpart", "debt_long") if f[k] is not None])
            if stated is not None:
                if abs(abs(stated) - abs(net_debt)) <= 0.02 * max(abs(net_debt), 1.0):
                    s_nd = "A"                        # the report's own net debt table gives the same amount
                elif abs(abs(stated) - abs(net_debt)) <= 0.06 * max(abs(net_debt), 1.0):
                    # 2-6 % apart (1 Dec 2026: BRLSM, EFORC, ALKLC, EDATA, GIPTA): no borrowing line of any size is missing;
                    # the report's own definition differs a little (lease or other financial liabilities). The value by this
                    # data set's definition is published, one step down, and the case is listed.
                    s_nd = "B"
                    problems.append({"code": c, "column": "net_debt", "problem": f"net debt stated in the report {stated:,.0f}, borrowings - cash from "
                                     f"the balance sheet {net_debt:,.0f}: 2-6 % apart (another definition); the balance-sheet value is published"})
                else:
                    problems.append({"code": c, "column": "net_debt", "problem": f"net debt stated in the report {stated:,.0f}, borrowings - cash from "
                                     f"the balance sheet {net_debt:,.0f}: they differ (a borrowing line not read, or another definition), withheld"})
                    net_debt, s_nd = None, "X"
            elif f["debt_short_ltpart"] is None:
                problems.append({"code": c, "column": "net_debt", "problem": "net debt without the line 'current portion of long-term borrowings' "
                                 "(not printed or not read) and no net debt table in the report to check against"})
        elif f["cash"] is not None and (f["debt_short"] is not None or f["debt_long"] is not None):
            problems.append({"code": c, "column": "net_debt", "problem": "only one of the two borrowing lines was read: net debt not computed"})
        mcap_pre = price * cb if price and cb else None                          # t0 price (midpoint for a range offer)
        mcap_post = price_final * ca if price_final and ca else None            # after the offer: the price sold at
        np_, npp, rev, revp, eb, eq, ta = f["net_profit"], f["net_profit_prev"], f["revenue"], f["revenue_prev"], f["ebitda"], f["equity"], f["total_assets"]
        # EBITDA, one definition for every IPO (30 Nov 2026): operating profit + depreciation and amortisation of the
        # fiscal year (cash-flow statement). The EBITDA the report prints is used where this cannot be computed or is more
        # than 10 % away from it (1 Dec 2026); the source is kept in x_ebitda_src and such cases are listed.
        eb_src, s_eb = "", fs["ebitda"]
        op, dep = f["operating_profit"], f["depreciation"]
        eb_calc = op + abs(dep) if (op is not None and dep is not None and same_unit("operating_profit", "depreciation")) else None
        if eb_calc is not None and eb is not None and eb_calc and abs(eb - eb_calc) > 0.10 * abs(eb_calc) and fs["ebitda"] != "X":
            # the report prints its own EBITDA and the sum is more than 10 % off: the depreciation read was most likely a
            # part of the expense breakdown (CVKMD: 115,084 from the general expenses, 420.5 m against the report's
            # 481.8 m; the review of 1 Dec 2026). The report's own EBITDA is used and the case listed.
            problems.append({"code": c, "column": "ebitda", "problem": f"EBITDA printed in the report {eb:,.0f}, operating profit + depreciation "
                             f"{eb_calc:,.0f}: more than 10 % apart; the report's own EBITDA is used"})
            eb_src = "stated"
        elif eb_calc is not None:
            eb, eb_src, s_eb = eb_calc, "computed", worst(fs["operating_profit"], fs["depreciation"])
            fu["ebitda"], fs["ebitda"] = (fu["operating_profit"] if fs["operating_profit"] != "A2" else 1.0), s_eb
        elif eb is not None:
            eb_src = "stated"
        put("c_mcap_tl", mcap_pre, worst(s_price, s_cb))
        put("c_profit_margin_pct", 100 * np_ / rev if (np_ is not None and rev and rev > 0 and same_unit("net_profit", "revenue")) else None,
            worst(fs["net_profit"], fs["revenue"]))
        put("c_revenue_growth_pct", 100 * (rev / revp - 1) if (rev and revp and rev > 0 and revp > 0) else None, worst(fs["revenue"], fs["revenue_prev"]))
        put("c_roe_pct", 100 * np_ / eq if (np_ is not None and eq and eq > 0 and same_unit("net_profit", "equity")) else None, worst(fs["net_profit"], fs["equity"]))
        put("c_equity_to_assets_pct", 100 * eq / ta if (eq is not None and ta and ta > 0 and same_unit("equity", "total_assets")) else None,
            worst(fs["equity"], fs["total_assets"]))
        pe = mcap_pre / np_ if (mcap_pre and np_ and np_ > 0) else None
        put("c_pe", pe, worst(s_price, s_cb, fs["net_profit"]))
        put("c_ev_ebitda", (mcap_pre + net_debt) / eb if (mcap_pre and net_debt is not None and eb and eb > 0 and same_unit("cash", "debt_short", "debt_long", "ebitda")) else None,
            worst(s_price, s_cb, s_nd, fs["ebitda"]))
        put("c_pb", mcap_pre / eq if (mcap_pre and eq and eq > 0) else None, worst(s_price, s_cb, fs["equity"]))
        put("c_netdebt_ebitda", net_debt / eb if (net_debt is not None and eb and eb > 0 and same_unit("cash", "debt_short", "debt_long", "ebitda")) else None,
            worst(s_nd, fs["ebitda"]))
        growth = 100 * (np_ / npp - 1) if (np_ and npp and np_ > 0 and npp > 0) else None
        put("c_peg", pe / growth if (pe and growth and growth > 0) else None, worst(s_price, s_cb, fs["net_profit"], fs["net_profit_prev"]))

        # ---- D
        put("d_participants", g(res, c, "participants_total"), g(res, c, "participants_total__st") or "")
        # Domestic retail = the retail tranche plus the high-application retail tranche ("yüksek başvurulu bireysel",
        # 43 offers since August 2021). The independent review of 29 November found that the retail columns left the
        # second tranche out (SUNTK: 12 % instead of 73 % of the distribution).
        pr, prh = g(res, c, "participants_retail"), g(res, c, "participants_retail_high")
        put("d_participants_retail", (pr + (prh or 0)) if pr is not None else None,
            worst(g(res, c, "participants_retail__st"), g(res, c, "participants_retail_high__st") if prh is not None else None) or "")
        dm_total, s_dm = g(res, c, "demand_multiple_total"), g(res, c, "demand_multiple_total__st") or ""
        dem_nom = g(res, c, "nom_demand_total")
        if s_dm != "X" and dem_nom and base and not any("written in TL" in str(g(off, c, "notes"))for _ in [0]):
            # the definition (2 Dec 2026, Astra's check): demanded nominal / the planned offer without the additional sale
            # as announced before the sale (o_free_float's base). The multiple an announcement prints may include the
            # additional sale (BORLS, CONSE, LIDER, PRDGS), refer to an offer cut after the book-building (AKFIS, SEGMN:
            # the existing shareholders' sale cancelled because demand fell short) or be rounded (56 IPOs); it is only a
            # fallback now
            calc = dem_nom / base
            nd0, np0 = g(res, c, "nom_dist_total"), g(res, c, "nom_planned_total")
            alloc_col = any(x is not None and abs(dem_nom - x) < 1 for x in (nd0, np0, base))
            if alloc_col and dm_total is not None:
                # the "demand" column repeats the distributed / planned amount (KBORU, MARBL): no demanded amount is
                # printed; the announcement's own multiple stays
                calc = None
            elif dm_total is not None and abs(calc - dm_total) > 0.5 * dm_total:
                if price_final and abs(calc / price_final - dm_total) <= 0.05 * dm_total:
                    calc = calc / price_final    # the demand was printed in TL (DCTTR: 1.267.375.060 TL at 14 TL)
                else:
                    problems.append({"code": c, "column": "d_demand_multiple", "problem": f"multiple printed in the announcement {dm_total:.4g}, "
                                     f"demanded {dem_nom:,.0f} / planned offer {base:,.0f} = {calc:.4g}: too far apart, the printed multiple is kept"})
                    calc = None
            if calc is not None:
                if dm_total is not None and abs(calc - dm_total) > 0.02 * dm_total:
                    problems.append({"code": c, "column": "d_demand_multiple", "problem": f"multiple printed in the announcement {dm_total:.4g}, "
                                     f"demanded {dem_nom:,.0f} / planned offer {base:,.0f} = {calc:.4g}: the computed value is used"})
                dm_total, s_dm = calc, worst(g(res, c, "nom_demand_total__st"), s_base)
        nd_, np__ = g(res, c, "nom_dist_total"), g(res, c, "nom_planned_total")
        if (dm_total is not None and dem_nom and nd_ and np__ and abs(dem_nom - nd_) < 1 and abs(dem_nom - np__) < 1
                and g(res, c, "demand_multiple_total_stated") is None and (c, "d_demand_multiple") not in dem_man):
            # the announcement prints the distributed shares in its demand column and states no multiple: the demand
            # is not disclosed, and a multiple of exactly 1 would be an allocation ratio, not a demand measure
            problems.append({"code": c, "column": "d_demand_multiple", "problem": "the announcement gives the distributed amount as the demand and states no multiple: demand not disclosed, withheld"})
            dm_total, s_dm = None, "X"
        dm_total, s_dm = manual(c, "d_demand_multiple", dm_total, s_dm)
        put("d_demand_multiple", dm_total, s_dm)
        dmr, s_dmr = g(res, c, "demand_multiple_retail"), g(res, c, "demand_multiple_retail__st") or ""
        ph, dh = g(res, c, "nom_planned_retail_high"), g(res, c, "nom_demand_retail_high")
        if ph is not None or dh is not None:
            pl_, dm_ = g(res, c, "nom_planned_retail"), g(res, c, "nom_demand_retail")
            if pl_ and dm_ is not None and ph and dh is not None:
                dmr = (dm_ + dh) / (pl_ + ph)
                s_dmr = worst(g(res, c, "nom_planned_retail__st"), g(res, c, "nom_demand_retail__st"), g(res, c, "nom_planned_retail_high__st"),
                              g(res, c, "nom_demand_retail_high__st"))
                s_dmr = "B" if s_dmr == "A" and g(res, c, "demand_multiple_retail__st") != "A" else s_dmr
            else:
                problems.append({"code": c, "column": "d_demand_multiple_retail", "problem": "high-application retail tranche without its planned or demanded amount: withheld"})
                dmr, s_dmr = None, "X"
        put("d_demand_multiple_retail", dmr, s_dmr)
        put("d_demand_multiple_inst", g(res, c, "demand_multiple_inst_dom"), g(res, c, "demand_multiple_inst_dom__st") or "")
        ar, s_ar = g(res, c, "dist_pct_retail"), g(res, c, "dist_pct_retail__st") or ""
        drh = g(res, c, "nom_dist_retail_high")
        if drh is not None:
            ndr = g(res, c, "nom_dist_retail")
            if ndr is not None and nd_:
                # both tranches from their nominal amounts (2 Dec 2026, BRLSM: the rounded 19 % of the first tranche plus
                # the exact share of the second gave 75,14 % instead of 75 %)
                ar, s_ar = 100 * (ndr + drh) / nd_, worst(g(res, c, "nom_dist_retail__st"), g(res, c, "nom_dist_retail_high__st"),
                                                         g(res, c, "nom_dist_total__st"))
            elif ar is not None and nd_:
                ar, s_ar = ar + 100 * drh / nd_, worst(s_ar, g(res, c, "nom_dist_retail_high__st"), g(res, c, "nom_dist_total__st"))
            else:
                ar, s_ar = None, "X"
        ar, s_ar = manual(c, "d_alloc_retail_pct", ar, s_ar)
        put("d_alloc_retail_pct", ar, s_ar)
        if g(off, c, "price_range") == 1.0:
            if p_lo and p_hi:
                problems.append({"code": c, "column": "o_price", "problem": f"sold with a price range {p_lo:.2f}-{p_hi:.2f} TL, final price {price_final:.2f} TL "
                                 "(t1): blocks O and C use the midpoint of the range and of the two discounts (t0); the post-offer ratios the final price"})
            else:
                problems.append({"code": c, "column": "o_price", "problem": "sold with a price range but the range is not in data/manual/price_range_manual.csv: "
                                 "the final price (t1 information) is used at t0"})
        # Post-offer ratios from the offer AS REALISED (step 3b): the new shares actually issued, known at t1 from the
        # result announcement. Never from the plan: where the realised number is not settled, the ratios stay empty
        # (the user's decision of 29 November 2026). Block C keeps the company before the offer.
        n_real, s_real = g(real, c, "new_shares_realised"), g(real, c, "new_shares_realised__st") or ""
        if n_real is None and no_new:
            n_real, s_real = 0.0, "B"
        # the result announcement says all offered shares were sold (or names the new shares sold): checked by hand
        # (data/manual/realised_manual.csv, Astra's check of 2 Dec 2026 read again on the page)
        if n_real is None and c in real_man.index:
            n_real, s_real = float(real_man.at[c, "new_shares_realised"]), "M"
        ca_real = cb + n_real if (cb is not None and n_real is not None) else None
        mcap_real = price_final * ca_real if (price_final and ca_real) else None
        cash_in = price_final * n_real if (price_final and n_real is not None) else None
        if n_real is None:
            problems.append({"code": c, "column": "d_pe_post/d_pb_post", "problem": "new shares actually issued not settled by the documents (step 3b): "
                             "post-offer ratios left empty, not computed from the plan"})
        put("d_pe_post", mcap_real / np_ if (mcap_real and np_ and np_ > 0) else None, worst(s_price_final, s_cb, s_real, fs["net_profit"]))
        put("d_pb_post", mcap_real / (eq + cash_in) if (mcap_real and eq is not None and cash_in is not None and eq + cash_in > 0) else None,
            worst(s_price_final, s_cb, s_real, fs["equity"]))
        # (no post-offer EV/EBITDA: market value after the offer + net debt - proceeds = market value before + net debt,
        # so it is the same number as c_ev_ebitda; left out at the user's decision of 29 November 2026)
        # raw inputs kept next to the block columns (not features): useful for checking a row by hand
        row.update({"x_shares_offered_nominal": base, "x_new_shares_nominal": new, "x_capital_before": cb, "x_capital_after": ca,
                    "x_mcap_post_tl": mcap_post, "x_sold_nominal": g(off, c, "sold_nominal"), "x_sold_tl": g(off, c, "sold_tl"),
                    "x_new_shares_realised": n_real, "x_capital_after_realised": ca_real, "x_mcap_post_realised_tl": mcap_real,
                    "x_applicants": manual(c, "x_applicants", g(res, c, "applicants_total"), "")[0], "x_fiscal_year": g(fin, c, "fy"), "x_balance_sheet_date": g(fin, c, "bs_date"),
                    "x_price_range": g(off, c, "price_range"), "x_price_final": price_final, "x_price_low": p_lo, "x_price_high": p_hi,
                    # the discount at the price the shares were sold at: for a price-range offer linear between the discounts
                    # printed for the floor and the ceiling (the price is linear in the discount); else the report's discount
                    "x_valuation_discount_final_pct": ((d_lo + (price_final - p_lo) / (p_hi - p_lo) * (d_hi - d_lo))
                                                       if (p_lo and p_hi and disc_t0 is not None and price_final) else g(fin, c, "discount_pct")),
                    "x_participants_retail_regular": pr, "x_participants_retail_high": prh,
                    "x_alloc_retail_regular_pct": g(res, c, "dist_pct_retail"),
                    "x_revenue": rev, "x_revenue_prev": revp, "x_net_profit": np_, "x_net_profit_prev": npp, "x_ebitda": eb, "x_ebitda_src": eb_src, "x_operating_profit": op, "x_depreciation": dep, "x_equity": eq,
                    "x_total_assets": ta, "x_net_debt": net_debt, "x_result_doc": g(res, c, "t1_doc"), "x_result_corrected": g(res, c, "corrected"),
                    "x_lead_manager": g(lead, c, "lead_manager"), "x_lead_window_truncated": g(lead, c, "lead_window_truncated"),
                    # financial companies by their name (factoring, asset management, insurance, brokerage, venture
                    # capital): revenue and EBITDA ratios mean something else for them (the review of 1 Dec 2026)
                    "x_financial_company": float(bool(FIN_FIRM.search(fold(str(u.name_bist)).upper().strip())))})
        for tab, name in ((res, "result announcement"), (off, "offer documents"), (fin, "price report")):
            n = g(tab, c, "notes")
            if n:
                for part in str(n).split(" | "):
                    problems.append({"code": c, "column": name, "problem": part})
        rows.append(row)
        status.append(st)

    df = pd.DataFrame(rows)
    # ---- R: recent market at t0 and t1 with the frozen definitions, on the corrected universe (no fitting involved)
    from ipostreak import features
    panel = pd.read_parquet(DATA / "interim" / "bist_equity_panel.parquet")
    vol = panel.groupby("date").volume_shares.sum()
    calendar = np.sort(vol[vol > 0].index.to_numpy())
    mkt = features.market_proxy(panel)
    lab_dates = df[["code", "first_day", "streak"]].copy()
    uref = df[["code", "first_day", "t_offer_first"]].copy()
    r0 = pd.DataFrame([features.recent_market_block(r.code, pd.Timestamp(r.t0), lab_dates, calendar, mkt, uref) for r in df.itertuples()]).add_suffix("_t0")
    r1 = pd.DataFrame([features.recent_market_block(r.code, pd.Timestamp(r.t1), lab_dates, calendar, mkt, uref) for r in df.itertuples()]).add_suffix("_t1")
    df = pd.concat([df, r0, r1], axis=1)
    ident = ["code", "name_bist", "first_day", "t0", "t1", "streak", "streak_class", "streak_class_name", "censored"]
    block_cols = [c for c, *_ in COLUMNS]
    xcols = [c for c in df.columns if c.startswith("x_")]
    rcols = [c for c in df.columns if c.startswith("r_")]
    df = df[ident + block_cols + rcols + xcols + ["t_offer_first"]]
    df.to_csv(OUT / "dataset_v4.csv", index=False, encoding="utf-8")
    compare_with_v3(df)
    df.to_parquet(OUT / "dataset_v4.parquet", index=False)
    sdf = pd.DataFrame(status).reindex(columns=["code"] + block_cols)
    sdf.to_csv(OUT / "dataset_v4_status.csv", index=False, encoding="utf-8")
    pd.DataFrame(problems).to_csv(OUT / "problems.csv", index=False, encoding="utf-8")
    n = len(df)
    dic = []
    for col, block, unit, tr, definition, source in COLUMNS:
        stc = sdf[col].fillna("")
        dic.append({"column": col, "block": block, "unit": unit, "label_tr": tr, "definition": definition, "source": source,
                    "filled": int(df[col].notna().sum()), "filled_pct": round(100 * df[col].notna().mean(), 1),
                    "status_A2": int((stc == "A2").sum()), "status_A": int((stc == "A").sum()), "status_Bplus": int((stc == "B+").sum()),
                    "status_B": int((stc == "B").sum()), "status_M": int((stc == "M").sum()), "withheld_X": int((stc == "X").sum())})
    dd = pd.DataFrame(dic)
    dd.to_csv(OUT / "dataset_v4_columns.csv", index=False, encoding="utf-8")
    lines = [f"# Data set v4: extraction report", "", f"IPOs: {n}. Status A2 = the same amount in two documents (price report and audited statements); "
             "A = two independent readings agree; B = one reading; M = manual entry with document and page; X = withheld (contradiction or implausible).", "",
             "B+ = one page, confirmed by a text layer or a second OCR pass.", "",
             "| column | block | unit | filled | % | A2 | A | B+ | B | M | withheld |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in dic:
        lines.append(f"| {r['column']} | {r['block']} | {r['unit']} | {r['filled']} | {r['filled_pct']} | {r['status_A2']} | {r['status_A']} | "
                     f"{r['status_Bplus']} | {r['status_B']} | {r['status_M']} | {r['withheld_X']} |")
    (OUT / "extraction_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(dd[["column", "filled", "filled_pct", "status_A2", "status_A", "status_Bplus", "status_B", "status_M", "withheld_X"]].to_string(index=False))
    print(f"rows {n}; problems listed: {len(problems)}; R columns: {len(rcols)}")


if __name__ == "__main__":
    main()
