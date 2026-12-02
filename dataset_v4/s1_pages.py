"""Step 1 - page cache: every page of every offer document as words with coordinates.

For each PDF listed in data/raw/kap/<CODE>/index.json:
  * "text" reading: the words of the PDF text layer (PyMuPDF), when the page has one;
  * "ocr" reading: the second OCR engine (RapidOCR / PP-OCR models on onnxruntime) on the page rendered at
    216 dpi, for every page that is a scan (a page-wide image) or has no usable text layer.
A scanned page that also carries a text layer (written by the scanner's own OCR) keeps both readings, so that the
parsers can require the two to agree on a number. Coordinates are PDF points (1/72 inch) in the upright page.

Run with the OCR environment (GPU through DirectML when available):
    .venv-ocr/Scripts/python.exe dataset_v4/s1_pages.py --kinds sonuc,tssd,ftr [--shard 0/2] [--codes A,B] [--no-ocr]
Output: data/v4/pages/<CODE>/<file stem>.json.gz  (cached: an existing file is not recomputed unless --force)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4.common import PAGES, RAW_KAP, V4, write_pages  # noqa: E402

ZOOM = 3.0            # 216 dpi
MIN_CHARS = 80        # a text layer with fewer characters is not used
_ENGINE = None
DEVICE = "cpu"        # "cpu" (default, safe) or "gpu" (DirectML; one process only, see --device)
THREADS = 4           # CPU threads of the OCR engine


def thread_settings() -> dict:
    return {f"{m}_{k}": v for m in ("det", "cls", "rec") for k, v in (("intra_op_num_threads", THREADS), ("inter_op_num_threads", 1))}


def engine():
    global _ENGINE
    if _ENGINE is None:
        import onnxruntime as ort
        from rapidocr_onnxruntime import RapidOCR
        dml = DEVICE == "gpu" and "DmlExecutionProvider" in ort.get_available_providers()
        # the thread count must be given per model (det_, cls_, rec_): the library ignores the global setting, and each
        # model then starts one busy-waiting thread per core, which starves a worker that is pinned to few cores
        _ENGINE = RapidOCR(det_use_dml=dml, cls_use_dml=dml, rec_use_dml=dml, text_score=0.3, max_side_len=2600, **thread_settings())
        _ENGINE.backend = f"rapidocr-onnxruntime 1.4.4 / onnxruntime {ort.__version__} / {'DirectML' if dml else 'CPU'}"
    return _ENGINE


def ocr_image(img: np.ndarray) -> list[list]:
    res, _ = engine()(img)
    out = []
    for box, text, conf in res or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        out.append([min(xs), min(ys), max(xs), max(ys), text, float(conf)])
    return out


def sideways(items: list[list]) -> bool:
    long = [w for w in items if len(str(w[4])) >= 5]
    if len(long) < 8:
        return False
    tall = sum((w[3] - w[1]) > 1.5 * (w[2] - w[0]) for w in long)
    return tall > 0.5 * len(long)


def score(items: list[list]) -> float:
    return sum(w[5] * len(str(w[4])) for w in items if (w[2] - w[0]) >= (w[3] - w[1]))


# OCR memory (2 Dec 2026). The engine gives the same words for the same page on every run (240 cached pages read
# again on the processor: 238 identical word for word, no number different; tools/ocr_tekrar_testi.py). With the
# environment variable OCR_HAFIZA pointing to an earlier page cache, a page that cache has read is taken from it
# instead of being read again; every other page is read by the engine. The build itself (which pages are read) is
# not changed: this only makes a build from an empty cache take hours instead of days.
_MEMO_DIR = os.environ.get("OCR_HAFIZA")
_MEMO: dict = {}
MEMO_STATS = {"hit": 0, "ocr": 0, "hit2": 0, "ocr2": 0}


def memo_page(pdf: Path, n: int) -> dict | None:
    if not _MEMO_DIR:
        return None
    key = (pdf.parent.name, pdf.stem)
    if _MEMO.get("key") != key:
        import gzip
        p = Path(_MEMO_DIR) / key[0] / f"{key[1]}.json.gz"
        pages = {}
        if p.exists():
            with gzip.open(p, "rt", encoding="utf-8") as f:
                d = json.load(f)
            if d.get("sha256") == hashlib.sha256(pdf.read_bytes()).hexdigest():
                pages = {pg["n"]: pg for pg in d["pages"]}
        _MEMO.clear()
        _MEMO.update(key=key, pages=pages)
    return _MEMO["pages"].get(n)


def ocr_page_memo(pdf: Path, page: fitz.Page) -> tuple[list[list], int]:
    m = memo_page(pdf, page.number + 1)
    if m is not None and m.get("ocr"):
        MEMO_STATS["hit"] += 1
        return m["ocr"], m.get("rot", 0)
    MEMO_STATS["ocr"] += 1
    return ocr_page(page)


def ocr_page(page: fitz.Page) -> tuple[list[list], int]:
    """OCR words of a page in points; pages scanned sideways are turned (returns the rotation applied)."""
    pix = page.get_pixmap(matrix=fitz.Matrix(ZOOM, ZOOM), colorspace=fitz.csRGB, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    items, rot = ocr_image(img), 0
    if sideways(items):
        best = (score(items), items, 0)
        for k, deg in ((1, 90), (3, 270)):
            alt = ocr_image(np.ascontiguousarray(np.rot90(img, k)))
            if score(alt) > best[0]:
                best = (score(alt), alt, deg)
        _, items, rot = best
    return [[round(w[0] / ZOOM, 1), round(w[1] / ZOOM, 1), round(w[2] / ZOOM, 1), round(w[3] / ZOOM, 1), w[4], round(w[5], 3)]
            for w in items], rot


_ENGINE2 = None


def second_pass(listing: Path) -> None:
    """Second reading of chosen scanned pages at a different resolution (144 dpi, the engine's default size
    limit) and WITHOUT the text direction classifier, stored next to the first as "ocr2". A number that both passes
    read identically is unlikely to be a misread digit. ``listing``: CSV with code, file, page.

    Why without the classifier: in the first pass it turns a table cell upside down now and then (a short box of
    digits gives it little to go on), so "2019" comes out as "6102" and "469.493.808" as "808267691". The page
    itself is upright (sideways scans are turned as a whole, see ``ocr_page``), so the second pass reads every box
    as it stands. A reading made with the classifier in an earlier run ("ocr2" without "ocr2_cls": false) is redone."""
    global _ENGINE2
    import csv

    import onnxruntime as ort

    # The worker threads of onnxruntime spin (busy-wait) between tasks by default: a 4-thread engine then keeps five or
    # six cores busy. Spinning is switched off for the second pass, which often runs next to other work; this changes
    # the CPU load only, not the result. The option must be set before rapidocr imports SessionOptions.
    _options = ort.SessionOptions

    def _quiet_options(*a, **k):
        so = _options(*a, **k)
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        so.add_session_config_entry("session.inter_op.allow_spinning", "0")
        return so
    ort.SessionOptions = _quiet_options
    from rapidocr_onnxruntime import RapidOCR

    from dataset_v4.common import read_pages
    if _ENGINE2 is None:
        dml = DEVICE == "gpu" and "DmlExecutionProvider" in ort.get_available_providers()
        _ENGINE2 = RapidOCR(det_use_dml=dml, cls_use_dml=dml, rec_use_dml=dml, text_score=0.3, **thread_settings())
    todo: dict[tuple[str, str], set[int]] = {}
    for row in csv.DictReader(open(listing, encoding="utf-8")):
        if row.get("ocr2", "1") != "1":       # the frozen list of step 1m: only its rows marked ocr2 = 1
            continue
        todo.setdefault((row["code"], row["file"]), set()).add(int(row["page"]))
    done = 0
    for (code, fn), pages in sorted(todo.items()):
        stem = fn.rsplit(".", 1)[0]
        doc = read_pages(code, stem)
        pdf = RAW_KAP / code / fn
        if doc is None or not pdf.exists():
            continue
        src = fitz.open(pdf)
        changed = False
        for rec in doc["pages"]:
            if rec["n"] in pages and "ocr" in rec and ("ocr2" not in rec or rec.get("ocr2_cls", True)):
                m = memo_page(pdf, rec["n"])
                if m is not None and m.get("ocr2") and m.get("ocr2_cls") is False and m.get("rot", 0) == rec.get("rot", 0):
                    rec["ocr2"], rec["ocr2_cls"] = m["ocr2"], False
                    MEMO_STATS["hit2"] += 1
                    changed = True
                    done += 1
                    continue
                MEMO_STATS["ocr2"] += 1
                pix = src[rec["n"] - 1].get_pixmap(matrix=fitz.Matrix(2.0, 2.0), colorspace=fitz.csRGB, alpha=False)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                if rec.get("rot"):
                    img = np.ascontiguousarray(np.rot90(img, {90: 1, 270: 3}[rec["rot"]]))
                res, _ = _ENGINE2(img, use_cls=False)
                items = []
                for box, text, conf in res or []:
                    xs, ys = [q[0] for q in box], [q[1] for q in box]
                    items.append([round(min(xs) / 2.0, 1), round(min(ys) / 2.0, 1), round(max(xs) / 2.0, 1), round(max(ys) / 2.0, 1), text, round(float(conf), 3)])
                rec["ocr2"], rec["ocr2_cls"] = items, False
                changed = True
                done += 1
                if done % 25 == 0:
                    print(f"second pass: {done} pages", flush=True)
        if changed:
            write_pages(code, stem, doc)
    print(f"second pass: {done} pages read again (OCR memory: {MEMO_STATS})", flush=True)


def ocr_listed_pages(listing: Path, keep_text_main: bool = False) -> None:
    """First-pass OCR of chosen pages only (30 Nov 2026): the items of a prospectus that are needed (price
    stabilisation, use of proceeds) stand on a few pages of documents of 50-300 pages, found from the table of
    contents (step 3e). ``listing``: CSV with code, file, page. A file without a page cache gets one from its text
    layer first; then each listed page that is a scan or has no text layer is read by the OCR engine (the same
    settings as the first pass) and stored as its "ocr" reading. Pages read before are not read again.
    ``keep_text_main`` (1 Dec 2026): a scan whose own text layer has 20 words or more keeps that layer as its main reading;
    the OCR reading is stored beside it for the readers that look at both (steps 3d, 3f). Some scanners write a text
    layer with the words out of order (ISVEA's item 26.5); others a good one that the OCR would glue (ALBTN)."""
    import csv

    from dataset_v4.common import read_pages
    # a listing with a column "main" (data/v4/page_readings.csv, step 1m, 2 Dec 2026) is the frozen list of the project's
    # page readings: each listed page is read whether or not it looks scanned, its main reading is set as listed, and
    # page 0 only makes sure the document is cached
    todo: dict[tuple[str, str], set[int]] = {}
    mains: dict[tuple[str, str, int], str] = {}
    for row in csv.DictReader(open(listing, encoding="utf-8")):
        todo.setdefault((row["code"], row["file"]), set()).add(int(row["page"]))
        if row.get("main"):
            mains[(row["code"], row["file"], int(row["page"]))] = row["main"]
    frozen = bool(mains)
    done = missing = 0
    for (code, fn), pages in sorted(todo.items()):
        stem = fn.rsplit(".", 1)[0]
        pdf = RAW_KAP / code / fn
        if not pdf.exists():
            missing += 1
            continue
        doc = read_pages(code, stem)
        changed = frozen and doc is None      # without the frozen list a new document is kept only if a page is OCR'd (as before)
        if doc is None:
            doc = process(pdf, False)
        src = fitz.open(pdf)
        for rec in doc["pages"]:
            if frozen and rec["n"] in pages and "ocr" in rec:
                want = mains.get((code, fn, rec["n"]))
                if want and rec.get("main") != want:
                    rec["main"] = want
                    rec.setdefault(want, [])
                    changed = True
                continue
            if rec["n"] not in pages or "ocr" in rec or rec["n"] > src.page_count:
                continue
            if frozen:
                page = src[rec["n"] - 1]
                rec["ocr"], rec["rot"] = ocr_page_memo(pdf, page)
                rec["main"] = mains.get((code, fn, rec["n"]), "ocr")
                rec.setdefault(rec["main"], [])
                changed = True
                done += 1
                if done % 250 == 0:
                    print(f"listed pages: {done} read", flush=True)
                continue
            page = src[rec["n"] - 1]
            if not (rec.get("scan") or len(rec.get("text") or []) == 0):
                continue
            rec["ocr"], rec["rot"] = ocr_page_memo(pdf, page)
            if not (keep_text_main and len(rec.get("text") or []) >= 20):
                rec["main"] = "ocr"
            changed = True
            done += 1
            if done % 25 == 0:
                print(f"listed pages: {done} read", flush=True)
        if changed:
            if any("ocr" in p for p in doc["pages"]):
                doc["engine"] = engine().backend
            write_pages(code, stem, doc)
    print(f"listed pages: {done} pages read by OCR (OCR memory: {MEMO_STATS})" + (f"; PDFs missing: {missing}" if missing else ""), flush=True)


def is_scan(page: fitz.Page) -> bool:
    """A page-wide image: the page is a scan (its text layer, if any, was written by scanner software)."""
    area = abs(page.rect)
    for im in page.get_image_info():
        x0, y0, x1, y1 = im["bbox"]
        if (x1 - x0) * (y1 - y0) > 0.6 * area:
            return True
    return False


def process(pdf: Path, do_ocr: bool, ocr_max_page: int = 0) -> dict:
    """``ocr_max_page`` > 0: scanned pages after that page are not read by the OCR engine (an audit report prints its
    statements in its first pages; the notes that follow are not needed). Text layers are kept on every page."""
    doc = fitz.open(pdf)
    pages = []
    for i, page in enumerate(doc, 1):
        words = [[round(w[0], 1), round(w[1], 1), round(w[2], 1), round(w[3], 1), w[4]] for w in page.get_text("words")]
        chars = sum(len(w[4]) for w in words)
        scan = is_scan(page)
        rec = {"n": i, "w": round(page.rect.width, 1), "h": round(page.rect.height, 1), "scan": scan, "rot": 0}
        if chars >= MIN_CHARS:
            rec["text"] = words
        if (scan or chars < MIN_CHARS) and do_ocr and (not ocr_max_page or i <= ocr_max_page):
            rec["ocr"], rec["rot"] = ocr_page_memo(pdf, page)
        # main reading: the text layer of a born-digital page; the OCR engine for a scan
        rec["main"] = "text" if ("text" in rec and not (scan and "ocr" in rec)) else ("ocr" if "ocr" in rec else "text")
        rec.setdefault(rec["main"], [])
        pages.append(rec)
    return {"file": pdf.name, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "n_pages": doc.page_count,
            "engine": (engine().backend if any("ocr" in p for p in pages) else "text layer only"), "pages": pages,
            "ocr_max_page": ocr_max_page}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kinds", default="sonuc,tssd,ftr")
    ap.add_argument("--codes", default="")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--no-ocr", action="store_true", help="text layers only (no OCR engine needed)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--reverse", action="store_true", help="work through the list from the end (a second pair of workers)")
    ap.add_argument("--second-pass", default="", help="CSV (code, file, page): read these scanned pages a second time")
    ap.add_argument("--device", default="cpu", choices=["cpu", "gpu"],
                    help="cpu (default). gpu = DirectML: on 29 Nov 2026 parallel GPU workers hung the display driver and the PC "
                         "reset three times; never start more than one GPU process, and prefer cpu")
    ap.add_argument("--threads", type=int, default=4, help="CPU threads of the OCR engine (cpu device)")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds to rest after every document")
    ap.add_argument("--ocr-pages", default="", help="CSV (code, file, page): first-pass OCR of these pages only")
    ap.add_argument("--keep-text-main", action="store_true", help="with --ocr-pages: a scan with a text layer of 20+ words keeps it as main reading")
    ap.add_argument("--text-pdfs-only", action="store_true",
                    help="only PDFs whose pages mostly carry a text layer (at least 80 %%), read without OCR; scanned PDFs are left for a later OCR run")
    ap.add_argument("--ocr-max-page", type=int, default=0, help="OCR only scanned pages up to this page (0 = all); used for audit reports")
    ap.add_argument("--affinity", default="", help="hex mask of the logical CPUs to use, e.g. 15 = CPUs 0, 2, 4 (three physical cores)")
    args = ap.parse_args()
    if args.device == "gpu":
        # 29 Nov 2026: three resets with parallel GPU workers; 30 Nov 2026 21:07: one more reset with ONE GPU worker
        # under the watchdog (GPU at 61 C, 144 W, no warning before). After that the user allowed the GPU only with
        # its power limited by an administrator (nvidia-smi -pl 200, -lgc 210,1200): without that limit it is refused.
        import subprocess
        q = subprocess.run(["C:/Windows/System32/nvidia-smi.exe", "--query-gpu=power.limit", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True).stdout.strip()
        if not q or float(q.splitlines()[0]) > 225:
            raise SystemExit(f"GPU OCR refused: power limit {q or '?'} W; it needs the administrator's limit of at most 225 W "
                             "(nvidia-smi -pl 200) after the resets of 29 and 30 Nov 2026; use --device cpu otherwise")
    global DEVICE, THREADS
    DEVICE, THREADS = args.device, args.threads
    try:        # below-normal priority and, if asked, a fixed set of logical CPUs: the desktop stays responsive
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k32.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)          # BELOW_NORMAL_PRIORITY_CLASS
        if args.affinity:
            k32.SetProcessAffinityMask(k32.GetCurrentProcess(), int(args.affinity, 16))
    except Exception:
        pass
    if args.second_pass:
        second_pass(Path(args.second_pass))
        return
    if args.ocr_pages:
        ocr_listed_pages(Path(args.ocr_pages), args.keep_text_main)
        return
    si, sn = (int(x) for x in args.shard.split("/"))
    kinds = args.kinds.split(",")
    codes = set(args.codes.split(",")) if args.codes else None
    todo = []
    lists = sorted((V4 / "docs").glob("*.json")) or sorted(RAW_KAP.glob("*/index.json"))   # corrected lists of step 0
    for idx in lists:
        code = idx.stem if idx.parent.name == "docs" else idx.parent.name
        d = RAW_KAP / code
        if codes and code not in codes:
            continue
        for disc in json.loads(idx.read_text(encoding="utf-8"))["disclosures"]:
            for f in disc["files"]:
                if disc["kind"] in kinds and f["file"].lower().endswith(".pdf") and (d / f["file"]).exists():
                    todo.append((kinds.index(disc["kind"]), code, f["file"]))
    # documents of IPOs that have no cached file of that kind yet come first (every IPO gets its main report before
    # any IPO gets its further parts); documents already cached are dropped before the list is split among workers
    have = {(k, code) for k, code, fn in todo if (PAGES / code / (fn.rsplit(".", 1)[0] + ".json.gz")).exists()}
    if not args.force:
        todo = [t for t in todo if not (PAGES / t[1] / (t[2].rsplit(".", 1)[0] + ".json.gz")).exists()]
    todo.sort(key=lambda t: (t[0], (t[0], t[1]) in have, t[1], t[2]))
    todo = [t for j, t in enumerate(todo) if j % sn == si]
    if args.reverse:
        todo.reverse()
    log = open(V4 / f"s1_pages_{si}of{sn}{'_rev' if args.reverse else ''}.log", "a", encoding="utf-8")
    t_start, n_pages, failures = time.time(), 0, 0
    for j, (_, code, fn) in enumerate(todo, 1):
        stem = fn.rsplit(".", 1)[0]
        if (PAGES / code / f"{stem}.json.gz").exists() and not args.force:
            continue
        t0 = time.time()
        if args.text_pdfs_only:
            with fitz.open(RAW_KAP / code / fn) as _d:
                _tp = sum(1 for _pg in _d if len(_pg.get_text().strip()) >= MIN_CHARS)
                if _tp < 0.8 * max(1, _d.page_count):
                    continue
        global _ENGINE
        msg = ""
        for attempt in (1, 2):
            try:
                doc = process(RAW_KAP / code / fn, not (args.no_ocr or args.text_pdfs_only), args.ocr_max_page)
                write_pages(code, stem, doc)
                n_pages += doc["n_pages"]
                msg = f"{j}/{len(todo)} {code} {fn} pages={doc['n_pages']} ocr={sum('ocr' in p for p in doc['pages'])} sec={time.time() - t0:.1f}"
                failures = 0
                break
            except Exception as exc:  # a broken PDF must not stop the run; it is listed in the log and in the report
                msg = f"{j}/{len(todo)} {code} {fn} ERROR {type(exc).__name__}: {str(exc)[:200]}".replace("\n", " ")
                _ENGINE = None        # an inference error (e.g. the GPU ran out of memory) leaves the session unusable
                time.sleep(20)
        if "ERROR" in msg:
            failures += 1
            if failures >= 3:
                log.write(msg + "\nSTOPPED: three documents in a row failed\n")
                raise SystemExit("OCR stopped: three documents in a row failed (see the log)")
        log.write(msg + "\n")
        log.flush()
        if j % 25 == 0:
            print(msg, f"| total pages {n_pages}, {time.time() - t_start:.0f}s", flush=True)
        if args.pause:
            time.sleep(args.pause)
    print(f"DONE shard {si}/{sn}: {n_pages} pages in {time.time() - t_start:.0f}s (OCR memory: {MEMO_STATS})", flush=True)


if __name__ == "__main__":
    main()
