"""Step 5 — download the offering documents of every IPO in the universe from KAP.

For each IPO: the sale announcement (tssd), the price determination report (ftr), the Borsa Istanbul
primary-market announcement (birincil, when sold on the exchange), the main prospectus document
(izahname; annexes such as legal or valuation reports are skipped) and the IPO result announcement
("halka arz sonuçları", a special disclosure published by the lead broker or the issuer between the end
of the subscription period and the first trading day). Every disclosure page is saved as HTML + text and
every attachment as a file under data/raw/kap/<CODE>/, with an ``index.json`` describing them.

Usage:
    uv run python scripts/05_kap_download_docs.py [--codes HRKET,ISKPL] [--skip-prospectus]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import timedelta

import pandas as pd

from ipostreak import kap
from ipostreak.paths import INTERIM, LOGS, PROCESSED, RAW_KAP

STRONG = 0.5  # minimum link score (brand token present and half of the distinctive words; ticker = 1.0)


def result_match(code: str, name_bist: str, x: dict) -> float:
    """Link score between a disclosure header (publisher title + summary + stock codes) and an IPO."""
    from ipostreak.universe import link_score
    return link_score(code, name_bist, f"{x.get('kapTitle') or ''} {x.get('summary') or ''}", x.get("stockCodes") or "")


RESULT_RE = re.compile(r"sonu[cç]|tahsis|dağıtım|dagitim", re.I)
IPO_RE = re.compile(r"halka\s+arz", re.I)
NOT_RESULT_RE = re.compile(r"ihale|oturum|finansal\s+sonu|se[cç]im\s+sonu|faaliyet\s+sonu|de[gğ]erleme\s+sonu|onay", re.I)


def is_result_summary(summary: str) -> bool:
    s = summary or ""
    return bool(RESULT_RE.search(s) and IPO_RE.search(s) and not NOT_RESULT_RE.search(s))


def related_codes(page_html: str) -> list[str]:
    """Tickers listed under 'İlgili Şirketler / Related Companies [CODE, ...]' on a structured disclosure page."""
    m = re.search(r"Related Companies\s*\[([^\]]*)\]", kap.page_text(page_html))
    return [c.strip().upper() for c in m.group(1).split(",")] if m and m.group(1).strip() else []
ANNEX_RE = re.compile(r"\bek[-\s]?\d|hukuk[cç]u|de[gğ]erleme raporu|sorumluluk beyan|kat[ıi]l[ıi]m finans|ihra[cç][cç]ı bilgi|arac[ıi] notu|özet|ozet", re.I)


def save_disclosure(client: kap.KapClient, code: str, index: int, kind: str, meta: dict, max_files: int = 4) -> dict:
    d = RAW_KAP / code
    d.mkdir(parents=True, exist_ok=True)
    html_path = d / f"{kind}_{index}.html"
    if html_path.exists():
        page = html_path.read_text(encoding="utf-8")
    else:
        page = client.page(index)
        html_path.write_text(page, encoding="utf-8")
        (d / f"{kind}_{index}.txt").write_text(kap.page_text(page), encoding="utf-8")
    files = []
    for n, att in enumerate(kap.attachments(page)[:max_files], 1):
        ext = (att["name"].rsplit(".", 1)[-1].lower() if "." in att["name"] else "pdf")
        dest = d / f"{kind}_{index}_{n}.{ext}"
        if not dest.exists():
            size = client.download(att["id"], dest)
            logging.info("  %s %s att %d: %s (%d bytes)", code, kind, n, att["name"], size)
        files.append({"n": n, "file": dest.name, "name": att["name"], "id": att["id"], "bytes": dest.stat().st_size})
    return {"kind": kind, "index": int(index), **meta, "files": files}


def find_result_disclosures(client: kap.KapClient, row: pd.Series) -> list[dict]:
    """ÖDAs that announce the IPO results, published shortly before the first trading day."""
    first_day = pd.Timestamp(row.first_day)
    lo, hi = (first_day - timedelta(days=21)).date(), first_day.date()
    hits = []
    for member_type in ("IGS", "YK"):
        try:
            odas = client.query(lo, hi, ["oda"], member_type=member_type)
        except Exception as exc:
            logging.warning("%s ÖDA query (%s) failed: %s", row.code, member_type, exc)
            continue
        for x in odas:
            if result_match(row.code, row.name_bist, x) >= STRONG and is_result_summary(x.get("summary") or ""):
                hits.append(x)
    seen, out = set(), []
    for x in sorted(hits, key=lambda x: x["publishDate"]):
        if x["disclosureIndex"] not in seen:
            seen.add(x["disclosureIndex"])
            out.append(x)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="", help="comma-separated subset of tickers")
    ap.add_argument("--validate-only", action="store_true", help="only re-check result-announcement links (no network)")
    ap.add_argument("--skip-prospectus", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "05_kap_download.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    uni = pd.read_csv(PROCESSED / "universe.csv")
    if args.validate_only:
        validate_result_documents(uni)
        return
    idx = pd.read_csv(INTERIM / "kap_index.csv")
    idx_by = idx.set_index("disclosureIndex")
    if args.codes:
        uni = uni[uni.code.isin(args.codes.split(","))]
    client = kap.KapClient()

    # Borsa Istanbul primary-market announcements are structured pages that name the ticker under
    # "Related Companies"; map each one to its IPO once (68 pages).
    birincil_map: dict[str, list[dict]] = {}
    bmap_path = RAW_KAP / "index" / "birincil_codes.json"
    cached = json.loads(bmap_path.read_text(encoding="utf-8")) if bmap_path.exists() else {}
    for _, b in idx[idx.subject_key == "birincil"].iterrows():
        key = str(int(b.disclosureIndex))
        if key not in cached:
            try:
                cached[key] = related_codes(client.page(int(b.disclosureIndex)))
            except Exception as exc:
                logging.warning("birincil %s: %s", key, exc)
                continue
        for code in cached[key]:
            birincil_map.setdefault(code, []).append({"index": int(key), "publishDate": b.publishDate})
    bmap_path.write_text(json.dumps(cached, indent=0), encoding="utf-8")
    sonuc_forms = idx[idx.subject_key == "sonuc_form"]

    for _, row in uni.iterrows():
        d = RAW_KAP / row.code
        index_path = d / "index.json"
        done = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {"code": row.code, "disclosures": []}
        # drop result documents matched by the earlier, looser rule (tender sessions, financial results, ...)
        done["disclosures"] = [x for x in done["disclosures"]
                               if x["kind"] != "sonuc" or is_result_summary(x.get("summary") or "")]
        have = {(x["kind"], x["index"]) for x in done["disclosures"]}
        first_day = pd.Timestamp(row.first_day)
        # structured primary-market announcement(s) for this ticker, published before listing
        for b in birincil_map.get(row.code, []):
            ts = pd.to_datetime(b["publishDate"], format="%d.%m.%Y %H:%M:%S")
            if ts < first_day and ("birincil", b["index"]) not in have:
                meta = idx_by.loc[b["index"]].to_dict() if b["index"] in idx_by.index else {}
                meta = {k: (None if pd.isna(v) else v) for k, v in meta.items() if k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
                done["disclosures"].append(save_disclosure(client, row.code, b["index"], "birincil", meta))
                have.add(("birincil", b["index"]))
        # structured 'Halka Arz Sonuçları' forms (2026 onwards)
        for _, f in sonuc_forms.iterrows():
            ts = pd.to_datetime(f.publishDate, format="%d.%m.%Y %H:%M:%S")
            if not (first_day - pd.Timedelta(days=21) <= ts < first_day):
                continue
            text = f"{f.kapTitle} {f.summary}"
            if (row.code in str(f.summary).upper() or kap.mentions(text, row.name_bist)) and ("sonuc", int(f.disclosureIndex)) not in have:
                meta = {k: (None if pd.isna(f[k]) else f[k]) for k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
                done["disclosures"].append(save_disclosure(client, row.code, int(f.disclosureIndex), "sonuc", meta))
                have.add(("sonuc", int(f.disclosureIndex)))
        logging.info("%s (%s, first day %s)", row.code, row.name_bist, row.first_day)
        kinds = [("tssd", row.get("tssd_index")), ("ftr", row.get("ftr_index")), ("birincil", row.get("birincil_index"))]
        if not args.skip_prospectus:
            kinds.append(("izahname", row.get("izahname_index")))
        for kind, index in kinds:
            if pd.isna(index) or (kind, int(index)) in have:
                continue
            meta = idx_by.loc[int(index)].to_dict() if int(index) in idx_by.index else {}
            meta = {k: (None if pd.isna(v) else v) for k, v in meta.items() if k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
            try:
                done["disclosures"].append(save_disclosure(client, row.code, int(index), kind, meta,
                                                           max_files=(2 if kind == "izahname" else 4)))
            except Exception as exc:
                logging.error("%s %s %s failed: %s", row.code, kind, index, exc)
        if not any(x["kind"] == "sonuc" for x in done["disclosures"]):
            for x in find_result_disclosures(client, row):
                meta = {k: x.get(k) for k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
                try:
                    done["disclosures"].append(save_disclosure(client, row.code, int(x["disclosureIndex"]), "sonuc", meta))
                except Exception as exc:
                    logging.error("%s sonuc %s failed: %s", row.code, x["disclosureIndex"], exc)
        d.mkdir(parents=True, exist_ok=True)
        index_path.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    validate_result_documents(uni)
    logging.info("done")


def validate_result_documents(uni: pd.DataFrame) -> None:
    """Keep a result announcement for an IPO only if (a) it is strongly linked to the IPO (ticker, or distinctive name
    tokens), (b) it was published after the IPO's own first offer document and before its first trading day, and
    (c) no other IPO has a stronger claim on the same disclosure. Rejected entries are moved to
    ``rejected_results`` in index.json (files stay on disk) and listed in results/result_doc_validation.csv."""
    from ipostreak.paths import RESULTS
    names = uni.set_index("code").name_bist.to_dict()
    from ipostreak.paths import DATA
    ov_path = DATA / "manual" / "result_overrides.csv"
    manual = {}
    if ov_path.exists():
        ov = pd.read_csv(ov_path, dtype={"code": str})
        manual = {(r.code, int(r["index"])): r.decision for _, r in ov.iterrows()}
    first_days = uni.set_index("code").first_day.map(pd.Timestamp).to_dict()
    claims, rows, indices = {}, [], {}
    for code in uni.code:
        p = RAW_KAP / code / "index.json"
        if not p.exists():
            continue
        idx = json.loads(p.read_text(encoding="utf-8"))
        indices[code] = idx
        offer_ts = [pd.to_datetime(x["publishDate"], format="%d.%m.%Y %H:%M:%S") for x in idx["disclosures"]
                    if x["kind"] in ("tssd", "ftr", "izahname", "birincil") and x.get("publishDate")]
        first_offer = min(offer_ts) if offer_ts else first_days[code] - pd.Timedelta(days=75)
        listing_open = first_days[code] + pd.Timedelta(hours=9, minutes=55)
        for x in [x for x in idx["disclosures"] + idx.get("rejected_results", []) if x["kind"] == "sonuc"]:
            ts = pd.to_datetime(x.get("publishDate"), format="%d.%m.%Y %H:%M:%S", errors="coerce")
            score = result_match(code, names[code], x)
            if manual.get((code, int(x["index"]))) == "accept":
                score = 1.0
            elif manual.get((code, int(x["index"]))) == "reject":
                score = 0.0
            ok_time = pd.notna(ts) and first_offer <= ts < listing_open
            ok_text = is_result_summary(x.get("summary") or "") or "sonu" in str(x.get("subject") or "").lower()
            rows.append({"code": code, "index": x["index"], "publish": ts, "score": score, "ok_time": ok_time,
                         "ok_text": ok_text, "summary": (x.get("summary") or "")[:90]})
            if score >= STRONG and ok_time and ok_text:
                claims.setdefault(x["index"], []).append((score, -abs((first_days[code] - ts).days), code))
    owner = {i: max(c)[2] for i, c in claims.items()}
    df = pd.DataFrame(rows)
    df["kept"] = df.apply(lambda r: owner.get(r["index"]) == r.code, axis=1) if len(df) else []
    df.to_csv(RESULTS / "result_doc_validation.csv", index=False, encoding="utf-8")
    for code, idx in indices.items():
        allx = idx["disclosures"] + idx.get("rejected_results", [])
        keep = [x for x in allx if x["kind"] != "sonuc" or owner.get(x["index"]) == code]
        rej = [x for x in allx if x["kind"] == "sonuc" and owner.get(x["index"]) != code]
        seen, uniq = set(), []
        for x in keep:
            if (x["kind"], x["index"]) not in seen:
                seen.add((x["kind"], x["index"]))
                uniq.append(x)
        idx["disclosures"], idx["rejected_results"] = uniq, rej
        (RAW_KAP / code / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    logging.info("result documents: %d candidate links, %d kept, %d rejected", len(df), int(df.kept.sum()) if len(df) else 0,
                 int((~df.kept).sum()) if len(df) else 0)


if __name__ == "__main__":
    main()
