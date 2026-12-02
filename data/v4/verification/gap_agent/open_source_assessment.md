# Open-source assessment of the v4 gaps (2 Dec 2026)

Question: for each kind of empty cell (862 cells, 19 model columns, `data/v4/out/gaps_long.csv`), can a free, public
source fill it, and under which conditions? The time rule applies: an input may only use what was public at t0
(before trading). A later publication may only **locate** a number or **cross-check** a number that is also printed in
a t0 document. Vendor data (Fintables, İş Yatırım, Matriks, Finnet, doviz.com, dunya.com, ...) is QA only.

Verdicts: **FILLABLE** = an open source prints the same figure, same definition and period, and was public in time;
**LOCATOR_ONLY** = useful to find or check a number, not a source; **NOT_FILLABLE** = no source can give it without
changing the definition.

Budget used: 11 KAP requests out of 60 (at least 5 s apart; no 429 or block). No project file changed apart from the
two output files. One side effect: the `goster` page tool wrote two PNGs into `data/v4/verification/gap_agent/png/`
(`BESTE_ftr_1550727_1_p8_0-30_z2_r0.png`, `ARASE_ftr_973287_1_p17_0-100_z2_r0.png`). No build, OCR or GPU.

## 0. Bottom line

| Cause (cells) | Open source as a SOURCE | Open source as LOCATOR / cross-check | Cells an open source could fill |
|---|---|---|---|
| Printed but not read: financial inputs (501) | NOT_FILLABLE. The only time-valid public copy is the same t0 document we hold (KAP; some lead managers host copies too) | LOCATOR_ONLY: later KAP statements. Exact match for FY≤2021, a uniform inflation factor for FY≥2023, weak for FY2022, nothing for interim balance sheets | **0** (they must be read in the held documents) |
| Printed but not read: realised new shares (15 + 1 shared with equity) | **FILLABLE** (under the same time class as the result announcement): Borsa Istanbul's KAP notice "Payların İşlem Görmeye Başlaması" gives the capital after the offer, before trading | also a cross-check of the result announcement | **up to 16** (8 IPOs; tested on 1) |
| Printed but not read: proceeds (34), discount (1) | NOT_FILLABLE (same t0 documents only) | post-IPO "fon kullanım" reports quote the plan (not tested) | 0 |
| Printed but not read: founding year (1, BESTE) | not needed: the held t0 price report prints it (seen on image) | KAP registry field agrees | 0 (1 by reading the held page) |
| Withheld: founding year (4) | depends on a rule; under the strict time rule none | KAP registry date, company sites | 0 strict; ARASE settled by held documents (see §3) |
| Withheld: demand (3) | NOT_FILLABLE: the lead manager's site repeats the same "demand = distributed" table (BALSU) | – | 0 |
| Withheld: proceeds (12), bounds checks (5) | NOT_FILLABLE | LOCATOR_ONLY | 0 |
| Unread scans (3, HOROZ proceeds) | NOT_FILLABLE (same documents) | a re-published, sectioned copy of the prospectus exists on KAP (27.05.2024, before trading) | 0 (see §2.4) |
| Undefined by definition (283) | NOT_FILLABLE | – | 0; options to redefine in §4 |

**Expected open-source fills under the current definitions: about 16 cells (realised), all other categories 0.**
The open sources are still useful as locators and cross-checks for about 230 financial cells (§1).

## 1. "Input not read: printed in a held document": financial inputs (501 cells)

Counts by reporting regime (fiscal year from `dataset_v4.csv`, or the listing year minus 1 if empty):

| Regime | All financial cells | Income-statement-only cells | Balance-sheet cells (year-end / interim / unknown date) |
|---|---|---|---|
| FY ≤ 2021 (no TMS 29) | 216 | 84 | 34 / 42 / 56 |
| FY 2022 (first-time TMS 29 in the FY2023 report) | 128 | 74 | 2 / 36 / 16 |
| FY ≥ 2023 (statements already under TMS 29) | 157 | 77 | 18 / 24 / 38 |

### 1.1 Source table

| Source | Free / public? | Figure there? | Same definition and period? | Time-valid? | Verdict |
|---|---|---|---|---|---|
| KAP copy of the prospectus, audited statements and price report (the documents we hold) | yes | yes (that is why the cause is "printed") | yes | yes (t0) | the source itself, but it adds nothing to the held copy |
| Lead managers' copies of the same annexes (e.g. halkyatirim.com.tr "EK 3 - Bağımsız Denetim Raporu (2021.06)" for Doğu Aras; tskb.com.tr and ykyatirim.com.tr prospectus annexes; garantibbva.com.tr BALSU material) | yes | the same pages | yes | yes (the same t0 document) | FILLABLE only in the sense of "same document, another copy". Worth trying only where our copy is a bad scan. Not tested whether these copies have a better text layer |
| KAP structured financial reports published after listing (`/tr/api/BildirimPdf/{index}`; the comparative column repeats the prior period) | yes (no login; the attachment needs the KAP Java wrapper removed, see `src/ipostreak/kap.py`) | yes for year-end figures; never for interim balance sheets (an interim report compares to the previous year-end) | FY≤2021: nominal, so the same unless restated. FY2022: first TMS 29 restatement, so line-specific factors. FY≥2023: the same figure times one index factor | **no** (published after t0) | **LOCATOR_ONLY** |
| SPK weekly bulletin (spk.gov.tr) | yes | no financials; approved capital increase, sale of existing shares and price | – | yes | NOT_FILLABLE for financials (it can cross-check the planned new shares). Not fetched in this run |
| Borsa Istanbul data | yes | no company financials | – | – | NOT_FILLABLE |
| Company investor-relations sites | yes | later annual reports, often a 5-year summary | restated / TMS 29 | no | LOCATOR_ONLY |
| Wikipedia | yes | rarely, unsourced | no | no | NOT_FILLABLE |

### 1.2 Tests

**KLKIM (FY2020, IPO May 2021), `ebitda`: depreciation missing.** KAP attachment
`https://kap.org.tr/tr/api/file/download/4028328c7da7e73c017f45e4c9f54073` (consolidated FY2021 audited statements,
published after listing). The comparative column 2020 prints "Esas faaliyet karı" **86.402.773**, the same as
`x_operating_profit` in the work list. The cash-flow adjustment for depreciation in the 2020 column reads
18.632.527 in the text layer (the layout extraction mixes the columns, so this was not checked on the image). The
held t0 audit report prints exactly this number: `izahname_933285_1.pdf p12` "amortisman ve itfa payları 13, 15, 16,
30 **18.632.527** 12.823.734 5.700.420" (OCR text). The note also says "2021 yılına ait finansal tablolarda TMS 29 ...
enflasyon düzeltmesi yapılmamıştır". Conclusion: for FY≤2021 the next year's comparatives repeat the t0 figures
one-to-one. They are a reliable locator, and the value is then entered from the t0 page.

**KOCMT (FY2023, BS 2023-12, IPO May 2024), `ebitda` + `borrowings`.** KAP FY2024 annual report, disclosure 1399163,
`https://www.kap.org.tr/tr/api/BildirimPdf/1399163`. The 2023 comparatives are restated to 31.12.2024 purchasing power:

| Item (FY2023 / 31.12.2023) | t0 (work list) | KAP FY2024 comparative | Ratio |
|---|---|---|---|
| Hasılat | 10.954.841.228 | 15.816.465.176 | 1.4437877 |
| Dönem kârı | 79.070.821 | 114.161.481 | 1.4437877 |
| Toplam varlıklar | 7.275.927.510 | 10.504.894.749 | 1.4437877 |
| Toplam özkaynaklar | 5.042.527.600 | 7.280.339.397 | 1.4437877 |
| Amortisman ve itfa gideri ile ilgili düzeltmeler | (missing) | 173.245.316 | 173.245.316 / 1.4437877 = 119.993.621 |

The t0 price report prints "amortisman ... **119.993.621**" for 2023 (`ftr_1281253_1.pdf` p29 and p34, OCR text). So for
FY≥2023 the later comparative equals the t0 figure times one factor. Dividing it back is a **cross-check** that can
confirm every digit of a t0 reading. It is not a source: it is a computation, and the rule forbids computed values.
The same KAP report also locates the borrowing lines (Kısa vadeli borçlanmalar 1.135.541.633, Uzun vadeli
borçlanmalar 8.920.835 at 31.12.2023, both restated). The t0 values are these divided by 1.4437877 and must be read on
the t0 page.

Ratios (equity/assets, margin, ROE) are invariant to a uniform factor. But the time rule and the "never compute" rule
still apply, so this does not make them fillable.

**FY2022 (first-time TMS 29).** Not tested; one probe of the KAP index for 11 March 2024 found none of the target
companies' FY2023 reports. Under TMS 29 first application, income-statement lines are indexed from the month of each
transaction. The factor therefore differs by line, so a later comparative only shows that a line exists.
LOCATOR_ONLY (weak).

**Interim balance sheets (102 cells with an interim BS date, and part of the 110 with no date).** No later report
repeats an interim balance sheet. NOT_FILLABLE, no locator.

### 1.3 Practical use

Where an agent reading a t0 page is unsure of a digit, the later KAP comparative settles it: exact for FY≤2021, after
dividing by the factor for FY≥2023 (take the factor from a line already read at t0, e.g. revenue). The way to find
the report: one `byCriteria` query for the publication day (`{"fromDate":d,"toDate":d,"memberType":"IGS"}`), filter
`stockCodes` and `subject == "Finansal Rapor"`, then `BildirimPdf/{disclosureIndex}`. That is 2 KAP requests per IPO.
`pdftotext -raw` reads these structured PDFs well; `-layout` mixes the columns.

## 2. Other "printed but not read" inputs

### 2.1 Realised new shares (`realised`: 15 cells + 1 `equity;realised`; AKFIS, ANGEN, BORLS, GLRMK, KCAER, KRPLS, KTSKR, SEGMN)

| Source | Free? | Figure there? | Same definition? | Time-valid? | Verdict |
|---|---|---|---|---|---|
| Borsa Istanbul KAP notice "Payların İşlem Görmeye Başlaması" (member type DDK) | yes | yes: capital after the offer that is listed | the **capital after the offer as realised** (= `x_capital_after_realised`); new shares realised = that minus the capital before (one subtraction of two printed numbers) | published after the sale and **before trading** (KRPLS: 26.07.2022 18:02, trading 28.07.2022). The same time class as the result announcement, which the data set already uses for realised shares | **FILLABLE** for `x_capital_after_realised`. For `new_shares_realised` it is FILLABLE only if the project accepts the subtraction |
| SPK bulletin | yes | planned figures only | no (plan) | yes | LOCATOR_ONLY |
| Later KAP "Şirket Genel Bilgi Formu" (paid-in capital) | yes | yes | yes, if no later capital change | no | LOCATOR_ONLY |

Test, KRPLS: `https://www.kap.org.tr/tr/api/BildirimPdf/1047823`: "Koroplast ...'nin 78.500.000 TL nominal değerli
paylarının halka arzı tamamlanmış olup, Şirketin sermayesini temsil eden **174.600.000 TL** nominal değerli payları
Kotasyon Yönergesi'nin 8'inci maddesi çerçevesinde kota alınmıştır. Halka arz edilen Şirket payları 28/07/2022
tarihinden itibaren Yıldız Pazar'da 4,68 TL/pay baz fiyat ... işlem görmeye başlayacaktır." The planned capital after
is 174.600.000 and the capital before 150.000.000 (`dataset_v4.csv`), so 24.600.000 new shares were issued as
planned. Cost: about 2 KAP requests per IPO (one DDK `byCriteria` around the first trading day, one `BildirimPdf`).

### 2.2 Proceeds (34 printed + 12 withheld + 3 unread scans)

| Source | Free? | There? | Same definition? | Time-valid? | Verdict |
|---|---|---|---|---|---|
| Sale announcement / prospectus item 28.2 / price report on KAP or lead managers' sites | yes | yes | yes | yes | same documents as held, so no gain |
| Post-IPO "halka arzdan elde edilen fonun kullanımına ilişkin rapor" (KAP, with annual reports) | yes | usually quotes the prospectus plan table, plus actual use | the plan part yes | no | LOCATOR_ONLY (not tested in this run) |
| News / vendor IPO pages ("fon kullanım yeri" pie charts) | yes | often | rounded, sometimes gross proceeds | partly | QA only |

The 12 "withheld" cells are cases where the two codings disagree. That is a coding question; no outside source can
resolve it, though a fund-use report can show how the issuer itself classified the plan.

### 2.3 Discount (1 cell)

Printed only in the price report. No other public source; vendor pages copy it (QA only). NOT_FILLABLE as an open
source.

### 2.4 Unread scans (HOROZ, 3 proceeds cells)

The same prospectus was published again on KAP in sections on **27.05.2024 13:54** (`izahname_1291163_1.pdf` ...
`izahname_1291173_1.pdf`, marked `known_at_t0=False` in `docs.csv`). Trading began after the results of 03.06.2024,
so these copies were public before trading. If the time rule is "public before trading" (as in this task), not "by
the day the offer documents were final" (`belgeler`), these copies are time-valid and may be easier to read. This is a
question for the project, not an open-source fill.

### 2.5 Founding year (BESTE, 1 cell)

The held t0 price report prints it: `ftr_1550727_1.pdf` p8, seen on the page image: "Şirket, Best Brands Grup Enerji
Yatırım A.Ş. unvanıyla **23.11.2018** tarihinde ... İstanbul/Beykoz'da 166141-5 ticaret sicil numarasıyla anonim şirket
hüviyetinde süresiz olarak kurulmuştur." KAP's registry field agrees (Tescil Tarihi 23/11/2018, Sicil No 166141-5). No
open source is needed; the gap agent can enter 2018 from the held page.

## 3. Founding year: the withheld cases (ARASE, AVPGY, YIGIT, BALSU) and BESTE

Every quote with its URL is in `open_source_founded.csv`. Summary:

| Code | t0 documents | KAP "Tescil Tarihi" (current page) | Company site / Wikipedia | Remark |
|---|---|---|---|---|
| ARASE | 6.1.3: tescil 16.05.2013; price report p25: "16.05.2013 tarihinde, Aras EDAŞ paylarının iktisabına yönelik özel amaçlı bir şirket olarak kurulmuş" | 16/05/2013 | – | **The conflict is not real.** The "1998" in `firm_age_conflicts.csv` (`ftr_973287_1.pdf` p17, seen on the image) belongs to the foreign peer companies EMERA INC and CPFL ENERGIA SA in the valuation peer table. Every source on the issuer says 2013 |
| AVPGY | 6.1.3: "6 Temmuz 2010 tarihinde kurulmuştur"; audit note 1: "2011 yılında ... kurulmuştur" | 06/07/2010 | – | 2 of 3 t0 sources and KAP say 2010 |
| YIGIT | audit note 1: 1976 (business start); 6.1.3: articles registered 16.11.1981 | **14/11/1996** (a third date) | company site: "1976: ... was established"; activity report (not opened, after the IPO): Ltd. Şti. articles registered 08.03.1984 | 3–4 different events: business start 1976, legal entities 1981/1984, A.Ş. or registry change 1996 (my reading, not confirmed) |
| BALSU | 6.1.3: registered 22.02.2001; price report: "28 Haziran 1985 ... Balsu Gıda Sanayi A.Ş. unvanıyla resmi olarak kurulmuş" | **22/01/2001** (the month differs from our 6.1.3 note; check the 6.1.3 page) | site timeline: "1979: ... A&C Marketing GmbH", "1985: Balsu Food Company"; Wikipedia: 1979 / 1985 / category 1984 | 1979 = the family's German trading firm, not the issuer |
| BESTE | price report p8: 23.11.2018 (seen) | 23/11/2018 | – | settled by the held t0 document |

**Ticaret Sicili Gazetesi** (ticaretsicil.gov.tr): the site could not be opened (TLS certificate error from the fetch
tool). Secondary descriptions say the search needs a free user account. **Not checked**; it would only confirm
registration events (incorporation, change of legal form), which the prospectus item 6.1.3 already gives.
**MKK e-Şirket / e-YAKS**: not checked. **SPK**: no founding data.

Rule options (for the user; not decided here):

- **R1, "issuer's own founding statement in the t0 documents, change of legal form is not a founding"** (the
  current column definition). Earliest year that a t0 document gives as the founding of the issuer itself (not a
  shareholder, peer or predecessor trading firm). Result: ARASE 2013, AVPGY 2010 (or 2011 if the audit note is
  preferred), YIGIT 1976, BALSU 1985, BESTE 2018.
- **R2, "legal registration of the present legal entity" (prospectus item 6.1.3).** ARASE 2013, AVPGY 2010, YIGIT
  1981, BALSU 2001, BESTE 2018. KAP's "Tescil Tarihi" is not a safe proxy for R2 (YIGIT 1996 differs from 6.1.3).
- **R3, "precedence order: audited note 1 > price report > prospectus 6.1.3, withhold if the top source is
  ambiguous".** AVPGY 2011 (audit note), YIGIT 1976, BALSU: note 1 not quoted here (check), ARASE 2013, BESTE 2018.

Under any rule, ARASE (2013) and BESTE (2018) are settled by t0 documents. AVPGY depends on whether one audit note
outweighs 6.1.3 and the registry. YIGIT and BALSU differ by 5 to 16 years between R1 and R2; at ages of about 40
and 48 years under R1, the choice changes the feature noticeably. Open sources only confirm that the dates are
registration events; they cannot choose the rule. Under the strict time rule no open source is a source here (KAP
registry pages are current pages, not t0 documents).

## 4. Categories undefined by definition (283 cells)

| Category (cells) | Checked | Can any source fill it as defined? | Option that would make it fillable (a definition change) |
|---|---|---|---|
| No investor-group tranches, exchange sale: `d_demand_multiple_retail` and `_inst` (136 = 68 IPOs × 2) | ISKPL `sonuc_904444_1.pdf` p1 and HUNER `sonuc_1002294_1.pdf` p1 (held, text layer): "Halka arz, Borsa İstanbul Birincil Piyasa'da 'Borsa'da Satış-Sabit Fiyatla Talep Toplama ve Satış' yöntemi ile yapıldığından, herhangi bir yatırımcı grubuna tahsisat yapılmamıştır." Only the TOTAL demand is printed ("halka arz büyüklüğünün toplamda 14,2 katına denk gelen filtre edilmemiş 160,411,855 TL nominal değerli talep"; HUNER "3 katına ... filtre edilmemiş 383.347.785 TL nominal değerli talep"), plus the distribution by group (the share of the shares each group received). A web search found no Borsa Istanbul publication of primary-market demand by investor group | **NOT_FILLABLE (confirmed)**: no group demand exists, because no group was allotted anything | (a) set both group multiples to the total multiple for exchange sales, with an indicator `exchange_sale=1`. (b) Keep them empty and rely on the indicator (tree models handle NaN). (c) A new feature for all IPOs, the group's share of the distributed shares, which is printed for exchange sales too. It is a different quantity, not demand. Note: exchange-sale totals are "filtre edilmemiş" (unfiltered) demand, which may not match the book-building definition |
| Loss in the last FY: `c_pe` 7, `d_pe_post` 7, `c_peg` 4 (18) | – | NOT_FILLABLE: P/E with negative earnings is undefined | earnings yield E/P = net profit / market value (defined and monotone for losses); or keep P/E and add a `loss` flag |
| Profit fell or the year before was a loss: `c_peg` (48) | – | NOT_FILLABLE | drop PEG and use P/E plus net-profit growth as separate inputs (growth is defined unless the previous year's profit ≤ 0) |
| Financial company (40 = 10 IPOs × 4 columns) | DSTKF bdr `izahname_1383335_1.pdf` p10 (OCR text): the income statement starts "I. Esas faaliyet gelirleri 2.109.365 / Faktoring gelirleri", with no "Hasılat" | NOT_FILLABLE as "Hasılat"; EV/EBITDA and net debt/EBITDA are not meaningful for lenders | revenue := the top line of the financial-sector format ("Esas faaliyet gelirleri" for factoring/leasing; "Satış gelirleri"+"Hizmet gelirleri" for brokers). This would fill `c_profit_margin_pct` and `c_revenue_growth_pct` (20 cells) from the held t0 documents. Leave the EBITDA ratios empty (20 cells) |
| No new shares, so no proceeds (39 = 13 IPOs × 3) | – | NOT_FILLABLE: the company receives nothing | set the three shares to 0 with an indicator "no primary proceeds" (already implied by new shares = 0); or define the shares over the total offer, but the selling shareholders' use of the money is not disclosed |
| EBITDA not positive (2, SVGYO) | – | NOT_FILLABLE | EBITDA/EV and EBITDA/net debt (yields), defined for EBITDA ≤ 0 |

## 5. Withheld demand (BALSU, BASGZ, KZBGY: 3 cells)

BALSU, lead manager's page `https://gedik.com/halka-arz-aracilik-kategoriler/gecmis-halka-arzlar/balsu-gida-halka-arzi`:
the "Halka Arz Sonuçları" table has a TALEP column whose total is 278.000.000 nominal, the same as DAĞITIM (60,55 %
/ 33,36 % / 6,09 %). That is the same "demand = distributed" problem as the KAP announcement, so there is no
independent demand figure. News articles also give no multiple. **NOT_FILLABLE.** BASGZ and KZBGY were not checked
on the web.

## 6. What I could not check

- FY2022 first-time TMS 29 comparatives (no example fetched); the line-specific factor statement is from the standard,
  not tested.
- Whether lead managers' copies of the t0 documents have better text layers than our KAP copies.
- Post-IPO fund-use reports (proceeds) and the Şirket Genel Bilgi Formu history: not fetched.
- Ticaret Sicili Gazetesi (TLS error; reportedly needs a free account), MKK e-Şirket / e-YAKS, SPK bulletins: not
  fetched.
- YIGIT's 30.06.2024 activity report (over 10 MB, not opened): the 1984 date is from a search summary only.
- The KLKIM depreciation comparative (18.632.527) was read from a mixed-column text layer, not checked on the image.
  The KOCMT comparative numbers come from `pdftotext -raw` of a digital PDF (reliable, but not seen as an image).
- Only 1 of the 8 realised-shares IPOs was tested against the Borsa Istanbul listing notice.

KAP requests made (11): 2 attachment / BildirimPdf downloads for the financial tests, 3 `byCriteria` day queries
(2025-03-03 IGS, 2024-03-11 IGS, 2022-07-26..28 DDK), 5 company general-information pages, 1 BildirimPdf (KRPLS
listing notice).
