"""Project paths. Everything is relative to the repository root so the pipeline runs from any machine."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("IPOSTREAK_ROOT", Path(__file__).resolve().parents[2]))
DATA = ROOT / "data"
RAW = DATA / "raw"
RAW_BIST = RAW / "bist"
RAW_KAP = RAW / "kap"
OCR = DATA / "ocr"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
LOGS = ROOT / "logs"
MLRUNS = ROOT / "mlruns"

for _p in (RAW_BIST, RAW_KAP, OCR, INTERIM, PROCESSED, RESULTS, FIGURES, LOGS):
    _p.mkdir(parents=True, exist_ok=True)
