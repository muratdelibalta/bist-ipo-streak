"""Unit tests for the deterministic parts of the pipeline (run with `uv run pytest`)."""

import numpy as np
import pandas as pd

from ipostreak import evaluation as ev
from ipostreak import kap, labels, models, parse, splits
from ipostreak.universe import match_score


def test_tr_number():
    assert parse.tr_number("1.680.000.000") == 1_680_000_000
    assert parse.tr_number("70,00") == 70.0
    assert parse.tr_number("14,2") == 14.2
    assert parse.tr_number("401.153") == 401_153


def test_parse_results_narrative():
    text = ("Halka arzda, toplam 1.961.635 başvurudan, halka arz edilen 24.000.000 TL nominal değerli payların 4,25 "
            "katına denk gelen talep gelmiştir. Yurt İçi Bireysel Yatırımcılara tahsis edilen payların 1,27 katı talep gelmiştir. "
            "Halka arzda birim fiyat 70,00 TL olarak belirlenmiştir.")
    f = parse.parse_results(text)
    assert f["participants_total"].value == 1_961_635
    assert f["demand_multiple_total"].value == 4.25
    assert f["demand_multiple_retail"].value == 1.27
    assert f["price"].value == 70.0


def test_parse_results_table_two_line_labels():
    text = ("Yatırımcı Grubu Planlanan Tahsisat Talep Dağıtım\nNominal TL Oran Nominal TL Oran Kişi Nominal TL Oran\n"
            "Yurt içi Bireysel\nYatırımcılar 9.625.000,00 50,00% 120.455.878,00 71,74% 42.025 10.500.000,00 50,00%\n"
            "Toplam 19.250.000,00 100,00% 167.899.308,00 100,00% 42.122 21.000.000,00 100,00%\n")
    f = parse.parse_results(text)
    assert f["participants_retail"].value == 42_025
    assert f["participants_total"].value == 42_122


def test_parse_sale_announcement_ocr_noise():
    text = ("Ortaklığımızın çıkarılmış sermayesinin 51.802.638,-TL'ye çıkarılması nedeniyle artırılacak 8.061.638,-TL nominal "
            "değerli pay ve mevcut ortaklardan Mehmet Çeker'in sahip olduğu 3.224.655,-TL nominal değerli 3.224.655 adet pay "
            "olmak üzere toplam 11.286.293,-TL nonıinal değerli 11.286.293 adet payların halka arzına ilişkin duyurudur.")
    f = parse.parse_sale_announcement(text)
    assert f["shares_offered_nominal"].value == 11_286_293
    assert f["new_shares_nominal"].value == 8_061_638
    assert f["existing_shares_nominal"].value == 3_224_655


def test_unwrap_java_header():
    blob = b"\xac\xed\x00\x05ur\x00\x02[B\xac\xf3\x17\xf8\x06\x08T\xe0\x02\x00\x00xp\x00\x00\x00\x10%PDF-1.4 rest"
    assert kap.unwrap_attachment(blob).startswith(b"%PDF")
    assert kap.unwrap_attachment(b"%PDF-1.7 x") == b"%PDF-1.7 x"


def test_name_matching():
    assert match_score("HAREKET PROJE TASIMACILIGI", "Hareket Proje Taşımacılığı ve Yük Mühendisliği A.Ş.'nin Tasarruf Sahiplerine Satış Duyurusu") >= 0.75
    assert match_score("DOF ROBOTIK", "DOFRB Tasarruf Sahiplerine Satış Duyurusu", code="DOFRB") == 1.0
    assert match_score("KORAY GMYO", "ZRGYO_Tasarruf Sahiplerine Satış Duyurusu") < 0.75
    assert kap.normalize_name("Işık Plastik San. ve Dış Tic. A.Ş.") == "ISIK PLASTIK SAN VE DIS TIC A S"


def _panel(rows):
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_streak_rules():
    base = {"code": "X", "volume_shares": 1000, "halt": "0"}
    panel = _panel([
        {**base, "date": "2024-05-23", "close": 77.0, "upper_limit": 77.0, "low": 77.0, "high": 77.0, "best_bid": 77.0, "reference_price": 70.0},
        {**base, "date": "2024-05-24", "close": 84.7, "upper_limit": 84.7, "low": 80.0, "high": 84.7, "best_bid": 84.7, "reference_price": 77.0},
        {**base, "date": "2024-05-27", "close": 0.0, "upper_limit": 93.15, "low": np.nan, "high": np.nan, "best_bid": 93.15, "reference_price": 84.7, "volume_shares": 0},
        {**base, "date": "2024-05-28", "close": 95.0, "upper_limit": 102.45, "low": 90.0, "high": 100.0, "best_bid": 95.0, "reference_price": 93.15},
    ])
    r = labels.streak_for(panel, "X", pd.Timestamp("2024-05-23"))
    assert r.streak == 3 and not r.censored and r.locked_days == 1
    assert r.first_free_close == 95.0 and abs(r.first_free_return - (95 / 70 - 1)) < 1e-9
    assert labels.streak_class(0) == 0 and labels.streak_class(3) == 1 and labels.streak_class(4) == 2
    assert labels.streak_class(9) == 3 and labels.streak_class(10) == 4


def test_rps_and_exceed_to_class():
    y = np.array([0, 4])
    perfect = np.eye(5)[y]
    assert np.allclose(ev.rps(perfect, y), 0)
    uniform = np.full((2, 5), 0.2)
    assert np.all(ev.rps(uniform, y) > 0)
    ex = np.array([[0.9, 0.95, 0.3, 0.1]])  # non-monotone exceedance probabilities
    cls = models.exceed_to_class(ex)
    assert cls.shape == (1, 5) and abs(cls.sum() - 1) < 1e-9 and np.all(cls >= 0)


def test_rolling_origin_respects_label_knowledge():
    first = pd.Series(pd.to_datetime(["2023-05-20", "2023-06-20", "2023-06-28", "2023-07-03", "2023-07-20"] + ["2022-01-01"] * 20))
    streak = pd.Series([12, 12, 2, 1, 0] + [1] * 20)
    kd = splits.label_known_date(first, streak, 10)
    folds = splits.rolling_origin(first, kd, "2023-07-01", "6MS")
    f = folds[0]
    # IPO 0 (listed 20 May, top class reached early June) is known before the window: in training.
    # IPO 1 (listed 20 June, 12-day streak) reaches the top class only after 1 July: NOT in training.
    # IPO 2 (listed 28 June, streak 2) ends after 1 July: NOT in training.
    assert 0 in f.train_idx and 1 not in f.train_idx and 2 not in f.train_idx
    assert set(f.test_idx) == {3, 4}


def test_cluster_bootstrap_sign():
    a = np.full(50, 0.10)
    b = np.full(50, 0.20)
    cl = np.arange(50) // 2
    r = ev.cluster_bootstrap_diff(a, b, cl, n_boot=200)
    assert r["diff"] < 0 and r["ci_high"] < 0 and r["prob_a_better"] == 1.0


def test_market_closure_does_not_break_streak():
    base = {"code": "B", "reference_price": np.nan}
    panel = _panel([
        {**base, "date": "2023-02-06", "close": 34.1, "upper_limit": 34.1, "low": 34.1, "high": 34.1, "best_bid": 34.1, "best_ask": 0.0, "volume_shares": 6588, "halt": "0"},
        {**base, "date": "2023-02-08", "close": 0.0, "upper_limit": 41.24, "low": 0.0, "high": 0.0, "best_bid": 0.0, "best_ask": 0.0, "volume_shares": 0, "halt": "1"},
        {**base, "date": "2023-02-15", "close": 41.24, "upper_limit": 41.24, "low": 41.24, "high": 41.24, "best_bid": 41.24, "best_ask": 0.0, "volume_shares": 41063, "halt": "0"},
        {**base, "date": "2023-02-17", "close": 40.84, "upper_limit": 49.88, "low": 40.84, "high": 49.88, "best_bid": 0.0, "best_ask": 40.84, "volume_shares": 17403801, "halt": "0"},
    ])
    r = labels.streak_for(panel, "B", pd.Timestamp("2023-02-06"), ipo_price=31.0)
    assert r.streak == 2 and r.halts_in_streak == 1


def test_plausibility_bounds_and_t0_sources():
    from ipostreak import features
    row = pd.Series({"ipo_price": 10.0, "shares_offered_nominal": 5_000_000, "shares_offered_nominal__src": "tssd",
                     "capital_after": 20_000_000, "capital_after__src": "tssd",
                     "existing_shares_nominal": 9_000_000, "existing_shares_nominal__src": "tssd",   # > offered: parse error
                     "valuation_discount_pct": 20.0, "valuation_discount_pct__src": "sonuc",          # t1 source: ignored at t0
                     "sold_on_exchange": True})
    o = features.offer_and_company_block(row)
    assert abs(o["o_free_float"] - 0.25) < 1e-12
    assert np.isnan(o["o_share_existing"])            # 1.8 is outside [0, 1]
    assert np.isnan(o["c_valuation_discount_pct"])    # value came from the result announcement
    assert o["o_sale_on_exchange"] == 1.0


def test_point_in_time_state_and_spread():
    from ipostreak import features
    assert features.pit_state(5, 3) == (3, False)      # still at the limit after 3 public closes
    assert features.pit_state(2, 7) == (2, True)       # ended on day 3
    v = features.class_spread(3, False)                # at least 3 days: classes 1-3, 4-6, 7-9, 10+ reachable
    assert np.allclose(v, [0, 0.25, 0.25, 0.25, 0.25])
    assert np.allclose(features.class_spread(10, False), [0, 0, 0, 0, 1])



def test_every_model_returns_valid_probabilities():
    rng = np.random.default_rng(3)
    n = 120
    X = pd.DataFrame(rng.normal(size=(n, 3)), columns=["a", "b", "c"])
    y_count = np.clip((np.exp(1 + X.a + rng.normal(0, 0.5, n))).round().astype(int) - 1, 0, 15)
    y = np.array([labels.streak_class(v) for v in y_count])
    meta = pd.DataFrame({"first_day": pd.date_range("2021-01-01", periods=n, freq="7D"), "d": X.a.values})
    for k in range(5):
        meta[f"r_pit_share_c{k}"] = 0.2
    names = (list(models.RULES) + list(models.SIMPLE) + list(models.LEARNED) + list(models.ROBUSTNESS_MODELS)
             + list(models.CLASSIFIERS))
    for name in names:
        m = models.make_model(name, 5, demand_column="d", **models.FIXED_HP.get(name, {}))
        m.fit(X.iloc[:90], y[:90], y_count=y_count[:90], meta=meta.iloc[:90])
        P = m.predict_proba(X.iloc[90:], meta=meta.iloc[90:])
        assert P.shape == (30, 5), name
        assert np.allclose(P.sum(axis=1), 1.0), name
        assert (P >= 0).all(), name


def test_class_known_date_uses_trading_days():
    from ipostreak import features
    cal = pd.to_datetime(["2023-02-06", "2023-02-07", "2023-02-15", "2023-02-16", "2023-02-17", "2023-02-20",
                          "2023-02-21", "2023-02-22", "2023-02-23", "2023-02-24", "2023-02-27"]).to_numpy()
    kd = features.class_known_date(pd.Series(pd.to_datetime(["2023-02-06"])), cal, top=10)
    assert kd.iloc[0] == pd.Timestamp("2023-02-24 18:15")  # 10th trading day, the closure days are skipped
    assert features.observed_closes(pd.Timestamp("2023-02-06"), pd.Timestamp("2023-02-15 19:00"), cal) == 3


def test_link_score_rejects_other_issuers():
    from ipostreak.universe import link_score
    assert link_score("ALVES", "ALVES KABLO", "ALVES KABLO SANAYİ VE TİCARET A.Ş. HALKA ARZ SONUÇLARI") == 1.0
    assert link_score("ARTMS", "ARTEMIS HALI", "ALVES KABLO SANAYİ VE TİCARET A.Ş. HALKA ARZ SONUÇLARI") == 0.0
    assert link_score("PCILT", "PC ILETISIM MEDYA", "Mobiltel İletişim Hizmetleri A.Ş. Halka Arz Sonuçları") == 0.0
    assert link_score("EYGYO", "EYG GMYO", "EYG GYO A.Ş. Paylarının Halka Arz Sonuçları") > 0.5
    assert link_score("ZGYO", "Z GMYO", "Z Gayrimenkul Yatırım Ortaklığı A.Ş. Halka Arzına İlişkin Sonuçlar") == 1.0


def test_hurdle_handles_constant_column():
    rng = np.random.default_rng(5)
    n = 90
    X = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n), "regime": np.zeros(n)})
    y_count = np.clip(rng.poisson(np.exp(1 + 0.5 * X.a)), 0, 15)
    y = np.array([labels.streak_class(v) for v in y_count])
    m = models.make_model("hurdle_nb", 5, **models.FIXED_HP.get("hurdle_nb", {}))
    m.fit(X, y, y_count=y_count)
    Xt = X.iloc[:10].assign(regime=1.0)  # the marker switches on in the test window
    P = m.predict_proba(Xt)
    assert P.shape == (10, 5) and np.allclose(P.sum(axis=1), 1.0)


# ----------------------------------------------------------------------------- v3 corrections (2026-11-11)

def test_recent_pit_rule_uses_the_shares():
    """The point-in-time recency rule is the smoothed class counts of the ten latest IPOs. The first version clipped
    the pseudo-counts at 1 before normalising, which made the forecast nearly uniform."""
    meta = pd.DataFrame({f"r_pit_share_c{k}": [v] for k, v in enumerate([0.6, 0.3, 0.1, 0.0, 0.0])})
    P = models.make_model("rule_recent_pit", 5).predict_proba(pd.DataFrame({"x": [0.0]}), meta=meta)
    want = np.array([6.25, 3.25, 1.25, 0.25, 0.25]) / 11.25
    assert np.allclose(P[0], want, atol=1e-6)


def test_nominal_number_reads_ocr_commas_as_thousands():
    assert parse.nominal_number("34.000,000") == 34_000_000
    assert parse.nominal_number("262.635,000") == 262_635_000
    assert parse.nominal_number("22000,000") == 22_000_000
    assert parse.nominal_number("7.000.000") == 7_000_000
    assert parse.nominal_number("11.286.293") == 11_286_293
    assert parse.nominal_number("1.234,56") == 1234.56          # real decimals are kept
    assert parse.tr_number("70,00") == 70.0                     # prices are not touched


def test_sale_announcement_total_smaller_than_new_shares():
    text = ("Ortaklığımızın sermayesinin artırılması nedeniyle artırılacak 27.500.000 TL nominal değerli pay ve mevcut "
            "ortakların sahip olduğu paylar olmak üzere toplamda 7.692.308 TL nominal değerli payların halka arzı")
    f = parse.parse_sale_announcement(text)
    assert f["new_shares_nominal"].value == 27_500_000
    assert f["existing_shares_nominal"].value == 7_692_308
    assert f["shares_offered_nominal"].value == 35_192_308      # the offer cannot be smaller than its new part
    text2 = ("artırılacak 8.061.638,-TL nominal değerli pay olmak üzere toplam 34.000,000 TL nominal değerli payların halka arzı")
    assert parse.parse_sale_announcement(text2)["shares_offered_nominal"].value == 34_000_000


def test_demand_block_prefers_the_realised_offer_size():
    from ipostreak import features
    offer = {"o_log_offer_size_tl": np.log(1.3e8)}              # size from the offer documents (wrong here)
    row = pd.Series({"participants_total": 900_000.0, "participants_retail": 8_000_000.0, "offer_size_tl": 8.5e8})
    d = features.demand_block(row, offer)
    assert np.isclose(d["x_log_offer_size_tl"], np.log(8.5e8))
    assert np.isclose(d["d_log_participants_per_mn_tl"], np.log(900_000 / 850))
    assert np.isclose(d["d_log_participants_retail"], np.log(900_000))   # a group above the total is a parse error
    row2 = pd.Series({"participants_total": 900_000.0, "offer_size_tl": 0.0})   # implausible realised size: fallback
    assert np.isclose(features.demand_block(row2, offer)["x_log_offer_size_tl"], np.log(1.3e8))
    oc = features._bounded({"o_log_offer_size_tl": np.log(3e5)})                # 300 thousand liras is a parse error
    assert np.isnan(oc["o_log_offer_size_tl"])


def test_warmup_keeps_incomplete_recent_market_windows_out_of_training():
    """The first IPOs, whose last-10 or 90-day windows reach back before the sample, are never training rows."""
    from ipostreak import validation as V
    fd = pd.date_range("2021-01-20", periods=40, freq="7D")
    # t0 two days before listing: the i-th IPO has i earlier IPOs, and its t0 (18 Jan + 7i) is 90 days past
    # 1 Jan 2021 from i = 11 on, so both conditions end at the 11th IPO
    df = pd.DataFrame({"code": [f"C{i:02d}" for i in range(40)], "first_day": fd, "t0": fd - pd.Timedelta(days=2),
                       "t1": fd - pd.Timedelta(days=1), "label_known_at": fd + pd.Timedelta(days=14)})
    w = V.warmup(df)
    earlier = np.array([(fd < t).sum() for t in df.t0])
    late = df.t0 >= pd.Timestamp("2021-04-01")
    assert (w == ((earlier < 10) | ~late)).all()
    assert w[:11].all() and not w[11:].any()
    fs = V.folds(df, "t0", first_origin="2021-08-01", freq="2MS")
    assert fs and all(not w[f.train].any() for f in fs)
