"""Step 3g - merge the two independent codings of the planned use of proceeds (1 Dec 2026).

Inputs: data/manual/proceeds_coding_a.csv and proceeds_coding_b.csv (rules: data/manual/proceeds_coding_rules.md;
columns code, invest_pct, debt_pct, wc_pct, other_pct, page, note). For each IPO and category the two codings must
agree within 2 percentage points; the published value is their mean, status "A" (two coders). A category on which
they disagree is withheld ("X") and listed. Both empty -> empty, or 0 when the IPO is coded with agreeing shares (the uses listed
are the whole of the proceeds).

Output: data/v4/out/proceeds_coded.csv, proceeds_disagreements.csv.  Run: uv run python dataset_v4/s3g_proceeds_merge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4.common import MANUAL, OUT  # noqa: E402

CATS = ("invest_pct", "debt_pct", "wc_pct", "other_pct")


def same_page_by_t0(code: str, late_file: str, files: dict) -> bool:
    """Do the pages of the late file that hold the coded passage stand, with the same page number and the same text,
    in a prospectus part published by t0? The passages are those given to the coders (data/manual/proceeds_batches)."""
    import difflib
    import re

    from dataset_v4 import docs
    from dataset_v4.common import fold, page_text, read_pages
    pas = pd.concat([pd.read_csv(p) for p in sorted((MANUAL / "proceeds_batches").glob("passages_batch*.csv"))])
    pages = sorted(set(pas[(pas.code == code) & (pas.file == late_file)].page))
    if not pages:
        return False
    norm = lambda d, n: next((re.sub(r"\s+", " ", fold(page_text(p)))[:3000] for p in (d or {"pages": []})["pages"] if p["n"] == n), "")  # noqa: E731
    late = read_pages(code, late_file.rsplit(".", 1)[0])
    early = [f for f, d in files.items() if d["kind"] in ("izahname", "izahm") and docs.known_at_t0(code, d) and f.endswith(".pdf")]
    for n in pages:
        t = norm(late, n)
        if not t or not any(difflib.SequenceMatcher(None, t, norm(read_pages(code, f.rsplit(".", 1)[0]), n)).ratio() >= 0.98
                            for f in early):
            return False
    return True


def main() -> None:
    if not ((MANUAL / "proceeds_coding_a.csv").exists() and (MANUAL / "proceeds_coding_b.csv").exists()):
        cols = ["code"] + [x for c in CATS for x in (c, c + "__st")]
        pd.DataFrame(columns=cols).to_csv(OUT / "proceeds_coded.csv", index=False, encoding="utf-8")
        pd.DataFrame(columns=["code", "category", "coder_a", "coder_b"]).to_csv(OUT / "proceeds_disagreements.csv", index=False, encoding="utf-8")
        print("the two codings are not both there yet (data/manual/proceeds_coding_a.csv, _b.csv): nothing published")
        return
    a = pd.read_csv(MANUAL / "proceeds_coding_a.csv").drop_duplicates("code").set_index("code")
    b = pd.read_csv(MANUAL / "proceeds_coding_b.csv").drop_duplicates("code").set_index("code")
    # a coding rests on the pages it names; if one of them belongs to a prospectus part published after t0 ("İzahnamede
    # Meydana Gelen Değişiklikler", ASTOR, PASEU ... - the review of 1 Dec 2026) the IPO's coding is not published
    import re

    from dataset_v4 import docs
    late: dict[str, list[str]] = {}
    for code in sorted(set(a.index) | set(b.index)):
        files = {f["file"]: d for d in docs.index(code)["disclosures"] for f in d.get("files", [])}
        named = set()
        for x in (a, b):
            if code in x.index:
                named |= set(re.findall(r"izahname_\d+_\d+\.pdf", str(x.at[code, "page"]) + " " + str(x.at[code, "note"])))
        bad = sorted(f for f in named if f in files and not docs.known_at_t0(code, files[f]))
        # ... unless the page coded stands word for word in a part published by t0 (SEGMN, SERNT: the amendment
        # re-published the same pages; similarity of the page texts 0.98 or more)
        bad = [f for f in bad if not same_page_by_t0(code, f, files)]
        if bad:
            late[code] = bad
    rows, dis = [], []
    for code in sorted(set(a.index) | set(b.index)):
        rec = {"code": code}
        if code in late:
            for c in CATS:
                rec[c], rec[c + "__st"] = None, ""
            rec["note_a"] = rec["note_b"] = f"not published: the coding rests on {', '.join(late[code])}, published after t0"
            rows.append(rec)
            continue
        for c in CATS:
            va = a.at[code, c] if code in a.index else None
            vb = b.at[code, c] if code in b.index else None
            va = None if va is None or pd.isna(va) else float(va)
            vb = None if vb is None or pd.isna(vb) else float(vb)
            if va is None and vb is None:
                rec[c], rec[c + "__st"] = None, ""
            elif va is not None and vb is not None and abs(va - vb) <= 2.0:
                rec[c], rec[c + "__st"] = round((va + vb) / 2, 2), "A"
            else:
                rec[c], rec[c + "__st"] = None, "X"
                dis.append({"code": code, "category": c, "coder_a": va, "coder_b": vb,
                            "note_a": a.at[code, "note"] if code in a.index else "", "note_b": b.at[code, "note"] if code in b.index else ""})
        # an IPO that both coders coded with shares, every coded category agreeing: the uses listed are the whole of the
        # proceeds, so a category neither coder gave a share is 0 for it (1 Dec 2026)
        sts = [rec[c + "__st"] for c in CATS]
        # ... only when the shares coded add up to the whole (95 or more): SEGYO's add up to 90, the rest being an
        # unallocated part (the review of 1 Dec 2026), and then a missing category is not known to be 0
        total = sum(rec[c] for c in CATS if rec[c + "__st"] == "A" and rec[c] is not None)
        if "A" in sts and "X" not in sts and total >= 95:
            for c in CATS:
                if rec[c + "__st"] == "":
                    rec[c], rec[c + "__st"] = 0.0, "A"
        rec["note_a"] = a.at[code, "note"] if code in a.index else ""
        rec["note_b"] = b.at[code, "note"] if code in b.index else ""
        rows.append(rec)
    r = pd.DataFrame(rows)
    r.to_csv(OUT / "proceeds_coded.csv", index=False, encoding="utf-8")
    pd.DataFrame(dis).to_csv(OUT / "proceeds_disagreements.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for c in CATS:
        st = r[c + "__st"].fillna("")
        print(f"{c}: agreed {int((st == 'A').sum())}, disagree {int((st == 'X').sum())}")


if __name__ == "__main__":
    main()
