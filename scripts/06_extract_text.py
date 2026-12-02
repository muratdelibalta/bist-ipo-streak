"""Step 6 — text for every downloaded KAP document (text layer when present, Windows OCR otherwise).

Page limits per document kind keep OCR time reasonable while covering the parts we parse:
  sale announcement (tssd) and result announcement (sonuc): all pages;
  price determination report (ftr): first 25 pages (summary, valuation and headline financials);
  prospectus (izahname): first 35 pages (the summary section with selected financial information);
  Borsa Istanbul primary-market announcement (birincil): all pages.
Text is cached under data/ocr/<CODE>/ and versioned, so later steps run without OCR.

Usage:
    uv run python scripts/06_extract_text.py [--codes A,B] [--kinds tssd,sonuc,ftr,izahname,birincil] [--force]
Output: data/ocr/<CODE>/<file>.txt and data/interim/text_status.csv
"""

from __future__ import annotations

import argparse
import json
import logging
import time

import pandas as pd

from ipostreak import ocr
from ipostreak.paths import INTERIM, LOGS, RAW_KAP

PAGE_LIMITS = {"tssd": 12, "sonuc": None, "birincil": None, "ftr": 20, "izahname": 25}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--kinds", default="tssd,sonuc,birincil,ftr", help="prospectus text is not parsed (timestamps only); add izahname to OCR it anyway")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--shard", default="0/1", help="i/n: process every n-th IPO starting at i (parallel OCR)")
    args = ap.parse_args()
    shard_i, shard_n = (int(x) for x in args.shard.split("/"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "06_extract_text.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    kinds = args.kinds.split(",")
    codes = set(args.codes.split(",")) if args.codes else None
    status_path = INTERIM / (f"text_status_{shard_i}of{shard_n}.csv" if shard_n > 1 else "text_status.csv")
    status = pd.read_csv(status_path).to_dict("records") if status_path.exists() and not args.force else []
    done = {(s["code"], s["file"]) for s in status}
    dirs = [d for d in sorted(RAW_KAP.iterdir()) if d.is_dir() and d.name != "index"]
    for j, d in enumerate(dirs):
        if j % shard_n != shard_i or (codes and d.name not in codes):
            continue
        idx_path = d / "index.json"
        if not idx_path.exists():
            continue
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        for disc in idx["disclosures"]:
            if disc["kind"] not in kinds:
                continue
            for f in disc["files"]:
                pdf = d / f["file"]
                if not pdf.exists() or not pdf.suffix.lower() == ".pdf" or (d.name, f["file"]) in done:
                    continue
                t0 = time.time()
                try:
                    pages = ocr.text_layer(pdf)
                    scanned = ocr.is_scanned(pages)
                    out = ocr.extract(pdf, d.name, force=args.force, max_pages=PAGE_LIMITS[disc["kind"]])
                    chars = out.stat().st_size
                    status.append({"code": d.name, "kind": disc["kind"], "file": f["file"], "pages": len(pages),
                                   "scanned": scanned, "chars": chars, "seconds": round(time.time() - t0, 1), "error": ""})
                except Exception as exc:
                    logging.error("%s %s: %s", d.name, f["file"], exc)
                    status.append({"code": d.name, "kind": disc["kind"], "file": f["file"], "pages": None,
                                   "scanned": None, "chars": 0, "seconds": round(time.time() - t0, 1), "error": str(exc)[:200]})
                pd.DataFrame(status).to_csv(status_path, index=False, encoding="utf-8")
    df = pd.DataFrame(status)
    if len(df):
        logging.info("documents: %d, scanned: %d, errors: %d, total OCR minutes: %.1f", len(df),
                     int(df.scanned.fillna(False).astype(bool).sum()), int((df.error.fillna("").astype(str) != "").sum()), df.seconds.sum() / 60)


if __name__ == "__main__":
    main()
