"""Which documents belong to which IPO, and which result announcement defines t1.

The universe, the KAP downloads and the link rule (ticker or distinctive name tokens) are those of the frozen
pipeline (src/ipostreak, scripts 01-05); nothing is changed there.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

import pandas as pd

from .common import DATA, RAW_KAP, V4, page_text, read_pages

TS_FORMAT = "%d.%m.%Y %H:%M:%S"


@lru_cache(maxsize=1)
def universe() -> pd.DataFrame:
    p = V4 / "universe_v4.csv"
    if not p.exists():
        raise SystemExit("run dataset_v4/s0_universe.py first (corrected universe missing)")
    u = pd.read_csv(p)
    u["first_day"] = pd.to_datetime(u.first_day)
    return u.sort_values("first_day").reset_index(drop=True)


@lru_cache(maxsize=None)
def index(code: str) -> dict:
    p = V4 / "docs" / f"{code}.json"       # corrected document list (step 0); the frozen index.json is not used
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"code": code, "disclosures": []}


def publish_ts(disc: dict) -> pd.Timestamp:
    return pd.to_datetime(disc.get("publishDate"), format=TS_FORMAT, errors="coerce")


def body_text(code: str, disc: dict) -> str:
    """Text of the disclosure page itself, from the announcement block on (the site navigation is cut off)."""
    p = RAW_KAP / code / f"{disc['kind']}_{disc['index']}.txt"
    if not p.exists():
        return ""
    t = p.read_text(encoding="utf-8")
    i = t.find("Özet Bilgi")
    return re.sub(r"\n\s*\n+", "\n", t[i:] if i >= 0 else t)


T0_KINDS = ("tssd", "ftr", "izahname", "birincil")       # the offer documents whose latest publication is t0 (step 5)
DATED_KINDS = ("izahname", "izahm", "bdr", "ftr")        # read only when published by the day of t0


@lru_cache(maxsize=1)
def _results_t1() -> pd.Series:
    p = V4 / "out" / "results_wide.csv"
    if not p.exists():
        return pd.Series(dtype=object)
    r = pd.read_csv(p, usecols=lambda c: c in ("code", "t1"))
    return r.set_index("code").t1 if "t1" in r.columns else pd.Series(dtype=object)


@lru_cache(maxsize=None)
def t0(code: str) -> pd.Timestamp:
    """t0 as step 5 sets it: the latest publication of an offer document before t1 (the first result announcement; the
    first trading day where there is none). Readers use it to leave out what was published later (1 Dec 2026)."""
    u = universe().set_index("code")
    cap = pd.Timestamp(u.at[code, "first_day"])
    r = _results_t1()
    if code in r.index and isinstance(r.at[code], str) and r.at[code]:
        cap = min(cap, pd.Timestamp(r.at[code]))
    ts = [publish_ts(d) for d in index(code)["disclosures"] if d["kind"] in T0_KINDS]
    ts = [t for t in ts if pd.notna(t) and t < cap]
    return max(ts) if ts else pd.Timestamp(u.at[code, "first_day"]) - pd.Timedelta(days=14)


def known_at_t0(code: str, disc: dict) -> bool:
    """A prospectus part, an audit report or a price report counts only if it was published by the day of t0: the
    "İzahnamede Meydana Gelen Değişiklikler" a week later (ASTOR, ARASE, PASEU ...) or an audit report updated after t0
    (DOFRB) are not known at t0 (the review of 1 Dec 2026). A disclosure without a date is kept."""
    if disc.get("kind") not in DATED_KINDS:
        return True
    ts = publish_ts(disc)
    if pd.isna(ts):
        return True
    # never anything published at or after t1 (the cap of t0): t0 is moved to the latest document of its day (step 5)
    cap = pd.Timestamp.max
    try:
        u = universe().set_index("code")
        if code in u.index:
            cap = pd.Timestamp(u.at[code, "first_day"])
    except SystemExit:                       # no corrected universe yet (before step 0): only the day rule applies
        pass
    r = _results_t1()
    if code in r.index and isinstance(r.at[code], str) and r.at[code]:
        cap = min(cap, pd.Timestamp(r.at[code]))
    return ts.normalize() <= t0(code).normalize() and ts < cap


def file_docs(code: str, disc: dict) -> list[tuple[dict, dict]]:
    """(file entry, cached pages) of every attachment of a disclosure that has a page cache; prospectus parts, audit
    and price reports only if published by the day of t0 (known_at_t0)."""
    out = []
    if not known_at_t0(code, disc):
        return out
    for f in disc.get("files", []):
        d = read_pages(code, f["file"].rsplit(".", 1)[0])
        if d is not None:
            out.append((f, d))
    return out


def valid_results(code: str, name_bist: str) -> list[dict]:
    """Result announcements whose own text names the IPO, oldest first (brokers occasionally attach another
    issuer's file and correct it later). The first one defines t1."""
    from ipostreak.universe import link_score
    ok = []
    for disc in sorted([x for x in index(code)["disclosures"] if x["kind"] == "sonuc"], key=publish_ts):
        body = "\n".join(page_text(p) for _, d in file_docs(code, disc) for p in d["pages"])
        head = body[:4000] if body.strip() else body_text(code, disc)[:20000]
        if link_score(code, name_bist, head) >= 0.5:
            ok.append(disc)
    return ok
