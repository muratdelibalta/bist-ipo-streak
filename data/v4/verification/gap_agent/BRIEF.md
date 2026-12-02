# Gap-assessment agent: brief (2 Dec 2026)

Project: data set v4 of the paper "Forecasting the Limit-Up Streak of Borsa Istanbul IPOs Before Trading Starts".
Project root: the project folder (all paths below are relative to it).
232 IPOs (2021-2026). Some model inputs are empty although the value is printed in a document we hold, because the
automatic reader (OCR + table rules) could not read it. Your job is to settle such gaps one by one, with evidence.

## Absolute rules

1. **No wrong data.** A value you are not sure of is NOT entered: give a verdict instead. An empty cell is fine; a
   wrong number is not. Never estimate, compute from other lines, round, or "fix" a number. Never guess a digit.
2. **Evidence for every value**: document file, page number, the row label and the column header exactly as printed,
   and the unit of the table. You must have SEEN the number on the page image (`goster`), not only in OCR text (OCR
   text is only for finding pages; it often has wrong digits).
3. **Time rule (no look-ahead).** Company inputs (financials, discount) may only come from documents with
   `t0=yes` in `belgeler` (published by the day the offer documents were final). Demand and realised shares come from
   the result announcement (`sonuc`). Never use anything published later (later annual reports, news, vendor sites)
   as the source of a value. You may NOT use the web at all in this task (another agent does the open-source check).
4. Do not edit any project file except your own output CSV. Do not run the build. Do not start OCR. Do not run
   anything on the GPU. Do not delete files.
5. Work in English in the CSV notes (Turkish quotes as printed are fine).

## Tools (read-only)

Run from the project root with the OCR environment's Python (it has PyMuPDF):

```
.venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py belgeler CODE
.venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py ara CODE "regex" --t0 [--kind ftr,bdr,izahname,izahm]
.venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py metin CODE FILE PAGE
.venv-ocr/Scripts/python.exe -X utf8 tools/eksik_ajan/sayfa.py goster CODE FILE PAGE [--zoom 2] [--y 0.3 0.7] [--rot 90]
```

- `ara` searches the cached page text, folded to ASCII lower case (ö->o, ş->s, ı->i ...). Useful patterns:
  `"toplam varl|ozkaynaklar"`, `"amortisman.{0,40}(duzelt|itfa)"`, `"kisa vadeli borclanma"`, `"esas faaliyet kar"`,
  `"donem kar"`, `"hasilat"`, `"nakit ve nakit benzer"`. OCR text is noisy: try loose patterns.
- `goster` writes a PNG and prints its path; open the path with the Read tool to see the page. Use `--y a b` to show a
  horizontal band (fractions of the height) with `--zoom 3` when digits are small. `--rot 90` or `--rot 270` for
  landscape tables.
- Work list: `data/v4/verification/gap_agent/worklist.csv` (one row per IPO x missing input; columns explained below).
  Document list: `data/v4/verification/gap_agent/docs.csv`.

## Definitions the data set uses (follow them exactly)

- **Last fiscal year (FY)**: the IPO's `x_fiscal_year` in the work list. If it is empty, it is the latest complete
  12-month fiscal year with an audited income statement in the t0 documents (normally the calendar year ending
  31 December before the offer). Interim periods (3, 6, 9 months: "3Ç", "30.06", "9A") are NEVER a fiscal year.
- **Previous year**: the fiscal year before FY (for `revenue_prev`, `net_profit_prev`).
- **Last balance sheet (BS)**: `x_balance_sheet_date` in the work list (it can be an interim date such as 2021-06).
  If empty, the latest balance-sheet date printed in the t0 documents. All balance-sheet items (equity, total assets,
  cash, borrowings) must come from the SAME column (same date) as the values already in the work list. If the work
  list already has e.g. `x_total_assets` for this IPO, check that your column shows that same number; if it does not,
  you have the wrong table/column (a subsidiary, a segment, another date) - stop and report.
- Items (write them with these names):
  - `revenue`, `revenue_prev`: "Hasılat" (net sales) of FY and of the year before.
  - `net_profit`, `net_profit_prev`: "Dönem Kârı (Zararı)" - the TOTAL profit for the period, not the parent's share
    (if only the parent share is printed, report it with verdict AMBIGUOUS). A loss is negative.
  - `operating_profit`: "Esas Faaliyet Kârı (Zararı)" of FY.
  - `depreciation`: the cash-flow statement line "Amortisman ve itfa gideri ile ilgili düzeltmeler" of FY (the
    adjustment line of the indirect cash-flow statement; NOT a partial line from the expense notes). EBITDA in the
    data set is operating_profit + depreciation.
  - `equity`: "Toplam Özkaynaklar" (total equity incl. non-controlling interests) at BS.
  - `total_assets`: "Toplam Varlıklar" at BS.
  - `cash`: "Nakit ve nakit benzerleri" at BS (balance-sheet line).
  - `debt_short`: "Kısa vadeli borçlanmalar" at BS; `debt_short_ltpart`: "Uzun vadeli borçlanmaların kısa vadeli
    kısımları" at BS; `debt_long`: "Uzun vadeli borçlanmalar" at BS. Take the lines as printed. If the statement
    prints lease liabilities ("Kiralama işlemlerinden borçlar") as SEPARATE lines, do not add them, but write their
    amounts in the note. A borrowing item may be 0 ONLY when you have seen the whole liabilities block (short-term or
    long-term) on the image, down to its total, and no borrowing line is in it; then write value 0 and note
    "block seen in full, no such line".
  - Work-list input names map to items: `ebitda` -> the missing ones of operating_profit / depreciation;
    `borrowings` -> the missing ones of cash / debt_short / debt_short_ltpart / debt_long; `net_profit` ->
    net_profit (and net_profit_prev if empty); `revenue` -> revenue (and revenue_prev if empty); `equity`;
    `total_assets`. Fill only items that are empty in the work list (an `x_...` column that is blank). For cash and
    debts the work list columns are `x_cash`, `x_debt_short`, `x_debt_short_ltpart`, `x_debt_long`.
- **Units**: write the value in Turkish lira. If the table is in thousands ("Bin TL", "TL'000"), multiply by 1000 and
  write `unit=thousand` in the unit column. Prefer a full-lira table (the audit report in the prospectus, `bdr`, is
  usually in full lira) over a thousands table when both exist.
- Preferred sources: the audited statements in the prospectus (`bdr`, `izahname`, `izahm`) and the price report
  (`ftr`). If the price report and the audited statements print different numbers for the same item and period,
  take the AUDITED statement and write the other number in the note.
- Other inputs:
  - `realised`: number of new shares actually issued in the offer (nominal TL), from the result announcement
    (`sonuc`): "sermaye artırımı yoluyla satılan pay" / "ihraç edilen" etc. Report also the existing shares sold.
    Item names: `new_shares_realised` (and `existing_shares_sold` in the note).
  - `demand` (verdict only): for BALSU, BASGZ, KZBGY the total demand multiple is withheld because the result
    announcement seems to give only the distributed amount. Check the result announcement: is the DEMANDED nominal
    (talep edilen) printed? If yes, give `demanded_nominal` and `planned_nominal` (the offer size without additional
    sale) with the page; else verdict NOT_PRINTED.
  - `discount`: the IPO discount ("halka arz iskontosu", %) in the price report.
  - `check`: the value was computed but withheld by a bounds check. Read the inputs named in `columns` on the page
    and report whether the inputs are right (verdict CORRECT_INPUTS or WRONG_INPUT with the right value).

## Verdicts (column `verdict`)

- `FOUND`: value seen on the page image, period and unit certain.
- `ZERO_LINE`: borrowing item is 0 under the strict rule above.
- `NOT_PRINTED`: you searched every t0 document (say which) and the item for that period is not printed.
- `OTHER_PERIOD_ONLY`: printed only for other periods (say which).
- `AMBIGUOUS`: printed but a definition choice is needed (leases inside borrowings, parent share only, short first
  fiscal year, restated figures, two different numbers in two audited tables...). Give both numbers and pages.
- `UNREADABLE`: the image itself is not legible.
- `UNDEFINED`: the input does not exist by definition (e.g. a financial company without revenue).

## Output

Write ONE CSV (UTF-8, comma-separated, quoted where needed) to the path given in your task, columns:

`code,input,item,value,unit,period,document,page,row_label,column_header,verdict,note`

- one row per item (an `ebitda` gap with both parts missing gives two rows);
- `period`: `FY2022`, `FY2021` (previous year) or the balance-sheet date `2023-03-31`;
- `value` empty unless verdict is FOUND or ZERO_LINE;
- `note`: anything a checker needs (other number in the other document, leases, why ambiguous).

When you are done, reply with a short summary: counts by verdict, and anything systematic you noticed (a kind of
table the automatic reader misses, a definition problem). Do not paste the CSV in the reply.
