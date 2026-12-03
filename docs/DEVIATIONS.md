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
   `r_pit_share_c*` stay in the file for the point-in-time recency rule; they are not model inputs. The class shares
   of all earlier IPOs, `r_pitall_share_c*`, are used by no forecast of the current validation; they stayed in the
   file until the author decided (correction, 3 December: an earlier version of this note said the climatology used
   them; the climatology uses the class frequencies of the training IPOs) and were dropped on 3 December (E.11).
2. **Company block reduced to firm age and market value** (user, 3 December): `c_firm_age_years`, `c_mcap_tl` kept; the
   nine earnings, revenue and valuation ratios are not used in this study. The documents were read in full, so v4
   keeps them; this study uses a focused set of inputs, and the extended version for Borsa Istanbul Review is planned
   to use all columns of v4 (`docs/ROADMAP.md`). Further notes on these columns: P/E equals P/B ÷ ROE for 216/216 IPOs; EV/EBITDA and net debt/EBITDA
   23 % empty; PEG 31 % empty.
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
7. **Raw inputs of unused columns removed** (user, 3 December): the 16 raw inputs `x_*` behind the columns v5 does not
   use (the financial statements, the lead manager, the financial-company flag) are not in v5; v4 keeps them. v5 keeps
   21 raw inputs behind its own columns, for traceability; none is a model input (two of them give the demand
   references' variable at t1). The file has 79 columns; the model inputs are unchanged.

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

## E. Build 23 (3 December): one IPO added, second readings, corrections

1. **HATSN added** (user, 3 December). Hat-San Gemi (first trading day 2023-09-22, 13 consecutive limit-up closes,
   class 10+) is a real IPO that the frozen universe step excluded: the name match scored 0.5 < 0.6 because KAP writes
   "Hat-San" and the bulletin "HATSAN". All earlier versions of the data set (v1–v4 build 22) lacked it. It enters
   through `data/manual/universe_overrides.csv` (its KAP disclosure numbers); its documents were downloaded by
   `scripts/05_kap_download_docs.py --codes HATSN` and read by the same build as every other IPO (step 0 with
   `s0f_kap_search.py --codes HATSN`, so KAP was not asked again for the other IPOs). Its label comes from
   `scripts/08` (the other 234 rows of `labels.csv` unchanged). Its founding year needed a manual row (below); its two
   single-reading values were checked on the page (no additional sale, prospectus item 25.2.5 "Yoktur"; no price
   stabilisation, item 26.5 "Planlanmamaktadır"). The data set now has **233 IPOs**.
2. **Search for other missing IPOs**: none found (`data/v4/verification/missing_ipo_search/REPORT.md`, scripts in
   `tools/eksik_arz_arama/`): the 39 new codes left out have no offer documents (renamings, a merger listing), the
   three IPO offers that no IPO links to (Dünya Varlık Yönetim, MİSH Dekorasyon, Bewen Enerji) never listed in the
   sample period, and no code first trades after the end of the first-day file.
3. **Second readings of single-reading values** (`data/v4/verification/second_reading/`): every value read again by
   an agent on the page, each correction checked on the page by the author's assistant before it was entered.
   * `o_has_additional_sale`: 196 values read again: all 185 zeros (confirmed), 10 sampled ones (confirmed) and
     EMPAE, **corrected 1 → 0** (prospectus item 25.2.5 "Ek satış planlanmamaktadır"). The 195 confirmed values:
     status B → A; the other 37 ones remain single readings (B).
   * Offered shares read from the result table only (46 IPOs): 45 confirmed by a t0 document (status B → A);
     **ARMGD** (45,830,000, not 54,996,000) and **MEGMT** (53,000,000, not 62,750,000): the result table's number
     included the additional sale. This changes their free float, share of existing shares sold and demand multiple
     (demanded / planned nominal without the additional sale, the column's definition).
   * `c_firm_age_years` (founding year of the issuer as a legal entity; a change of legal form or title, a predecessor
     business, a parent or an absorbed company are not its founding): 120 single-reading years read again; 116
     confirmed (114 in two documents: status B → A; BORSK and KTSKR one document, stay B), **4 corrected**: PRDGS
     2013 → 2021 (a subsidiary's year), EUREN 1984 → 1993 (an absorbed company), SOKE 1963 → 1961 (the mill, not the
     company), ORCAY 1985 → 1986 (prospectus item 6.1.3 and price report). Earlier the same day: YIGIT 1981, BALSU
     2001 (was withheld), HUNER 2014, HRKET 1985; HATSN 2008 (item 6.1.3; the 2007 in note 1 is its parent).
   The code: `s3_offer.py` and `s3f_firm_age.py` read the second-reading files (B → A where the same value was found)
   and accept manual rows for offered shares and the additional-sale flag (`offer_manual.csv`, document and page).
4. **Same-day listings in the R block made deterministic** (`src/ipostreak/features.py`). Earlier IPOs were sorted by
   first day only; for IPOs listed on the same day (14 days) the row order of the input decided which one fell into
   the last-5 / last-10 window. Adding HATSN reordered the rows and changed two IPOs of March 2023 (EKSUN, AKFYE:
   TERA and AHGAZ, both 22.12.2022, at the edge of the window). Ties are now broken by the code. After the fix, no R
   value at a decision time before HATSN's first offer document (2023-09-08) differs from build 22; the R values of
   22 IPOs change: the 19 listed after HATSN, which now count it among the earlier IPOs, and GIPTA, ADGYO and
   REEDR, listed just before it, whose count of scheduled offerings now includes it.
5. **`scripts/04_build_universe.py`**: the override loop wrote a text value into a float column (an error under pandas 3);
   it now casts the index columns and sets only columns that exist.
6. The three cells left empty in the v5 model inputs at first (the total demand multiple of BASGZ, KZBGY and BALSU,
   withheld as "not printed", status X) were filled later the same day after a check on the page (item 9): the
   demand was printed, it equalled the offer.
7. **Code manifests cover all the code a build runs** (user, 3 December). `code_manifest.sha256` of the v4 build
   (written by `veri_seti_olustur.py`) listed `dataset_v4/*.py`, the manual inputs and the page list, but not
   `src/ipostreak/*.py`, which the steps import (`kap` and `universe` in step 0, `features` in steps 5 and 6: the R
   block and `label_known_at`), nor the environment lock. It now also lists `src/ipostreak/*.py`, `pyproject.toml` and
   `uv.lock`. Step 6 now writes its own `data/dataset/v5/code_manifest.sha256`: the SHA-256 of the source
   `dataset_v4.csv` and of `s6_release.py`, `src/ipostreak/*.py`, `v5_feature_selection.csv` and the lock files. Rerun
   with `--offline --from 6`: `dataset_v4.csv` (b4ccbe23…) and `dataset_v5.csv` (6ce3969f…) unchanged byte for byte;
   the frozen `data/dataset/v4_build23/code_manifest.sha256` was replaced by the new one. (The old manifest also held
   an outdated hash of `s6_release.py`, whose default source folder had been changed after the build; that change
   does not affect the output.) The `.sha256` files are now written with LF line ends on every system; with the CRLF
   ends Windows wrote, `sha256sum -c` could not read the file names. The v5 manifest names its source by the published
   copy with the same bytes (`data/dataset/v4_build23/dataset_v4.csv`), since `data/v4/out` is not in the repository.
   All four files (`dataset_v4.sha256`, `dataset_v5.sha256` and the two manifests) pass `sha256sum -c` from the
   repository root or their folder.
8. **KLSYN valuation discount kept at 42%** (user, 3 December). The price report (`ftr_1002956_1.pdf` p. 37, section 9
   and Table 52) applies a 42% IPO discount to the value of the furniture business (DCF and multiples, TL 324 m) and
   adds the Büyükdere land (TL 300 m) without discount, giving a pre-offer value of TL 488 m. The discount on the
   total (1 − 488/624 = 21.8%) is a derived figure, not the one declared; the column records the declared discount,
   as for every other IPO.
9. **Astra's review of v5** (3 December, `AIE683-paper/v5_veri_seti_eksik_ve_hata_raporu.html`). Each finding was
   checked on the page image before anything was changed; the changes are rows of the new
   `data/manual/demand_manual.csv` (value, document, page, evidence; status M), read by `s5_assemble.py`.
   * **Demand multiple of BASGZ, KZBGY, BALSU: 1.00** (were withheld). The rule that withholds a multiple when the
     demand column equals the distribution and the plan and no multiple is stated assumed the demand was not printed.
     In these three tables every group received what it asked for: groups below their plan (BASGZ retail 46.9 m of
     63 m planned, foreign institutions 2 m of 10.5 m; KZBGY retail 9.9 m of 36 m) and others above it filled the
     offer. Total demand equalled the offer. Second source for BASGZ and KZBGY: SPK, *2021 yılı pay ilk halka arzları
     özet durum tablosu* (talep edilen pay 175,000,000 and 60,000,000; talebin halka arza oranı 1). For BALSU (2025,
     no SPK table yet) the press reported that retail investors received all the lots they asked for. The rule stays
     for other IPOs; the three exceptions are listed with their evidence.
   * **Retail share of the distribution, YEOTK 99.70 → 99.7686 and PCILT 99.83 → 99.8517.** Their tables split
     domestic retail into natural persons and non-institutional legal persons; the reader took the natural persons'
     share only, while the investor count (and the announcement's own text, "yurt içi gerçek ve tüzel kişi") covers
     both. A search of all result announcements found no third table of this form.
   * **ISSEN applicants 85,082** (raw column, was withheld): the total of the table's demand column.
   * Column notes of `v5_feature_selection.csv` brought up to date: `o_has_additional_sale` (195 A, 37 B, 1 M after
     the second reading, not "all B"), `d_demand_multiple` (150 A, 78 B, 5 M), `x_result_corrected` (it flags a
     changed value between the first and last result announcement, not that KAP published a correction: TNZTP, SVGYO
     and BKRGY published corrections that change no value read), `x_applicants`, `x_price_low/high`,
     `x_participants_retail_high` (why they are empty).

   Not changed, with the reason:
   * **Demand before or after duplicate screening.** Exchange-sale announcements print the unfiltered demand, the
     demand after duplicate orders are removed, or both, and the multiple mixes the two: before screening for KTSKR,
     EGEPO, YEOTK, KIMMR, SEGYO, OBASE, MARBL, KBORU, BESTE (SKYMD and SMRVA print no other), after it for PCILT,
     ENSRI, ONRYT, OZYSR and MAREN (difference 1–4 %). 107 announcements mention filtering or screening in some form,
     so one definition needs a systematic second reading of all of them; changing nine values by hand would only
     move the mixture. **Open**, to be done before the final results.
   * **The R block before 2021.** The R values of the first IPOs of 2021 are computed from 2021 IPOs only (ISKPL has
     no earlier IPO at all: 4 empty model cells), while IPOs of 2019–2020 were public at those decision times. Astra
     computed ISKPL's values from 14 IPOs of 2019–2020; filling only ISKPL would mix two histories. The right fix
     extends the label history used by the R block (not the sample) to 2019–2020 for every IPO, from the exchange
     bulletins. **Open**, a decision for the author; it affects training rows of 2021 only, no test IPO.
   * Order counts (27 announcements) are not entered as applicants (an investor can place several orders); GENIL's
     two totals (51,564 in the table, 51,574 in the text) stay unresolved; IZENR's 67 % (printed) against 66.67 %
     (from the nominal amounts) is the printed value, as for every other IPO.
   Rebuilt offline from step 2: `dataset_v4.csv` sha256 59c070a2…, `dataset_v5.csv` 0f6e8eaf…; 6 cells differ from
   the first build 23 (the 3 multiples, 2 retail shares, 1 applicant count). The O and D model inputs have no empty
   cell left.
10. **Warm-up: the first 11 IPOs are never training rows** (the author's decision, 3 December, taken before any
   result on the current data set; `validation.warmup`, used by `validation.folds`). The R block looks back at the
   last 10 IPOs and the last 90 days; the sample has no IPO before 2021, so for the IPOs with fewer than 10 earlier
   IPOs at t0, or a t0 less than 90 days after 1 January 2021, these windows are incomplete: ISKPL, TRILC, NTGAZ,
   MTRKS, TUREX, QUAGR, GWIND, BIOEN, AYDEM, CANTE, ZRGYO (listed 28 January – 6 May 2021; 21 R values with a short
   window, 4 empty). The R history was not extended before 2021 (the author's decision). These 11 IPOs stay in the
   data set as history (their streaks enter the R block of later IPOs; dropping them as history would only move the
   short windows to the next 11 IPOs) but are training rows of no forecast: learned models and reference rules alike
   (the most frequent class, climatology, the last-10 rule and the demand rules learn from training rows; the
   point-in-time rule uses the shares at each test IPO's decision time, all after 2022). Judged at t0, so both decision
   times train on the same IPOs. Training sets: 74 (t0) / 76 (t1) to 202 IPOs instead of 85 / 87 to 213; the 143 test
   IPOs are unchanged. Checked without fitting a model: no warm-up IPO is a training row of any window, and the 222
   IPOs used for training or testing have no empty cell in the 27 model inputs (notebook `veri_seti_analizi_v5`,
   sections 9 and 13). After the warm-up every window lies inside the sample, except the count of running streaks
   among the 30 latest IPOs, which has fewer than 30 IPOs for the 12th to 30th IPO; that count is still complete,
   because no IPO before 2021 was at the limit in 2021 (the exchange panel: ARZUM's streak ended on 30 December 2020,
   KRVGD's on 11 December). The market return and volatility use the panel from 1 December 2020 and are complete
   for every IPO.
11. **`r_pitall_share_c*` dropped from v5** (the author's decision, 3 December, without the target). The ten class
   shares of all earlier IPOs (t0 and t1) were used by no forecast; "all earlier IPOs" depends on where the sample
   starts (more so after the warm-up), and the climatology already uses all earlier IPOs. They stay in the complete
   data set (v4). v5: 69 columns (27 model inputs, 10 class shares of the point-in-time rule, 21 raw inputs, 11
   identity, date and target columns), `dataset_v5.csv` sha256 f9f89ac7…; v4 unchanged (59c070a2…). The validation
   code took these columns only if present (`validation.run`, meta), so no forecast changes.
12. **Input treatment and refitting, decided on 3 December before any result on the current data set.**
   * log(1 + x) stays on the five inputs fixed before the first run: offer price, firm age, market value, investors
     allotted shares, demand multiple. No other input is logged (the author's decision; the days since the last
     listing, skewness 5.5 at t0 and 6.3 at t1, were proposed and not taken).
   * Refitting stays half-yearly (eight windows), as in the plan. Refitting at every listing week is planned for the
     IISEC version (the author's decision; noted, not done).
   * No hyper-parameter tuning in the progress report (fixed settings, as in the plan); nested, time-ordered tuning
     is planned for the IISEC version (`docs/ROADMAP.md`).
13. **A classifier group next to the ordinal families** (the author's decision, 3 December, before any result on the
   current data set). Four standard nominal multi-class classifiers that ignore the order of the classes are added
   and reported as a second group, to show whether using the order helps: multinomial logistic regression (C = 1),
   an RBF support vector machine (C = 1, probabilities by Platt scaling inside the training rows, 3 folds), and
   HistGradientBoosting and LightGBM multi-class with the settings of the ordinal stacked LightGBM (300 trees,
   learning rate 0.03, 7 leaves). Median imputation fitted on the training rows, scaling for the first two, no class
   weights, no tuning (`models.NominalClassifier`, `validation.CLASSIFIERS`). The random forest of the plan is itself
   a nominal classifier and stays among the six families. With this decision ENS, the primary forecast, and the
   hypotheses H1 and H2 were left unchanged (ENS the mean of the plan's six families); ENS was changed later, after
   the first run (15). XGBoost was proposed by the author and not added
   (it is not in the locked environment). In the report the random forest is shown among the classifiers (the
   author's decision), the small perceptron apart; three exploratory comparisons of the ordinal models with the
   classifiers were fixed before the run (`validation.exploratory`).
14. **Rules of the v4 era removed from the validation** (the author's decision, 3 December; v5 is the final dataset).
   None of them changed a number: the run before and after the removal gives the same tables.
   * The plan's 30 % sparse-feature rule (an input is used in a window only if observed in at least 30 % of its
     training IPOs, and not constant): after the warm-up no model input is missing in any training or test row, and
     the rule never removed an input in any window.
   * The plausibility bounds applied in the model (values outside them treated as missing): no value of a v5 model
     input lies outside them.
   * The point-in-time rule on the class shares of all earlier IPOs (`rule_all_pit`), which read the dropped
     `r_pitall_share_c*` columns, and the fallback that computed `label_known_at` from the exchange panel (v5 carries
     the column).
   The results are logged to MLflow from the same run (`scripts/run_baseline.py`; experiment `progress_report_v5`,
   local store `mlflow.db`; parameters: the dataset's and the code's SHA-256, the git commit, the validation design and
   every fixed hyper-parameter; one nested run per forecast). The parent run id is in `results/baseline/run.json`.
   The reference rules were reviewed: the "last ten IPOs" rule and climatology use the window's training IPOs (the
   IPOs settled before the window's cut-off, outside the warm-up), not every IPO listed before each decision time;
   the text of the paper now says so. The point-in-time rule is the one that uses the IPOs listed before each
   decision time.
15. **ENS without the random forest** (the author's decision, 3 December, taken after the first run on the current
   data set had been seen). ENS, the primary forecast of H1 and H2, is now the equal-weight mean of the class
   probabilities of the five ordinal models (`validation.ENS_MEMBERS`). The plan's ENS (section 3) also held the
   random forest. Reason: the random forest is a nominal classifier and is reported with the classifier group (13),
   so the ensemble now combines only the models that use the order of the classes. The random forest stays among the
   families of H3. Because the change came after results had been seen, both definitions are given here, from the
   same run (no refit; the plan's ENS averages the saved probabilities of its six members,
   `scripts/ens_plan_check.py`):

   | ENS | RPS t0: O | t0: O+R | t1: O+D | t1: O+D+R | H1 (t1 vs t0) | H2 (vs point-in-time rule) |
   |---|---|---|---|---|---|---|
   | plan: 5 ordinal + random forest | 0.209 | 0.185 | 0.149 | 0.170 | −0.015 [−0.032, 0.001], p 0.080 | −0.008 [−0.037, 0.023], p 0.59 |
   | report: 5 ordinal | 0.213 | 0.191 | 0.149 | 0.177 | −0.014 [−0.034, 0.004], p 0.13 | −0.002 [−0.033, 0.033], p 0.94 |

   Neither definition gives a significant H1 or H2 at the 5 % level; the change makes both p-values larger. Two H3
   comparisons at t1: ENS against the demand logit +0.012 (p 0.28) with the plan's ENS, +0.019 (p 0.13) with the
   report's; adding the R block to O+D +0.021 (p 0.002) and +0.027 (p < 0.001). The progress report uses the report's
   ENS.
