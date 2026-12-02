# Data documentation

All inputs are public and are downloaded by the scripts in `scripts/`. Nothing in the modelling table comes
from a commercial data vendor. Raw downloads are cached locally (`data/raw/`, not versioned); extracted text
(`data/ocr/`) and all derived tables (`data/interim/`, `data/processed/`) are versioned so that every step can
be checked without re-downloading.

## 1. Borsa Istanbul daily bulletins (target variable)

| item | value |
|---|---|
| trading bulletin | `https://www.borsaistanbul.com/data/thb/YYYY/MM/thbYYYYMMDD1.zip` (semicolon CSV, cp1254) |
| price-limit bulletin | `https://www.borsaistanbul.com/data/thm/YYYY/MM/thmYYYYMMDD1.zip` |
| period | 2020-12-01 to the run date (about 1,490 trading days) |
| rows kept | ordinary shares (code suffix `.E`) |
| columns used | previous close, open, low, high, close, best bid/ask at close, volume, temporary-halt flag, gross settlement (thb); lower/upper limit, reference price, tick table, short-selling flag (thm) |
| first trading day | the first bulletin row of a new code has an EMPTY previous close |

**Limit-up streak** (`labels.py`): consecutive trading days from the first trading day on which the close
equals the published upper limit (or, with no trade at all, the best bid rests at the upper limit). It ends
at the first close below the limit. `locked_days` counts days with low = high = upper limit. Streaks that have
not ended by the data end are flagged `censored` (none in the current sample). Classes: 0, 1–3, 4–6, 7–9, 10+.

## 2. IPO universe

New equity codes in the bulletins since 2021-01-01 that have an SPK-approved offering document on KAP in the
75 days before the first trading day (`universe.py`, `scripts/04_build_universe.py`). New codes without such a
document are renamings, market transfers (e.g. from the pre-market platform), demergers or re-listings and are
excluded; they are listed with their best match scores in `data/interim/universe_review.md`. One manual override
(`data/manual/universe_overrides.csv`) removes a false name match. The result was cross-checked against a
commercial IPO list used in the pilot study: every IPO in that list is in the universe except two code changes
of already-included IPOs, and the universe contains 13 offerings of 2021–2023 that the commercial list lacked.

## 3. KAP disclosures (features)

| document | KAP subject | typical form | what we take |
|---|---|---|---|
| Tasarruf Sahiplerine Satış Duyurusu (sale announcement) | `tssd` | scanned PDF (OCR, first 12 pages) | shares offered, new vs existing, capital, price, sale and distribution method, allocation by investor group, price stabilisation, lock-up |
| Fiyat Tespit Raporu (price determination report) | `ftr` | scanned PDF (OCR, first 20 pages) | valuation discount; headline financials where the tables survive OCR (unit-free ratios only) |
| İzahname (prospectus), main document | `izahname` | scanned/text PDF | publication time only (t0); its text is not parsed |
| Halka arz sonuçları (results) | ÖDA by the lead broker / issuer, or the structured form since 2026 | text PDF or page text | participants (total, per group), demand multiples, allocation |
| Payların Borsa Birincil Piyasada Halka Arzı | Borsa Istanbul announcement | page text | sales on the exchange's primary market |

Publication timestamps define the decision times: **t1** = the first validated result announcement that names the
IPO (fallback: 18:00 on the trading day before listing), **t0** = the last offer document (sale announcement,
prospectus, price report, exchange primary-market announcement) published before t1. Company and offer features use
only documents published at or before t0; demand features use the result announcement at t1. No information
published after the first trade enters any feature.

Access: `POST https://www.kap.org.tr/tr/api/disclosure/members/byCriteria`, `GET /tr/Bildirim/{index}`,
`GET /tr/api/file/download/{id}` (attachments arrive inside a Java serialization wrapper that is stripped).
Requests are paced at one per 4 seconds; KAP answers HTTP 429 when polled faster.

## 4. Text extraction

Text layer via `pypdf`; scanned pages via the Windows built-in OCR engine (Turkish language pack) through
`src/ipostreak/ocr_windows.ps1`; optional Tesseract backend (`IPOSTREAK_OCR=tesseract`). Field extraction is
pattern based (`parse.py`); every value keeps its evidence snippet and a confidence tag in
`data/interim/fields_long.csv`; manual corrections go to `data/manual/field_overrides.csv` with their source.

## 5. Terms of use

Borsa Istanbul bulletin files and KAP disclosures are public documents. The repository redistributes derived
tables and extracted text, not the raw bulletin files or the original PDFs; the scripts re-download them.
