"""Field extraction from KAP offering documents (Turkish text from the text layer or OCR).

Every extracted value carries the text snippet it came from (``evidence``) and a confidence tag, so that
the extraction can be audited and corrected in ``data/manual/field_overrides.csv``. Documents follow the
SPK templates loosely and changed over 2021-2026, so each field has several patterns; the first match in
priority order wins.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

NUM = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?"  # Turkish thousands '.' and decimals ','
TL = r"(?:,-)?\s*-?\s*TL"            # "11.286.293,-TL", "70,00- TL"
NOMINAL = r"no\w{3,7}l\s+de[gğ]\w{0,3}li"  # OCR-tolerant "nominal değerli"


@dataclass
class Field:
    value: float | str | None
    evidence: str = ""
    confidence: str = "none"  # high | medium | low | none

    def dict(self):
        return asdict(self)


def tr_number(s: str) -> float | None:
    s = s.strip().replace(" ", "")
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d+", s):
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d+\.\d{1,2}", s):  # OCR sometimes prints '70.00'
        pass
    else:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def nominal_number(s: str) -> float | None:
    """Number of shares / nominal amount in whole liras. A comma followed by exactly three digits is an OCR
    misreading of a thousands separator ('34.000,000 TL nominal' is 34 million, not 34 thousand); real decimals
    of nominal amounts have at most two digits (',00', ',-')."""
    s = s.strip().replace(" ", "")
    if "," in s and re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):   # 34.000,000 / 262.635,000 / 22,000,000
        return float(re.sub(r"[.,]", "", s))
    if re.fullmatch(r"\d+,\d{3}", s):                              # 22000,000
        return float(s.replace(",", ""))
    return tr_number(s)


def clean(text: str) -> str:
    t = text.replace("\xa0", " ")
    t = re.sub(r"===== PAGE \d+ =====", "\n", t)
    t = re.sub(r"[ \t]+", " ", t)
    # OCR splits a capital letter from the rest of its word ("Y urt İçi", "T alep"): rejoin
    t = re.sub(r"\b([A-ZÇĞİÖŞÜ]) ([a-zçğıöşü]{2,})", r"\1\2", t)
    return t


def _search(patterns: list[str], text: str, group: int = 1, flags=re.I | re.S) -> tuple[str | None, str]:
    for pat in patterns:
        m = re.search(pat, text, flags)
        if m:
            return m.group(group), m.group(0)[:200]
    return None, ""


def _lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


# ----------------------------------------------------------------------------- IPO result announcements

GROUP_PATTERNS = {
    "retail": r"yurt\s*i[cç]i\s+bireysel",
    "retail_high": r"y[uü]ksek\s+ba[sş]vurulu",
    "inst_dom": r"yurt\s*i[cç]i\s+kurumsal",
    "inst_for": r"yurt\s*d[ıi][sş][ıi]\s+kurumsal",
    "employees": r"[cç]al[ıi][sş]an",
}


def parse_results(text: str) -> dict[str, Field]:
    """Participants, demand multiples and allocation from a 'Halka Arz Sonuçları' announcement."""
    t = clean(text)
    out: dict[str, Field] = {}

    # total participants (narrative forms)
    v, ev = _search([
        rf"toplam(?:da)?\s+({NUM})\s+(?:adet\s+)?(?:yat[ıi]r[ıi]mc[ıi]|ki[sş]i|ba[sş]vuru)",
        rf"({NUM})\s+(?:adet\s+)?(?:yat[ıi]r[ıi]mc[ıi]|ki[sş]i)(?:den|dan|ye|ya)?\s+(?:gelen\s+)?(?:talep|ba[sş]vuru|kat[ıi]l)",
        rf"({NUM})\s+ba[sş]vurudan",
        rf"(?:yat[ıi]r[ıi]mc[ıi]|ki[sş]i|ba[sş]vuru)\s+say[ıi]s[ıi]\s*:?\s*({NUM})",
    ], t)
    if v:
        out["participants_total"] = Field(tr_number(v), ev, "medium")

    # demand multiple (total): "... 4,25 katına denk gelen" / "toplamda 14,2 katına"
    v, ev = _search([
        rf"toplam(?:da|\s+talep)?[^.]{{0,160}}?({NUM})\s*kat[ıi]",
        rf"({NUM})\s*kat[ıi](?:na|n[ıi])?\s+(?:denk|kadar|talep|oran)",
    ], t)
    if v:
        out["demand_multiple_total"] = Field(tr_number(v), ev, "medium")

    # per-group multiples: "Yurt İçi Bireysel Yatırımcılara tahsis edilen payların 1,27 katı"
    for key, pat in GROUP_PATTERNS.items():
        v, ev = _search([rf"{pat}[^.]{{0,120}}?({NUM})\s*kat[ıi]"], t)
        if v:
            out[f"demand_multiple_{key}"] = Field(tr_number(v), ev, "medium")

    # table rows: group label followed by numbers; the person count is an integer-looking token
    rows = _table_rows(t)
    for key, pat in GROUP_PATTERNS.items():
        for row in rows:
            if re.search(pat, _lower(row["label"]), re.I):
                cnt = _person_count(row["numbers"], row["header_hint"], row["raw"])
                if cnt is not None and f"participants_{key}" not in out:
                    out[f"participants_{key}"] = Field(cnt, row["raw"][:200], "medium")
                    app = _applicant_count(row["raw"])
                    if app is not None:
                        out[f"applicants_{key}"] = Field(app, row["raw"][:200], "medium")
                    pm = re.search(rf"%\s*({NUM})|({NUM})\s*%", row["raw"])
                    if pm:  # first percentage of the row = the group's (planned) share of the offer
                        v = tr_number(pm.group(1) or pm.group(2))
                        if v is not None and 0 < v <= 100:
                            out[f"alloc_pct_{key}"] = Field(v, row["raw"][:200], "medium")
    for row in rows:
        if re.match(r"^\s*(genel\s+)?toplam\s*:?\s*$", _lower(row["label"])):
            cnt = _person_count(row["numbers"], row["header_hint"], row["raw"])
            if cnt is not None:
                # the table total (investors allocated) takes precedence over narrative totals
                out["participants_total"] = Field(cnt, row["raw"][:200], "high")
                app = _applicant_count(row["raw"])
                if app is not None:
                    out["applicants_total"] = Field(app, row["raw"][:200], "high")
                break

    # sale method and dates
    v, ev = _search([r"(sabit fiyat[^.,;]{0,40}|fiyat aral[ıi][gğ][ıi][^.,;]{0,40}|borsa['’]?da sat[ıi][sş][^.,;]{0,30})"], t)
    if v:
        out["sale_method_text"] = Field(v.strip(), ev, "medium")
    v, ev = _search([r"(\d{1,2}\s*[-–]\s*\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s+[A-Za-zÇĞİÖŞÜçğıöşü]+\s+20\d\d)\s+tarihleri",
                     r"(\d{1,2}\s+[A-Za-zÇĞİÖŞÜçğıöşü]+\s*[-–]\s*\d{1,2}\s+[A-Za-zÇĞİÖŞÜçğıöşü]+\s+20\d\d)",
                     r"(\d{2}\.\d{2}\.20\d\d\s*[-–]\s*\d{2}\.\d{2}\.20\d\d)"], t)
    if v:
        out["subscription_dates_text"] = Field(v.strip(), ev, "medium")
    v, ev = _search([rf"(?:birim\s+)?(?:halka\s+arz\s+)?fiyat[ıi]?\s+({NUM})\s*-?\s*TL", rf"({NUM})\s*-?\s*TL\s*(?:olarak|'den|’den)"], t)
    if v:
        out["price"] = Field(tr_number(v), ev, "medium")
    v, ev = _search([rf"halka\s+arz\s+b[uü]y[uü]kl[uü][gğ][uü]\s+(?:ise\s+)?({NUM})\s*TL", rf"({NUM})\s*TL\s+(?:tutar[ıi]nda\s+)?halka\s+arz\s+b[uü]y[uü]kl[uü]"], t)
    if v:
        out["offer_size_tl"] = Field(tr_number(v), ev, "medium")
    return out


def _table_rows(t: str) -> list[dict]:
    """Lines that look like 'label  n1 n2 n3 ...' (group rows of allocation tables)."""
    rows = []
    header_hint = ""
    lines = t.splitlines()
    merged = []
    for line in lines:
        prev = merged[-1] if merged else ""
        if (merged and not re.search(NUM, prev) and len(prev.strip()) <= 40 and re.search(NUM, line)
                and re.match(r"\s*[A-Za-zÇĞİÖŞÜçğıöşü*]", line) and not re.match(r"\s*(genel\s+)?toplam", _lower(line))):
            merged[-1] = prev + " " + line   # two-line group label: "Yurt İçi" + "Bireysel 28.000.000 ..."
        else:
            merged.append(line)
    for line in merged:
        if re.search(r"ki[sş]i|ba[sş]vuru\s+say|yat[ıi]r[ıi]mc[ıi]\s+say", _lower(line)) and not re.search(NUM, line):
            header_hint = line
        nums = re.findall(rf"(?<![\d.,])({NUM})(?![\d.,])%?", line)
        label = re.split(NUM, line, maxsplit=1)[0]
        if len(nums) >= 2 and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{4,}", label):
            rows.append({"label": label, "numbers": nums, "raw": line, "header_hint": header_hint})
    return rows


TOKEN_RE = re.compile(r"%\s*\d+(?:,\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?%?|\d+(?:,\d+)?%?")


def row_counts(raw: str) -> list[float]:
    """Person counts in one allocation-table row. Tables list, per investor group, nominal amounts, percentage
    shares and head counts (applicants and/or investors allocated). Head counts are integers that follow a
    percentage column; if no integer follows a percentage, the integer below 10 million that is not a round
    nominal amount is taken."""
    toks = []
    for t in TOKEN_RE.findall(raw):
        t = t.strip()
        if "%" in t:
            toks.append(("pct", None))
            continue
        v = tr_number(t)
        if v is None:
            continue
        if "," in t:
            toks.append(("pct" if v <= 100 else "dec", v))
        else:
            toks.append(("int", v))
    after_pct = [v for (k0, _), (k1, v) in zip(toks, toks[1:]) if k0 == "pct" and k1 == "int" and v < 10_000_000]
    if after_pct:
        return after_pct
    return [v for k, v in toks if k == "int" and 100 < v < 10_000_000 and not str(int(v)).endswith("000")]


def _person_count(numbers: list[str], header_hint: str = "", raw: str = "") -> float | None:
    """Investors allocated shares (the last head count of the row)."""
    c = row_counts(raw) if raw else []
    return float(c[-1]) if c else None


def _applicant_count(raw: str) -> float | None:
    c = row_counts(raw)
    return float(c[0]) if len(c) >= 2 else None


# ----------------------------------------------------------------------------- sale announcements (tssd)

def parse_sale_announcement(text: str) -> dict[str, Field]:
    t = clean(text)
    out: dict[str, Field] = {}
    v, ev = _search([rf"olmak\s+[uü]zere\s+toplam(?:da)?\s+({NUM}){TL}\s+{NOMINAL}",
                     rf"toplam(?:da)?\s+({NUM}){TL}\s+{NOMINAL}",
                     rf"({NUM}){TL}\s+{NOMINAL}[^.]{{0,80}}halka\s+arz"], t)
    if v:
        out["shares_offered_nominal"] = Field(nominal_number(v), ev, "medium")
    v, ev = _search([rf"sermayesinin\s+({NUM})(?:,00)?\s*TL['’]?(?:den|dan)\s+({NUM})(?:,00)?\s*TL['’]?(?:ye|ya|na|ne)"], t)
    if v:
        m = re.search(rf"sermayesinin\s+({NUM})(?:,00)?\s*TL['’]?(?:den|dan)\s+({NUM})(?:,00)?\s*TL", t, re.I)
        if m:
            out["capital_before"] = Field(nominal_number(m.group(1)), ev, "medium")
            out["capital_after"] = Field(nominal_number(m.group(2)), ev, "medium")
    v, ev = _search([rf"ihra[cç]\s+edilecek\s+(?:olan\s+)?toplam\s+({NUM}){TL}\s+{NOMINAL}",
                     rf"art[ıi]r[ıi]lacak\s+({NUM}){TL}\s+{NOMINAL}"], t)
    if v:
        out["new_shares_nominal"] = Field(nominal_number(v), ev, "medium")
    if "shares_offered_nominal" in out and "new_shares_nominal" in out:
        offered, new = out["shares_offered_nominal"], out["new_shares_nominal"]
        if offered.value is not None and new.value is not None:
            if new.value > offered.value:
                # the offer cannot be smaller than its newly issued part: the matched 'total' was the existing
                # shareholders' part, so the offer is the sum of both (v3 correction)
                out["existing_shares_nominal"] = Field(offered.value, offered.evidence, "low")
                out["shares_offered_nominal"] = Field(offered.value + new.value,
                                                      f"new + existing: {new.evidence} + {offered.evidence}"[:200], "low")
            else:
                out["existing_shares_nominal"] = Field(offered.value - new.value, "offered - new", "medium")
    else:
        existing = re.findall(rf"(?:mevcut\s+ortak|ortaklar[ıi]ndan|pay\s+sahibi)[^.]{{0,120}}?({NUM}){TL}\s+{NOMINAL}", t, re.I)
        if existing:
            vals = [nominal_number(x) for x in dict.fromkeys(existing) if nominal_number(x)]  # the list is often repeated
            out["existing_shares_nominal"] = Field(sum(vals), "; ".join(existing[:4]), "low")
    v, ev = _search([rf"ek\s+sat[ıi][sş][^.]{{0,100}}?({NUM}){TL}\s+{NOMINAL}"], t)
    if v:
        out["additional_sale_nominal"] = Field(nominal_number(v), ev, "low")
    v, ev = _search([rf"({NUM}){TL}['’]?(?:den|dan|'dcn)\s+sat[ıi][sş]a", rf"halka\s+arz\s+fiyat[ıi][^.]{{0,40}}?({NUM})\s*TL",
                     rf"fiyat\s+aral[ıi][gğ][ıi][^.]{{0,60}}?({NUM})\s*TL\s*[-–]\s*({NUM})\s*TL"], t)
    if v:
        out["price"] = Field(tr_number(v), ev, "medium")
    v, ev = _search([rf"fiyat\s+aral[ıi][gğ][ıi][^.]{{0,60}}?({NUM})\s*TL\s*[-–]\s*({NUM})\s*TL"], t)
    if v:
        m = re.search(rf"({NUM})\s*TL\s*[-–]\s*({NUM})\s*TL", ev)
        if m:
            out["price_low"] = Field(tr_number(m.group(1)), ev, "medium")
            out["price_high"] = Field(tr_number(m.group(2)), ev, "medium")
    v, ev = _search([r"(sabit fiyat[^.,;]{0,40}|fiyat aral[ıi][gğ][ıi] ile talep toplama|borsa['’]?da sat[ıi][sş][^.,;]{0,30})"], t)
    if v:
        out["sale_method_text"] = Field(v.strip(), ev, "medium")
    low = _lower(t)
    if re.search(r"fiyat\s+aral", low):
        out["price_range_offer"] = Field(1, "fiyat aralığı", "medium")
    if re.search(r"e[sş]it\s+da[gğ][ıi]t[ıi]m", low):
        out["distribution_equal"] = Field(1, "eşit dağıtım", "medium")
    elif re.search(r"oransal\s+da[gğ][ıi]t[ıi]m", low):
        out["distribution_equal"] = Field(0, "oransal dağıtım", "medium")
    # allocation percentages per group
    for key, pat in GROUP_PATTERNS.items():
        m = re.search(rf"%\s*({NUM})\s*[^.%]{{0,60}}?{pat}|{pat}[^.%]{{0,80}}?%\s*({NUM})", t, re.I)
        if m:
            val = m.group(1) or m.group(2)
            out[f"alloc_pct_{key}"] = Field(tr_number(val), m.group(0)[:160], "low")
    # price stabilisation and lock-up
    m = re.search(r"fiyat\s+istikrar[ıi][^.]{0,200}", t, re.I)
    if m:
        seg = _lower(m.group(0))
        planned = not re.search(r"planlanmamakta|yap[ıi]lmayacak|[oö]ng[oö]r[uü]lmemekte|bulunmamakta", seg)
        days = re.search(r"(\d{1,3})\s*g[uü]n", seg)
        out["price_stabilisation"] = Field(int(planned), m.group(0)[:160], "low")
        if planned and days:
            out["price_stabilisation_days"] = Field(float(days.group(1)), days.group(0), "low")
    m = re.search(r"(\d{1,3})\s*(?:g[uü]n|ay)[^.]{0,80}?satmama\s+taahh[uü]d|satmama\s+taahh[uü]d[uü][^.]{0,120}?(\d{1,3})\s*(g[uü]n|ay)", t, re.I)
    if m:
        out["lockup_text"] = Field(m.group(0)[:160], m.group(0)[:160], "low")
    m = re.search(r"konsorsiyum\s+lideri[^.]{0,120}", t, re.I)
    if m:
        out["consortium_leader_text"] = Field(m.group(0)[:160], m.group(0)[:160], "low")
    return out


# ----------------------------------------------------------------------------- price determination reports

FIN_LINES = {  # line-start label patterns of summary financial tables (OCR tolerant)
    "net_profit": r"^\s*(?:net\s+)?d[oö]nem\s+(?:net\s+)?k[aâ]r[ıi1l!]?\s*(?:[/|I!(]+\s*\(?zarar[ıi]?\)?\)?)?\s*(?:\(TL\))?\s*(?=[-(\d])",
    "revenue": r"^\s*(?:net\s+)?(?:has[ıi1l]lat|sat[ıi1l][sş]\s+gelirleri|net\s+sat[ıi1l][sş]lar)\s*(?:\(TL\))?\s*(?=[-(\d])",
    "equity": r"^\s*(?:toplam\s+)?[oö]zkaynaklar\s*(?:\(TL\))?\s*(?=[-(\d])",
    "total_assets": r"^\s*(?:toplam\s+varl[ıi1l]klar|aktif\s+toplam[ıi]?|toplam\s+aktifler)\s*(?:\(TL\))?\s*(?=[-(\d])",
}
FIN_NUM = r"\(?-?\d{1,3}(?:\.\d{3})+\)?|\(?-?\d+\)?"


def _fin_numbers(line: str) -> list[float]:
    line = re.sub(r"(\d)\s+\.(\d{3})", r"\1.\2", line)      # OCR: "571 .394.385"
    line = re.sub(r"(\d)\.\s+(\d{3})", r"\1.\2", line)      # OCR: "571. 394.385"
    vals = []
    for tok in re.findall(FIN_NUM, line):
        neg = tok.startswith("(") or tok.startswith("-")
        v = tr_number(tok.strip("()-"))
        if v is not None:
            vals.append(-v if neg else v)
    return vals


def parse_price_report(text: str) -> dict[str, Field]:
    """Valuation discount and headline financials from a price determination report. Financial tables list
    periods in columns (oldest first in the reports we checked); the last column is the latest period. Units
    (TL / thousand TL) are not reliable after OCR, so only ratios between lines of the same table are used later."""
    t = text.replace("\xa0", " ")
    out: dict[str, Field] = {}
    m = re.search(rf"%\s*({NUM})\s*(?:oran[ıi]nda\s+)?(?:bir\s+)?halka\s+arz\s+iskonto", t, re.I)
    if m:
        out["valuation_discount_pct"] = Field(tr_number(m.group(1)), m.group(0)[:120], "medium")
    for key, pat in FIN_LINES.items():
        for line in t.splitlines():
            if re.search(r"vergi|da[gğ][ıi]l[ıi]m|k[ıi]r[ıi]l[ıi]m|projeksiyon|tahmin|marj", line, re.I):
                continue
            if re.match(pat, line, re.I):
                nums = _fin_numbers(line[re.match(pat, line, re.I).end():])
                nums = [v for v in nums if abs(v) >= 1000 or v == 0]  # drop years, footnote marks, percentages
                if len(nums) >= 2:
                    out[key] = Field(nums[-1], line.strip()[:160], "low")
                    out[f"{key}_prev"] = Field(nums[-2], line.strip()[:160], "low")
                    break
    return out


# ----------------------------------------------------------------------------- structured KAP pages

def parse_primary_market(page_text: str) -> dict[str, Field]:
    """Borsa Istanbul primary-market announcement ('Payların Borsa Birincil Piyasada Halka Arzı'), a structured page."""
    t = re.sub(r"[ \t]+", " ", page_text)
    out: dict[str, Field] = {}
    m = re.search(rf"Nominal Value \(TL\)\s+({NUM})", t)
    if m:
        out["shares_offered_nominal"] = Field(tr_number(m.group(1)), m.group(0), "high")
    m = re.search(rf"Proportion Of Shares To Be Offered \(%\)\s+({NUM})", t)
    if m:
        out["free_float_pct"] = Field(tr_number(m.group(1)), m.group(0), "high")
    m = re.search(rf"Public Offer Price \(TL\)\s+({NUM})", t)
    if m:
        out["price"] = Field(tr_number(m.group(1)), m.group(0), "high")
    m = re.search(r"Public Offer Type\s+(\S.{2,40}?)\s+\1", t)
    if m:
        out["sale_method_text"] = Field(m.group(1), m.group(0)[:80], "high")
    m = re.search(r"Market To Trade\s+(Yıldız Pazar|Ana Pazar|Alt Pazar|Yakın İzleme Pazarı|Gelişen İşletmeler Pazarı)", t)
    if m:
        out["listing_market"] = Field(m.group(1).strip(), m.group(0)[:80], "high")
    if re.search(r"sabit\s+fiyat", t, re.I):
        out["fixed_price"] = Field(1, "sabit fiyat", "high")
    return out


def to_rows(code: str, kind: str, fields: dict[str, Field]) -> list[dict]:
    return [{"code": code, "doc": kind, "field": k, **f.dict()} for k, f in fields.items()]
