# Coding rules: planned use of IPO proceeds (1 Dec 2026)

Two coders apply these rules independently to the same passages (data/v4/out/proceeds_passages.csv: code, file,
page, passage; the passage is the prospectus text around item 28.2 "Halka arzın gerekçesi ve halka arz gelirlerinin
kullanım yerleri", or the summary item E.2b, OCR'd or from the text layer). Only values both coders give alike are
published.

For each IPO give the planned shares of the COMPANY's net proceeds (from the capital increase; the selling
shareholders' proceeds are not the company's) in four categories, in per cent:

- invest_pct: investment: capital expenditure, new plants, machinery and equipment, capacity, land or property for the
  business, real-estate projects of a REIT, acquisitions of companies or stakes, R&D investment, technology
  investment, renewable-energy plants.
- debt_pct: repayment of financial debt: bank loans, bonds, leasing debt, "finansal borçların kapatılması".
- wc_pct: working capital: "işletme sermayesi", raw materials, inventory, supplier payments, operating expenses,
  financing of receivables.
- other_pct: everything else: marketing, sales network, general corporate purposes, unspecified.

Rules:
1. Use the shares printed in the passage. A range ("%75-85") counts at its midpoint (80).
2. One line that names two categories ("Ar-Ge yatırımlarının finansmanı ile ... ilave işletme sermayesi ihtiyacı
   %75-85") is split equally between them; write "split" in the note.
3. A line that only says the shares may be shifted between uses ("kalemler arasında %10 geçiş yapılabilir") is
   ignored.
4. If the passage gives uses but no shares, leave all four empty and write "no shares stated".
5. If the offer has no new shares (only existing shareholders sell), leave all four empty and write "no new shares".
6. If several passages of the same IPO disagree, use item 28.2 over the summary; note it.
7. Do not compute, guess or look anything up outside the passage. Write the page you used.

Output CSV columns: code, invest_pct, debt_pct, wc_pct, other_pct, page, note

Clarifications (1 Dec 2026, after the first batch; both coders had applied them the same way, written down so that
the second batch follows them too):
8. When the passage is cut off inside item 28.2 (or the table runs on), the following pages of the same item may be
   read on the page image; say which pages in the note.
9. Opening new stores or branches (capital expenditure on premises and fit-out) is investment; "sales network" under
   other means marketing and distribution spending. R&D investment is investment.
10. "Tamamı" (all of the proceeds) for one use is 100 for that use.
11. Ranges are taken at their midpoints even when the midpoints do not add up to 100 (ASTOR 107.5).
12. (1 Dec 2026, batch 4) A passage may come from the price report (file ftr_*.pdf or ftrannex_*.pdf) when the IPO has
    no prospectus passage (VBTYZ has no prospectus on KAP). The same rules apply; say so in the note.
13. A passage that only refers to item 28.2 elsewhere ("... 28.2 numaralı bölümünde açıklanmaktadır") gives no shares by
    itself: read the item on the following pages of the same file if they are given, else "no shares stated".
14. (2 Dec 2026, batch 8, the gaps) A category may be coded 0 when the passage names no use of that category and any
    remainder printed without a share is named and belongs to another category (e.g. "the rest for further
    investments"). Batch 8 was coded by two new coders on the page images and fills only the categories that were
    empty in the data set (tools/eksik_ajan/proceeds_batch8.py); published categories were not changed.
