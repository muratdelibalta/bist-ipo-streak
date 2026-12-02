"""Tests of the v4 extraction (dataset_v4). Each test fixes one behaviour that the audit of 29 November 2026 found
to matter; the texts are shortened quotations from real announcements."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dataset_v4 import s2_results as s2  # noqa: E402
from dataset_v4 import s3_offer as s3  # noqa: E402
from dataset_v4 import s3b_realised as s3b  # noqa: E402
from dataset_v4 import s4_financials as s4  # noqa: E402
from dataset_v4.common import tr_number  # noqa: E402
from dataset_v4.tables import make_row, make_tok, text_rows, unglue  # noqa: E402


def values(text: str, field: str) -> list[float]:
    return [v for f, v, _ in s2.narrative(text) if f == field]


# ----------------------------------------------------------------------------- numbers and tokens

def test_turkish_numbers():
    assert tr_number("1.234.567") == 1234567
    assert tr_number("12,5") == 12.5
    assert tr_number("(7.611.815)") == -7611815
    assert tr_number("431,105,773") == 431105773          # English separators in one announcement
    assert tr_number("31.12.2022") is None                # a date is not a number
    assert tr_number("1.23.4") is None                    # no guess for a broken token


def test_tokens():
    assert make_tok(0, 1, "%49,0").value == 49.0 and make_tok(0, 1, "%49,0").pct
    assert make_tok(0, 1, "1.000.000,-TL").value == 1_000_000
    assert make_tok(0, 1, "9.368.780,").value == 9_368_780
    assert make_tok(0, 1, "Yatırımcı").value is None
    assert unglue("138.792.643296.625.805") == [(0, 11), (11, 22)]   # OCR dropped the space between two cells
    assert unglue("138.792.643") == []


def test_percent_sign_as_own_token():
    r = make_row(0.0, [make_tok(0, 10, "Bireysel"), make_tok(20, 30, "20.400.000"), make_tok(40, 44, "%"), make_tok(45, 55, "68,0")])
    assert [t.value for t in r.nums] == [20400000.0, 68.0] and r.nums[1].pct and not r.nums[0].pct


# ----------------------------------------------------------------------------- result announcements

def test_shares_demanded_are_not_investors():
    """The error that started the audit (KTSKR): 'toplam 9.506.402 pay ... talep toplanmıştır' was read as the number
    of investors."""
    t = ("Borsa İstanbul tarafından paylaşılan verilere göre toplam filtre edilmemiş 20.148 adet emir ile toplam 9.506.402 pay "
         "karşılığı toplam 199.634.442 TL talep toplanmıştır.")
    assert values(t, "count_D:total") == [] and values(t, "count_T:total") == []


def test_narrative_head_count_and_multiples():
    t = ("Halka arz sonucunda, 2.116.948 adedi Yurtiçi Bireysel Yatırımcı olmak üzere, toplam 2.118.379 yatırımcıya dağıtım "
         "gerçekleştirilmiştir. Yurtiçi Bireysel Yatırımcılar'a tahsis edilen payların 3,38 katı, Yurtiçi Kurumsal Yatırımcılar'a tahsis "
         "edilen payların 12,17 katı talep toplanmıştır. Böylece, halka arzda planlanan tahsisatın toplam 4,83 katı talep toplanmıştır.")
    assert values(t, "count_D:total") == [2118379.0]
    assert values(t, "mult:retail") == [3.38] and values(t, "mult:inst_dom") == [12.17] and values(t, "mult:total") == [4.83]


def test_unfiltered_orders_on_the_exchange_are_the_demand():
    # MHRGY: a sale on the exchange reports the unfiltered orders, not a "talep" table
    t = ("Borsa İstanbul A.Ş. tarafından paylaşılan verilere göre filtre edilmemiş 371.393.503 TL nominal değerli toplam "
         "3.339.386 emir olmuştur.")
    assert values(t, "nom_T:total") == [371_393_503.0]


def test_participated_is_applicants_not_allocated():
    t = "Halka arza toplamda 377.967 yatırımcı katılmış olup 353.837 yatırımcıya dağıtım gerçekleşmiştir."
    assert values(t, "count_T:total") == [377967.0] and values(t, "count_D:total") == []


TABLE = """Planlanan Tahsisat Talep Dağıtım
Yurt İçi Bireysel 20.400.000 68,0% 301.781 29.400.530 57,09% 301.700 21.500.000 62,32%
Yurt İçi Kurumsal 6.000.000 20,0% 95 20.052.276 38,93% 91 10.950.395 31,74%
Yurt Dışı Kurumsal 3.000.000 10,0% 3 1.482.542 2,88% 3 1.482.542 4,30%
Şirket Çalışanları 600.000 2,0% 479 567.063 1,10% 479 567.063 1,64%
Toplam 30.000.000 100,0% 302.358 51.502.411 100,00% 302.273 34.500.000 100,00%"""


def roles(table: str) -> dict:
    rows = text_rows(table)
    seg = s2.segments(s2.labelled_rows(rows))[0]
    return s2.analyse(seg, rows)[0]


def test_standard_table():
    v = roles(TABLE)
    assert v[("count_D", "total")][0] == 302273 and v[("count_T", "total")][0] == 302358
    assert v[("count_D", "retail")][0] == 301700 and v[("count_D", "inst_dom")][0] == 91 and v[("count_D", "inst_for")][0] == 3
    assert v[("nom_P", "total")][0] == 30_000_000 and v[("nom_T", "total")][0] == 51_502_411 and v[("nom_D", "total")][0] == 34_500_000
    assert v[("count_D", "_additive")][0] == 1.0          # the group rows add up to the total row


def test_count_is_the_smaller_column_whatever_the_order():
    """Head count and nominal amount are told apart by size, not by header words: every investor holds at least one
    share. Here the nominal column comes first."""
    t = """Yatırımcı Grubu Dağıtılan Nominal Tutar Talebi Karşılanan Başvuru Sayısı Oran
Yurtiçi Bireysel Yatırımcılar 7.055.908 19.484 75,31
Yurtiçi Kurumsal Yatırımcılar 2.282.692 40 24,36
Yabancı Bireysel Yatırımcılar 30.180 40 0,32
TOPLAM 9.368.780 19.564 100"""
    v = roles(t)
    assert v[("count_D", "total")][0] == 19564 and v[("nom_D", "total")][0] == 9_368_780 and v[("count_D", "retail")][0] == 19484


def test_nested_table_with_sub_totals():
    t = """Yatırımcı Grubu Dağıtılan Nominal Tutar Oran Talebi Karşılanan Başvuru Sayısı
Yurtiçi Yatırımcı 203.062.919 99,8% 151.471
Bireysel Yatırımcı 202.986.537 99,8% 151.458
Kurumsal Yatırımcı 76.382 0,0% 13
Yurt Dışı Yatırımcı 325.902 0,2% 246
Bireysel Yatırımcı 325.902 0,2% 246
Kurumsal Yatırımcı 0 0,0% 0
Toplam 203.388.821 100,0% 151.717"""
    v = roles(t)
    assert v[("count_D", "retail")][0] == 151458 and v[("count_D", "retail_for")][0] == 246 and v[("count_D", "total")][0] == 151717
    assert v[("count_D", "_additive")][0] == 1.0          # sub-total rows are left out of the sum


def test_irregular_column_order():
    t = """Yatırımcı Planlanan Oran Gelen Talep Talep Gönderen Dağıtılan Oran Talebi Karşılanan
Yurt içi Bireysel 8.000.000,00 50,00% 27.560.198,00 377.479 8.000.000,00 50,00% 373.692
Yurt içi Kurumsal 6.400.000,00 40,00% 25.720.036,00 91 6.400.000,00 40,00% 70
Yurt dışı Kurumsal 1.600.000,00 10,00% 2.647.100,00 10 1.600.000,00 10,00% 4
Toplam 16.000.000,00 100,00% 55.927.334,00 377.580 16.000.000,00 100,00% 373.766"""
    v = roles(t)
    assert v[("count_D", "total")][0] == 373766 and v[("count_T", "total")][0] == 377580
    assert v[("nom_T", "total")][0] == 55_927_334 and v[("nom_D", "total")][0] == 16_000_000


def test_typing_slip_in_a_column_is_repaired_only_if_it_adds_up():
    t = TABLE.replace("301.700", "301,700")
    assert roles(t)[("count_D", "retail")][0] == 301700


# ----------------------------------------------------------------------------- sale announcements

def test_sale_announcement_sentence():
    t = ("Ortaklığımızın çıkarılmış sermayesinin 43.741.000,TL'den 51.802.638,TL'ye çıkarılması nedeniyle artırılacak 8.061.638,-TL "
         "nominal değerli 8.061.638 adet pay ve mevcut ortaklarından Mehmet Çeker'in sahip olduğu 3.224.655,- TL nominal değerli "
         "3.224.655 adet pay olmak üzere toplam 11.286.293,TL nominal değerli 11.286.293 adet payların halka arzına ilişkin duyurudur. "
         "Bir payın nominal değeri 1 TL olup, 16,10 TL'den satışa sunulacaktır.")
    got, _ = s3.tssd_readings(t)
    assert got["capital_before"][0][0] == 43_741_000 and got["capital_after"][0][0] == 51_802_638
    assert got["new_shares"][0][0] == 8_061_638 and got["offered_base"][0][0] == 11_286_293 and got["price"][0][0] == 16.1


def test_ipo_discount_as_the_ocr_prints_it():
    # TUREX "%l6.5", KTSKR "halkn arz", AVPGY "balka.", ULUFA words between the phrase and the figure (1 Dec 2026)
    cases = {"hedef piyasa degerine %l6.5halka arz iskontosu uyguladigimizda": 16.5,
             "ve%20 halkn arz iskontosu ile halka arz iskontosu sonrasi": 20.0,
             "ilave alarak balka. arz iskontosu %10,0 seviyesinde belirlenmistir": 10.0,
             "halk arz iskontosu olarak iskonto oran1 % 18,1 olarak uygulanmistir": 18.1}
    for text, want in cases.items():
        assert [r[0] for r in s4.discounts_in(text)][:1] == [want], text
    assert s4.discounts_in("satis iskontolari ve diger indirimler halka arz") == []
    # CONSE: "iskonto oranı 20,0%" with the price per share and the IPO price in the same passage (tier 2)
    t = "hisse basina fiyat-tl 5,62 iskonto orani 20,0% hisse basina fiyat-tl 4,50 hisse basina halka arz fiyati olarak belirlenen 4.50 tl"
    assert [r[0] for r in s4.discounts_in(t)] == [20.0]
    # a DCF discount rate is not taken: no IPO price in the passage
    assert s4.discounts_in("serbest nakit akimi iskonto orani 21,2% iskonto faktoru 1,02") == []


def test_plain_discounts_of_several_methods_the_valuation_result_page_decides(monkeypatch):
    import pandas as pd
    # KOPOL: 16.0 % on a method page, 20.54 % on the page headed "Değerleme Sonucu" (both plain "iskonto", tier 2)
    reads = [(16.0, "r.pdf", 60, "q", "s60", 2), (20.54, "r.pdf", 61, "q", "s61", 2)]
    monkeypatch.setattr(s4, "ipo_tables", lambda code: [])
    monkeypatch.setattr(s4, "discount_readings", lambda code: reads)
    monkeypatch.setattr(s4, "RESULT_PAGES", {("r.pdf", 61)})
    rec, _ = s4.one_ipo("TEST", pd.Timestamp("2023-03-20"))
    assert rec["discount_pct"] == 20.54
    monkeypatch.setattr(s4, "RESULT_PAGES", set())
    rec, _ = s4.one_ipo("TEST", pd.Timestamp("2023-03-20"))
    assert rec["discount_pct"] is None and rec["discount_pct__st"] == "X"


def test_two_documents_rules(monkeypatch, tmp_path):
    import pandas as pd
    from dataset_v4 import s4d_two_documents as s4d
    base = {"fy": "2023-12", "bs_date": "2023-12"}
    ftr = pd.DataFrame([
        {"code": "SAME", **base, "revenue": 421_752_496.0, "revenue__st": "B+"},                  # 4 liras apart: the same
        {"code": "UNIT", **base, "revenue": 2_888_491_000.0, "revenue__st": "A", "net_profit": 1_284_542_000.0, "net_profit__st": "B+"},
        {"code": "INFL", **base, "revenue": 115.06e6, "revenue__st": "B+", "revenue_prev": 230.12e6, "revenue_prev__st": "B+",
         "net_profit": 11.506e6, "net_profit__st": "B+"},
        {"code": "DEPR", **base, "depreciation": 6_023_216.0, "depreciation__st": "B"},
        {"code": "DIFF", **base, "equity": 1_383_577_476.0, "equity__st": "B+"},
    ])
    bdr = pd.DataFrame([
        {"code": "SAME", **base, "revenue": 421_752_492.0, "revenue__st": "A"},
        {"code": "UNIT", **base, "revenue": 2_888_491.0, "revenue__st": "B+", "net_profit": 1_284_542.0, "net_profit__st": "A"},
        {"code": "INFL", **base, "revenue": 100e6, "revenue__st": "B", "revenue_prev": 200e6, "revenue_prev__st": "B", "net_profit": 10e6, "net_profit__st": "A"},
        {"code": "DEPR", **base, "depreciation": 112_775_376.0, "depreciation__st": "B+"},
        {"code": "DIFF", **base, "equity": 1_383_677_476.0, "equity__st": "B+"},
    ])
    ftr.to_csv(tmp_path / "fin_wide.csv", index=False)
    bdr.to_csv(tmp_path / "fin_wide_bdr.csv", index=False)
    monkeypatch.setattr(s4d, "OUT", tmp_path)
    s4d.main()
    f = pd.read_csv(tmp_path / "fin_wide_final.csv").set_index("code")
    assert f.at["SAME", "revenue__st"] == "A2"
    assert f.at["UNIT", "revenue"] == 2_888_491_000.0 and f.at["UNIT", "net_profit"] == 1_284_542_000.0
    assert f.at["INFL", "revenue"] == 115.06e6 and f.at["INFL", "net_profit"] == 11.506e6        # the later purchasing power
    assert f.at["DEPR", "depreciation"] == 112_775_376.0
    assert pd.isna(f.at["DIFF", "equity"]) and f.at["DIFF", "equity__st"] == "X"                 # one digit apart: withheld


def test_founding_year_of_the_issuer_only():
    from dataset_v4 import s3f_firm_age as fa
    yr = lambda t, kind, phrase, word, page=False: [y for y, _ in fa.years_in(t, 2025, phrase, word, kind, page)]  # noqa: E731
    # audit report note 1, the name in quotes (AYDEM), the heading "ve Bağlı Ortaklıkları" more than 90 characters away
    t = ("aydem yenilenebilir enerji a.s. ve bagli ortakliklari konsolide finansal tablolara iliskin dipnotlar 1 grup'un organizasyonu "
         "ve faaliyet konusu aydem yenilenebilir enerji anonim sirketi (\"aydem yenilenebilir\"), 6 temmuz 1995 tarihinde bereket "
         "enerji anonim sirketi unvaniyla kurulmustur.")
    assert yr(t, "bdr", "aydem enerji", "aydem") == [1995]
    # a subsidiary abroad defined as "(Şirket)" in its own paragraph (BALSU) is not the issuer
    assert yr("balsu agro chile spa (sirket) 11 ekim 2017 tarihinde bir kamu senedi ile kurulmus bir sirkettir.", "bdr", "balsu gida", "balsu") == []
    # a price report: one word of the name names a subsidiary (PAHOL "Pasifik Elektron"); the full short name is needed
    assert yr("pasifik elektron 18.12.2023 tarihinde elektrik enerjisi tedariki amaciyla kurulmustur.", "ftr", "pasifik holding", "pasifik") == []
    assert yr("sirket, 28 haziran 1985 tarihinde balsu gida sanayi anonim sirketi unvaniyla kurulmustur.", "ftr", "balsu gida", "balsu") == [1985]
    # peers of a price report: a bare "Şirket" on a page that is not about the issuer
    assert yr("sirket 1872 yilinda kurulmustur ve merkezi italya'dadir.", "ftr", "balsu gida", "balsu", False) == []
    # "kurulu güç" is not a founding
    assert yr("sirket (\"sirket\") 2019 yilinda kurulu gucu 50 mw olan santrali devreye almistir.", "bdr", "x y", "x") == []


def test_capital_with_the_amount_in_words():
    # ALTNY: the amount in words stands between the figure and "TL"
    t = ("Ortaklığımızın çıkarılmış sermayesinin 200.000.000 (iki yüz milyon) TL'den 235.294.118 (iki yüz otuz beş milyon iki yüz "
         "doksan dört bin yüz on sekiz) TL'ye çıkarılması nedeniyle artırılacak 35.294.118 TL nominal değerli paylar")
    got, _ = s3.tssd_readings(t)
    assert got["capital_before"][0][0] == 200_000_000 and got["capital_after"][0][0] == 235_294_118


def test_capital_stated_in_the_price_report():
    import re as _re
    from dataset_v4.common import fold as _fold
    cases = {"Şirket'in mevcut çıkarılmış sermayesi 280.000.000 TL olup, tamamı ödenmiştir.": 280_000_000,
             "Sermayesi 130.000.000 TL olan Şirket'in halka arz pay başına değeri": 130_000_000,
             "Çıkarılmış Sermaye 240.000.000 TL Talep Toplama Tarihleri": 240_000_000}
    for text, want in cases.items():
        t = _re.sub(r"\s+", " ", _fold(text))
        got = [s3.amount(m.group(1)) for pat in s3.FTR_CAPITAL for m in pat.finditer(t)]
        assert want in got, (text, got)
    # the registered-capital ceiling is not the capital
    t = _fold("kayıtlı sermaye tavanı 500.000.000 TL olup çıkarılmış sermayesi")
    ctx_hit = any(_re.search(r"kayitli|tavan", t[max(0, m.start() - 70):m.start()] + m.group(0)) for pat in s3.FTR_CAPITAL for m in pat.finditer(t))
    assert ctx_hit or not any(pat.search(t) for pat in s3.FTR_CAPITAL)


def test_ocr_noise_is_not_read_as_a_number():
    t = ("sermayesinin 218.650.000 TL'den 273.350.000TL'ye çıkarılması nedeniyle artırılacak s4.700.000 TL nominal değerli "
         "paylarının halka arzına ilişkin duyurudur. Bir payın nominal değeri 1,00 TL olup, ll.2 TL'den satışa sunulacaktır.")
    got, _ = s3.tssd_readings(t)
    assert "new_shares" not in got and "price" not in got            # "s4.700.000" and "ll.2" are OCR damage
    assert got["capital_after"][0][0] - got["capital_before"][0][0] == 54_700_000


def test_bracketed_breakdown_is_not_swallowed():
    t = ("sermayesinin 175.000.000 TL'den 225.000.000 TL'ye çıkarılması nedeniyle artırılacak 50.000.000 TL (ve mevcut ortakların sahip "
         "olduğu 10.000.000 TL olmak üzere toplam 60.000.000 TL) nominal değerli (B) grubu paylarının halka arzına ilişkin duyurudur.")
    got, _ = s3.tssd_readings(t)
    assert "offered_single" not in got or all(v != 50_000_000 for v, _ in got["offered_single"])


def test_settle_needs_two_sources_for_A():
    assert s3.settle([("tssd", 100.0, ""), ("sonuc", 100.0, "")])[:2] == (100.0, "A")
    assert s3.settle([("sonuc", 100.0, "")])[:2] == (100.0, "B")
    assert s3.settle([("tssd", 100.0, ""), ("sonuc", 120.0, "")])[1] == "X"


# ----------------------------------------------------------------------------- price reports

def header(text: str, row: int = 0):
    """Period columns of a header row as (period, months); None = the row is not a header."""
    cols = s4.header_at(text_rows(text), row)
    return None if cols is None else [(c.period, c.months) for c in cols]


def periods(text: str, row: int = 0):
    return [p for p, _ in header(text, row)]


def test_period_headers():
    assert periods("Varlıklar 31.12.2020 31.12.2021 31.12.2022") == ["2020-12", "2021-12", "2022-12"]
    assert header("Gelir Tablosu (TL) 2020 2021 2022") == [("2020-12", 12), ("2021-12", 12), ("2022-12", 12)]
    assert header("01.01.2022-31.12.2022 01.01.2023-30.06.2023") == [("2022-12", 12), ("2023-06", 6)]
    assert periods("gelirtablosu(tl) 31.12.201831.12.2019 31.12.2020") == ["2018-12", "2019-12", "2020-12"]
    assert header("31.12.2018 31.12.2019 9A2019 9A2020")[-1] == ("2020-09", 9)


def test_headers_damaged_by_ocr():
    # dots of a date read as commas or colons
    assert periods("(tl) 31,12.2019 31.12.2020 31.12:2021") == ["2019-12", "2020-12", "2021-12"]
    # month names misread ("aralık" as "arahk", "eylül" as "eylil"): the year must not fall back to December
    assert periods("TL 31arahk 2021 31arahk 2022 31 arahik 2023 30 eylil 2024") == ["2021-12", "2022-12", "2023-12", "2024-09"]
    # month, year and day glued together; a month that cannot be read leaves its column undated
    assert periods("31 arahk202131 arahk2022 31 arahk 2023 30 el2023 30ey1ul2024") == ["2021-12", "2022-12", "2023-12", None, "2024-09"]
    # an impossible month keeps its column, and the gap in an annual sequence is filled
    cols = s4.header_at(text_rows("tl 31.12.2023 31.17.2024 31.12.2025"), 0)
    assert [c.period for c in cols] == ["2023-12", None, "2025-12"]
    s4.fill_sequence(cols)
    assert [c.period for c in cols] == ["2023-12", "2024-12", "2025-12"]


def test_unreadable_date_keeps_its_column():
    # "31.12.2019" read upside down: the header must still have three columns, so that a row which lost another cell
    # is not laid over the wrong periods
    assert periods("Varlıklar 31.12.2020 610z'2ite 31.12.2018") == ["2020-12", None, "2018-12"]
    assert periods("Likidite Oranları 31.12.2019 31.12.2020 31.12.2021 2207:6002") == ["2019-12", "2020-12", "2021-12", None]
    tabs, _ = s4.page_tables("f.pdf", page([("Varlıklar", ["31.12.2020", "610z'2ite", "31.12.2018"]),
                                           ("Toplam Varlıklar", ["831.113.830", "206.721.774", "0846f191"])]), None)
    # the middle column lies between 2020 and 2018, so it is 2019; the second amount is NOT booked under 2018
    assert cells(tabs, "total_assets") == {"2020-12": 831_113_830.0, "2019-12": 206_721_774.0}


def test_two_row_headers():
    # interim groups: the years jump back where the next caption starts
    assert periods("31 Aralık 31 Mart\n2019 2020 2020 2021", 1) == ["2019-12", "2020-12", "2020-03", "2021-03"]
    # a balance sheet: the interim caption stands over the last column only
    assert periods("31 Aralık 31 Mart\n2019 2020 2021", 1) == ["2019-12", "2020-12", "2021-03"]
    # the same caption over every column, newest year first
    assert periods("31 aralik 31 arahk 31 aralik\n2021 2020 2019", 1) == ["2021-12", "2020-12", "2019-12"]
    # a year printed twice without a caption: one of the two is an interim column, neither is taken for December
    assert periods("TL 2020 2021 2021") == ["2020-12", None, None]


def test_a_sentence_that_lists_dates_is_not_a_header():
    assert header("Şirket'in 31.12.2021, 31.12.2022, 31.12.2023 ve 30.09.2024 mali yıllarına ilişkin") is None
    assert header("31.12.2020 itibarıyla %77, 31.12.2019 itibarıyla %76'sını oluşturmaktadır.") is None


def test_forecast_columns_are_marked():
    cols = s4.header_at(text_rows("mn TL 2018 2019 2020 2021T 2022T 2023T"), 0)
    assert [c.kind for c in cols] == ["actual"] * 3 + ["forecast"] * 3


def test_statement_labels():
    item = s4.item_of
    assert item("hasilat") == "revenue" and item("net satislar") == "revenue"
    assert item("donem kari / (zarari)") == "net_profit" and item("net donem kari") == "net_profit"
    assert item("toplam ozkaynaklar") == "equity" and item("toplam varliklar") == "total_assets"
    assert item("kisavadeliborclanmalar") == "debt_short" and item("favok") == "ebitda"
    assert item("favok marji") is None and item("hasilat kirilimi") is None
    assert item("satislarin maliyeti") == "cost_of_sales"          # read for the arithmetic check only, never as revenue
    assert item("net donem kari marji") is None and item("toplam donen varliklar") is None


def test_statement_labels_damaged_by_ocr():
    item = s4.item_of
    assert item("brit kar (zarar)") == "gross_profit"                 # ü read as i
    assert item("esas faaliyet kari (zararl)") == "operating_profit"  # ı read as l
    assert item("donem kari (zarar1)") == "net_profit"                # ı read as 1
    assert item("0zkaynaklar") == "equity"                            # ö read as 0
    assert item("toplam varhklar") == "total_assets"                  # "lı" read as h
    assert item("nakit ve nakit penzerleri") == "cash"                # one wrong letter in a long label
    assert item("toplamikaynaklar") == "total_liabilities_equity"     # one letter too many
    assert item("toplamzkaynaklar") is None                           # one letter from "toplam özkaynaklar" AND "toplam kaynaklar"
    assert item("hasilot") is None                                    # short labels must be exact


# synthetic scanned pages: a label at the left, amounts right-aligned in columns
def page(lines: list[tuple[str, list[str]]], n: int = 1, xs: tuple[float, ...] = (300.0, 400.0, 500.0, 600.0)) -> dict:
    words = []
    for k, (label, cells) in enumerate(lines):
        y = 100.0 + 14.0 * k
        if label:
            words.append([40.0, y, 40.0 + 5.0 * len(label), y + 10.0, label, 0.99])
        for j, c in enumerate(cells):
            if c:
                words.append([xs[j] - 5.0 * len(c), y, xs[j], y + 10.0, c, 0.99])
    return {"n": n, "main": "ocr", "ocr": words}


BS_HEAD = ("Bilanço (TL)", ["31.12.2021", "31.12.2022", "31.12.2023"])
IS_HEAD = ("Gelir Tablosu (TL)", ["31.12.2021", "31.12.2022", "31.12.2023"])


def cells(tables, item: str) -> dict:
    return {t.cols[j].period: v for t in tables for j, v, *_ in t.rows.get(item, [])}


def test_table_rows_and_units():
    tabs, _ = s4.page_tables("f.pdf", page([("Özet (Bin TL)", ["2021", "2022", "2023"]),
                                           ("Hasılat", ["1.200", "1.500", "2.100"]),
                                           ("Net Dönem Kârı", ["", "150", "310"])]), None)
    assert cells(tabs, "revenue") == {"2021-12": 1_200_000.0, "2022-12": 1_500_000.0, "2023-12": 2_100_000.0}
    assert cells(tabs, "net_profit") == {"2022-12": 150_000.0, "2023-12": 310_000.0}        # the empty cell shifts nothing


def test_number_without_separators_among_grouped_ones_is_dropped():
    # an amount the OCR read upside down comes out without its dots: such a cell is left empty
    tabs, _ = s4.page_tables("f.pdf", page([BS_HEAD,
                                           ("Nakit ve Nakit Benzerleri", ["10.000.000", "12.000.000", "15.000.000"]),
                                           ("Toplam Varlıklar", ["233.134.661", "303.384.623", "670698869"]),
                                           ("Toplam Özkaynaklar", ["71.463.778", "138.121.279", "216.533.677"])]), None)
    assert cells(tabs, "total_assets") == {"2021-12": 233_134_661.0, "2022-12": 303_384_623.0}
    assert cells(tabs, "equity")["2023-12"] == 216_533_677.0


def test_years_under_a_label_are_not_amounts():
    tabs, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Hasılat", ["2021", "2022", "2023"])]), None)
    assert cells(tabs, "revenue") == {}


def test_note_numbers_and_dashes_in_a_statement():
    # audit report of ADGYO: "Kısa Vadeli Borçlanmalar 13 122.405.670 -": 13 is the note, "-" is nil
    xs = (200.0, 300.0, 400.0, 500.0)
    head = ("Bilanço (TL)", ["", "31.12.2021", "31.12.2022", "31.12.2023"])
    rows = [("Nakit ve Nakit Benzerleri", ["7", "1.000.000", "2.000.000", "3.000.000"]),
            ("Kısa Vadeli Borçlanmalar", ["13", "122.405.670", "-", "5.000.000"]),
            ("Uzun Vadeli Borçlanmalar", ["14", "-", "-", "-"]),
            ("Toplam Varlıklar", ["", "100.000.000", "200.000.000", "300.000.000"])]
    tabs, _ = s4.page_tables("f.pdf", page([head] + rows, 1, xs), None)
    assert cells(tabs, "cash") == {"2021-12": 1_000_000.0, "2022-12": 2_000_000.0, "2023-12": 3_000_000.0}
    assert cells(tabs, "debt_short") == {"2021-12": 122_405_670.0, "2022-12": 0.0, "2023-12": 5_000_000.0}
    assert cells(tabs, "debt_long") == {"2021-12": 0.0, "2022-12": 0.0, "2023-12": 0.0}


def test_misplaced_comma_in_a_grouped_number():
    tabs, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Uzun Vadeli Borçlanmalar", ["5.402.086", "576.317", "21,469.709"])]), None)
    assert cells(tabs, "debt_long")["2023-12"] == 21_469_709.0


def test_table_that_runs_on_to_the_next_page():
    first, carried = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"])], 1), None)
    # next page: other column positions; a row with a missing cell is placed once a full row has shown the columns
    xs = (350.0, 450.0, 550.0, 650.0)
    second, _ = s4.page_tables("f.pdf", page([("Kısa Vadeli Borçlanmalar", ["", "20.000.000", "30.000.000"]),
                                             ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"]),
                                             ("Uzun Vadeli Borçlanmalar", ["", "7.000.000", "8.000.000"])], 2, xs), carried)
    assert cells(second, "debt_short") == {}                                         # before any full row: position unknown
    assert cells(second, "debt_long") == {"2022-12": 7_000_000.0, "2023-12": 8_000_000.0}
    whole = s4.group_tables(first + second)
    assert len(whole) == 1 and cells(whole, "equity")["2023-12"] == 60_000_000.0 and cells(whole, "total_assets")["2023-12"] == 300_000_000.0
    # running text ends the table that came over from the last page
    text = ("Şirket'in satışları geçen yıla göre artmış olup bu artışın nedeni fiyatlardır", [])
    third, last = s4.page_tables("f.pdf", page([text, ("Toplam Özkaynaklar", ["1.000.000", "2.000.000", "3.000.000"])], 2), carried)
    assert third == [] and last is None


def run_one(monkeypatch, tables, first_day="2024-05-15"):
    import pandas as pd
    monkeypatch.setattr(s4, "ipo_tables", lambda code: s4.group_tables(tables))
    monkeypatch.setattr(s4, "discount_readings", lambda code: [])
    rec, _ = s4.one_ipo("TEST", pd.Timestamp(first_day))
    return rec


def statements(bs_rows=None, is_rows=None, bs_head=BS_HEAD, is_head=IS_HEAD):
    bs_rows = bs_rows or [("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"]),
                          ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])]
    is_rows = is_rows or [("Hasılat", ["500.000.000", "600.000.000", "700.000.000"]),
                          ("Dönem Kârı (Zararı)", ["10.000.000", "-20.000.000", "30.000.000"])]
    bs, _ = s4.page_tables("f.pdf", page([bs_head] + bs_rows, 1), None)
    inc, _ = s4.page_tables("f.pdf", page([is_head] + is_rows, 2), None)
    return bs + inc


def test_statements_are_read_as_whole_tables(monkeypatch):
    rec = run_one(monkeypatch, statements())
    assert (rec["bs_date"], rec["fy"]) == ("2023-12", "2023-12")
    assert (rec["total_assets"], rec["equity"]) == (300_000_000.0, 60_000_000.0)
    assert (rec["revenue"], rec["revenue_prev"]) == (700_000_000.0, 600_000_000.0)
    assert (rec["net_profit"], rec["net_profit_prev"]) == (30_000_000.0, -20_000_000.0)        # a loss stays negative
    assert rec["equity__st"] == "B"                                                           # one scanned table, no second reading


def test_interim_column_is_not_the_fiscal_year(monkeypatch):
    head = ("Gelir Tablosu (TL)", ["31.12.2022", "31.12.2023", "30.09.2023", "30.09.2024"])
    rows = [("Hasılat", ["600.000.000", "700.000.000", "450.000.000", "520.000.000"]),
            ("Dönem Kârı", ["20.000.000", "30.000.000", "18.000.000", "25.000.000"])]
    bs_head = ("Bilanço (TL)", ["31.12.2022", "31.12.2023", "30.09.2024"])
    rec = run_one(monkeypatch, statements(is_rows=rows, is_head=head, bs_head=bs_head), "2025-01-20")
    assert rec["fy"] == "2023-12" and rec["revenue"] == 700_000_000.0 and rec["bs_date"] == "2024-09"


def test_forecast_and_foreign_currency_tables_are_never_a_source(monkeypatch):
    forecast, _ = s4.page_tables("f.pdf", page([("Projeksiyon (TL)", ["2023", "2024T", "2025T"]),
                                               ("Hasılat", ["700.000.000", "900.000.000", "990.000.000"]),
                                               ("Dönem Kârı", ["30.000.000", "50.000.000", "60.000.000"])], 3), None)
    dollars, _ = s4.page_tables("f.pdf", page([("Gelir Tablosu (USD)", ["31.12.2022", "31.12.2023"]),
                                              ("Hasılat", ["20.000.000", "24.000.000"]),
                                              ("Dönem Kârı", ["1.000.000", "1.100.000"])], 4), None)
    assert forecast[0].forecast and dollars[0].foreign
    rec = run_one(monkeypatch, forecast + dollars)
    assert rec.get("revenue") is None and rec.get("fy") is None


def test_old_balance_sheet_is_withheld(monkeypatch):
    # the newest column was not read: what is left is two years old and must not be published as the latest
    rows = [("Toplam Varlıklar", ["100.000.000", "200.000.000", ""]), ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", ""])]
    rec = run_one(monkeypatch, statements(bs_rows=rows), "2024-05-15")
    assert rec.get("equity") is None and rec.get("bs_date") is None and "could not be read" in rec["notes"]
    assert rec["revenue"] == 700_000_000.0


def test_total_liabilities_and_equity_stands_in_for_total_assets(monkeypatch):
    rows = [("Toplam Varlıklar", ["100.000.000", "200.000.000", ""]),
            ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"]),
            ("Toplam Kaynaklar", ["100.000.000", "200.000.000", "300.000.000"])]
    rec = run_one(monkeypatch, statements(bs_rows=rows))
    assert rec["bs_date"] == "2023-12" and rec["total_assets"] == 300_000_000.0
    # where both totals are read and differ, the balance sheet is withheld
    rows[0] = ("Toplam Varlıklar", ["100.000.000", "200.000.000", "330.000.000"])
    rec = run_one(monkeypatch, statements(bs_rows=rows))
    assert rec["total_assets"] is None and rec["equity"] is None and "differ" in rec["notes"]


def test_equity_above_total_assets_is_withheld(monkeypatch):
    rows = [("Toplam Varlıklar", ["100.000.000", "200.000.000", "30.000.000"]), ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])]
    rec = run_one(monkeypatch, statements(bs_rows=rows))
    assert rec["equity"] is None and rec["total_assets"] is None


def test_gross_profit_above_revenue_withholds_the_income_statement(monkeypatch):
    # a sales table in thousand TL on the next page, under the same header, was read as the revenue line
    rows = [("Hasılat", ["2.986.992", "2.568.021", "3.363.929"]), ("Brüt Kâr", ["411.878.266", "362.606.684", "489.806.180"]),
            ("Dönem Kârı", ["10.000.000", "20.000.000", "30.000.000"])]
    rec = run_one(monkeypatch, statements(is_rows=rows))
    assert rec["revenue"] is None and rec["net_profit"] is None and "gross profit above revenue" in rec["notes"]
    assert rec["equity"] == 60_000_000.0                                                      # the balance sheet is not affected


def test_label_printed_just_above_its_amounts():
    words = page([BS_HEAD, ("Hasılat", []), ("", ["3.363.929.312", "2.986.992.246", "2.568.021.468"])])
    words["ocr"][-3][1] += -9.0       # the amounts stand 5 points below the label line, not a full line
    words["ocr"][-2][1] += -9.0
    words["ocr"][-1][1] += -9.0
    for w in words["ocr"][-3:]:
        w[3] = w[1] + 10.0
    tabs, _ = s4.page_tables("f.pdf", words, None)
    assert cells(tabs, "revenue")["2023-12"] == 2_568_021_468.0


def test_columns_without_a_period_on_the_right_are_left_out():
    # "son 4 çeyrek" / change columns after the dated ones: their amounts must not shift the dated columns
    tabs, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Net Satışlar", ["144.437.531", "217.261.813", "313.096.450", "588.399.423"])]), None)
    assert cells(tabs, "revenue") == {"2021-12": 144_437_531.0, "2022-12": 217_261_813.0, "2023-12": 313_096_450.0}


def test_damaged_number_is_dropped_when_the_page_prints_separators():
    # only one statement line on the page, but the other rows show that the page prints thousands separators
    tabs, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Nakit ve Nakit Benzerleri", ["1.073.715", "7.384.272", "22804790"]),
                                           ("Ticari Alacaklar", ["11.111.111", "22.222.222", "33.333.333"])]), None)
    assert cells(tabs, "cash") == {"2021-12": 1_073_715.0, "2022-12": 7_384_272.0}


def test_any_full_row_places_the_columns_of_a_table_that_came_over():
    _, carried = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"])], 1), None)
    xs = (350.0, 450.0, 550.0, 650.0)
    nxt, _ = s4.page_tables("f.pdf", page([("Geçmiş Yıllar Kârları", ["1.000.000", "2.000.000", "3.000.000"]),
                                          ("Toplam Özkaynaklar", ["40.000.000", "", "60.000.000"])], 2, xs), carried)
    assert cells(nxt, "equity") == {"2021-12": 40_000_000.0, "2023-12": 60_000_000.0}


def test_parent_equity_stands_in_only_without_minorities(monkeypatch):
    rows = [("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"]), ("Ana Ortaklığa Ait Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])]
    rec = run_one(monkeypatch, statements(bs_rows=rows))
    assert rec["equity"] == 60_000_000.0 and "ana ortaklığa ait özkaynaklar" in rec["notes"]
    rows.append(("Kontrol Gücü Olmayan Paylar", ["1.000.000", "2.000.000", "3.000.000"]))
    rec = run_one(monkeypatch, statements(bs_rows=rows))
    assert rec.get("equity") is None and rec.get("bs_date") is None


def test_ebitda_of_another_company_in_the_report_is_not_taken(monkeypatch):
    own = statements()
    other_bs, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["10.000.000", "20.000.000", "33.000.000"]),
                                               ("Toplam Özkaynaklar", ["4.000.000", "5.000.000", "6.000.000"])], 5), None)
    loose, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("FAVÖK", ["1.000.000", "2.000.000", "3.000.000"])], 6), None)
    rec = run_one(monkeypatch, own + other_bs + loose)
    assert rec["several_entities"] and rec["ebitda"] is None and "cannot be tied" in rec["notes"]
    tied, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Hasılat", ["500.000.000", "600.000.000", "700.000.000"]),
                                           ("FAVÖK", ["70.000.000", "80.000.000", "90.000.000"])], 7), None)
    rec = run_one(monkeypatch, own + other_bs + loose + tied)
    assert rec["ebitda"] == 90_000_000.0


def test_ebitda_in_another_unit_than_operating_profit_is_withheld(monkeypatch):
    # GOLDA, ARASE: EBITDA read from a thousand-lira table as liras, 1/1000 of operating profit
    rows = [("Hasılat", ["500.000.000", "600.000.000", "700.000.000"]),
            ("Esas Faaliyet Kârı", ["60.000.000", "70.000.000", "80.000.000"]),
            ("Dönem Kârı (Zararı)", ["10.000.000", "-20.000.000", "30.000.000"])]
    summary, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Hasılat", ["500.000.000", "600.000.000", "700.000.000"]),
                                              ("FAVÖK", ["70.000", "80.000", "90.000"])], 7), None)
    rec = run_one(monkeypatch, statements(is_rows=rows) + summary)
    assert rec["ebitda"] is None and rec["ebitda__st"] == "X" and "another unit" in rec["notes"]
    ok, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Hasılat", ["500.000.000", "600.000.000", "700.000.000"]),
                                         ("FAVÖK", ["70.000.000", "80.000.000", "90.000.000"])], 7), None)
    rec = run_one(monkeypatch, statements(is_rows=rows) + ok)
    assert rec["ebitda"] == 90_000_000.0


def test_summary_in_millions_without_a_unit_is_not_a_source(monkeypatch):
    rows_bs = [("Aktif Toplamı", ["69,1", "127,8", "166,5"]), ("Toplam Özkaynaklar", ["28,4", "48,6", "46,7"])]
    rows_is = [("Hasılat", ["118,2", "175,5", "211,6"]), ("Dönem Kârı", ["11,0", "24,7", "36,4"])]
    rec = run_one(monkeypatch, statements(bs_rows=rows_bs, is_rows=rows_is, bs_head=("Varlıklar", ["2021", "2022", "2023"]),
                                          is_head=("Kâr / Zarar", ["2021", "2022", "2023"])))
    assert rec.get("revenue") is None and rec.get("equity") is None
    assert rec["n_usable_tables"] == 0 and rec["tables_skipped_unit"] >= 1      # the two halves count as one statement


def test_profit_in_the_equity_block_is_not_the_profit_for_the_period(monkeypatch):
    # the balance sheet shows the parent's share (60,251,635) and happens to carry a sales line; the income statement
    # shows the profit for the period including minorities (60,383,710): the income statement decides
    bs_rows = [("Net Satışlar", ["374.416.206", "469.493.808", "469.376.961"]), ("Toplam Varlıklar", ["233.134.661", "303.384.623", "398.859.049"]),
               ("Geçmiş Yıllar Kârları", ["6.260.332", "17.918.062", "56.263.924"]),
               ("Net Dönem Kârı", ["11.734.481", "48.106.958", "60.251.635"]), ("Toplam Özkaynaklar", ["71.463.778", "138.121.279", "216.533.677"])]
    is_rows = [("Hasılat", ["374.416.206", "469.493.808", "469.376.961"]), ("Dönem Kârı", ["11.734.481", "48.172.835", "60.383.710"])]
    tabs = statements(bs_rows=bs_rows, is_rows=is_rows)
    rec = run_one(monkeypatch, tabs, "2024-04-08")
    assert rec["net_profit"] == 60_383_710.0 and rec["net_profit_prev"] == 48_172_835.0
    rec = run_one(monkeypatch, list(reversed(tabs)), "2024-04-08")                 # whatever the order in the report
    assert rec["net_profit"] == 60_383_710.0


def test_only_the_ipo_discount_is_the_ipo_discount():
    def values(text: str, tier: int) -> list[float]:
        from dataset_v4.common import fold
        return sorted({x[0] for x in s4.discounts_in(fold(text)) if x[5] == tier})
    assert values("elde edilen değere %20 halka arz iskontosu uygulanmıştır.", 1) == [20.0]
    assert values("Hedef Değer 83,5 100% 2,28 Halka Arz İskontosu -20% Adil Değer 66,7", 1) == [20.0]       # value after the label
    assert values("Tahmini İskonto Oranı* %1,94 Halka Arz İskonto Oranı %19,94 Halka Arz İskontolu Özsermaye Değeri", 1) == [19.94]
    assert values("%19,94 oranında halka arz iskontosu sonrasında ise özsermaye değeri", 1) == [19.94]
    # other discounts in a price report are not the IPO discount, however often they are printed
    assert values("elektrik satış fiyatının %15 iskontolu olarak geliştiği", 1) == []
    assert values("benzer şirket çarpanlarına %26 çarpan iskontosu uygulanmış, halka arz fiyatı böyle bulunmuştur", 2) == []
    assert values("öngörülen riskler için %50 iskonto uygulanarak halka arz edilecek payların değeri", 2) == []
    # a report that never uses the phrase: a plain discount next to "halka arz" counts, at tier 2
    assert values("hesaplanan pay değerine %25 iskonto uygulanarak halka arz fiyatı 12,50 TL olarak belirlenmiştir", 2) == [25.0]


def test_unit_printed_under_the_header(monkeypatch):
    unit_row = ("", ["mn TL", "mn TL", "mn TL"])
    bs, _ = s4.page_tables("f.pdf", page([("Varlıklar", ["2021", "2022", "2023"]), unit_row, ("Aktif Toplamı", ["69,1", "127,8", "166,5"]),
                                         ("Toplam Özkaynaklar", ["28,4", "48,6", "46,7"])], 1), None)
    assert bs[0].unit == 1e6 and cells(bs, "total_assets")["2023-12"] == 166_500_000.0


# ---- findings of the independent review of 29 November 2026 (data/v4/verification/review_opus/review.md)

def test_review_newest_fiscal_year_lost_is_not_replaced_by_the_year_before(monkeypatch):
    # HOROZ: the header of the 2023 column was damaged, the reader published fiscal 2022 for a listing in June 2024
    head = ("Gelir Tablosu (TL)", ["31.12.2021", "31.12.2022", "3l.l2.2o23"])
    rec = run_one(monkeypatch, statements(is_head=head), "2024-06-07")
    assert rec.get("revenue") is None and rec.get("fy") is None and "could not be dated" in rec["notes"]


def test_review_newest_balance_sheet_lost_is_not_replaced_by_an_older_one(monkeypatch):
    # DOFER / BEGYO: the totals of the interim column were not read; the year-end column must not take its place
    head = ("Bilanço (TL)", ["31.12.2021", "31.12.2022", "30.09.2023"])
    ihead = ("Gelir Tablosu (TL)", ["31.12.2020", "31.12.2021", "31.12.2022"])
    rows = [("Toplam Varlıklar", ["100.000.000", "200.000.000", "abc"]), ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])]
    rec = run_one(monkeypatch, statements(bs_rows=rows, bs_head=head, is_head=ihead), "2023-12-08")
    assert rec.get("equity") is None and rec.get("bs_date") is None and rec["bs_date__blocked"] == "2023-09"
    assert rec["fy"] == "2022-12" and rec["revenue"] == 700_000_000.0
    # BEGYO: the total was printed "2.391,206.823" by the OCR; read as groups of thousands it stays in its column
    rows[0] = ("Toplam Varlıklar", ["100.000.000", "200.000.000", "2.391,206.823"])
    rows[1] = ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "840.482.199"])
    rec = run_one(monkeypatch, statements(bs_rows=rows, bs_head=head, is_head=ihead), "2023-12-08")
    assert (rec["bs_date"], rec["total_assets"], rec["equity"]) == ("2023-09", 2_391_206_823.0, 840_482_199.0)


def test_review_quarter_column_of_a_balance_sheet_is_the_quarter_end():
    # ISKPL: "2017 | 2018 | 2019 | 3.Ç. 2020" - the last column is 30.09.2020, and it is never a fiscal year
    cols = s4.header_at(text_rows("Bilanço 2018 2019 3.Ç. 2020"), 0)
    assert [(c.period, c.months) for c in cols] == [("2018-12", 12), ("2019-12", 12), ("2020-09", 3)]
    assert [(c.period, c.months) for c in s4.header_at(text_rows("TL 2019 2020 2021/3Ç"), 0)][-1] == ("2021-09", 3)


def test_review_one_caption_does_not_date_the_interim_group(monkeypatch):
    # SMRTG: "31 Aralık: 2018 2019 2020 | (30 Eylül, caption not read) 2020 2021" - the nine-month 2021 column was
    # published as fiscal 2021
    cols = s4.header_at(text_rows("31 Aralık\nTL 2018 2019 2020 2020 2021"), 1)
    assert [(c.period, c.kind) for c in cols] == [("2018-12", "actual"), ("2019-12", "actual"), ("2020-12", "actual"), (None, "interim"), (None, "interim")]
    inc, _ = s4.page_tables("f.pdf", page([("", ["31 Aralık", "", "", "", ""]), ("TL", ["2018", "2019", "2020", "2020", "2021"]),
                                          ("Hasılat", ["300.000.000", "401.787.000", "579.697.636", "380.000.000", "516.271.000"]),
                                          ("Dönem Kârı", ["20.000.000", "30.000.000", "57.741.901", "25.000.000", "27.400.000"])], 2,
                                         (300.0, 380.0, 460.0, 540.0, 620.0)), None)
    bs, _ = s4.page_tables("f.pdf", page([("Bilanço (TL)", ["31.12.2019", "31.12.2020", "30.09.2021"]),
                                         ("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"]),
                                         ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])], 1), None)
    rec = run_one(monkeypatch, bs + inc, "2022-03-24")
    assert (rec["fy"], rec["revenue"], rec["net_profit"]) == ("2020-12", 579_697_636.0, 57_741_901.0)
    assert rec["bs_date"] == "2021-09"


def test_review_projection_with_plain_years_is_not_a_statement(monkeypatch):
    # GOKNR: "Gelir Tablosu 2022 ... 2027" for a listing in March 2023, no "T", no "tahmin" near the header
    proj, _ = s4.page_tables("f.pdf", page([("Gelir Tablosu (TL)", ["2022", "2023", "2024", "2025"]),
                                           ("Hasılat", ["3.610.000.000", "4.100.000.000", "4.900.000.000", "5.800.000.000"]),
                                           ("Dönem Kârı", ["410.000.000", "520.000.000", "640.000.000", "790.000.000"])], 3), None)
    rec = run_one(monkeypatch, proj, "2023-03-09")
    assert rec.get("revenue") is None and rec["tables_skipped_future"] == 1 and rec["n_usable_tables"] == 0


def test_review_periods_a_listing_date_allows(monkeypatch):
    # a year-end balance sheet 12 months before the listing: the report must hold a newer one
    rec = run_one(monkeypatch, statements(), "2024-12-08")
    assert rec.get("equity") is None and "a newer one must exist" in rec["notes"] and rec["revenue"] == 700_000_000.0
    # fiscal year two years before a listing in June: a newer fiscal year must exist
    rec = run_one(monkeypatch, statements(), "2025-06-07")
    assert rec.get("revenue") is None and "a newer fiscal year must exist" in rec["notes"]
    # the same fiscal year is fine for a listing in February (the statements of the year just ended are not out yet)
    head = ("Bilanço (TL)", ["31.12.2022", "31.12.2023", "30.09.2024"])
    rec = run_one(monkeypatch, statements(bs_head=head), "2025-02-20")
    assert (rec["fy"], rec["bs_date"], rec["revenue"]) == ("2023-12", "2024-09", 700_000_000.0)


def test_review_fiscal_year_later_than_the_balance_sheet_withholds_both(monkeypatch):
    head = ("Bilanço (TL)", ["31.12.2021", "31.12.2022", "30.09.2023"])
    rec = run_one(monkeypatch, statements(bs_head=head), "2024-02-15")
    assert rec.get("revenue") is None and rec.get("equity") is None and "do not fit together" in rec["notes"]


def test_review_second_reading_adds_no_table():
    first, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["100.000.000", "200.000.000", "300.000.000"])]), None)
    second, _ = s4.page_tables("f.pdf", page([("Satışlar (bin USD)", ["2021", "2022", "2023"]), ("Hasılat", ["302.506", "410.000", "709.654"]),
                                             ("Dönem Kârı", ["10.000", "20.000", "30.000"])]), None)
    merged = s4.merge_second(first, second)
    assert len(merged) == 1 and "revenue" not in merged[0].rows


def test_review_ebitda_label():
    assert s4.item_of("ebitda") == "ebitda" and s4.item_of("ebitda marji") is None


def test_same_number_on_another_page_gives_A(monkeypatch):
    again, _ = s4.page_tables("f.pdf", page([("Özet Bilanço (TL)", ["31.12.2022", "31.12.2023"]),
                                            ("Toplam Özkaynaklar", ["50.000.000", "60.000.000"]),
                                            ("Dipnot", ["1", "2"])], 9), None)
    rec = run_one(monkeypatch, statements() + again)
    assert rec["equity__st"] == "A" and rec["total_assets__st"] == "B"


def test_second_reading_fills_but_never_replaces():
    first, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["100.000.000", "200.000.000", ""])]), None)
    second, _ = s4.page_tables("f.pdf", page([BS_HEAD, ("Toplam Varlıklar", ["100.000.000", "222.000.000", "300.000.000"]),
                                             ("Toplam Özkaynaklar", ["40.000.000", "50.000.000", "60.000.000"])]), None)
    merged = s4.merge_second(first, second)
    assert len(merged) == 1
    assert cells(merged, "total_assets") == {"2021-12": 100_000_000.0, "2022-12": 200_000_000.0, "2023-12": 300_000_000.0}
    assert ("total_assets", 2) in merged[0].second_cells and ("total_assets", 1) not in merged[0].second_cells
    assert s4.confirm("TEST", merged[0], "total_assets", "2023-12", 300_000_000.0) == "B"      # second reading only
    # a number both readings have: equal -> confirmed, different -> withheld
    s4.SECOND[("TEST", "f.pdf", 1)] = second
    assert s4.confirm("TEST", merged[0], "total_assets", "2021-12", 100_000_000.0) == "B+"
    assert s4.confirm("TEST", merged[0], "total_assets", "2022-12", 200_000_000.0) == "X"
    del s4.SECOND[("TEST", "f.pdf", 1)]


def test_one_digit_misread_breaks_the_income_statement_arithmetic(monkeypatch):
    # MOPAS (fifth blind test): 2022 net profit printed 356.230.584, read 366.230.584 by both OCR readings
    rows = [("Hasılat", ["500.000.000", "8.951.907.525", "11.359.651.958"]),
            ("Vergi Öncesi Kâr", ["50.000.000", "593.051.602", "946.373.964"]),
            ("Vergi", ["(10.000.000)", "(92.415.776)", "(159.580.674)"]),        # as printed in MOPAS: "Vergi" is the current tax here
            ("Ertelenmiş Vergi Geliri/(Gideri)", ["(5.000.000)", "(144.405.242)", "(26.963.168)"]),
            ("Net Kâr", ["35.000.000", "366.230.584", "759.830.122"])]
    rec = run_one(monkeypatch, statements(is_rows=rows), "2024-05-15")
    assert rec["net_profit"] == 759_830_122 and rec["net_profit_prev"] is None and "misread digit" in rec["notes"]
    # a difference that is not one digit (a minority interest) proves nothing: the value stays
    rows[4] = ("Net Kâr", ["35.000.000", "356.230.584", "742.103.441"])
    rec = run_one(monkeypatch, statements(is_rows=rows), "2024-05-15")
    assert rec["net_profit"] == 742_103_441 and rec["net_profit_prev"] == 356_230_584
    assert s4.one_digit_slip(10_000_000) and s4.one_digit_slip(-300) and not s4.one_digit_slip(1) and not s4.one_digit_slip(17_727_681)


def test_rounding_in_a_thousand_lira_table_is_not_a_misread_digit(monkeypatch):
    head = ("Gelir Tablosu (Bin TL)", ["2021", "2022", "2023"])
    rows = [("Hasılat", ["700.000", "778.325", "900.000"]), ("Satışların Maliyeti", ["(600.000)", "(681.754)", "(800.000)"]),
            ("Brüt Kâr", ["100.000", "96.572", "100.000"]), ("Dönem Kârı", ["10.000", "20.000", "30.000"])]
    rec = run_one(monkeypatch, statements(is_rows=rows, is_head=head), "2024-05-15")
    assert rec["revenue_prev"] == 778_325_000 and "misread digit" not in rec["notes"]


def test_bracketed_amount_with_spaces_for_separators():
    tabs, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Vergi", ["(22 261 045)", "(92.415 776)", "(159 580.674)"])]), None)
    assert cells(tabs, "tax_total") == {"2021-12": -22_261_045.0, "2022-12": -92_415_776.0, "2023-12": -159_580_674.0}


# ---- step 3b: the offer as realised (post-offer ratios use the new shares actually issued, never the plan)

def realised(monkeypatch, sonuc: str, tssd: str, plan: dict, sold: float):
    import pandas as pd
    from dataset_v4.common import fold
    texts = {"sonuc": " ".join(fold(sonuc).split()), "tssd": " ".join(fold(tssd).split())}
    monkeypatch.setattr(s3b, "text_of", lambda code, kind, index=None: texts[kind])
    off = pd.Series({"new_shares": plan.get("new"), "existing_shares": plan.get("existing"), "offered_base": plan["base"],
                     "capital_before": plan.get("cb"), "capital_after": plan.get("ca"), "new_shares__st": "A"})
    return s3b.one_ipo("TEST", off, pd.Series({"nom_dist_total": sold, "t1_doc": None}))


def test_realised_new_shares_when_part_of_the_capital_increase_is_cancelled(monkeypatch):
    # MERCN: the announcement restates the plan (45 -> 65 million) and then gives the realised capital (63.456.982)
    sonuc = ("Şirket'in çıkarılmış sermayesinin 45.000.000 TL'den 65.000.000 TL'ye artırılması nedeniyle ... 18.456.982 TL nominal "
             "değerli paylar dağıtıma konu edilmiştir. Bu kapsamda, Şirket'in sermayesi 45.000.000 TL'den 63.456.982 TL'ye artırılacak "
             "olup, 1.543.018 TL nominal değerli paylar iptal edilecektir.")
    rec = realised(monkeypatch, sonuc, "", {"new": 20_000_000, "existing": 0, "base": 20_000_000, "cb": 45_000_000, "ca": 65_000_000}, 18_456_982)
    assert rec["new_shares_realised"] == 18_456_982 and rec["new_shares_realised__st"] == "A" and rec["capital_after_realised"] == 63_456_982


def test_realised_new_shares_when_the_existing_sale_and_part_of_the_increase_are_cancelled(monkeypatch):
    # SERNT
    sonuc = ("ortak satışı yoluyla halka arzı planlanan 21.450.000 TL nominal değerli payların satışı ve sermaye artırımı yoluyla halka "
             "arzı planlanan 128.600.000 TL nominal değerli payların 15.600.000 TL nominal değerli kısmının satışı iptal edilerek toplamda "
             "113.000.000 TL nominal değerli paylar dağıtıma konu edilmiştir.")
    rec = realised(monkeypatch, sonuc, "", {"new": 128_600_000, "existing": 21_450_000, "base": 150_050_000, "cb": 300_000_000}, 113_000_000)
    assert rec["new_shares_realised"] == 113_000_000


def test_additional_sale_from_an_existing_shareholder_leaves_the_capital_unchanged(monkeypatch):
    tssd = ("toplanan kesin talebin satışa sunulan pay miktarından fazla olması halinde mevcut ortak Metin Barokas'a ait 3.400.000 TL "
            "nominal değerli 3.400.000 adet pay ... dağıtıma tabi tutulacak toplam pay miktarına eklenmesi planlanmaktadır. Halka arza "
            "beklenen oranda talep gelmemesi durumunda satılan pay tutarı sermaye artırımı ile halka arz edilen tutardan karşılanacaktır.")
    rec = realised(monkeypatch, "", tssd, {"new": 13_000_000, "existing": 4_000_000, "base": 17_000_000, "cb": 53_000_000}, 20_400_000)
    assert rec["additional_source"] == "existing" and rec["new_shares_realised"] == 13_000_000
    # the additional sale split among several shareholders, one amount printed with an OCR slip
    tssd = ("talebin fazla olması halinde, mevcut ortaklardan Doğanlar Holding A.Ş.'ye ait 2.500.000 TL nominal değerli ile Maven A.Ş.'ye "
            "ait 2.500.000 TL nominal değerli olmak üzere toplamda 5.o00.000 TL nominal değerli payların dağıtıma eklenmesi planlanmaktadır.")
    rec = realised(monkeypatch, "", tssd, {"new": 22_000_000, "existing": 14_666_666, "base": 36_666_666, "cb": 128_000_000}, 41_666_666)
    assert rec["additional_source"] == "existing" and rec["new_shares_realised"] == 22_000_000


def test_realised_new_shares_are_left_empty_when_the_documents_do_not_settle_them(monkeypatch):
    # part of a mixed offer was not sold and the announcement does not say which part: no guess, no plan
    rec = realised(monkeypatch, "halka arz tamamlanmıştır.", "", {"new": 20_000_000, "existing": 10_000_000, "base": 30_000_000, "cb": 80_000_000}, 25_000_000)
    assert rec["new_shares_realised"] is None and "not settled" in rec["notes"]
    # an additional sale whose source the sale announcement does not reveal
    rec = realised(monkeypatch, "", "ek satış yapılabilecektir.", {"new": 20_000_000, "existing": 10_000_000, "base": 30_000_000, "cb": 80_000_000}, 36_000_000)
    assert rec["new_shares_realised"] is None


def test_sold_as_planned_and_existing_only_offers(monkeypatch):
    rec = realised(monkeypatch, "", "", {"new": 20_000_000, "existing": 10_000_000, "base": 30_000_000, "cb": 80_000_000}, 30_000_000)
    assert rec["new_shares_realised"] == 20_000_000
    rec = realised(monkeypatch, "", "", {"new": None, "existing": 30_000_000, "base": 30_000_000, "cb": 80_000_000}, 30_000_000)
    assert rec["new_shares_realised"] == 0 and rec["capital_after_realised"] == 80_000_000



def test_price_stabilisation_from_the_heading_answer_and_the_sub_items():
    from dataset_v4.s3d_prospectus_facts import statements
    from dataset_v4.common import fold
    # EKDMR: the heading of item 26.5 answered with "Yoktur"
    t = fold("26.4. Piyasa yapıcı ve piyasa yapıcılığın esasları: Yoktur. 26.5. Fiyat istikrarı işlemlerinin planlanıp planlanmadığı: Yoktur. 27. Mevcut")
    assert {v for v, _ in statements(t)} == {0}
    # CVKMD (glued by the OCR) and NETCD ("planlarmamaktadir", the stamp's dots inside) through the heading's answer
    assert {v for v, _ in statements("26.5.fiyatistikrariislemlerininplanlanipplanlanmadigi: fiyatistikrariislemleriplanlanmamaktadir. tera")} == {0}
    assert {v for v, _ in statements("26.5. fiyat istikrar islemlerinin planlanip planlanmadigt: t.c.+ planlarmamaktadir. 1023")} == {0}
    # ISSEN (OCR): the period of item 26.5.2 is filled in -> planned
    t = ("26.5.2. fiyat istikran ilemlerinin ger4rekletirilebilecegi zaman arahg1: paylarm borsada i~iem gormeye "
         "ba~iamasmdan itibaren 30 giindiir. 26.5.3. fiyat")
    assert [v for v, _ in statements(t)] == [1]
    # BULGS (OCR): the broker of item 26.5.3 is named -> planned
    t = "26.5.3 fiyat istikrarma ili~kin i~lemleri ger~ekle~tirebilecek arac1 kurumun ticaret unvam: bulls yatmm menkul degerler a.s. 26.5.4"
    assert [v for v, _ in statements(t)] == [1]
    # the sub-items answered with "Yoktur" give nothing
    t = fold("26.5.2 Fiyat istikrarı işlemlerinin gerçekleştirilebileceği zaman aralığı: Yoktur. 26.5.3 Fiyat istikrarına ilişkin "
             "işlemleri gerçekleştirebilecek aracı kurumun ticaret unvanı: Yoktur.")
    assert statements(t) == []


def test_note_with_sub_number_and_profit_before_tax_on_two_lines():
    # HUNER: "Hasılat 19.1. 112.147.202 89.590.611 ... -": the note "19.1." is not the first amount
    xs = (200.0, 300.0, 400.0, 500.0)
    head = ("Gelir Tablosu (TL)", ["", "31.12.2021", "31.12.2022", "31.12.2023"])
    tabs, _ = s4.page_tables("f.pdf", page([head, ("Hasılat", ["19.1.", "1.000.000", "2.000.000", "-"])], 1, xs), None)
    assert cells(tabs, "revenue") == {"2021-12": 1_000_000.0, "2022-12": 2_000_000.0, "2023-12": 0.0}      # "-" is nil
    # ARTMS: "Sürdürülen faaliyetler vergi öncesi" / "dönem karı" is the profit before tax, not the net profit
    tabs, _ = s4.page_tables("f.pdf", page([IS_HEAD, ("Sürdürülen faaliyetler vergi öncesi", []),
                                           ("dönem karı", ["81.422.521", "30.433.257", "61.311.026"]),
                                           ("Dönem net karı", ["64.936.722", "36.698.769", "72.995.399"])]), None)
    assert cells(tabs, "net_profit") == {"2021-12": 64_936_722.0, "2022-12": 36_698_769.0, "2023-12": 72_995_399.0}


def test_note_pages_of_an_audit_report_are_recognised():
    # ISSEN, PNLSN, INTET: the notes print an associate's or a subsidiary's summary statements
    p = page([("İŞBİR SENTETİK DOKUMA SANAYİ A.Ş.", []), ("KONSOLİDE FİNANSAL TABLOLARA İLİŞKİN DİPNOTLAR", []),
              ("Net satışlar", ["50.954.486", "33.115.798", "17.037.277"])])
    assert s4.note_page(p)
    p = page([("Metropal Kurumsal Hizmetler A.Ş.", []), ("Konsolide Finansal Tablolara İlişkin Açıklayıcı Dipnotlar", [])])
    assert s4.note_page(p)
    # the statement itself: the footer "İlişikteki dipnotlar ... ayrılmaz parçasıdır" is not a note heading
    p = page([BS_HEAD, ("Toplam Varlıklar", ["1", "2", "3"]), ("İlişikteki dipnotlar bu finansal tabloların ayrılmaz parçasıdır.", [])])
    assert not s4.note_page(p)


def test_two_documents_settled_by_the_documents(monkeypatch, tmp_path):
    import pandas as pd
    from dataset_v4 import s4d_two_documents as s4d
    base = {"fy": "2023-12", "bs_date": "2023-12"}
    pd.DataFrame([
        {"code": "GRP", **base, "debt_short": 1_091_519_875.0, "debt_short__st": "B+", "bs_page": "ftr.pdf p37"},
        {"code": "TXT", **base, "equity": 1_383_577_476.0, "equity__st": "B+", "bs_page": "ftr.pdf p48"},
        {"code": "MAN", **base, "debt_long": 104_988_913.0, "debt_long__st": "B", "bs_page": "ftr.pdf p15"},
    ]).to_csv(tmp_path / "fin_wide.csv", index=False)
    pd.DataFrame([
        {"code": "GRP", **base, "debt_short": 2_238_204_736.0, "debt_short__st": "B+", "bs_page": "izahname.pdf p17"},
        {"code": "TXT", **base, "equity": 1_383_677_476.0, "equity__st": "B+", "bs_page": "izahname.pdf p8"},
        {"code": "MAN", **base, "debt_long": 30_110_894.0, "debt_long__st": "B+", "bs_page": "izahname.pdf p9"},
    ]).to_csv(tmp_path / "fin_wide_bdr.csv", index=False)
    # KOTON: the audit report prints the price report's amount on the sub-line of the same item
    pd.DataFrame([{"code": "GRP", "item": "debt_short", "period": "2023-12", "value": v, "unit": 1.0}
                  for v in (2_238_204_736.0, 1_091_519_875.0)]).to_csv(tmp_path / "fin_readings_bdr.csv", index=False)
    pd.DataFrame([{"code": "MAN", "item": "debt_long", "value": 30_110_894, "document": "izahname.pdf", "page": 9,
                   "note": "labels one line off in the price report"}]).to_csv(tmp_path / "fin_manual.csv", index=False)
    monkeypatch.setattr(s4d, "OUT", tmp_path)
    monkeypatch.setattr(s4d, "MANUAL", tmp_path)
    monkeypatch.setattr(s4d, "page_main", lambda code, ref: "text" if str(ref).startswith("izahname") else "ocr")
    s4d.main()
    f = pd.read_csv(tmp_path / "fin_wide_final.csv").set_index("code")
    assert f.at["GRP", "debt_short"] == 1_091_519_875.0 and f.at["GRP", "debt_short__st"] == "A2"
    assert f.at["TXT", "equity"] == 1_383_677_476.0                    # CWENE: one digit apart, the text layer
    assert f.at["MAN", "debt_long"] == 30_110_894.0 and f.at["MAN", "debt_long__st"] == "M"


def test_capital_from_the_valuation_a_past_increase_the_prospectus_and_the_shareholder_table():
    import re as _re
    from dataset_v4.common import fold as _fold

    def got(text):
        t = _re.sub(r"\s+", " ", _fold(text))
        return {k: s3.amount(m.group(1)) for k, pat in enumerate(s3.FTR_CAPITAL) for m in pat.finditer(t)}
    # the valuation divides by the paid-in capital (BASGZ, GWIND as the OCR prints it, ARASE)
    assert 700_000_000 in got("Başkentgaz ödenmiş sermayesi 700.000.000 1 TL nominal değerli pay başına düşen değer 12,73").values()
    assert 534_791_458 in got("galata wind odenmis sermaycsi 534.791.458 1 tl nominal dcgerli pay basina diiscn deger 6,27").values()
    assert 67_000_000 in got("ağırlıklandırılmış özsermaye değeri 8.790.221.166 nominal sermaye tutarı 67.000.000 pay başına değer 131,20").values()
    # an increase made before the offer (TEZOL); one that the offer will make is not the capital before it
    assert 100_000_000 in got("Şirket'in sermayesi 15,000,000 TL'den 100,000,000 TL'ye arttırılmış olup").values()
    assert 100_000_000 not in got("sermayesi 15.000.000 TL'den 100.000.000 TL'ye artırılmış olacaktır").values()
    # the shareholder table with two totals of 100 % (KLRHO); a sales table with three or more totals is not it (AKHAN)
    assert got("Vahit Kiler 213.469.935 32,84 toplam 650.000.000 100 650.000.000 100 kaynak").get(4) == 650_000_000
    assert 4 not in got("diğer ürünler toplam 7.237.417.736 100 6.865.554.595 100 5.592.585.754 100")
    # the prospectus' own sentence (DAPGM)
    t = _fold("3.4. Paylar, pay grupları ve imtiyazlar Şirket'in çıkarılmış sermayesi 200.000.000 TL'dir.")
    assert [s3.amount(m.group(1)) for m in s3.IZ_CAPITAL.finditer(t)] == [200_000_000]
    # the prospectus cover reads like the sale announcement's opening sentence (BOBET)
    cover = ("Ortaklığımızın çıkarılmış sermayesinin 280.000.000 TL'den 380.000.000 TL'ye çıkarılması nedeniyle artırılacak "
             "100.000.000 TL nominal değerli 100.000.000 adet pay ve mevcut ortaklardan Ayşe Zengin'in sahip olduğu 14.000.000 TL "
             "nominal değerli 14.000.000 adet payların halka arzına ilişkin izahname'dir.")
    r, _ = s3.tssd_readings(cover)
    assert {x[0] for x in r["capital_before"]} == {280_000_000} and {x[0] for x in r["capital_after"]} == {380_000_000}


def test_founding_year_history_tables_former_names_and_other_companies():
    from dataset_v4 import s3f_firm_age as fa
    from dataset_v4.common import fold

    def years(text, kind="ftr", phrase="", first="", peer_page=False):
        return [y for y, _ in fa.years_in(fold(text), 2025, phrase, first, kind, False, peer_page)]
    # a history table (KLKIM, GWIND)
    assert years("Kalekim tarihçe 1973 Şirket, İstanbul'da kuruldu. 1998 Isparta fabrikası kuruldu.", first="kalekim") == [1973]
    # "Şirket, Temmuz 2015'te kurulmuş" (QUAGR), but "... 1914'te kurulmuş" about another company is not taken (EKSUN)
    assert years("Şirket, Temmuz 2015'te kurulmuş olup üretime 2016'da başlamıştır.") == [2015]
    assert years("Yapı Kredi Eksun Gıda yatırım Nitto Fuji 1914'te kurulmuş", phrase="eksun gida") == []
    # "A.Ş." does not end the sentence (MTRKS) and numbers keep their dots (BOBET)
    assert years("Matriks Bilgi Dağıtım Hizmetleri A.Ş. 20.08.2003 tarihinde İstanbul merkezli olarak kurulmuştur.",
                 phrase="matriks bilgi dagitim hizmetleri") == [2003]
    assert years("Şirket, 2003 yılında ise 100.000 TL sermaye ile Zengin ailesi tarafından kurulmuştur.") == [2003]
    # the former name is the issuer (RNPOL); another company named after the issuer is not (BALSU: Kavacık A.Ş.)
    assert years("Rainbow Polikarbonat Sanayi Ticaret A.Ş., 1995 yılında Sümer Yatak Sanayi ve Ticaret Limited Şirketi unvanıyla kurulmuş",
                 kind="bdr", phrase="rainbow polikarbonat", peer_page=True) == [1995]
    assert years("31.12.2021 % Balsu Gıda Sanayi ve Ticaret A.Ş. 6.750.000 100 Kavacık Uluslararası Yönetim Danışmanlık A.Ş. (Kavacık A.Ş.) "
                 "Kavacık A.Ş., 10 Mayıs 2018 tarihinde kurulmuştur.", kind="bdr", phrase="balsu gida", peer_page=True) == []
    # a branch is not the company (INTET)
    assert years("Intetra Teknoloji Almaty Branch (Şirket), Intetra Teknolojinin bir şubesi olarak 2022 yılında kurulmuştur.",
                 kind="bdr", phrase="intetra teknoloji", peer_page=True) == []


def test_discount_that_the_value_per_share_and_the_ipo_price_give(monkeypatch):
    import dataset_v4.common as common
    text = "Değerleme sonucu pay başına fiyat (TL) 33,01 Halka arz fiyatı (TL) 28,00 iskonto oranı 15,2%"
    monkeypatch.setattr(common, "read_pages", lambda code, stem: {"pages": [{"n": 54, "main": "text", "scan": False,
                                                                            "text": [[0, 0, 1, 1, text]]}]})
    monkeypatch.setattr(s4, "page_text", lambda p: text)
    assert s4.arithmetic_discount("MTRKS", "f.pdf", 54, 15.2)          # 1 - 28 / 33.01 = 15.18 %
    assert not s4.arithmetic_discount("MTRKS", "f.pdf", 54, 15.7)
    assert not s4.arithmetic_discount("MTRKS", "f.pdf", 53, 15.2)      # another page


def test_price_stabilisation_ocr_forms_guarantee_item_daily_purchase_and_lockup_clause():
    from dataset_v4.s3d_prospectus_facts import statements
    from dataset_v4.common import fold
    # ARASE (OCR): "planlanmektedir", "istikran"; item 26.5.1 names the broker who plans it
    t = ("26.5. flyat istikrarl 1,lemlerlmin plaalanip plenlanmadigi: fiyat istikrarl lslemlerinin gerceklestirilmesi planlanmektedir. "
         "26.s.1. fiyat fstlarari iylemlerinin yerine getirilmesine yonellk garantinin clmaigna illskln aqikdama? halk yatrim, sirket "
         "paylarma yonelik olarak fiyat istikran iglemlerinde bulunmayl planlamaktadir.")
    v = [x for x, _ in statements(t)]
    assert v and set(v) == {1}
    # the daily purchase programme is not stabilisation (the review of 1 Dec 2026: ALFAS keeps them apart)
    t = fold("Günlük alım uygulaması süresi: Şirket paylarının Borsa'da işlem görmeye başladığı ilk işlem günü dahil olmak "
             "üzere 10 işlem günüdür.")
    assert statements(t) == []
    # a lock-up clause names stabilisation in an exception and says nothing about the plan (FZLGY, KPEKS)
    t = fold("(... Borsa İstanbul'da işlem görmeye başladığı tarihten itibaren 30 gün süreyle gerçekleştirilecek olan fiyat "
             "istikrarı işlemleri neticesinde veya başka bir suretle halka arz eden pay sahibinin edinebileceği paylar hariçtir.)")
    assert statements(t) == []


def test_price_stabilisation_verb_about_a_payment_is_not_a_statement():
    from dataset_v4.s3d_prospectus_facts import statements
    from dataset_v4.common import fold
    # PASEU: the negated verb is about an interest payment
    t = fold("Şirket ve / veya halka arz eden pay sahibi tarafından sağlanacak ve fiyat istikrarı işlemlerinde kullanılacak "
             "fonlar sebebiyle, Pasifik Eurasia tarafından herhangi bir faiz ödemesi yapılmayacaktır.")
    assert statements(t) == []


def test_prospectus_cover_of_a_sale_by_existing_shareholders():
    # KTSKR: "mevcut ortağımız ... sahip olduğu" (possessive), no capital increase
    cover = ("Ortaklığımızın çıkarılmış sermayesinin 11.500.000 TL'lik kısmını temsil eden, mevcut ortağımız Kiler Holding A.Ş.'nin "
             "sahip olduğu 5.750.000 TL nominal değerli toplam 5.750.000 adet payın ve mevcut ortağımız Torunlar Gıda San. ve Tic. A.Ş.'nin "
             "sahip olduğu 5.750.000 TL nominal değerli payların halka arzına ilişkin izahnamedir.")
    r, _ = s3.tssd_readings(cover)
    assert "only_existing" in r and "capital_before" not in r


def test_printed_page_number_above_the_stamps_and_readable_pages():
    from dataset_v4 import s3e_toc as toc
    # ZRGYO: "227" centred at 0.876 of the height, the broker's stamp below it; a phone number fragment off-centre
    words = [[60.0, 100.0, 500.0, 110.0, "Yatırımcıların internet şubesi ve telefon bankacılığı", 0.9],
             [310.0, 733.0, 325.0, 743.0, "227", 0.9],
             [100.0, 751.0, 300.0, 760.0, "(Emlak Pasajı) Kat:1 Beşiktaş", 0.9],
             [370.0, 815.0, 390.0, 825.0, "402", 0.9]]
    page = {"n": 2, "w": 595.0, "h": 842.0, "scan": True, "main": "ocr", "ocr": words}
    assert toc.printed_number(page) == 227
    # a scan whose text layer is only the CMB's stamp is not readable; an OCR'd scan or a digital page is
    stamp = {"n": 3, "scan": True, "main": "text", "text": [[0, 0, 1, 1, "Doğrulama Kodu: 477a1db6"]]}
    assert not toc.readable(stamp)
    assert toc.readable({**stamp, "ocr": words}) and toc.readable({"n": 1, "scan": False, "text": [[0, 0, 1, 1, "x"]]})


def test_proceeds_merge_agreement_zero_fill_and_disagreement(monkeypatch, tmp_path):
    import pandas as pd
    from dataset_v4 import s3g_proceeds_merge as m
    cols = ["code", "invest_pct", "debt_pct", "wc_pct", "other_pct", "page", "note"]
    pd.DataFrame([["AAA", 60, None, 40, None, "p1", ""], ["BBB", None, None, None, None, "p2", "no shares stated"],
                  ["CCC", 70, 30, None, None, "p3", ""]], columns=cols).to_csv(tmp_path / "proceeds_coding_a.csv", index=False)
    pd.DataFrame([["AAA", 61, None, 39, None, "p1", ""], ["BBB", None, None, None, None, "p2", "no shares stated"],
                  ["CCC", 50, 50, None, None, "p3", ""]], columns=cols).to_csv(tmp_path / "proceeds_coding_b.csv", index=False)
    monkeypatch.setattr(m, "MANUAL", tmp_path)
    monkeypatch.setattr(m, "OUT", tmp_path)
    m.main()
    r = pd.read_csv(tmp_path / "proceeds_coded.csv").set_index("code")
    assert r.at["AAA", "invest_pct"] == 60.5 and r.at["AAA", "debt_pct"] == 0 and r.at["AAA", "debt_pct__st"] == "A"
    assert pd.isna(r.at["BBB", "invest_pct"])                                   # nothing coded: nothing published
    assert pd.isna(r.at["CCC", "invest_pct"]) and r.at["CCC", "invest_pct__st"] == "X" and pd.isna(r.at["CCC", "wc_pct"])


def test_price_stabilisation_conditional_sentence_is_not_a_statement():
    from dataset_v4.s3d_prospectus_facts import statements
    from dataset_v4.common import fold
    t = fold("Ek satış hakkı kullanılmaz ise fiyat istikrarına ilişkin işlemler gerçekleştirilmeyecektir.")
    assert statements(t) == []


def test_fiscal_year_ending_in_april_and_interim_pairs():
    s4.NON_DECEMBER_YEAR = True          # the per-IPO switch of one_ipo (IHAAS, 2 Dec 2026) in its default state
    # KAYSE: years to 30 April (three in a row) and two six-month interims to 31 October
    xs = (250.0, 330.0, 410.0, 490.0, 570.0)
    head = ("Gelir Tablosu (TL)", ["30.04.2020", "30.04.2021", "30.04.2022", "31.10.2021", "31.10.2022"])
    tabs, _ = s4.page_tables("f.pdf", page([head, ("Hasılat", ["1.995.582.282", "2.841.531.388", "5.138.188.878", "795.998.567", "1.299.957.631"])],
                                           1, xs), None)
    t = tabs[0]
    assert t.periods(True) == ["2020-04", "2021-04", "2022-04"]
    # two columns of the same month (an interim and the year before) are not fiscal years
    head = ("Gelir Tablosu (TL)", ["31.12.2021", "31.12.2022", "30.06.2022", "30.06.2023"])
    tabs, _ = s4.page_tables("f.pdf", page([head, ("Hasılat", ["100", "200", "50", "90"])], 1, xs[:4]), None)
    assert tabs[0].periods(True) == ["2021-12", "2022-12"]


def test_newer_balance_sheet_read_once_and_far_off_is_not_taken(monkeypatch, tmp_path):
    import pandas as pd
    from dataset_v4 import s4d_two_documents as s4d
    pd.DataFrame([{"code": "RDR", "fy": "2022-12", "bs_date": "2023-03", "equity": 1_294_860_652.0, "equity__st": "B+",
                   "total_assets": 2_400_000_000.0, "total_assets__st": "B+"}]).to_csv(tmp_path / "fin_wide.csv", index=False)
    pd.DataFrame([{"code": "RDR", "fy": "2022-12", "bs_date": "2023-06", "equity": 12_554_286.0, "equity__st": "B",
                   "total_assets": 2_490_862_890.0, "total_assets__st": "B"}]).to_csv(tmp_path / "fin_wide_bdr.csv", index=False)
    monkeypatch.setattr(s4d, "OUT", tmp_path)
    monkeypatch.setattr(s4d, "MANUAL", tmp_path)
    s4d.main()
    f = pd.read_csv(tmp_path / "fin_wide_final.csv").set_index("code")
    assert pd.isna(f.at["RDR", "equity"]) and f.at["RDR", "equity__st"] == "X"        # withheld, the older one is not the latest


def test_prospectus_parts_published_after_t0_are_not_read(monkeypatch):
    import pandas as pd
    from dataset_v4 import docs
    monkeypatch.setattr(docs, "t0", lambda code: pd.Timestamp("2022-12-29 12:01"))
    part = {"kind": "izahm", "publishDate": "29.12.2022 11:45:15"}                     # ASTOR: the same day, a part
    change = {"kind": "izahm", "publishDate": "06.01.2023 13:20:34"}                   # "İzahnamede Meydana Gelen Değişiklikler"
    result = {"kind": "sonuc", "publishDate": "16.01.2023 11:56:05"}                   # t1 documents are not dated by t0
    assert docs.known_at_t0("ASTOR", part) and not docs.known_at_t0("ASTOR", change) and docs.known_at_t0("ASTOR", result)


def test_founding_year_name_as_whole_words_and_the_subject_before_the_year():
    from dataset_v4 import s3f_firm_age as fa
    from dataset_v4.common import fold

    def years(text, kind="ftr", phrase="", peer_page=False):
        return [y for y, _ in fa.years_in(fold(text), 2025, phrase, phrase.split()[0] if phrase else "", kind, False, peer_page)]
    # ENDAE (the review of 1 Dec 2026): Tirenda is a subsidiary; "enda enerji" inside "tirenda enerji" is not the issuer
    assert years("Tire bölgesinde çalışmalar başlamış ve 8 Ocak 2010 tarihinde Enda'nın tek pay sahibi olduğu Tirenda Enerji "
                 "Üretim A.Ş. kurulmuştur.", phrase="enda enerji holding") == []
    # the issuer as "Şirket" right before the year, under its former name
    assert years("2.1 Şirket'in kuruluş tarihçesi ve ortaklık yapısı Şirket 1993 yılında \"Enda Enerji Üretim ve Dağıtım A.Ş.\" "
                 "unvanıyla kurulmuş ve İzmir Ticaret Siciline tescil edilmiştir.", phrase="enda enerji holding") == [1993]
    # "(Şirket)" of a subsidiary before the date is not the issuer (BALSU)
    assert years("Balsu Agro Chile SpA (Şirket) 11 Ekim 2017 tarihinde bir kamu senedi ile kurulmuştur.", kind="bdr",
                 phrase="balsu gida", peer_page=True) == []


def test_saved_price_report_page_gives_subject_and_publication_time():
    from dataset_v4 import s0e_ftr_annex as s0e
    # PNLSN (1 Dec 2026): the search hit was lost; the saved KAP page names the subject and the publication time
    own = ("Bildirim Sorguları 28.01.2022 23:38:31 Panelsan Fiyat Tespit Raporu_1.pdf Fiyat Tespit Raporuna İlişkin Analist "
           "Raporu (Halka Arza Aracılık Eden Kuruluş Tarafından Hazırlanan) 30.01.2022 10:00:00")
    assert s0e.saved_report_meta(own)["publishDate"] == "28.01.2022 23:38:31"
    other = ("09.02.2022 13:33:45 Fiyat Tespit Raporuna İlişkin Analist Raporu (Halka Arza Aracılık Eden Kuruluş Dışında "
             "Farklı bir Kuruluş Tarafından Hazırlanan)")
    assert s0e.saved_report_meta(other) is None                                       # another institution's report
    assert s0e.saved_report_meta("18.06.2021 20:34:14 İzahname (SPK Tarafından Onaylanan)") is None


def test_audit_report_name_with_year_and_month_is_an_interim_period():
    import pandas as pd
    from dataset_v4 import s0d_link_bdr as s0d
    # KIMMR (listed 22 Sep 2021): "Bagımsız Denetim Raporu 2021-6" is the June 2021 interim report, not 2021's year end
    assert s0d.dates_of("Bagımsız Denetim Raporu 2021-6.pdf") == [pd.Timestamp("2021-06-30")]
    assert s0d.wanted(pd.Timestamp("2021-09-22"), "Bagımsız Denetim Raporu 2021-6.pdf")
    assert s0d.dates_of("Ek 1.2 - 2023-03 BDR.pdf") == [pd.Timestamp("2023-03-31")]
    # years in a row stay years
    assert s0d.dates_of("Bagımsız Denetim Raporu 2020-2019-2018") == [pd.Timestamp(f"{y}-12-31") for y in (2020, 2019, 2018)]
    assert s0d.dates_of("30.06.2021 Finansal Tablolar") == [pd.Timestamp("2021-06-30")]


def test_borrowing_labels_with_note_word_and_abbreviations():
    # ATATP's audit report prints the note inside the label; ESCAR and CATES abbreviate (1 Dec 2026)
    assert s4.item_of("uzun vadeli borclanmalar not.8") == "debt_long"
    assert s4.item_of("ticari borclar not") is None
    assert s4.item_of("hasilat dipnot") == "revenue"
    assert s4.item_of("kisa vad. borc.") == "debt_short"
    assert s4.item_of("uz. vad. borc. kisa vad. kis.") == "debt_short_ltpart"
    assert s4.item_of("uzun vad. borc.") == "debt_long"
    assert s4.item_of("uzun vadeli borclanmalarin kisa vadeli") == "debt_short_ltpart"


def _liabilities(lines):
    rows = [BS_HEAD, ("Toplam Varlıklar", ["", "", "1.000.000"]), ("Kısa Vadeli Yükümlülükler", ["", "", "300.000"]),
            ("Kısa Vadeli Borçlanmalar", ["", "", "200.000"]), ("Ticari Borçlar", ["", "", "100.000"]),
            ("Uzun Vadeli Yükümlülükler", ["", "", "150.000"])] + lines + [
            ("Toplam Özkaynaklar", ["", "", "550.000"]), ("Toplam Kaynaklar", ["", "", "1.000.000"])]
    tabs, _ = s4.page_tables("f.pdf", page(rows), None)
    return s4.group_tables(tabs)[0]


def test_a_borrowing_line_the_balance_sheet_does_not_print_is_zero_only_in_a_clean_block():
    # MHRGY, SKYMD: the long-term block holds only other payables, provisions, lease and deferred tax lines
    t = _liabilities([("Diğer Borçlar", ["", "", "50.000"]), ("Uzun Vadeli Karşılıklar", ["", "", "60.000"]),
                      ("Ertelenmiş Vergi Yükümlülüğü", ["", "", "40.000"])])
    assert s4.clean_block(t, "lt_liabilities")
    # GESAN's audit report: the borrowing line misread ("Uzun Vadeli Bon;lanmalar") is not a known non-borrowing line
    t = _liabilities([("Uzun Vadeli Bon;lanmalar", ["", "", "150.000"])])
    assert not s4.clean_block(t, "lt_liabilities")
    # a summary table (ZRGYO's price report) prints the block's total and no lines: nothing can be said
    t = _liabilities([])
    assert not s4.clean_block(t, "lt_liabilities")
    # bank loans under another label
    t = _liabilities([("Banka Kredileri", ["", "", "150.000"])])
    assert not s4.clean_block(t, "lt_liabilities")


def test_shareholder_table_of_the_prospectus_gives_the_capital_before_the_offer():
    # MACKO, izahname_1102736_1.pdf p49 (1 Dec 2026): share groups after "Toplam", the second total printed "100,00"
    t = ("halka arz sonrasi ortaklarin sermaye payi asagidaki gibi olacaktir: halka arz oncesi halka arz sonrasi ortagin adi "
         "soyadi pay grubu sermaye tutari sermaye payi (%) mediazz a 4.225.000 4.225.000 b 8.525.000 51,00 8.525.000 51,00 "
         "halka acik kisim b 0 0,00 8.500.000 34,00 toplam a+b 25.000.000 100,00 25.000.000 100,00 27.3. halka arzdan sonra")
    m = s3.IZ_TABLE.search(t)
    assert m and s3.amount(m.group(1)) == 25_000_000
    # a sales table with three totals is not a shareholder table
    assert not s3.IZ_TABLE.search("toplam 1.000.000 100 2.000.000 100 3.000.000 100")
    # the price reports' rule accepts the decimal "100,00" in the second total as well
    assert s3.FTR_CAPITAL[4].search("ortaklik yapisi toplam 650.000.000 100,00 650.000.000 100,00 kaynak")


def test_ipo_discount_glued_and_misread_but_not_a_unit_label():
    # SOKE p59: "halka arrlskontosu [] 20%" (glued, "i" read as "l")
    assert [x[0] for x in s4.discounts_in("pay basna flyat-tl 9.38 halka arrlskontosu [] 20% - 7,50")] == [20.0]
    # CWENE p10: the table row's unit label "(%)" read as "(5%)": the spaced misreading stays unread
    assert s4.discounts_in("birim pay degeri (tl) 135,73 halka arz lskontosu (5%) %20 halka arz birim pay fiyati") == []


def test_item_613_founding_date_strict_and_loose():
    from dataset_v4 import s3f_firm_age as fa
    # EKDMR: the founding act with its date -> strict
    t = ("6.1.3. ihraccinin kurulus tarihi ve suresiz degilse, ongorulen suresi: sirket istanbul ticaret sicili nezdinde "
         "19.08.1983 tarihinde tescil edilerek kurulmus olup, sirket esas sozlesmesi")
    assert fa.item_613(t, 2025) == (1983, fa.item_613(t, 2025)[1], True)
    # ONRYT: a field "tescil tarihi" is not the founding (audit report and price report: 1980) -> loose only
    t = ("6.1.3. ihraccinin kurulus tarihi ve suresiz degilse, ongorilen siresi: ihracc1'nin ticaret sicile tescil tarihi "
         "13.03.1991 olup suresiz olarak kurulmustur")
    y, _, strict = fa.item_613(t, 2025)
    assert y == 1991 and not strict


def test_two_note_reference_beside_an_empty_cell_is_not_an_amount():
    # SELVA cash-flow statement: the 2020 cell was not read, "14,15" is the note column
    xs = (300.0, 400.0, 500.0, 600.0)
    head = ("Nakit Akış Tablosu (TL)", ["", "31.12.2020", "31.12.2019", "31.12.2018"])
    rows = [("Dönem karı", ["", "33.795.155", "392.587", "6.188.418"]),
            ("Amortisman ve itfa gideri ile ilgili düzeltmeler", ["14,15", "", "2.109.376", "2.013.658"])]
    tabs, _ = s4.page_tables("f.pdf", page([head] + rows, 1, xs), None)
    assert cells(tabs, "depreciation") == {"2019-12": 2_109_376.0, "2018-12": 2_013_658.0}
