# Deviations from the analysis plan

`ANALYSIS_PLAN.md` is the plan as it was fixed before any model was fitted. This file lists every later change to the
data or the analysis, why it was made and when. It is updated with each version of the data set. Dates are 2026.
"User" is the author's decision; the reasons and the evidence are in `docs/history/DATA_LOG.md` and
`data/v4/verification/`.

## A. Data set v4 (29 November – 2 December): rebuilt from the documents

The plan's data set (v3) was built by pattern matching on OCR text. An audit on 29 November found errors that
pattern matching could not avoid (values from the wrong table, period or unit), so the data set was rebuilt:

1. **Page cache and readers.** Every page of every linked KAP document is cached with word coordinates (text layer or
   RapidOCR); readers parse tables by position; scanned statement pages are read twice (a second OCR pass without the
   text-direction classifier); a value read alike in the price report and the audited statements gets status A2.
2. **Status for every value** (A2, A, B+, B, M, X; see the README). Values outside plausibility bounds or contradicted
   by another reading are withheld (X) instead of being published.
3. **Hand entries only with document and page** (`data/manual/`), each read twice independently on the page image
   ("gap agents", 2 December) or checked on the page by the author's assistant; external checks (two other models'
   reviews of the data set) were used only as pointers: every value they proposed was read again on the page before
   it was entered (`data/v4/verification/chatgpt_check/verdicts.csv`, `astra_audit/`).
4. **New columns** (user, 30 November): price stabilisation, use of proceeds (investment, debt, working capital; coded
   twice independently, `data/manual/proceeds_coding_rules.md`), firm age, the lead manager's IPOs in the previous
   365 days, a financial-company flag. EBITDA is operating profit plus depreciation where both are printed, else the
   price report's own EBITDA.
5. **Universe corrections** (`data/manual/v4_universe_fixes.csv`): two entries that were not offerings removed, nine
   documents re-linked to the right issuer; prospectus search by publisher and time window (a name search had missed
   the prospectuses that brokers publish without the issuer's name).
6. **Which pages are read is an input** (`data/v4/page_readings.csv`, 2 December), so that a build from an empty cache
   gives the same data set (checked: byte-identical).

## B. Definitions fixed during the rebuild

| date | column(s) | plan / earlier rule | now | reason |
|---|---|---|---|---|
| 2 Dec (user) | `o_price` and every C ratio, `o_offer_size_tl`, `o_valuation_discount_pct` for the 4 offers sold with a price range | final price at t0 (plan, change 1) | **midpoint of the range** at t0, final price only in post-offer (t1) ratios and `x_price_final` | the final price is fixed after book-building and is t1 information (Hanley 1993; Lowry and Schwert 2004; Tütüncü 2020 for the discount) |
| 2 Dec | `t0` | latest offer document of the kinds tssd, ftr, prospectus (first part), exchange announcement | moved to the latest document of the same day that the readers use (23 IPOs, by 10 s to 3 h 50 min) | prospectus parts and audit reports published later that day were read; by the plan's definition t0 is the last offer document before t1 |
| 2 Dec | `o_price` | the exchange bulletin's base price of the first day | the price stated in the offer documents when it differs by at most 0.5 % | the base price is the offer price rounded to the price tick (4 IPOs) |
| 2 Dec | `d_demand_multiple` | the multiple printed in the result announcement | demanded nominal / planned offer without the additional sale as announced before the sale; the printed multiple only as a fallback | printed multiples included the additional sale or referred to an offer cut after the book-building (AKFIS, SEGMN: the existing shareholders' sale cancelled because demand fell short) |
| 2 Dec | `d_pe_post`, `d_pb_post` | empty unless the new shares actually issued are printed | also filled where the result announcement says all offered shares were sold (7 IPOs) or the sale announcement shows no capital increase (13 IPOs: 0 new shares) | `data/manual/realised_manual.csv` |
| 2 Dec (user) | values outside the plausibility bounds whose inputs were verified on the page (6 cells) | withheld | **published in the data set**; at modelling the plan's bound rule applies (treated as missing) | the data set shows what the documents say; the model follows the plan |
| 2 Dec (user) | use of proceeds, IHAAS and SDTTR | – | coded by the rules literally (IHAAS 68.86 / 0 / 0; SDTTR working capital 10) | `data/manual/proceeds_manual.csv` |

## C. Data set v5 (3 December): the columns this project uses

v4 is the complete data set; v5 (`data/dataset/v5/`, built by `dataset_v4/s6_release.py`) keeps the columns used in
the progress report and the IISEC 2027 paper. Every decision and its reason is in `data/manual/v5_feature_selection.csv`.
The selection was made **without the target**: it rests on missingness (structural / not yet read), the share of
single-reading values, identities that hold row by row, and Spearman correlations between features (the agent's
analysis of 3 December; the scripts did not read `streak` or `streak_class`).

1. **R block reduced to 8 variables per decision time** (user, 2 and 3 December): `r_n_ipos_90d`, `r_n_ipos_30d`,
   `r_last10_mean_obs_streak`, `r_n_running_streaks`, `r_days_since_last_ipo`, `r_mkt_ret_20d`, `r_mkt_vol_20d`,
   `r_n_scheduled_offerings` (of 24). The others repeat the same information: e.g. `r_last10_share_zero` and
   `r_pit_share_c0` are nearly identical (Spearman 0.996, largest difference 0.07), `r_last10_share_running` follows
   `r_n_running_streaks` (0.98), and the class shares add up to one. `r_regime_equal_alloc` (1 from 30 March 2023, the
   equal-allocation rule) was dropped on 3 December: it is constant in the training data of the first test window and
   1 for every test IPO of the later windows, so it cannot rank test IPOs; the cycle of the IPO market is followed by
   the counts and recent streaks above, and the plan's before/after-30-March split uses the date. The class shares
   `r_pit_share_c*`, `r_pitall_share_c*` stay in the file for the reference forecasts but are not model inputs.
2. **Company block reduced to firm age and market value** (user, 3 December): `c_firm_age_years`, `c_mcap_tl` kept; the
   nine ratios dropped (P/E equals P/B ÷ ROE for 216/216 IPOs; EV/EBITDA and net debt/EBITDA 23 % empty; PEG 31 % empty).
3. **Offer block** (user, 3 December): `o_offer_size_tl` dropped (it follows from market value, free float and the share
   of existing shares sold; Spearman 0.97 with `c_mcap_tl`), the three use-of-proceeds shares and `o_lead_ipos_365d`
   dropped (its 365-day window is cut short for the 52 IPOs of 2021). Kept: `o_price`, `o_free_float_pct`,
   `o_share_existing_pct`, `o_has_additional_sale`, `o_valuation_discount_pct`, `o_price_stabilisation`.
4. **Demand block** (user, 3 December): kept `d_participants`, `d_demand_multiple`, `d_alloc_retail_pct`; dropped the
   retail participant count (Spearman 1.00 with all participants), the retail and institutional demand multiples (68
   structural gaps each, 0.90 and 0.80 with the total multiple) and the post-offer P/E and P/B (copies of the t0 ratios).
5. **Blocks C and O merged into one block O** (offer and company, known at t0; user, 3 December). In the plan C and O
   always enter together, so the information ladder and the hypotheses are unchanged; only the names change:
   t0: C+O → **t0: O**, t0: C+O+R → **t0: O+R**, t1: C+O+D → **t1: O+D**, t1: C+O+D+R → **t1: O+D+R**. The column
   names keep their v4 prefixes (`c_firm_age_years`, `c_mcap_tl`) so that they match the status and gap files.
6. **`label_known_at` added** (the close of the 10th trading day), so that the validation runs without exchange data.

Model inputs in v5: O 8, D 3, R 8 per decision time; t0: O 8, t0: O+R 16, t1: O+D 11, t1: O+D+R 19 features.

**Fixed before any model was run on v5 (3 December): sensitivity of the market windows.** `r_mkt_ret_20d` and
`r_mkt_vol_20d` use 20 trading days (about one calendar month), as in the original pipeline. The window is not chosen
by comparing results; the final paper reports the main results with 20 days and, as a sensitivity analysis whatever
its outcome, the same runs with 10- and 30-day windows (Spearman at t0: returns 10/20 0.77, 20/30 0.82; volatility
10/20 0.70, 20/30 0.85).

## D. Validation (as implemented in `src/ipostreak/validation.py`)

1. **Training cut-off at the earliest decision time of the test window.** A training IPO must have its class settled
   (`label_known_at`) before the earliest t0 (or t1) of the window's test IPOs, not merely be listed before the window:
   an IPO listed shortly before the window may still be at the limit when the first test IPO is forecast.
2. **Model inputs:** values outside the plausibility bounds are treated as missing (plan); heavy-tailed amounts and
   counts (`o_price`, `c_firm_age_years`, `c_mcap_tl`, `d_participants`, `d_demand_multiple`) enter as log(1 + x).
3. **The demand rule's variable** is log participants per million TL offered at the final price
   (`x_price_final`), the price fixed at t1.

## E. Planned for a later build

1. **HATSN added** (user, 3 December). Hat-San Gemi (first trading day 2023-09-22, about 13 consecutive limit-up
   closes) is a real IPO that the frozen universe step excluded because the KAP documents name the issuer "Hat-San"
   and the bulletin "HATSAN"; all earlier versions of the data set (v1–v4) lacked it. The other new codes excluded for
   the same reason are checked again (`data/interim/universe_auto.csv`).
