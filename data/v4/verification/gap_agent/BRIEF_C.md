# Correction readers: brief (2 Dec 2026)

Read `BRIEF.md` in this folder first: rules, definitions, tools and the time rule apply unchanged.

Task: some values ALREADY in the data set are suspected to be wrong (a table in another currency, a table in
thousands taken as lira or the reverse, a rounded summary figure, a wrong line, a profit line after non-controlling
interests, a figure before sales returns). The list `corrections_list.csv` gives code, item, the period
(`period_hint`; "see work list" = use `fy` for income items and `bs_date` for balance-sheet items, both given in the
list), the current value and where to start. Two readers work on the same list independently; only values both give
alike will be used. Do not open any other reader's output (files readC_*.csv other than your own, readA_*, readB_*).

For each row, read the item by the definitions of BRIEF.md (total profit "Dönem Kârı (Zararı)" incl. non-controlling
interests; revenue = "Hasılat" net of returns; borrowings = the lines as printed; values in TL) from the AUDITED
statements in the t0 documents where held (`belgeler CODE`: kinds bdr, izahname, izahm), else the price report.
Check the table's currency and unit in its heading yourself. Then give:

- `value`: the correct value in TL as you read it on the page image (empty if you cannot settle it);
- `verdict`: CURRENT_RIGHT (the current value is right), CORRECTED (your value differs), AMBIGUOUS (a definition choice
  is needed; explain), UNREADABLE, NOT_PRINTED;
- document, page, row label and column header as printed, the unit and currency of the table, and a note.

Output CSV (UTF-8): `code,item,period,current_value,value,verdict,unit,document,page,row_label,column_header,note`.
No web, no other edits, no build, no OCR. Use only helper scripts with a name unique to you, inside your own subfolder.
Reply with counts by verdict.
