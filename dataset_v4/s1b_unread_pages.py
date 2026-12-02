"""Step 1k - the scanned pages that a page cache holds without an OCR reading, in the documents the readers need in
full (1 Dec 2026): audit reports (pages 1-32; step 1b reads 1-16 when a file is first cached), price reports, sale and result announcements
(all pages).

A file can be cached first under another kind - a prospectus part cached from its text layer only, later linked as an
audit report - and the OCR step then skips it because a cache exists (108 audit-report files, 768 pages, on 1 Dec).
The listing is read by the OCR step (s1_pages.py --ocr-pages), which reads only scanned pages not read before.

Output: data/v4/out/ocr_unread.csv (code, file, page).  Run: uv run python dataset_v4/s1b_unread_pages.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT  # noqa: E402

# pages 17-32 added on 1 Dec 2026: the cash-flow statement (depreciation line, EBITDA) of a multi-period audit report
# often stands there (28 IPOs with operating profit but no depreciation had their scans beyond page 16 unread)
LIMIT = {"bdr": 32, "ftr": None, "tssd": None, "sonuc": None}


def main() -> None:
    rows = []
    for code in docs.universe().code:
        for disc in docs.index(code)["disclosures"]:
            if disc["kind"] not in LIMIT:
                continue
            lim = LIMIT[disc["kind"]]
            for f, d in docs.file_docs(code, disc):
                for p in d["pages"]:
                    if lim and p["n"] > lim:
                        break
                    # audit-report pages 17-32 (added on 1 Dec 2026) are read only where the scan has no usable text layer
                    # (fewer than 20 words): there the OCR glued the words of a good text layer ("2003yilindaistanbul",
                    # ALBTN p17) and the founding sentence was lost
                    if disc["kind"] == "bdr" and p["n"] > 16 and len(p.get("text") or []) >= 20:
                        continue
                    if "ocr" not in p and (p.get("scan") or not p.get("text")):
                        rows.append({"code": code, "file": f["file"], "page": p["n"]})
    out = pd.DataFrame(rows, columns=["code", "file", "page"]).drop_duplicates()
    out.to_csv(OUT / "ocr_unread.csv", index=False)
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"scanned pages without an OCR reading: {len(out)} in {out[['code', 'file']].drop_duplicates().shape[0]} files")


if __name__ == "__main__":
    main()
