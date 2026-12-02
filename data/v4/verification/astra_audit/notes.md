# Audit of dataset_astra_kaynak_denetimi.html (1 Dec 2026)

Files in this folder:
- `audit.csv`: 479 evidence rows. The columns are as requested, plus `reader`, which says who read the row: main, or fork1/fork2/fork3. The forks were three parallel readers that used only held documents.
- `fillable_ratio_cells_estimate.csv`: open C/D ratio cells that become computable from the VERIFIED inputs. It is a rough rule-based estimate.
- `kap_requests.csv`: log of KAP requests.

Nothing under dataset_v4/, data/manual or data/v4/out was changed. Newly downloaded KAP files are under `data/raw/kap/<CODE>/audit_<index>_<n>.pdf` (40 files) and `audit_<index>.html`.

KAP use: 102 requests in total (42 disclosure pages, 40 attachments, 20 day-window queries). They ran one at a time, at least 4 s apart, with the generic User-Agent.

## Counts per verdict

| verdict | report proposals | new findings | total |
|---|---|---|---|
| VERIFIED | 62 | 313 | 375 |
| DEFINITION | 47 | 13 | 60 |
| CANNOT_VERIFY | 9 | 16 | 25 |
| OUTSIDE_KAP | 14 | 0 | 14 |
| WRONG | 0 | 5 | 5 |

Most rows are input values (`x_*`) with document, KAP index, publishDate, page and quote. Derived ratio rows are given for KBORU, MARBL, DOFRB, GUNDG and AYDEM.

Rough effect: about 247 open ratio cells in 43 IPOs become computable. The cells that are not ratios:
- 18 `o_price_stabilisation`
- 3 discounts
- 1 firm age
- about 30 proceeds cells, whose passages are now located but still need double coding

## The report's proposals

- **Discounts.** KBORU 20,04 %, MARBL 18 % and GESAN 17,9 % are VERIFIED on the page images. The KAP times are before t0, and GESAN's part 2 comes 5 min 51 s before t0.
- **KBORU and MARBL financials.** VERIFIED.
  - KBORU: Ek-4 (KAP 1222078) and Ek-5 (KAP 1222080).
  - MARBL: the report pointed to KAP 1211567, but that is only the notes. The statements are in 1211565 (annual 2020–2022) and 1211564 (30.06.2023).
- **GUNDG.** All six candidates are VERIFIED, and the PEG cause change ("profit fell") is confirmed. Caveat: the FTR figures are TMS 29 restated to 31.03.2024 purchasing power. Also new: equity/assets, d_pb_post, depreciation, and the net-debt lines. Net debt is a DEFINITION question, because credit-card debts of 135,7 m are not bank loans.
- **DOFRB proceeds.** The printed shares are confirmed (debt %15, wc %35–40). The value is DEFINITION, because two coders are required. Note that the KAP attachment labels on KAP 1484032 are shifted: attachment 1 (unnamed) is the Ek-4 audit report.
- **13 external prospectus copies.** OUTSIDE_KAP. However, every one of the 13 prospectuses is on KAP (see finding 1).
- **Fund-use annexes (16 records).**
  - Six were read (ATAKP, LMKDC, YIGIT, HRKET 1285242, ASGYO, SDTTR), plus the held annexes of AZTEK and ARMGD. They are DEFINITION, pending coding.
  - EKSUN 1122939 and HRKET 1285512 were confirmed to be after t0, so they cannot be used.
  - The other five (BINBN, SERNT, EMPAE, RGYAS, BETAE) are CANNOT_VERIFY and were not fetched. Their open cells are status X (the coders disagreed), not missing sources.
- **Other report items.**
  - AYDEM's two discounts (23 % at the floor price, 10 % at the cap) are DEFINITION.
  - HOROZ's issuer-website plan is OUTSIDE_KAP but not needed: the held prospectus prints it.
  - The third-party analyst reports (KBORU, PSGYO, MAREN) cannot fill any column, and some are after t0.

## Systematic findings

1. **Prospectuses filed under the broker with generic summaries.** All 13 IPOs whose cause is "no prospectus on KAP (searched)" have their full prospectus and annexes on KAP. They were posted by the lead broker minutes before the sale announcement, under summaries such as "İzahname 1.Bölüm" or "SPK tarafından onaylanan izahname-3". DOFRB's main prospectus (KAP 1484021/1484023) is the same case. A broker + time-window query, not a name search, finds them.
   - 26.5 was read for all 13: ANGEN, INVES, KLKIM and VBTYZ = 1; the other nine = 0.
   - 28.2 was located for EDATA, IHAAS, KARYE, KLKIM, MANAS, MAREN, ORCAY and PSGYO.
2. **Document types never collected.**
   - The fund-use report annex ("Fon Kullanım Yeri Raporu", Ek-5 to Ek-10). s0c downloaded only attachments whose file names look like financial statements, so even annexes whose summary names the issuer were skipped.
   - Audit-report annexes with generic summaries:
     - KBORU Ek-4/5
     - MARBL Ek-3
     - DOFRB Ek-4
     - VBTYZ Ek-3a (KAP 944252)
     - ENSRI Ek-3b (1009700)
     - MIATK Ek-3a (977366)
     - IZENR Ek-1A (1181040)
     - EBEBK 1189795 (held on disk but not indexed)
     - BETAE 1616577
   - Split price-report parts: KBORU (1222073/74) and MARBL (1211577/84). GESAN's summary misspells the issuer ("Elektirik").
3. **Causes that are wrong or outdated.**
   - HOROZ: stabilisation (= 1) and 28.2 are printed in the held part 2. It is a blurry scan, but the cause says "not printed".
   - OZATD, ISVEA (garbled text layer) and ARASE: stabilisation is planned (= 1).
   - AYDEM: the FY2020 net result is a loss of −557,4 m (held audit annex p11). That fills the margin and ROE cells and makes P/E, PEG and post-offer P/E "not defined: loss".
   - KZBGY: has only a one-day income statement, so these cells are "not defined".
   - MAREN wc: the prospectus gives no share for the remainder, so the cell is "not printed".
   - ARMGD and SDTTR debt: no debt use is printed, so debt = 0 under the column rule.
   - VBTYZ firm age: founded 24.06.1993 (the 2014 legal-form change does not count), so the age is 28.
4. **Values in dataset_v4 that contradict the documents (WRONG, from the fork readers).**
   - GESAN: x_total_assets 702,3 m and x_equity 324,0 m (and cash) were taken from the "Girişim Elektrik" segment column. The consolidated values at 31.03.2021 are 852,4 m and 347,9 m, which affects the published c_equity_to_assets_pct and c_pb.
   - GLRMK: x_balance_sheet_date 2024-12 is impossible for a t0 of 31.12.2024 (it should be 2024-09), and x_total_assets is an OCR misread (36.061.282.652, not 36.051.282.652).
   - EYGYO: revenue is gross sales before returns (a 0,13 % difference).
5. **Definition choices to settle before integration.**
   - Total profit or parent-share profit:
     - MARBL: 96,7 m vs 53,6 m.
     - DOFRB: PEG is defined on totals but not on parent shares.
     - EBEBK, QUICK, DSTKF are also affected.
   - TMS 29 restated comparatives: GUNDG, SOHOE, LXGYO, GLRMK; BETAE mixes two inflation bases.
   - Short first fiscal periods: BINHO, SURGY, PRDGS, EYGYO.
   - Leases and credit-card debts in borrowings: GUNDG, AHGAZ, EBEBK.
   - Price-report FAVÖK that leaves out other operating income and expense, against operating profit + D&A: KLSER, LIDER, MANAS, DOFER, GUNDG, ASTOR, ECOGR.
   - Summed partial depreciation lines: MANAS.
6. **Quality checks.**
   - Four fork values were re-read by the main reader and all agree: BIENY net profit, KTLEV equity, EBEBK equity and total assets.
   - VBTYZ: the fork's EBITDA (19.317.616) equals operating profit + the depreciation read later from the KAP annex.
   - MIATK: the audit annex differs from the FTR-based fork values by 3 TL (net profit 22.189.563, operating profit 21.630.645). Use the audit report.
