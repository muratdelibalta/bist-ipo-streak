"""Every empty cell of blocks O, C and D, IPO by IPO, with its cause and the evidence (1 Dec 2026, the user's request).

For each empty cell: the inputs that are missing, the documents we hold for the IPO (by kind), what the readers said
about it (problems.csv, reader notes), whether it is not defined for that company (a loss, no tranches ...), and
where the missing input is printed in the documents we hold, if anywhere: a keyword search over every cached page
(text layer or OCR) gives document, page and a quote. "Printed in a document we hold, not read" and "not printed in
any document we hold" are different problems and are told apart here; the first can be closed by a reader rule or
a manual entry with document and page, the second needs another document (or is a true gap).

Output: data/v4/out/gaps_long.csv (one row per empty cell), gaps_inputs.csv (one row per IPO and missing input,
with the evidence), gaps_summary.csv (column x cause).  Run: uv run python dataset_v4/qa_gaps.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, fold, page_text  # noqa: E402

KINDS = ("tssd", "sonuc", "ftr", "bdr", "izahname", "izahm")
# where each input is printed: keyword pattern on the folded page text
INPUT_PATTERNS = {
    "capital": r"(cikarilmis|odenmis)\s*sermaye|sermayesi\s*[0-9.]{5,}|halka\s*arz\s*(oncesi|sonrasi)[^.]{0,60}sermaye",
    "offered_nominal": r"nominal\s*degerli\s*pay|halka\s*arz\s*edilecek\s*pay",
    "existing_vs_new": r"mevcut\s*ortak|sermaye\s*artirimi|ortak\s*satisi",
    "additional_sale": r"ek\s*satis",
    "discount": r"iskonto",
    "net_profit": r"donem\s*kar|net\s*kar|donem\s*net\s*kar",
    "revenue": r"hasilat|satis\s*gelirleri|net\s*satislar",
    "equity": r"ozkaynaklar",
    "total_assets": r"toplam\s*varliklar|aktif\s*toplam|toplam\s*aktif|toplam\s*kaynaklar",
    "cash": r"nakit\s*ve\s*nakit\s*benzer",
    "borrowings": r"borclanmalar|finansal\s*borc|banka\s*kredi",
    "ebitda": r"favok|ebitda|amortisman",
    "founded": r"kurulmus|kuruldu|kurulus\s*tarihi",
    # stabilisation as an offer transaction ("fiyat istikrarı işlemleri"), not the central bank's price stability or
    # the price stabilisation fund DFİF (the review of 1 Dec 2026)
    "stabilisation": r"fiyat\s*istikrar\w*\s*i\S{0,2}lem",
    "proceeds": r"kullanim\s*yer|elde\s*edilecek\s*fon",
    "demand": r"talep",
    "realised": r"sermaye\s*artirimi|ihrac\s*edilen|satilan\s*pay",
}
# column -> (inputs, how to tell which one is missing)
FIN = {"np": "net_profit", "npp": "net_profit", "rev": "revenue", "revp": "revenue", "eq": "equity", "ta": "total_assets",
       "eb": "ebitda", "nd": "borrowings", "mcap": "capital", "real": "realised"}


# financial companies (by their legal name): their income statement has no "Hasılat" line (interest, factoring or
# insurance income instead) and EBITDA is not used for them (1 Dec 2026)
FIN_FIRM = re.compile(r"FAKTORING|VARLIK YONETIM|SIGORTA|YATIRIM MENKUL|CAPITAL YATIRIM$|SEKER YATIRIM$|GIRISIM SERMAYES|GIRISIM$|FINANSMAN|KATILIM|FINANSAL KIRALAMA|BANKA")


def evidence(texts: list[tuple[str, str, int, str]], key: str, limit: int = 3) -> tuple[int, str]:
    pat = re.compile(INPUT_PATTERNS[key])
    hits = [(k, f, n, t[max(0, m.start() - 80):m.end() + 140]) for k, f, n, t in texts for m in [pat.search(t)] if m]
    return len(hits), " || ".join(f"[{k} {f} p{n}] {q}" for k, f, n, q in hits[:limit])


def main() -> None:
    d = pd.read_csv(OUT / "dataset_v4.csv").set_index("code")
    st = pd.read_csv(OUT / "dataset_v4_status.csv").set_index("code")
    probs = pd.read_csv(OUT / "problems.csv")
    cols = [c for c in d.columns if c[:2] in ("o_", "c_", "d_")]
    off = pd.read_csv(OUT / "offer_wide.csv").set_index("code")
    res = pd.read_csv(OUT / "results_wide.csv").set_index("code")
    long, inputs = [], []
    names = docs.universe().set_index("code").name_bist
    for code in d.index:
        fin_firm = bool(FIN_FIRM.search(fold(str(names.get(code, ""))).upper().strip()))
        held = {}
        texts: list[tuple[str, str, int, str]] = []
        unread = 0                       # pages of held documents with nothing read: a scan not OCR'd (1 Dec 2026)
        for disc in docs.index(code)["disclosures"]:
            if disc["kind"] not in KINDS:
                continue
            held[disc["kind"]] = held.get(disc["kind"], 0) + 1
            for f, doc in docs.file_docs(code, disc):
                for p in doc["pages"]:
                    txt = p.get("text") or []
                    if "ocr" not in p and not (txt and (not p.get("scan") or len(txt) >= 20)):   # as s3e_toc.readable
                        unread += 1
                        continue
                    t = re.sub(r"\s+", " ", fold(page_text(p)))
                    if t.strip():
                        texts.append((disc["kind"], f["file"], p["n"], t))
        ev_cache: dict[str, tuple[int, str]] = {}

        def ev_of(k: str) -> tuple[int, str]:
            if k not in ev_cache:
                ev_cache[k] = evidence(texts, k)
            return ev_cache[k]
        held_s = ", ".join(f"{k} {v}" for k, v in held.items())
        pnotes = " | ".join(probs[probs.code == code].problem.astype(str).tolist())[:600]
        x = d.loc[code]
        missing_inputs: dict[str, set[str]] = {}
        for col in cols:
            if pd.notna(x[col]):
                continue
            stat = st.at[code, col] if col in st.columns else ""
            need: list[str] = []
            cause = ""
            if col == "o_free_float_pct":
                need = ["capital"] if pd.isna(off.at[code, "capital_after"]) else ["offered_nominal"]
            elif col == "o_share_existing_pct":
                need = ["existing_vs_new"]
            elif col == "o_has_additional_sale":
                need = ["additional_sale"]
                cause = "no sale announcement held" if not held.get("tssd") else ""
            elif col == "o_valuation_discount_pct":
                need = ["discount"]
                cause = "no price report held" if not held.get("ftr") else ""
            if col in ("o_price_stabilisation", "c_firm_age_years") or col.startswith("o_proceeds"):
                if not (held.get("izahname") or held.get("izahm")) and col != "c_firm_age_years":
                    # no prospectus disclosure on KAP: searched in the 45 days before the listing with the brand name
                    # (s0f, 1 Dec 2026); KLKIM and EDATA show only the sale announcement, price and analyst reports
                    cause = "no prospectus on KAP (searched)"
            if col == "o_price_stabilisation":
                need = ["stabilisation"]
            elif col.startswith("o_proceeds"):
                need = ["proceeds"]
                if pd.notna(x.get("o_share_existing_pct")) and x.get("o_share_existing_pct") >= 99.99:
                    cause = "not defined: no new shares, the company receives no proceeds"
            elif col == "c_firm_age_years":
                need = ["founded"]
            elif col == "c_mcap_tl":
                need = ["capital"]
            elif col.startswith("c_") or col in ("d_pe_post", "d_pb_post"):
                fx = {"np": x.get("x_net_profit"), "npp": x.get("x_net_profit_prev"), "rev": x.get("x_revenue"), "revp": x.get("x_revenue_prev"),
                      "eq": x.get("x_equity"), "ta": x.get("x_total_assets"), "eb": x.get("x_ebitda"), "nd": x.get("x_net_debt"),
                      "mcap": x.get("c_mcap_tl"), "real": x.get("x_mcap_post_realised_tl")}
                use = {"c_profit_margin_pct": ("np", "rev"), "c_revenue_growth_pct": ("rev", "revp"), "c_roe_pct": ("np", "eq"),
                       "c_equity_to_assets_pct": ("eq", "ta"), "c_pe": ("mcap", "np"), "c_pb": ("mcap", "eq"),
                       "c_ev_ebitda": ("mcap", "nd", "eb"), "c_netdebt_ebitda": ("nd", "eb"), "c_peg": ("mcap", "np", "npp"),
                       "d_pe_post": ("real", "np"), "d_pb_post": ("real", "eq")}[col]
                miss = [k for k in use if fx[k] is None or (isinstance(fx[k], float) and pd.isna(fx[k]))]
                need = sorted({FIN[k] for k in miss})
                if not miss:
                    vals = {k: fx[k] for k in use}
                    if col in ("c_pe", "c_peg", "d_pe_post") and vals.get("np") is not None and vals["np"] <= 0:
                        cause = "not defined: loss in the last fiscal year"
                    elif col == "c_peg" and vals.get("npp") is not None and (vals["npp"] <= 0 or vals["np"] <= vals["npp"]):
                        cause = "not defined: profit fell or the year before was a loss"
                    elif col in ("c_ev_ebitda", "c_netdebt_ebitda") and vals.get("eb") is not None and vals["eb"] <= 0:
                        cause = "not defined: EBITDA not positive"
                    elif col in ("c_roe_pct", "c_pb", "d_pb_post") and vals.get("eq") is not None and vals["eq"] <= 0:
                        cause = "not defined: negative equity"
                    elif col in ("c_profit_margin_pct", "c_revenue_growth_pct") and (vals.get("rev") or 0) <= 0:
                        cause = "not defined: no revenue"
                    else:
                        cause = "withheld by a check (status X / bounds / units)"
                if any(k in miss for k in ("np", "npp", "rev", "revp", "eq", "ta", "eb", "nd")) and not (held.get("ftr") or held.get("bdr")):
                    cause = cause or "no price report and no audited statements held"
                if fin_firm and any(k in miss for k in ("rev", "revp", "eb")) and col in (
                        "c_profit_margin_pct", "c_revenue_growth_pct", "c_ev_ebitda", "c_netdebt_ebitda"):
                    cause = cause or "not defined: financial company (no 'Hasılat' line; EBITDA not used)"
            elif col in ("d_demand_multiple_retail", "d_demand_multiple_inst"):
                plan = res.at[code, "nom_planned_retail"] if "nom_planned_retail" in res.columns else None
                cause = "not defined: the offer had no investor-group tranches (sale on the exchange)" if pd.isna(plan) else ""
                need = ["demand"]
            elif col.startswith("d_"):
                need = ["demand"]
            if stat == "X" and not cause:
                cause = "withheld (status X)"
            if not cause:
                # three different things (the user's question, 1 Dec 2026): printed in a document we hold but not read;
                # not on any page read, while scanned pages of documents we hold are still unread; or printed nowhere in
                # what we hold (a true gap, or a document we do not have)
                if any(ev_of(k)[0] for k in need):
                    cause = "input not read: printed in a held document"
                elif unread:
                    cause = "input not on any read page (scanned pages of held documents unread)"
                else:
                    cause = "input not printed in any held document"
            long.append({"code": code, "column": col, "status": stat, "cause": cause, "inputs_missing": ";".join(need),
                         "documents_held": held_s, "unread_pages": unread})
            for k in need:
                missing_inputs.setdefault(k, set()).add(col)
        for k, cols_k in missing_inputs.items():
            n, ev = ev_of(k)
            inputs.append({"code": code, "input": k, "columns": ";".join(sorted(cols_k)), "pages_mentioning": n, "evidence": ev,
                           "documents_held": held_s, "reader_problems": pnotes})
    L = pd.DataFrame(long)
    L.to_csv(OUT / "gaps_long.csv", index=False, encoding="utf-8")
    pd.DataFrame(inputs).to_csv(OUT / "gaps_inputs.csv", index=False, encoding="utf-8")
    S = L.groupby(["column", "cause"]).size().rename("ipos").reset_index()
    S.to_csv(OUT / "gaps_summary.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"empty cells: {len(L)}")
    print(S.pivot_table(index="column", columns="cause", values="ipos", fill_value=0).to_string())


if __name__ == "__main__":
    main()
