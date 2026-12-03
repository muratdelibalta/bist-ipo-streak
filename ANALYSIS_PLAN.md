# Pre-specified analysis plan (hash-logged; not deposited in a public registry)

Fixed on 2026-11-08, after the data pipeline was built and before any model was fitted on the final dataset
(KAP- and bulletin-derived features). Its SHA-256 digest is logged as the tag `analysis_plan_sha256` on every
MLflow run. Changes after this date are listed at the end with their reason, and their results are reported as
exploratory. Disclosure: before this plan, the pipeline was smoke-tested on an earlier version of the dataset
containing only the recent-market block (MLflow experiment `smoke`); those runs are not used in the paper. A
pilot on a commercial dataset (141 IPOs, 2023–2026) motivated the design; its results are not reported as findings.

## 1. Sample and target
- IPOs: new equity codes in the Borsa Istanbul trading bulletins with a first trading day from 2021-01-01 to
  2026-10-31 and an SPK-approved offering document on KAP published within 75 days before the first trading day
  (234 IPOs). Exclusions and the one manual override are listed in `data/interim/universe_review.md`.
- Target: the limit-up streak, i.e. the number of consecutive trading days from the first trading day whose
  bulletin close equals the published upper limit (a day without any trade whose best bid rests at the upper limit
  also counts). Classes: 0 | 1–3 | 4–6 | 7–9 | 10+ days. The boundaries were fixed on 29 Oct 2026 in the course
  proposal; they correspond to cumulative gains of roughly +33%, +77%, +136% and more than 2.5 times the offer
  price under the 10% daily limit. They will not be changed.

## 2. Decision times and information sets
- t0 = publication time of the sale announcement on KAP (fallback: prospectus or price report; else 14 days before
  listing). t1 = publication time of the IPO result announcement (fallback: 18:00 on the day before listing).
- Blocks: C company, O offer, D demand (t1 only), R recent market as public at the decision time (earlier IPOs
  enter with the closes public by then; a running streak counts as "at least k").
- Information ladder (primary ablation): t0: C+O → t0: C+O+R → t1: C+O+D → t1: C+O+D+R.
- Secondary: leave-one-block-out at t1 (without C, O, D, R) and D alone.

## 3. Forecasts
- Covariate-free references: most frequent class; class frequencies of all earlier IPOs (climatology, the RPSS
  reference); class frequencies of the 10 latest IPOs with known class; point-in-time class shares of the 10 latest
  IPOs (information-matched recency rule); class frequencies by demand tercile (t1).
- Simple learned reference: ordinal logit on one demand variable (log participants per million TL offered).
- Learned families (fixed hyper-parameters in `models.FIXED_HP`, no tuning): penalized ordinal logit; per-threshold
  penalized logistic; stacked threshold LightGBM with a monotone constraint on the threshold; discrete-time hazard
  logit; hurdle (logistic × negative binomial); random forest; small MLP (course coverage, expected weak).
- **Primary learned forecast ENS**: equal-weight average of the class probabilities of the six learned families
  other than the MLP. It involves no selection on test data.
  *(Amended on 3 December 2026, see the amendment at the end.)*

## 4. Validation
- Rolling origin, expanding window, origins every half-year from 2023-01-01. Training uses IPOs whose 5-class label
  was determined before the origin, i.e. listed at least 10 trading days before it (outcome-independent rule).
  Imputation and scaling are fitted on training rows only. IPOs listed on the same day are never split.

## 5. Hypotheses and tests
- **H1 (primary, information value):** RPS of ENS at t1 (C+O+D+R) is lower than at t0 (C+O+R).
- **H2 (primary, model vs. references):** RPS of ENS at t1 is lower than that of the point-in-time recency rule at
  t1. Pre-declared expectation: the difference may be small; it is reported with its interval whatever its sign.
- H3 (secondary): ENS at t1 vs. the one-variable demand logit; each learned family vs. each reference; R block value
  at t0 and t1; leave-one-block-out. Holm correction within each question group.
- Inference: paired per-IPO RPS differences; 95% interval and p-value from a cluster bootstrap over listing weeks
  (5,000 draws, seed 0); a week-level sign-flip permutation test as a check; a Diebold–Mariano test with the
  Harvey–Leybourne–Newbold correction as a further check. α = 0.05 for H1 and H2 separately.
- Effect sizes: RPS difference, RPSS relative to climatology, probability of improvement from the bootstrap.
- Calibration: per-threshold Brier scores and reliability diagrams for P(streak > 0) and P(streak > 6).

## 6. Robustness (exploratory)
Yearly origins; first origin 2024-01-01; tuned hyper-parameters (inner time window, small grids); seeds 0–4 for
stochastic models; results per test year and before/after 30 March 2023 (equal-allocation rule).

## Changes after fixing the plan
All made on 2026-11-08 before any model was fitted on the real targets of the final dataset (only the
label-permutation control below had been run), and motivated by data availability or information timing, not by results:
1. **t0 made strict.** t0 is the publication time of the last offer document (sale announcement, prospectus,
   price report, exchange announcement) published before t1; C and O features use values parsed from these
   documents only. Values parsed from the result announcement (realised offer size, allocation shares) are D-block
   (t1) information. Six 2021 IPOs sold with a price range use the final price at t0 (flag `o_price_range`).
2. **Sparse features.** In each training window a feature is used only if it is observed for at least 30% of the
   window's training IPOs (outcome-independent). Company financials are kept as unit-free ratios only, because
   OCR does not preserve table units.
   Parsed values outside fixed plausibility bounds (e.g. a free float above 100%, fewer than 100 retail
   investors) are treated as parsing errors and set to missing (`features.BOUNDS`).
   Sale on the exchange is read from the existence of a Borsa Istanbul primary-market announcement.
3. **D block.** Adds the retail share of the offer from the result announcement and an indicator for IPOs without
   a result announcement before the first trade.
4. **Leakage control.** The full pipeline is also run with the targets permuted across IPOs (seed 0; MLflow
   experiment `ipo-streak-permuted`); learned forecasts must not beat climatology there.


---
*End of the plan as it was fixed before any model was fitted. The revisions made later, after test runs on an earlier
version of the data set, are not part of this repository. Changes for the present analysis are listed in
`docs/DEVIATIONS.md`.*

## Amendment of 3 December 2026 (after the first run on data set v5)
- **ENS** (section 3) is the equal-weight average of the five ordinal families: penalized ordinal logit,
  per-threshold penalized logistic, stacked threshold LightGBM, discrete-time hazard logit and hurdle. The random
  forest is a nominal classifier; it is reported with the classifiers and stays among the families of H3. H1 and H2
  (section 5) use this ENS. The decision was taken after the first results had been seen, so the primary tests with
  the ENS defined above (six families) are also reported: `docs/DEVIATIONS.md`, E.15, and `scripts/ens_plan_check.py`.
