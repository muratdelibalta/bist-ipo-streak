"""What happened to four offerings without a listing code: all KAP disclosures that name them in the 40 days after
their sale announcement (one client, 4 s between requests)."""
import datetime as dt
import json
import sys

sys.path.insert(0, "src")
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
from dataset_v4.s0_universe import GENERIC_UA  # noqa: E402
from dataset_v4.s0c_prospectus_download import AdaptiveKap  # noqa: E402
from ipostreak.kap import API_QUERY, normalize_name  # noqa: E402

CASES = [("DUNYA VARLIK", dt.date(2025, 1, 10), 60), ("MISH DEKORASYON", dt.date(2026, 2, 10), 50),
         ("BEWEN", dt.date(2026, 7, 20), 60), ("DUNYA HOLDING", dt.date(2025, 8, 1), 70)]
c = AdaptiveKap()
c.s.headers["User-Agent"] = GENERIC_UA
for name, start, days in CASES:
    seen = []
    for k in range(0, days, 5):
        a = start + dt.timedelta(days=k)
        b = a + dt.timedelta(days=4)
        r = c._request("POST", API_QUERY, data=json.dumps({"fromDate": a.isoformat(), "toDate": b.isoformat(), "memberType": "IGS"}),
                       headers={"Content-Type": "application/json"})
        for x in (r.json() if r.ok else []):
            t = normalize_name(f"{x.get('kapTitle', '')} {x.get('summary', '')}")
            if name in t:
                seen.append((x.get("publishDate"), x.get("disclosureIndex"), x.get("kapTitle", "")[:40], x.get("stockCodes"), (x.get("summary") or "")[:110], x.get("subject", "")[:50]))
    print(f"\n### {name}: {len(seen)} disclosures")
    for s in seen:
        print("  ", " | ".join(str(v) for v in s))
