# bist-ipo-streak

**Forecasting the limit-up streak of Borsa Istanbul IPOs before trading starts (2021–2026).**
AIE683 Machine Learning term project (Hacettepe University, Graduate School of Informatics). Author: Murat Delibalta.

After listing, a Borsa Istanbul IPO often closes at its +10 % upper price limit for several days in a row. The project
forecasts the length of this run in five ordered classes (0, 1–3, 4–6, 7–9, 10+ days) at two moments before the first
trade: **t0**, when the last offer document is published, and **t1**, when the allocation results are published. This
repository holds the data set, the code that builds it from public documents, and the analysis code.

Target venues: **IEEE IISEC 2027** (conference paper), then an extended version for **Borsa Istanbul Review**;
dates and milestones in `docs/ROADMAP.md`.

> **Status (3 December 2026).** `data/dataset/v4_build23/` is the **complete data set**: every IPO and every column
> we collected (233 IPOs, 125 columns). **Version 5** (`data/dataset/v5/`) selects from it the columns used in this
> project, i.e. in the progress report and the IISEC 2027 paper: 233 IPOs, 69 columns, of which 8 offer-and-company
> inputs (t0), 3 demand inputs (t1) and 8 recent-market variables at each decision time. The selection is made without
> looking at the target and is recorded with its reasons in `data/manual/v5_feature_selection.csv` (summary in
> `docs/DEVIATIONS.md`, section C); the models are trained on v5. The extended journal version is planned to use all
> columns of the complete data set (see below). Build 23 added the IPO that the universe step had missed
> (HATSN, first trading day 2023-09-22; no other IPO is missing) and the corrections of the second readings
> (`docs/DEVIATIONS.md`, section E); build 22 (232 IPOs) stays in `data/dataset/v4_build22/`. Results of the
> progress report, on the current v5 (`f9f89ac7…`, 233 IPOs, warm-up of the first 11 IPOs, the classifier group next
> to the ordinal models, fixed hyper-parameters): `results/baseline/` (`scripts/run_baseline.py` and
> `notebooks/baseline_validation.ipynb` give the same numbers). Weekly refits and time-ordered tuning follow for the
> IISEC paper (`docs/ROADMAP.md`).

## The data set

Two versions, one row per IPO, raw units, each with its sha256:

| version | file | columns | used for |
|---|---|---|---|
| **v5** | `data/dataset/v5/dataset_v5.csv` | 79 | this project: the progress report and the IISEC 2027 paper |
| v4 build 23 | `data/dataset/v4_build23/dataset_v4.csv` | 125 | the complete data set: everything collected, v5 is a selection of it |
| v4 build 22 | `data/dataset/v4_build22/dataset_v4.csv` | 125 | the previous build (232 IPOs, before HATSN and the second readings) |

### v5: the columns of this project

| block | known at | model inputs | content |
|---|---|---|---|
| **O** offer and company | t0 | `o_price`, `o_free_float_pct`, `o_share_existing_pct`, `o_has_additional_sale`, `o_valuation_discount_pct`, `o_price_stabilisation`, `c_firm_age_years`, `c_mcap_tl` (8) | offer price (range midpoint for the 4 offers sold with a price range), free float, share of existing shares sold, additional sale, valuation discount, price stabilisation, firm age, market value at the offer price |
| **D** demand and allocation | t1 | `d_participants`, `d_demand_multiple`, `d_alloc_retail_pct` (3) | investors allotted shares, demand multiple, share allotted to retail investors |
| **R** recent market | t0 and t1 (`_t0`, `_t1`) | `r_n_ipos_90d`, `r_n_ipos_30d`, `r_last10_mean_obs_streak`, `r_n_running_streaks`, `r_days_since_last_ipo`, `r_mkt_ret_20d`, `r_mkt_vol_20d`, `r_n_scheduled_offerings` (8 per decision time) | IPOs listed in the last 90 / 30 days, the mean streak of the last 10 IPOs as observed so far, streaks still running among the last 30, days since the last IPO, 20-day return and volatility of the market (daily median return of all shares), offerings announced but not yet listed |

Other columns: identity, dates and target (`code`, `name_bist`, `first_day`, `t0`, `t1`, `t_offer_first`, `streak`,
`streak_class`, `streak_class_name`, `censored`, `label_known_at`); class shares of the ten latest IPOs used by the
point-in-time recency rule (`r_pit_share_c0…c4`, at t0 and t1); 21 raw inputs `x_*` behind the v5 columns (shares, capital, price
range and final price, realised sale, result-document details; not model features). Information sets of the analysis: t0: O (8 inputs), t0: O+R (16), t1: O+D (11),
t1: O+D+R (19). The plan's blocks C (company) and O (offer) are reported as one block O; the column names keep their
v4 prefixes. A descriptive analysis (no model) is in `notebooks/veri_seti_analizi_v5.ipynb`.

**Complete extraction, focused selection.** From the start, the documents were read in full (OCR and every reader),
so the complete data set v4 holds every column extracted: besides the v5 columns, the company's earnings, revenue and
valuation ratios (profit margin, revenue growth, ROE, equity/assets, P/E, P/B, EV/EBITDA, net debt/EBITDA, PEG), the
offer size, the use of proceeds, the lead manager's recent IPOs, the retail and institutional demand multiples and
the post-offer P/E and P/B. This study (the progress report and the IISEC 2027 paper) uses only the v5 columns; the
extended version for Borsa Istanbul Review is planned to use all columns of the complete data set. Every decision and
its reason: `data/manual/v5_feature_selection.csv`.

### v4 build 23: the complete data set

| block | columns | known at | content |
|---|---|---|---|
| identity, label | `code` … `t_offer_first`, `streak`, `streak_class`, `censored` | – | dates, the limit-up streak from the exchange bulletins |
| O | `o_*` (11) | t0 | offer terms: price, size, free float, existing shares sold, discount, price stabilisation, use of proceeds, lead manager's IPO count |
| C | `c_*` (11) | t0 | company and valuation: firm age, margin, growth, ROE, equity/assets, P/E, EV/EBITDA, P/B, net debt/EBITDA, PEG |
| D | `d_*` (8) | t1 | demand and allocation: participants, demand multiples, retail share, post-offer P/E and P/B |
| R | `r_*_t0`, `r_*_t1` (2 × 24) | t0 / t1 | the recent IPO market and the stock market as known at each decision time |
| raw inputs | `x_*` | – | numerators, denominators, periods and sources of the ratios (not model features) |

A descriptive analysis of build 22 is in `notebooks/veri_seti_analizi_build22.ipynb`. Files next to each data set
(`dataset_v4_*` in v4, `dataset_v5_*` in v5, restricted to its columns):

- `*_columns.csv`: definition, unit and source of every model column, with its fill rate and status counts (v5 adds
  `block_v5`).
- `*_status.csv`: how every C/O/D value was verified. **A2** the same amount in two documents (price
  report and audited statements); **A** two independent readings agree; **B+** one page, confirmed by a second OCR
  pass or the text layer; **M** entered by hand from a cited document page; **B** one reading; **X** withheld.
- `gaps_long.csv` (v4 also `gaps_summary.csv`): why each empty C/O/D cell is empty. Causes that start with "not
  defined" are structural (e.g. P/E of a loss-making company); the others are printed in a document but not (yet) read.
- `problems.csv`: everything the build flagged per IPO (conflicting readings, definition notes, withheld values).
- v4 only: `fin_wide_final.csv`, `offer_wide.csv`, `results_wide.csv`, the inputs behind each value, with status and
  source. v5 only: `feature_selection.csv`, the column decisions.
- `code_manifest.sha256`: the SHA-256 of everything the build ran on. v4: the build scripts (`dataset_v4/*.py`,
  `veri_seti_olustur.py`), the shared code in `src/ipostreak/`, the manual inputs, the page list and the environment
  lock (`pyproject.toml`, `uv.lock`). v5: the source `dataset_v4.csv`, `s6_release.py`, `src/ipostreak/`, the column
  decisions and the lock. From the repository root, `sha256sum -c data/dataset/v5/code_manifest.sha256` (and the same
  for `data/dataset/v4_build23/`) shows whether the code in a checkout is the code the data were built with.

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
| `notebooks/` | `veri_seti_analizi_build22.ipynb`: descriptive analysis of the complete data set v4 (Turkish; no model). `veri_seti_analizi_v5.ipynb`: the same for v5. `baseline_validation.ipynb`: baseline results under the leakage-free validation, on v5 (same functions as `scripts/run_baseline.py`) |
| `results/baseline/` | per-IPO forecasts, mean RPS, paired tests, the ordinal-versus-classifier comparisons (`exploratory.csv`, `group_means.csv`), Brier scores and the permuted-target control, written by the script and the notebook; `run.json` holds the MLflow run id |
| `mlflow.db`, `mlruns/` | MLflow store of `scripts/run_baseline.py` (experiment `progress_report_v5`; git-ignored, rebuilt by running the script); view with `uv run mlflow ui --backend-store-uri sqlite:///mlflow.db` |
| `report_src/` | HTML report of the data set |
| `data/manual/` | every hand-made input, with document and page |
| `data/v4/` | frozen inputs of the build: `page_readings.csv` (which page was read how), KAP search hits, prospectus file list |
| `data/processed/`, `data/interim/` | frozen universe, labels and KAP index of the original pipeline |
| `data/ocr/` | text extracted by the original pipeline (used to check document links) |
| `data/raw/kap/<CODE>/index.json` | the KAP disclosures of each IPO with their publication times |
| `ANALYSIS_PLAN.md` | the analysis plan as fixed before any model was fitted, with the amendment of 3 December (ENS) |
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
`410647e1…`) and `dataset_v4_status.csv` as the published copy in `data/dataset/v4_build22/`. Build 23 (3 December):
the offline build from step 2 gave `dataset_v4.csv` sha256 `b4ccbe23…` and v5 `6ce3969f…`, byte-identical to the
step-by-step run it repeated; the HATSN pages were added to the frozen page list `data/v4/page_readings.csv`. After
Astra's review the same evening (six values entered by hand with document and page, `data/manual/demand_manual.csv`;
`docs/DEVIATIONS.md` E.9) the offline build from step 2 gives `dataset_v4.csv` `59c070a2…` and v5 `0f6e8eaf…`; after
the class shares of all earlier IPOs were dropped from v5 (E.11), v5 is `f9f89ac7…` (69 columns, v4 unchanged). OCR is deterministic: 240 pages read again gave the same text, and none of their 19,030 numbers changed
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
demand multiple, the column selection of v5, …) is listed with its reason in `docs/DEVIATIONS.md`. The column
selection of v5 was committed (7369ea0) before the first model was fitted on it; the baseline results followed on
3 December 2026 (`results/baseline/`). After the first run, ENS was redefined as the mean of the five ordinal models
(the plan's ENS also held the random forest); the plan's amendment and `docs/DEVIATIONS.md` (E.15) give the primary
tests with both definitions (`scripts/ens_plan_check.py`).

## License

Code: MIT (see `LICENSE`). Data: the data set is derived from public KAP disclosures and Borsa Istanbul bulletins;
see `docs/DATA.md` for the terms of use of each source.
