"""Data set v4 (29 November 2026): the offer, demand and company columns are re-extracted from the KAP documents
with a page cache that keeps word coordinates, a second OCR engine for scanned pages, explicit evidence for every
value and consistency checks. The frozen code of the 12 November run (src/ipostreak, scripts) is not changed; this
package only reads its downloads (data/raw/kap), its universe and its labels.

Single entry point:  uv run python veri_seti_olustur.py
"""
