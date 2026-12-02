"""Step 1 — download Borsa Istanbul daily bulletins (trading ``thb`` and price-limit ``thm``).

Usage:
    uv run python scripts/01_download_bist_bulletins.py [--start 2020-12-01] [--end YYYY-MM-DD] [--pause 0.8]

The download is resumable: existing zips are skipped and holidays (HTTP 404) are remembered with a
``.missing`` marker. Output: data/raw/bist/thb/*.zip, data/raw/bist/thm/*.zip and logs/01_bist_download.log.
Why start in December 2020: the first 2021 IPOs need a few prior days to confirm the ticker is new.
"""

from __future__ import annotations

import argparse
import logging
from datetime import date

from tqdm import tqdm

from ipostreak import bist
from ipostreak.paths import LOGS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2020-12-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--pause", type=float, default=0.8, help="seconds between downloads (be polite)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "01_bist_download.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    logging.info("downloading bulletins %s .. %s", start, end)
    stats = bist.download_range(start, end, pause=args.pause, progress=lambda it: tqdm(it, unit="day"))
    logging.info("done: %s", stats)


if __name__ == "__main__":
    main()
