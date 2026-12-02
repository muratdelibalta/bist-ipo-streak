"""Step 2 — index IPO-related KAP disclosures, December 2020 to today.

For every month we query KAP for the disclosure subjects that belong to a public offering:
sale announcement (tssd), price determination report (ftr), approved prospectus (izahname),
Borsa Istanbul primary-market announcements (birincil) and the
structured "Halka Arz Sonuçları" form (sonuc_form). Results are stored raw, one JSON per subject and
month, plus one combined table.

Usage:
    uv run python scripts/02_kap_index.py [--start 2020-12-01] [--end YYYY-MM-DD]

Output: data/raw/kap/index/<subject>/<YYYY-MM>.json and data/interim/kap_index.csv
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import date, timedelta

import pandas as pd

from ipostreak import kap
from ipostreak.paths import INTERIM, LOGS, RAW_KAP

SUBJECTS = ["tssd", "ftr", "izahname", "birincil", "sonuc_form"]


def month_ranges(start: date, end: date):
    d = start.replace(day=1)
    while d <= end:
        nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield max(d, start), min(nxt - timedelta(days=1), end)
        d = nxt


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2020-12-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--refresh-last-months", type=int, default=2,
                    help="re-query the most recent N months even if cached (new disclosures may have arrived)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "02_kap_index.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    client = kap.KapClient()
    index_dir = RAW_KAP / "index"
    rows = []
    months = list(month_ranges(start, end))
    failed = []
    for subj in SUBJECTS:
        for i, (a, b) in enumerate(months):
            path = index_dir / subj / f"{a:%Y-%m}.json"
            recent = i >= len(months) - args.refresh_last_months
            if path.exists() and not recent:
                data = json.loads(path.read_text(encoding="utf-8"))
            else:
                try:
                    data = client.query(a, b, [subj])
                except Exception as exc:  # keep going; the month is retried on the next run
                    logging.error("%s %s failed: %s", subj, f"{a:%Y-%m}", exc)
                    failed.append((subj, f"{a:%Y-%m}"))
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
                logging.info("%s %s: %d disclosures", subj, f"{a:%Y-%m}", len(data))
            for x in data:
                rows.append({"subject_key": subj, "disclosureIndex": x.get("disclosureIndex"),
                             "publishDate": x.get("publishDate"), "kapTitle": x.get("kapTitle"),
                             "stockCodes": x.get("stockCodes"), "summary": (x.get("summary") or "").strip(),
                             "subject": x.get("subject"), "attachmentCount": x.get("attachmentCount"),
                             "disclosureCategory": x.get("disclosureCategory")})
    df = pd.DataFrame(rows).drop_duplicates("disclosureIndex")
    df["publish_ts"] = pd.to_datetime(df["publishDate"], format="%d.%m.%Y %H:%M:%S", errors="coerce")
    df = df.sort_values("publish_ts").reset_index(drop=True)
    out = INTERIM / "kap_index.csv"
    df.to_csv(out, index=False, encoding="utf-8")
    logging.info("saved %s: %d disclosures; per subject: %s", out, len(df), df.subject_key.value_counts().to_dict())
    if failed:
        logging.warning("%d month-queries failed and must be re-run: %s", len(failed), failed[:20])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
