"""Step 0e - price reports published as an annex of the prospectus (1 Dec 2026).

25 IPOs have no separate price-report disclosure on KAP; for 14 of them the price report was published as an
annex of the prospectus ("İzahname Ek-6 Fiyat Tespit Raporu", "izahnamesi eki olan Fiyat Tespit Raporu"). Step 0b
had classed those disclosures as "other" annexes and they were never downloaded. This step finds them (summary or
attachment name says "fiyat tespit"), downloads page and attachments (one request at a time, the adaptive client of
step 0c), and links them to the IPO's document list as kind "ftr" with "from_prospectus": true, so that the price
report readers (steps 1 and 4) treat them like any other price report. Only IPOs without a separate price report.

Run: uv run python dataset_v4/s0e_ftr_annex.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import RAW_KAP, V4  # noqa: E402
from dataset_v4.s0_universe import GENERIC_UA  # noqa: E402
from dataset_v4.s0c_prospectus_download import AdaptiveKap  # noqa: E402
from ipostreak import kap  # noqa: E402
from ipostreak.kap import normalize_name  # noqa: E402


def is_price_report(text: str) -> bool:
    s = normalize_name(str(text))
    return bool(re.search(r"FIYAT TESPIT", s)) and not re.search(r"SORUMLULUK BEYANI$", s)


OWN_REPORT = "Aracılık Eden Kuruluş Tarafından Hazırlanan"
STAMP = re.compile(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2}")


def saved_report_meta(page_text: str) -> dict | None:
    """Subject and publication time of a saved KAP page: the price report of the offer's own broker ("Fiyat Tespit
    Raporuna İlişkin Analist Raporu (Halka Arza Aracılık Eden Kuruluş Tarafından Hazırlanan)") -> {"publishDate": the
    page's first time stamp}; another institution's report ("... Dışında Farklı bir Kuruluş ...") or any other page -> None."""
    if OWN_REPORT not in page_text or "Dışında Farklı" in page_text:
        return None
    ts = STAMP.search(page_text)
    return {"publishDate": ts.group(0) if ts else None, "kapTitle": None, "summary": None}


def main() -> None:
    inv = pd.read_csv(V4 / "prospectus_inventory.csv").drop_duplicates("index")
    man = pd.read_csv(V4 / "prospectus_files.csv") if (V4 / "prospectus_files.csv").exists() else pd.DataFrame(columns=["code", "index", "name"])
    noftr = [c for c in docs.universe().code if not any(d["kind"] == "ftr" and not d.get("from_prospectus") for d in docs.index(c)["disclosures"])]
    cand = pd.concat([inv[inv.code.isin(noftr) & inv.summary.map(is_price_report)][["code", "index"]],
                      man[man.code.isin(noftr) & man["name"].map(is_price_report)][["code", "index"]]]).drop_duplicates()
    # price reports published under the subject "Fiyat Tespit Raporuna İlişkin Analist Raporu (Halka Arza Aracılık Eden
    # Kuruluş Tarafından Hazırlanan)", found by step 0f outside the frozen index (MEDTR, ORCAY, IHAAS, KCAER, MANAS).
    # Reports by other institutions ("... Dışında Farklı bir Kuruluş ...") are not the price report and are not used.
    hits_p = V4 / "kap_search_hits.csv"
    meta_x: dict[int, dict] = {}            # publication time etc. of the candidates that are not in the inventory
    if hits_p.exists():
        h = pd.read_csv(hits_p)
        # ... and the price report itself under its own subject, entered by hand from a KAP page (GESAN, whose summary
        # misspells the issuer: "Girişim Elektirik ... Fiyat Tespit Raporu"; source audit of 1 Dec 2026)
        own = h[((h.subject.astype(str).str.contains("Aracılık Eden Kuruluş Tarafından Hazırlanan", regex=False)
                  & ~h.subject.astype(str).str.contains("Dışında", regex=False)) | (h.subject.astype(str).str.strip() == "Fiyat Tespit Raporu"))
                & h.code.isin(noftr)]
        cand = pd.concat([cand, own[["code", "index"]]]).drop_duplicates()
        for r in own.itertuples():
            meta_x[int(r.index)] = {"publishDate": r.publishDate, "kapTitle": r.kapTitle, "summary": r.summary}
    # a price report posted in parts whose summaries do not name the issuer ("Fiyat Tespit Raporu 1- 60", KBORU): a
    # disclosure of the subject "Fiyat Tespit Raporu" in the frozen index that the publisher of the IPO's sale
    # announcement posted between 120 minutes before and 30 minutes after it, linked to no IPO and in no other IPO's
    # window (2 Dec 2026, the same rule as for the prospectus in step 0b)
    kidx = pd.read_csv(V4.parent / "interim" / "kap_index.csv").drop_duplicates("disclosureIndex")
    kidx = kidx[kidx.subject_key == "ftr"].copy()
    kidx["dt"] = pd.to_datetime(kidx.publishDate, format="%d.%m.%Y %H:%M:%S", errors="coerce")
    linked_any = {int(d["index"]) for c in docs.universe().code for d in docs.index(c)["disclosures"]}
    win: dict[int, set[str]] = {}
    for c in docs.universe().code:
        for d in docs.index(c)["disclosures"]:
            ts = docs.publish_ts(d)
            if d["kind"] != "tssd" or not d.get("kapTitle") or pd.isna(ts):
                continue
            w = kidx[(kidx.kapTitle == d["kapTitle"]) & (kidx.dt >= ts - pd.Timedelta(minutes=120)) & (kidx.dt <= ts + pd.Timedelta(minutes=30))]
            for i in w.disclosureIndex:
                win.setdefault(int(i), set()).add(c)
    for i, cs in sorted(win.items()):
        c = next(iter(cs))
        if len(cs) == 1 and c in noftr and i not in linked_any:
            r = kidx[kidx.disclosureIndex == i].iloc[0]
            cand = pd.concat([cand, pd.DataFrame([{"code": c, "index": i}])]).drop_duplicates()
            meta_x[i] = {"publishDate": r.publishDate, "kapTitle": r.kapTitle, "summary": r.summary}
    # the same reports from the KAP pages saved by an earlier run of this step (raw/kap/<CODE>/ftrannex_<idx>.html): the
    # page names the subject and, as its first time stamp, the publication time (equal to KAP's for all 7 pages whose
    # search hit is still on file). A hit can be lost from kap_search_hits.csv: on 1 Dec 2026 02:55 a second search,
    # made only for the IPOs then without any price report, overwrote the file and MEDTR, PNLSN, SUNTK and KCAER lost
    # their price report in the rebuild (step 0f now merges its hits with the earlier ones)
    for code in noftr:
        for hp in sorted((RAW_KAP / code).glob("ftrannex_*.html")):
            m = re.fullmatch(r"ftrannex_(\d+)\.html", hp.name)
            if not m:
                continue
            idx = int(m.group(1))
            meta = saved_report_meta(kap.page_text(hp.read_text(encoding="utf-8")))
            if meta is None:
                continue
            meta_x.setdefault(idx, meta)
            cand = pd.concat([cand, pd.DataFrame([{"code": code, "index": idx}])]).drop_duplicates()
    client = None
    # IPOs still without: open the annexes whose summary says nothing ("İzahname Ek-5", "... ekleri hk.") and look at
    # the names of their attachments (one page request each)
    still = sorted(set(noftr) - set(cand.code))
    extra = []
    for code in still:
        for _, r in inv[(inv.code == code) & inv["class"].isin(["unknown", "other"])].iterrows():
            idx = int(r["index"])
            hp = RAW_KAP / code / f"izahname_{idx}.html"
            if not hp.exists():
                if client is None:
                    client = AdaptiveKap()
                    client.s.headers["User-Agent"] = GENERIC_UA
                try:
                    hp.write_text(client.page(idx), encoding="utf-8")
                except Exception as exc:  # noqa: BLE001
                    print(f"{code} {idx}: {str(exc)[:100]}", flush=True)
                    continue
            if any(is_price_report(a["name"]) for a in kap.attachments(hp.read_text(encoding="utf-8"))):
                extra.append({"code": code, "index": idx})
    if extra:
        cand = pd.concat([cand, pd.DataFrame(extra)]).drop_duplicates()
    print(f"IPOs without a separate price report: {len(noftr)}; price-report annexes found for {cand.code.nunique()}; "
          f"none found for: {', '.join(sorted(set(noftr) - set(cand.code)))}", flush=True)
    linked = 0
    for code, g in cand.groupby("code"):
        entries = []
        for idx in sorted(int(i) for i in g["index"]):
            d = RAW_KAP / code
            hp = d / f"ftrannex_{idx}.html"
            if hp.exists():
                page = hp.read_text(encoding="utf-8")
            else:
                if client is None:
                    client = AdaptiveKap()
                    client.s.headers["User-Agent"] = GENERIC_UA
                page = client.page(idx)
                hp.write_text(page, encoding="utf-8")
                (d / f"ftrannex_{idx}.txt").write_text(kap.page_text(page), encoding="utf-8")
            files = []
            for n, att in enumerate(kap.attachments(page), 1):
                if not str(att["name"]).lower().endswith(".pdf") or (re.search(r"(?i)sorumluluk", att["name"]) and not re.search(r"(?i)rapor", att["name"])):
                    continue
                dest = d / f"ftrannex_{idx}_{n}.pdf"
                if not dest.exists():
                    if client is None:
                        client = AdaptiveKap()
                        client.s.headers["User-Agent"] = GENERIC_UA
                    client.download(att["id"], dest)
                files.append({"n": n, "file": dest.name, "name": att["name"], "bytes": dest.stat().st_size})
            meta = inv.set_index("index").loc[idx].to_dict() if idx in set(inv["index"]) else meta_x.get(idx)
            if meta is None:
                # an annex found through its attachment names: the publication time is the page's first time stamp
                ts = STAMP.search(kap.page_text(page))
                meta = {"publishDate": ts.group(0) if ts else None, "kapTitle": None, "summary": None}
            if files:
                val = {k: (None if pd.isna(meta.get(k)) else meta.get(k)) for k in ("publishDate", "kapTitle", "summary")}
                entries.append({"kind": "ftr", "index": idx, "from_prospectus": True, **val, "files": files})
        p = V4 / "docs" / f"{code}.json"
        js = json.loads(p.read_text(encoding="utf-8"))
        js["disclosures"] = [x for x in js["disclosures"] if not (x["kind"] == "ftr" and x.get("from_prospectus"))] + entries
        p.write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
        linked += len(entries)
        print(f"{code}: {len(entries)} price-report annex disclosure(s), {sum(len(e['files']) for e in entries)} file(s)", flush=True)
    print(f"linked {linked} price-report annexes for {cand.code.nunique()} IPOs")


if __name__ == "__main__":
    main()
