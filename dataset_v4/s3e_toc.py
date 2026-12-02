"""Step 3e - find the pages of a prospectus that state price stabilisation and the use of proceeds (30 Nov 2026).

Every prospectus follows the CMB layout: item 26 "Borsada işlem görmeye ilişkin bilgiler" (26.5: whether price
stabilisation is planned), item 27 "Mevcut payların satışına ilişkin bilgiler ile taahhütler", item 28 "Halka arz
geliri ve maliyetleri" (28.2: reasons for the offer and use of proceeds), item 29 "Sulanma etkisi". The table of
contents in the first part prints the page of each item. The prospectus is published in several parts; printed page
numbers are turned into (file, page) of the part that holds them:
  * a part whose attachment name gives its page range ("1. Kısım (1-50 Sayfa)", "İzahname_51-120.pdf") is placed by it;
  * otherwise the printed page number of the part's first and last page is read (text layer, or OCR of those two
    pages: run "pagenums" first and OCR the pages it lists) and the part is placed by them.

Subcommands:
  pagenums  -> data/v4/out/ocr_pagenums.csv: first and last page of every later part without a text layer
  targets   -> data/v4/out/ocr_targets.csv (pages to OCR) and data/v4/out/toc_targets.csv (per IPO, what was found)
Run: uv run python dataset_v4/s3e_toc.py pagenums|targets
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, fold, line_text, lines_of, read_pages  # noqa: E402

# "sh": the item "Ana pay sahipleri" (numbered 18 or 19 by the template's year): the shareholder table before and after
# the offer, which states the capital (1 Dec 2026, for IPOs whose capital no read page states: AKFYE, MACKO)
ITEMS = {"sh": r"ana\s*pay\s*sahipler", "s26": r"borsada\s*islem\s*gormeye", "s27": r"mevcut\s*paylarin\s*satisina", "s28": r"halka\s*arz\s*geliri\s*ve\s*maliyet",
         "s29": r"sulanma\s*etkisi"}
RANGE = re.compile(r"(?<!\d)(\d{1,3})\s*[-–_]\s*(\d{1,3})(?!\d)")


def parts(code: str) -> list[dict]:
    """Files of the prospectus' main text in publication order (first part, then the later parts)."""
    out = []
    for d in docs.index(code)["disclosures"]:
        if d["kind"] not in ("izahname", "izahm") or not docs.known_at_t0(code, d):    # published by the day of t0 only
            continue
        for f in d["files"]:
            if not str(f["file"]).lower().endswith(".pdf"):
                continue
            doc = read_pages(code, f["file"].rsplit(".", 1)[0])
            out.append({"index": int(d["index"]), "n": int(f.get("n", 1)), "file": f["file"], "name": str(f.get("name") or ""),
                        "summary": str(d.get("summary") or ""), "doc": doc, "pages": (doc or {}).get("n_pages")})
    return sorted(out, key=lambda p: (p["index"], p["n"]))


def name_range(p: dict) -> tuple[int, int] | None:
    for text in (p["name"], p["summary"]):
        m = RANGE.search(fold(text))
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 1 <= a < b and (p["pages"] is None or abs((b - a + 1) - p["pages"]) <= 3):
                return a, b
    return None


def printed_number(page: dict) -> int | None:
    """The page number printed in the top or bottom margin, if a lone number stands there."""
    h = page.get("h") or 842.0
    w_page = page.get("w") if isinstance(page.get("w"), (int, float)) else 596.0
    lines = lines_of(page)
    cands = []
    for ln in lines:
        y = sum((w[1] + w[3]) / 2 for w in ln) / len(ln)
        if not (y < 0.09 * h or y > 0.88 * h):
            continue
        t = fold(line_text(ln)).strip()
        m = re.fullmatch(r"(?:sayfa\s*)?[-–(]?\s*(\d{1,3})\s*[-–)]?(?:\s*/\s*\d{1,3})?", t)
        if m:
            xc = (min(w[0] for w in ln) + max(w[2] for w in ln)) / 2
            centred = 0.40 * w_page <= xc <= 0.60 * w_page
            cands.append((0 if centred else 2, 0 if y > 0.88 * h else 1, int(m.group(1))))
    # a scanned page prints its number centred above the signatures and stamps of the bottom margin, at 80-95 % of the
    # page height (ZRGYO: "227" at 0.88, the stamp below it), often on one OCR line with stamp text (1 Dec 2026): a lone
    # 1-3 digit word in the middle fifth of the page width, in the bottom fifth or the top tenth. A lone number off the
    # centre (a fragment of a phone number in a stamp) comes last.
    for w in (w for ln in lines for w in ln):
        t = str(w[4]).strip()
        if not re.fullmatch(r"[-–(]?\d{1,3}[-–)]?", t):
            continue
        xc, yc = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if 0.40 * w_page <= xc <= 0.60 * w_page and (yc > 0.80 * h or yc < 0.10 * h):
            cands.append((1, 0 if yc > 0.80 * h else 1, int(re.sub(r"\D", "", t))))
    return sorted(cands)[0][2] if cands else None


def toc(first: dict) -> dict:
    """Printed page of items 26-29 from the table of contents (first 10 pages of the first part)."""
    found: dict[str, int] = {}
    doc = first["doc"]
    if not doc:
        return found
    for page in doc["pages"][:10]:
        lines = lines_of(page)
        ys = [sum((w[1] + w[3]) / 2 for w in ln) / len(ln) for ln in lines]
        texts = [fold(line_text(ln)) for ln in lines]
        for i, t in enumerate(texts):
            for k, pat in ITEMS.items():
                if k in found or not re.search(pat, t):
                    continue
                m = re.search(r"(\d{1,3})\s*$", t.strip(" .…"))
                if not m:
                    # the page number printed a little higher or lower than its title is grouped as a line of its own
                    near = [(abs(ys[j] - ys[i]), int(mm.group(1))) for j, tt in enumerate(texts) if j != i and abs(ys[j] - ys[i]) < 8
                            and (mm := re.fullmatch(r"[ .…]*(\d{1,3})\s*", tt))]
                    if near:
                        found[k] = sorted(near)[0][1] if sorted(near)[0][1] > 10 else found.get(k)
                        if found[k] is None:
                            del found[k]
                    continue
                if int(m.group(1)) > 10:
                    found[k] = int(m.group(1))
    return found


def placement(ps: list[dict]) -> list[tuple[dict, int, int]]:
    """(part, first printed page, last printed page) for every part that can be placed."""
    out = []
    for p in ps:
        if not p["pages"]:
            continue
        r = name_range(p)
        if r:
            out.append((p, r[0], r[0] + p["pages"] - 1))
            continue
        doc = p["doc"]
        if not doc or not doc["pages"]:
            continue
        # offset between the PDF page and the printed page, from every read page that prints its number; the most
        # common offset is taken when at least two pages agree on it (a cover or a blank page prints none)
        offs: dict[int, int] = {}
        for pg in doc["pages"]:
            if pg.get("main") == "text" or "ocr" in pg:
                v = printed_number(pg)
                if v is not None:
                    offs[v - pg["n"]] = offs.get(v - pg["n"], 0) + 1
        if offs:
            off, cnt = max(offs.items(), key=lambda kv: kv[1])
            if cnt >= 2 or len(offs) == 1:
                out.append((p, 1 + off, p["pages"] + off))
    return out


def readable(pg: dict) -> bool:
    """A page with words to read: its own text layer or an OCR reading. (A scanned page that was cached without OCR
    is marked main "text" but holds no words: 1 Dec 2026, 25,900 such pages in the prospectus parts; and a scan's text
    layer can be the CMB's verification stamp alone, "Doğrulama Kodu: ... spk.gov.tr/dokuman-dogrulama", CGCAM.)"""
    # a scan with a real text layer (written by the publisher's scanner software: 20 words or more) is read through it
    # (ALFAS, the review of 1 Dec 2026); the stamp alone is four words
    text = pg.get("text") or []
    return "ocr" in pg or (bool(text) and (not pg.get("scan") or len(text) >= 20))


def probes(ps: list[dict], t: dict, placed: set[str]) -> list[tuple[str, int]]:
    """Pages to read for their printed page number, in every part that cannot be placed yet: in a later part its second
    and its last-but-one page (a cover or a blank last page prints none); in the first part the PDF pages at the
    printed pages the table of contents gives (the offset is a few pages) and pages 20 and 40."""
    out = []
    for i, p in enumerate(ps):
        doc = p["doc"]
        if not doc or not doc["pages"]:
            continue
        n = len(doc["pages"])
        if i > 0 and re.search(r"arac[i1]\s*notu|ihrac+[i1]\s*bilgi|(?<![a-z])ozet(?![a-z])", fold(f"{p['name']} {p['summary']}")):
            # a document of its own (the pre-2022 format: issuer document, securities note, summary): the first eight
            # pages, where its own table of contents stands (1 Dec 2026)
            cand = set(range(1, min(8, n) + 1))
            out += [(p["file"], doc["pages"][k - 1]["n"]) for k in sorted(cand) if not readable(doc["pages"][k - 1])]
            continue
        if p["file"] in placed:
            continue
        if i == 0 and not t:
            cand = set(range(1, min(12, n) + 1))        # no table of contents read yet: the first twelve pages hold it
        elif i == 0:
            cand = {min(v, n) for v in t.values()} | {min(20, n), min(40, n)}
        else:
            if name_range(p):
                continue
            cand = {min(2, n), max(1, n - 1)}
        for k in sorted(cand):
            pg = doc["pages"][k - 1]
            if not readable(pg):
                out.append((p["file"], pg["n"]))
    return out


def pagenums() -> None:
    rows = []
    for code in docs.universe().code:
        ps = parts(code)
        if not ps:
            continue
        placed = {p["file"] for p, _, _ in placement(ps)}
        for f, n in probes(ps, toc(ps[0]), placed):
            rows.append({"code": code, "file": f, "page": n})
    pd.DataFrame(rows, columns=["code", "file", "page"]).drop_duplicates().to_csv(OUT / "ocr_pagenums.csv", index=False)
    print(f"pages to OCR for printed page numbers: {len(rows)}")


def documents(ps: list[dict]) -> list[tuple[dict, list[dict]]]:
    """The prospectus as one document or several (1 Dec 2026): a prospectus approved before 2022 could be published as
    three documents (İhraççı Bilgi Dokümanı, Sermaye Piyasası Aracı Notu, Özet), each with its own table of contents
    and page numbers (14 IPOs: ARASE, BMSCH, PNLSN ...). A part whose first pages hold a table of contents starts a
    document; the parts after it, without one, continue it. Returns (table of contents, parts) per document."""
    out: list[tuple[dict, list[dict]]] = []
    for p in ps:
        t = toc(p) if p["doc"] else {}
        if t or not out:
            out.append((t, [p]))
        else:
            out[-1][1].append(p)
    return out


def targets() -> None:
    rows, report = [], []
    for code in docs.universe().code:
        ps = parts(code)
        if not ps:
            report.append({"code": code, "status": "no prospectus main text"})
            continue
        groups = documents(ps)
        first = next((t for t, _ in groups if t), {})
        rec = {"code": code, **first, "parts": len(ps), "documents": sum(1 for t, _ in groups if t)}
        n_wanted = n_hit = n_placed = 0
        for t, gp in groups:
            place = placement(gp)
            n_placed += len(place)
            wanted = []
            if "s26" in t:
                end = t.get("s27", t["s26"] + 6)
                wanted += list(range(t["s26"], min(end, t["s26"] + 12) + 1))
            if "s28" in t:
                end = t.get("s29", t["s28"] + 5)
                wanted += list(range(t["s28"], min(end, t["s28"] + 10) + 1))
            if "sh" in t:
                wanted += list(range(t["sh"], t["sh"] + 3))
            hit = 0
            for w in sorted(set(wanted)):
                for p, a, z in place:
                    if a <= w <= z:
                        for q in (w - a, w - a + 1, w - a + 2):   # one page of slack either way
                            if 1 <= q <= p["pages"]:
                                rows.append({"code": code, "file": p["file"], "page": q})
                        hit += 1
                        break
            # parts not placed yet: their probe pages go into the same listing; once read, a second run of "targets"
            # places them (veri_seti_olustur.py runs targets and the OCR of its listing twice)
            if (not t and gp is groups[0][1]) or hit < len(set(wanted)):
                for f, n in probes(gp, t, {p["file"] for p, _, _ in place}):
                    rows.append({"code": code, "file": f, "page": n})
            n_wanted += len(set(wanted))
            n_hit += hit
        rec["parts_placed"] = n_placed
        rec["printed_pages_wanted"] = n_wanted
        rec["printed_pages_placed"] = n_hit
        rec["status"] = ("no table of contents read" if not first else ("items not placed in a part" if not n_hit else
                         ("placed" if n_hit == n_wanted else "partly placed")))
        report.append(rec)
    out = pd.DataFrame(rows, columns=["code", "file", "page"]).drop_duplicates()
    out.to_csv(OUT / "ocr_targets.csv", index=False)
    rep = pd.DataFrame(report)
    rep.to_csv(OUT / "toc_targets.csv", index=False)
    sys.stdout.reconfigure(encoding="utf-8")
    print(rep.status.value_counts().to_string())
    print(f"pages listed for OCR (text-layer pages are skipped by the OCR step): {len(out)}")


if __name__ == "__main__":
    {"pagenums": pagenums, "targets": targets}[sys.argv[1]]()
