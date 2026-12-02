# Second (blind) reader: brief (2 Dec 2026)

Read `BRIEF.md` in this folder first (rules, definitions, tools); everything there applies. Your task differs:
another reader has already read some values; you read the SAME items again, independently, without seeing their
numbers. Only values on which both readings agree exactly will be used.

Your list (`blind_batchK.csv`) gives per row: code, input, item, period, document, page, unit_hint. The document and
page are where the first reader found the item; the period says which column (FY2022 = the fiscal year 2022;
a date such as 2023-03-31 = that balance-sheet column). `unit_hint = thousand` means the first reader judged the table
to be in thousands of TL.

For each row:
1. Show the page image (`goster`, zoom 2-3, bands with `--y` for small digits) and find the item's row and the
   period's column yourself. Check the column header and the table's unit yourself (do not rely on the hint).
2. Write the value as printed, converted to TL (x1000 for a thousands table), negative for a bracketed number.
3. If the row or column you find does not exist on that page, or the period of the column is not the one asked, or
   the item is not that line (e.g. a sub-line, a total of another block), say so: verdict NOT_ON_PAGE or
   DIFFERENT_ITEM, and if you find the right line elsewhere in the t0 documents, give that page and value with
   verdict FOUND_ELSEWHERE.
4. For an item whose value would be 0 under the strict rule ("block seen in full, no such line"), check the whole
   liabilities block on the image yourself; verdict ZERO_LINE only if you see the block to its total without the line.
5. Also tell if the existing work-list values of the same IPO (worklist.csv, columns x_...) appear in the same column;
   if not, note it.

Output CSV (UTF-8): `code,input,item,period,value,unit,document,page,row_label,column_header,verdict,note` with verdict
one of FOUND, ZERO_LINE, NOT_ON_PAGE, DIFFERENT_ITEM, FOUND_ELSEWHERE, UNREADABLE. No web, no edits to other files,
no build, no OCR. Reply with counts by verdict.
