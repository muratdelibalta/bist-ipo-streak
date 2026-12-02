"""Text extraction from KAP attachments: text layer first, OCR for scanned pages.

Strategy
* ``pypdf`` extracts the text layer page by page. A page with fewer than ``MIN_CHARS`` characters is
  treated as scanned.
* Scanned pages are recognised with the Windows built-in OCR engine (Turkish language pack) through the
  PowerShell helper ``ocr_windows.ps1``. Optionally Tesseract (``tesseract`` on PATH, ``tur`` data) can be
  used instead by setting ``IPOSTREAK_OCR=tesseract``.
* Outputs are cached as UTF-8 text under data/ocr/<CODE>/<file>.txt with ``===== PAGE n =====`` separators,
  and the cached text is versioned with the repository, so the pipeline can be reproduced without OCR.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

from pypdf import PdfReader

from .paths import OCR

LOG = logging.getLogger(__name__)
MIN_CHARS = 80
PS1 = Path(__file__).with_name("ocr_windows.ps1")


def text_layer(pdf: Path) -> list[str]:
    """Text of each page from the PDF text layer ('' for image-only pages)."""
    try:
        reader = PdfReader(str(pdf))
    except Exception as exc:
        LOG.error("pypdf cannot open %s: %s", pdf, exc)
        return []
    out = []
    for page in reader.pages:
        try:
            out.append(page.extract_text() or "")
        except Exception:
            out.append("")
    return out


def is_scanned(pages: list[str]) -> bool:
    if not pages:
        return True
    text_pages = sum(1 for p in pages if len(re.sub(r"\s+", "", p)) >= MIN_CHARS)
    return text_pages < max(1, len(pages) // 2)


def ocr_windows(pdf: Path, out: Path, first: int = 1, last: int = 999, width: int = 2200) -> str:
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PS1), "-Pdf", str(pdf),
           "-Out", str(out), "-First", str(first), "-Last", str(last), "-Width", str(width)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"Windows OCR failed for {pdf}: {(r.stderr or '')[-500:]}")
    return (r.stdout or "").strip()


def ocr_tesseract(pdf: Path, out: Path, first: int = 1, last: int = 999, dpi: int = 300) -> str:
    """Tesseract backend (requires `tesseract` with `tur` data and `pdftoppm` on PATH)."""
    import tempfile
    if not shutil.which("tesseract") or not shutil.which("pdftoppm"):
        raise RuntimeError("tesseract/pdftoppm not found on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-f", str(first), "-l", str(last), "-png", str(pdf), f"{tmp}/p"], check=True)
        chunks = []
        for i, img in enumerate(sorted(Path(tmp).glob("p*.png")), first):
            r = subprocess.run(["tesseract", str(img), "-", "-l", "tur", "--psm", "6"], capture_output=True, text=True)
            chunks.append(f"===== PAGE {i} =====\n{r.stdout}")
        out.write_text("\n".join(chunks), encoding="utf-8")
    return f"tesseract pages={first}-{last}"


def extract(pdf: Path, code: str, force: bool = False, max_pages: int | None = None) -> Path:
    """Return the path of the cached text for ``pdf`` (creating it with the text layer or OCR)."""
    out_dir = OCR / code
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (pdf.stem + ".txt")
    if out.exists() and not force:
        return out
    pages = text_layer(pdf)
    if pages and not is_scanned(pages):
        body = "\n".join(f"===== PAGE {i} =====\n{p}" for i, p in enumerate(pages, 1))
        out.write_text(body, encoding="utf-8")
        LOG.info("%s: text layer, %d pages", pdf.name, len(pages))
        return out
    last = max_pages or 999
    backend = os.environ.get("IPOSTREAK_OCR", "windows")
    info = ocr_tesseract(pdf, out, 1, last) if backend == "tesseract" else ocr_windows(pdf, out, 1, last)
    LOG.info("%s: OCR (%s) %s", pdf.name, backend, info)
    return out


def read_pages(txt: Path) -> list[str]:
    body = txt.read_text(encoding="utf-8")
    parts = re.split(r"===== PAGE \d+ =====\n?", body)
    return [p for p in parts[1:]] if len(parts) > 1 else [body]
