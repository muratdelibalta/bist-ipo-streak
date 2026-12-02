"""Step 0c - download the prospectus disclosures listed by step 0b (added 30 Nov 2026).

Order: (1) disclosures classed "fin" (audited financial statements): page and every attachment; (2) disclosures
classed "unknown" (summary says only "... izahnamesinin ekleri"): the page is read first and only attachments whose
file names are financial statements or audit reports are downloaded; (3) with --main, the main prospectus text.
Resumable: what is on disk is not fetched again. One request at a time, at least 4 s apart, with a generic browser
user agent; no personal data is sent.

Files: data/raw/kap/<CODE>/izahname_<index>.html|.txt and izahname_<index>_<n>.<ext> (the naming of the frozen
pipeline); manifest data/v4/prospectus_files.csv.
Run: uv run python dataset_v4/s0c_prospectus_download.py [--main] [--limit N]
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from dataset_v4.common import RAW_KAP, V4  # noqa: E402
from dataset_v4.s0_universe import GENERIC_UA  # noqa: E402
from ipostreak import kap  # noqa: E402
from ipostreak.kap import normalize_name  # noqa: E402

FIN_NAME = re.compile(r"FINANSAL|DENETIM|MALI TABLO|BDR\b|\bFT\b|KONSOLIDE|SOLO|TFRS|UFRS")
NOT_FIN = re.compile(r"SORUMLULUK|BEYAN")
MANIFEST = V4 / "prospectus_files.csv"


FUND_USE = re.compile(r"FON\w*\s*KULLANIM|GELIR\w*\s*KULLANIM\s*YER")


def fin_name(name: str) -> bool:
    s = normalize_name(name.rsplit(".", 1)[0])
    return bool(FIN_NAME.search(s)) and not NOT_FIN.search(s)


class AdaptiveKap(kap.KapClient):
    """The KAP client of the frozen pipeline, with a gentler answer to "too many requests" (30 Nov 2026).

    The frozen client waits 90, 180, 270 s after an HTTP 429; on 30 Nov that cost a third of the download time.
    This one follows the server: it waits as long as a Retry-After header says, otherwise 20 s, then 40, 80 ... s,
    and after every 429 it leaves 0.5 s more between requests (up to 8 s); after 60 requests without a 429 it
    narrows the gap again by 0.25 s, never below 4 s. One request at a time, one session, one user agent."""

    MIN_PAUSE, MAX_PAUSE = 4.0, 8.0

    def __init__(self) -> None:
        super().__init__(pause=self.MIN_PAUSE)
        self.ok_run = 0
        self.n429 = 0

    def _request(self, method: str, url: str, **kw):
        import requests
        for attempt in range(8):
            self._wait()
            try:
                r = self.s.request(method, url, timeout=self.timeout, **kw)
            except requests.RequestException as exc:
                print(f"{method} {url}: {str(exc)[:100]}", flush=True)
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 429:
                self.n429 += 1
                ra = (r.headers.get("Retry-After") or "").strip()
                wait = int(ra) if ra.isdigit() else (20, 40, 80, 160, 300, 300, 300, 300)[attempt]
                self.pause, self.ok_run = min(self.MAX_PAUSE, self.pause + 0.5), 0
                print(f"HTTP 429 (Retry-After: {ra or '-'}) -> waiting {wait}s; gap between requests now {self.pause:.1f}s", flush=True)
                time.sleep(wait)
                continue
            if r.status_code in (500, 502, 503, 504):
                time.sleep(15 * (attempt + 1))
                continue
            self.ok_run += 1
            if self.ok_run >= 60 and self.pause > self.MIN_PAUSE:
                self.pause, self.ok_run = max(self.MIN_PAUSE, self.pause - 0.25), 0
            return r
        raise RuntimeError(f"KAP request failed after 8 attempts: {url}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--main", action="store_true", help="also download the main prospectus text")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--main-last", type=int, default=0,
                    help="download only the last N parts of each prospectus' main text (by KAP index): the offer terms, "
                         "price stabilisation (item 26) and the use of proceeds (item 28) stand at the end of the main text")
    ap.add_argument("--main-codes", default="",
                    help="CSV with a column 'code': all main-text parts of these IPOs only, in the CSV's order (the IPOs whose "
                         "items 26, 28 or 'Ana pay sahipleri' are not in the parts held, data/v4/out/toc_targets.csv)")
    ap.add_argument("--codes", default="",
                    help="comma-separated IPO codes: only their disclosures (1 Dec 2026: ATATP, KIMMR, whose prospectus the "
                         "inventory had missed)")
    args = ap.parse_args()
    inv = pd.read_csv(V4 / "prospectus_inventory.csv")
    if args.codes:
        inv = inv[inv.code.isin([c.strip() for c in args.codes.split(",") if c.strip()])]
    order = {"fin": 0, "unknown": 1, "main": 2}
    if args.main_codes:
        codes = list(dict.fromkeys(pd.read_csv(args.main_codes).code))
        rank = {c: i for i, c in enumerate(codes)}
        todo = inv[(inv["class"] == "main") & inv.code.isin(rank)].copy()
        todo["o"] = todo.code.map(rank)
        todo = todo.sort_values(["o", "index"])
    elif args.main_last:
        mains = inv[inv["class"] == "main"].sort_values(["code", "index"])
        todo = mains.groupby("code", group_keys=False).tail(args.main_last).copy()
    else:
        todo = inv[inv["class"].isin(["fin", "unknown"] + (["main"] if args.main else []))].copy()
    if not args.main_codes:
        todo["o"] = todo["class"].map(order)
        todo = todo.sort_values(["o", "code", "index"])
    if args.limit:
        todo = todo.head(args.limit)
    man = pd.read_csv(MANIFEST).to_dict("records") if MANIFEST.exists() else []
    done = {(r["index"], r["n"]) for r in man}
    # audit reports of the needed periods (last fiscal year, last interim) already in hand per IPO: once there are two,
    # the IPO's remaining annexes whose summary says nothing are not opened (the audit reports come early, as "Ek 3")
    from dataset_v4.s0d_link_bdr import wanted
    first = pd.read_csv(V4 / "universe_v4.csv", parse_dates=["first_day"]).set_index("code").first_day
    summ = inv.drop_duplicates("index").set_index("index").summary
    kept: dict[str, int] = {}

    def count_kept(code: str, name: str, index: int) -> None:
        text = f"{name} {summ.get(index, '') if index in summ.index else ''}"
        if code in first.index and wanted(first[code], str(text)):
            kept[code] = kept.get(code, 0) + 1

    for x in man:
        if x.get("fin_name") in (True, "True") and isinstance(x.get("file"), str) and x["file"]:
            count_kept(x["code"], str(x.get("name", "")), x["index"])
    skipped = 0
    client = AdaptiveKap()
    client.s.headers["User-Agent"] = GENERIC_UA
    t0, n_req = time.time(), 0
    for k, (_, r) in enumerate(todo.iterrows(), 1):
        if (r["class"] == "unknown" and kept.get(r.code, 0) >= 2 and not (RAW_KAP / r.code / f"izahname_{r['index']}.html").exists()
                and not FUND_USE.search(normalize_name(str(r.summary)))):
            skipped += 1
            continue
        d = RAW_KAP / r.code
        d.mkdir(parents=True, exist_ok=True)
        hp = d / f"izahname_{r['index']}.html"
        try:
            if hp.exists():
                page = hp.read_text(encoding="utf-8")
            else:
                page = client.page(int(r["index"]))
                n_req += 1
                hp.write_text(page, encoding="utf-8")
                (d / f"izahname_{r['index']}.txt").write_text(kap.page_text(page), encoding="utf-8")
            for n, att in enumerate(kap.attachments(page), 1):
                is_fin = r["class"] == "fin" or fin_name(att["name"])
                # the fund-use report annex ("Fon Kullanım Yeri Raporu") is kept too: it holds the planned use of the
                # proceeds where the prospectus only refers to it (2 Dec 2026)
                want = is_fin or r["class"] == "main" or bool(FUND_USE.search(normalize_name(att["name"])))
                ext = att["name"].rsplit(".", 1)[-1].lower() if "." in att["name"] else "pdf"
                dest = d / f"izahname_{r['index']}_{n}.{ext}"
                if (r["index"], n) in done:
                    # listed before; an attachment wanted only now (a fund-use report skipped by the earlier rule) is
                    # fetched and its manifest row completed
                    if want and not dest.exists():
                        client.download(att["id"], dest)
                        n_req += 1
                        for row in man:
                            if row["index"] == int(r["index"]) and row["n"] == n and row["code"] == r.code:
                                row["file"], row["bytes"] = dest.name, dest.stat().st_size
                    continue
                if want and not dest.exists():
                    client.download(att["id"], dest)
                    n_req += 1
                man.append({"code": r.code, "index": int(r["index"]), "n": n, "class": r["class"], "name": att["name"], "fin_name": is_fin,
                            "file": dest.name if dest.exists() else "", "bytes": dest.stat().st_size if dest.exists() else 0})
                done.add((r["index"], n))
                if is_fin and dest.exists():
                    count_kept(r.code, att["name"], int(r["index"]))
        except Exception as exc:  # noqa: BLE001
            print(f"{r.code} {r['index']}: {str(exc)[:150]}", flush=True)
        if k % 25 == 0 or k == len(todo):
            pd.DataFrame(man).to_csv(MANIFEST, index=False)
            el = time.time() - t0
            print(f"{k}/{len(todo)} disclosures ({r['class']}), {n_req} requests, {el / 60:.1f} min, 429s {client.n429}, "
                  f"gap {client.pause:.2f}s, annexes skipped {skipped}", flush=True)
    pd.DataFrame(man).to_csv(MANIFEST, index=False)
    print(f"done: {n_req} requests, 429s {client.n429}, annexes skipped (two audit reports in hand) {skipped}", flush=True)


if __name__ == "__main__":
    main()
