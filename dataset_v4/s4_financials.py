"""Step 4 - company financials from the price determination reports (inputs of block C) and the IPO discount.

Second version (29 November 2026). The first version read every statement line on its own and was checked by an
independent reader on 18 IPOs: 35 of 181 values were wrong, none through a misread digit, all through a wrong choice
(an interim column taken for the fiscal year, a forecast table, a table in dollars, an affiliate's statements, a
thousand-lira table read as liras). This version therefore reads TABLES, not lines:

  1. A table is a period header and the rows under it. Headers printed on two rows ("31 Aralık | 31 Mart" above
     "2019 2020 | 2021") are put together; a bare year counts as a December column only when nothing says otherwise.
  2. A table with a forecast column ("2024T", "2025/4Ç" ...) or in a foreign currency is never a source. Unit, currency
     and forecast marks travel with a header that continues on the next page.
  3. The balance sheet is ONE table (it must carry total assets and equity) and every balance-sheet item comes from
     the same column of it; likewise the income statement (revenue and profit). The income statement is tied to the
     balance sheet through the profit for the period printed in the equity block, where the report prints it.
  4. Identities are enforced: equity, cash and borrowings cannot exceed total assets; profit and EBITDA are compared
     with revenue. A value that breaks one is withheld together with its partner.
  5. Two copies of the same page (a report published twice) are one reading. "Agree" means the same number, not a
     number within half a per cent.

Status: A = the same number for the same item and period in a second, different table; B+ = one table, on a
text-layer page or confirmed by a second OCR pass; B = one table; X = withheld. A report in which several balance
sheets with different totals are printed (subsidiaries, segments) is flagged: its values stay at B and are listed.

Usage:  uv run python dataset_v4/s4_financials.py [--codes A,B] [--show]
Output: data/v4/out/fin_readings.csv (every table row read), data/v4/out/fin_wide.csv (one row per IPO)
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, fold, page_text, tr_number  # noqa: E402
from dataset_v4.tables import Row, page_rows  # noqa: E402

# label patterns on the folded label with everything but letters removed ("Dönem Kârı / (Zararı)" -> "donemkarizarari")
ITEMS: list[tuple[str, str, str]] = [   # (item, statement: flow | stock, pattern)
    ("revenue", "flow", r"^(net)?(hasilat|satisgelirleri|satislar|satishasilati)(net)?(tl)?$"),
    ("gross_profit", "flow", r"^(ticarifaaliyetlerden)?brutkar(i)?(zarar(i)?)?(tl)?$"),
    ("operating_profit", "flow", r"^esasfaaliyetkar(i)?(zarar(i)?)?(tl)?$"),
    ("net_profit", "flow", r"^(net)?donem(net)?kar(i)?(veya)?(zarar(i)?)?(tl)?$|^surdurulenfaaliyetlerdonemkar(i)?(zarar(i)?)?$|^netkar(zarar)?(tl)?$"),
    ("net_profit_parent", "flow", r"^anaortaklik(paylari|payi|aaitnetdonemkari|hissedarlari)(nadusenkar)?$"),
    ("ebitda", "flow", r"^favok(tl)?$|^ebitda(tl)?$"),
    ("ebitda_adjusted", "flow", r"^duzeltilmisfavok(tl)?$"),
    # depreciation and amortisation of the period: the adjustment line of the cash-flow statement (30 Nov 2026), so
    # that EBITDA can be computed the same way for every IPO (operating profit + depreciation)
    ("depreciation", "flow", r"^amortismanveitfa(gider(i|leri)?|pay(i|lari)?)(ile|yle|iyle)?(ilgili)?(duzeltmeler|duzeltme|duzeltmesi)?$"
                             r"|^amortismangider(i|leri)ileilgiliduzeltmeler$"),
    # (1 Dec 2026: a plain "Amortisman giderleri" line is a part of the expense breakdown - BAHKM's price report prints
    # two of them, 3,195,110 and 5,389,651, which add up to the cash-flow line 8,584,761 - and is no longer read)
    ("equity", "stock", r"^(toplam)?ozkaynaklar(toplami)?(tl)?$|^ozkaynaktoplami$"),
    ("equity_parent", "stock", r"^anaortakligaaitozkaynaklar(toplami)?$|^anaortakozkaynaklari?$"),
    ("minority", "stock", r"^kontrolgucuolmayanpaylar$|^azinlikpaylari$"),
    ("total_assets", "stock", r"^toplamvarliklar(tl)?$|^aktiftoplami?$|^toplamaktifler$|^varliklartoplami$"),
    ("total_liabilities_equity", "stock", r"^toplamkaynaklar$|^pasiftoplami?$|^toplamyukumluluklerveozkaynaklar$|^kaynaklartoplami$"
                                           r"|^(toplam)?ozkaynak(lar)?veyukumlulukler(toplami)?$|^yukumluluklerveozkaynaklar(toplami)?$"),
    ("cash", "stock", r"^nakitve(nakit)?benzerleri$"),
    # 1 Dec 2026 (the IPOs without net debt): abbreviations ("Kısa Vad. Borç.", ESCAR; "Uz. Vad. Borç. Kısa Vad. Kıs.",
    # CATES), the financial-debt wording of some statements, and the label of the current portion cut short when its
    # second line ("kısımları") stands apart from the amounts (OFSYM)
    ("debt_short", "stock", r"^kisavadeliborclanmalar$|^kisavad(eli)?borc$|^kisavadelifinansalborclar$"),
    ("debt_short_ltpart", "stock", r"^uzunvadeliborclanmalarinkisavadelikisimlari$|^uzunvadeliborclanmalarinkisavadeli(kismi)?$"
                                   r"|^uz(un)?vad(eli)?borc(lanmalarin)?kisavad(eli)?kis(imlari)?$|^uzunvadelifinansalborclarinkisavadelikisimlari$"),
    ("debt_long", "stock", r"^uzunvadeliborclanmalar$|^uz(un)?vad(eli)?borc$|^uzunvadelifinansalborclar$"),
    # the subtotals of the two blocks of liabilities: they show that a block was read (the rule "no borrowing line")
    ("st_liabilities", "stock", r"^(toplam)?kisavadeliyukumlulukler(toplami)?$"),
    ("lt_liabilities", "stock", r"^(toplam)?uzunvadeliyukumlulukler(toplami)?$"),
    ("net_debt", "stock", r"^net(finansal)?borc(nakit)?(pozisyonu)?(tl)?$"),
    # lines read only for the arithmetic checks of the income statement (never published)
    ("cost_of_sales", "flow", r"^satislarinmaliyeti(tl)?$|^satilanmalinmaliyeti$"),
    ("pretax_profit", "flow", r"^(surdurulenfaaliyetler)?vergioncesi(net)?(donem)?kar(i)?(veya)?(zarar(i)?)?$"),
    ("tax_total", "flow", r"^(surdurulenfaaliyetler)?vergi(gelir(i)?)?(gider(i)?)?$"),
    ("tax_current", "flow", r"^(donem|cari)(donem)?vergi(geliri)?(gideri)?$"),
    ("tax_deferred", "flow", r"^ertelenmisvergi(geliri)?(gideri)?$"),
]
KIND = {k: kind for k, kind, _ in ITEMS}
# lines of a block of liabilities that are certainly no borrowing (trade, other, tax, employee and lease payables,
# provisions, deferred income, derivatives). A borrowing line missing from a block is taken as zero only when EVERY
# other line of the block is one of these: an unknown or misread line ("Uzun Vadeli Bon;lanmalar", GESAN's audit
# report, 1 Dec 2026) may be the borrowing itself.
# The label is compared without its spaces (the OCR glues and splits words) and with the OCR's spellings of "ilişkili"
# ("liskili", "lliskili", "fliskili", "tliskili"); 2 Dec 2026: "Çalışanlara sağlanan faydalar kapsamında borçlar" and the
# related-party trade payables were not recognised in 23 and 5 balance sheets, so the rule never applied there.
_REL = r"(?:[a-z]{0,2}l?[il1]skili(?:olmayan)?taraf(?:lar)?(?:a|dan))?"
NOT_DEBT = re.compile(
    r"^" + _REL + r"(?:"
    r"t[il1]ca[rn][il1]borclar|d[il1]ger(?:kv|uv)?borclar"
    r"|cal[il1]sanlarasaglananfaydalar\w{0,2}(?:kapsam[il1]ndak?[il1]?borclar|[il1]l[il1]sk[il1]n(?:k[il1]sa|uzun)?(?:vadel[il1])?kars[il1]l[il1]klar|[il1]l[il1]sk[il1]nborclar)"
    r"|kapsam[il1]ndaborclar"
    r"|(?:d[il1]ger)?(?:k[il1]sa|uzun)vadel[il1]kars[il1]l[il1]klar|kars[il1]l[il1]klar"
    r"|ertelenm[il1]sgel[il1]rler|ertelenm[il1]sverg[il1](?:yukumlulugu|borcu)|donemkar[il1]verg[il1]yukumlulugu|car[il1](?:donem)?verg[il1](?:borcu|yukumlulugu)"
    r"|k[il1]ralama[il1]slemler[il1]nden(?:kaynaklanan)?(?:borclar|yukumlulukler)|turevaraclar|d[il1]ger(?:k[il1]sa|uzun)vadel[il1]yukumlulukler"
    r"|muster[il1]sozlesmeler[il1]ndendoganyukumlulukler|al[il1]nanavanslar|odenecekverg[il1]\w*"
    r"|devlettesv[il1]kveyard[il1]mlar[il1]|k[il1]demtazm[il1]nat[il1]kars[il1]l[il1]g[il1]"
    r")(?:uv|kv)?$")


def not_debt(label: str) -> bool:
    """A line of a liabilities block that is certainly no borrowing (see NOT_DEBT)."""
    return bool(NOT_DEBT.match(re.sub(r"[^a-z0-9]", "", label)))


BS_ITEMS = ("total_assets", "equity", "cash", "debt_short", "debt_short_ltpart", "debt_long")
IS_ITEMS = ("revenue", "gross_profit", "operating_profit", "net_profit")
MONTHS = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7, "agustos": 8, "eylul": 9, "ekim": 10,
          "kasim": 11, "aralik": 12}
# OCR prints the dots of a date as commas or colons now and then ("31,12.2021", "31.12:2024")
DATE_RE = re.compile(r"(?<!\d)([0-3]?\d)[./,:;\-]([01]?\d)[./,:;\-](20[0-3]\d)(?!\d)")
# a date of eight digits that lost one or both separators ("31.122023", "31122020"): day and month have two digits each
SQUEEZED_DATE = re.compile(r"([0-3]\d)[./,:;\-]?([01]\d)[./,:;\-]?(20[0-3]\d)")
FOREIGN_CCY = re.compile(r"dolar|\busd\b|\bl'?sd\b|\babd\b|\beuro\b|\bavro\b|\beur\b|(?<![a-z0-9])\$(?![a-z])|€")

_CANON = str.maketrans("luh", "iii")


def canon(s: str, inner_only: bool = False) -> str:
    """OCR-neutral form of folded text. In scanned Turkish print OCR reads ı, i, l and 1 for one another, ü as i or
    ui, "lı" as h and ö as 0 ("zararl", "brit kar", "arahk", "0zkaynaklar"). Here all of them fall together, so a
    label and its misread twin compare equal. ``inner_only`` turns a digit into a letter only between two letters
    (for header text, where "31aralik" must keep its day)."""
    if inner_only:
        s = re.sub(r"(?<=[a-z])0(?=[a-z])", "o", s)
        s = re.sub(r"(?<=[a-z])1(?=[a-z])", "i", s)
    else:
        s = re.sub(r"(?<=[a-z])0|0(?=[a-z])", "o", s)
        s = re.sub(r"(?<=[a-z])1|1(?=[a-z])", "i", s)
    return re.sub(r"i{2,}", "i", s.translate(_CANON))


CMONTHS = {canon(k): v for k, v in MONTHS.items()}
assert len(CMONTHS) == 12
_CM = "|".join(sorted(CMONTHS, key=len, reverse=True))
MONTH_RANGE = re.compile(rf"(?<![a-z])({_CM})\s?[.]?\s?[-–]\s?(?:\d{{1,2}}\s?)?({_CM})(?![a-z])")
MONTH_ONE = re.compile(rf"(?<![a-z])({_CM})(?![a-z])|(?<![\d.])([23]\d)[./]([01]?\d)\.?(?![\d.])")


def month_of(word: str) -> int | None:
    """Month number if the word is a month name, also with the day glued in front ("31aralik") or misread ("arahk")."""
    w = re.sub(r"^[0-3]?\d(?=[a-z])", "", word.strip("().,:;-/ "))
    if not re.fullmatch(r"[a-z01]{3,}", w):
        return None
    return CMONTHS.get(canon(w))
UNIT_RE = [(1e6, re.compile(r"milyon\s*tl|\bmn\s*tl|\(mn\)|milyon turk lirasi")),
           (1e3, re.compile(r"\bbin\s*tl|\(000\s*tl\)|\b000\s?tl\b|tl\s*\(?000\)?|bin turk lirasi")),
           (1.0, re.compile(r"\(tl\)|\btl\b"))]
FORECAST_WORDS = re.compile(r"tahmin|projeksiyon|\bbutce")


@dataclass
class Col:
    x: float
    period: str | None        # 'YYYY-MM' of the period end; None = the column could not be dated
    months: int               # length of the period if the header states it (12 = fiscal year), else 0
    kind: str                 # actual | forecast | undated | interim (the second, interim group of a statement)
    year: int = 0             # the year printed over an undated column, if it could be read


@dataclass
class Table:
    doc: str
    page: int
    y: float
    cols: list[Col]
    unit: float               # 1, 1e3, 1e6; 0 = not stated (liras assumed)
    foreign: bool
    forecast: bool
    carried: bool = False
    text_layer: bool = False
    signature: str = ""
    rows: dict = field(default_factory=dict)     # item -> list of (column index, value in liras, line, page)
    last_page: int = 0
    second_cells: set = field(default_factory=set)     # (item, column index) read by the second OCR pass only
    second_cols: set = field(default_factory=set)      # column indexes dated by the second OCR pass only
    equity_is_parent: bool = False                     # no total-equity line: "ana ortaklığa ait özkaynaklar" stands in
    seq: list = field(default_factory=list)            # (page, y, item or None, folded label) of every row with amounts, in order

    def value(self, item: str, period: str) -> float | None:
        for j, v, *_ in self.rows.get(item, []):
            if self.cols[j].period == period and self.cols[j].kind == "actual":
                return v
        return None

    def page_of(self, item: str, period: str) -> int:
        for j, v, _, pg in self.rows.get(item, []):
            if self.cols[j].period == period:
                return pg
        return self.page

    def periods(self, flow: bool) -> list[str]:
        # a fiscal year that does not end in December (KAYSE, a sugar producer: years to 30 April; 1 Dec 2026): three
        # or more columns of the table end in the same month of consecutive years. Interim columns come in pairs (this
        # year and the year before), so two are not enough.
        ends: dict[str, set[int]] = {}
        for c in self.cols:
            if c.kind == "actual" and c.period and c.months == 0 and not c.period.endswith("-12"):
                ends.setdefault(c.period[5:], set()).add(int(c.period[:4]))
        fiscal_month = {m for m, ys in ends.items()
                        if any({y, y + 1, y + 2} <= ys for y in ys)} if NON_DECEMBER_YEAR else set()
        out = []
        for c in self.cols:
            if c.kind != "actual" or c.period is None:
                continue
            if flow and not (c.months == 12 or (c.months == 0 and (c.period.endswith("-12") or c.period[5:] in fiscal_month))):
                continue
            out.append(c.period)
        return sorted(set(out))


def key_of(label: str) -> str:
    return re.sub(r"[^a-z]", "", label)


# ----------------------------------------------------------------------------- statement lines

def _expand(seq) -> set[str]:
    """Every label a pattern of ITEMS accepts (the patterns use only letters, groups, "?" and "|")."""
    outs = {""}
    for op, av in seq:
        name = str(op)
        if name == "LITERAL":
            parts = {chr(av)}
        elif name == "IN" and all(str(o) == "LITERAL" for o, _ in av):
            parts = {chr(v) for _, v in av}
        elif name == "AT":
            parts = {""}
        elif name == "SUBPATTERN":
            parts = _expand(av[3])
        elif name == "BRANCH":
            parts = set().union(*(_expand(b) for b in av[1]))
        elif name == "MAX_REPEAT" and (av[0], av[1]) == (0, 1):
            parts = {""} | _expand(av[2])
        else:
            raise ValueError(f"pattern element not supported: {name}")
        outs = {a + b for a in outs for b in parts}
    return outs


FUZZY_MIN = 10                      # shorter labels ("hasilat", "favok") must be read exactly
ACCEPT: dict[str, str] = {}         # OCR-neutral label -> item (the first item in ITEMS wins)
for _item, _kind, _pat in ITEMS:
    for _s in _expand(re._parser.parse(_pat)):
        ACCEPT.setdefault(canon(_s), _item)
NEAR: dict[str, set[str]] = {}      # an accepted label with one letter taken out -> the accepted labels
for _s in ACCEPT:
    if len(_s) >= FUZZY_MIN:
        for _j in range(len(_s)):
            NEAR.setdefault(_s[:_j] + _s[_j + 1:], set()).add(_s)


def dist1(a: str, b: str) -> bool:
    """True if a and b differ by one letter replaced, added or left out."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    k = 0
    while k < len(a) and a[k] == b[k]:
        k += 1
    return a[k + 1:] == b[k + 1:] if len(a) == len(b) else a[k:] == b[k + 1:]


def item_of(label: str) -> str | None:
    """The statement line a row label names. The label is compared in its OCR-neutral form; a long label may also
    differ by one letter ("nakit ve nakit penzerleri"), provided that it then fits one line only."""
    words = [re.sub(r"[01]", "", canon(w)) for w in re.findall(r"[a-z01]+", label) if re.search(r"[a-z]", w)]
    # the note column printed inside the label: "Uzun Vadeli Borçlanmalar Not.8", "Ticari Borçlar Not 10" (ATATP's
    # audit report, 1 Dec 2026)
    while len(words) > 1 and words[-1] in ("not", "dipnot", "notu", "notlar", "dipnotlar", "notno"):
        words = words[:-1]
    key = re.sub(r"i{2,}", "i", "".join(words))
    item = ACCEPT.get(key)
    if item is not None or len(key) < FUZZY_MIN:
        return item
    cands = set(NEAR.get(key, ()))
    for j in range(len(key)):
        d = key[:j] + key[j + 1:]
        if d in ACCEPT and len(d) >= FUZZY_MIN:
            cands.add(d)
        cands |= NEAR.get(d, set())
    items = {ACCEPT[s] for s in cands if dist1(key, s)}
    return items.pop() if len(items) == 1 else None


# ----------------------------------------------------------------------------- period headers

@dataclass
class Piece:
    raw: str                  # folded text
    x0: float
    x1: float

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2


_YEAR = re.compile(r"(20[0-3]\d)")
_WHOLE = re.compile(r"20[0-3]\d\s?(t|e|f|b|p|\(t\))|(t|e|f|b|p)\s?20[0-3]\d|20[0-3]\d\s?[/.-]?\s?[1-4]\.?\s?c(eyrek)?"
                    r"|[1-4]\.?\s?c(eyrek)?\s?[/.-]?\s?20[0-3]\d|20[0-3]\d[/.-][01]?\d(a|ay)?|\d{1,2}\s?a(y|ylik)?\s?20[0-3]\d")


def pieces(r: Row) -> list[Piece]:
    """The tokens of a row for reading a period header. A token in which OCR glued a month name, a year and a day
    together ("arahk202131", "30eylul2024") is cut at the year and after the day."""
    out: list[Piece] = []
    for t in r.toks:
        raw = fold(t.raw)
        core = raw.strip("()*:;")
        if DATE_RE.search(raw) or not re.search(r"[a-z]", core) or not _YEAR.search(core) or _WHOLE.fullmatch(core):
            out.append(Piece(raw, t.x0, t.x1))
            continue
        parts: list[str] = []
        for p in _YEAR.split(raw):
            m = re.fullmatch(r"([0-3]?\d)([a-z].*)", p)
            parts += [m.group(1), m.group(2)] if m else ([p] if p else [])
        n, pos, width = max(1, len(raw)), 0, t.x1 - t.x0
        for p in parts:
            out.append(Piece(p, t.x0 + width * pos / n, t.x0 + width * (pos + len(p)) / n))
            pos += len(p)
    return out


def period_cells(r: Row) -> list[tuple[float, str, int, int, int]]:
    """(x, kind, year, month, months) for the period expressions of a row.
    kind: date | year | month | forecast | quarter | unknown (a date whose month could not be read)."""
    out = []
    toks = pieces(r)
    for i, t in enumerate(toks):
        raw = t.raw.strip("()*:;")
        raw = re.sub(r"(20[0-3]\d)(?=[0-3]?\d[./,:;][01]?\d[./,:;]20[0-3]\d)", r"\1 ", raw)      # two dates glued by OCR
        m = SQUEEZED_DATE.fullmatch(raw)
        if m and 1 <= int(m.group(1)) <= 31 and 1 <= int(m.group(2)) <= 12:
            raw = f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
        dates = [(m.start(), int(m.group(1)), int(m.group(2)), int(m.group(3))) for m in DATE_RE.finditer(raw)]
        if dates:
            width = t.x1 - t.x0
            valid = all(1 <= d[2] <= 12 for d in dates)
            if valid and len(dates) == 2 and dates[0][1] == 1 and (dates[1][3], dates[1][2]) > (dates[0][3], dates[0][2]):
                months = (dates[1][3] - dates[0][3]) * 12 + dates[1][2] - dates[0][2] + 1      # "01.01.2022-31.12.2022"
                out.append((t.xc, "date", dates[1][3], dates[1][2], months))
            else:
                for pos, _, mo, yr in dates:        # "31.17.2024": a date whose month was misread still stands over a column
                    out.append((t.x0 + width * (pos + 5) / max(1, len(raw)), "date" if 1 <= mo <= 12 else "unknown", yr, mo, 0))
            continue
        if re.fullmatch(r"20[0-3]\d\s?(t|e|f|b|p|\(t\))", raw) or re.fullmatch(r"(t|e|f|b|p)\s?20[0-3]\d", raw):
            out.append((t.xc, "forecast", int(re.search(r"20[0-3]\d", raw).group(0)), 12, 0))        # 2024T: tahmin
            continue
        if re.fullmatch(r"20[0-3]\d\s?[/.-]?\s?[1-4]\.?\s?c(eyrek)?", raw) or re.fullmatch(r"[1-4]\.?\s?c(eyrek)?\s?[/.-]?\s?20[0-3]\d", raw):
            yr = re.search(r"20[0-3]\d", raw)
            q = re.search(r"([1-4])\.?\s?c", raw[:yr.start()] + " " + raw[yr.end():])
            out.append((t.xc, "quarter", int(yr.group(0)), 3 * int(q.group(1)) if q else 0, 3))        # 2024/4Ç
            continue
        m = re.fullmatch(r"(20[0-3]\d)[/.-]([01]?\d)(?:a|ay)?", raw)
        if m and 1 <= int(m.group(2)) <= 12:
            out.append((t.xc, "date", int(m.group(1)), int(m.group(2)), 0))
            continue
        m = re.fullmatch(r"(\d{1,2})\s?a(?:y|ylik)?\s?(20[0-3]\d)", raw)                             # 9A2020
        if m and 1 <= int(m.group(1)) <= 12:
            out.append((t.xc, "date", int(m.group(2)), int(m.group(1)), int(m.group(1))))
            continue
        if re.fullmatch(r"20[0-3]\d", raw):
            year = int(raw)
            prev = toks[i - 1].raw.strip("().,") if i > 0 else ""
            prev2 = toks[i - 2].raw.strip("().,") if i > 1 else ""
            nxt = toks[i + 1].raw if i + 1 < len(toks) else ""
            mprev = month_of(prev)
            if mprev:                                                                              # "31 Aralık 2020" on one line
                out.append((t.xc, "date", year, mprev, 0))
            elif (re.fullmatch(r"[a-z]{2,8}", prev) and re.fullmatch(r"[0-3]?\d", prev2) and 1 <= int(prev2) <= 31) \
                    or re.fullmatch(r"[0-3]?\d[a-z]{2,8}", prev):
                out.append((t.xc, "unknown", year, 0, 0))                                          # "30 el 2023": a date, month unreadable
            elif re.fullmatch(r"[1-4]\.?\s?c(eyrek)?\W*", prev):
                out.append((t.xc, "quarter", year, 3 * int(prev[0]), 3))                           # "3.Ç. 2020"
            elif re.fullmatch(r"[/(]?\s?\d{1,2}\.?\s?(c|ceyrek|a|ay|aylik)\W*", nxt) and (t.x1 + 14 > toks[i + 1].x0) \
                    and not (i + 2 < len(toks) and re.fullmatch(r"20[0-3]\d", toks[i + 2].raw.strip("()*:;"))):
                n = int(re.search(r"\d{1,2}", nxt).group(0))
                is_q = bool(re.search(r"\d\.?\s?c", nxt))
                out.append((t.xc, "quarter", year, (3 * n if n <= 4 else 0) if is_q else (n if n <= 12 else 0), 3))
            elif nxt in ("t", "(t)") and (t.x1 + 10 > toks[i + 1].x0):
                out.append((t.xc, "forecast", year, 12, 0))                                        # "2024 T"
            else:
                out.append((t.xc, "year", year, 0, 0))
            continue
        mo = month_of(raw)
        if mo:
            nxt = toks[i + 1].raw.strip("().,") if i + 1 < len(toks) else ""
            if not re.fullmatch(r"20[0-3]\d", nxt):
                out.append((t.xc, "month", 0, mo, 0))
            continue
        m = re.fullmatch(r"([0-3]?\d)[./]([01]?\d)\.?", raw)                                        # "31.12" without a year
        if m and 1 <= int(m.group(2)) <= 12 and 28 <= int(m.group(1)) <= 31:
            out.append((t.xc, "month", 0, int(m.group(2)), 0))
    return out


def month_labels(r: Row) -> list[tuple[float, int, int]]:
    """(x, month of the period end, months of the period or 0) of the month captions of a row. A caption may be glued
    ("31aralik") or split over tokens ("01 ocak-31 mart"); its x is the middle of the tokens it covers."""
    text, spans, pos = "", [], 0
    for t in r.toks:
        raw = canon(fold(t.raw), inner_only=True)
        spans.append((pos, pos + len(raw), t))
        text += raw + " "
        pos += len(raw) + 1

    def x_of(a: int, b: int) -> float:
        cover = [t for s0, s1, t in spans if s0 < b and s1 > a]
        return sum(t.xc for t in cover) / len(cover) if cover else 0.0

    out, taken = [], []
    for m in MONTH_RANGE.finditer(text):
        m1, m2 = CMONTHS[m.group(1)], CMONTHS[m.group(2)]
        out.append((x_of(m.start(), m.end()), m2, (m2 - m1) % 12 + 1))
        taken.append((m.start(), m.end()))
    for m in MONTH_ONE.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        after = text[m.end():m.end() + 6]
        if re.match(r"\s?20[0-3]\d", after) or re.match(r"[./]20[0-3]\d", after):
            continue                                 # a full date, handled with the years
        if m.group(1):
            out.append((x_of(m.start(), m.end()), CMONTHS[m.group(1)], 0))
        elif 1 <= int(m.group(3)) <= 12 and 28 <= int(m.group(2)) <= 31:
            out.append((x_of(m.start(), m.end()), int(m.group(3)), 0))
    return sorted(out)


def spread(labels: list[tuple[float, int, int]], years: list[int]) -> list[tuple[int, int] | None]:
    """Which month caption stands over which year column (columns from left to right).

    One caption, or the same caption repeated, stands over every column; as many captions as columns stand one over
    each. Otherwise the statement is printed in groups: "31 Aralık: 2018 2019 2020 | 31 Mart: 2020 2021". The years
    run in one direction inside a group and jump back where the next group starts, so the breaks in the year sequence
    are the group borders. A balance sheet has no repeated year ("31 Aralık: 2018 2019 2020 | 31 Mart: 2021"): then
    each interim caption stands over one column at the end the years run to. Anything else is left undated."""
    n, k = len(years), len(labels)
    caps = [(m, mo) for _, m, mo in labels]
    falling = years[0] > years[-1]
    breaks = [j + 1 for j in range(n - 1) if (years[j + 1] >= years[j] if falling else years[j + 1] <= years[j])]
    if len(set(caps)) == 1:
        if k == 1 and breaks:
            # one caption, but the years start again ("31 Aralık: 2018 2019 2020 | 2020 2021"): the caption of the
            # second group was not read (it is an interim group: a year is never printed twice among annual
            # columns). Only the first group takes the caption; the rest is marked as the interim group.
            return [caps[0]] * breaks[0] + ["interim"] * (n - breaks[0])
        return [caps[0]] * n
    if k == n:
        return list(caps)
    if len(breaks) == k - 1:
        bounds = [0] + breaks + [n]
    elif not breaks and n >= k:
        bounds = ([0] + list(range(1, k)) + [n]) if falling else ([0] + [n - (k - 1) + j for j in range(k - 1)] + [n])
    else:
        return [None] * n
    out: list[tuple[int, int] | None] = []
    for g in range(k):
        out += [caps[g]] * (bounds[g + 1] - bounds[g])
    return out


def header_at(rows: list[Row], i: int) -> list[Col] | None:
    """Period columns if row i is a period header (looking at the rows next to it for the other half of a
    two-row header), else None."""
    r = rows[i]
    cells = [c for c in period_cells(r) if c[1] != "month"]
    if len(cells) < 2:
        return None
    ps = pieces(r)
    words = [p for p in ps if re.search(r"[a-z]{4,}", p.raw) and month_of(p.raw) is None and not DATE_RE.search(p.raw)]
    # the day and the month of "31 Aralık 2021" belong to the date: they are not counted as other content of the row
    part_of_date = sum(1 for k, p in enumerate(ps) if month_of(p.raw) is not None
                       or (re.fullmatch(r"[0-3]?\d", p.raw.strip(".,")) and k + 1 < len(ps) and re.match(r"[a-z]", ps[k + 1].raw)))
    if len(words) > 4 or len(cells) < 0.5 * (len(ps) - len(words) - part_of_date):
        return None
    raws = [p.raw for p in ps]
    if ("ve" in raws and any(x.endswith(",") for x in raws)) or re.search(r"[a-z]{5,}\.$", raws[-1]):
        return None                                  # a sentence that lists dates is not a table header
    labels: list[tuple[float, int, int]] = []
    for k in (i - 1, i - 2, i + 1):                  # the caption row is usually right above the years
        if 0 <= k < len(rows) and abs(rows[k].y - r.y) <= 30 and not labels:
            labels = month_labels(rows[k])
    # Bare years printed to the right of full dates and repeating their years ("31.12.2019 31.12.2020 30.09.2021 |
    # 2019 2020 2021", "... 2021/09 | 2018-2021") are the labels of change or growth columns, not periods.
    other, seen, dated_before = set(), set(), False
    for c in sorted(cells):
        if c[1] == "year" and dated_before and c[2] in seen:
            other.add(c[0])
        elif c[1] in ("date", "quarter"):
            dated_before = True
        if c[0] not in other:
            seen.add(c[2])
    cells = [c for c in cells if c[0] not in other]
    years = [c[2] for c in cells if c[1] == "year"]
    year_cells = [c for c in sorted(cells) if c[1] == "year"]
    caption = dict(zip([c[0] for c in year_cells], spread(labels, [c[2] for c in year_cells]))) if labels and year_cells else {}
    out = []
    for x, kind, year, month, months in sorted(cells):
        if kind == "forecast":
            out.append(Col(x, f"{year}-12", 0, "forecast"))
        elif kind == "unknown":
            out.append(Col(x, None, 0, "undated", year))
        elif kind == "quarter":
            # "3.Ç. 2020" stands for the quarter end (30.09.2020); as a flow it is never a fiscal year (months = 3)
            out.append(Col(x, f"{year}-{month:02d}", 3, "actual") if 1 <= month <= 12 else Col(x, None, 3, "undated", year))
        elif kind == "date":
            out.append(Col(x, f"{year}-{month:02d}", months, "actual"))
        else:                       # a bare year
            if labels:
                cap = caption.get(x)
                if cap == "interim":
                    out.append(Col(x, None, 0, "interim", year))
                else:
                    out.append(Col(x, f"{year}-{cap[0]:02d}", cap[1], "actual") if cap else Col(x, None, 0, "undated", year))
            elif years.count(year) > 1:
                out.append(Col(x, None, 0, "undated", year))    # "2020 2021 2021": one of the two is an interim column
            else:
                out.append(Col(x, f"{year}-12", 12, "actual"))
    # A date the OCR could not read ("610z'2ite" is "31.12.2019" read upside down) still stands over a column. Without
    # it the header has one column too few, and a row that has lost a different cell would be laid over the wrong
    # periods. The damaged token keeps its column, undated.
    for p in ps:
        if not any(p.x0 - 1 <= c[0] <= p.x1 + 1 for c in cells) and damaged_date(p.raw.strip("()*:;")):
            out.append(Col(p.xc, None, 0, "undated"))
    return sorted(out, key=lambda c: c.x)


def damaged_date(raw: str) -> bool:
    """A token of a header row that is no word, no period and no amount, but is built like a date."""
    if not 6 <= len(raw) <= 12 or GROUPED_ANY.fullmatch(raw) or not re.fullmatch(r"[0-9a-z'’.:,;/\-]+", raw):
        return False
    if len(re.findall(r"20[0-3]\d", raw)) >= 2:
        return False                                 # "2020-2023/09": the label of a growth column, not a date
    return sum(ch.isdigit() for ch in raw) >= 4 and sum(ch.isalpha() for ch in raw) <= 4


GROUPED_ANY = re.compile(r"\(?-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?\)?")


def header_context(rows: list[Row], i: int) -> tuple[float, bool, bool]:
    """(unit, foreign currency?, forecast?) from the header row and the three short lines above it."""
    unit, foreign, forecast = 0.0, False, False
    for k in range(max(0, i - 3), i + 1):
        txt = fold(rows[k].raw)
        if k != i and (len(rows[k].toks) > 12 or len(txt) > 120):
            continue                                 # a sentence of running text is not a table title
        if FOREIGN_CCY.search(txt):
            foreign = True
        if FORECAST_WORDS.search(txt) and (k == i or len(rows[k].toks) <= 10):
            forecast = True
        for u, pat in UNIT_RE:
            if pat.search(txt):
                unit = u
                break
    # some reports print the unit under each column, in the row right below the header ("mn TL  mn TL  mn TL")
    if i + 1 < len(rows):
        below = fold(rows[i + 1].raw).strip()
        if re.fullmatch(r"(?:\(?\s*(?:mn|milyon|bin|000)?\s*tl\s*\)?[.\s]*)+", below):
            unit = next((u for u, pat in UNIT_RE if pat.search(below)), unit)
    return unit, foreign, forecast


def page_signature(page: dict) -> str:
    """Two copies of the same page (a report published twice) give the same signature."""
    words = sorted(re.sub(r"[^0-9a-z]", "", fold(str(w[4]))) for w in (page.get(page["main"]) or []))
    return hashlib.md5(" ".join(w for w in words if len(w) >= 4).encode()).hexdigest()


EQUITY_PART = re.compile(r"ge.mis\s*y.l|yedek|sermaye|kapsaml|degerleme|primler")      # lines of the equity block, OCR-tolerant


def in_equity_block(rows: list[Row], i: int) -> bool:
    """True if row i (a "net dönem kârı" line) stands in the equity block of a balance sheet: equity components
    (capital, reserves, retained earnings) in the lines above it and the equity total or the balance-sheet total in
    the lines below. That line is the parent's share of the profit; with minority interests it differs from the
    profit for the period of the income statement."""
    above = any(EQUITY_PART.search(fold(rows[k].label)) for k in range(max(0, i - 6), i))
    below = any(item_of(rows[k].label) in ("equity", "equity_parent", "total_liabilities_equity") for k in range(i + 1, min(len(rows), i + 5)))
    return above and below


MIXED_GROUPS = re.compile(r"\(?-?\d{1,3}(?:[.,]\d{3}){2,}\)?")
DASHES = {"-", "–", "—", "--", "-.", "(-)"}


def repair_rows(rows: list[Row]) -> list[Row]:
    """An amount of three or more groups whose separators the OCR mixed ("2.391,206.823") is not a number in Turkish
    notation and would simply vanish from its row, and with it the newest column of a statement. Read as what it is
    (groups of thousands), it stays in the row."""
    from dataset_v4.tables import make_row, make_tok
    out = []
    for r in rows:
        hit = False
        for t in r.toks:
            raw = t.raw.strip().rstrip(".,;:")
            if t.value is None and "," in raw and "." in raw and MIXED_GROUPS.fullmatch(raw):
                t.value = float(re.sub(r"[^0-9]", "", raw)) * (-1 if raw.startswith(("(", "-")) else 1)
                hit = True
        # A bracketed amount whose thousands separators the OCR read as spaces ("(22 261 045)", "(92.415 776)") falls
        # apart into pieces that are no numbers. The pieces between "(" and ")" are put back together, and only when
        # every piece after the first is a group of three digits.
        toks, k, merged = r.toks, 0, []
        while k < len(toks):
            t = toks[k]
            if re.fullmatch(r"\(\d{1,3}(?:\.\d{3})*", t.raw.strip()):
                j, parts = k + 1, [t.raw.strip()]
                while j < len(toks) and re.fullmatch(r"\d{3}(?:\.\d{3})*\)?", toks[j].raw.strip()):
                    parts.append(toks[j].raw.strip())
                    j += 1
                    if parts[-1].endswith(")"):
                        break
                if j - k >= 2 and parts[-1].endswith(")"):
                    merged.append(make_tok(t.x0, toks[j - 1].x1, ".".join(parts), t.conf))
                    k, hit = j, True
                    continue
            merged.append(t)
            k += 1
        out.append(make_row(r.y, merged) if hit else r)
    return out


ROW_UNIT = [(1e6, re.compile(r"\b(mn|milyon)\s*tl\b")), (1e3, re.compile(r"\b(000|bin)\s*tl\b"))]
GROUPED = re.compile(r"\(?-?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?\)?")      # 1.234.567 or 1.234.567,89
BARE = re.compile(r"\(?-?\d{5,}\)?")                                        # 1234567: no thousands separator
LABELLED: dict[tuple[str, int], int] = {}      # (file, page) -> rows that name a statement line and carry numbers


def page_tables(doc: str, page: dict, carried: Table | None, source: str | None = None) -> tuple[list[Table], Table | None]:
    rows = repair_rows(page_rows(page, source))
    sig = page_signature(page)
    tables: list[Table] = []
    cur: Table | None = None
    carry_ended = False
    calibrated = False
    labelled = 0
    page_grouped = sum(1 for r in rows for t in r.nums if GROUPED.fullmatch(t.raw.strip("()-")))
    # the unit an audited statement states for the whole page in its heading: "(Tutarlar aksi belirtilmedikçe bin Türk
    # Lirası (TL) olarak ifade edilmiştir)" (RGYAS, VEYAS, ENTRA, 1 Dec 2026). It applies to a table that states no unit
    # of its own or only the currency ("TL"); a table that states "bin TL" or "milyon TL" itself keeps its own.
    head = " ".join(fold(r.raw) for r in rows[:14])
    page_unit = 0.0
    m_u = re.search(r"tutarlar\s*aksi\s*belirtilmedik[cç]e(.{0,220})", head)
    if m_u:
        if re.search(r"\bbin\s*(?:turk\s*lira|tl\b)", m_u.group(1)):
            page_unit = 1e3
        elif re.search(r"\bmilyon\s*(?:turk\s*lira|tl\b)", m_u.group(1)):
            page_unit = 1e6
    if carried is not None:
        cu = page_unit if (page_unit and carried.unit in (0.0, 1.0)) else carried.unit
        cur = Table(doc, page["n"], -1.0, [Col(c.x, c.period, c.months, c.kind, c.year) for c in carried.cols], cu, carried.foreign,
                    carried.forecast, carried=True, text_layer=page["main"] == "text" and source is None, signature=sig)
        tables.append(cur)
    for i, r in enumerate(rows):
        cols = header_at(rows, i)
        if cols is not None:
            unit, foreign, forecast = header_context(rows, i)
            if page_unit and unit in (0.0, 1.0):
                unit = page_unit
            cur = Table(doc, page["n"], r.y, cols, unit, foreign, forecast or any(c.kind == "forecast" for c in cols),
                        text_layer=page["main"] == "text" and source is None, signature=sig)
            tables.append(cur)
            continue
        if cur is not None and cur.carried and sum(1 for t in r.toks if not t.is_num) >= 8 and not r.toks[-1].is_num:
            cur, carry_ended = None, True            # running text: the table that came over from the last page has ended
            continue
        if not r.nums:
            continue
        plain = [t for t in r.nums if not t.pct]
        if cur is not None and cur.carried and not calibrated and r.label and len(plain) == len(cur.cols) >= 2:
            for c, t in zip(cur.cols, plain):        # any full row shows where the columns stand on this page
                c.x = t.xc
            calibrated = True
        item = item_of(r.label)
        if item is None:
            # a long label printed on two lines ("Uzun vadeli borçlanmaların kısa vadeli" / "kısımları"): the amounts
            # stand on one of the lines, the rest of the label on the line right above or below, which has no amounts
            prev, nxt = (rows[i - 1] if i > 0 else None), (rows[i + 1] if i + 1 < len(rows) else None)
            up = prev.label if (prev is not None and not prev.nums and prev.label and 0 < r.y - prev.y <= 16) else ""
            down = nxt.label if (nxt is not None and not nxt.nums and nxt.label and 0 < nxt.y - r.y <= 16) else ""
            joins = [f"{up} {r.label}" if up and r.label else "", f"{r.label} {down}" if down and r.label else "",
                     f"{up} {r.label} {down}" if up and down else ""]
            if not r.label and up and r.y - prev.y <= 9:
                joins.append(up)                     # the label stands a few points above its amounts (two OCR lines for one row)
            item = next((it for j in joins if j and (it := item_of(j)) is not None), None)
        if cur is not None:
            lab = re.sub(r"\s+", " ", re.sub(r"[^a-z ]", " ", fold(r.label))).strip()
            lab = re.sub(r"(?:\s(?:dip)?not(?:u|lar)?)+$", "", lab)          # the note column inside the label
            cur.seq.append((page["n"], r.y, item, lab))
        if item is None:
            continue
        if item == "net_profit" and i > 0:
            # "Sürdürülen faaliyetler vergi öncesi" / "dönem karı" on two lines is the profit before tax (ARTMS, 1 Dec
            # 2026: 61,311,026 read as the net profit, which the same page prints as "Dönem net karı 72.995.399")
            pv = rows[i - 1]
            if not pv.nums and pv.label and 0 < r.y - pv.y <= 16 and re.search(r"vergi\s*oncesi\s*$", fold(pv.label)):
                continue
        if item == "net_profit" and in_equity_block(rows, i):
            item = "net_profit_bs"                   # the parent's share printed in the equity block, not the profit for the period
        labelled += 1
        if cur is None:
            continue
        raw = fold(r.raw)
        row_unit = next((u for u, pat in ROW_UNIT if pat.search(raw)), None)      # a unit column inside the table ("000 TL")
        nums = [t for t in r.nums if not t.pct]
        if row_unit is not None and nums and nums[0].value == 0 and re.fullmatch(r"0{3}", nums[0].raw.strip()):
            nums = nums[1:]                          # the "000" of "000 TL" is not an amount
        if len(nums) == len(cur.cols) + 1 and abs(nums[0].value) < 100 and (
                float(nums[0].value).is_integer() or re.fullmatch(r"\d{1,2}(?:\s?[,\-–]\s?\d{1,2})+\)?", nums[0].raw.strip())):
            # footnote reference printed before the amounts; also two notes, "11,12" (DURKN, OFSYM: read as 11.12, the
            # cash-flow depreciation line was dropped as one amount too many, 1 Dec 2026)
            nums = nums[1:]
        elif (len(nums) >= 2 and re.fullmatch(r"\d{1,2}(?:\s?[,\-–]\s?\d{1,2})+\)?", nums[0].raw.strip())
              and min(abs(t.value) for t in nums[1:]) >= 1000):
            # the same two-note reference in a row with an empty cell (SELVA: "14,15 2.109.376 2.013.658" under three
            # period columns): beside amounts in the thousands it is no amount
            nums = nums[1:]
        positioned = not (cur.carried and not calibrated)
        xs0 = [c.x for c in cur.cols]
        gap0 = min((b - a for a, b in zip(xs0, xs0[1:])), default=60.0)
        if (positioned and nums and abs(nums[0].value) < 100 and nums[0].xc < xs0[0] - 0.5 * gap0
                and (float(nums[0].value).is_integer() and not re.search(r"[.,]", nums[0].raw)
                     or re.fullmatch(r"\d{1,2}(?:\.\d{1,2}){1,2}\.?|\d{1,2}\.", nums[0].raw.strip()))):
            # a note number ("Dipnot" column) left of the first period column, also when a cell of the row is "-"
            # (audit report of ADGYO: "Kısa vadeli borçlanmalar 13 - 122.405.670" read 13 as the amount of 2021); also a
            # note with its sub-number, "19.1." (HUNER, 1 Dec 2026: "Hasılat 19.1. 112.147.202 89.590.611 ... -" moved
            # every amount one column to the right, the nine months of 2021 into 2020)
            nums = nums[1:]
        # "-" under a period column is a nil amount in a financial statement: it is read as 0, so that a borrowing
        # line printed as "-" counts as no borrowing instead of a line that could not be read (30 Nov 2026)
        dashes = [t for t in r.toks if t.raw.strip() in DASHES] if positioned else []
        if not nums and dashes:
            zero = [(j, t) for t in dashes if (j := min(range(len(xs0)), key=lambda j: abs(xs0[j] - t.xc))) is not None
                    and abs(xs0[j] - t.xc) <= max(20.0, 0.6 * gap0)]
            for j, t in {j: t for j, t in zero}.items():
                cur.rows.setdefault(item, []).append((j, 0.0, r.raw[:200], row_unit, page["n"], "z"))
            continue
        if len(nums) > len(cur.cols) and not (cur.carried and not calibrated):
            # columns without a period to the right of the dated ones ("son 4 çeyrek", "değişim"): their amounts are left out
            xs = [c.x for c in cur.cols]
            edge = xs[-1] + max(20.0, 0.6 * min((b - a for a, b in zip(xs, xs[1:])), default=60.0))
            inside = [t for t in nums if not (t.xc > edge and t.x1 > edge)]
            if len(inside) == len(cur.cols):
                nums = inside
        if not nums or len(nums) > len(cur.cols):
            continue
        if all(float(t.value).is_integer() and 2000 <= t.value <= 2040 for t in nums):
            continue                                 # years under a label (a chart axis, a sub-header), not amounts
        if cur.carried and len(nums) != len(cur.cols) and not calibrated:
            continue                                 # a carried header has no column positions on this page yet
        if len(nums) == len(cur.cols):
            mapping = list(enumerate(nums))
            if cur.carried and not calibrated:       # the first full row shows where the columns stand on this page
                for c, t in zip(cur.cols, nums):
                    c.x = t.xc
                calibrated = True
        else:
            xs = [c.x for c in cur.cols]
            gap = min((b - a for a, b in zip(xs, xs[1:])), default=60.0)
            mapping, used, ok = [], set(), True
            for t in nums:
                j = min((j for j in range(len(xs)) if j not in used), key=lambda j: min(abs(xs[j] - t.xc), abs(xs[j] - t.x1)), default=None)
                if j is None or min(abs(xs[j] - t.xc), abs(xs[j] - t.x1)) > max(20.0, 0.6 * gap):
                    ok = False
                    break
                used.add(j)
                mapping.append((j, t))
            if not ok:
                continue
        mapped = {j for j, _ in mapping}
        for t in dashes:
            j = min(range(len(xs0)), key=lambda j: abs(xs0[j] - t.xc))
            if j not in mapped and abs(xs0[j] - t.xc) <= max(20.0, 0.6 * gap0) and all(abs(t.xc - n.xc) > 15 for n in nums):
                cur.rows.setdefault(item, []).append((j, 0.0, r.raw[:200], row_unit, page["n"], "z"))
                mapped.add(j)
        for j, t in mapping:
            raw_num = t.raw.strip("()-")
            v = float(t.value)
            if "," in raw_num and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw_num):      # "1.000.336,259", "21,469.709": OCR slip for a thousands dot
                v = float(re.sub(r"[.,]", "", raw_num)) * (-1 if t.value < 0 else 1)
            shape = "g" if GROUPED.fullmatch(raw_num) else ("b" if BARE.fullmatch(raw_num) else "")
            cur.rows.setdefault(item, []).append((j, v, r.raw[:200], row_unit, page["n"], shape))
    if source is None:
        LABELLED[(doc, page["n"])] = labelled
    for t in tables:
        # A long number without thousands separators on a page that prints them is a damaged reading (a cell read
        # upside down by the OCR comes out as "808267691"): the cell is left empty, never used.
        if page_grouped >= 3:
            t.rows = {k: kept for k, lst in t.rows.items() if (kept := [x for x in lst if x[5] != "b"])}
        # unit: a row-level unit wins; a table said to be in millions whose numbers have seven digits is in liras
        vals = [abs(x[1]) for lst in t.rows.values() for x in lst if x[1]]
        unit = t.unit
        ru = {x[3] for lst in t.rows.values() for x in lst if x[3]}
        if len(ru) == 1:
            unit = ru.pop()
        if vals:
            med = sorted(vals)[len(vals) // 2]
            if (unit == 1e6 and med >= 1e6) or (unit == 1e3 and med >= 1e9):
                unit = 1.0
        t.unit = unit
        t.rows = {k: [(j, v * (unit or 1.0), q, pg) for j, v, q, _, pg, _ in lst] for k, lst in t.rows.items()}
        t.last_page = t.page
        fill_sequence(t.cols)
    last = next((t for t in reversed(tables) if t.y >= 0), None)
    if last is None and tables and not carry_ended:
        last = tables[-1]                            # a page of table rows only: the header goes on to the next page
    return [t for t in tables if t.rows], last


def fill_sequence(cols: list[Col]) -> None:
    """A single undated column between two dated neighbours two years (or periods) apart is the year in between
    ("2021 | ? | 2019" with an unreadable middle date)."""
    for k in range(1, len(cols) - 1):
        a, b, c = cols[k - 1], cols[k], cols[k + 1]
        if b.period is None and b.kind == "undated" and b.months == 0 and a.period and c.period and a.kind == c.kind == "actual" \
                and a.period[5:] == c.period[5:] and abs(int(a.period[:4]) - int(c.period[:4])) == 2:
            cols[k] = Col(b.x, f"{(int(a.period[:4]) + int(c.period[:4])) // 2}-{a.period[5:]}", min(a.months, c.months), "actual")


def group_tables(tables: list[Table]) -> list[Table]:
    """Statements are printed in pieces: assets under one header and liabilities under the same header repeated, or a
    statement that runs on to the next page. Consecutive tables of one file with the same period columns, on the same
    or the next page, are one statement, unless they repeat an item with another value (then they belong to
    different companies or segments)."""
    out: list[Table] = []
    for t in tables:
        g = out[-1] if out else None
        key = [(c.period, c.kind) for c in t.cols]
        if (g is not None and g.doc == t.doc and 0 <= t.page - g.last_page <= 1 and [(c.period, c.kind) for c in g.cols] == key
                and g.foreign == t.foreign and g.forecast == t.forecast and not (g.unit and t.unit and g.unit != t.unit)):
            clash = False
            for item, lst in t.rows.items():
                for j, v, *_ in lst:
                    old = [w for jj, w, *_ in g.rows.get(item, []) if jj == j]
                    if old and not same(old[0], v):
                        clash = True
            if not clash:
                for item, lst in t.rows.items():
                    have = {jj for jj, *_ in g.rows.get(item, [])}
                    g.rows.setdefault(item, []).extend(x for x in lst if x[0] not in have)
                g.unit = g.unit or t.unit
                g.last_page = t.page
                g.text_layer = g.text_layer and t.text_layer
                g.second_cells |= t.second_cells
                g.second_cols |= t.second_cols
                g.seq += t.seq
                continue
        out.append(t)
    return out


def merge_second(first: list[Table], second: list[Table]) -> list[Table]:
    """The second OCR reading of a page fills a cell that the first reading has no number for, in a table that the
    first reading found (same header row, same periods). It never replaces a number of the first reading (where the
    two readings differ, the value is withheld later, see ``confirm``) and it never adds a table of its own: a table
    that only the second reading sees would change WHICH table is chosen as the statement, and the independent review
    of 29 November found that this removed correct values (BALSU, AKHAN)."""
    out = list(first)
    for t1 in first:
        # a header date that the first reading could not read ("301,09.2024") and the second could: the column takes
        # the second reading's date, provided the two readings are the same header row with the same number of
        # columns and agree on every column the first reading could date
        if not any(c.kind == "undated" for c in t1.cols):
            continue
        for t2 in second:
            if abs(t1.y - t2.y) <= 15 and len(t1.cols) == len(t2.cols) and all(
                    a.kind == "undated" or (a.period, a.kind) == (b.period, b.kind) for a, b in zip(t1.cols, t2.cols)):
                for j, (a, b) in enumerate(zip(t1.cols, t2.cols)):
                    if a.kind == "undated" and b.kind == "actual" and b.period:
                        t1.cols[j] = Col(a.x, b.period, b.months, b.kind, a.year)
                        t1.second_cols.add(j)
                break
    for t2 in second:
        key = [(c.period, c.kind) for c in t2.cols]
        same_place = [t for t in first if [(c.period, c.kind) for c in t.cols] == key and t.foreign == t2.foreign and t.forecast == t2.forecast
                      and abs(t.y - t2.y) <= 15]                   # the same header row (both readings are in page points)
        t1 = min(same_place, key=lambda t: abs(t.y - t2.y), default=None)
        if t1 is None:
            continue
        for item, lst in t2.rows.items():
            have = {j for j, *_ in t1.rows.get(item, [])}
            for cell in lst:
                if cell[0] not in have:
                    t1.rows.setdefault(item, []).append(cell)
                    t1.second_cells.add((item, cell[0]))
    return out


NON_DECEMBER_YEAR = True     # set per IPO in one_ipo (see there)
SOURCE = "ftr"          # document kind read: "ftr" price reports (default) or "bdr" audited statements of the prospectus
PAGE_KIND: dict[tuple[str, str, int], str] = {}
SECOND: dict[tuple[str, str, int], list[Table]] = {}
STATEMENT_PAGES: set[tuple[str, str, int]] = set()      # scanned pages with statement lines: read a second time


# The notes of an audited report print the summary statements of associates, joint ventures and subsidiaries with the
# same line names ("Net satışlar", "Toplam varlıklar") as the company's own statements (1 Dec 2026: ISSEN read the
# revenue of its joint venture Isbir Mewar, PNLSN the balance sheet of the cooperative it holds 25 % of, INTET a
# subsidiary's revenue). Every note page states it in its heading: "... finansal tablolara ilişkin (açıklayıcı)
# dipnotlar"; the statements themselves do not ("İlişikteki dipnotlar ... ayrılmaz parçasıdır" is a footer).
# (2 Dec 2026: "iliskin" as the OCR prints it too, "Tablolara llijkin Dipnotlar": GESAN's consolidation note, whose
# segment column was read as the balance sheet)
NOTE_PAGE = re.compile(r"tablolar\w*\s*(?:iliskin|ait|[a-z1]{0,2}l[a-z1]{2,6}n)\s*(?:aciklayici\s*)?dipnot")


def clean_block(t: Table, head: str) -> bool:
    """The block of liabilities of ``head`` (st_liabilities / lt_liabilities) in the table's row order holds no line
    but certain non-borrowings (NOT_DEBT). The block runs from its subtotal to the next subtotal (subtotal printed on
    top) or from the previous subtotal to it ("Toplam kısa vadeli yükümlülükler" printed at the bottom). False when the
    block cannot be found."""
    seq = t.seq
    bounds = [k for k, (_, _, it, _) in enumerate(seq) if it in ("st_liabilities", "lt_liabilities", "equity", "equity_parent",
                                                                  "total_liabilities_equity")]
    pos = [k for k in bounds if seq[k][2] == head]
    if len(pos) != 1:
        return False
    k = pos[0]
    at_bottom = seq[k][3].startswith("toplam") or seq[k][3].endswith("toplami")
    if at_bottom:
        prev = [b for b in bounds if b < k]
        lines = seq[(prev[-1] + 1 if prev else 0):k]
        if not prev:                      # the first block: its start is the head of the liabilities side, unknown here
            return False
    else:
        nxt = [b for b in bounds if b > k]
        if not nxt:
            return False
        lines = seq[k + 1:nxt[0]]
    return bool(lines) and all(it is None and not_debt(lab) for _, _, it, lab in lines)


def note_page(p: dict) -> bool:
    return bool(NOTE_PAGE.search(re.sub(r"\s+", " ", fold(page_text(p)))[:700]))


def ipo_tables(code: str) -> list[Table]:
    import copy
    out: list[Table] = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != SOURCE:
            continue
        for f, d in docs.file_docs(code, disc):
            carried = carried2 = None
            for p in d["pages"]:
                PAGE_KIND[(code, f["file"], p["n"])] = p["main"]
                if SOURCE == "bdr" and note_page(p):
                    carried = carried2 = None
                    continue
                tabs, carried = page_tables(f["file"], p, carried)
                if p["main"] == "ocr" and LABELLED.get((f["file"], p["n"]), 0) >= 2:
                    STATEMENT_PAGES.add((code, f["file"], p["n"]))
                if "ocr2" in p:
                    tabs2, carried2 = page_tables(f["file"], p, carried2, "ocr2")
                    SECOND[(code, f["file"], p["n"])] = tabs2
                    tabs = merge_second(tabs, copy.deepcopy(tabs2))
                else:
                    carried2 = carried
                out += tabs
    return group_tables(out)


# ----------------------------------------------------------------------------- IPO discount

_PCT = r"(?:%\s?(\d{1,2}(?:[.,]\d{1,2})?)|(\d{1,2}(?:[.,]\d{1,2})?)\s?%)"
# "halka" as the OCR reads it now and then: "halkn", "balka." (1 Dec 2026: KTSKR, AVPGY); "arz iskontosu" glued and
# misread as "arrlskontosu" (SOKE p59: "halka arrlskontosu [] 20%", with value per share 9,38 and price 7,50 on the page);
# only glued: "halka arz lskontosu (%) 20%" is a table row whose "(%)" the OCR reads as "5%" or "02%" (CWENE, GLRMK)
IPO_DISCOUNT = re.compile(r"[hb]alk[a-z]?\.?\s*(?:arz\s*iskonto|ar[zr][il1]skonto)(?:su|lu)?(?:\s*oran[il1]?)?")
PCT_AFTER = re.compile(r"\W{0,6}[-–]?\s?" + _PCT)                    # "Halka arz iskontosu: %20", "... iskontosu -20%"
# a few words without figures between the phrase and the figure: "halka arz iskontosu olarak iskonto oranı % 18,1" (ULUFA)
PCT_AFTER_WORDS = re.compile(r"(?:\s*(?:olarak|ise|orani|oran[il1]|iskonto|uygulanan|uygulanmis|seviyesi|:|,)\s*){1,5}\W{0,4}[-–]?\s?" + _PCT)


def ocr_digits_near_pct(w: str) -> str:
    """'l', 'I' and 'o' read for 1 and 0 inside a per cent figure ("%l6.5" -> "%16.5", TUREX); only next to a % sign
    or between digits, so words are not touched."""
    w = re.sub(r"%\s?[lI](?=[\d.,])", "%1", w)
    w = re.sub(r"(?<=[%\d])[lI](?=\d)", "1", w)
    return re.sub(r"(?<=\d)[oO](?=\d)", "0", w)
PCT_BEFORE = re.compile(_PCT + r"\s*(?:oraninda\s*|['’]?l[iu]k\s*)?(?:bir\s*)?$")      # "%20 oranında halka arz iskontosu"
ANY_DISCOUNT = re.compile(r"(?<![a-z])iskonto")
OTHER_DISCOUNT = re.compile(r"(carpan|likidite|azinlik|kontrol|risk|vergi|holding|tahmini)\w*\W{0,3}(?:\w+\W{1,3}){0,2}$")


def _pct(m: re.Match) -> float | None:
    v = tr_number(m.group(1) or m.group(2))
    return v if (v is not None and 0 < v <= 60) else None


def discount_readings(code: str) -> list[tuple[float, str, int, str, str, int]]:
    """Stated IPO discount in per cent: (value, file, page, quote, page signature, tier).

    A price report applies many discounts (to a peer multiple, to an electricity price, for liquidity, for risk).
    Only the one the report itself calls "halka arz iskontosu" is the IPO discount (tier 1): the per cent figure right
    after the phrase (table: "Halka arz iskontosu %20") or, if there is none, right before it (sentence: "%20 halka
    arz iskontosu uygulanmıştır"). Tier 2, used only when the report never uses the phrase: a plain "%20 iskonto" with
    "halka arz" in the same passage and no other kind of discount named next to it."""
    out = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != "ftr":
            continue
        for f, d in docs.file_docs(code, disc):
            for p in d["pages"]:
                t = re.sub(r"\s+", " ", fold(page_text(p)))
                if re.search(r"degerleme\s*sonucu", t):
                    RESULT_PAGES.add((f["file"], p["n"]))
                out += discounts_in(t, f["file"], p["n"], page_signature(p))
    return out


RESULT_PAGES: set[tuple[str, int]] = set()      # pages headed "Değerleme Sonucu" (the report's final valuation)


def discounts_in(t: str, file: str = "", page: int = 0, sig: str = "") -> list[tuple[float, str, int, str, str, int]]:
    """The discount statements in the folded text of one page (see ``discount_readings``)."""
    out = []
    for m in IPO_DISCOUNT.finditer(t):
        after = PCT_AFTER.match(ocr_digits_near_pct(t[m.end():m.end() + 24]))
        before = PCT_BEFORE.search(ocr_digits_near_pct(t[max(0, m.start() - 26):m.start()]))
        v = (_pct(after) if after else None) or (_pct(before) if before else None)
        if v is None:
            words = PCT_AFTER_WORDS.match(ocr_digits_near_pct(t[m.end():m.end() + 70]))
            v = _pct(words) if words else None
        if v is not None:
            out.append((v, file, page, t[max(0, m.start() - 50):m.end() + 40], sig, 1))
    for m in ANY_DISCOUNT.finditer(t):
        if t[max(0, m.start() - 10):m.start()].replace(" ", "").endswith("halkaarz"):
            continue                                 # the phrase itself: tier 1
        around = t[max(0, m.start() - 110):m.end() + 110]
        if "halka arz" not in around and "halkaarz" not in around:
            continue
        if OTHER_DISCOUNT.search(t[max(0, m.start() - 40):m.start()]):
            continue
        before = PCT_BEFORE.search(t[max(0, m.start() - 26):m.start()])
        v = _pct(before) if before else None
        ro = re.match(r"\s*oran[il1]", t[m.end():m.end() + 10])
        if v is None and ro:
            # "iskonto oranı 20,0% hisse başına fiyat 4,50 ... halka arz fiyatı olarak belirlenen" (CONSE): the figure
            # after "iskonto oranı", when the price per share and the IPO price stand in the same passage
            after = PCT_AFTER.match(ocr_digits_near_pct(t[m.end() + ro.end():m.end() + ro.end() + 16]))
            near = t[max(0, m.start() - 120):m.end() + 160]
            if after and re.search(r"halka\s*arz\s*fiyat", near) and re.search(r"(?:hisse|pay)\s*basina", near):
                v = _pct(after)
        if v is not None:
            out.append((v, file, page, t[max(0, m.start() - 60):m.end() + 40], sig, 2))
    return out


# ----------------------------------------------------------------------------- one IPO

def same(a: float, b: float) -> bool:
    return abs(a - b) <= max(1.0, 1e-9 * abs(b))


def one_digit_slip(d: float) -> bool:
    """True if a difference has exactly one non-zero digit and at least two digits (10, 300, 5.000, 10.000.000): what
    one misread digit leaves. A rounding difference of 1 or 2 liras is not one."""
    s = str(int(round(abs(d))))
    return len(s) >= 2 and len(s.rstrip("0")) == 1


def unit_unknown(t: Table) -> bool:
    """A table whose amounts, after applying the unit it states (or none), are too small to be liras ("Hasılat 211,6"
    in a summary printed in million TL without saying so; a table headed "TL" that prints thousands): the unit
    cannot be known, so the table is never a source. The lines read here (revenue, profit, totals, cash, borrowings)
    run to millions of liras for every company that goes public."""
    vals = sorted(abs(v) for lst in t.rows.values() for _, v, *_ in lst if v)
    return bool(vals) and vals[len(vals) // 2] < 100_000         # also when a unit is stated: some tables say "TL" and print thousands


def confirm(code: str, t: Table, item: str, period: str, value: float) -> str:
    """B+ if the table is on a text-layer page or the second OCR pass reads the same number there; X if the second
    pass reads another number; B otherwise."""
    if t.text_layer:
        return "B+"
    if any(t.cols[j].period == period for it, j in t.second_cells if it == item) or any(t.cols[j].period == period for j in t.second_cols):
        return "B"                                   # the cell or the date of its column comes from the second pass only
    second = SECOND.get((code, t.doc, t.page_of(item, period)))
    if not second:
        return "B"
    vals = [u.value(item, period) for u in second]
    vals = [v for v in vals if v is not None]
    if any(same(v, value) for v in vals):
        return "B+"
    return "X" if vals else "B"


PER_SHARE = re.compile(r"pay\s*bas[il1]na\s*(?:fiyat|deger|ozsermaye\s*deger)\w*\s*(?:\(tl\))?\s*:?\s*(\d{1,4}[.,]\d{1,2})(?![\d.,])")
IPO_PRICE = re.compile(r"halka\s*arz\s*fiyat\w*\s*(?:\(tl\))?\s*:?\s*(\d{1,4}[.,]\d{1,2})(?![\d.,])")


def arithmetic_discount(code: str, fn: str, pg: int, v: float) -> bool:
    """Does 1 - IPO price / value per share, both printed on the page, give v per cent (within 0.15 points)?"""
    from dataset_v4.common import read_pages
    doc = read_pages(code, fn.rsplit(".", 1)[0])
    page = next((p for p in (doc or {}).get("pages", []) if p["n"] == pg), None)
    if page is None:
        return False
    t = re.sub(r"\s+", " ", fold(page_text(page)))
    vals = [float(m.group(1).replace(",", ".")) for m in PER_SHARE.finditer(t)]
    prices = [float(m.group(1).replace(",", ".")) for m in IPO_PRICE.finditer(t)]
    return any(x > 0 and abs(100 * (1 - p / x) - v) <= 0.15 for x in vals for p in prices)


def one_ipo(code: str, first_day: pd.Timestamp) -> tuple[dict, list[dict]]:
    tables = ipo_tables(code)
    # a fiscal year that does not end in December is accepted only when none of the IPO's income statements has a December
    # year-end column (2 Dec 2026: IHAAS' interim report prints 30.06.2021, 30.06.2020 and 30.06.2019; its six-month
    # income statement was taken for a fiscal year and replaced 2020)
    global NON_DECEMBER_YEAR
    NON_DECEMBER_YEAR = not any("revenue" in t.rows and any(c.kind == "actual" and c.period and c.period.endswith("-12") for c in t.cols)
                                for t in tables if not t.forecast and not t.foreign)
    rec: dict = {"code": code, "n_tables": len(tables)}
    notes: list[str] = []
    readings: list[dict] = []
    second_pass: list[tuple[str, int]] = []
    last_month = first_day.to_period("M") - 1
    limit = f"{last_month.year}-{last_month.month:02d}"     # newest period a statement in the report can have: the month before the listing

    dr = discount_readings(code) if SOURCE == "ftr" else []
    tier = 1 if any(x[5] == 1 for x in dr) else 2
    dr = [x for x in dr if x[5] == tier]             # the report's own "halka arz iskontosu" outranks a plain "iskonto"
    if dr:
        # a whole number that is the rounding of a more precise one ("%15" in a table, "%15.3" in the sentence on the
        # same page, EGEPO) is the same statement: it counts for the precise value (1 Dec 2026)
        vals = {x[0] for x in dr}
        exact = {v: next((w for w in vals if w != v and float(v).is_integer() and abs(w - v) < 0.5 and not float(w).is_integer()), v) for v in vals}
        dr = [(exact[v], *rest) for v, *rest in dr]
        pages: dict[float, set] = {}
        for v, fn, pg, _, sig, _ in dr:
            pages.setdefault(v, set()).add(sig)
        counts = {v: len(s) for v, s in pages.items()}
        top = max(counts, key=lambda v: counts[v])
        others = [n for v, n in counts.items() if v != top]
        final = sorted({v for v, fn, pg, *_ in dr if (fn, pg) in RESULT_PAGES})
        if others and counts[top] <= max(others) and tier == 2 and len(final) == 1:
            # plain discounts of several valuation methods (KOPOL 16.0 and 20.54, OFSYM 23.8 and 23.1): the one on the
            # page headed "Değerleme Sonucu", where the weighted value is compared with the IPO price, is the report's
            top, others = final[0], []
            notes.append("discount: several plain discounts; the one on the 'Değerleme Sonucu' page is taken")
        if others and counts[top] <= max(others):
            # the discount that the value per share and the IPO price on its own page give (MTRKS p54: "pay başına fiyat
            # (TL) 33,01 / halka arz fiyatı (TL) 28,00 / iskonto oranı 15,2%": 1 - 28/33.01 = 15.18 %), when only one
            # of the candidates is so computed (1 Dec 2026)
            ok = sorted({v for v, fn, pg, *_ in dr if arithmetic_discount(code, fn, pg, v)})
            if len(ok) == 1:
                top, others = ok[0], []
                notes.append("discount: several values; the one that the value per share and the IPO price on its page give is taken")
        if not others or counts[top] > max(others):
            rec["discount_pct"] = top
            rec["discount_pct__st"] = "A" if (counts[top] >= 2 and tier == 1) else "B"
            rec["discount_quote"] = next(x[3] for x in dr if x[0] == top)[:160]
            if tier == 2:
                notes.append("discount: the report never says 'halka arz iskontosu'; taken from a plain 'iskonto' next to 'halka arz'")
        else:
            rec["discount_pct"], rec["discount_pct__st"] = None, "X"
            notes.append("discount: " + ", ".join(f"{v:g}% on {n} page(s)" for v, n in counts.items()))

    def projection(t: Table) -> bool:
        """A table with a column dated after the listing month cannot be a statement of the past: it is a projection,
        whether or not its header says "T" or "tahmin" (plain years 2022 ... 2027 over an income statement)."""
        return any(c.kind == "actual" and c.period and c.period > limit for c in t.cols)

    usable = [t for t in tables if not t.foreign and not t.forecast and not unit_unknown(t) and not projection(t)]
    rec["tables_skipped_future"] = sum(projection(t) and not t.foreign and not t.forecast for t in tables)

    def newest(t: Table, flow: bool) -> str | None:
        """The newest period the table is dated for (fiscal years only for a flow), whether or not its cells were read."""
        pers = [x for x in t.periods(flow) if x <= limit]
        return max(pers) if pers else None

    def unread_newer(t: Table, per: str, flow: bool) -> str:
        """Reason why ``per`` may not be the newest column of the table, or "". A column whose date could not be read
        may be newer than every column that could (its header was damaged, or it is one of two columns of the same
        year). It counts unless its year, where known, shows that it is not newer: for a balance sheet a year before
        that of ``per``; for a fiscal year a year not after it. The interim group of a statement never counts."""
        dated = [(c.x, c.period) for c in t.cols if c.kind == "actual" and c.period and (not flow or c.period in t.periods(True))]
        xp = next((x for x, q in dated if q == per), None)
        rising = dated[0][1] < dated[-1][1] if len(dated) >= 2 and dated[0][1] != dated[-1][1] else None
        for c in t.cols:
            if c.kind != "undated":
                continue
            if rising is not None and xp is not None and ((c.x < xp) if rising else (c.x > xp)):
                continue                             # it stands where the older columns stand
            if c.year and (c.year < int(per[:4]) or (flow and c.year == int(per[:4]) and c.months not in (0, 12))):
                continue
            if c.year and flow and c.year == int(per[:4]) and sum(1 for d in t.cols if d.kind == "undated" and d.year == c.year) == 1 \
                    and any(d.kind == "actual" and d.period == per for d in t.cols):
                continue                             # the one undated column of the fiscal year's own year: an interim column
            return f"a column of the table could not be dated ({c.year or 'year unknown'})"
        return ""

    for t in tables:
        for item, lst in t.rows.items():
            for j, v, q, pg in lst:
                c = t.cols[j]
                readings.append({"code": code, "doc": t.doc, "page": pg, "item": item, "period": c.period, "months": c.months, "column": c.kind,
                                 "value": v, "unit": t.unit, "foreign": t.foreign, "forecast": t.forecast, "carried": t.carried, "quote": q})
    rec["n_usable_tables"] = len(usable)
    rec["tables_skipped_foreign"] = sum(t.foreign for t in tables)
    rec["tables_skipped_forecast"] = sum(t.forecast and not t.foreign for t in tables)
    rec["tables_skipped_unit"] = sum(unit_unknown(t) and not t.foreign and not t.forecast for t in tables)

    def score(t: Table, items: tuple[str, ...]) -> int:
        return sum(1 for it in items if it in t.rows)

    def other_tables(t: Table, item: str, period: str, value: float) -> bool:
        return any(u.signature != t.signature and (v := u.value(item, period)) is not None and same(v, value) for u in usable)

    # ---- balance sheet: one table with total assets and equity; its newest column, not after the listing month
    bs_cands, bs_blocked = [], []
    for t in usable:
        if "total_liabilities_equity" in t.rows:                                  # the two totals are equal by definition:
            have = {j for j, *_ in t.rows.get("total_assets", [])}               # one stands in where the other was not read
            extra = [x for x in t.rows["total_liabilities_equity"] if x[0] not in have]
            if extra:
                t.rows.setdefault("total_assets", []).extend(extra)
        if "equity" not in t.rows and "equity_parent" in t.rows and not any(abs(v) > 0 for _, v, *_ in t.rows.get("minority", [])):
            t.rows["equity"], t.equity_is_parent = list(t.rows["equity_parent"]), True
        if "total_assets" in t.rows and "equity" in t.rows:
            # The balance sheet is the NEWEST column of the table. If its totals were not read, or a column that
            # could not be dated may be newer, the table gives no balance sheet at all: an older column is never
            # taken in its place (the review found four IPOs where that published last year's balance sheet).
            last = newest(t, False)
            if last is None:
                continue
            why = unread_newer(t, last, False)
            if not why and (t.value("total_assets", last) is None or t.value("equity", last) is None):
                why = f"total assets or equity of its newest column ({last}) could not be read"
            if why:
                bs_blocked.append((last, f"{t.doc} p{t.page}", why))
            else:
                bs_cands.append((last, score(t, BS_ITEMS), t))
    bs = None
    if bs_cands and bs_blocked and max(x[0] for x in bs_blocked) >= max(p for p, _, _ in bs_cands):
        # a balance sheet at least as new is printed in a table that could not be read safely: the report's newest
        # balance sheet is not the one we could read
        worst = max(bs_blocked)
        notes.append(f"balance sheet: the table on {worst[1]} runs to {worst[0]} but {worst[2]}; an older column is not published")
        rec["bs_date__blocked"] = worst[0]
        bs_cands = [c for c in bs_cands if c[0] > worst[0]]
    elif not bs_cands and bs_blocked:
        worst = max(bs_blocked)
        notes.append(f"balance sheet: the table on {worst[1]} runs to {worst[0]} but {worst[2]}; nothing published")
        rec["bs_date__blocked"] = worst[0]
    if bs_cands:
        latest = max(p for p, _, _ in bs_cands)
        at_latest = [(s, t) for p, s, t in bs_cands if p == latest]
        totals = {round(t.value("total_assets", latest)) for _, t in at_latest}
        if len(totals) > 1:
            notes.append(f"several balance sheets for {latest} with different total assets ({', '.join(f'{v:,.0f}' for v in sorted(totals))}): "
                         "subsidiaries or segments are printed too; the first one in the report is used")
            rec["several_entities"] = True
        bs = at_latest[0][1]                                        # document order: the issuer's own statements come first
        rec["bs_date"], rec["bs_page"] = latest, f"{bs.doc} p{bs.page}"
        if bs.equity_is_parent:
            notes.append("equity is the line 'ana ortaklığa ait özkaynaklar': the table prints no total-equity line and no minority interest")
        ta, eq = bs.value("total_assets", latest), bs.value("equity", latest)
        tle = bs.value("total_liabilities_equity", latest)
        ok = True
        if eq > 1.001 * ta:
            notes.append(f"balance sheet {latest}: equity {eq:,.0f} above total assets {ta:,.0f}: balance sheet withheld")
            ok = False
        if tle is not None and not same(tle, ta) and abs(tle - ta) > 0.005 * ta:
            notes.append(f"balance sheet {latest}: total assets {ta:,.0f} differ from total liabilities and equity {tle:,.0f}: withheld")
            ok = False
        for item in BS_ITEMS:
            v = bs.value(item, latest)
            if v is None:
                continue
            if not ok or (item not in ("total_assets", "equity") and (v < 0 or v > 1.001 * ta)):
                rec[item], rec[item + "__st"] = None, "X"
                if ok:
                    notes.append(f"{item} {v:,.0f} above total assets {ta:,.0f}: withheld")
                continue
            st = "A" if other_tables(bs, item, latest, v) else confirm(code, bs, item, latest, v)
            if st == "X":
                notes.append(f"{item} {latest}: the second OCR pass reads another number than {v:,.0f}: withheld")
                rec[item], rec[item + "__st"] = None, "X"
                continue
            if st == "B" and not bs.text_layer:
                second_pass.append((bs.doc, bs.page_of(item, latest)))
            if rec.get("several_entities") and st == "A":
                st = "B"
            rec[item], rec[item + "__st"], rec[item + "__unit"] = v, st, bs.unit
        # ---- a borrowing line the balance sheet does not print is no borrowing (1 Dec 2026, ZRGYO: short-term
        # borrowings only, the long-term block lists none). Taken as 0 only when the whole liabilities side was read
        # (its total), the block the line belongs to was read (its subtotal), the table holds no other row that speaks
        # of debt or loans, and the line was not withheld. (A plain "missing line = 0" was rejected on 30 Nov: in CANTE,
        # GESAN and PSGYO the borrowings stood under other labels; this rule leaves such tables alone.)
        if ok and tle is not None:
            st_l, lt_l = bs.value("st_liabilities", latest), bs.value("lt_liabilities", latest)
            for item, block in (("debt_short", st_l is not None and clean_block(bs, "st_liabilities")),
                                ("debt_long", lt_l is not None and clean_block(bs, "lt_liabilities"))):
                if rec.get(item) is None and rec.get(item + "__st") != "X" and block:
                    rec[item], rec[item + "__st"], rec[item + "__unit"] = 0.0, "B", bs.unit
                    notes.append(f"{item} {latest}: the balance sheet prints no such line (liabilities read to their total, "
                                 f"no other debt line): 0")
    # ---- income statement: one table with revenue and a profit line; its newest fiscal year, not after the listing month
    is_cands, is_blocked = [], []
    for t in usable:
        if "revenue" in t.rows and ("net_profit" in t.rows or "operating_profit" in t.rows or "gross_profit" in t.rows):
            last = newest(t, True)                   # the newest fiscal-year column, read or not (see the balance sheet)
            if last is None:
                continue
            why = unread_newer(t, last, True)
            if not why and all(t.value(it, last) is None for it in IS_ITEMS):
                why = f"no line of its newest fiscal year ({last}) could be read"
            if why:
                is_blocked.append((last, f"{t.doc} p{t.page}", why))
            else:
                is_cands.append((last, score(t, IS_ITEMS), t))
    if is_cands and is_blocked and max(x[0] for x in is_blocked) >= max(p for p, _, _ in is_cands):
        worst = max(is_blocked)
        notes.append(f"income statement: the table on {worst[1]} runs to {worst[0]} but {worst[2]}; an older year is not published")
        is_cands = [c for c in is_cands if c[0] > worst[0]]
    elif not is_cands and is_blocked:
        worst = max(is_blocked)
        notes.append(f"income statement: the table on {worst[1]} runs to {worst[0]} but {worst[2]}; nothing published")
    if is_cands:
        fy = max(p for p, _, _ in is_cands)
        at_fy = [(s, t) for p, s, t in is_cands if p == fy]
        revs = {round(t.value("revenue", fy)) for _, t in at_fy if t.value("revenue", fy) is not None}
        # (The profit printed in the equity block of a balance sheet is kept apart as "net_profit_bs", see
        # ``in_equity_block``: it is the parent's share and never the source of the profit for the period.)
        tie = None
        if bs is not None and "net_profit_bs" in bs.rows and len(revs) > 1:
            # several income statements (subsidiaries are printed too). The equity block of the issuer's balance sheet
            # prints the parent's share of the profit: the statement whose profit is the same, or the nearest to it
            # within 10 % (the difference is the minority interest), belongs to the issuer.
            target = bs.value("net_profit_bs", fy)
            if target is not None:
                near = [(abs(v - target), k) for k, (_, t) in enumerate(at_fy) if (v := t.value("net_profit", fy)) is not None
                        and abs(v - target) <= 0.10 * max(abs(target), 1.0)]
                if near:
                    tie = at_fy[min(near)[1]][1]
        if len(revs) > 1 and tie is None:
            notes.append(f"several income statements for {fy} with different revenue ({', '.join(f'{v:,.0f}' for v in sorted(revs))}): "
                         "the first one in the report is used")
            rec["several_entities"] = True
        inc = tie or at_fy[0][1]                                    # tied to the balance sheet, else the first in the report
        rec["fy"], rec["is_page"] = fy, f"{inc.doc} p{inc.page}"
        prev = f"{int(fy[:4]) - 1}-{fy[5:]}"
        rev = inc.value("revenue", fy)
        for item in IS_ITEMS:
            for tag, per in (("", fy), ("_prev", prev)):
                v = inc.value(item, per)
                if v is None:
                    continue
                r0 = inc.value("revenue", per)
                if item == "revenue" and v <= 0:
                    continue
                if item != "revenue" and r0 and abs(v) > 20 * abs(r0):
                    notes.append(f"{item}{tag} {v:,.0f} is more than 20 times revenue {r0:,.0f}: withheld")
                    rec[item + tag], rec[item + tag + "__st"] = None, "X"
                    continue
                st = "A" if other_tables(inc, item, per, v) else confirm(code, inc, item, per, v)
                if st == "X":
                    notes.append(f"{item}{tag} {per}: the second OCR pass reads another number than {v:,.0f}: withheld")
                    rec[item + tag], rec[item + tag + "__st"] = None, "X"
                    continue
                if st == "B" and not inc.text_layer:
                    second_pass.append((inc.doc, inc.page_of(item, per)))
                if rec.get("several_entities") and st == "A":
                    st = "B"
                rec[item + tag], rec[item + tag + "__st"], rec[item + tag + "__unit"] = v, st, inc.unit
        # ---- arithmetic of the income statement against a misread digit. Both OCR readings can misread the same digit
        # (MOPAS, fifth blind test: net profit 2022 read as 366.230.584 twice, printed 356.230.584), so status B+ does not
        # protect against it. Where the statement prints the parts, the sum must hold:
        #   gross profit = revenue - cost of sales;   net profit = pre-tax profit + tax (current and deferred, or total)
        # A difference with ONE non-zero digit (10.000.000, 300, 5.000) is the mark of a misread digit; which of the
        # numbers is wrong cannot be told, so the line(s) concerned are withheld. Other differences (minority interests,
        # discontinued operations, lines missing from a summary) prove nothing and are left alone.
        # Differences are judged in the unit the table is printed in: in a thousand-lira table a rounding difference of 1
        # (thousand) is 1.000 liras and must not be taken for a misread digit (BOBET, RGYAS).
        u = inc.unit or 1.0
        for tag, per in (("", fy), ("_prev", prev)):
            rv, gp, cs = inc.value("revenue", per), inc.value("gross_profit", per), inc.value("cost_of_sales", per)
            if rv is not None and gp is not None and cs is not None and rec.get("revenue" + tag) is not None:
                d = (rv - abs(cs)) - gp
                if one_digit_slip(d / u):
                    for it in ("revenue", "gross_profit"):
                        if rec.get(it + tag) is not None:
                            rec[it + tag], rec[it + tag + "__st"] = None, "X"
                    notes.append(f"{per}: revenue {rv:,.0f} - cost of sales {abs(cs):,.0f} differs from gross profit {gp:,.0f} by {d:,.0f} "
                                 "(one digit): a misread digit, revenue and gross profit withheld")
            npf, pt = inc.value("net_profit", per), inc.value("pretax_profit", per)
            if npf is not None and pt is not None and rec.get("net_profit" + tag) is not None:
                tt, tc, td = inc.value("tax_total", per), inc.value("tax_current", per), inc.value("tax_deferred", per)
                # the tax lines are labelled loosely ("Vergi" is the total in one report and the current tax next to a
                # deferred-tax line in another): every reasonable combination is tried
                taxes = {round(sum(c)) for c in ([tt], [tc], [td], [tc, td], [tt, td]) if all(x is not None for x in c)}
                diffs = [npf - (pt + t) for t in taxes] + [npf - (pt - abs(t)) for t in taxes]
                if diffs and not any(abs(x) <= 2 * u for x in diffs) and any(one_digit_slip(x / u) for x in diffs):
                    rec["net_profit" + tag], rec["net_profit" + tag + "__st"] = None, "X"
                    slip = next(x for x in diffs if one_digit_slip(x / u))
                    notes.append(f"{per}: net profit {npf:,.0f} differs from pre-tax profit {pt:,.0f} less tax by {slip:,.0f} (one digit): "
                                 "a misread digit, net profit withheld")
        # ---- EBITDA of the same fiscal year: one value across all usable tables, the plain label before "adjusted"
        def tied(t0: Table, per: str) -> bool:
            """The table shows a line of the chosen income statement with the same amount: it is about the same company."""
            return t0 is inc or any(same(a, b) for it in IS_ITEMS if (a := t0.value(it, per)) is not None and (b := inc.value(it, per)) is not None)

        for tag, per in (("", fy), ("_prev", prev)):
            found = [(t, v) for t in usable if (v := t.value("ebitda", per)) is not None]
            if found and rec.get("several_entities"):
                # the report prints statements of several companies (subsidiaries, affiliates): an EBITDA line counts only
                # if its table can be tied to the issuer's income statement
                kept = [(t, v) for t, v in found if tied(t, per)]
                if not kept:
                    notes.append(f"EBITDA {per}: printed only in tables that cannot be tied to the issuer's income statement "
                                 "(the report prints several companies): withheld")
                    rec["ebitda" + tag], rec["ebitda" + tag + "__st"] = None, "X"
                    continue
                found = kept
            vals = sorted({round(v) for _, v in found})
            if len(vals) == 1:
                t0, v = found[0]
                sigs = {t.signature for t, _ in found}
                if rev and per == fy and abs(v) > 3 * abs(rev):
                    notes.append(f"EBITDA {v:,.0f} is more than 3 times revenue {rev:,.0f}: withheld")
                    rec["ebitda" + tag], rec["ebitda" + tag + "__st"] = None, "X"
                    continue
                # EBITDA is operating profit plus depreciation, so it is not far below a positive operating profit. A
                # value fifty or more times smaller comes from a table in another unit (thousand TL read as TL): GOLDA,
                # ARASE (30 Nov 2026).
                opv = inc.value("operating_profit", per)
                if opv is not None and opv > 0 and abs(v) < 0.02 * opv:
                    notes.append(f"EBITDA {per} {v:,.0f} is less than 2 % of operating profit {opv:,.0f}: a table in another unit, withheld")
                    rec["ebitda" + tag], rec["ebitda" + tag + "__st"] = None, "X"
                    continue
                st = "A" if len(sigs) >= 2 else confirm(code, t0, "ebitda", per, v)
                if st == "B" and not t0.text_layer:
                    second_pass.append((t0.doc, t0.page_of("ebitda", per)))
                rec["ebitda" + tag], rec["ebitda" + tag + "__st"], rec["ebitda" + tag + "__unit"] = (v if st != "X" else None), st, t0.unit
            elif len(vals) > 1:
                rec["ebitda" + tag], rec["ebitda" + tag + "__st"] = None, "X"
                notes.append(f"EBITDA {per}: the report prints several values ({', '.join(f'{v:,.0f}' for v in vals[:4])}): withheld")
        # ---- depreciation and amortisation of the fiscal year (cash-flow statement), for EBITDA = operating profit +
        # depreciation computed in step 5. One value across the usable tables; the sign is dropped (an add-back).
        for tag, per in (("", fy),):
            found = [(t, abs(v)) for t in usable if (v := t.value("depreciation", per)) is not None]
            if found and rec.get("several_entities"):
                found = [(t, v) for t, v in found if tied(t, per)] or []
            vals = sorted({round(v) for _, v in found})
            if len(vals) > 1:
                # the cash-flow statement's adjustment line ("Amortisman ve itfa giderleri ile ilgili düzeltmeler") is the
                # total; the other lines are the expense by function in the notes ("Amortisman giderleri", MERCN p52-53,
                # EUPWR p46-47, QUAGR). When exactly one value comes from such a line, it is taken (1 Dec 2026)
                adj = [(t, v) for t, v in found
                       if any("duzeltme" in fold(str(raw)).replace(" ", "") for _, _, raw, *_ in t.rows.get("depreciation", []))]
                if len({round(v) for _, v in adj}) == 1:
                    found = adj
                    vals = [round(adj[0][1])]
                    notes.append("depreciation: several values; the cash-flow adjustment line is taken")
                else:
                    # two reports restate the same year in different purchasing power (TMS 29; INTET: the March and the
                    # June 2026 interim reports give 144,304,519 and 154,426,150 for 2025): the value of the document
                    # the income statement was taken from, so that operating profit and depreciation match
                    same_doc = [(t, v) for t, v in found if t.doc == inc.doc]
                    if len({round(v) for _, v in same_doc}) == 1:
                        found = same_doc
                        vals = [round(same_doc[0][1])]
                        notes.append("depreciation: several values; the one of the income statement's document is taken")
            if len(vals) == 1:
                t0, v = found[0]
                if rev and v > abs(rev) and v > 0:
                    notes.append(f"depreciation {v:,.0f} above revenue {rev:,.0f}: withheld")
                    rec["depreciation" + tag], rec["depreciation" + tag + "__st"] = None, "X"
                    continue
                st = "A" if len({t.signature for t, _ in found}) >= 2 else confirm(code, t0, "depreciation", per, t0.value("depreciation", per))
                if st == "B" and not t0.text_layer:
                    second_pass.append((t0.doc, t0.page_of("depreciation", per)))
                rec["depreciation" + tag], rec["depreciation" + tag + "__st"] = (v if st != "X" else None), st
                rec["depreciation" + tag + "__unit"], rec["depreciation_page"] = t0.unit, f"{t0.doc} p{t0.page_of('depreciation', per)}"
            elif len(vals) > 1:
                rec["depreciation" + tag], rec["depreciation" + tag + "__st"] = None, "X"
                notes.append(f"depreciation {per}: several values ({', '.join(f'{v:,.0f}' for v in vals[:4])}): withheld")
    # ---- net debt as the report itself states it at the balance-sheet date: a cross-check for "borrowings - cash" in
    # step 5 (reports differ in the sign they print it with, so the absolute value is kept)
    if rec.get("bs_date") and rec.get("total_assets") is not None:
        found = [(t, v) for t in usable if (v := t.value("net_debt", rec["bs_date"])) is not None]
        vals = sorted({round(abs(v)) for _, v in found})
        if len(vals) == 1 and vals[0] <= rec["total_assets"]:
            rec["net_debt_stated"], rec["net_debt_stated__unit"] = float(vals[0]), found[0][0].unit
    # ---- freshness: a price report prints the last fiscal year and the latest balance sheet. An older column is the
    # sign of a header that was not read (the interim column was lost), so the statement is withheld, not published.
    def age(period: str) -> int:
        return (first_day.year - int(period[:4])) * 12 + first_day.month - int(period[5:])

    def withhold(items: tuple[str, ...], why: str) -> None:
        hit = False
        for item in items:
            for tag in ("", "_prev"):
                if rec.get(item + tag) is not None:
                    rec[item + tag], rec[item + tag + "__st"] = None, "X"
                    hit = True
        if hit:
            notes.append(why)

    fy_, bs_ = rec.get("fy"), rec.get("bs_date")
    flow_items = IS_ITEMS + ("ebitda",)
    # ---- gross profit is revenue less the cost of sales: it cannot exceed revenue. If it does, the two lines do not
    # belong to the same statement or unit (a sales table in thousand TL that follows the income statement), and it
    # is the revenue line that cannot be trusted: the income statement is withheld.
    for tag in ("", "_prev"):
        gp, rv = rec.get("gross_profit" + tag), rec.get("revenue" + tag)
        gp_withheld = rec.get("gross_profit" + tag + "__st") == "X" and any("gross_profit" + tag + " " in n and "times revenue" in n for n in notes)
        if (gp is not None and rv is not None and gp > 1.001 * rv) or (gp_withheld and rv is not None):
            withhold(flow_items, "gross profit above revenue: the lines read as revenue and gross profit do not belong to one statement, income statement withheld")
            break
    # ---- unit: a statement without a stated unit whose total is below what any listed company has was printed in
    # thousand or million liras ("Toplam varlıklar 604.972" for 605 million): the unit is not known, withheld
    if rec.get("total_assets") is not None and rec["total_assets"] < 10e6:
        withhold(BS_ITEMS, f"balance sheet with total assets of {rec['total_assets']:,.0f}: printed in thousand or million TL, unit unknown, withheld")
    if rec.get("revenue") is not None and rec["revenue"] < 1e6 and (rec.get("total_assets") or 0) > 100 * rec["revenue"]:
        withhold(flow_items, f"income statement with revenue of {rec['revenue']:,.0f} against total assets of {rec['total_assets']:,.0f}: unit doubtful, withheld")
    elif rec.get("revenue") is not None and not rec.get("revenue__unit") and rec["revenue"] < 1e6:
        withhold(flow_items, f"income statement without a stated unit and revenue of {rec['revenue']:,.0f}: printed in thousand or million TL, unit unknown, withheld")
    # ---- which periods a listing date allows. In the 44 reports that independent readers went through, the newest
    # balance sheet was 3 to 7 months old at listing, and the last fiscal year was the year before the listing for
    # every listing from April on, and one or two years before for listings in January to March (the annual
    # statements of the year just ended are not out yet). A report that seems to break this pattern was misread: the
    # newest column was lost or an interim column was taken for a year. The statement is withheld.
    if bs_ and age(bs_) > 8:
        withhold(BS_ITEMS, f"the balance sheet read is of {bs_}, {age(bs_)} months before the listing: a newer one must exist in the report, withheld")
        bs_ = None
    if fy_ and fy_[5:] == "12":
        gap = first_day.year - int(fy_[:4])
        if gap > (2 if first_day.month <= 3 else 1):
            withhold(flow_items, f"the fiscal year read is {fy_} for a listing in {limit}: a newer fiscal year must exist in the report, withheld")
            fy_ = None
    elif fy_ and age(fy_) > 15:
        withhold(flow_items, f"the fiscal year read ends {fy_}, {age(fy_)} months before the listing: withheld")
        fy_ = None
    if fy_ and bs_ and fy_[5:] == "12":
        # the last fiscal year is the year of the balance sheet if that is a year-end one, else the year before it
        expected = int(bs_[:4]) if bs_[5:] == "12" else int(bs_[:4]) - 1
        if int(fy_[:4]) < expected:
            withhold(flow_items, f"fiscal year {fy_} is older than the last full year before the balance sheet of {bs_}: withheld")
        elif int(fy_[:4]) > expected:
            # one of the two is wrong and nothing says which (in the two cases the review looked at it was the income
            # statement: a nine-month column and a projection table): both are withheld
            withhold(flow_items, f"fiscal year {fy_} is later than the balance sheet of {bs_} allows: income statement withheld")
            withhold(BS_ITEMS, f"the balance sheet of {bs_} and the fiscal year {fy_} do not fit together: balance sheet withheld")
    # the helper columns must not show a period whose statement was withheld
    if rec.get("fy") and all(rec.get(k) is None for k in ("revenue", "net_profit", "operating_profit", "gross_profit")):
        rec["fy__withheld"], rec["fy"] = rec["fy"], None
    if rec.get("bs_date") and all(rec.get(k) is None for k in ("total_assets", "equity")):
        rec["bs_date__withheld"], rec["bs_date"] = rec["bs_date"], None
    rec["_second_pass"] = sorted(set(second_pass))
    rec["notes"] = " | ".join(notes)
    return rec, readings


def run(codes: list[str] | None = None, show: bool = False) -> pd.DataFrame:
    uni = docs.universe()
    if codes:
        uni = uni[uni.code.isin(codes)]
    recs, allr = [], []
    for _, u in uni.iterrows():
        rec, rs = one_ipo(u.code, u.first_day)
        recs.append(rec)
        allr += rs
        if show:
            print({k: v for k, v in rec.items() if k not in ("notes", "_second_pass", "discount_quote") and not k.endswith("__unit")})
            if rec.get("notes"):
                print("   notes:", rec["notes"][:600])
    # pages for the second OCR pass: every scanned page with statement lines (the second pass reads without the text
    # direction classifier, which now and then turns a cell upside down), and every page a single reading came from
    pages = {(r["code"], doc, page) for r in recs for doc, page in r.pop("_second_pass", [])} | {k for k in STATEMENT_PAGES if not codes or k[0] in codes}
    todo = [{"code": c, "file": doc, "page": page} for c, doc, page in sorted(pages)]
    wide = pd.DataFrame(recs)
    sfx = "" if SOURCE == "ftr" else f"_{SOURCE}"
    if not codes:
        wide.to_csv(OUT / f"fin_wide{sfx}.csv", index=False, encoding="utf-8")
        pd.DataFrame(allr).to_csv(OUT / f"fin_readings{sfx}.csv", index=False, encoding="utf-8")
        pd.DataFrame(todo, columns=["code", "file", "page"]).to_csv(OUT / f"second_pass_pages{sfx}.csv", index=False, encoding="utf-8")
        print(f"pages whose single reading could be confirmed by a second OCR pass: {len(todo)}")
    return wide


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--source", default="ftr", choices=["ftr", "bdr"],
                    help="ftr = price reports (default); bdr = audited financial statements of the prospectus (writes fin_wide_bdr.csv)")
    args = ap.parse_args()
    global SOURCE
    SOURCE = args.source
    wide = run(args.codes.split(",") if args.codes else None, args.show)
    n = len(wide)
    print(f"IPOs with a usable table: {int((wide.n_usable_tables > 0).sum())}/{n}; with a balance sheet: {int(wide.get('bs_date', pd.Series(dtype=object)).notna().sum())}; "
          f"with an income statement: {int(wide.get('fy', pd.Series(dtype=object)).notna().sum())}; flagged several entities: {int(wide.get('several_entities', pd.Series(dtype=bool)).fillna(False).sum())}")
    for f in ("discount_pct", "revenue", "revenue_prev", "net_profit", "net_profit_prev", "ebitda", "equity", "total_assets", "cash", "debt_short", "debt_long"):
        if f in wide and f + "__st" in wide:
            st = wide[f + "__st"].fillna("-")
            print(f"{f:16s} value {wide[f].notna().sum():3d}/{n}  A {int((st == 'A').sum()):3d}  B+ {int((st == 'B+').sum()):3d}  B {int((st == 'B').sum()):3d}  X {int((st == 'X').sum()):3d}")


if __name__ == "__main__":
    main()
