"""ipostreak: reproducible pipeline for forecasting IPO limit-up streaks on Borsa Istanbul.

Data sources (all public, downloaded by the scripts in ``scripts/``):
- Borsa Istanbul daily equity bulletins (``thb`` trading bulletin, ``thm`` price-limit bulletin).
- Public Disclosure Platform (KAP) disclosures: sale announcements, price determination reports,
  prospectuses and IPO result announcements, with their publication timestamps.
"""

__version__ = "0.1.0"
