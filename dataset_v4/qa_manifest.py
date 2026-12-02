"""Manifest of the page cache, the real input of steps 2 to 5.

The page cache (data/v4/pages) holds the words of every document page with their coordinates. It is expensive to
rebuild (OCR of about 13,000 scanned pages) and it was not made in one go: most price reports were read by the OCR
engine on the GPU before 29 November 2026, 14:50, the rest on the CPU, and the second readings ("ocr2") were added
later. A rebuild from the PDFs may therefore not give the same words. This script writes what the cache IS, so that a
data set can be tied to the exact cache it was built from.

Usage:  uv run python dataset_v4/qa_manifest.py
Output: data/v4/out/pages_manifest.csv (one row per cached document), data/v4/out/pages_manifest.sha256
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4.common import OUT, PAGES  # noqa: E402


def main() -> None:
    rows = []
    for f in sorted(PAGES.glob("*/*.json.gz")):
        raw = f.read_bytes()
        d = json.loads(gzip.decompress(raw).decode("utf-8"))
        pages = d.get("pages", [])
        rows.append({"code": f.parent.name, "file": f.name, "sha256": hashlib.sha256(raw).hexdigest(), "pdf_sha256": d.get("sha256", ""),
                     "engine": d.get("engine", ""), "pages": len(pages), "ocr_pages": sum("ocr" in p for p in pages),
                     "second_readings": sum("ocr2" in p for p in pages),
                     "second_readings_without_classifier": sum(p.get("ocr2_cls") is False for p in pages)})
    m = pd.DataFrame(rows)
    m.to_csv(OUT / "pages_manifest.csv", index=False, encoding="utf-8")
    digest = hashlib.sha256("\n".join(f"{r.code}/{r.file} {r.sha256}" for r in m.itertuples()).encode()).hexdigest()
    (OUT / "pages_manifest.sha256").write_text(digest + "  page cache (code/file sha256 list)\n", encoding="utf-8")
    print(f"documents in the page cache: {len(m)}; pages: {int(m.pages.sum())}; OCR pages: {int(m.ocr_pages.sum())}; "
          f"second readings: {int(m.second_readings.sum())}")
    print("OCR engine of the cached documents:")
    print(m[m.ocr_pages > 0].engine.value_counts().to_string())
    print("cache digest", digest)


if __name__ == "__main__":
    main()
