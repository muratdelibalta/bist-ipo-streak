"""Data set report v4.1 (2 Dec 2026): the whole data set, cell by cell, and an analysis of what is missing.

Reads a frozen data set folder (default data/dataset/v4_build22/, or another folder given as the first argument) and
the gap agents' readings (data/v4/verification/gap_agent/), writes data/v4/out/veri_seti_v4_1.html (one file, no
network). Nothing is computed here that changes the data set; the categories of the empty cells are the reading of
the agents' notes of 2 Dec 2026 (listed in CATEGORY below, with the IPO codes).

    uv run python report_src/veri_seti_v41.py [snapshot_dir]
"""

from __future__ import annotations

import glob
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SNAP = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "dataset" / "v4_build22"
GA = ROOT / "data" / "v4" / "verification" / "gap_agent"
OUT = ROOT / "data" / "v4" / "out" / "veri_seti_v4_1.html"

CAUSE_TR = {
    "input not read: printed in a held document": ("okunamadi", "Belgede basılı; okunamadı ya da karar bekliyor"),
    "input not printed in any held document": ("basili_degil", "Eldeki belgelerde basılı değil"),
    "withheld (status X)": ("geri", "Geri çekildi: çelişki"),
    "withheld by a check (status X / bounds / units)": ("geri", "Geri çekildi: sınır ya da birim kontrolü"),
    "not defined: the offer had no investor-group tranches (sale on the exchange)": ("tanimsiz", "Tanımsız: yatırımcı grubu dilimi yok (borsada satış)"),
    "not defined: profit fell or the year before was a loss": ("tanimsiz", "Tanımsız: kâr düştü ya da önceki yıl zarar"),
    "not defined: financial company (no 'Hasılat' line; EBITDA not used)": ("tanimsiz", "Tanımsız: finans şirketi (hasılat ve FAVÖK yok)"),
    "not defined: no new shares, the company receives no proceeds": ("tanimsiz", "Tanımsız: yeni pay yok, şirkete fon girmiyor"),
    "not defined: loss in the last fiscal year": ("tanimsiz", "Tanımsız: son mali yıl zarar"),
    "not defined: EBITDA not positive": ("tanimsiz", "Tanımsız: FAVÖK sıfır ya da negatif"),
}

# The empty cells that are NOT empty by definition, grouped by what blocks them (my reading of the gap agents' notes,
# 2 Dec 2026). key: (title, what it is, what I propose, who decides, {code: [inputs]})
CATEGORY = {
    "K1": ("Borç satırının içinde kiralama ya da alt satırlar",
           "Borçlanma satırı basılı, ama içinde kiralama borçları ya da başka alt kalemler var; ya da yalnız bir başlık var. Net borç bu yüzden tanım seçimi bekliyor.",
           "Satırı basıldığı gibi almak (veri setinin geri kalanında olduğu gibi). Onaylarsanız iki okumanın değerleri girilir.",
           "karar",
           {"AHGAZ": ["borrowings"], "EMPAE": ["borrowings"], "GUNDG": ["borrowings"], "MAKIM": ["borrowings"], "MCARD": ["borrowings"],
            "TRILC": ["borrowings"], "YYLGD": ["borrowings"]}),
    "K2": ("Raporun kendi net borcu, bilançodan hesaplanandan farklı",
           "Fiyat tespit raporunun yazdığı net borç ile bilanço satırlarından hesaplanan arasında %6'dan büyük fark var; değer geri çekildi. Çoğu fark raporun kendi tanımından (kiralama, ilişkili taraf borcu, finansal yatırımlar) geliyor.",
           "Bilanço satırlarından hesaplanan net borcu yayımlamak, farkı not etmek. Ya da boş bırakmak (bugünkü durum).",
           "karar",
           {c: ["borrowings"] for c in ("ASTOR", "BYDNR", "CONSE", "ECOGR", "ENDAE", "ISSEN", "MANAS", "MEGMT", "MTRKS", "OBASE", "OFSYM", "OZYSR", "TEZOL")}),
    "K3": ("Fiilen ihraç edilen yeni pay çıkarımla bulunuyor",
           "Sonuç duyurusu yeni ve mevcut payı ayırmıyor; okuyucular \"payların tamamı satıldı\" cümlesinden yeni payı çıkardı. Arz sonrası F/K ve PD/DD bu yüzden boş.",
           "Sonuç duyurusu arz edilen payların tamamının satıldığını açıkça yazıyorsa planlanan yeni payı fiilen ihraç edilmiş saymak; "
           "yazmıyorsa boş bırakmak. Her arzın cümlesini sayfasıyla ayrıca listelerim, karar sizin.",
           "karar",
           {c: ["realised"] for c in ("AKFIS", "ANGEN", "BORLS", "GLRMK", "KCAER", "KRPLS", "KTSKR", "SEGMN")}),
    "K4": ("Tam 12 aylık mali yıl yok",
           "Şirket yeni kurulmuş: t0 belgelerinde yalnız kısa bir ilk dönem (3-9 ay) ya da ara dönem var. Yıllık oranlar (F/K, ROE, büyüme) bu dönemle anlamlı değil.",
           "Boş bırakmak (tanım gereği yok sayılır).",
           "karar",
           {"BINHO": ["ebitda", "net_profit", "net_profit;revenue", "revenue"], "EYGYO": ["ebitda", "net_profit", "revenue"],
            "KZBGY": ["ebitda", "net_profit", "net_profit;revenue", "revenue"], "PRDGS": ["net_profit"],
            "SURGY": ["ebitda", "net_profit", "net_profit;revenue", "revenue"], "PSGYO": ["net_profit", "revenue"]}),
    "K5": ("TMS 29: değerler farklı alım gücü tabanlarında",
           "Aynı yıl için iki denetimli rakam var (ör. 31.12.2023 ve 31.03.2024 alım gücüyle). Oranın paydası ve payı aynı tabanda olmalı.",
           "Fiyat tespit raporunun tabanını esas almak, o tabanda basılmayan kalemi boş bırakmak.",
           "karar",
           {"AHSGY": ["ebitda", "net_profit"], "BETAE": ["ebitda"], "HOROZ": ["ebitda", "revenue"]}),
    "K6": ("Amortisman satırı basılı değil",
           "Eldeki t0 belgelerinde nakit akış tablosunun yalnız özeti var ya da amortisman yalnız izahnamenin FAVÖK tablosunda geçiyor. FAVÖK = esas faaliyet kârı + amortisman hesaplanamıyor.",
           "Fiyat tespit raporu kendi FAVÖK'ünü basıyorsa onu kullanmak (veri setinde zaten böyle yapılan arzlar var); basmıyorsa "
           "izahnamenin FAVÖK tablosundaki amortismanı kabul etmek (KLSER, KOCMT gibi) ya da boş bırakmak: bu son seçim sizin.",
           "karar",
           {"ASGYO": ["ebitda"], "BASGZ": ["ebitda"], "EKDMR": ["ebitda"], "IMASM": ["ebitda"], "KARCL": ["ebitda"], "KLSER": ["ebitda"],
            "KOCMT": ["ebitda"], "MOGAN": ["ebitda"], "PSGYO": ["borrowings;ebitda"]}),
    "K7": ("Tarama okunamıyor (amortisman rakamı)",
           "Amortisman satırı bulundu ama tarama çok bulanık: bir ya da iki hane okunamıyor (MEDTR'de iki okuma tek hanede ayrışıyor).",
           "LXGYO'da yaptığım gibi nakit akış bloğunun toplamıyla haneyi sınamak. Toplam tutarsa değer girilir, tutmazsa boş kalır. Bunu ben yapabilirim.",
           "ben",
           {"ATATR": ["borrowings;ebitda"], "FZLGY": ["ebitda"], "KLRHO": ["ebitda"], "ONRYT": ["ebitda"], "TNZTP": ["ebitda"], "MEDTR": ["ebitda"]}),
    "K8": ("Fon kullanım yeri kodlanamadı",
           "İki bağımsız kodlayıcı aynı yüzdeyi vermedi (2 puandan çok fark) ya da pasaj aralık veriyor (ör. %35-40).",
           "Pasajı üçüncü bir kodlayıcıya okutmak; aralıklar için kural: orta nokta. Bunu ben yapabilirim, aralık kuralı sizin onayınızla.",
           "ben",
           {c: ["proceeds"] for c in ("ASGYO", "CVKMD", "EKDMR", "EKSUN", "FORTE", "HEDEF", "IHAAS", "MAREN", "SDTTR")}),
    "K9": ("Talep çarpanı yayımlanmamış",
           "Sonuç duyurusu talep sütununa dağıtılan tutarı yazıyor; ayrı bir talep ya da çarpan yok. Astra bunu 1,0 kabul etti.",
           "Boş bırakmak: 1,0 talebi değil dağıtımı ölçer.",
           "karar",
           {c: ["demand"] for c in ("BALSU", "BASGZ", "KZBGY")}),
    "K10": ("Kuruluş yılı çelişkili",
            "Belgeler iki farklı kuruluş yılı veriyor (tüzel kişinin tescili ile şirket tarihçesi).",
            "İzahname madde 6.1.3'teki tescil yılını esas almak; sayfasında son bir kez bakarım.",
            "ben",
            {c: ["founded"] for c in ("BALSU", "YIGIT")}),
    "K11": ("Hasılat satırında \"-\" (sıfır)",
            "Hasılat basılı ama \"-\"; kâr marjı ve büyüme sıfıra bölünüyor.",
            "Boş bırakmak (tanım gereği yok).",
            "karar",
            {c: ["revenue"] for c in ("KZGYO", "VRGYO", "ZERGY")}),
    "K12": ("Sınır ya da birim kontrolü",
            "Oran olağan aralığın dışında (ör. F/K 4.918, kâr marjı %15.830) ya da kalemler farklı birimli tablolardan geliyor (ALFAS: FAVÖK milyon TL).",
            "Girdileri sayfasında doğrulamak: doğruysa değeri yayımlamak (aşırı değeri modelde kırpmak analiz planının işi), yanlışsa düzeltmek. Bunu ben yapabilirim.",
            "ben",
            {c: ["?"] for c in ("KLSYN", "ALFAS", "CWENE", "ADGYO", "MHRGY", "VRGYO", "ZGYO")}),
    "K13": ("Tekil tanım soruları",
            "AYDEM: fiyat aralıklı arz, iskonto taban fiyatta %23, tavan fiyatta %10. BASGZ: 2019 için iki farklı denetimli kâr (iki ayrı denetim raporu). EBEBK: tablo yalnız ana ortaklık özkaynağını basıyor.",
            "AYDEM: fiyat aralıklı dört arzla birlikte karar. BASGZ: en son yayımlanan denetimli rakam (PwC 2020 karşılaştırmalı). EBEBK: ana ortaklık özkaynağı (azınlık payı yoksa aynısı).",
            "karar",
            {"AYDEM": ["discount"], "BASGZ": ["net_profit"], "EBEBK": ["equity"]}),
}

GROUPS_TR = [("kimlik", "Kimlik ve tarihler", ["code", "name_bist", "first_day", "t0", "t1", "t_offer_first"]),
             ("etiket", "Etiket (tavan serisi)", ["streak", "streak_class", "streak_class_name", "censored"]),
             ("O", "O: arz koşulları", None), ("C", "C: şirket ve değerleme", None), ("D", "D: talep ve dağıtım", None),
             ("R", "R: piyasa ortamı", None), ("x", "x: ham girdiler", None)]
LABEL_EXTRA = {"code": "Kod", "name_bist": "Şirket", "first_day": "İlk işlem günü", "t0": "t0 (arz belgeleri)", "t1": "t1 (dağıtım sonucu)",
               "t_offer_first": "Talep toplama başlangıcı", "streak": "Tavan serisi (gün)", "streak_class": "Sınıf", "streak_class_name": "Sınıf adı",
               "censored": "Sansürlü"}


def main() -> None:
    d = pd.read_csv(SNAP / "dataset_v4.csv", dtype=str)
    st = pd.read_csv(SNAP / "dataset_v4_status.csv", dtype=str).set_index("code")
    dic = pd.read_csv(SNAP / "dataset_v4_columns.csv")
    gaps = pd.read_csv(SNAP / "gaps_long.csv", dtype=str)
    prob = pd.read_csv(SNAP / "problems.csv", dtype=str)
    sha = hashlib.sha256((SNAP / "dataset_v4.csv").read_bytes()).hexdigest()

    # agents' readings for the notes shown with each empty cell
    fr = []
    for f in sorted(glob.glob(str(GA / "readA_batch*.csv"))) + [str(GA / "readC1.csv"), str(GA / "readP1.csv")]:
        x = pd.read_csv(f, dtype=str)
        fr.append(x)
    A = pd.concat(fr, ignore_index=True)
    MAP = {"borrowings": ["debt_short", "debt_short_ltpart", "debt_long", "cash", "net_debt"], "ebitda": ["ebitda", "depreciation", "operating_profit"],
           "net_profit": ["net_profit", "net_profit_prev"], "revenue": ["revenue", "revenue_prev"], "equity": ["equity", "total_assets"],
           "realised": ["new_shares_realised"], "discount": ["discount"]}

    cat_of = {}
    for k, (_, _, _, _, m) in CATEGORY.items():
        for code, inps in m.items():
            for i in inps:
                cat_of[(code, i)] = k

    gap_cells = {}
    for r in gaps.itertuples():
        kind, tr = CAUSE_TR.get(r.cause, ("diger", r.cause))
        inp = r.inputs_missing if isinstance(r.inputs_missing, str) else "?"
        cat = cat_of.get((r.code, inp)) if kind != "tanimsiz" else None
        notes = []
        if kind != "tanimsiz" and inp != "?":
            items = sum((MAP.get(i, [i]) for i in inp.split(";")), [])
            sub = A[(A.code == r.code) & A["item"].isin(items)]
            for a in sub.itertuples():
                if a.verdict not in ("FOUND", "ZERO_LINE", "CURRENT_RIGHT", "CORRECT_INPUTS"):
                    notes.append(f"{a.item} · {a.verdict}: {str(a.note)[:600]}")
            if not notes:      # e.g. MEDTR: the first reader found a value, the blind second reader gave another digit
                notes = [f"{a.item} · {a.verdict} {a.value if isinstance(a.value, str) else ''}: {str(a.note)[:600]}" for a in sub.itertuples()]
        gap_cells[(r.code, r.column)] = {"k": kind, "c": tr, "i": inp, "docs": r.documents_held if isinstance(r.documents_held, str) else "",
                                         "u": r.unread_pages if isinstance(r.unread_pages, str) else "", "cat": cat, "n": notes[:4]}
    unclassified = sorted({(c, v["i"]) for (c, _), v in gap_cells.items() if v["k"] != "tanimsiz" and not v["cat"]})
    if unclassified:
        print("NOT CLASSIFIED:", unclassified)

    model_cols = list(dic.column)
    lab = dict(zip(dic.column, dic.label_tr))
    cols = []
    for c in d.columns:
        if c in LABEL_EXTRA:
            grp = next(g for g, _, cs in GROUPS_TR if cs and c in cs)
        elif c in model_cols:
            grp = dic.set_index("column").at[c, "block"]
        elif c.startswith("r_"):
            grp = "R"
        else:
            grp = "x"
        row = dic[dic.column == c]
        cols.append({"id": c, "g": grp, "l": LABEL_EXTRA.get(c, lab.get(c, c)), "u": (row.unit.iloc[0] if len(row) else ""),
                     "def": (row.definition.iloc[0] if len(row) else ""), "src": (row.source.iloc[0] if len(row) else "")})
    rows = []
    for r in d.itertuples(index=False):
        rec = r._asdict()
        code = rec["code"]
        v = [None if (x is None or (isinstance(x, float) and pd.isna(x)) or x == "nan") else x for x in rec.values()]
        s = [st.at[code, c] if (c in st.columns and code in st.index and isinstance(st.at[code, c], str)) else "" for c in d.columns]
        g = {c: gap_cells[(code, c)] for c in d.columns if (code, c) in gap_cells}
        p = prob[prob.code == code][["column", "problem"]].values.tolist()
        rows.append({"v": v, "s": s, "g": g, "p": p})

    cov = []
    for c in dic.itertuples():
        cov.append({"id": c.column, "l": c.label_tr, "b": c.block, "u": c.unit, "def": c.definition, "src": c.source, "f": int(c.filled),
                    "A2": int(c.status_A2), "A": int(c.status_A), "Bp": int(c.status_Bplus), "B": int(c.status_B), "M": int(c.status_M), "X": int(c.withheld_X)})
    cats = []
    for k, (title, what, prop, who, m) in CATEGORY.items():
        cells = [(code, col) for (code, col), v in gap_cells.items() if v["cat"] == k]
        cats.append({"k": k, "t": title, "w": what, "p": prop, "who": who, "n": len(cells), "ipos": sorted({c for c, _ in cells}),
                     "cells": sorted(cells)})
    causes = gaps.cause.map(lambda c: CAUSE_TR.get(c, ("diger", c))[1]).value_counts()
    data = {"sha": sha, "snap": SNAP.name, "cols": cols, "rows": rows, "cov": cov, "cats": cats,
            "causes": [[k, int(v)] for k, v in causes.items()], "n_empty": int(len(gaps)),
            "n_tanimsiz": int(sum(v["k"] == "tanimsiz" for v in gap_cells.values()))}
    tpl = (Path(__file__).parent / "veri_seti_v41_sablon.html").read_text(encoding="utf-8")
    html = tpl.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"written {OUT} ({len(html) / 1e6:.2f} MB); empty cells {len(gaps)}; categories {[(c['k'], c['n']) for c in cats]}")


if __name__ == "__main__":
    main()
