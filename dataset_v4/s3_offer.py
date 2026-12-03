"""Step 3 - offer terms (block O) and the capital needed for the market value.

Each quantity is read from up to four sources and the readings are compared:
  tssd      the sale announcement (mostly a scan; second OCR engine): "sermayesinin A TL'den B TL'ye çıkarılması
            nedeniyle artırılacak N TL nominal değerli ... toplam T TL nominal değerli payların halka arzı";
  sonuc     the result announcement (text), which repeats the same sentence and adds the realised sale;
  birincil  Borsa Istanbul's structured primary-market page (sales on the exchange only);
  bulten    the reference price of the first trading day in the exchange bulletin (the offer price).
Within the sale announcement the identity  B - A = N  (capital increase = new shares) is checked as well.
Status: A = two sources agree (or the identity holds), B = one source, X = sources contradict each other.

Usage:  uv run python dataset_v4/s3_offer.py [--codes A,B] [--show]
Output: data/v4/out/offer_wide.csv, data/v4/out/offer_fields.csv
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import MANUAL, OUT, RAW_KAP, V4, fold, page_text, tr_number  # noqa: E402

_SECOND: dict[str, pd.DataFrame] = {}


def second_reading(name: str) -> pd.DataFrame:
    """A table of the second, independent reading (data/v4/verification/second_reading/), read once."""
    if name not in _SECOND:
        p = V4 / "verification" / "second_reading" / name
        _SECOND[name] = pd.read_csv(p) if p.exists() else pd.DataFrame()
    return _SECOND[name]

AMT = r"(?:(?<![a-z0-9.,])|(?<=[a-z]{4})|(?<=[dt][ea]n))(\d{1,3}(?:\s?[.,]\s?\d{3})+|\d{4,})(?:\s?[,.]\s?(?:\d{2}(?!\d)|-))?"     # nominal amount, optional ",00" / ",-"
PRICE = r"(?<![a-z0-9.,])(\d{1,4}(?:[.,]\d{1,2})?)"
WORDS = r"(?:\s*\([^)\d]{0,160}\))?"
GAP = r"(?:(?!toplam)(?:[^.]|\.\d)){0,160}?"      # to the end of the sentence, dots inside numbers allowed, no further total


def amount(s: str) -> float:
    return float(re.sub(r"[.,\s]", "", s))


def tssd_readings(text: str) -> tuple[dict[str, list[tuple[float, str]]], list[str]]:
    """Candidate values from the opening paragraphs of a sale announcement (the key sentence is printed twice)."""
    t = re.sub(r"\s+", " ", fold(text))
    out: dict[str, list[tuple[float, str]]] = {}
    notes: list[str] = []

    def add(k: str, v: float, m: re.Match) -> None:
        out.setdefault(k, []).append((v, t[max(0, m.start() - 30):m.end() + 30]))

    # the amount in words may stand between the figure and "TL": "200.000.000 (iki yüz milyon) TL'den" (ALTNY)
    for m in re.finditer(rf"{AMT}{WORDS}\s*[.,]?-?\s*tl\s*'?\s*(?:den|dan){WORDS}\s*{AMT}{WORDS}\s*[.,]?-?\s*tl\s*'?\s*(?:ye|ya|na|ne)(?![a-z])", t):
        before, after = amount(m.group(1)), amount(m.group(2))
        ctx = t[max(0, m.start() - 60):m.start()]
        if after > before >= 1e6 and not re.search(r"tavan", ctx):          # not the registered-capital ceiling
            add("capital_before", before, m)
            add("capital_after", after, m)
    for m in re.finditer(rf"(?:art[a-z0-9!]{{1,9}}cak|ihrac\s*ed[a-z]{{2,8}})\s*(?:olan\s*)?(?:toplam\s*)?{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal", t):
        add("new_shares", amount(m.group(1)), m)
    for m in re.finditer(rf"ek satis haric toplam(?:da)?\s*{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal", t):
        add("offered_base", amount(m.group(1)), m)
    for m in re.finditer(rf"ek satis dahil toplam(?:da)?\s*{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal", t):
        add("offered_with_additional", amount(m.group(1)), m)
    for m in re.finditer(rf"ek satisin gerceklesmesi halinde toplam(?:da)?(?: azami)?\s*{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal", t):
        add("offered_with_additional", amount(m.group(1)), m)
    for m in re.finditer(rf"toplam azami\s*{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal", t):
        add("offered_with_additional", amount(m.group(1)), m)
    # "olmak üzere toplam T TL nominal değerli ... payın halka arzına ilişkin duyurudur"
    for m in re.finditer(rf"toplam(?:da)?\s*{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal degerl[a-z]*{GAP}halka\s?arz[a-z]*\s?iliskin", t):
        ctx = t[max(0, m.start() - 60):m.start()]
        if not re.search(r"ek satis dahil|gerceklesmesi halinde|azami", ctx):
            add("offered_base", amount(m.group(1)), m)
    # single block: "... artırılacak N TL nominal değerli payların halka arzına ilişkin duyurudur"
    for m in re.finditer(rf"{AMT}\s*,?-?\s*tl{WORDS}\s*n[o0]m[a-z1!]{{0,3}}nal degerl[a-z]*{GAP}halka\s?arz[a-z]*\s?iliskin (?:duyurudur|izahname)", t):
        ctx = t[max(0, m.start() - 80):m.start()]
        if not re.search(r"toplam|ek satis|azami|halinde", ctx) and "offered_base" not in out:
            add("offered_single", amount(m.group(1)), m)
    for pat in (rf"{PRICE}\s*tl\s*'?\s*(?:den|dan)\s*sat", rf"{PRICE}\s*tl\s*fiyat\s*ile\s*sat", rf"paylar\s*{PRICE}\s*tl\s*'?\s*(?:den|dan)"):
        for m in re.finditer(pat, t):
            v = tr_number(m.group(1))
            if v and 0.5 <= v <= 5000 and not re.search(r"nominal degeri\s*$", t[max(0, m.start() - 20):m.start()]):
                add("price", v, m)
    m = re.search(r"ek satis|ek pay satis|talebin[^.]{0,90}?fazla[\s.]*olmas", t)
    if m:
        out.setdefault("has_additional_sale", []).append((1.0, t[max(0, m.start() - 40):m.end() + 60]))
    # a sale by existing shareholders only is concluded from a positive statement, never from a failed reading
    if (re.search(r"mevcut ortak|mevcut ortag|ortaklar[a-z]* ?(?:ait|sahip)|pay sahib", t)
            and not re.search(r"art[a-z0-9!]{1,9}cak|ihrac\s*ed|sermaye art|tl\s*'?\s*(?:den|dan)[^.]{0,120}tl\s*'?\s*(?:ye|ya)\b", t)):
        out.setdefault("only_existing", []).append((1.0, "no capital increase in the opening paragraphs"))
    if re.search(r"fiyat araligi", t):
        out.setdefault("price_range", []).append((1.0, "fiyat araligi"))
    return out, notes


FTR_CAPITAL = [
    # "Şirket'in mevcut çıkarılmış sermayesi 280.000.000 TL olup" (BOBET), "Çıkarılmış Sermaye 240.000.000 TL" (KZBGY)
    re.compile(rf"(?:mevcut\s*)?(?:cikarilmis|odenmis)\s*sermaye(?:si)?\s*:?\s*{AMT}\s*,?-?\s*tl(?:\s*'?\s*(?:dir|dur)|\s*olup|\s*olan|\s|$)"),
    # "sermayesi 130.000.000 TL olan Şirket'in" (KONKA), "ödenmiş sermayesi 56.000.000 TL olan Şirket" (MAKIM)
    re.compile(rf"sermayesi\s*{AMT}\s*,?-?\s*tl\s*olan\s*(?:sirket|ortaklik)"),
    # the valuation divides the equity value by the paid-in capital (1 Dec 2026): "Başkentgaz ödenmiş sermayesi
    # 700.000.000 / 1 TL nominal değerli pay başına düşen değer 12,73" (BASGZ), "Galata Wind ödenmiş sermaycsi
    # 534.791.458 1 TL nominal dcgerli pay basina" (GWIND, OCR), "nominal sermaye tutarı 67.000.000 pay başına değer" (ARASE)
    re.compile(rf"(?:odenmis|cikarilmis|nominal)\s*sermay\w*(?:\s*tutari)?\s*:?\s*{AMT}\s*,?-?\s*(?:tl)?\s*"
               r"(?:1\s*tl\s*nominal\s*d\w*gerli\s*)?pay\s*basina"),
    # a capital increase made before the offer, past tense: "Şirket'in sermayesi 15,000,000 TL'den 100,000,000 TL'ye
    # arttırılmış olup" (TEZOL); "... artırılmış olacaktır" (after the offer) is not taken
    re.compile(r"sermayesi\s*\d{1,3}(?:\s?[.,]\s?\d{3})+\s*,?-?\s*tl\s*'?\s*(?:den|dan)\s*" + AMT +
               r"\s*,?-?\s*tl\s*'?\s*(?:ye|ya)\s*art+[i1]r[i1]lm[i1][s$](?!\s*olacak)"),
    # the shareholder table before and after the offer ends with its totals, 100 % each: "Toplam 650.000.000 100
    # 650.000.000 100" (KLRHO); the first total is the capital before the offer. Exactly two totals (a table of sales by
    # product, by year, has three or more: AKHAN, MAKIM), and the table is about shareholders (checked in ftr_capital)
    re.compile(rf"toplam\s*{AMT}\s*,?-?\s*%?\s*100(?:[.,]0{{1,2}})?\s*%?\s*\d{{1,3}}(?:\s?[.,]\s?\d{{3}})+\s*(?:[.,]\d{{2}})?\s*,?-?\s*%?\s*100(?:[.,]0{{1,2}})?(?![\d.,])"
               r"(?!(?:[.,]0{1,2})?\s*%?\s*\d{1,3}(?:\s?[.,]\s?\d{3})+)"),
]
SHAREHOLDER_TABLE = re.compile(r"ortak|pay\s*sahib|sermaye\s*pay|ortaklik\s*yapi")
# the prospectus states the issuer's capital in its own sentence (1 Dec 2026, DAPGM: "Şirket'in çıkarılmış sermayesi
# 200.000.000 TL'dir"); "Şirket" is the prospectus' defined term for the issuer, so subsidiaries' capitals do not match
IZ_CAPITAL = re.compile(rf"sirket\W{{0,3}}(?:in|nin)?\s*(?:mevcut\s*)?cikar[i1]lm[i1][s$]\s*sermayesi\s*{AMT}\s*,?-?\s*tl\s*'?\s*(?:dir|dur)")
# the prospectus' table of the shareholders before and after the offer (item "Halka arz sonrası ortaklık yapısı", 1 Dec
# 2026; the review's M7): "TOPLAM A+B 25.000.000 100,00 25.000.000 100,00" (MACKO, izahname_1102736_1.pdf p49). The first
# total is the capital before the offer. Same shape as the price reports' table rule (exactly two totals of 100 %),
# the share groups ("A+B") allowed after "Toplam", and the heading "halka arz öncesi" required above it.
IZ_TABLE = re.compile(rf"toplam\s*(?:\(?[a-e](?:\s*\+\s*[a-e])+\)?\s*)?{AMT}\s*,?-?\s*%?\s*100(?:[.,]0{{1,2}})?\s*%?\s*\d{{1,3}}(?:\s?[.,]\s?\d{{3}})+\s*(?:[.,]\d{{2}})?\s*,?-?\s*%?\s*100(?:[.,]0{{1,2}})?(?![\d.,])"
                      r"(?!(?:[.,]0{1,2})?\s*%?\s*\d{1,3}(?:\s?[.,]\s?\d{3})+)")


def izahname_capital(code: str) -> list[tuple[float, str]]:
    out = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] not in ("izahname", "izahm"):
            continue
        for f, d in docs.file_docs(code, disc):
            for k, p in enumerate(d["pages"]):
                t = re.sub(r"\s+", " ", fold(page_text(p)))
                if disc["kind"] == "izahname" and k < 60:
                    for m in IZ_CAPITAL.finditer(t):
                        ctx = t[max(0, m.start() - 70):m.start()]
                        if re.search(r"halka\s*arz\s*sonra|arz\s*sonrasi|sonrasinda|olacak", ctx + t[m.end():m.end() + 25]):
                            continue
                        v = amount(m.group(1))
                        if v >= 1e6:
                            out.append((v, f"[{f['file']} p{p['n']}] " + t[max(0, m.start() - 40):m.end() + 30]))
                for m in IZ_TABLE.finditer(t):
                    before = t[max(0, m.start() - 1500):m.start()]
                    if (not re.search(r"halka\s*arz\w*\s*oncesi", before) or not SHAREHOLDER_TABLE.search(before[-900:])
                            or re.search(r"dolayl", before[-400:])):
                        continue
                    v = amount(m.group(1))
                    if v >= 1e6:
                        out.append((v, f"[table] [{f['file']} p{p['n']}] " + t[max(0, m.start() - 40):m.end() + 10]))
    return out


def ftr_capital(code: str) -> list[tuple[float, str]]:
    """Paid-in capital before the offer as the price report states it in a sentence or its summary box. The
    balance-sheet line "ödenmiş sermaye" is not used: it is dated, and a bonus issue right before the offer makes it
    stale. The registered-capital ceiling and amounts said to be after the offer are left out."""
    out = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != "ftr":
            continue
        for f, d in docs.file_docs(code, disc):
            for p in d["pages"]:
                t = re.sub(r"\s+", " ", fold(page_text(p)))
                for k_pat, pat in enumerate(FTR_CAPITAL):
                    if k_pat < 2 and p["n"] > 40:
                        continue                     # the sentences stand in the first part; the valuation comes late
                    for m in pat.finditer(t):
                        ctx = t[max(0, m.start() - 70):m.start()]
                        if re.search(r"kayitli|tavan|halka\s*arz\s*sonra|arz\s*sonrasi|sonrasinda|artirilacak|ulasacak", ctx + m.group(0)):
                            continue
                        if k_pat == 0 and re.match(r"[^.]{0,12}?(nakden|art[i1]r[i1]l|azalt[i1]l|bedelsiz)", t[m.end():m.end() + 40]):
                            continue     # the amount of an increase, not the capital (SVGYO: "... sermayesi 28.875.628,04 TL nakden artırılmış")
                        if k_pat == 4 and (not SHAREHOLDER_TABLE.search(t[max(0, m.start() - 600):m.start()])
                                           or re.search(r"dolayl", t[max(0, m.start() - 300):m.start()])):
                            continue
                        v = amount(m.group(1))
                        if v >= 1e6:
                            out.append((v, ("[table] " if k_pat == 4 else "") + f"[{f['file']} p{p['n']}] " + t[max(0, m.start() - 40):m.end() + 30]))
    # the shareholder tables of the parents ("dolaylı pay sahipliği", KLYPV: Tablo 4, 5, 7) end in the same way: a
    # table total is used only when the report states the capital nowhere else
    main = [x for x in out if not x[1].startswith("[table]")]
    return main if main else out


def ftr_structure(code: str) -> dict[str, list[tuple[float, str]]]:
    """The offer structure box of a price report: "Halka arz yapısı: Ortak satışı: 60.000.000 TL nominal değerli pay;
    Ek satış: 12.000.000 ..." (KZBGY), "Sermaye artırımı: 25.000.000 TL". Read within 300 characters after the heading."""
    out: dict[str, list[tuple[float, str]]] = {}
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != "ftr":
            continue
        for f, d in docs.file_docs(code, disc):
            for p in d["pages"][:40]:
                t = re.sub(r"\s+", " ", fold(page_text(p)))
                for h in re.finditer(r"halka\s*arz\s*yapis[il1]", t):
                    box = t[h.end():h.end() + 300]
                    q = f"[{f['file']} p{p['n']}] " + t[h.start():h.end() + 160]
                    for key, pat in (("existing", r"ortak\s*satis[il1]?\s*:?\s*"), ("new", r"sermaye\s*artirim[il1]?\s*:?\s*")):
                        m = re.search(pat + AMT + r"\s*,?-?\s*tl", box)
                        if m and amount(m.group(1)) >= 1e5:
                            out.setdefault(key, []).append((amount(m.group(1)), q))
                    if re.search(r"ortak\s*satis", box) and not re.search(r"sermaye\s*artirim", box):
                        out.setdefault("only_existing", []).append((1.0, q))
    return out


def birincil_readings(code: str) -> dict[str, tuple[float, str]]:
    out: dict[str, tuple[float, str]] = {}
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != "birincil":
            continue
        p = RAW_KAP / code / f"birincil_{disc['index']}.txt"
        if not p.exists():
            continue
        t = re.sub(r"[ \t]+", " ", p.read_text(encoding="utf-8"))
        for key, pat in (("offered_base", r"Nominal Value \(TL\)\s+([\d.,]+)"), ("free_float_pct", r"Proportion Of Shares To Be Offered \(%\)\s+([\d.,]+)"),
                         ("price", r"Public Offer Price \(TL\)\s+([\d.,]+)")):
            m = re.search(pat, t)
            if m and tr_number(m.group(1)) is not None:
                out[key] = (tr_number(m.group(1)), m.group(0)[:80])
    return out


def settle(readings: list[tuple[str, float, str]], rel: float = 1e-4) -> tuple[float | None, str, str]:
    """(value, status, sources) from (source, value, quote) readings: the value supported by most sources."""
    if not readings:
        return None, "", ""
    groups: list[list[tuple[str, float, str]]] = []
    for r in readings:
        for g in groups:
            if abs(g[0][1] - r[1]) <= rel * max(abs(r[1]), 1e-9):
                g.append(r)
                break
        else:
            groups.append([r])
    groups.sort(key=lambda g: (-len({x[0] for x in g}), -len(g)))
    best = groups[0]
    srcs = sorted({x[0] for x in best})
    if len(srcs) >= 2:
        return best[0][1], "A", "+".join(srcs)
    if len(groups) == 1:
        return best[0][1], ("A" if len(best) >= 2 and best[0][0] == "tssd" else "B"), "+".join(srcs)
    if len(groups) >= 2 and len({x[0] for g in groups for x in g}) == 1 and len(best) > len(groups[1]):
        return best[0][1], "B", "+".join(srcs)          # one source, printed several times, one misread copy
    return None, "X", " | ".join(f"{g[0][0]}={g[0][1]:g}" for g in groups)


def one_ipo(u: pd.Series, res: pd.Series | None) -> tuple[dict, list[dict]]:
    code = u.code
    rec: dict = {"code": code}
    notes: list[str] = []
    R: dict[str, list[tuple[str, float, str]]] = {}

    def add(field: str, src: str, v, q: str = "") -> None:
        if v is not None and pd.notna(v):
            R.setdefault(field, []).append((src, float(v), q))

    tssd_main = ""
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != "tssd":
            continue
        for f, d in docs.file_docs(code, disc):
            tssd_main = d["pages"][0]["main"]
            got, _ = tssd_readings("\n".join(page_text(p) for p in d["pages"][:3]))
            for k, vals in got.items():
                # a number printed twice in one document counts once per distinct value
                for v in sorted({x[0] for x in vals}):
                    q = next(x[1] for x in vals if x[0] == v)
                    add(k, "tssd", v, q)
                    if sum(x[0] == v for x in vals) >= 2:
                        add(k + "__twice", "tssd", v, q)
    rec["tssd_reading"] = tssd_main
    cover_read = False
    if not tssd_main:
        # no sale announcement on KAP (BOBET, EGEGY, EKIM; 1 Dec 2026): the prospectus' cover opens with the same
        # sentence ("Ortaklığımızın çıkarılmış sermayesinin 280.000.000 TL'den 380.000.000 TL'ye çıkarılması nedeniyle
        # artırılacak 100.000.000 TL nominal değerli ... ve mevcut ortaklardan ... 14.000.000 TL ..."); it is read the
        # same way, as source "izkapak"
        for disc in docs.index(code)["disclosures"]:
            if disc["kind"] != "izahname":
                continue
            for f, d in docs.file_docs(code, disc):
                # the cover page; the next page too when the sentence runs on to it (KIMMR, CEMZY) - page 2 is otherwise
                # the forward-looking statements, whose words would spoil the reading (KTSKR)
                got, _ = tssd_readings(page_text(d["pages"][0]))
                if not any(k in got for k in ("capital_before", "new_shares", "offered_base", "offered_single")):
                    got, _ = tssd_readings("\n".join(page_text(p) for p in d["pages"][:2]))
                for k, vals in got.items():
                    for v in sorted({x[0] for x in vals}):
                        add(k, "izkapak", v, next(x[1] for x in vals if x[0] == v))
                if got:
                    cover_read = True
                    notes.append("no sale announcement: the opening sentence of the prospectus cover is read in its place")
            break
    for k, (v, q) in birincil_readings(code).items():
        add(k, "birincil", v, q)
    if pd.notna(u.get("ipo_price")):
        add("price", "bulten", u.ipo_price, "reference price of the first trading day")
    if res is not None:
        for k_res, k in (("price", "price"), ("capital_before", "capital_before"), ("capital_after", "capital_after"),
                         ("new_shares_nominal", "new_shares")):
            add(k, "sonuc", res.get(k_res), "result announcement")
    # the price report states the capital before the offer (1 Dec 2026): a third source; one value per document
    fc = {}
    for v, q in ftr_capital(code):
        fc.setdefault(v, q)
    if len(fc) == 1:
        v, q = next(iter(fc.items()))
        add("capital_before", "ftr", v, q)
    elif len(fc) > 1:
        notes.append("price report states several capital amounts (" + ", ".join(f"{v:,.0f}" for v in sorted(fc)) + "): not used")
    ic = {}
    for v, q in izahname_capital(code):
        ic.setdefault(v, q)
    if len(ic) == 1:
        v, q = next(iter(ic.items()))
        add("capital_before", "izahname", v, q)
    elif len(ic) > 1:
        notes.append("prospectus states several capital amounts (" + ", ".join(f"{v:,.0f}" for v in sorted(ic)) + "): not used")
    # identity inside the sale announcement: after - before = new shares
    tb = [x[1] for x in R.get("capital_before", []) if x[0] in ("tssd", "izkapak")]
    ta = [x[1] for x in R.get("capital_after", []) if x[0] in ("tssd", "izkapak")]
    tn = [x[1] for x in R.get("new_shares", []) if x[0] in ("tssd", "izkapak")]
    ident = [(b, a, n) for b in tb for a in ta for n in tn if abs((a - b) - n) < 0.5]
    if ident:
        b, a, n = ident[0]
        for k, v in (("capital_before", b), ("capital_after", a), ("new_shares", n)):
            add(k, "identity", v, f"{a:,.0f} - {b:,.0f} = {n:,.0f}")
    if not ident and tb and ta and not tn:
        pairs = sorted({(b, a) for b in tb for a in ta if a > b})
        if len(pairs) == 1:
            add("new_shares", "tssd", pairs[0][1] - pairs[0][0], "capital after - capital before")
    if not R.get("new_shares"):
        # no sale announcement reading at all: the capital sentence of the result announcement gives the increase
        sb = sorted({x[1] for x in R.get("capital_before", [])})
        sa = sorted({x[1] for x in R.get("capital_after", [])})
        if len(sb) == 1 and len(sa) == 1 and sa[0] > sb[0]:
            add("new_shares", "sonuc", sa[0] - sb[0], "capital after - capital before (result announcement)")
    ev: list[dict] = []

    def put(field: str, rel: float = 1e-4, prefer: str | None = None) -> float | None:
        v, st, src = settle(R.get(field, []), rel)
        twice = sorted({x[1] for x in R.get(field + "__twice", [])})
        pv0 = sorted({x[1] for x in R.get(field, []) if x[0] == prefer}) if prefer else []
        if st == "X" and prefer == "sonuc" and len(twice) == 1 and len(pv0) == 1 and twice[0] > pv0[0] * 1.0001:
            # the sale announcement states the same larger amount twice: the offer was cut or not sold in full
            # afterwards. What was announced before the sale is the t0 value.
            notes.append(f"{field}: sale announcement {twice[0]:,.0f} (printed twice), result announcement {pv0[0]:,.0f}: "
                         f"the announced amount is kept; the realised sale was smaller")
            v, st, src = twice[0], "B", "tssd"
        elif st == "X" and prefer and not any(x[0] == "birincil" for x in R[field]):
            pv = sorted({x[1] for x in R[field] if x[0] == prefer})
            if len(pv) == 1:      # the text-layer source, itself checked by its column sum, decides against an OCR reading
                notes.append(f"{field}: {src}; the {prefer} value is kept")
                v, st, src = pv[0], "B", prefer
        if st:
            rec[field], rec[field + "__st"], rec[field + "__src"] = v, st, src
            for s, val, q in R.get(field, []):
                ev.append({"code": code, "field": field, "value": val, "status": st, "source": s, "quote": q})
            if st == "X":
                notes.append(f"{field}: {src}")
        return v

    price = put("price", 2e-3, prefer="bulten")
    # the bulletin's base price of the first day is the offer price rounded to the price tick (LILAK 37,39 -> 37,40,
    # Astra's check of 2 Dec 2026): where the offer documents agree on one price within half a per cent of it, the
    # documents' price is the offer price
    doc_p = sorted({round(x[1], 4) for x in R.get("price", []) if x[0] != "bulten"})
    if price and len(doc_p) == 1 and doc_p[0] != round(price, 4) and abs(doc_p[0] - price) <= 0.005 * price:
        notes.append(f"price: bulletin base price {price:.2f} is the offer price {doc_p[0]:.2f} rounded to the price tick; the documents' price is used")
        price = rec["price"] = doc_p[0]
    cb, ca, new = put("capital_before"), put("capital_after"), put("new_shares")
    # manual entries with document and page (data/manual/offer_manual.csv: code, field, value, document, page, note), only
    # for a field the readers left empty; status M (1 Dec 2026: MACKO, whose capital the OCR prints only inside
    # interleaved columns)
    man_p = MANUAL / "offer_manual.csv"
    if man_p.exists():
        for x in pd.read_csv(man_p).itertuples():
            if x.code == code and x.field == "price":       # a correction checked on the page (overrides the readers)
                price = rec["price"] = float(x.value)
                rec["price__st"], rec["price__src"] = "M", f"manual: {x.document} p{x.page}"
                notes.append(f"price {float(x.value):.2f}: manual entry ({x.document} p{x.page}: {x.note})")
                continue
            # override = 1: a checked correction of a value the readers did read (2 Dec 2026: capital with kuruş, MTRKS)
            ovr = str(getattr(x, "override", "")).strip() in ("1", "1.0", "True")
            if x.code == code and x.field in ("capital_before", "capital_after", "new_shares") and (rec.get(x.field) is None or ovr):
                rec[x.field], rec[x.field + "__st"], rec[x.field + "__src"] = float(x.value), "M", f"manual: {x.document} p{x.page}"
                notes.append(f"{x.field} {float(x.value):,.0f}: manual entry ({x.document} p{x.page}: {x.note})")
                cb = rec["capital_before"] if x.field == "capital_before" else cb
                ca = rec["capital_after"] if x.field == "capital_after" else ca
                new = rec["new_shares"] if x.field == "new_shares" else new
    # shares offered without the additional sale
    for src, v, q in R.get("offered_single", []):
        add("offered_base", src, v, q)
    sonuc_ok = False
    if res is not None:
        pl, ds, size = res.get("nom_planned_total"), res.get("nom_dist_total"), res.get("offer_size_tl")
        have = lambda x: x is not None and pd.notna(x)                      # noqa: E731
        in_tl = bool(price and have(size) and have(ds) and abs(ds - size) <= 0.002 * size and price > 1.5)
        if in_tl:
            notes.append("result table written in TL at the offer price: divided by the price")
        conv = (lambda x: x / price) if in_tl else (lambda x: x)            # noqa: E731
        if have(pl):
            add("offered_base", "sonuc", conv(pl), "planned allocation total of the result table")
            sonuc_ok = res.get("nom_planned_total__st") == "A"
        elif have(ds) and any(abs(conv(ds) - x[1]) <= 1e-4 * x[1] for x in R.get("offered_base", [])):
            add("offered_base", "sonuc", conv(ds), "distributed total of the result table (equal to the offer document)")
        elif have(ds) and not R.get("offered_base"):
            # no offer document gives the amount: the distributed total stands in (equal to the offer unless the
            # sale was incomplete or an additional sale was made); marked in the notes
            add("offered_base", "sonuc", conv(ds), "distributed total of the result table (no planned total, no offer document reading)")
            notes.append("offered shares taken from the distributed total of the result announcement")
        if have(ds):
            rec["sold_nominal"] = conv(ds)               # realised sale, additional sale included (t1 information)
        if have(size):
            rec["sold_tl"] = size
        elif price and have(ds):
            rec["sold_tl"] = price * conv(ds)
    # the sale announcement and the result table give different totals (12 IPOs, 1 Dec 2026; the review found SEGMN's
    # existing-shareholder part lost to the result table, which is t1 information). The offer is new + existing shares;
    # the new shares are known from the announcement's capital identity. One of five cases settles it, else withheld:
    #   announcement < new shares                   -> it read a part only (KOTON 4,050,000 of 136,600,000): result
    #   result = new shares < announcement           -> the result table lacks the existing part (SEGMN, AKFIS): announcement
    #   result = announcement x 1.10 ... 1.30        -> the result counts the additional sale (BORLS): announcement
    #   announcement = new shares < result           -> it read the new part only (EKIM, LMKDC): result
    #   result = announcement + new shares           -> it read the existing part only (OYYAT): result
    tv = sorted({x[1] for x in R.get("offered_base", []) if x[0] in ("tssd", "izkapak")})
    sv = sorted({x[1] for x in R.get("offered_base", []) if x[0] == "sonuc"})
    if len(tv) == 1 and len(sv) == 1 and new is not None and abs(tv[0] - sv[0]) > 1e-4 * sv[0]:
        t, s = tv[0], sv[0]
        eq = lambda x, y: abs(x - y) <= max(0.5, 1e-6 * y)                       # noqa: E731
        if t < new - 0.5 or (eq(t, new) and s > new) or eq(s, t + new):
            keep = "sonuc"
        elif (eq(s, new) and t > new) or any(eq(s, t * r) for r in (1.10, 1.15, 1.20, 1.25, 1.30)):
            keep = "tssd"
        else:
            keep = ""
        if keep:
            R["offered_base"] = [x for x in R["offered_base"] if (x[0] == "sonuc") == (keep == "sonuc")]
            notes.append(f"offered shares: sale announcement {t:,.0f}, result table {s:,.0f}, new shares {new:,.0f}: "
                         f"the {'result table' if keep == 'sonuc' else 'sale announcement'} is kept")
        else:
            R["offered_base"] = [x for x in R["offered_base"] if x[0] not in ("tssd", "izkapak", "sonuc")]
            notes.append(f"offered shares: sale announcement {t:,.0f} and result table {s:,.0f} disagree: withheld")
        sonuc_ok = False
    base = put("offered_base", prefer="sonuc" if sonuc_ok else None)
    put("offered_with_additional")
    put("free_float_pct", 5e-3)
    # checked corrections of the offered shares and of the additional-sale flag (offer_manual.csv, override = 1; 3 Dec
    # 2026: the result table's planned column included the additional sale for ARMGD and MEGMT; the sale announcement's
    # phrase "ek satış dahil" set the flag for EMPAE, whose prospectus item 25.2.5 says no additional sale is planned)
    add_flag = None
    if man_p.exists():
        for x in pd.read_csv(man_p).itertuples():
            if x.code != code:
                continue
            if x.field == "offered_base":
                notes.append(f"offered shares {float(x.value):,.0f}: manual entry, replaces {base or 0:,.0f} ({x.document} p{x.page})")
                base = rec["offered_base"] = float(x.value)
                rec["offered_base__st"], rec["offered_base__src"] = "M", f"manual: {x.document} p{x.page}"
            elif x.field == "has_additional_sale":
                add_flag = (float(x.value), f"manual: {x.document} p{x.page}")
    # the second, independent reading of 3 Dec 2026 (data/v4/verification/second_reading/): a single reading that it
    # read alike in a t0 document becomes A
    sec_b = second_reading("offered_base_check.csv")
    if rec.get("offered_base__st") == "B" and base is not None and not sec_b.empty:
        hit = sec_b[(sec_b.code == code) & (sec_b.verdict == "SAME") & (abs(sec_b.t0_value - base) < 0.5)]
        if len(hit):
            rec["offered_base__st"] = "A"
            rec["offered_base__src"] = f"{rec.get('offered_base__src')}+second reading ({hit.document.iloc[0]} p{hit.page.iloc[0]})"
    # the opening sentence names the additional sale and a price range when there is one; the prospectus cover's sentence
    # stands in for a missing sale announcement (1 Dec 2026)
    rec["has_additional_sale"] = 1.0 if R.get("has_additional_sale") else (0.0 if (tssd_main or cover_read) else None)
    rec["has_additional_sale__st"] = "B" if rec["has_additional_sale"] is not None else None
    if add_flag is not None:
        notes.append(f"additional sale flag {add_flag[0]:.0f}: manual entry, replaces {rec['has_additional_sale']} ({add_flag[1]})")
        rec["has_additional_sale"], rec["has_additional_sale__st"] = add_flag[0], "M"
    else:
        sec_a = second_reading("additional_sale_check.csv")
        if rec["has_additional_sale"] is not None and not sec_a.empty:
            want = "CONFIRMED_1" if rec["has_additional_sale"] == 1 else "CONFIRMED_0"
            if ((sec_a.code == code) & (sec_a.verdict == want)).any():
                rec["has_additional_sale__st"] = "A"
    rec["price_range"] = 1.0 if R.get("price_range") else (0.0 if (tssd_main or cover_read) else None)
    # derived quantities
    if base and new is not None and new <= base + 0.5:
        rec["existing_shares"] = base - new
    elif base and new is None and not any(x[0] in ("tssd", "izkapak") for x in R.get("capital_before", [])) and R.get("only_existing"):
        # (the sale announcement itself prints no capital increase; a capital figure from the price report or the
        # result announcement does not change that)
        rec["existing_shares"] = base
        notes.append("the sale announcement names selling shareholders and no capital increase: all offered shares are existing shares")
    elif base and new is None and (fs := ftr_structure(code)):
        # the sale announcement does not tell (or is missing): the offer-structure box of the price report (1 Dec 2026)
        ex = sorted({v for v, _ in fs.get("existing", [])})
        nw = sorted({v for v, _ in fs.get("new", [])})
        if len(nw) == 1 and nw[0] <= base + 0.5:
            new = nw[0]
            rec["new_shares"], rec["new_shares__st"], rec["new_shares__src"] = new, "B", "ftr: offer structure box"
            rec["existing_shares"] = base - new
            notes.append(f"new shares {new:,.0f} from the price report's offer structure box")
        elif fs.get("only_existing") and len(ex) == 1 and abs(ex[0] - base) < 0.5:
            rec["existing_shares"] = base
            notes.append("price report's offer structure box: sale by existing shareholders only (no capital increase)")
    elif base and new is None:
        notes.append("capital increase not readable in the offer documents: the split between new and existing shares is unknown")
    if base and new is not None and new > base + 0.5:
        notes.append(f"new shares {new:,.0f} exceed the offered shares {base:,.0f}")
    ffp = rec.get("free_float_pct")
    if ca is None and base and ffp and 0 < ffp <= 100:
        ca = round(base / (ffp / 100))
        rec["capital_after"], rec["capital_after__st"], rec["capital_after__src"] = ca, "B", "birincil: shares offered / proportion offered"
        notes.append(f"capital after the offer derived from the exchange page: {base:,.0f} / {ffp:g}%")
        if cb is None and new is not None:
            cb = ca - new
            rec["capital_before"], rec["capital_before__st"], rec["capital_before__src"] = cb, "B", "derived"
        elif cb is None and rec.get("existing_shares") is not None and abs(rec["existing_shares"] - base) < 0.5:
            cb = ca
            rec["capital_before"], rec["capital_before__st"], rec["capital_before__src"] = cb, "B", "derived (no capital increase)"
    if ca is None and cb is not None and new is not None:
        rec["capital_after"], rec["capital_after__st"], rec["capital_after__src"] = cb + new, rec.get("new_shares__st", "B"), "before+new"
        ca = cb + new
    elif ca is None and cb is not None and new is None and base and rec.get("existing_shares") is not None and abs(rec["existing_shares"] - base) < 0.5:
        # a sale by existing shareholders only (stated, see "only_existing"): no new shares, the capital stays the same
        rec["capital_after"], rec["capital_after__st"], rec["capital_after__src"] = cb, rec.get("capital_before__st", "B"), "before (no capital increase)"
        ca = cb
    if price and base:
        rec["offer_size_tl"] = price * base
    if base and ca:
        rec["free_float"] = base / ca
        ff = rec.get("free_float_pct")
        if ff and abs(100 * base / ca - ff) > 0.6:
            notes.append(f"free float {100 * base / ca:.2f}% from shares/capital, {ff:.2f}% on the exchange page")
    if price and ca:
        rec["mcap_tl"] = price * ca                      # market value at the offer price, after the capital increase
    if price and cb:
        rec["mcap_pre_tl"] = price * cb
    rec["notes"] = " | ".join(notes)
    return rec, ev


def run(codes: list[str] | None = None, show: bool = False) -> pd.DataFrame:
    uni = docs.universe()
    res = pd.read_csv(OUT / "results_wide.csv").set_index("code") if (OUT / "results_wide.csv").exists() else None
    if codes:
        uni = uni[uni.code.isin(codes)]
    recs, evs = [], []
    for _, u in uni.iterrows():
        rec, ev = one_ipo(u, res.loc[u.code] if res is not None and u.code in res.index else None)
        recs.append(rec)
        evs += ev
        if show:
            print({k: v for k, v in rec.items() if not k.endswith("__src")})
    wide = pd.DataFrame(recs)
    if not codes:
        wide.to_csv(OUT / "offer_wide.csv", index=False, encoding="utf-8")
        pd.DataFrame(evs).to_csv(OUT / "offer_fields.csv", index=False, encoding="utf-8")
    return wide


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    wide = run(args.codes.split(",") if args.codes else None, args.show)
    n = len(wide)
    for f in ("price", "offered_base", "capital_before", "capital_after", "new_shares"):
        st = wide[f + "__st"].fillna("-") if f + "__st" in wide else pd.Series("-", index=wide.index)
        print(f"{f:16s} value {wide[f].notna().sum() if f in wide else 0:3d}/{n}  A {int((st == 'A').sum()):3d}  B {int((st == 'B').sum()):3d}  X {int((st == 'X').sum()):3d}  none {int((st == '-').sum()):3d}")
    for f in ("existing_shares", "offer_size_tl", "free_float", "mcap_tl", "has_additional_sale"):
        print(f"{f:16s} value {wide[f].notna().sum() if f in wide else 0:3d}/{n}")


if __name__ == "__main__":
    main()
