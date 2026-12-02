"""Step 3c - lead manager of each offer and its track record (30 Nov 2026, column chosen by the user).

Lead manager: the brokerage (or investment bank) that published the sale announcement on KAP; if the issuer itself
published it, the one that published the result announcement. Both are known at t0 only for the sale announcement;
the result announcement is used just to name the broker of the few offers whose sale announcement the issuer
published (the lead does not change between the two). The price report is NOT used: it is often prepared by another
institution than the one that sells the offer (BIOEN: sold by Deniz Yatırım, report by TSKB). Status A when the sale
and the result announcement name the same broker, B when only one names a broker, "" when they name different ones
(co-leads or a change; the sale announcement's publisher is kept).

Track record: o_lead_ipos_365d = number of IPOs of this data set that the same lead manager brought to the market
(first trading day) in the 365 days before this offer's t0. Known at t0. The data set starts with the IPOs of 2021,
so for offers before 28 Jan 2022 the window is partly before the data set and the count is too low (flag
x_lead_window_truncated).

Output: data/v4/out/lead_wide.csv.  Run: uv run python dataset_v4/s3c_lead_manager.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT  # noqa: E402
from ipostreak.kap import normalize_name  # noqa: E402

BROKER = re.compile(r"\bMENKUL (DEGERLER|KIYMETLER)\b|\bYATIRIM BANKASI\b|\bKALKINMA (VE YATIRIM )?BANKASI\b|\bUNLU MENKUL\b")
# one institution under two names: QNB Finans Yatırım was renamed QNB Yatırım (the review of 1 Dec 2026)
ALIASES = {"A1 CAPITAL YATIRIM MENKUL DEGERLER": "A1 CAPITAL YATIRIM MENKUL DEGERLER",
           "QNB FINANS YATIRIM MENKUL DEGERLER": "QNB YATIRIM MENKUL DEGERLER"}


def norm(title: str | None) -> str:
    s = normalize_name(title or "")
    s = re.sub(r"\b(AS|A S|ANONIM SIRKETI)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIASES.get(s, s)


def main() -> None:
    uni = docs.universe()
    t0 = pd.read_csv(OUT / "offer_wide.csv").set_index("code") if (OUT / "offer_wide.csv").exists() else None
    rows = []
    for _, u in uni.iterrows():
        pub = {}
        for d in docs.index(u.code)["disclosures"]:
            if d["kind"] in ("tssd", "sonuc") and d["kind"] not in pub:
                pub[d["kind"]] = norm(d.get("kapTitle"))
        ts, so = pub.get("tssd", ""), pub.get("sonuc", "")
        b_ts, b_so = bool(BROKER.search(ts)), bool(BROKER.search(so))
        if b_ts:
            lead = ts
            st = "A" if (b_so and so == ts) else ("" if b_so else "B")
        elif b_so:
            lead, st = so, "B"
        else:
            lead, st = "", ""
        rows.append({"code": u.code, "first_day": pd.Timestamp(u.first_day), "lead_manager": lead, "lead_manager__st": st,
                     "tssd_publisher": ts, "sonuc_publisher": so})
    r = pd.DataFrame(rows)
    # t0 of each offer as step 5 sets it (docs.t0: the latest offer document before t1). It no longer comes from the
    # previous build's data set (the review of 1 Dec 2026: the step depended on an earlier output)
    r["t0"] = [docs.t0(c) for c in r.code]
    start = r.first_day.min()
    counts = []
    for _, x in r.iterrows():
        if not x.lead_manager:
            counts.append(None)
            continue
        win = r[(r.lead_manager == x.lead_manager) & (r.first_day < x.t0) & (r.first_day >= x.t0 - pd.Timedelta(days=365))]
        counts.append(len(win))
    r["lead_ipos_365d"] = counts
    r["lead_window_truncated"] = r.t0 - pd.Timedelta(days=365) < start
    r.drop(columns=["first_day"]).to_csv(OUT / "lead_wide.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"lead manager found: {int((r.lead_manager != '').sum())}/{len(r)}; status A {int((r.lead_manager__st == 'A').sum())}, "
          f"B {int((r.lead_manager__st == 'B').sum())}, sale and result announcement name different brokers {int(((r.lead_manager != '') & (r.lead_manager__st == '')).sum())}")
    print(f"distinct lead managers: {r.lead_manager[r.lead_manager != ''].nunique()}; window cut by the start of the data set: {int(r.lead_window_truncated.sum())}")
    print(r.lead_ipos_365d.describe().to_string())


if __name__ == "__main__":
    main()
