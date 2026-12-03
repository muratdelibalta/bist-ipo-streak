"""Step 0f - search KAP beyond the frozen index for the IPOs still without a price report (1 Dec 2026).

The frozen KAP index (data/interim/kap_index.csv) was built by querying a few subjects only. A price report published
under another subject (e.g. "Özel Durum Açıklaması") is not in it. For each IPO listed in data/v4/out/no_price_report.csv
(written by step 0e) this step asks KAP once for ALL disclosures of all companies in the 45 days before the first
trading day (one request, no subject filter, the client of step 0c), and keeps those whose title or summary names
the IPO and whose summary says "fiyat tespit" or "değerleme". The hits are written to data/v4/kap_search_hits.csv
for step 0e to download and link.

Run: uv run python dataset_v4/s0f_kap_search.py
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import V4  # noqa: E402
from dataset_v4.s0_universe import GENERIC_UA  # noqa: E402
from dataset_v4.s0c_prospectus_download import AdaptiveKap  # noqa: E402
from ipostreak.kap import API_QUERY, normalize_name  # noqa: E402


def main() -> None:
    # the IPOs without a SEPARATE price report (the definition of step 0e): a price report linked by an earlier run from
    # this search must not take the IPO out of the next search (1 Dec 2026: MEDTR, PNLSN, SUNTK, KCAER lost theirs)
    codes = [c for c in docs.universe().code
             if not any(d["kind"] == "ftr" and not d.get("from_prospectus") for d in docs.index(c)["disclosures"])]
    # the IPOs without any prospectus disclosure in the frozen index (1 Dec 2026: KLKIM, EDATA, VBTYZ, KARYE, MANAS, ...,
    # mostly offers of 2021 sold on the exchange): their prospectus is searched for the same way
    inv_p = V4 / "prospectus_inventory.csv"
    no_iz = sorted(set(docs.universe().code) - set(pd.read_csv(inv_p).code)) if inv_p.exists() else []
    codes = sorted(set(codes) | set(no_iz))
    only_prospectus = "--prospectus-only" in sys.argv            # the prospectus search alone; the price-report hits are kept
    if only_prospectus:
        codes = no_iz
    # --codes A,B: search these IPOs only (3 Dec 2026: an IPO added to the universe, HATSN, is searched without asking
    # KAP again for the others; their hits stay as frozen in kap_search_hits.csv / kap_search_prospectus.csv)
    if "--codes" in sys.argv:
        only = set(sys.argv[sys.argv.index("--codes") + 1].split(","))
        codes = [c for c in codes if c in only]
        no_iz = [c for c in no_iz if c in only]
        print(f"searching {codes} only", flush=True)
    uni = docs.universe().set_index("code")
    pros = []
    client = AdaptiveKap()
    client.s.headers["User-Agent"] = GENERIC_UA
    hits = []
    for code in codes:
        first = pd.Timestamp(uni.at[code, "first_day"]).date()
        # KAP returns at most 2000 disclosures per query: the 45 days are asked for in windows of 5 days
        rows = []
        for k in range(9):
            a = first - dt.timedelta(days=45 - 5 * k)
            b = min(first, a + dt.timedelta(days=4))
            body = {"fromDate": a.isoformat(), "toDate": b.isoformat(), "memberType": "IGS"}
            try:
                r = client._request("POST", API_QUERY, data=json.dumps(body), headers={"Content-Type": "application/json"})
                part = r.json() if r.ok else []
            except Exception as exc:  # noqa: BLE001
                print(f"{code}: query {a}..{b} failed: {str(exc)[:120]}", flush=True)
                continue
            if len(part) >= 2000:
                print(f"{code}: window {a}..{b} hit the 2000 limit", flush=True)
            rows += part
        toks = normalize_name(uni.at[code, "name_bist"]).split()
        phrase = " ".join(toks[:2])
        n_named = 0
        for x in rows:
            text = normalize_name(f"{x.get('kapTitle', '')} {x.get('summary', '')} {x.get('stockCodes', '')}")
            # the brand (first word, 4+ letters) also names the IPO: a prospectus is published before the listing under the
            # issuer's full title ("KALEKİM KİMYEVİ MADDELER ...", short name "KALEKIM KIMYA"), without the code
            brand = toks[0] if toks and len(toks[0]) >= 4 and toks[0].isalpha() else ""
            if not (re.search(rf"\b{code}\b", text) or (len(toks) >= 2 and phrase in text)
                    or (brand and code in no_iz and re.search(rf"\b{re.escape(brand)}\b", text))):
                continue
            n_named += 1
            summ = normalize_name(str(x.get("summary", "")) + " " + str(x.get("subject", "")))
            if code in no_iz and "IZAHNAME" in normalize_name(str(x.get("subject", ""))):
                pros.append({"code": code, "index": x.get("disclosureIndex"), "publishDate": x.get("publishDate"), "kapTitle": x.get("kapTitle"),
                             "subject": x.get("subject"), "summary": x.get("summary"), "attachmentCount": x.get("attachmentCount")})
            if re.search(r"FIYAT TESPIT|DEGERLEME", summ):
                hits.append({"code": code, "index": x.get("disclosureIndex"), "publishDate": x.get("publishDate"), "kapTitle": x.get("kapTitle"),
                             "subject": x.get("subject"), "summary": x.get("summary")})
        print(f"{code}: {len(rows)} disclosures in the window, {n_named} name the IPO, "
              f"{sum(h['code'] == code for h in hits)} look like a price/valuation report", flush=True)
    if not only_prospectus:
        # merged with the hits of earlier runs, never replacing them: a KAP disclosure once found stays evidence
        new = pd.DataFrame(hits, columns=["code", "index", "publishDate", "kapTitle", "subject", "summary"])
        old_p = V4 / "kap_search_hits.csv"
        if old_p.exists():
            new = pd.concat([pd.read_csv(old_p), new]).drop_duplicates(["code", "index"], keep="last")
        new.sort_values(["code", "index"]).to_csv(old_p, index=False, encoding="utf-8")
    # prospectus disclosures found for the IPOs without one; step 0b adds them to the inventory
    newp = pd.DataFrame(pros, columns=["code", "index", "publishDate", "kapTitle", "subject", "summary", "attachmentCount"])
    old_pp = V4 / "kap_search_prospectus.csv"
    if old_pp.exists():
        newp = pd.concat([pd.read_csv(old_pp), newp]).drop_duplicates(["code", "index"], keep="last")
    newp.to_csv(old_pp, index=False, encoding="utf-8")
    print(f"prospectus disclosures found for {len({p['code'] for p in pros})} of {len(no_iz)} IPOs without one", flush=True)


if __name__ == "__main__":
    main()
