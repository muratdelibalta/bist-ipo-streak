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

## C. Planned for data set v5 (not yet applied)

1. **HATSN added** (user, 3 December). Hat-San Gemi (first trading day 2023-09-22, about 13 consecutive limit-up
   closes) is a real IPO that the frozen universe step excluded because the KAP documents name the issuer "Hat-San"
   and the bulletin "HATSAN"; all earlier versions of the data set (v1–v4) lacked it. The other new codes excluded for
   the same reason are checked again (`data/interim/universe_auto.csv`).
2. **R block reduced to 9 columns per decision time** (user, 2 December): `r_n_ipos_90d`, `r_n_ipos_30d`,
   `r_last10_mean_obs_streak`, `r_n_running_streaks`, `r_days_since_last_ipo`, `r_mkt_ret_20d`, `r_mkt_vol_20d`,
   `r_n_scheduled_offerings`, `r_regime_equal_alloc`; the others repeat the same information (e.g. `r_pit_share_c0` is
   identical to `r_last10_share_zero`; the class shares add up to one).
3. **C/O/D column selection** (pending the author's decision).
