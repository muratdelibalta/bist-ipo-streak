# Independent review of data set v4 (29 November 2026)

Reviewed: the frozen outputs in `data/v4/review_snapshot/out/` (checked byte-identical to `data/v4/out/` for `fin_wide.csv` and
`dataset_v4.csv` at review time), the pipeline code in `dataset_v4/`, the verification files in `data/v4/verification/`, Part 6 of the
report (`report_src/part6.py`, `summary.json`, `summary_C_texts.json`, `open_points.json`) and source PDFs, rendered to PNG and read by eye.
Everything I ran is in `data/v4/verification/review_opus/` (scan*.py, readings.py, rerun_s4.py, check_do.py, ci.py, render.py, img/). I wrote
nothing else. I ran no pipeline step and no OCR. I re-ran step 4 in memory for a few IPOs with `s4.one_ipo`, which writes nothing. The 47 unit
tests pass.

---------------------------------------------------------------------------------------------------------------------------------------

## 1. Verdict (five lines)

1. **Block O can be used after two fixes.** In 4 price-range IPOs (AYDEM, BIOEN, HTTBT, MERCN) the offer price is the one set after book-building, so it is not known at t0. The "result-announcement value is kept" policy needs a decision for 10 IPOs. Every arithmetic and timing check on O passes.
2. **Block D is mostly sound.** I reproduced the "411 of 412 equal" claim. But the retail columns leave out the high-application retail tranche in 43 IPOs, which understates the retail share by up to 61 percentage points (SUNTK: 12.24 % instead of 73.03 %). Three demand multiples of 1.0 measure distribution, not demand.
3. **Block C cannot be used as it stands.** Outside every blind sample I found 17 wrong ratio values in 5 IPOs, 3 of them with status A. Projection tables are read as actual statements, and the running second OCR pass changes which table gets picked: in two IPOs it removes correct values. In the blind tests about 1 IPO in 5 had at least one wrong value.
4. **Before C is used:**
   - Add three period rules: a table with columns after the listing month is a forecast; an undated or quarter column to the right of the chosen one blocks publication; the fiscal year must be the year expected for the listing date.
   - Finish the OCR and the second pass, and freeze the page cache with a hash manifest.
   - Run a new blind sample, counted per IPO, on IPOs never sampled, including the K–S codes still in the queue.
5. **Part 6 of the report contains false statements.** "Blind tests found no wrong A values", "old columns are not published" and "forecast tables are never a source" must be corrected before the author relies on that part.

---------------------------------------------------------------------------------------------------------------------------------------

## 2. Findings, most severe first

### CRITICAL 1: Wrong C ratios are published when the newest statement column is lost (HOROZ, BEGYO, DOFER, ISKPL)

**Mechanism.** Step 4 publishes the latest *dated* column. When the newest column's header cannot be read (OCR damage), or is a quarter label, or its total cell is unreadable, an older column becomes the "last" balance sheet or fiscal year. The only guard is freshness: withhold if the balance sheet is more than 15 months or the fiscal year more than 20 months before listing (`s4_financials.py:1032-1037`). Those thresholds miss:
- a lost interim balance sheet whenever the year-end balance sheet is 15 months old or less;
- a lost fiscal year for any listing between January and August, because the year before is then at most 20 months old. The risk is real from about April on, when the previous year's audited statements exist.

The fiscal-year/balance-sheet consistency check (`s4_financials.py:1038-1043`) does not run if one of the two has already been withheld. A quarter label in a header is always made undated (`:290-292`, `:421-422`), even in a balance sheet, where "3.Ç. 2020" can only mean 30.09.2020.

**Evidence.** Each PDF page was rendered and read. Status is in brackets.

- **HOROZ** (listed 2024-06-07), `ftr_1290923_1.pdf` p42–43.
  - The income statement has columns 2021 / 2022 / 2023. The 2023 header was damaged, so the column was left undated (reading in `fin_readings.csv`: "… 303.936.225 136.234.405").
  - Published fiscal year: 2022-12, 18 months old, so it passed. Net profit 2022 = 303,936,225.
  - The printed FY2023 net profit is 136,234,405.
  - Published versus correct: `c_pe` 13.12 [B] vs **29.26**; `d_pe_post` 16.37 [B] vs **36.53**; `c_peg` 1.42 [B] vs **empty** (profit fell in 2023).
  - In the same report the balance sheet fell back to 2022-12, because its 2023 equity cell was OCR'd as "10100808" and dropped. It was then withheld for age. That was the signal, but the income statement was kept.
- **BEGYO** (listed 2023-12-08), `ftr_1220022_1.pdf` p13–14.
  - The balance sheet has a 30.09.2023 column: total assets 2,391,206,823 and equity 840,482,199.
  - The OCR read that total as "2.391,206.823", which is not a number, so the latest balance sheet holding both totals became 2022-12 (12 months old, passed).
  - Published versus correct: `c_pb` 4.547 [**A**] vs **1.874**; `c_roe_pct` 70.36 [**A**] vs **29.00**; `c_equity_to_assets_pct` 21.86 [B] vs **35.15**; `d_pb_post` 2.010 [**A**] vs **1.429**.
- **DOFER** (listed 2023-10-16), `ftr_1201488_1.pdf` p14–15.
  - The balance sheet has a 2023/6 column: total 899,413,040 and equity 270,896,083. The p15 equity row was read without its last cell.
  - Published: the 2022-12 balance sheet. `c_pb` 3.250 [B] vs **2.637**; `c_equity_to_assets_pct` 34.02 vs **30.12**; `d_pb_post` 2.077 vs **1.869**.
  - In the same report's income statement (p11) the 2021 and 2022 columns were undated, so the fiscal year was read as 2020-12 and withheld. The balance sheet, with the same kind of loss, passed.
- **ISKPL** (listed 2021-01-28), `ftr_902930_1.pdf` p26–27.
  - Header: "2017 | 2018 | 2019 | 3.Ç. 2020". The last column was made undated.
  - Published: the 2019-12 balance sheet (13 months old). `c_pb` 9.254 [B] vs **4.088** (3Ç2020 equity 172,276,089, total assets 410,663,214); `c_equity_to_assets_pct` 27.18 vs **41.95**; `d_pb_post` 4.051 vs **2.761**.

A systematic scan (`scan4.py`) finds no other published balance sheet with a later dated period in the same report. It does find many IPOs whose income statement has undated columns, which I could not all check.

**Consequence.** 13 wrong published values in 4 IPOs, 3 of them with status A. None of these IPOs is in any blind sample. Status A did not protect: it confirms that the number appears twice, not that it belongs to the right period.

**Fix.**
- Do not publish a statement if the same table has an undated or quarter column to the right of the chosen one, or a later date anywhere in the report.
- Date "n.Ç. YYYY" in balance-sheet headers as a quarter-end date.
- Replace the 15/20-month thresholds with the expected fiscal year for the listing date (the year before, or two years before for listings in January–March only when a 9-month interim is present).

### CRITICAL 2: A 9-month column published as the fiscal year, and the correct balance sheet withheld (SMRTG)

**Evidence.** SMRTG (listed 2022-03-24), `ftr_1009952_1.pdf` p30, rendered.
- The header has two rows: "31 Aralık … yıllık dönem: 2018 2019 2020 | 30 Eylül … dokuz aylık dönem: 2020 2021".
- The right-hand caption is printed on two lines. `header_at` takes the first caption row it finds within 30 points (`s4_financials.py:409-411`), which holds only the "31 Aralık" caption. `spread()` then gives one caption to every column (`:373-374`).
- Result: 9M2021 was dated 2021-12, and 2020 appears twice. A repeated year is treated as a warning only when there is no caption (`:429-430`).
- Published as FY2021: revenue 516,305,343 and net profit 27,405,456. These are the 9-month figures.
- `c_pe` 65.13 [B] vs **30.91**; `c_profit_margin_pct` 5.31 vs **9.96**; `c_revenue_growth_pct` −10.94 vs **+44.28** (it compared 9 months with 12); `d_pe_post` 78.16 vs **37.10**; `c_peg` empty vs **0.069**.
- The real 2021-09 balance sheet was **withheld** with the note "the balance sheet of 2021-09 is older than the fiscal year 2021-12" (`:1042-1043`).

**Consequence.** 4 wrong values published and 4 or more correct values suppressed. When the fiscal year and the balance sheet conflict, the rule assumes the fiscal year is right. Both IPOs in which this rule fired (SMRTG, GOKNR; `problems.csv`) had it the wrong way round.

**Fix.**
- When a year repeats inside one header, never date both columns from a single caption.
- When the balance sheet is older than the fiscal year, withhold the income statement (or both), not the balance sheet.

### CRITICAL 3: Projection tables with plain year headers are read as actual statements (GOKNR; 26 IPOs affected; BALSU after the second pass)

**Mechanism.**
- A table counts as a forecast only if a header cell is "2024T"-style, or if "tahmin / projeksiyon / bütçe" appears in the header row or the three short lines above it (`s4_financials.py:452-466`, `:107`).
- Running text is skipped. So "… projeksiyonları ışığında hazırlanan gelir tablosu aşağıdaki gibidir" (two lines above "Tablo 50: Gelir Tablosu") does not count.
- No rule says that a table with columns after the listing month is a projection. `one_ipo` only drops those columns (`:863`, `:911`) and keeps the rest of the table as actual.
- Foreign-currency detection also depends on a currency word near the header.

**Evidence.**
- **GOKNR** (listed 2023-03-09, report published 2023-02-07), `ftr_1109599_1.pdf` p47, rendered.
  - The page holds "Tablo 48: Hasılat Projeksiyonu" and "Tablo 50: Gelir Tablosu", both with columns 2022–2027, under the sentence "2022-2027 periyodu hasılatı … projeksiyonları".
  - Published: fiscal year 2022-12 with `x_revenue` 3,610,000,000 [B]. `x_ebitda` 571,000,000 [B] comes from the p48 projection row "FAVOK 571 798 1.120 … 2.453" (2022–2027), which was also read as actual.
  - Because this forecast fiscal year (2022-12) is newer than the real 2022-09 balance sheet, the balance sheet was **withheld**.
  - No C ratio was published only because the projection table had no net-profit row.
- `scan5.py`: **26 IPOs have 38 table pages read as "actual" whose columns run past the listing month.** Examples: KLSYN p24, SUWEN p18, BORLS p10/p58, KARYE, YYLGD, UNLU, ISSEN.
- **BALSU, current cache (with second-pass readings), in-memory re-run:**
  - A table found only by the second pass, on p50 ("Satislar 302.506 274.281 328.111 372.122 … 709.654", columns 2021–2031), is a projection, apparently in thousand USD. It is read as an actual table, unit not stated, with an "FY2024".
  - This forces the fiscal year to 2024-12. Revenue (12,190,324,942, status **A** in the snapshot), net profit, equity, total assets and cash all become withheld or empty.
  - The p31 table ("Net Satışlar 302.506.046 …") is also an unrecognised USD table.

**Consequence.** Forecast values enter the data set: GOKNR's x_ columns now, and C ratios for any report whose projection table has a profit line. Correct values are withheld. The report says such tables are never used (see CRITICAL 5).

**Fix.**
- Any table that has a column dated after the listing month, or after t0, is a forecast and never a source.
- A table whose amounts rise by a constant step past the report date should be treated with suspicion.
- Detect currency from the values' ratio to the TL statement as well as from words.

### CRITICAL 4: Report section 6.7 tells the author that A-status values were never wrong in the blind tests. Section 6.6 of the same report says one was.

**Evidence.**
- `open_points.json` line 7 (6.7, "Kör sınavların ölçtüğü hata oranı sıfır değil"): "C değerlerini kullanmadan önce durum harfine bakın: kör sınavlarda A durumundaki değerlerde yanlış çıkmadı, yanlışların hepsi tek okumalı (B) değerlerdeydi." In the snapshot HTML this is line 1237.
- The same report, 6.6, third blind sample (`summary.json` / `summary_C_texts.json` c3_frozen): "Üçüncü yanlış iskontoda ve A durumundaydı (HUNER)" and "A: 20 değerde 1 yanlış".
- The same open point also mentions only the 16-IPO test ("96 değerin 10'u yanlıştı") and not the third. The text predates the third sample: `open_points.json` 16:49, `agent_C3*.csv` 16:59–17:01.
- My own finding (CRITICAL 1) adds three more wrong A values (BEGYO).

**Consequence.** The author is told to trust A values. That is false.

**Fix.** Rewrite this point from the files.
- Blind A errors: 0 of 28 in sample 2 and 1 of 20 in sample 3 (1/48 overall, 95 % interval 0.1–11 %).
- A in step 4 means "the same number in another table", which does not check the period.

### CRITICAL 5: Two rules described in report 6.9 are not true of the code or the data

**Evidence.**
- `report_src/part6.py:436`: "Tahmin ve yabancı para tabloları kaynak değildir … hiç kullanılmaz." This is false for GOKNR and BALSU and for the 26 IPOs in CRITICAL 3.
- `part6.py:439`: "Eski sütun yayımlanmaz … geri çekilir." This is false for HOROZ, BEGYO, DOFER and ISKPL (CRITICAL 1). The thresholds only catch very old columns.

**Consequence.** The author is told that the two failure modes behind the first C test's errors (forecast tables, wrong column) are closed. They are not.

**Fix.** Describe the rules as heuristics, give these counterexamples, and state that they still occur.

### MAJOR 1: The retail columns drop the high-application domestic retail tranche (43 IPOs since August 2021), and the report says nothing about it

**Mechanism.** `s2_results.py:35-45` classifies "Yüksek Başvurulu" as its own group, `retail_high`. `d_participants_retail`, `d_alloc_retail_pct` and `d_demand_multiple_retail` therefore use only the plain "Bireysel" row.

**Evidence** (`scan7.py`). 43 IPOs from 2021-08-20 onward have this tranche. Its share of the distribution has a median of 13.6 percentage points (max 60.8). Rendered example, SUNTK `sonuc_1030468_1.pdf` p1: Bireysel 12.24 % plus Yüksek Başvurulu 60.79 %. Published `d_alloc_retail_pct` 12.24 [A] versus 73.03 if domestic retail is taken whole. Other examples, published vs including the tranche:

| IPO | Published | Including the tranche |
|---|---|---|
| BRLSM | 19.0 | 75.0 |
| DSTKF | 12.48 | 61.77 |
| SMRTG | 20.31 | 59.63 |
| SERNT | 35.9 | 73.5 |
| VEYAS | 35.0 | 67.5 |

The column definitions say "domestic retail investors (natural and legal persons that are not institutions)" and "share … that went to domestic retail investors". `DETAIL` says "Bilinen yanlış yok" (`part6.py:187-189`). `open_points` mentions only the natural-versus-legal-person issue, which is under 1 per mille.

**Consequence.** There is a structural break in a D column at August 2021. The published value contradicts its own definition in 43 rows.

**Fix.** Publish retail including the tranche, add the tranche as its own column, and document the break.

### MAJOR 2: Price-range IPOs use the final price as an O-block value

**Evidence.** The sale announcements print ranges: AYDEM "8,50 TL ile 9,90 TL fiyat aralığından", MERCN 8.81–10.46, BIOEN 16.50–18.00, HTTBT 11.50–12.50 (`scan11.py`). `o_price` is the final price [A] from the exchange bulletin and the result announcement, both after t0 (`s3_offer.py:159-164`). Step 3 detects `price_range` (`:86-87`), but step 5 never uses it, and the flag column was dropped (`part6.py:66`).

**Consequence.** `o_price`, `o_offer_size_tl`, `c_mcap_tl`, `c_pe`, `c_pb`, `c_peg` and the post-offer ratios of these 4 IPOs carry the outcome of book-building (MERCN priced at the bottom of its range, BIOEN at the top). That is leakage into O and C. DETAIL says "Bilinen yanlış yok" for `o_price`.

**Fix.** For price-range IPOs, use the range at t0 (bounds or midpoint) and keep the final price in D, or flag the 4 rows.

### MAJOR 3: The status letters overstate what was checked, and the report calls B+ "verified"

**Evidence.**
- A for financial items is `other_tables` (`s4_financials.py:849-850`): the same number in another table of the same report. It cannot detect a wrong period choice. BEGYO c_pb, c_roe and d_pb_post are [A] and wrong.
- B+ from the second pass (`confirm`, `:789-803`) reuses the same detection and recognition models (`s1_pages.py:94-155`), with only the direction classifier off and 144 instead of 216 dpi. It confirms digits, not the column choice.
- In the current cache, BEGYO's wrong-period total assets 1,584,365,323 have already moved from B to **B+** (`scan20.py`).
- All blind-test errors of the C reader were wrong choices, not misread digits (summary.json).
- The report's tooltip says B+ = "tek sayfa; metin katmanı ya da ikinci OCR geçişiyle **doğrulandı**" (`part6.py:316`), and A = "iki bağımsız okuma tutarlı".
- In D, A for a demand multiple is also given when the stated multiple matches demanded ÷ distributed rather than the published demanded ÷ planned (`s2_results.py:592`). ULUFA, PNLSN, ASTOR and BIGCH have this (`scan17.py`).
- `o_share_existing_pct` = 100, an inference from text, inherits A from the offered amount in 10 IPOs (`s5_assemble.py:151`). The values I checked (AKFYE, DAPGM, MTRKS) are right.

**Fix.** Rename the letters to what they mean ("number seen twice", "digits re-read"). Never describe B+ as verification of the value. Do not give A to an inference.

### MAJOR 4: The second OCR pass can change which table is chosen and remove correct values; its effect is not limited to confirming digits

**Evidence.** In-memory re-run of step 4 on the 41 IPOs that already have second readings (`scan20.py`, `scan21.py`):
- 30 change only B → B+, 3 do not change, and 8 change in substance.
- **BALSU** loses its FY2023 income statement ([A]) and its balance sheet. The cause is a projection table found only by the second pass (CRITICAL 3).
- **AKHAN** loses net profit 35,497,213 and its previous-year figure (both [A]). In `ipo_tables` the second reading's header is handed to the *first* reading of the next page (`s4_financials.py:708-709`, `if carried is None: carried = carried2`). That changes the p36 table's columns, so it no longer groups with p37–38, and "the first table in the report" (`:935`) becomes a table with no profit line.
- Gains: AHGAZ gets a full income statement and balance sheet; BMSTL cash 36,470,877 now matches the verifier; BINBN gets a balance sheet.

**Consequence.** The reviewed snapshot is not the final state, and the change it will undergo is not monotone. Values with status A can disappear. Values can appear that no blind test has seen.

**Fix.**
- Let the second reading only confirm, contradict or fill cells of tables the first reading found.
- Never let it add tables or hand over carried headers until it has its own blind test.
- Diff every value before and after the pass and list the changes for the author.

### MAJOR 5: The verification statistics are read too optimistically; the per-IPO error rate is about 20 %

**Evidence** (`ci.py`, Clopper-Pearson 95 %):
- Sample 2 (frozen): 10/96 values wrong, 10.4 % (5.1–18.3 %).
- Sample 3 (frozen): 3/73, 4.1 % (0.9–11.5 %).
- Pooled: 13/169, 7.7 % (4.2–12.8 %).
- Per IPO: 2 of the 12 sample-2 IPOs with values and 2 of the 10 in sample 3 had at least one wrong value. Pooled 4/22 = 18 % (5–40 %).

The text "üç kör sınavın … hata oranı %19 → %10 → %4" (summary_C_texts.json c3_frozen) presents a trend that the data cannot carry:
- the first figure belongs to a different program (the first reader);
- the samples differ in composition (all IPOs; 12 with values plus 4 without; only IPOs with values);
- the intervals of samples 2 and 3 overlap.

Other limits on what the tests show:
- 84 of the 126 IPOs with published C values were never in any sample (`scan14.py`).
- The samples were drawn only from IPOs whose report was fully cached. Because the OCR queue runs alphabetically, that is codes A–M: sample 2 is 15 of 16 A–K plus VEYAS, sample 3 is A–M.
- The 61 K–S IPOs still in the queue will be read by a reader never tested on them.
- The live and regression rows ("0 yanlış") are correctly labelled as not a measure of accuracy, and the frozen-before-comparison protocol was followed: the C2 and C3 snapshots predate the agent files.
- No adjudication files exist (`agent_C2_adjudication.csv` and `agent_C3_adjudication.csv` are missing). So "Doğrulayan yanlış 0" is a default of `build_summary_C.py:52` (every disagreement counts as the pipeline's fault), not a measurement.
- In the first-sample table, FAVÖK shows compared 5, equal 3, pipeline wrong 3. The third error is an "unsupported" value (ARMGD) outside "compared" (`agent_C_comparison_counts.csv`). As shown, the row does not add up.

**Consequence.** The real error rate of the current C reader is unknown. The best blind estimate is about 1 IPO in 5 with a wrong value. My targeted scan found 5 more such IPOs.

**Fix.** Report error rates per IPO with intervals, drop the trend sentence, and run a fresh frozen blind test after the fixes, drawn from all IPOs.

### MAJOR 6: The rebuild cannot be reproduced as described

**Evidence.**
- The project folder is not a git repository (`git rev-parse` fails). The "sürümlenen" inputs of `veri_seti_olustur.py:20-21` (`data/v4/pages/`, `v4_universe_fixes.csv`) are not under version control. The page cache is the de facto input, is mutable (the second pass was writing it during this review), and no hash or manifest of it is recorded.
- Engines recorded in the cache (`scan12.py`):
  - price reports: 171 by RapidOCR on **DirectML (GPU)**, 18 on CPU, 5 text only;
  - sale announcements: 252 on DirectML.
  
  The documented rebuild is CPU-only (`veri_seti_olustur.py:95`). A rebuild from the PDFs is not guaranteed to give the same words, so not the same values.
- The snapshot's `dataset_v4.sha256` is stale: it was written at 15:20 and holds `ce4dce82…`, while the `dataset_v4.csv` it accompanies hashes to `c3a88eed…`. The data set was not produced by the one-command entry point; steps were run separately (s2/s3 15:16, s4 17:10, s5 17:11, ocr_flips 16:32, link audit 14:43).
- Step 4b is skipped **silently** when `.venv-ocr` is missing (`veri_seti_olustur.py:104`), so two machines give different statuses without a warning.
- 4c rewrites `second_pass_pages.csv` after the second reading, so the next run reads more pages. Results change from run to run until they settle.
- `--from 2` is described as "birkaç dakika" but can trigger hours of OCR.
- Hidden inputs:
  - frozen pipeline outputs: `data/processed/universe.csv`, `labels.csv`, `interim/kap_index.csv`, `interim/bist_equity_panel.parquet` (exchange data, not redistributable);
  - other inputs: `raw/kap/*/index.json`, `data/ocr` (link audit only);
  - frozen code: `src/ipostreak` (`link_score`, `features`, `kap`).

**Fix.**
- Put the project under version control.
- Write a manifest (sha256 per cache file plus the engine and settings) next to every data set and check it in step 5.
- Fail instead of silently skipping 4b.
- Regenerate the hash in step 5 itself.

### MAJOR 7: Three demand multiples of exactly 1.0 measure allocation, not demand

**Evidence** (`scan7.py`).
- BALSU (`sonuc_1393175_1.pdf`, rendered): the "Talep" columns print the distributed amounts (278,000,000 total). Published `d_demand_multiple` 1.0 [B]; the retail and institutional "multiples" 1.009 and 1.668 are allocation ratios.
- KZBGY: the same pattern.
- BASGZ (`sonuc_940358_1.pdf`, rendered): 58.6 % of the offer went to "Torunlar Grubu ve İhraççı Çalışanlarından Oluşan Yatırımcılar" (the parent group). Step 2 classifies that group as `employees` (`s2_results.py:38`), and total demand equals the offer (1.0). This flags undersubscription that insiders filled.

**Fix.** Flag any multiple whose demand column equals its distribution column, and classify insider groups separately.

### MINOR findings

1. **Redundant post-offer columns** (`s5_assemble.py:232`). `d_ev_ebitda_post` equals `c_ev_ebitda` exactly whenever capital after = capital before + new shares; it does in all 6 published rows. `d_pe_post` = `c_pe` × capital after ÷ capital before. `d_pb_post` uses only t0 inputs. These three "D" columns carry no t1 information.
2. **"EBITDA" labels are never read.** The pattern accepts only "FAVÖK" (`s4_financials.py:51`). CATES p22 prints EBITDA 1,067,590,023, which was not read. This is part of why the EBITDA columns are only 6/232 filled.
3. **Unit guards apply only to tables without a stated unit** (`s4_financials.py:779-786`, `:1028-1031`). 7 pages have a "TL" label but amounts in thousands or millions (`scan18.py`). EKSUN p28 ("Hasılat 926 1.041 1.549") falsely flagged EKSUN as "several entities", which demoted its A values and restricted its EBITDA. If such a table were the only source, the ROE (net profit and equity are both treated as TL) would pass every guard.
4. **`c_ev_ebitda` has no `same_unit` guard** (`s5_assemble.py:209`); `c_netdebt_ebitda` has one (`:211`).
5. **`problems.csv` splits notes on " | "** (`s5_assemble.py:243`). Notes produced by `settle()` contain that separator, so "offered_base: tssd=…" and "sonuc=…; the sonuc value is kept" become two rows, and the second loses its field name (OYYAT, SEGMN, AKFIS …).
6. **`x_fiscal_year` and `x_balance_sheet_date` are written even when the statement was withheld** (ISKPL 2018-12, HOROZ, TUREX). This misleads anyone checking a row by hand.
7. **The link audit does not test "further" documents.** All 122 are marked as naming their IPO without a test (`s0_universe.py:203`). I ran the test myself and all 122 pass (`scan19.py`), so the report's claim holds, but not because of the audit.
8. **Report inconsistencies:**
   - "Sekiz arzda" corrected announcements (`part6.py:50`) versus 14 in the data and in DETAIL.
   - "64 arz" in the OCR queue (open_points) versus 61 in the snapshot coverage.
   - 1,051 versus 1,052 audited documents.
   - "Raporların %85'i / satış duyurularının %91'i taranmış": the cache has 91 % of price-report pages and 98 % of sale-announcement pages from OCR.
   - "her sayı iki bağımsız yoldan" (`:48`), while 127 demand multiples and every additional-sale flag rest on a single reading.
   - "çelişen değer veri setine girmiyor" (`:62`), while 10 offered amounts keep the result-announcement value after a conflict.
   - "aynı" for vendor comparisons that use 0.2–0.5 % tolerances (`qa_vendor.py:20-32`).
9. **Net profit and P/E definition.** Net profit is the profit for the period including minority interests (the TUREX fix), while P/E is normally based on the parent's share; some reports print only the parent's share (AGROT). The definition is mixed across IPOs. This is partly disclosed.
10. **Wrong parts of a multi-part report can come first.** "First table in the report" (`s4_financials.py:875`, `:935`) follows disclosure order in `docs/<CODE>.json`, where added parts are appended at the end, not publication or page order.

---------------------------------------------------------------------------------------------------------------------------------------

## 3. Spot checks against the source documents (pages rendered with PyMuPDF and read by eye)

| IPO | Column | Published [status] | Document | Verdict |
|---|---|---|---|---|
| HOROZ | c_pe / d_pe_post / c_peg | 13.12 / 16.37 / 1.42 [B] | ftr p42–43: FY2023 net profit 136,234,405 (2022: 303,936,225) | **Wrong** (should be 29.26 / 36.53 / empty) |
| SMRTG | c_pe / margin / growth / d_pe_post | 65.13 / 5.31 / −10.94 / 78.16 [B] | ftr p30: 9M2021 dated as FY2021; FY2020 revenue 579,697,636, net profit 57,741,901 | **Wrong** (should be 30.91 / 9.96 / +44.28 / 37.10); 2021-09 balance sheet wrongly withheld |
| BEGYO | c_pb / c_roe / eq-to-assets / d_pb_post | 4.547 [A] / 70.36 [A] / 21.86 [B] / 2.010 [A] | ftr p13–14: 30.09.2023 total assets 2,391,206,823, equity 840,482,199 | **Wrong** (should be 1.874 / 29.00 / 35.15 / 1.429) |
| DOFER | c_pb / eq-to-assets / d_pb_post | 3.250 / 34.02 / 2.077 [B] | ftr p15: 2023/6 equity 270,896,083, total 899,413,040 | **Wrong** (should be 2.637 / 30.12 / 1.869) |
| ISKPL | c_pb / eq-to-assets / d_pb_post | 9.254 / 27.18 / 4.051 [B] | ftr p26–27: "3.Ç. 2020" total assets 410,663,214, equity 172,276,089 (= total minus liabilities 238,387,125) | **Wrong** (should be 4.088 / 41.95 / 2.761) |
| GOKNR | x_revenue / x_ebitda | 3.61 bn / 571 mn [B] | ftr p47: "Hasılat Projeksiyonu" / "Gelir Tablosu" 2022–2027 projection | **Wrong source** (forecast); real 2022-09 balance sheet wrongly withheld |
| SUNTK | d_alloc_retail_pct | 12.24 [A] | sonuc p1: Bireysel 12.24 % plus Yüksek Başvurulu 60.79 % | Matches the "Bireysel" row; **wrong under the column's definition** (73.03) |
| BALSU | d_demand_multiple | 1.0 [B] | sonuc p1: "Talep" nominal printed equal to the distribution | As printed; **not a demand measure** |
| BASGZ | d_demand_multiple | 1.0 [B] | sonuc p1: 58.64 % sold to the Torunlar group and employees | As printed; misleading; group misclassified as employees |
| AYDEM, MERCN, BIOEN, HTTBT | o_price | 9.90 / 8.81 / 18.00 / 12.25 [A] | sale announcements: price ranges | Right as the final price; **not knowable at t0** |
| ELITE | total assets, equity, cash, short-term and long-term borrowings, net debt | 300,543,422 / 146,219,190 / 31,765,322 / 46,074,214 / 61,194,433 / 75,503,325 | ftr p25–26 (no current-portion line printed) | Right |
| KLYPV | revenue, previous-year revenue, net profit, previous-year net profit | 10,560,889,333 / 5,445,699,997 / 2,732,801,717 / 256,922,012 | ftr p21 | Right |
| BULGS | revenue, previous-year revenue, net profit, previous-year net profit, cash | 602,677,756 / 349,965,740 / 1,696,625,480 / −2,320,350 / 60,548,136 | ftr p34 | Right (c_pe 1.44 is correct by definition) |
| CATES | revenue, previous-year revenue, net profit, previous-year net profit | 3,352,361,239 / 630,496,326 / 294,086,661 / −169,721,406 | ftr p22 | Right; EBITDA not read (label "EBITDA") |
| NTGAZ, KTSKR | d_participants | 210,240 / 19,564 | as the report claims | Consistent |
| AKFYE, DAPGM, MTRKS | o_share_existing_pct | 100 | sale announcements: existing shareholders only | Right (but status A is inherited, see MAJOR 3) |
| GWIND, BIOEN, AYDEM, TEZOL, ANGEN, ARASE, ISSEN, KMPUR, KLRHO, TERA | o_has_additional_sale | 1 | "toplanan kesin talebin … fazla olması halinde, mevcut ortaklardan … ait N TL" | Right (a genuine additional-sale clause) |

---------------------------------------------------------------------------------------------------------------------------------------

## 4. What I checked and found sound

- **Arithmetic in step 5 holds on every row.**
  - `c_mcap_tl` = price × capital before.
  - `o_offer_size_tl` = price × offered base.
  - `o_free_float_pct` = base ÷ capital after.
  - capital after − capital before = new shares (0 violations).
  - `d_pe_post ÷ c_pe` = capital after ÷ capital before.
  - `c_pe` recomputes exactly.
- **D-block relations.**
  - Retail never exceeds total participants, and participants never exceed applicants.
  - `d_alloc_retail_pct` agrees with distributed retail ÷ distributed total within 0.1 percentage points, except two rounded printed percentages (BRLSM 19 vs 18.86, IZENR 67 vs 66.67).
  - Published demand multiples agree with demanded ÷ planned in every row that has both.
- **Timing.**
  - t0 < t1 < the first session for all 232 IPOs.
  - t1 − t0 is between 3.7 and 26.9 days.
  - No sale announcement or price report linked to an IPO is published after t1.
  - No KAP disclosure is linked to two IPOs.
  - t0 is set by a price report (105), a sale announcement (64), the exchange's primary-market page (58) or a prospectus (5).
- **The D/O verification reproduces** on the snapshot: 412 compared, 411 equal (`check_do.py`).
- **The additional-sale flag:**
  - no negative clause ("ek satış yapılmayacak") in any of the 225 announcements;
  - "flag 0 but sold more than offered" never occurs;
  - the KLRHO-style clause matches only genuine additional-sale provisions (10 checked).
- **All 122 "further" documents pass the naming test** when it is actually applied.
- **The blind protocol for C samples 2 and 3 was followed.** The pipeline output and the s4 source were frozen (16:20, 16:46) before the agents' readings (16:38–17:01). The live and regression rows are labelled as not measuring accuracy.
- **The current code with the current cache reproduces the snapshot exactly** for the 6 IPOs in CRITICAL 1–3 (`rerun_s4.py`), so the findings concern the reviewed code, not a stale output.
- **Discount reader (tier 1 and 2):** I found no counterexample in the checked text patterns. The HUNER-type fix is sound in logic.
- **Unit tests:** 47 pass. No published revenue is below 1 mn TL and no total assets below 10 mn TL. No published price-to-sales or price-to-assets ratio is off by orders of magnitude, which rules out gross 1,000× unit errors in the published values.

---------------------------------------------------------------------------------------------------------------------------------------

## 5. What I could not check, and why

- **The commercial-table comparisons** (price 213/213, investors 138/138, capital after 133/133). The vendor file is outside the project root and I was not allowed to leave it.
- **The 61 IPOs whose price reports are not yet OCR'd, and the final state after the second pass.** Both are by construction not in the snapshot. My in-memory re-run shows the second pass will change values (MAJOR 4).
- **A fresh random blind sample of the current C reader.** It needs many page renders and readings; I ran targeted scans instead. The 5 wrong IPOs I found are a lower bound for these failure types, not an error rate.
- **The remaining IPOs with undated income-statement columns** (TRILC, ESCAR, KLSER, ALVES, ARTMS, TCKRC, GUNDG, ARMGD, BALSU, FRMPL, AKHAN, BETAE, GOLDA, KARCL). They are listed in `scan4.py`; most look like interim columns, but I did not check each in the PDFs.
- **Whether `group_tables` merges a subsidiary's statements into the issuer's** (same header on the next page, no overlapping item). This is a plausible path to wrong cash or borrowing figures; I found no example, but did not search exhaustively.
- **Whether GPU (DirectML) and CPU OCR give the same words.** No OCR was allowed.
- **The R block, the prospectuses, the paper's numbers.** Out of scope; the R definitions are disclosed as not reviewed.
