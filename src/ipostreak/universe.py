"""IPO universe: every share that started trading on Borsa Istanbul in the sample period.

Construction (fully from public data):
1. Candidates = shares whose first bulletin row has an empty previous close (``bist_first_days.csv``) and
   whose code never appeared before in the panel.
2. Each candidate is matched to the KAP sale announcement(s) ("Tasarruf Sahiplerine Satış Duyurusu")
   published in the 75 days before the first trading day. Matching uses the distinctive tokens of the
   company name (bulletin name vs. KAP publisher title / summary); the ticker is used when the issuer
   published the announcement itself. Sales through the exchange's primary market ("Borsa'da Satış") are
   announced by Borsa Istanbul instead and matched through the ``birincil`` disclosures.
3. Candidates without any matching offering document are listed for manual review (code changes,
   spin-offs and re-listings are not IPOs); decisions are recorded in ``data/manual/universe_overrides.csv``.
"""

from __future__ import annotations

import re
from datetime import timedelta

import pandas as pd

from .kap import name_tokens, normalize_name

LOOKBACK_DAYS = 75


def match_score(bist_name: str, text: str, code: str | None = None) -> float:
    """Share of the distinctive tokens of the bulletin name found in ``text`` (0..1). The ticker written in the
    text (e.g. 'DOFRB Tasarruf Sahiplerine Satış Duyurusu') counts as a full match, and so does the brand
    token (the first distinctive word, 5+ letters) because bulletin names abbreviate the rest."""
    norm = normalize_name(text)
    if code and re.search(rf"\b{re.escape(code.upper())}\b", norm):
        return 1.0
    toks = name_tokens(bist_name)
    if not toks:
        return 0.0
    hits = 0
    for t in toks:
        if re.search(rf"\b{re.escape(t)}\b", norm):
            hits += 1
        elif len(t) >= 6 and t[:5] in norm:  # bulletin names are often truncated ("TASIMACILIGI" vs "TASIMACILIK")
            hits += 0.5
    score = hits / len(toks)
    brand = toks[0]
    if len(brand) >= 5 and re.search(rf"\b{re.escape(brand)}\b", norm) and brand not in GENERIC_BRANDS:
        score = max(score, 0.75)
    return score


GENERIC_BRANDS = {"TURKIYE", "ANADOLU", "ISTANBUL", "MARMARA", "AKDENIZ", "GLOBAL", "ULUSAL", "BIRLESIK", "YESIL",
                  "GAYRIMENKUL", "GIRISIM", "SERMAYESI", "ORTAKLIGI", "FINANSAL", "DOGAL", "METAL", "ALTIN"}


def candidate_disclosures(first_day: pd.Timestamp, kap_index: pd.DataFrame, subject: str,
                          lookback: int = LOOKBACK_DAYS, lookahead: int = 1) -> pd.DataFrame:
    lo, hi = first_day - timedelta(days=lookback), first_day + timedelta(days=lookahead)
    d = kap_index[(kap_index.subject_key == subject) & (kap_index.publish_ts >= lo) & (kap_index.publish_ts <= hi)]
    return d


def best_match(code: str, bist_name: str, disclosures: pd.DataFrame) -> tuple[pd.Series | None, float]:
    """Best-matching disclosure for a share, by ticker first, then by name-token score."""
    if disclosures.empty:
        return None, 0.0
    codes = disclosures.stockCodes.fillna("").str.upper()
    direct = disclosures[codes.str.split(r",\s*").apply(lambda xs: code in xs)]
    if len(direct):
        return direct.sort_values("publish_ts").iloc[0], 1.0
    scores = disclosures.apply(lambda r: max(match_score(bist_name, str(r.kapTitle), code),
                                             match_score(bist_name, str(r.summary), code)), axis=1)
    i = scores.idxmax()
    return disclosures.loc[i], float(scores.loc[i])


def build_universe(first_days: pd.DataFrame, kap_index: pd.DataFrame, min_score: float = 0.5) -> pd.DataFrame:
    rows = []
    for _, c in first_days.iterrows():
        first_day = pd.Timestamp(c.date)
        rec = {"code": c.code, "name_bist": c["name"], "first_day": first_day.date().isoformat(),
               "ipo_price": c.get("reference_price"), "day1_close": c.get("close"), "day1_upper_limit": c.get("upper_limit"),
               "market": c.get("market"), "is_new_code": bool(c.get("is_new_code", True))}
        for subj in ("tssd", "ftr", "izahname", "birincil"):
            cand = candidate_disclosures(first_day, kap_index, subj, lookahead=(3 if subj == "birincil" else 1))
            hit, score = best_match(c.code, c["name"], cand)
            rec[f"{subj}_index"] = int(hit.disclosureIndex) if hit is not None and score >= min_score else None
            rec[f"{subj}_score"] = round(score, 2)
            rec[f"{subj}_publish"] = hit.publish_ts.isoformat() if hit is not None and score >= min_score else None
            if subj == "tssd" and hit is not None and score >= min_score:
                rec["name_kap"] = hit.kapTitle if score == 1.0 else hit.summary
        rec["has_offering_doc"] = any(rec[f"{s}_index"] is not None for s in ("tssd", "ftr", "izahname", "birincil"))
        rows.append(rec)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- disclosure <-> IPO link (result announcements)

def link_score(code: str, name_bist: str, text: str, stock_codes: str = "") -> float:
    """Strength of the link between a document and an IPO. 1.0 if the ticker is listed in ``stock_codes`` or written
    in the text. Otherwise the bulletin name is reduced to its distinctive words (legal-form and sector words
    removed); the first of them (the brand) must appear in the text and the score is the share of distinctive words
    found. If no distinctive word is left (e.g. 'Z GMYO'), the whole normalised name must appear as a phrase."""
    from .kap import STOPWORDS, normalize_name

    generic = set(STOPWORDS) | LINK_GENERIC

    def has(word: str, txt: str) -> bool:
        return re.search("(?<![A-Z0-9])" + re.escape(word) + "(?![A-Z0-9])", txt) is not None

    codes = [c.strip() for c in (stock_codes or "").upper().split(",")]
    norm = normalize_name(text)
    if code in codes or has(code, norm):
        return 1.0
    words = normalize_name(name_bist).split()
    toks = [w for w in words if w not in generic and len(w) >= 2]
    if not toks:
        return 1.0 if has(" ".join(words), norm) else 0.0

    def hit(t: str) -> float:
        return 1.0 if has(t, norm) else (0.5 if len(t) >= 6 and t[:5] in norm else 0.0)
    if hit(toks[0]) < 0.5:
        return 0.0
    return sum(hit(t) for t in toks) / len(toks)


LINK_GENERIC = {
    "GAYRIMENKUL", "ORTAKLIGI", "GIRISIM", "SERMAYESI", "MARKET", "ILETISIM", "MADENCILIK", "ENERJISI", "TURIZM",
    "SAGLIK", "KIMYA", "ELEKTRIK", "METAL", "CELIK", "TARIM", "LOJISTIK", "TASIMACILIK", "OTOMOTIV", "MAKINA", "MAKINE",
    "ULASIM", "MEDYA", "BILISIM", "YAZILIM", "ILAC", "KAGIT", "AMBALAJ", "BETON", "CIMENTO", "DOGALGAZ", "PLASTIK",
    "SEYAHAT", "FINANSAL", "FINANS", "SIGORTA", "BANK", "BANKASI", "MOBILYA", "TEMIZLIK", "SISTEMLERI", "URUNLERI",
    "MUHENDISLIK", "DANISMANLIK", "ORGANIZASYON", "EGITIM", "OZEL", "SANAYII", "ANONIM", "YENILENEBILIR", "TEKNIK"}
