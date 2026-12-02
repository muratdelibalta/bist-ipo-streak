"""How often did the first OCR pass read a text box upside down?

The text direction classifier of the OCR engine turns a short box of digits by 180 degrees now and then. An
upside-down year leaves a tell-tale token: the year read backwards ("6102" = 2019, "0z0z" = 2020). This script counts
the scanned price-report pages on which such a token occurs. It is a LOWER bound of the damage: a turned box that
holds only an amount leaves no such trace (it comes out as a long number without separators, which step 4 drops).

Usage:  uv run python dataset_v4/qa_ocr_flips.py
Output: data/v4/out/ocr_flips.json
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4.common import OUT, PAGES, fold, read_pages  # noqa: E402

YEAR_BACK = re.compile(r"^[6-9l1][l1][0o][2z]$|^[0-6][2z][0o][2z]$")      # 2016-2019 / 2020-2026 turned by 180 degrees


def main() -> None:
    pages = ocr_pages = flips = second = 0
    per_ipo: dict[str, int] = {}
    for d in sorted(PAGES.iterdir()):
        for f in sorted(d.glob("ftr_*.json.gz")):
            doc = read_pages(d.name, f.name[:-8])
            for p in doc["pages"]:
                pages += 1
                if p["main"] != "ocr":
                    continue
                ocr_pages += 1
                second += ("ocr2" in p and p.get("ocr2_cls") is False)
                words = [fold(str(w[4])) for w in (p.get("ocr") or [])]
                if any(YEAR_BACK.match(w) and w != "2102" for w in words):
                    flips += 1
                    per_ipo[d.name] = per_ipo.get(d.name, 0) + 1
    out = {"price_report_pages": pages, "ocr_pages": ocr_pages, "pages_with_year_upside_down": flips, "ipos_affected": len(per_ipo),
           "pages_read_twice_without_classifier": second, "per_ipo": dict(sorted(per_ipo.items(), key=lambda kv: -kv[1]))}
    (OUT / "ocr_flips.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in out.items() if k != "per_ipo"})


if __name__ == "__main__":
    main()
