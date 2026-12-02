"""Public Disclosure Platform (KAP, https://www.kap.org.tr) client.

KAP exposes the same JSON endpoint its web front-end uses for "Detaylı Sorgulama" (advanced disclosure
search). We use three public calls, with polite pauses between requests:

* ``POST /tr/api/disclosure/members/byCriteria`` with ``{"fromDate", "toDate", "memberType", "subjectList"}``
  returns disclosure headers (index, publish timestamp, publisher, stock codes, summary, subject).
  IPO documents are often published by the lead broker on behalf of the issuer, so the issuer must be
  matched through the ``summary`` text, not only through ``kapTitle``/``stockCodes``.
* ``GET /tr/Bildirim/{index}`` returns the disclosure page (HTML); attachment ids appear as
  ``api/file/download/<32 hex>`` links next to their file names.
* ``GET /tr/api/file/download/{id}`` returns the attachment bytes (usually PDF).

Subject ids (``subjectList`` values) were taken from the KAP front-end:
"""

from __future__ import annotations

import html as htmllib
import json
import logging
import re
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import requests

LOG = logging.getLogger(__name__)
API_QUERY = "https://www.kap.org.tr/tr/api/disclosure/members/byCriteria"
PAGE = "https://www.kap.org.tr/tr/Bildirim/{index}"
FILE = "https://www.kap.org.tr/tr/api/file/download/{fid}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0 Safari/537.36 (academic research; Hacettepe University AIE683)",
    "Accept": "application/json, text/html",
    "Referer": "https://www.kap.org.tr/tr/bildirim-sorgu",
}

SUBJECTS = {
    # key: (subject oid, human name)
    "tssd": ("8aca490d5075d4800150760138b7005d", "Tasarruf Sahiplerine Satış Duyurusu (sale announcement)"),
    "ftr": ("8aca490d4f2b6b39014f2c32b50a04bf", "Fiyat Tespit Raporu (price determination report)"),
    "izahname": ("4028328d5988e2630159d9b261b72ffe", "İzahname (SPK onaylı) (prospectus)"),
    "katilim": ("4028328d81fdc61d01826e8d0acd1723", "Katılım Finansı İlkeleri Bilgi Formu"),
    "birincil": ("8aca490d4ff02191014ff0375bd800b1", "Payların Borsa Birincil Piyasada Halka Arzı (Borsa Istanbul)"),
    "sonuc_form": ("4028328d9c4c12ca019c6bf0a40c0518", "Halka Arz Sonuçları (structured form, recent years)"),
    "oda": ("srp2205201501", "Özel Durum Açıklaması (Genel)"),
}
PAUSE = 4.0  # seconds between KAP requests (KAP answers HTTP 429 when polled faster than ~1 request / 3 s)


class KapClient:
    def __init__(self, pause: float = PAUSE, timeout: int = 90, retries: int = 6):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.pause = pause
        self.timeout = timeout
        self.retries = retries
        self._last = 0.0

    # ------------------------------------------------------------------ low level
    def _wait(self) -> None:
        delta = time.time() - self._last
        if delta < self.pause:
            time.sleep(self.pause - delta)
        self._last = time.time()

    def _request(self, method: str, url: str, **kw) -> requests.Response:
        for attempt in range(self.retries):
            self._wait()
            try:
                r = self.s.request(method, url, timeout=self.timeout, **kw)
            except requests.RequestException as exc:
                LOG.warning("%s %s attempt %d failed: %s", method, url, attempt + 1, exc)
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                wait = 90 * (attempt + 1) if r.status_code == 429 else 15 * (attempt + 1)
                LOG.warning("%s %s -> HTTP %s, backing off %ds", method, url, r.status_code, wait)
                time.sleep(wait)
                continue
            return r
        raise RuntimeError(f"KAP request failed after {self.retries} attempts: {url}")

    # ------------------------------------------------------------------ queries
    def query(self, start: date, end: date, subjects: list[str] | None = None, member_type: str = "IGS") -> list[dict]:
        """Disclosure headers published between two dates (inclusive) for the given subject keys."""
        body = {"fromDate": start.isoformat(), "toDate": end.isoformat(), "memberType": member_type}
        if subjects:
            body["subjectList"] = [SUBJECTS[k][0] for k in subjects]
        r = self._request("POST", API_QUERY, data=json.dumps(body),
                          headers={"Content-Type": "application/json"})
        if not r.ok:
            raise RuntimeError(f"byCriteria HTTP {r.status_code}: {r.text[:200]}")
        out = r.json()
        for x in out:
            x["_subject_keys"] = subjects or []
        return out

    def query_chunked(self, start: date, end: date, subjects: list[str] | None, days: int = 31,
                      member_type: str = "IGS") -> list[dict]:
        """Query a long period in chunks (the endpoint is not paginated; keep responses small)."""
        out, seen = [], set()
        d = start
        while d <= end:
            e = min(d + timedelta(days=days - 1), end)
            for x in self.query(d, e, subjects, member_type):
                if x["disclosureIndex"] not in seen:
                    seen.add(x["disclosureIndex"])
                    out.append(x)
            d = e + timedelta(days=1)
        return out

    def page(self, index: int) -> str:
        r = self._request("GET", PAGE.format(index=index))
        if not r.ok:
            raise RuntimeError(f"disclosure page {index}: HTTP {r.status_code}")
        return r.text

    def download(self, fid: str, dest: Path) -> int:
        r = self._request("GET", FILE.format(fid=fid))
        if not r.ok:
            raise RuntimeError(f"attachment {fid}: HTTP {r.status_code}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(unwrap_attachment(r.content))
        return dest.stat().st_size


def unwrap_attachment(blob: bytes) -> bytes:
    """KAP serves attachments wrapped in a Java serialization header (AC ED 00 05 ... ) before the real file.
    Strip it so that standard PDF readers (Windows PDF engine, pypdf) accept the file."""
    if blob[:4] == b"\xac\xed\x00\x05":
        for magic in (b"%PDF", b"PK\x03\x04", b"\xd0\xcf\x11\xe0"):
            i = blob.find(magic, 0, 256)
            if i > 0:
                return blob[i:]
    return blob


# ---------------------------------------------------------------------- page parsing

ATTACH_RE = re.compile(r'api/file/download/([0-9a-f]{32})')


def attachments(page_html: str) -> list[dict]:
    """Attachment ids and (when visible) file names from a disclosure page, in page order, de-duplicated."""
    out, seen = [], set()
    for m in ATTACH_RE.finditer(page_html):
        fid = m.group(1)
        if fid in seen:
            continue
        seen.add(fid)
        window = page_html[m.end(): m.end() + 600]
        name = re.search(r'>([^<>]{3,120}\.(?:pdf|PDF|xlsx|docx|zip))', window)
        out.append({"id": fid, "name": htmllib.unescape(name.group(1).strip()) if name else ""})
    return out


def page_text(page_html: str) -> str:
    """Visible text of a disclosure page (scripts and styles removed, whitespace collapsed)."""
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page_html, flags=re.S)
    t = re.sub(r"<br\s*/?>|</p>|</div>|</tr>", "\n", t, flags=re.I)
    t = htmllib.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


# ---------------------------------------------------------------------- company-name matching

_TR = str.maketrans("ÇĞİÖŞÜçğıöşüÂÎÛâîû", "CGIOSUcgiosuAIUaiu")
STOPWORDS = {"AS", "A.S", "ANONIM", "SIRKETI", "SIRKET", "SANAYI", "SAN", "TICARET", "TIC", "VE", "LTD", "STI",
             "HOLDING", "YATIRIM", "YATIRIMLARI", "ENERJI", "URETIM", "INSAAT", "TAAHHUT", "TAAH", "GIDA", "TEKSTIL",
             "PAZARLAMA", "PAZ", "DIS", "ITHALAT", "IHRACAT", "MENKUL", "DEGERLER", "KIYMETLER", "HIZMETLERI", "HIZMET",
             "TEKNOLOJI", "TEKNOLOJILERI", "GRUBU", "GRUP"}


ALIASES = {  # abbreviations used in Borsa Istanbul bulletin names
    "GMYO": "GAYRIMENKUL YATIRIM ORTAKLIGI", "GYO": "GAYRIMENKUL YATIRIM ORTAKLIGI",
    "GSYO": "GIRISIM SERMAYESI YATIRIM ORTAKLIGI", "MENKUL KIYMET YO": "MENKUL KIYMET YATIRIM ORTAKLIGI",
}


def normalize_name(name: str) -> str:
    """Upper-case ASCII form of a Turkish company name without punctuation ('Işık Plastik A.Ş.' -> 'ISIK PLASTIK AS')."""
    s = (name or "").translate(_TR)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9 ]+", " ", s).upper()
    s = re.sub(r"\s+", " ", s).strip()
    for short, long in ALIASES.items():
        s = re.sub(rf"\b{short}\b", long, s)
    return s


def name_tokens(name: str) -> list[str]:
    """Distinctive tokens of a company name (legal-form and generic sector words removed; abbreviations such
    as 'TAS.' or 'FIN.' in bulletin names are dropped because they cannot be matched reliably)."""
    toks = [t for t in normalize_name(name).split() if t not in STOPWORDS and len(t) > 3]
    if not toks:  # names made only of short tokens (e.g. 'DOF ROBOTIK' -> 'ROBOTIK' kept above; 'ICU' alone)
        toks = [t for t in normalize_name(name).split() if t not in STOPWORDS and len(t) > 1]
    return toks


def mentions(text: str, name: str, min_tokens: int = 1) -> bool:
    """True if the distinctive tokens of ``name`` appear in ``text`` (both normalised)."""
    toks = name_tokens(name)
    if not toks:
        return False
    norm = normalize_name(text)
    hits = sum(1 for t in toks if re.search(rf"\b{re.escape(t)}\b", norm))
    need = max(min_tokens, (len(toks) + 1) // 2)  # at least half of the distinctive tokens
    return hits >= need
