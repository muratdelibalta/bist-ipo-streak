"""Step 7 — structured fields from the document texts (pattern-based, with evidence snippets).

For every IPO the texts of the sale announcement, result announcement and price report are parsed with
``ipostreak.parse``. Each value keeps its evidence snippet and a confidence tag. Manual corrections live in
``data/manual/field_overrides.csv`` (code, field, value, source, note) and take precedence.

Usage:
    uv run python scripts/07_extract_fields.py
Outputs: data/interim/fields_long.csv (one row per code x field, with evidence)
         data/interim/fields_wide.csv (one row per code)
         results/field_coverage.md    (share of IPOs with each field found, by year)
"""

from __future__ import annotations

import json
import logging

import pandas as pd

from ipostreak import parse
from ipostreak.universe import link_score
from ipostreak.paths import DATA, INTERIM, LOGS, OCR, PROCESSED, RAW_KAP, RESULTS

PARSERS = {"tssd": parse.parse_sale_announcement, "sonuc": parse.parse_results, "ftr": parse.parse_price_report,
           "birincil": parse.parse_primary_market}  # prospectuses: timestamps only (financials from price reports)
# which document wins when several give the same field (first = preferred)
PRIORITY = {"price": ["birincil", "tssd", "sonuc"], "shares_offered_nominal": ["birincil", "tssd", "sonuc"],
            "sale_method_text": ["birincil", "tssd", "sonuc"],
            "subscription_dates_text": ["sonuc", "tssd"]}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(LOGS / "07_extract_fields.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    uni = pd.read_csv(PROCESSED / "universe.csv")
    rows, rejected = [], []
    for _, u in uni.iterrows():
        d = RAW_KAP / u.code
        idx_path = d / "index.json"
        if not idx_path.exists():
            continue
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        texts: dict[str, str] = {}

        def ts(disc):
            return pd.to_datetime(disc.get("publishDate"), format="%d.%m.%Y %H:%M:%S", errors="coerce")
        # result announcements: keep a document only if its own text names this IPO (brokers occasionally attach
        # another issuer's file and correct it minutes later); t1 = publication time of the first valid one
        valid_results = []
        for disc in sorted([x for x in idx["disclosures"] if x["kind"] == "sonuc"], key=ts):
            body = "\n".join((OCR / u.code / (f["file"].rsplit(".", 1)[0] + ".txt")).read_text(encoding="utf-8")
                             for f in disc["files"] if (OCR / u.code / (f["file"].rsplit(".", 1)[0] + ".txt")).exists())
            page_txt = d / f"sonuc_{disc['index']}.txt"
            head = (body[:4000] if body.strip() else (page_txt.read_text(encoding="utf-8")[:20000] if page_txt.exists() else ""))
            if link_score(u.code, u.name_bist, head) >= 0.5:
                valid_results.append(disc)
            else:
                rejected.append({"code": u.code, "index": disc["index"], "publishDate": disc.get("publishDate"),
                                 "reason": "document text does not name the IPO"})
        t1_doc = ts(valid_results[0]) if valid_results else pd.NaT
        if pd.notna(t1_doc):
            rows.append({"code": u.code, "doc": "meta", "field": "t1_document_ts", "value": t1_doc.isoformat(),
                         "evidence": str(valid_results[0]["index"]), "confidence": "high"})
        for disc in idx["disclosures"]:
            kind = disc["kind"]
            if kind not in PARSERS:
                continue
            if kind == "sonuc" and (not valid_results or disc["index"] != valid_results[0]["index"]):
                continue  # v3: only the first valid result announcement is parsed, because its publication time is t1;
                # later announcements (corrections, supplements) are not t1 information
            if kind != "sonuc" and pd.notna(t1_doc) and pd.notna(ts(disc)) and ts(disc) >= t1_doc:
                continue  # an offer document published after the result announcement is not t0 information
            chunks = []
            # the disclosure page text itself (results are often in the ÖDA body) + attachments
            page_txt = d / f"{kind}_{disc['index']}.txt"
            if page_txt.exists() and kind in ("sonuc", "birincil"):
                chunks.append(page_txt.read_text(encoding="utf-8"))
            for f in disc["files"]:
                t = OCR / u.code / (f["file"].rsplit(".", 1)[0] + ".txt")
                if t.exists():
                    chunks.append(t.read_text(encoding="utf-8"))
            if chunks:
                texts[kind] = texts.get(kind, "") + "\n".join(chunks)
        for kind, text in texts.items():
            try:
                fields = PARSERS[kind](text)
            except Exception as exc:
                logging.error("%s %s parse error: %s", u.code, kind, exc)
                continue
            rows.extend(parse.to_rows(u.code, kind, fields))
    pd.DataFrame(rejected).to_csv(RESULTS / "result_doc_content_check.csv", index=False, encoding="utf-8")
    logging.info("result documents rejected by the content check: %d", len(rejected))
    long = pd.DataFrame(rows)
    long.to_csv(INTERIM / "fields_long.csv", index=False, encoding="utf-8")

    # wide table with document priority and manual overrides
    wide = {}
    for code, g in long.groupby("code"):
        rec = {"code": code}
        for field, gg in g.groupby("field"):
            order = PRIORITY.get(field, ["sonuc", "tssd", "ftr", "birincil"])
            gg = gg.assign(rank=gg.doc.apply(lambda k: order.index(k) if k in order else 99)).sort_values("rank")
            rec[field] = gg.iloc[0].value
            rec[f"{field}__src"] = gg.iloc[0].doc
        wide[code] = rec
    wide = pd.DataFrame(list(wide.values()))
    man = DATA / "manual" / "field_overrides.csv"
    if man.exists():
        ov = pd.read_csv(man, dtype=str).fillna("")
        for _, r in ov.iterrows():
            if r.code not in set(wide.code):
                wide = pd.concat([wide, pd.DataFrame([{"code": r.code}])], ignore_index=True)
            wide.loc[wide.code == r.code, r.field] = r.value
            wide.loc[wide.code == r.code, f"{r.field}__src"] = f"manual:{r.source}"
    wide = uni[["code", "first_day"]].merge(wide, on="code", how="left")
    wide.to_csv(INTERIM / "fields_wide.csv", index=False, encoding="utf-8")

    # coverage report
    wide["year"] = wide.first_day.str[:4]
    fields = [c for c in wide.columns if not c.endswith("__src") and c not in ("code", "first_day", "year")]
    cov = wide.groupby("year")[fields].apply(lambda g: g.notna().mean().round(2)).T
    lines = ["# Field coverage by listing year (share of IPOs with a parsed value)", "", cov.to_markdown()]
    (RESULTS / "field_coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    logging.info("fields: %d long rows, %d IPOs; coverage written", len(long), wide.code.nunique())


if __name__ == "__main__":
    main()
