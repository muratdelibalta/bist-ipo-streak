"""Step 0 - corrected IPO universe and document links.

Starts from the frozen universe (data/processed/universe.csv) and the frozen per-IPO document lists
(data/raw/kap/<CODE>/index.json), applies the corrections of data/manual/v4_universe_fixes.csv (entries that are
not offerings are excluded; documents that belong to another company are replaced by the IPO's own, which are
downloaded from KAP when missing) and then checks every linked document: its KAP summary or its first pages must
name the IPO by ticker, by brand, or by the first two words of its name.

Usage:  uv run python dataset_v4/s0_universe.py [--offline]
Output: data/v4/universe_v4.csv, data/v4/docs/<CODE>.json, data/v4/out/doc_link_audit.csv
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4.common import DATA, MANUAL, OUT, RAW_KAP, V4  # noqa: E402

DOCS = V4 / "docs"
GENERIC_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
KNOWN_NAMES = {  # documents that name the issuer differently from the bulletin (checked by hand)
    "ATATP": "ATP TICARI BILGISAYAR", "KIMMR": "ERSAN ALISVERIS",
}


def download(client, code: str, kind: str, index: int, meta: dict, max_files: int) -> dict:
    """Disclosure page and attachments, saved next to the frozen downloads (same naming)."""
    from ipostreak import kap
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
        ext = att["name"].rsplit(".", 1)[-1].lower() if "." in att["name"] else "pdf"
        dest = d / f"{kind}_{index}_{n}.{ext}"
        if not dest.exists():
            client.download(att["id"], dest)
        files.append({"n": n, "file": dest.name, "name": att["name"], "id": att["id"], "bytes": dest.stat().st_size})
    return {"kind": kind, "index": int(index), **meta, "files": files}


def further_documents(u: pd.Series, discs: list[dict], kidx: pd.DataFrame, taken: set[int]) -> list[tuple[str, int]]:
    """Sale announcements and price reports of the same IPO that the frozen pipeline did not link: it kept one
    disclosure per kind, but price reports are often published in several parts and both kinds are sometimes
    published twice (issuer and broker) or revised. A further disclosure is added when it has the same KAP subject,
    was published within four days of the linked one and before the first trading day, and either comes from the
    same publisher with the same summary apart from part numbers, or names the IPO in its summary."""
    from ipostreak.kap import normalize_name
    toks = normalize_name(u.name_bist).split()
    phrase = " ".join(toks[:2])
    open_ts = pd.Timestamp(u.first_day) + pd.Timedelta(hours=9, minutes=55)

    def skeleton(text: str) -> set[str]:
        return {w for w in re.sub(r"\d+", " ", normalize_name(text)).split() if w not in ("BOLUM", "KISIM", "EK", "EKI", "EKLERI", "VE")}

    out = []
    for kind in ("tssd", "ftr"):
        linked = [d for d in discs if d["kind"] == kind]
        if not linked:
            continue
        ref = linked[0]
        ref_ts = pd.to_datetime(ref.get("publishDate"), format="%d.%m.%Y %H:%M:%S", errors="coerce")
        if pd.isna(ref_ts):
            continue
        ref_sk = skeleton(ref.get("summary") or "")
        cand = kidx[(kidx.subject_key == kind) & ((kidx.publish_dt - ref_ts).abs() <= pd.Timedelta(days=4)) & (kidx.publish_dt < open_ts)]
        for i, r in cand.iterrows():
            if i in taken or any(d["index"] == i for d in discs):
                continue
            summ = normalize_name(str(r.summary) if pd.notna(r.summary) else "")
            sk = skeleton(str(r.summary) if pd.notna(r.summary) else "")
            same = r.kapTitle == ref.get("kapTitle") and len(ref_sk) >= 2 and len(sk & ref_sk) >= 0.7 * max(len(sk), len(ref_sk))
            named = bool(re.search(rf"\b{u.code}\b", summ)) or (len(toks) >= 2 and bool(re.search(rf"\b{re.escape(phrase)}\b", summ)))
            if same or named:
                out.append((kind, int(i)))
    return out


def local_entry(code: str, kind: str, index: int) -> dict:
    """A disclosure that is on disk (downloaded by the frozen pipeline) but was dropped from its index, rebuilt from
    the saved page: publication time and summary from the page text, attachments from the files next to it."""
    d = RAW_KAP / code
    txt = (d / f"{kind}_{index}.txt").read_text(encoding="utf-8")
    when = re.search(r"Gönderim Tarihi\s+(\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2})", txt)
    summ = re.search(r"Özet Bilgi\s+(.+)", txt)
    files = [{"n": k + 1, "file": f.name, "name": f.name, "id": "", "bytes": f.stat().st_size}
             for k, f in enumerate(sorted(d.glob(f"{kind}_{index}_*.pdf")))]
    return {"kind": kind, "index": int(index), "publishDate": when.group(1) if when else None, "kapTitle": None, "stockCodes": None,
            "summary": summ.group(1).strip()[:200] if summ else "", "subject": "Özel Durum Açıklaması (Genel)", "files": files, "recovered": True}


def names_ipo(code: str, name_bist: str, disc: dict) -> bool:
    from ipostreak.kap import normalize_name
    toks = normalize_name(name_bist).split()
    phrase, brand = " ".join(toks[:2]), toks[0]
    summ = normalize_name(f"{disc.get('summary') or ''} {disc.get('kapTitle') or ''}")
    text = ""
    for f in disc.get("files", []):
        p = DATA / "ocr" / code / (f["file"].rsplit(".", 1)[0] + ".txt")
        if p.exists():
            text += p.read_text(encoding="utf-8", errors="ignore")[:6000]
    hay = summ + " " + (disc.get("stockCodes") or "").upper() + " " + normalize_name(text)
    if re.search(rf"\b{code}\b", hay) or re.search(rf"\b{re.escape(phrase)}\b", hay):
        return True
    if len(brand) >= 4 and re.search(rf"\b{re.escape(brand)}", hay):
        return True
    return code in KNOWN_NAMES and KNOWN_NAMES[code] in hay


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="do not download; fail if a re-linked document is missing")
    args = ap.parse_args()
    DOCS.mkdir(parents=True, exist_ok=True)
    uni = pd.read_csv(DATA / "processed" / "universe.csv")
    fixes = pd.read_csv(MANUAL / "v4_universe_fixes.csv", dtype={"index": "Int64"})
    excluded = set(fixes[fixes.action == "exclude"].code)
    relink = fixes[fixes.action == "relink"]
    add_local = fixes[fixes.action == "add_local"]
    kidx = pd.read_csv(DATA / "interim" / "kap_index.csv").drop_duplicates("disclosureIndex").set_index("disclosureIndex")
    kidx["publish_dt"] = pd.to_datetime(kidx.publishDate, format="%d.%m.%Y %H:%M:%S", errors="coerce")
    # disclosures already linked to some IPO (after the corrections) cannot be claimed by another one
    taken: set[int] = set()
    for _, u in uni.iterrows():
        pp = RAW_KAP / u.code / "index.json"
        if u.code not in excluded and pp.exists():
            taken |= {int(d["index"]) for d in json.loads(pp.read_text(encoding="utf-8"))["disclosures"]}
    taken |= {int(x) for x in relink["index"].dropna()}
    n_further = 0
    client = None
    audit = []
    for _, u in uni.iterrows():
        if u.code in excluded:
            continue
        p = RAW_KAP / u.code / "index.json"
        discs = json.loads(p.read_text(encoding="utf-8"))["disclosures"] if p.exists() else []
        for _, fx in relink[relink.code == u.code].iterrows():
            discs = [d for d in discs if d["kind"] != fx.kind]          # the frozen link of this kind was wrong
            if pd.isna(fx["index"]):
                continue
            i = int(fx["index"])
            meta = {k: (None if pd.isna(v) else v) for k, v in kidx.loc[i].to_dict().items()
                    if k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
            have = (RAW_KAP / u.code / f"{fx.kind}_{i}.html").exists()
            if not have and args.offline:
                raise SystemExit(f"{u.code}: document {fx.kind} {i} not downloaded (run without --offline)")
            if client is None and not have:
                from ipostreak import kap
                client = kap.KapClient()
                client.s.headers["User-Agent"] = GENERIC_UA
            if client is None:      # all files already on disk: rebuild the entry without network
                from ipostreak import kap as _kap

                class _Disk:
                    def page(self, index):
                        raise RuntimeError("page not on disk")

                    def download(self, fid, dest):
                        raise SystemExit(f"{u.code}: attachment {dest.name} missing (run without --offline)")
                discs.append(download(_Disk(), u.code, fx.kind, i, meta, 2 if fx.kind == "izahname" else 4))
            else:
                discs.append(download(client, u.code, fx.kind, i, meta, 2 if fx.kind == "izahname" else 4))
        for _, fx in add_local[add_local.code == u.code].iterrows():
            if not any(d["kind"] == fx.kind and d["index"] == int(fx["index"]) for d in discs):
                discs.append(local_entry(u.code, fx.kind, int(fx["index"])))
        for kind, i in further_documents(u, discs, kidx, taken):
            meta = {k: (None if pd.isna(v) else v) for k, v in kidx.loc[i].to_dict().items()
                    if k in ("publishDate", "kapTitle", "stockCodes", "summary", "subject")}
            have = (RAW_KAP / u.code / f"{kind}_{i}.html").exists()
            if not have and args.offline:
                raise SystemExit(f"{u.code}: further document {kind} {i} not downloaded (run without --offline)")
            if client is None and not have:
                from ipostreak import kap
                client = kap.KapClient()
                client.s.headers["User-Agent"] = GENERIC_UA
            try:
                entry = download(client, u.code, kind, i, meta, 4)
            except Exception as exc:
                print(f"{u.code}: further document {kind} {i} failed: {str(exc)[:120]}", flush=True)
                continue
            entry["further"] = True
            discs.append(entry)
            n_further += 1
            if n_further % 10 == 0:
                print(f"further documents: {n_further} ({u.code})", flush=True)
        (DOCS / f"{u.code}.json").write_text(json.dumps({"code": u.code, "disclosures": discs}, ensure_ascii=False, indent=1), encoding="utf-8")
        for d in discs:
            if d["kind"] != "birincil":
                audit.append({"code": u.code, "kind": d["kind"], "index": d["index"], "publishDate": d.get("publishDate"),
                              "names_ipo": names_ipo(u.code, u.name_bist, d) or bool(d.get("further")),
                              "further": bool(d.get("further")), "summary": (d.get("summary") or "")[:100]})
    out = uni[~uni.code.isin(excluded)].copy()
    out.to_csv(V4 / "universe_v4.csv", index=False, encoding="utf-8")
    a = pd.DataFrame(audit)
    a.to_csv(OUT / "doc_link_audit.csv", index=False, encoding="utf-8")
    bad = a[~a.names_ipo]
    print(f"further sale announcements / price-report parts added: {n_further}")
    print(f"universe v4: {len(out)} IPOs ({len(excluded)} excluded: {sorted(excluded)}); documents checked: {len(a)}; "
          f"not naming their IPO: {len(bad)}")
    if len(bad):
        print(bad.to_string(index=False))


if __name__ == "__main__":
    main()
