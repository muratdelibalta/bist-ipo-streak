"""OCR reproducibility test (2 Dec 2026): does reading a cached page again from its PDF give the same words?

The page cache (data/v4/pages) is the input of steps 2-5; most of its scanned pages were read on the graphics card
(DirectML), some on the processor. This test reads a fixed random sample of cached OCR pages AGAIN, on the processor,
with the same engine and settings as step 1 (dataset_v4/s1_pages.py: ocr_page), and compares them with the cache.
It never writes into the cache.

Sample (seed 20261202): pages that supplied a published financial value (fin_readings.csv rows of the final table)
and other OCR pages, both split by the device that read them.

    .venv-ocr/Scripts/python.exe -X utf8 tools/ocr_tekrar_testi.py [--n 120] [--threads 3]
Output: data/v4/verification/ocr_repro/pages.csv (one row per page), summary.json
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fitz  # noqa: E402

from dataset_v4 import s1_pages as S  # noqa: E402
from dataset_v4.common import OUT, PAGES, RAW_KAP, read_pages  # noqa: E402

RES = ROOT / "data" / "v4" / "verification" / "ocr_repro"
NUM = re.compile(r"\d[\d.,]*\d|\d")


def nums(words: list) -> Counter:
    return Counter(m for w in words for m in NUM.findall(str(w[4])) if len(m) >= 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--threads", type=int, default=3)
    a = ap.parse_args()
    S.DEVICE, S.THREADS = "cpu", a.threads
    rng = random.Random(20261202)
    used = set()
    with open(OUT / "fin_readings.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            used.add((r["code"], r["doc"], int(r["page"])))
    with open(OUT / "fin_readings_bdr.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            used.add((r["code"], r["doc"], int(r["page"])))
    strata: dict[tuple[str, bool], list] = {}
    for gz in sorted(PAGES.glob("*/*.json.gz")):
        code, stem = gz.parent.name, gz.name[:-8]
        d = read_pages(code, stem)
        dev = "gpu" if "DirectML" in d.get("engine", "") else ("cpu" if "CPU" in d.get("engine", "") else None)
        if dev is None:
            continue
        for p in d["pages"]:
            if p.get("main") == "ocr" and p.get("ocr"):
                strata.setdefault((dev, (code, d["file"], p["n"]) in used), []).append((code, d["file"], p["n"]))
    plan = {("gpu", True): a.n * 5 // 12, ("gpu", False): a.n * 3 // 12, ("cpu", True): a.n * 2 // 12, ("cpu", False): a.n * 2 // 12}
    sample = []
    for k, m in plan.items():
        pool = strata.get(k, [])
        sample += [(k[0], k[1], *x) for x in rng.sample(pool, min(m, len(pool)))]
    print({f"{k[0]}/{'used' if k[1] else 'other'}": len(v) for k, v in strata.items()}, "sample", len(sample), flush=True)
    RES.mkdir(parents=True, exist_ok=True)
    rows = []
    t_start = time.time()
    for i, (dev, use, code, fn, n) in enumerate(sample, 1):
        cached = next(p for p in read_pages(code, fn.rsplit(".", 1)[0])["pages"] if p["n"] == n)
        page = fitz.open(RAW_KAP / code / fn)[n - 1]
        t = time.time()
        new, rot = S.ocr_page(page)
        old = cached["ocr"]
        txt_old, txt_new = [str(w[4]) for w in old], [str(w[4]) for w in new]
        no, nn = nums(old), nums(new)
        rows.append({"code": code, "file": fn, "page": n, "device_cached": dev, "supplied_value": use,
                     "words_cached": len(old), "words_new": len(new), "text_identical": txt_old == txt_new,
                     "boxes_identical": [w[:5] for w in old] == [w[:5] for w in new], "rot_same": rot == cached.get("rot", 0),
                     "numbers_cached": sum(no.values()), "numbers_only_cached": sum((no - nn).values()),
                     "numbers_only_new": sum((nn - no).values()),
                     "diff_examples": " | ".join(f"{x}" for x in list((no - nn).elements())[:4]) + " => " +
                                      " | ".join(f"{x}" for x in list((nn - no).elements())[:4]),
                     "seconds": round(time.time() - t, 1)})
        if i % 10 == 0:
            print(f"{i}/{len(sample)} pages, {time.time() - t_start:.0f} s", flush=True)
            with open(RES / "pages.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(RES / "pages.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    summ = {}
    for dev in ("gpu", "cpu"):
        for use in (True, False):
            g = [r for r in rows if r["device_cached"] == dev and r["supplied_value"] == use]
            if not g:
                continue
            summ[f"{dev}/{'supplied_value' if use else 'other'}"] = {
                "pages": len(g), "text_identical": sum(r["text_identical"] for r in g),
                "boxes_identical": sum(r["boxes_identical"] for r in g),
                "numbers_cached": sum(r["numbers_cached"] for r in g),
                "numbers_changed": sum(r["numbers_only_cached"] for r in g)}
    (RES / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
