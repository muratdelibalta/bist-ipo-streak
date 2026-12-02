# bist-ipo-streak

**Forecasting the limit-up streak of Borsa Istanbul IPOs before trading starts (2021–2026).**
AIE683 Machine Learning term project (Hacettepe University, Graduate School of Informatics). Author: Murat Delibalta.

After listing, a Borsa Istanbul IPO often closes at its +10 % upper price limit for several days in a row. The project
forecasts the length of this run in five ordered classes (0, 1–3, 4–6, 7–9, 10+ days) at two moments before the first
trade: **t0**, when the last offer document is published, and **t1**, when the allocation results are published. This
repository holds the data set, the code that builds it from public documents, and the analysis code.

Target venues: **IEEE IISEC 2027** (conference paper), then an extended version for **Borsa Istanbul Review**;
dates and milestones in `docs/ROADMAP.md`.

> **Status (3 December 2026).** `data/dataset/v4_build22/` is the **complete data set**: every IPO and every column
> we collected (232 IPOs, 125 columns). **Version 5** (`data/dataset/v5/`) selects from it the columns used in this
> project, i.e. in the progress report and the IISEC 2027 paper: 232 IPOs, 95 columns, of which 8 offer-and-company
> inputs (t0), 3 demand inputs (t1) and 8 recent-market variables at each decision time. The selection is made without
> looking at the target and is recorded with its reasons in `data/manual/v5_feature_selection.csv` (summary in
> `docs/DEVIATIONS.md`, section C); the models are trained on v5. One IPO
> that the universe step had missed (HATSN, first trading day 2023-09-22) will be added in a later build. Results will
> be added here.

## The data set

`data/dataset/v4_build22/dataset_v4.csv` — one row per IPO, 125 columns, raw units (sha256 in `dataset_v4.sha256`).
A descriptive analysis of it (no model) is in `notebooks/veri_seti_analizi_build22.ipynb`.

| block | columns | known at | content |
|---|---|---|---|
| identity, label | `code` … `t_offer_first`, `streak`, `streak_class`, `censored` | – | dates, the limit-up streak from the exchange bulletins |
| O | `o_*` (11) | t0 | offer terms: price, size, free float, existing shares sold, discount, price stabilisation, use of proceeds, lead manager's IPO count |
| C | `c_*` (11) | t0 | company and valuation: firm age, margin, growth, ROE, equity/assets, P/E, EV/EBITDA, P/B, net debt/EBITDA, PEG |
| D | `d_*` (8) | t1 | demand and allocation: participants, demand multiples, retail share, post-offer P/E and P/B |
| R | `r_*_t0`, `r_*_t1` (2 × 24) | t0 / t1 | the recent IPO market and the stock market as known at each decision time |
| raw inputs | `x_*` | – | numerators, denominators, periods and sources of the ratios (not model features) |

Files next to it:

- `dataset_v4_columns.csv`: definition, unit and source of every model column, with its fill rate and status counts.
- `dataset_v4_status.csv`: how every C/O/D value was verified. **A2** the same amount in two documents (price
  report and audited statements); **A** two independent readings agree; **B+** one page, confirmed by a second OCR
  pass or the text layer; **M** entered by hand from a cited document page; **B** one reading; **X** withheld.
- `gaps_long.csv`, `gaps_summary.csv`: why each empty C/O/D cell is empty. Causes that start with "not defined" are
  structural (e.g. P/E of a loss-making company); the others are printed in a document but not (yet) read.
- `problems.csv`: everything the build flagged per IPO (conflicting readings, definition notes, withheld values).
- `fin_wide_final.csv`, `offer_wide.csv`, `results_wide.csv`: the inputs behind each value, with status and source.

Every value entered by hand is in `data/manual/` with its document, page and the reason; the checks behind them
(independent re-readings, comparisons with other data sets, page-image checks) are in `data/v4/verification/`.

## Repository layout

| path | content |
|---|---|
| `veri_seti_olustur.py` | **builds the data set with one command** (steps 0–5 below) |
| `dataset_v4/` | the build steps: document lists, page cache and OCR, readers of each document type, assembly, checks |
| `src/ipostreak/` | library of the frozen pipeline: exchange bulletins, KAP index, universe, labels, R block, models, evaluation |
| `scripts/01–08` | frozen pipeline: bulletins, KAP index, share-day panel, universe, KAP downloads, labels (see `docs/DATA.md`) |
| `tools/` | page reading list, OCR reproducibility test, the helpers used to check and enter values by hand |
| `notebooks/` | `veri_seti_analizi_build22.ipynb`: descriptive analysis of the complete data set v4 (Turkish; no model). `baseline_validation.ipynb`: baseline results under the leakage-free validation, on v5 (same functions as `scripts/run_baseline.py`) |
| `report_src/` | HTML report of the data set |
| `data/manual/` | every hand-made input, with document and page |
| `data/v4/` | frozen inputs of the build: `page_readings.csv` (which page was read how), KAP search hits, prospectus file list |
| `data/processed/`, `data/interim/` | frozen universe, labels and KAP index of the original pipeline |
| `data/ocr/` | text extracted by the original pipeline (used to check document links) |
| `data/raw/kap/<CODE>/index.json` | the KAP disclosures of each IPO with their publication times |
| `ANALYSIS_PLAN.md` | the analysis plan as fixed before any model was fitted |
| `docs/DEVIATIONS.md` | every departure from the plan, with the reason and the date |
| `docs/ROADMAP.md` | goal, target venues, deadlines and course milestones |
| `docs/DATA.md` | sources, universe and label rules, terms of use (original pipeline, steps 01–08) |
| `docs/history/DATA_LOG.md` | day-by-day log of the data set rebuild (Turkish) |
| `docs/references/` | the references of each stage with DOIs (the PDFs are not redistributed) |
| `docs/proposal/` | the course proposal |
| `tests/` | unit tests (`uv run pytest -q`) |

The notebooks need the `notebooks` dependency group (`uv sync --group notebooks`); to run one from the command line:
`uv run --group notebooks jupyter nbconvert --to notebook --execute --inplace notebooks/<name>.ipynb`.

## Reproducing the data set

All sources are public: the Public Disclosure Platform (KAP, `kap.org.tr`) for the offer documents and Borsa
Istanbul's daily bulletins for prices and the target. Nothing comes from a commercial data vendor.

**Exchange bulletins are never redistributed** (Borsa Istanbul's data terms). Every path below first downloads them
from the exchange's public file server and rebuilds the share-day panel (about 300 MB, an hour):

```bash
uv sync                                                    # Python 3.12, exact environment from uv.lock
uv run python scripts/01_download_bist_bulletins.py        # data/raw/bist/
uv run python scripts/03_build_bist_panel.py               # data/interim/bist_equity_panel.parquet
```

The build reads each document page only through the **page cache** (`data/v4/pages/`: the words of every page with
their coordinates, from the PDF's text layer or from OCR). Which pages were read, and how, is fixed in
`data/v4/page_readings.csv`, so the cache is the same whoever builds it.

| path | you need | time | what it gives |
|---|---|---|---|
| 1. use the data set | this repository | – | `data/dataset/` |
| 2. rebuild from the page cache | + data package 1 | minutes | the same data set, without the PDFs and without OCR |
| 3. rebuild from the documents | + data packages 1 and 2 | about 45 min | the same data set; every value can be checked on the page image |
| 4. rebuild from nothing | internet | days | downloads every document from KAP (4 s between requests) and runs OCR on about 63,000 pages on the CPU |

```bash
# path 2 or 3: unpack the data packages into the repository root, then
uv run python veri_seti_olustur.py --offline
# path 3 with OCR memory: pages already read are taken from an existing cache instead of being read again
OCR_HAFIZA=/path/to/other/data/v4/pages uv run python veri_seti_olustur.py --offline
# path 4
uv run python veri_seti_olustur.py
```

The output is `data/v4/out/dataset_v4.csv`; its sha256 is printed at the end and written to `dataset_v4.sha256`.
Path 3 was checked on 2 December 2026: a build from an empty page cache in a separate folder gave a byte-identical
data set; on 3 December the full offline build in this repository gave the same `dataset_v4.csv` (sha256
`410647e1…`) and `dataset_v4_status.csv` as the published copy in `data/dataset/v4_build22/`. OCR is deterministic: 240 pages read again gave the same text, and none of their 19,030 numbers changed
(`tools/ocr_tekrar_testi.py`).

OCR environment (only for paths 3 and 4, RapidOCR on the CPU):

```bash
uv venv .venv-ocr --python 3.12
uv pip install --python .venv-ocr/Scripts/python.exe --no-deps -r requirements-ocr.txt   # exact versions
```

## Data packages (Google Drive)

| package | content | size | link |
|---|---|---|---|
| 1. `bist-ipo-streak_page-cache.zip` | `data/v4/pages/` (page cache) and the saved KAP disclosure pages `data/raw/kap/<CODE>/*.html, *.txt` (publication times, subjects) | ≈ 0.7 GB | *to be added* |
| 2. `bist-ipo-streak_kap-documents.zip` | the KAP attachments (PDF) used by the data set, `data/raw/kap/<CODE>/*.pdf` | ≈ 9 GB | *to be added* |

Unpack both into the repository root; the folders fall into place. Each package comes with a `.sha256` file. The
documents are public KAP disclosures by the issuing companies and their brokers; they are shared for research and
remain the property of their authors.

## Analysis plan and deviations

The analysis is specified in `ANALYSIS_PLAN.md`, as it was fixed before any model was fitted: sample and target,
decision times and information sets, the forecasts and references, validation, hypotheses and tests. Every change
made since then (the data set rebuilt from the documents, the treatment of price-range offers, the definition of the
demand multiple, the reduced R block, …) is listed with its reason in `docs/DEVIATIONS.md`. No model has been fitted on
the present data set yet.

## License

Code: MIT (see `LICENSE`). Data: the data set is derived from public KAP disclosures and Borsa Istanbul bulletins;
see `docs/DATA.md` for the terms of use of each source.
