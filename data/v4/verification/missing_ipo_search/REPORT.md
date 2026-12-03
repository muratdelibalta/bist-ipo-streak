# Search for IPOs missing from the universe (3 December 2026)

Trigger: HATSN (Hat-San Gemi, first trading day 2023-09-22) was a real IPO that the frozen universe step excluded
(name match 0.5 < 0.6: KAP writes "Hat-San", the bulletin "HATSAN"). It was added through
`data/manual/universe_overrides.csv`. The search below asked whether any other IPO is missing. Scripts:
`tools/eksik_arz_arama/` (local files only, except `kap_followup.py`, which queries KAP with 4 s between requests).

## 1. New equity codes left out of the universe (`excluded_codes_scan.txt`)
`data/interim/universe_auto.csv` lists 274 new codes since 2021-01-01; 39 are not in the universe after HATSN. For
each, the KAP index was searched for an offer document (sale announcement, price report, prospectus, exchange
primary-market announcement, result form) in the 75 days before the first trading day whose title or summary names
the company. None was found, except documents of other companies (KGYO: Vakıf GYO; SKYLP: Pasifik Donanım, which is
PASEU in the sample; LYDYE: Yeşil Yatırım Holding). The limit-up closes in the first 10 trading days of these codes
were also counted: only DUNYH (6 from day 1) and RUZYE (5) ran at the limit. RUZYE is the code of Altınyağ
Madencilik in KAP since 2021 (a renaming); DUNYH listed through a merger (KAP 1487385 "Birleşme İşleminin Tescili",
1494497 "Birleşme Kapsamında Onaylı İhraç Belgesi", 30.09.2025): no public offering.

## 2. Offer documents that no IPO links to (`unlinked_offer_documents.txt`)
All sale announcements and price reports of the KAP index from November 2020 on that no IPO of the universe links to
(196 after HATSN). Nearly all are sales of shares left over from rights issues of companies already listed. Three
are IPO offers of companies that have no new code in the exchange bulletins: Dünya Varlık Yönetim (DNYVA; prospectus,
price report and sale announcement 17.01.2025), MİSH Dekorasyon (sale announcement 17.02.2026) and Bewen Enerji
(prospectus, price report and sale announcement 25.07.2026). `kap_followup.py` listed every KAP disclosure naming them
in the 50–60 days after: analyst reports and, for Dünya Varlık, bond coupons, but no result announcement; none of the
three codes ever appears in the share-day panel. These offerings did not lead to a listing in the sample period.

## 3. Listings after the end of the first-day file
`data/interim/bist_first_days.csv` ends on 2026-09-17; the share-day panel runs to 2026-11-06. No code appears for
the first time in the panel after 2026-09-17 (35 trading days), so no IPO of 18 September – 31 October 2026 is missing.

**Conclusion:** HATSN was the only IPO missing from the universe.
