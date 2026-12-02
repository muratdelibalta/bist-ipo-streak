"""Paths, number parsing and text helpers shared by the v4 extraction steps."""

from __future__ import annotations

import gzip
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_KAP = DATA / "raw" / "kap"
V4 = DATA / "v4"
PAGES = V4 / "pages"            # page cache: words with coordinates (text layer and/or OCR)
OUT = V4 / "out"                # final tables
MANUAL = DATA / "manual"
for _p in (PAGES, OUT):
    _p.mkdir(parents=True, exist_ok=True)

_TR = str.maketrans("ÇĞİÖŞÜçğıöşüÂÎÛâîû", "CGIOSUcgiosuAIUaiu")


def fold(s: str) -> str:
    """Lower-case ASCII form of Turkish text ("Özkaynaklar" -> "ozkaynaklar"): both OCR engines and text layers
    are compared in this form, because the second OCR engine does not print Turkish diacritics."""
    s = (s or "").translate(_TR)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return s.lower()


NUM_RE = re.compile(r"\(?-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?\)?%?|\(?-?\d+(?:[.,]\d+)?\)?%?")


def tr_number(tok: str) -> float | None:
    """Value of a Turkish-format number token: "." thousands, "," decimals; "(1.234)" and "-1.234" are negative.
    A token whose separators do not fit the format (e.g. "1.23.4") returns None rather than a guess."""
    t = tok.strip().replace(" ", "").rstrip("%")
    neg = (t.startswith("(") and t.endswith(")")) or t.startswith("-")
    t = t.strip("()").lstrip("-")
    if not t or not t[0].isdigit():
        return None
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", t):
        v = float(t.replace(".", "").replace(",", "."))
    elif re.fullmatch(r"\d+(?:,\d+)?", t):
        v = float(t.replace(",", "."))
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):      # English format in a few reports: 1,234,567.89
        v = float(t.replace(",", ""))
    elif re.fullmatch(r"\d+\.\d{1,2}", t):                       # "70.00"
        v = float(t)
    else:
        return None
    return -v if neg else v


def read_pages(code: str, stem: str) -> dict | None:
    p = PAGES / code / f"{stem}.json.gz"
    if not p.exists():
        return None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_pages(code: str, stem: str, doc: dict) -> None:
    d = PAGES / code
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{stem}.json.gz.tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(d / f"{stem}.json.gz")


def lines_of(page: dict, source: str | None = None, ytol: float = 0.55) -> list[list[list]]:
    """Group the words of a page into text lines (reading order). ``source``: "text", "ocr" or None (the page's
    main reading). Two words are on the same line when their vertical centres differ by less than ``ytol`` times
    the smaller height."""
    items = page.get(source or page["main"]) or []
    items = sorted(items, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    lines: list[list[list]] = []
    for w in items:
        cy, h = (w[1] + w[3]) / 2, max(1.0, w[3] - w[1])
        placed = False
        for ln in reversed(lines[-6:]):
            lcy = sum((x[1] + x[3]) / 2 for x in ln) / len(ln)
            lh = min(max(1.0, x[3] - x[1]) for x in ln)
            if abs(cy - lcy) < ytol * min(h, lh):
                ln.append(w)
                placed = True
                break
        if not placed:
            lines.append([w])
    for ln in lines:
        ln.sort(key=lambda w: w[0])
    lines.sort(key=lambda ln: sum((x[1] + x[3]) / 2 for x in ln) / len(ln))
    return lines


def line_text(ln: list[list]) -> str:
    return " ".join(str(w[4]) for w in ln)


def page_text(page: dict, source: str | None = None) -> str:
    return "\n".join(line_text(ln) for ln in lines_of(page, source))


def page_text_all(page: dict) -> str:
    """The main reading, and the OCR reading too where the page keeps its text layer as main (a scan whose text layer
    may have its words out of order, ISVEA, 1 Dec 2026). For the sentence readers (steps 3d, 3f), not for tables."""
    t = page_text(page)
    if "ocr" in page and page.get("main") != "ocr":
        t += "\n" + page_text(page, "ocr")
    return t
