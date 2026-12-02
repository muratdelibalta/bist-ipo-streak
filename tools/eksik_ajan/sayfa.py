"""Page tool for the gap-assessment agents (2 Dec 2026). Read-only: it never changes the page cache or the PDFs.

Run with the OCR environment (it has PyMuPDF):
    .venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py belgeler CODE
    .venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py ara CODE "regex" [--t0] [--kind ftr,bdr,izahname,izahm]
    .venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py metin CODE FILE PAGE
    .venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py goster CODE FILE PAGE [--zoom 2] [--y 0.0 1.0] [--rot 0]

belgeler: the IPO's PDF documents (kind, t0 flag, pages).  ara: pages whose cached text (folded to ASCII lower case:
"ozkaynaklar", "amortisman") matches the regex, with a snippet.  metin: the cached text of one page (OCR and text
layer).  goster: renders the page (or a horizontal band of it, --y from to as fractions of the height) to a PNG and
prints its path; open that path with the Read tool to see the page.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dataset_v4.common import RAW_KAP, fold, page_text, read_pages  # noqa: E402

GA = ROOT / "data" / "v4" / "verification" / "gap_agent"
PNG = Path(os.environ.get("SAYFA_PNG", str(GA / "png")))


def docs(code: str) -> list[dict]:
    with open(GA / "docs.csv", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["code"] == code]


def cmd_belgeler(a) -> None:
    for r in docs(a.code):
        print(f"{r['kind']:9s} t0={'yes' if r['known_at_t0'] == 'True' else 'NO '} pages={r['n_pages'] or '?':>4s} "
              f"{r['publishDate']}  {r['file']}  | {r['name']}")


def all_text(pg: dict) -> str:
    t = page_text(pg)
    for src in ("ocr", "ocr2"):
        if src in pg and pg.get("main") != src:
            try:
                t += "\n" + page_text(pg, src)
            except Exception:
                pass
    return t


def cmd_ara(a) -> None:
    rx = re.compile(a.regex)
    kinds = set(a.kind.split(",")) if a.kind else None
    for r in docs(a.code):
        if kinds and r["kind"] not in kinds:
            continue
        if a.t0 and r["known_at_t0"] != "True":
            continue
        d = read_pages(a.code, r["file"].rsplit(".", 1)[0])
        if d is None:
            print(f"(no page cache) {r['file']}")
            continue
        for pg in d["pages"]:
            t = fold(all_text(pg))
            m = rx.search(t)
            if m:
                s = t[max(0, m.start() - 80): m.end() + 160].replace("\n", " | ")
                print(f"{r['kind']} {r['file']} p{pg['n']}: ...{s}...")


def cmd_metin(a) -> None:
    d = read_pages(a.code, a.file.rsplit(".", 1)[0])
    pg = next(p for p in d["pages"] if p["n"] == a.page)
    print(f"main={pg.get('main')} scan={pg.get('scan')} sources={[k for k in ('text', 'ocr', 'ocr2') if k in pg]}")
    print(all_text(pg))


def cmd_goster(a) -> None:
    import fitz
    PNG.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(RAW_KAP / a.code / a.file)
    page = doc[a.page - 1]
    r = page.rect
    clip = fitz.Rect(r.x0, r.y0 + a.y[0] * r.height, r.x1, r.y0 + a.y[1] * r.height)
    pix = page.get_pixmap(matrix=fitz.Matrix(a.zoom, a.zoom).prerotate(a.rot), clip=clip)
    out = PNG / f"{a.code}_{a.file.rsplit('.', 1)[0]}_p{a.page}_{int(a.y[0]*100)}-{int(a.y[1]*100)}_z{a.zoom:g}_r{a.rot}.png"
    pix.save(out)
    print(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("belgeler"); b.add_argument("code")
    s = sp.add_parser("ara"); s.add_argument("code"); s.add_argument("regex"); s.add_argument("--t0", action="store_true"); s.add_argument("--kind", default="")
    m = sp.add_parser("metin"); m.add_argument("code"); m.add_argument("file"); m.add_argument("page", type=int)
    g = sp.add_parser("goster"); g.add_argument("code"); g.add_argument("file"); g.add_argument("page", type=int)
    g.add_argument("--zoom", type=float, default=2.0); g.add_argument("--y", type=float, nargs=2, default=[0.0, 1.0]); g.add_argument("--rot", type=int, default=0)
    a = ap.parse_args()
    {"belgeler": cmd_belgeler, "ara": cmd_ara, "metin": cmd_metin, "goster": cmd_goster}[a.cmd](a)


if __name__ == "__main__":
    main()
