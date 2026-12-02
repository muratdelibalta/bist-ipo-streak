"""Step 0d - link the audited financial statements of each prospectus to the IPO's document list (30 Nov 2026).

Adds one disclosure of kind "bdr" (bağımsız denetim raporu) per downloaded prospectus disclosure whose attachments are
financial statements or audit reports (step 0c, data/v4/prospectus_files.csv) to data/v4/docs/<CODE>.json. Entries
of kind "bdr" written before are replaced, so the step can be repeated. Nothing else in the lists changes.

Run: uv run python dataset_v4/s0d_link_bdr.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4.common import RAW_KAP, V4  # noqa: E402


# day.month.year, year-month ("2021-6", "2023-03": interim reports of KIMMR and REEDR, 1 Dec 2026; read as the
# year's end before, so both were dropped as later than the listing), or a year alone (its 31 December)
DATE = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](20\d{2})|(?<!\d)(20[12]\d)[./-](\d{1,2})(?!\d)|(?<!\d)(20[12]\d)(?!\d)")


def dates_of(text: str) -> list[pd.Timestamp]:
    out = []
    for m in DATE.finditer(text or ""):
        if m.group(3):
            mo, y = int(m.group(2)), int(m.group(3))
            if 1 <= mo <= 12:
                out.append(pd.Timestamp(y, mo, 1) + pd.offsets.MonthEnd(0))
        elif m.group(4):
            y, mo = int(m.group(4)), int(m.group(5))
            out.append(pd.Timestamp(y, mo, 1) + pd.offsets.MonthEnd(0) if 1 <= mo <= 12 else pd.Timestamp(y, 12, 31))
        else:
            out.append(pd.Timestamp(int(m.group(6)), 12, 31))
    return out


def wanted(first_day: pd.Timestamp, text: str) -> bool:
    """A report is read when it carries no date in its name, or a period end within the 16 months before the listing
    (the last fiscal year and the last interim period; older years are in the comparative columns of those)."""
    ds = dates_of(text)
    return not ds or any(first_day - pd.DateOffset(months=16) <= d < first_day for d in ds)


def main() -> None:
    man = pd.read_csv(V4 / "prospectus_files.csv")
    inv = pd.read_csv(V4 / "prospectus_inventory.csv").drop_duplicates("index").set_index("index")
    # only what the inventory holds for the IPO: a file downloaded under an earlier, wider name match is not linked
    # (TRILC: Türkiye İş Bankası's and VakıfBank's debt prospectuses, 1 Dec 2026)
    pairs = set(zip(pd.read_csv(V4 / "prospectus_inventory.csv").code, pd.read_csv(V4 / "prospectus_inventory.csv")["index"].astype(int)))
    man = man[[(c, int(i)) in pairs for c, i in zip(man.code, man["index"])]]
    first = pd.read_csv(V4 / "universe_v4.csv", parse_dates=["first_day"]).set_index("code").first_day
    fin = man[man.fin_name.astype(bool) & man.file.notna() & (man.file.astype(str) != "")]
    fin = fin[fin.file.astype(str).str.lower().str.endswith(".pdf")].copy()
    fin["text"] = fin.apply(lambda r: f"{r['name']} {inv.at[r['index'], 'summary'] if r['index'] in inv.index else ''}", axis=1)
    fin["keep"] = fin.apply(lambda r: r.code in first.index and wanted(first[r.code], r.text), axis=1)
    norm = fin.text.map(lambda t: str(t).upper().replace("İ", "I"))
    # "Konsolide Olmayan" (solo) also contains the word: it is not consolidated (1 Dec 2026, LXGYO)
    fin["consolidated"] = norm.str.contains("KONSOLIDE") & ~norm.str.contains("KONSOLIDE OLMAYAN")
    fin["solo"] = norm.str.contains(r"SOLO|BIREYSEL|KONSOLIDE OLMAYAN")
    has_cons = fin[fin.consolidated & ~fin.solo].groupby("code").size()
    fin.loc[fin.code.isin(has_cons.index) & fin.solo & ~fin.consolidated, "keep"] = False
    fin.drop(columns=["text"]).to_csv(V4 / "bdr_selection.csv", index=False)
    print(f"audit-report files: {len(fin)}; read: {int(fin.keep.sum())} (older periods and solo reports beside a consolidated one left out)")
    fin = fin[fin.keep]
    n_ipo = n_disc = n_files = 0
    for code, g in fin.groupby("code"):
        p = V4 / "docs" / f"{code}.json"
        if not p.exists():
            continue
        js = json.loads(p.read_text(encoding="utf-8"))
        js["disclosures"] = [d for d in js["disclosures"] if d["kind"] != "bdr"]
        for idx, h in g.groupby("index"):
            meta = inv.loc[idx] if idx in inv.index else None
            files = [{"n": int(r.n), "file": r.file, "name": r["name"], "bytes": int(r.bytes)} for _, r in h.iterrows()
                     if (RAW_KAP / code / r.file).exists()]
            if not files:
                continue
            js["disclosures"].append({"kind": "bdr", "index": int(idx),
                                      "publishDate": None if meta is None else meta.publishDate,
                                      "kapTitle": None if meta is None else meta.kapTitle,
                                      "summary": None if meta is None else meta.summary,
                                      "subject": None if meta is None else meta.subject, "files": files})
            n_disc += 1
            n_files += len(files)
        p.write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
        n_ipo += 1
    print(f"linked {n_files} audit-report files in {n_disc} disclosures to {n_ipo} IPOs")
    # the main text of the prospectus beyond its first part (downloaded with --main-last), kind "izahm": the offer
    # terms, price stabilisation (item 26) and the use of proceeds (item 28) are read from it (step 3d)
    # ... and the fund-use report annexes, whatever the class of their disclosure (2 Dec 2026)
    fund = man["name"].astype(str).str.upper().str.replace("İ", "I").str.contains(r"FON\w*\s*KULLANIM|GELIR\w*\s*KULLANIM\s*YER", regex=True)
    main_parts = man[((man["class"] == "main") | fund) & man.file.notna() & (man.file.astype(str).str.lower().str.endswith(".pdf"))]
    n_m = 0
    for code in sorted(set(main_parts.code) | {p.stem for p in (V4 / "docs").glob("*.json")}):
        p = V4 / "docs" / f"{code}.json"
        if not p.exists():
            continue
        js = json.loads(p.read_text(encoding="utf-8"))
        before = len(js["disclosures"])
        js["disclosures"] = [d for d in js["disclosures"] if d["kind"] != "izahm" and not d.get("from_prospectus_subject")]
        linked_iz = {d["index"] for d in js["disclosures"] if d["kind"] == "izahname"}
        has_tssd = any(d["kind"] == "tssd" for d in js["disclosures"])
        for idx, h in main_parts[main_parts.code == code].groupby("index"):
            if int(idx) in linked_iz:
                continue
            files = [{"n": int(r.n), "file": r.file, "name": r["name"], "bytes": int(r.bytes)} for _, r in h.iterrows()
                     if (RAW_KAP / code / r.file).exists()]
            if files:
                meta = inv.loc[idx] if idx in inv.index else None
                summ = "" if meta is None else str(meta.summary or "")
                # the sale announcement published under the prospectus' subject (1 Dec 2026: BOBET, CEMZY, EGEGY, EGEPO,
                # EKIM, KIMMR, KTSKR had none of their own): linked as the sale announcement when the IPO has none
                if not has_tssd and re.search(r"(?i)tasarruf\s*sahiplerine\s*sat[ıi][şs]\s*duyuru", summ):
                    js["disclosures"].append({"kind": "tssd", "index": int(idx), "publishDate": meta.publishDate, "kapTitle": meta.kapTitle,
                                              "summary": summ, "from_prospectus_subject": True, "files": files})
                    continue
                js["disclosures"].append({"kind": "izahm", "index": int(idx), "publishDate": None if meta is None else meta.publishDate,
                                          "summary": None if meta is None else meta.summary, "files": files})
                n_m += len(files)
        if len(js["disclosures"]) != before or n_m:
            p.write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"linked {n_m} files of the prospectus main text (kind izahm)")


if __name__ == "__main__":
    main()
