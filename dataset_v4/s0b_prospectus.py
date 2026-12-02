"""Step 0b - inventory of each IPO's prospectus on KAP (added 30 Nov 2026).

The frozen pipeline linked one prospectus disclosure per IPO, but on KAP a prospectus is published as 5-20
disclosures: the main text in parts ("1. Kısım (1-50 Sayfa)", "2. Kısım" ...), the summary, the issuer document and
annexes, among them the audited financial statements ("Ek 3 - Finansal Tablolar ve Bağımsız Denetim Raporları").
This step lists them from the frozen KAP index (data/interim/kap_index.csv; no network) and classifies each one.

A disclosure belongs to the IPO when it is a prospectus (subject "İzahname ..."), was published in the 60 days before
the first trading day (until 10:00 of that day), and either has the issuer's KAP title (the title of the linked
prospectus when its summary names the IPO) or names the IPO in its summary (brokers publish under their own title).

Classes, from the summary (and the subject): fin = financial statements / audit reports; main = the prospectus text,
its parts, the summary, the issuer document or the securities note; other = every other annex (articles, legal and
valuation reports, price report, statements of responsibility ...); unknown = summary says nothing ("... izahnamesinin
ekleri hk."): the attachment names must be read from the disclosure page.

Output: data/v4/prospectus_inventory.csv.  Run: uv run python dataset_v4/s0b_prospectus.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import DATA, RAW_KAP, V4  # noqa: E402
from ipostreak.kap import normalize_name  # noqa: E402

# "Özel Bağımsız Denetçi Raporları" (MARBL Ek-3, 2 Dec 2026)
FIN = re.compile(r"FINANSAL TABLO|BAGIMSIZ DENETIM RAPOR|DENETIM RAPORU|DENETCI RAPOR|MALI TABLO|FINANSAL RAPOR")
NOT_FIN = re.compile(r"SORUMLULUK BEYAN")
OTHER = re.compile(r"ESAS SOZLESME|HUKUK|DEGERLEME|FIYAT TESPIT|SORUMLULUK BEYAN|IC YONERGE|TTSG|YETKILI ORGAN|FON KULLANIM|"
                   r"GENEL KURUL|TICARET SICIL|KARAR|SOZLESME|TAAHHUT|BEYAN|RAPOR|GUVENCE")
MAIN = re.compile(r"KISIM|BOLUM|SAYFA|\bSF\b|\d+\s+\d+\s*$|IZAHNAME\s*$|IZAHNAMESI\s*$|IZAHNAME DUZELTME|OZET|IHRACCI BILGI|ARACI NOTU|"
                  r"HALKA ARZINA ILISKIN IZAHNAME\s*$|ONAYLANAN IZAHNAME\s*$|ONAYLANAN IZAHNAMESI\s*$|ONAYLANAN IZAHNAMES\s*$")
DEBT_DOC = re.compile(r"KIRA SERTIFIKA|BORCLANMA ARAC|FINANSMAN BONO|TAHVIL|VARLIGA DAYALI|SUKUK|BANKA BONO")
GENERIC = re.compile(r"IZAHNAMESININ EKLERI|IZAHNAME EKLERI|EKLERI HK|EKLERIN|IZAHNAME VE EKLERI")


def classify(summary: str, subject: str) -> str:
    s = normalize_name(summary)
    if FIN.search(s) and not NOT_FIN.search(s):
        return "fin"
    # an annex set that holds the statements AND the auditor's declaration ("Ek-3 ... finansal tablolar ve ... denetçi
    # raporu ve Ek-4: Bağımsız Denetçi Sorumluluk Beyanı", KLKIM), or the fund-use report ("Ek-9: Fon Kullanım Yeri
    # Raporu"): the page is opened and each attachment is judged by its own name (2 Dec 2026)
    if FIN.search(s) or re.search(r"FON KULLANIM|GELIR\w*\s*KULLANIM\s*YER", s):
        return "unknown"
    if re.search(r"Özet|İhraççı Bİlgi|Aracı Notu", subject or ""):
        return "main"
    if re.search(r"\bEK\s*\d|\bEK\s*[-–]|\bEKI\b|\bEK\b", s) and not GENERIC.search(s):
        return "other" if not MAIN.search(s) or OTHER.search(s) else "main"
    if GENERIC.search(s):
        return "unknown"
    if OTHER.search(s) and not MAIN.search(s):
        return "other"
    return "main"


def main() -> None:
    k = pd.read_csv(DATA / "interim" / "kap_index.csv").drop_duplicates("disclosureIndex")
    k["dt"] = pd.to_datetime(k.publishDate, format="%d.%m.%Y %H:%M:%S", errors="coerce")
    iz = k[k.subject_key == "izahname"].copy()
    # prospectus disclosures that step 0f found on KAP outside the frozen index (1 Dec 2026); they name the IPO
    sp = V4 / "kap_search_prospectus.csv"
    found: dict[str, set[int]] = {}
    if sp.exists():
        f = pd.read_csv(sp)
        if len(f):
            f = f.rename(columns={"index": "disclosureIndex"})
            f["dt"] = pd.to_datetime(f.publishDate, format="%d.%m.%Y %H:%M:%S", errors="coerce")
            for r in f.itertuples():
                found.setdefault(r.code, set()).add(int(r.disclosureIndex))
            iz = pd.concat([iz, f.drop(columns=["code"])]).drop_duplicates("disclosureIndex")
    iz["summ_n"] = iz.summary.fillna("").map(normalize_name)
    rows = []
    for _, u in docs.universe().iterrows():
        toks = normalize_name(u.name_bist).split()
        phrase, brand = " ".join(toks[:2]), toks[0]

        def names(s: str) -> bool:
            return bool(re.search(rf"\b{u.code}\b", s) or re.search(rf"\b{re.escape(phrase)}\b", s)
                        # the brand as a whole word: "TURK" is not "TURKIYE IS BANKASI" (TRILC), "VAKIF" not "VAKIFLAR
                        # BANKASI" (VAKFA), "DOGU" not "DOGUSAN" (ARASE) - 1 Dec 2026, found by the proceeds coders
                        or (len(brand) >= 4 and re.search(rf"\b{re.escape(brand)}\b", s)))

        linked = [d for d in docs.index(u.code)["disclosures"] if d["kind"] == "izahname"]
        issuer = {d.get("kapTitle") for d in linked if d.get("kapTitle") and names(normalize_name(d.get("kapTitle") or ""))}
        # the issuer's full title as the linked prospectus' summary opens with it, when it shares two words with the BIST
        # name: "ATP TICARI BILGISAYAR ..." for "ATP BILGISAYAR" (ATATP), "ERSAN ALISVERIS HIZMETLERI ..." for "KIM
        # MARKET-ERSAN ALISVERIS" (KIMMR). Both prospectuses were published by the broker and never matched the short
        # name; found on 1 Dec 2026 when the IPOs "without a prospectus" were checked against the KAP index one by one
        bist_words = set(re.split(r"[^A-Z0-9]+", normalize_name(u.name_bist)))
        titles = set()
        for d in linked:
            w = re.split(r"[^A-Z0-9]+", normalize_name(d.get("summary") or ""))
            w = [x for x in w if x][:3]
            if len(w) == 3 and len(set(w) & bist_words) >= 2:
                titles.add(" ".join(w))

        def names_title(s: str) -> bool:
            flat = " ".join(x for x in re.split(r"[^A-Z0-9]+", s) if x)
            return any(re.search(rf"\b{re.escape(t)}\b", flat) for t in titles)
        first = pd.Timestamp(u.first_day)
        win = iz[(iz.dt < first + pd.Timedelta(hours=10)) & (iz.dt > first - pd.Timedelta(days=60))]
        cand = win[win.kapTitle.isin(issuer) | win.summ_n.map(names) | win.kapTitle.fillna("").map(lambda t: names(normalize_name(t)))
                   | win.disclosureIndex.isin(found.get(u.code, set())) | win.summ_n.map(names_title)]
        have = {int(d["index"]) for d in linked}
        for _, r in cand.iterrows():
            i = int(r.disclosureIndex)
            # the prospectus of a debt instrument is never the IPO's (VAKFA: "Yurt İçi Kira Sertifikası Halka Arzına
            # İlişkin İzahname" of another Vakıf company; TRILC: banks' bills, 1 Dec 2026)
            if DEBT_DOC.search(normalize_name(f"{r.summary} {r.subject}")):
                continue
            rows.append({"code": u.code, "first_day": first.date(), "index": i, "publishDate": r.publishDate, "kapTitle": r.kapTitle,
                         "subject": r.subject, "summary": r.summary, "attachments": int(r.attachmentCount) if pd.notna(r.attachmentCount) else None,
                         "class": classify(str(r.summary or ""), str(r.subject or "")), "linked": i in have,
                         "downloaded": (RAW_KAP / u.code / f"izahname_{i}.html").exists()})
    # ---- second pass (2 Dec 2026): the prospectus and its annexes as the lead broker posts them, under summaries that do
    # not name the issuer ("İzahname 1.Bölüm", "SPK tarafından onaylanan izahname-3", "Ek 4 Denetim Raporu ..."). The 13
    # IPOs "without a prospectus on KAP" all had one (found by the source audit of 1 Dec 2026): a prospectus disclosure
    # belongs to the IPO when the publisher of its sale announcement posted it between 120 minutes before and 30 minutes
    # after that announcement, it is not claimed by name already, it names no other IPO of the data set, and it falls
    # in the window of this IPO only.
    uni = docs.universe()
    name_pat = {}
    for _, u in uni.iterrows():
        t = normalize_name(u.name_bist).split()
        name_pat[u.code] = re.compile(rf"\b{u.code}\b|\b{re.escape(' '.join(t[:2]))}\b")
    claimed = {r["index"] for r in rows}
    windows: dict[int, set[str]] = {}
    for _, u in uni.iterrows():
        for d in docs.index(u.code)["disclosures"]:
            # the sale announcement, and the price report too: VBTYZ's prospectus came with its price report, three days
            # before the sale announcement
            if d["kind"] not in ("tssd", "ftr") or not d.get("kapTitle") or d.get("from_prospectus"):
                continue
            ts = docs.publish_ts(d)
            if pd.isna(ts):
                continue
            w = iz[(iz.kapTitle == d["kapTitle"]) & (iz.dt >= ts - pd.Timedelta(minutes=120)) & (iz.dt <= ts + pd.Timedelta(minutes=30))]
            for i in w.disclosureIndex:
                windows.setdefault(int(i), set()).add(u.code)
    by_index = iz.set_index("disclosureIndex")
    first_day = uni.set_index("code").first_day
    n_window = 0
    for i, codes in sorted(windows.items()):
        if i in claimed or len(codes) != 1:
            continue
        code = next(iter(codes))
        r = by_index.loc[i]
        text = normalize_name(f"{r.summary} {r.subject}")
        if DEBT_DOC.search(text) or any(p.search(text) for c, p in name_pat.items() if c != code):
            continue
        rows.append({"code": code, "first_day": pd.Timestamp(first_day[code]).date(), "index": i, "publishDate": r.publishDate, "kapTitle": r.kapTitle,
                     "subject": r.subject, "summary": r.summary, "attachments": int(r.attachmentCount) if pd.notna(r.attachmentCount) else None,
                     "class": classify(str(r.summary or ""), str(r.subject or "")), "linked": False,
                     "downloaded": (RAW_KAP / code / f"izahname_{i}.html").exists(), "by": "broker window"})
        n_window += 1
    inv = pd.DataFrame(rows)
    inv.to_csv(V4 / "prospectus_inventory.csv", index=False)
    print("found by the broker's window around the sale announcement:", n_window)
    sys.stdout.reconfigure(encoding="utf-8")
    print("IPOs with a prospectus disclosure:", inv.code.nunique(), "of", len(docs.universe()))
    print("disclosures:", len(inv), "| per IPO median", int(inv.groupby("code").size().median()), "max", int(inv.groupby("code").size().max()))
    print(inv["class"].value_counts().to_string())
    per = inv.groupby("code")["class"].agg(lambda s: set(s))
    print("IPOs with a 'fin' disclosure:", int(per.map(lambda s: "fin" in s).sum()), "| with only unknown/main:", int(per.map(lambda s: "fin" not in s).sum()))
    print("already downloaded:", int(inv.downloaded.sum()))


if __name__ == "__main__":
    main()
