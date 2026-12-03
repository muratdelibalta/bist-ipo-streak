"""For every new code left out of the universe: offering disclosures in the KAP index in the 75 days before its first
trading day (tssd, ftr, birincil, sonuc_form, and izahname whose summary is not a warrant/bond/fund), with a crude
name-token hit, plus the first-day bulletin facts. Reads local files only."""
import re
import sys
import unicodedata

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
a = pd.read_csv("data/interim/universe_auto.csv", parse_dates=["first_day"])
u = pd.read_csv("data/processed/universe.csv")
idx = pd.read_csv("data/interim/kap_index.csv", parse_dates=["publish_ts"], on_bad_lines="skip", engine="python")
idx = idx[idx.subject_key.isin(["tssd", "ftr", "birincil", "sonuc_form", "izahname"])]
NOT = re.compile(r"varant|borçlanma|borclanma|tahvil|bono|fon|sukuk|kira sertifika|yapılandırılmış|ihraç belgesi|sermaye piyasası aracı not", re.I)
fd = pd.read_csv("data/interim/bist_first_days.csv")


def fold(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s)


STOP = {"HOLDING", "YATIRIM", "ENERJI", "GIDA", "BANK", "TEKNOLOJI", "TEK", "HOL", "FINANSAL", "YAT", "METAL", "KIMYA",
        "TURK", "TURKEY", "VE", "AS", "SANAYI", "TICARET", "GRUP", "GROUP", "ISLETMELERI", "MADENCILIK", "YENILENEBILIR",
        "BILISIM", "KAGIT", "AMBALAJ", "MOBILYA", "CELIK", "BORU", "GIRISIM", "HAYAT", "EMEKLILIK", "KIRALAMA", "MEDYA", "DOGAL"}
x = a[~a.code.isin(u.code)].sort_values("first_day")
for r in x.itertuples():
    toks = [t for t in fold(r.name_bist).split() if len(t) >= 3 and t not in STOP]
    w = idx[(idx.publish_ts >= r.first_day - pd.Timedelta(days=75)) & (idx.publish_ts < r.first_day)]
    w = w[~w.summary.fillna("").str.contains(NOT)]
    hit = w[w.apply(lambda q: r.code in str(q.stockCodes) or any(t in fold(f"{q.kapTitle} {q.summary}") for t in toks), axis=1)]
    b = fd[fd.code == r.code].iloc[0] if (fd.code == r.code).any() else None
    print(f"\n{r.code:6s} {r.name_bist:32s} {r.first_day:%Y-%m-%d} market {r.market}  tokens {toks}")
    if b is not None:
        print("   bulletin:", {k: b[k] for k in fd.columns if k not in ("code",)})
    for q in hit.itertuples():
        print(f"   {q.subject_key:10s} {q.disclosureIndex} {q.publish_ts:%Y-%m-%d} | {str(q.kapTitle)[:40]} | {str(q.summary)[:110]}")
    if hit.empty:
        print("   no offering disclosure with a name token in the 75 days")
