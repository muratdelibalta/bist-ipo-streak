"""Borsa Istanbul daily bulletins.

Two public files per trading day (no login required):

* ``thb`` — equity market trading bulletin:
  https://www.borsaistanbul.com/data/thb/YYYY/MM/thbYYYYMMDD1.zip
  (previous close, open, low, high, close, best bid/ask at close, VWAP, volume, gross settlement,
  temporary halt flag, ...). The first trading day of a newly listed share has an EMPTY previous close.
* ``thm`` — price-limit bulletin:
  https://www.borsaistanbul.com/data/thm/YYYY/MM/thmYYYYMMDD1.zip
  (lower/upper limit price, reference price, tick-size table, gross settlement, short-selling flag).

Each zip holds one semicolon-separated CSV encoded in cp1254 (Turkish). Column names contain double
spaces ("ISLEM  KODU"); we normalise whitespace.
"""

from __future__ import annotations

import io
import logging
import re
import time
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from .paths import RAW_BIST

LOG = logging.getLogger(__name__)
BASE = "https://www.borsaistanbul.com/data/{kind}/{y:04d}/{m:02d}/{kind}{y:04d}{m:02d}{d:02d}1.zip"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/130.0 Safari/537.36 (academic research; Hacettepe University AIE683)"}
KINDS = ("thb", "thm")


def bulletin_url(kind: str, day: date) -> str:
    return BASE.format(kind=kind, y=day.year, m=day.month, d=day.day)


def zip_path(kind: str, day: date, root: Path = RAW_BIST) -> Path:
    return root / kind / f"{kind}{day:%Y%m%d}1.zip"


def missing_marker(kind: str, day: date, root: Path = RAW_BIST) -> Path:
    return root / kind / f"{kind}{day:%Y%m%d}1.missing"


@dataclass
class DownloadStats:
    downloaded: int = 0
    cached: int = 0
    missing: int = 0
    failed: int = 0


def download_day(kind: str, day: date, session: requests.Session | None = None, root: Path = RAW_BIST,
                 retries: int = 4, timeout: int = 90) -> str:
    """Download one bulletin zip. Returns 'downloaded', 'cached', 'missing' (HTTP 404: holiday) or 'failed'."""
    session = session or requests.Session()
    target = zip_path(kind, day, root)
    marker = missing_marker(kind, day, root)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return "cached"
    if marker.exists():
        return "missing"
    url = bulletin_url(kind, day)
    for attempt in range(retries):
        try:
            r = session.get(url, headers=UA, timeout=timeout)
        except requests.RequestException as exc:  # network hiccup: back off and retry
            LOG.warning("%s %s attempt %d failed: %s", kind, day, attempt + 1, exc)
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 404:
            marker.write_text(f"404 {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
            return "missing"
        if r.ok and r.content[:2] == b"PK":
            tmp = target.with_suffix(".part")
            tmp.write_bytes(r.content)
            tmp.replace(target)
            return "downloaded"
        LOG.warning("%s %s attempt %d: HTTP %s (%d bytes)", kind, day, attempt + 1, r.status_code, len(r.content))
        time.sleep(3 * (attempt + 1))
    return "failed"


def business_days(start: date, end: date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def download_range(start: date, end: date, kinds=KINDS, root: Path = RAW_BIST, pause: float = 0.8,
                   progress=None) -> DownloadStats:
    """Download all bulletins between two dates (inclusive). Resumable: existing files are skipped."""
    stats = DownloadStats()
    session = requests.Session()
    days = list(business_days(start, end))
    iterator = progress(days) if progress else days
    for day in iterator:
        for kind in kinds:
            status = download_day(kind, day, session, root)
            setattr(stats, status, getattr(stats, status) + 1)
            if status == "downloaded":
                time.sleep(pause)
    return stats


# ----------------------------------------------------------------------------- parsing

def _norm_col(c: str) -> str:
    # a few files (e.g. 2025-05-05..08) carry a UTF-8 byte-order mark that cp1254 decodes as 'ï»¿'
    c = c.replace("﻿", "").replace("ï»¿", "")
    return re.sub(r"\s+", " ", c.strip())


def read_bulletin(path: Path) -> pd.DataFrame:
    """Read one bulletin zip into a DataFrame of strings (no type conversion)."""
    with zipfile.ZipFile(path) as z:
        name = z.namelist()[0]
        raw = z.read(name)
    df = pd.read_csv(io.BytesIO(raw), sep=";", encoding="cp1254", dtype=str, keep_default_na=False)
    df.columns = [_norm_col(c) for c in df.columns]
    return df


THB_KEEP = {
    "TARIH": "date", "ISLEM KODU": "code", "BULTEN ADI": "name", "PAZAR": "market", "ISLEM YONTEMI": "method",
    "BRUT TAKAS": "gross_settlement", "GECICI DURDURMA": "halt", "ONCEKI KAPANIS FIYATI": "prev_close",
    "ACILIS FIYATI": "open", "EN DUSUK FIYAT": "low", "EN YUKSEK FIYAT": "high", "KAPANIS FIYATI": "close",
    "DEGISIM (%)": "change_pct", "BEKLEYEN EN IYI ALIS": "best_bid", "BEKLEYEN EN IYI SATIS": "best_ask",
    "A.O.F": "vwap", "TOPLAM ISLEM HACMI": "volume_tl", "TOPLAM ISLEM ADEDI": "volume_shares",
    "TOPLAM SOZLESME SAYISI": "n_trades", "REFERANS FIYAT": "reference_price_thb",
}
THM_KEEP = {
    "TARIH": "date", "ISLEM KODU": "code", "PAZAR (MARKET SEGMENT)": "market", "ALT LIMIT FIYATI": "lower_limit",
    "UST LIMIT FIYATI": "upper_limit", "REFERANS FIYATI": "reference_price", "ISLEM YONTEMI": "method",
    "BRUT TAKAS": "gross_settlement_thm", "FIYAT ADIMI": "tick_table", "ACIGA SATIS": "short_selling",
}
NUMERIC = ["prev_close", "open", "low", "high", "close", "change_pct", "best_bid", "best_ask", "vwap", "volume_tl",
           "volume_shares", "n_trades", "reference_price_thb", "lower_limit", "upper_limit", "reference_price"]


def _to_num(s: pd.Series) -> pd.Series:
    s = s.str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(s.where(s != "", None), errors="coerce")


def equity_rows(df: pd.DataFrame, keep: dict[str, str]) -> pd.DataFrame:
    """Keep ordinary equity rows (code ends with '.E') and rename/convert the selected columns."""
    code_col = "ISLEM KODU"
    out = df[df[code_col].str.endswith(".E")].copy()
    cols = [c for c in keep if c in out.columns]
    out = out[cols].rename(columns=keep)
    for c in out.columns:
        if c in NUMERIC:
            out[c] = _to_num(out[c])
    out["code"] = out["code"].str.replace(".E", "", regex=False).str.strip()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    return out


def build_equity_panel(root: Path = RAW_BIST, kinds=KINDS) -> pd.DataFrame:
    """Merge all downloaded thb and thm bulletins into one equity panel (one row per share and day)."""
    frames = {k: [] for k in kinds}
    for kind in kinds:
        keep = THB_KEEP if kind == "thb" else THM_KEEP
        for p in sorted((root / kind).glob(f"{kind}*1.zip")):
            try:
                frames[kind].append(equity_rows(read_bulletin(p), keep))
            except Exception as exc:  # corrupt file: report and continue
                LOG.error("cannot read %s: %s", p, exc)
    panel = pd.concat(frames["thb"], ignore_index=True) if frames.get("thb") else pd.DataFrame()
    if frames.get("thm"):
        thm = pd.concat(frames["thm"], ignore_index=True)
        thm = thm.drop(columns=["market", "method"], errors="ignore")
        panel = panel.merge(thm, on=["date", "code"], how="left")
    return panel.sort_values(["code", "date"]).reset_index(drop=True)
