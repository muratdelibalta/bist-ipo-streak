"""Every sale announcement (tssd) and price report (ftr) of the KAP index that no IPO of the universe links to.
A real IPO publishes at least one of them, so an unlinked one may point to a missing IPO. Local files only."""
import glob
import json
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
idx = pd.read_csv("data/interim/kap_index.csv", parse_dates=["publish_ts"], on_bad_lines="skip", engine="python")
off = idx[idx.subject_key.isin(["tssd", "ftr"])].copy()
off = off[off.publish_ts >= "2020-11-01"]
linked = set()
for p in glob.glob("data/raw/kap/*/index.json"):
    for d in json.load(open(p, encoding="utf-8")).get("disclosures", []):
        linked.add(int(d["index"]))
for p in glob.glob("data/v4/docs/*.json"):
    j = json.load(open(p, encoding="utf-8"))
    for d in j.get("disclosures", []):
        if "index" in d:
            linked.add(int(d["index"]))
u = pd.read_csv("data/processed/universe.csv")
for c in ("tssd_index", "ftr_index", "izahname_index"):
    linked |= set(u[c].dropna().astype(int))
un = off[~off.disclosureIndex.astype(int).isin(linked)].sort_values("publish_ts")
print("tssd+ftr in the index:", len(off), "| linked to an IPO:", int(off.disclosureIndex.astype(int).isin(linked).sum()), "| unlinked:", len(un))
for r in un.itertuples():
    print(f"{r.subject_key:4s} {r.disclosureIndex} {r.publish_ts:%Y-%m-%d} | {str(r.kapTitle)[:38]:38s} | {str(r.stockCodes)[:14]:14s} | {str(r.summary)[:120]}")
