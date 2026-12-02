"""Freeze the list of page readings of the page cache (2 Dec 2026): data/v4/page_readings.csv.

Why: the page cache was built over several days with page-selection rules that changed on the way (e.g. the first 8
pages of a prospectus were OCR'd only from 1 Dec; older runs had read whole prospectus parts). A build from an empty
cache with today's rules reads a different set of pages, and a few cells of the data set depend on pages only the older
runs read (a test on 2 Dec 2026: 18 cells differed). Which pages are read is therefore made an INPUT of the build, like
the frozen KAP index: step 1m of veri_seti_olustur.py reads every page on this list (OCR memory or the engine) and sets
its main reading as listed; a build from scratch then ends with the same cache as the project.

Rows: code, file, page, main, ocr2. page 0 = the document is cached (text layers) even if none of its pages is OCR'd.
main = "ocr" or "text": the reading the extraction steps use; ocr2 = 1: the page has the second reading.

Usage (the first cache wins where two caches chose a different main reading):
    uv run python tools/sayfa_okuma_listesi.py data/v4/pages [another/cache/pages ...]
"""

import gzip
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "v4" / "page_readings.csv"


def main() -> None:
    caches = [Path(a) for a in sys.argv[1:]] or [ROOT / "data" / "v4" / "pages"]
    rows: dict[tuple, dict] = {}
    for cache in caches:
        for p in sorted(cache.glob("*/*.json.gz")):
            with gzip.open(p, "rt", encoding="utf-8") as f:
                d = json.load(f)
            code, fn = p.parent.name, d["file"]
            rows.setdefault((code, fn, 0), {"code": code, "file": fn, "page": 0, "main": "", "ocr2": 0})
            for rec in d["pages"]:
                if "ocr" not in rec:
                    continue
                k = (code, fn, rec["n"])
                r = rows.setdefault(k, {"code": code, "file": fn, "page": rec["n"], "main": rec["main"], "ocr2": 0})
                if rec.get("ocr2_cls") is False:
                    r["ocr2"] = 1
    df = pd.DataFrame(rows.values()).sort_values(["code", "file", "page"])
    df.to_csv(OUT, index=False, encoding="utf-8", lineterminator="\n")
    print(f"{OUT}: documents {int((df.page == 0).sum())}, OCR pages {int((df.page > 0).sum())} "
          f"(main ocr {int((df.main == 'ocr').sum())}, main text {int((df.main == 'text').sum())}), second readings {int(df.ocr2.sum())}")


if __name__ == "__main__":
    main()
