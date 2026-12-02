"""Step 2 - result announcements ("Halka Arz Sonuçları") -> demand fields and realised offer facts.

Every field is read in up to three independent ways and the readings are compared:
  table      the allocation table (rows = investor groups, columns found by position);
  narrative  the sentences of the announcement ("toplam 2.118.379 yatırımcıya dağıtım gerçekleştirilmiştir");
  form       the structured KAP form used since 2026 ("HALKA ARZA KATILAN TOPLAM YATIRIMCI SAYISI").
Status of a field:  A = two readings agree, or the table column adds up to its total row;
                    B = one reading only;   X = readings contradict each other (value withheld, listed as a problem).

How the table is read. A percentage column closes a section; the sections are planned allocation (P), demand (T)
and distribution (D). Inside a section a head count and a nominal amount are told apart by a fact, not by the
header wording: every investor asks for and receives at least one share of 1 TL nominal, so the head count is
the smaller of the two totals.

Usage:  uv run python dataset_v4/s2_results.py [--codes A,B] [--show]
Output: data/v4/out/results_fields.csv (long, with evidence), data/v4/out/results_wide.csv
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import OUT, fold, page_text, tr_number  # noqa: E402
from dataset_v4.tables import Row, assign_columns, header_words, page_rows, text_rows  # noqa: E402

FOREIGN = r"(?:yurt\s*disi|yabanci)"
GROUPS = [  # first match wins: "Yüksek Başvurulu Bireysel" is not the ordinary retail tranche
    ("total", r"^(genel\s+)?toplam\b"),
    ("retail_high", r"yuksek\s+(basvuru|talep|tutarli)"),
    ("employees", r"calisan|personel"),
    ("retail_for", FOREIGN + r"[^0-9]{0,25}(bireysel|gercek)"),
    ("inst_for", FOREIGN + r"[^0-9]{0,25}kurumsal"),
    ("legal_for", FOREIGN + r"[^0-9]{0,25}tuzel"),
    ("inst_dom", r"kurumsal"),
    ("legal_dom", r"tuzel"),
    ("retail", r"bireysel|gercek"),
]
INT = r"(\d{1,3}(?:[.,]\d{3})+|\d+)"
DEC = r"(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?)"


@dataclass
class Reading:
    field: str
    value: float
    how: str            # table | narrative | form | computed
    quote: str
    doc: str
    page: int


def classify(label: str) -> str | None:
    for g, pat in GROUPS:
        if re.search(pat, label):
            return g
    return None


def is_table_row(r: Row) -> bool:
    """A label of at most seven words followed by numbers, with hardly any words after the first number."""
    if not r.nums:
        return False
    first = next(k for k, t in enumerate(r.toks) if t.is_num)
    words_after = [t for t in r.toks[first:] if not t.is_num and re.search(r"[a-zA-ZçğıöşüÇĞİÖŞÜ]{3,}", t.raw)]
    return first <= 7 and len(words_after) <= 1


HEAD_RE = re.compile(r"^(yurt\s*ici|yurtici|yurt\s*disi|yurtdisi|yabanci)\s+yatirimci(lar)?\b")
SUB_WORD = r"bireysel|kurumsal|gercek|tuzel"
FOREIGN_START = re.compile(r"^(yurt\s*disi|yurtdisi|yabanci)")


def labelled_rows(rows: list[Row]) -> list[tuple[Row, str, str | None]]:
    """(row, extended label, group) for table rows.

    * A group label wrapped over several lines ("Yurt İçi" / "Bireysel 166.800.000 ..." / "Yatırımcılar") is put
      together from the short label-only lines nearest to the row.
    * Nested tables: a heading or sub-total row "Yurt İçi Yatırımcı" / "Yurt Dışı Yatırımcı" (with or without
      numbers) sets the context of the sub-items below it ("Bireysel Yatırımcı", "- Gerçek Kişi"); sub-total rows
      themselves are left out, their sub-items carry the detail and the total row the sum."""
    cand = [i for i, r in enumerate(rows) if is_table_row(r)]

    def clean(label: str) -> str:
        return label.lstrip("-•*· ").strip()

    def is_head(label: str) -> bool:
        return bool(HEAD_RE.match(label)) and not re.search(SUB_WORD, label)

    extra: dict[int, list[tuple[float, str]]] = {i: [] for i in cand}
    events: list[tuple[float, str, object]] = [(rows[i].y, "row", i) for i in cand]
    for r in rows:
        if r.nums or not (1 <= len(r.toks) <= 4):
            continue
        text = clean(fold(r.raw))
        if is_head(text):
            events.append((r.y, "head", text))
            continue
        best = None
        for i in cand:
            t = rows[i]
            if abs(t.y - r.y) <= 30 and r.toks[-1].x1 <= t.nums[0].x0 + 4:
                if best is None or abs(t.y - r.y) < abs(rows[best].y - r.y):
                    best = i
        if best is not None:
            extra[best].append((r.y, text))
    out = []
    ctx = None
    ordered = sorted(events, key=lambda e: e[0])
    row_labels = [(k, clean(rows[x].label)) for k, (_, kind, x) in enumerate(ordered) if kind == "row"]   # type: ignore[index]

    def next_row_label(k: int) -> str:
        return next((lab for kk, lab in row_labels if kk > k), "")

    last_explicit = None       # "dom" / "for" of the last row that named its origin itself
    for k, (y, kind, x) in enumerate(ordered):
        if kind == "head":
            ctx = "for" if FOREIGN_START.match(str(x)) else "dom"
            continue
        r = rows[x]                                   # type: ignore[index]
        own_label = clean(r.label)
        ext = " ".join([t for yy, t in sorted(extra[x]) if yy < r.y] + [own_label] + [t for yy, t in sorted(extra[x]) if yy > r.y]).strip()
        bare = bool(re.fullmatch(r"(yurt\s*ici|yurtici|yurt\s*disi|yurtdisi|yabanci)(\s+yatirimci(lar)?)?\W*", own_label))
        if bare and classify(ext) is None:
            nxt = next_row_label(k)
            if nxt and not re.search(r"yurt|yabanci|toplam", nxt):
                ctx = "for" if FOREIGN_START.match(own_label) else "dom"      # sub-total: its sub-items follow
                continue
            # a group of its own: all domestic investors that are not institutions / all foreign investors
            out.append((r, own_label, "foreign_all" if FOREIGN_START.match(own_label) else "retail"))
            continue
        own = classify(own_label)
        if own == "total":
            ctx = None
            out.append((r, own_label, own))
            continue
        if re.search(r"yurt|yabanci", ext):
            last_explicit = "for" if re.search(r"yurt\s*disi|yurtdisi|yabanci", ext) else "dom"
        elif re.fullmatch(r"(tuzel|gercek|kurumsal|bireysel)(\s+kisi(ler)?)?\W*", own_label) and ctx is None and last_explicit == "for":
            ext = "yurt disi " + ext                  # "Yurt Dışı Gerçek" / "Tüzel": the second line continues the first
        if ctx == "for" and not re.search(r"yurt|yabanci", ext):
            ext = "yurt disi " + ext
        # "Yurt Dışı" / "Kurumsal 55.600.000 ..." : the wrapped words decide between the domestic and the foreign group
        out.append((r, ext, classify(ext) or own))
    return out


def segments(lab: list[tuple[Row, str, str | None]]) -> list[list[tuple[Row, str]]]:
    """Tables: runs of group rows; a run ends at its total row or when a group repeats."""
    segs, cur, seen = [], [], set()
    last_y = None
    for r, ext, g in lab:
        if g is None:
            # an unlabelled numeric row inside a table (e.g. "Diğer") is kept so that the sums can be checked
            if cur and last_y is not None and r.y - last_y < 45 and len(r.nums) >= 2 and "total" not in seen:
                cur.append((r, f"other{len(cur)}"))
                last_y = r.y
            continue
        if cur and (g in seen or "total" in seen or (last_y is not None and r.y - last_y > 90)):
            segs.append(cur)
            cur, seen = [], set()
        cur.append((r, g))
        seen.add(g)
        last_y = r.y
    if cur:
        segs.append(cur)
    return [s for s in segs if sum(not g.startswith("other") for _, g in s) >= 2]


COUNT_H = r"sayi|kisi|yatirimci adedi|basvuru adedi|hesap"
AMOUNT_H = r"nominal|tutar|pay adedi|adet pay|\blot\b|deger|\btl\b|miktar|pay sayisi"


def analyse(seg: list[tuple[Row, str]], rows: list[Row]) -> tuple[dict, list[str]]:
    """Roles of the columns of one table. Returns {(role, group): (value, quote)} and notes."""
    notes: list[str] = []
    tot = next((r for r, g in seg if g == "total"), None)
    anchor = tot or max((r for r, _ in seg), key=lambda r: len(r.nums))
    grid = assign_columns([r for r, _ in seg], anchor)
    heads = header_words(rows, min(r.y for r, _ in seg) - 6, anchor)
    cols = []
    for j in range(len(anchor.nums)):
        cells = {g: grid[k][j] for k, (_, g) in enumerate(seg) if grid[k][j] is not None}
        vals = {g: c.value for g, c in cells.items()}
        parts = [v for g, v in vals.items() if g != "total"]
        t = vals.get("total")
        pct = sum(c.pct for c in cells.values()) >= 0.5 * len(cells)
        if not pct and t is not None and abs(t - 100) < 0.51 and parts and all(0 <= v <= 100.01 for v in parts) and len(parts) >= 2 \
                and abs(sum(parts) - 100) < 0.6:
            pct = True
        if not pct:
            # a thousands separator typed as a comma ("534,481" among integers) is accepted only if the column then adds up
            odd = [g for g, c in cells.items() if re.fullmatch(r"\d{1,3}(?:\.\d{3})*,\d{3}", c.raw.strip())]
            if odd and all(float(v).is_integer() for g, v in vals.items() if g not in odd):
                trial = {g: (float(re.sub(r"[.,]", "", cells[g].raw)) if g in odd else v) for g, v in vals.items()}
                tp = [v for g, v in trial.items() if g != "total"]
                if "total" in trial and abs(sum(tp) - trial["total"]) < 0.5:
                    vals, parts, t = trial, tp, trial["total"]
                    notes.append(f"column {j + 1}: comma read as thousands separator in {odd} (column adds up)")
        integer = all(float(v).is_integer() or abs(v) >= 1000 for v in vals.values())
        additive = t is not None and len(parts) >= 2 and abs(sum(parts) - t) <= max(1.0, 2e-6 * abs(t))
        size = t if t is not None else (max(parts) if parts else 0.0)
        cols.append({"j": j, "kind": "pct" if pct else ("int" if integer else "other"), "vals": vals, "head": heads[j] if j < len(heads) else "",
                     "additive": additive, "size": size})
    # sections: a percentage column closes a section
    sections, cur = [], {"ints": [], "pct": None}
    for c in cols:
        if c["kind"] == "int":
            cur["ints"].append(c)
        elif c["kind"] == "pct":
            cur["pct"] = c
            sections.append(cur)
            cur = {"ints": [], "pct": None}
    if cur["ints"]:
        sections.append(cur)
    shape = [len(x["ints"]) for x in sections if x["ints"]]
    irregular = False
    if shape == [1, 3, 2]:
        # planned allocation | additional sale, applicants, demanded | investors, distributed
        notes.append("additional-sale column next to the planned allocation: not used")
        sections[[k for k, x in enumerate(sections) if x["ints"]][1]]["ints"].pop(0)
    elif any(n == 4 for n in shape) and all(n in (1, 2, 4) for n in shape):
        split = []
        for x in sections:       # no percentage column between demand and distribution: two (count, amount) pairs
            split += ([{"ints": x["ints"][:2], "pct": None}, {"ints": x["ints"][2:], "pct": x["pct"]}] if len(x["ints"]) == 4 else [x])
        sections = split
    elif shape == [3] and all(x["pct"] is None for x in sections if x["ints"]):
        only = next(x for x in sections if x["ints"])
        by_size = sorted(only["ints"], key=lambda c: c["size"])
        notes.append("one section with three numbers: head count < nominal < value in TL; the TL column is not used")
        only["ints"] = [c for c in only["ints"] if c is not by_size[2]]
    elif len(shape) >= 2 and shape[-1] == 3 and all(n <= 2 for n in shape[:-1]):
        last = [x for x in sections if x["ints"]][-1]
        amount = max(last["ints"], key=lambda c: c["size"])
        counts = [c for c in last["ints"] if c is not amount]
        notes.append(f"distribution section with two head counts: the first ({counts[0]['size']:g}, investors allocated) is used; "
                     f"the second is {counts[1]['size']:g}")
        last["ints"] = [counts[0], amount]
    elif any(n >= 3 for n in shape):
        irregular = True
    sections = [x for x in sections if x["ints"] or x["pct"]]
    with_ints = [x for x in sections if x["ints"]]
    head_all = " ".join(c["head"] for c in cols)
    only_demand = bool(re.search(r"talep", head_all)) and not re.search(r"dagit|karsilanan|satilan", head_all)
    if (len(with_ints) == 2 and [len(x["ints"]) for x in with_ints] == [1, 1] and with_ints[0]["pct"] is not None
            and with_ints[1]["pct"] is None and with_ints[1]["ints"][0]["size"] < with_ints[0]["ints"][0]["size"]
            and not (re.search(AMOUNT_H, with_ints[1]["ints"][0]["head"]) and not re.search(COUNT_H, with_ints[1]["ints"][0]["head"]))):
        with_ints = [{"ints": with_ints[0]["ints"] + with_ints[1]["ints"], "pct": with_ints[0]["pct"]}]
    n_int = [len(s["ints"]) for s in with_ints]
    if len(with_ints) == 3:
        types = ["P", "T", "D"]
    elif len(with_ints) == 2:
        types = ["T", "D"] if n_int == [2, 2] else ["P", "T" if only_demand else "D"]
    elif len(with_ints) == 1:
        types = ["T" if only_demand else "D"]
    else:
        types = []
        if with_ints:
            notes.append(f"table with {len(with_ints)} sections not read")
    ref = max((c["size"] for c in cols if c["kind"] == "int"), default=0.0)
    out: dict[tuple[str, str], tuple[float, str]] = {}
    quote = {g: r.raw[:260] for r, g in seg}
    all_ints = [c for c in cols if c["kind"] == "int"]
    regular = bool(types) and not irregular
    if not regular and len(all_ints) == 5:
        # planned nominal first; then applicants, demanded nominal, investors, distributed nominal in any order.
        # distributed nominal = the column closest to the planned nominal; demanded nominal = the largest of the
        # rest; of the two head counts the applicants are the larger (investors with shares <= applicants).
        pl, rest = all_ints[0], all_ints[1:]
        near = [c for c in rest if 0.5 * pl["size"] <= c["size"] <= 1.35 * pl["size"]]
        if near:
            nom_d = min(near, key=lambda c: (abs(c["size"] - pl["size"]), -c["j"]))
            others = [c for c in rest if c is not nom_d]
            nom_t = max(others, key=lambda c: c["size"])
            cnt = [c for c in others if c is not nom_t]
            cnt_t, cnt_d = (cnt[0], cnt[1]) if cnt[0]["size"] >= cnt[1]["size"] else (cnt[1], cnt[0])
            notes.append("irregular column order: roles from the sizes of the five integer columns")
            pcts = [c for c in cols if c["kind"] == "pct"]
            types, with_ints = [], []
            for c, role in ((pl, "nom_P"), (cnt_t, "count_T"), (nom_t, "nom_T"), (cnt_d, "count_D"), (nom_d, "nom_D")):
                for g, v in c["vals"].items():
                    out.setdefault((role, g), (v, quote[g]))
                out.setdefault((role, "_additive"), (1.0 if c["additive"] else 0.0, ""))
            if pcts:
                for g, v in pcts[0]["vals"].items():
                    out.setdefault(("pct_P", g), (v, quote[g]))
                if len(pcts) >= 2:
                    for g, v in pcts[-1]["vals"].items():
                        out.setdefault(("pct_D", g), (v, quote[g]))
    elif not regular and with_ints:
        notes.append("table layout not recognised: " + "/".join(str(len(x["ints"])) for x in with_ints) + " integer columns per section")
        types, with_ints = [], []

    def put(c: dict, role: str) -> None:
        for g, v in c["vals"].items():
            out.setdefault((role, g), (v, quote[g]))
        if role.startswith(("count", "nom")):
            out.setdefault((role, "_additive"), (1.0 if c["additive"] else 0.0, ""))

    for s, ty in zip(with_ints, types):
        ints = s["ints"]
        if len(ints) == 2:
            a, b = ints
            if a["size"] == b["size"]:
                notes.append(f"section {ty}: head count and nominal total are equal; order taken from the headers")
                cnt, amt = (a, b) if re.search(COUNT_H, a["head"]) and not re.search(COUNT_H, b["head"]) else (b, a)
            else:
                cnt, amt = (a, b) if a["size"] < b["size"] else (b, a)
            put(cnt, f"count_{ty}")
            put(amt, f"nom_{ty}")
        elif len(ints) == 1:
            c = ints[0]
            if ty == "P":
                put(c, "nom_P")
            else:
                hc, ha = bool(re.search(COUNT_H, c["head"])), bool(re.search(AMOUNT_H, c["head"]))
                is_count = (hc and not ha) or (hc == ha and c["size"] < 0.5 * ref)
                put(c, f"count_{ty}" if is_count else f"nom_{ty}")
                if hc == ha:
                    notes.append(f"section {ty}: single integer column read as {'head count' if is_count else 'nominal'} by size")
        if s["pct"] is not None:
            put(s["pct"], f"pct_{ty}")
    return out, notes


# ----------------------------------------------------------------------------- narrative

GROUP_WORDS = [("retail_high", r"yuksek\s+(?:basvuru|talep|tutarli)"), ("employees", r"calisan"),
               ("inst_for", FOREIGN + r"\s+kurumsal"), ("retail_for", FOREIGN + r"\s+bireysel"),
               ("inst_dom", r"kurumsal"), ("retail", r"bireysel")]


def last_group(span: str) -> str | None:
    best = None
    for g, pat in GROUP_WORDS:
        for m in re.finditer(pat, span):
            # of two matches ending at the same place the longer phrase wins ("yurt disi kurumsal" over "kurumsal")
            if best is None or m.end() > best[0] or (m.end() == best[0] and m.start() < best[1]):
                best = (m.end(), m.start(), g)
    return best[2] if best else None


def narrative(text: str) -> list[tuple[str, float, str]]:
    """(field, value, quote) readings from the sentences of an announcement (folded text)."""
    t = re.sub(r"\s+", " ", fold(text).replace("'", "").replace("`", ""))
    out: list[tuple[str, float, str]] = []

    def add(field: str, m: re.Match, grp: int = 1) -> None:
        v = tr_number(m.group(grp))
        if v is not None:
            a, b = max(0, m.start() - 60), min(len(t), m.end() + 40)
            out.append((field, v, t[a:b].strip()))

    for pat in (rf"toplam(?:da)? {INT} (?:adet )?(?:yatirimciya|kisiye|hesaba|yatirimci hesabina) (?:pay )?(?:dagit|tahsis)",
                rf"toplam(?:da)? {INT} (?:adet )?(?:yatirimci|kisi)(?:nin)? (?:pay almaya|talebi karsilan)"):
        for m in re.finditer(pat, t):
            add("count_D:total", m)
    for pat in (rf"toplam(?:da)? {INT} (?:adet )?(?:filtrelenmemis )?(?:basvuru|yatirimcidan|kisiden)",
                rf"toplam(?:da)? {INT} (?:adet )?yatirimci(?:nin)? (?:talep|basvur)",
                rf"halka arza toplam(?:da)? {INT} (?:olarak )?(?:adet )?yatirimci katil"):
        for m in re.finditer(pat, t):
            add("count_T:total", m)
    # demand multiples: "... 4,83 katı": the group named last before the number, else the total
    prev = 0
    for m in re.finditer(rf"{DEC} ?kat(?:i|ina|ini|indan)?\b", t):
        span = t[max(prev, m.start() - 220):m.start()]
        cut = max(span.rfind(". "), span.rfind(";"))
        span = span[cut + 1:]
        g = last_group(span)
        v = tr_number(m.group(1))
        if v is not None and 0 < v < 2000:
            if g is None and re.search(r"toplam|halka arz edilen|buyuklugu|tahsisatin|paylarin|satis tutarinin", span):
                out.append(("mult:total", v, t[max(0, m.start() - 110):m.end()].strip()))
            elif g is not None:
                out.append((f"mult:{g}", v, t[max(0, m.start() - 110):m.end()].strip()))
        prev = m.end()
    for pat in (rf"(?:halka arz |pay basina |satis |birim )fiyat(?:i)?(?: olarak)? {DEC} ?(?:,-)? ?tl", rf"{DEC} ?tl ?(?:den|dan) sat",
                rf"pay basina fiyat {DEC} ?tl", rf"fiyati {DEC} ?tl olarak"):
        for m in re.finditer(pat, t):
            add("price", m)
    for pat in (rf"halka arz (?:buyuklugu|boyutu|tutari)(?: de| ise)? {DEC} ?(?:,-)? ?tl", rf"{DEC} ?(?:,-)? ?tl halka arz buyuklugu",
                rf"{DEC} ?(?:,-)? ?tl (?:tutarinda )?halka arz buyuklugu"):
        for m in re.finditer(pat, t):
            add("offer_size_tl", m)
    # demanded nominal stated in a sentence. The gross (unfiltered) demand is the one announcements report as "talep";
    # the amount left after duplicate applications are removed ("... tarama yapıldıktan sonra ... dağıtıma konu edilmiş")
    # is a different quantity and is kept apart.
    for pat in (rf"{DEC} ?(?:,-)? ?tl nominal degerli (?:filtrelenmemis |filtre edilmemis |dagitima dahil edilen )?(?:pay )?talep",
                rf"(?:filtrelenmemis|filtre edilmemis) {DEC} ?(?:,-)? ?(?:tl )?nominal degerli (?:pay )?talep",
                rf"kat[a-z]{{0,4}} (?:denk gelen|tekabul eden) (?:toplam )?{INT} (?:adet )?(?:nominal degerli )?pay", rf"toplam {INT} pay karsiligi",
                rf"filtre edilmemis toplam emir miktari {INT}",
                # "filtre edilmemiş 371.393.503 TL nominal değerli toplam 3.339.386 emir olmuştur" (MHRGY, sale on the exchange)
                rf"(?:filtrelenmemis|filtre edilmemis) {DEC} ?(?:,-)? ?(?:tl )?nominal degerli toplam {INT} (?:adet )?emir"):
        for m in re.finditer(pat, t):
            before, inside, after = t[max(0, m.start() - 110):m.start()], m.group(0), t[m.end():m.end() + 45]
            screened = bool(re.search(r"(?:tarama|filtre|eleme)[a-z ]{0,14}(?:yapildiktan|edildikten|sonra)", before)
                            or re.search(r"dagitima (?:konu|dahil)", inside + after))
            add("nom_Tf:total" if screened else "nom_T:total", m)
    for m in re.finditer(rf"sermayesinin (?:toplam )?{DEC} ?(?:,-)? ?tl ?(?:den|dan) {DEC} ?(?:,-)? ?tl", t):
        add("capital_before", m, 1)
        add("capital_after", m, 2)
    for m in re.finditer(rf"(?:ihrac edilen|artirilan|artirilacak|artirilmasi suretiyle ihrac edilecek) (?:toplam )?{DEC} ?(?:,-)? ?tl nominal", t):
        add("new_shares_nominal", m)
    for m in re.finditer(rf"ek satis[^.]{{0,90}}? {DEC} ?(?:,-)? ?(?:tl nominal|adet)", t):
        add("additional_sale_nominal", m)
    for m in re.finditer(rf"{DEC} ?(?:,-)? ?(?:tl nominal degerli|adet) pay(?:in|larin)? ek satis", t):
        add("additional_sale_nominal", m)
    return out


FORM = {"oda_TotalNumberOfInvestors": "count_F:total", "oda_DomesticIndividualInvestors": "count_F:retail",
        "oda_DomesticInstitutionalInvestors": "count_F:inst_dom", "oda_ForeignInstitutionalInvestors": "count_F:inst_for",
        "oda_ForeignIndividualInvestors": "count_F:retail_for", "oda_OtherInvestors": "count_F:other",
        "oda_IpoSize": "offer_size_tl", "oda_NumberOfSharesOffered": "nom_F:total"}


def form_fields(body: str) -> list[tuple[str, float, str]]:
    out = []
    lines = [x.strip() for x in body.splitlines()]
    for i, ln in enumerate(lines):
        key = ln.split("|")[0]
        if key in FORM:
            for nxt in lines[i + 1:i + 5]:
                v = tr_number(nxt) if re.fullmatch(r"[\d.,]+", nxt) else None
                if v is not None:
                    if v > 0:
                        out.append((FORM[key], v, f"{lines[i + 1]}: {nxt}"))
                    break
    return out


# ----------------------------------------------------------------------------- one IPO

def read_announcement(code: str, disc: dict) -> tuple[list[Reading], list[str]]:
    readings: list[Reading] = []
    notes: list[str] = []
    body = docs.body_text(code, disc)
    tag = f"sonuc_{disc['index']}"
    for f, v, q in form_fields(body):
        readings.append(Reading(f, v, "form", q, tag + ":page", 0))
    i = body.find("oda_ExplanationTextBlock")
    expl = body[i:] if i >= 0 else ""
    sources: list[tuple[str, int, list[Row], str]] = []
    if len(expl) > 400:
        sources.append((tag + ":page", 0, text_rows(expl), expl))
    for f, d in docs.file_docs(code, disc):
        whole = fold("\n".join(page_text(p) for p in d["pages"]))
        if re.search(r"idari sorumlulu", whole[:500]) and not re.search(r"bireysel|kurumsal", whole):
            continue  # list of purchases by managers, not the results
        for p in d["pages"]:
            sources.append((f["file"], p["n"], page_rows(p), page_text(p)))
    for doc, page, rows, text in sources:
        for f, v, q in narrative(text):
            readings.append(Reading(f, v, "narrative", q, doc, page))
        for seg in segments(labelled_rows(rows)):
            vals, nn = analyse(seg, rows)
            notes += [f"{doc} p{page}: {n}" for n in nn]
            for (role, g), (v, q) in vals.items():
                readings.append(Reading(f"{role}:{g}", v, "table", q, doc, page))
    return readings, notes


def decide(readings: list[Reading], fields: list[str], rel: float = 0.0, extra_ok: bool = False) -> tuple[float | None, str, list[Reading]]:
    """Final value from the readings of one or more equivalent fields (see module docstring for the status)."""
    rs = [r for r in readings if r.field in fields]
    if not rs:
        return None, "", []
    vals = sorted({r.value for r in rs})
    same = all(abs(v - vals[0]) <= rel * max(abs(vals[0]), 1e-9) + 1e-9 for v in vals)
    hows = {r.how for r in rs}
    if same:
        first = next((r for r in rs if r.how == "table"), rs[0])
        return first.value, ("A" if len(hows) >= 2 or extra_ok else "B"), rs
    return None, "X", rs


def choose_announcement(code: str, valid: list[dict], first_day: pd.Timestamp) -> tuple[dict, pd.Timestamp, list, list, list[str]]:
    """Brokers sometimes correct a result announcement a few hours later. The values come from the last
    announcement published before the first trading session that contains a head count; t1 is the publication
    time of the earliest announcement that already gave the same head counts."""
    notes: list[str] = []
    open_ts = first_day + pd.Timedelta(hours=9, minutes=55)
    parsed = []
    for d in valid:
        if docs.publish_ts(d) >= open_ts:
            continue
        rs, nn = read_announcement(code, d)
        key = (decide(rs, ["count_D:total", "count_F:total"])[0], decide(rs, ["count_D:retail", "count_F:retail"])[0],
               decide(rs, ["count_T:total"])[0],
               frozenset((r.field, round(r.value, 4)) for r in rs if r.how in ("table", "narrative") and not r.field.endswith("_additive")
                         and r.field.split(":")[0] in ("count_D", "count_T", "nom_P", "nom_T", "nom_D", "mult")))
        parsed.append((d, rs, nn, key))
    with_count = [x for x in parsed if x[3][0] is not None or x[3][2] is not None]
    if not with_count:
        d, rs, nn, _ = parsed[0] if parsed else (valid[0], *read_announcement(code, valid[0]), None)
        return d, docs.publish_ts(d), rs, nn, notes
    d, rs, nn, key = with_count[-1]
    first_same = next(x for x in with_count if x[3] == key)
    if with_count[0][3] != key:
        changed = sorted({f for f, _ in (with_count[0][3][3] ^ key[3])})
        notes.append(f"corrected announcement used: {with_count[0][0]['index']} ({with_count[0][0]['publishDate']}) was followed by {d['index']} "
                     f"({first_same[0]['publishDate']}); head count {with_count[0][3][0] or with_count[0][3][2] or 0:g} -> {key[0] or key[2] or 0:g}; "
                     f"numbers that differ: {', '.join(changed)[:160]}")
    return first_same[0], docs.publish_ts(first_same[0]), rs, nn, notes


def one_ipo(code: str, name: str, first_day: pd.Timestamp) -> tuple[dict, list[dict], list[str]]:
    valid = docs.valid_results(code, name)
    rec: dict = {"code": code, "n_result_docs": len(valid)}
    if not valid:
        return rec, [], ["no result announcement that names the IPO"]
    disc, t1, readings, notes, extra_notes = choose_announcement(code, valid, first_day)
    notes = list(notes) + extra_notes
    rec["t1_doc"] = int(disc["index"])
    rec["t1"] = t1
    rec["corrected"] = bool(extra_notes)
    ev: list[dict] = []
    have = {r.field.split(":")[0] for r in readings if r.how == "table"}

    def additive(role: str) -> bool:
        return any(r.field == f"{role}:_additive" and r.value == 1.0 for r in readings)

    def put(name_: str, fields: list[str], rel: float = 0.0, extra_ok: bool = False) -> None:
        v, st, rs = decide(readings, fields, rel, extra_ok)
        if st == "X" and name_.startswith("nom_") and extra_ok:
            # sentences also quote amounts of single groups or screened amounts; a table column that adds up to its
            # total row is the stronger reading of a nominal total
            tv = sorted({r.value for r in rs if r.how == "table"})
            if len(tv) == 1:
                v, st = tv[0], "A"
        if st:
            rec[name_], rec[name_ + "__st"] = v, st
            for r in rs:
                ev.append({"code": code, "field": name_, "value": r.value, "status": st, "how": r.how, "doc": r.doc, "page": r.page, "quote": r.quote})
            if st == "X":
                notes.append(f"{name_}: readings differ: " + "; ".join(f"{r.how}={r.value:g}" for r in rs))

    # investors who received shares: the distribution head count; if the announcement gives a single head count
    # (applications = investors, as in sales on the exchange), that one. The 2026 form reports the same number.
    for role in ("count_D", "count_T", "nom_D", "nom_T"):
        legal = [r for r in readings if r.field == f"{role}:legal_dom" and r.how == "table"]
        nat = [r for r in readings if r.field == f"{role}:retail" and r.how == "table"]
        if legal and nat and len({r.value for r in legal}) == 1 and len({r.value for r in nat}) == 1:
            for r in nat:
                r.value += legal[0].value
                r.quote += " + " + legal[0].quote
            if role == "count_D":
                notes.append("retail = natural persons + legal persons that are not institutions (two rows added)")
    only_T = "count_T" in have and "count_D" not in have
    part = ["count_D", "count_F"] + (["count_T"] if only_T else [])
    if only_T:
        notes.append("only one head count in the announcement (applications); used as the number of investors")
    for g, nm in (("total", "participants_total"), ("retail", "participants_retail"), ("inst_dom", "participants_inst_dom"),
                  ("retail_high", "participants_retail_high")):
        put(nm, [f"{p}:{g}" for p in part], extra_ok=additive("count_D") or (only_T and additive("count_T")))
    if not only_T:
        put("applicants_total", ["count_T:total"], extra_ok=additive("count_T"))
        put("applicants_retail", ["count_T:retail"], extra_ok=additive("count_T"))
    for g in ("total", "retail", "inst_dom", "inst_for", "retail_high", "employees"):
        put(f"nom_planned_{g}", [f"nom_P:{g}"], extra_ok=additive("nom_P"))
        put(f"nom_demand_{g}", [f"nom_T:{g}"], extra_ok=additive("nom_T"))
        put(f"nom_dist_{g}", [f"nom_D:{g}"] + (["nom_F:total"] if g == "total" else []), extra_ok=additive("nom_D"))
    put("dist_pct_retail", ["pct_D:retail"])
    put("planned_pct_retail", ["pct_P:retail"])
    for f in ("price", "offer_size_tl", "capital_before", "capital_after", "new_shares_nominal", "additional_sale_nominal"):
        put(f, [f], rel=1e-6)
    # demand multiple = demanded nominal / planned nominal (the offer before any additional sale), so that demand below
    # the offer shows as a multiple below one. Announcements state either this or demanded / distributed ("nihai
    # tahsisat"); a stated number equal to either confirms the table. Without a planned column in the table the
    # stated multiple is used here; step 5 divides the demanded nominal by the offered shares of the sale announcement.
    def close(a: float, b: float) -> bool:
        return abs(a - b) <= 0.06 * max(1.0, b) + 0.06

    for g in ("total", "retail", "inst_dom"):
        pl, dm, ds = rec.get(f"nom_planned_{g}"), rec.get(f"nom_demand_{g}"), rec.get(f"nom_dist_{g}")
        planned = dm / pl if (dm and pl and pl > 0) else None
        final = dm / ds if (dm and ds and ds > 0) else None
        stated = sorted({r.value for r in readings if r.field == f"mult:{g}" and r.how == "narrative"})
        name_ = f"demand_multiple_{g}"
        if planned is None and not stated:
            if final is not None:
                rec[name_ + "_final"] = final
            continue
        if planned is not None:
            if not stated:
                val, st = planned, "B"
            elif any(close(x, planned) for x in stated):
                val, st = planned, "A"               # the announcement states the same multiple
            elif final is not None and any(close(x, final) for x in stated):
                # the announcement states demanded / distributed: that confirms the two table columns, not the
                # published ratio (demanded / planned), so it is not a second reading of the published number
                val, st = planned, "B"
            else:
                val, st = None, "X"
                notes.append(f"{name_}: stated {stated} vs table demanded / planned {planned:.3f}" + (f", demanded / distributed {final:.3f}" if final else ""))
            ev.append({"code": code, "field": name_, "value": planned, "status": st, "how": "computed", "doc": "table ratio", "page": 0,
                       "quote": f"demanded / planned: {dm:,.0f} / {pl:,.0f}"})
        else:
            val, st = (stated[0], "B") if len(stated) == 1 else (None, "X")
            if len(stated) > 1:
                notes.append(f"{name_}: several stated values {stated}")
        rec[name_], rec[name_ + "__st"] = val, st
        if final is not None:
            rec[name_ + "_final"] = final
        if stated:
            rec[name_ + "_stated"] = stated[0] if len(stated) == 1 else None
        for r in readings:
            if r.field == f"mult:{g}":
                ev.append({"code": code, "field": name_, "value": r.value, "status": st, "how": r.how, "doc": r.doc, "page": r.page, "quote": r.quote})
    # identities that confirm a single reading
    dr, dt, pc = rec.get("nom_dist_retail"), rec.get("nom_dist_total"), rec.get("dist_pct_retail")
    if dr and dt and pc is not None and rec.get("dist_pct_retail__st") == "B" and abs(100 * dr / dt - pc) <= 0.06:
        rec["dist_pct_retail__st"] = "A"
    if dr and dt and pc is None and rec.get("dist_pct_retail__st") in (None, ""):
        rec["dist_pct_retail"], rec["dist_pct_retail__st"] = 100 * dr / dt, "B"
    price, size, nd = rec.get("price"), rec.get("offer_size_tl"), rec.get("nom_dist_total")
    if price and size and nd and abs(price * nd - size) <= 0.001 * size:
        for k in ("price", "offer_size_tl", "nom_dist_total"):
            rec[k + "__st"] = "A"
    elif price and size and nd and abs(price * nd - size) > 0.006 * size:
        notes.append(f"price x distributed nominal = {price * nd:,.0f} but stated size {size:,.0f}")
    # consistency rules between fields
    pt, pr = rec.get("participants_total"), rec.get("participants_retail")
    if pt and pr and pr > pt:
        notes.append(f"participants_retail {pr:g} > participants_total {pt:g}: both withheld")
        rec["participants_retail"], rec["participants_retail__st"] = None, "X"
        rec["participants_total"], rec["participants_total__st"] = None, "X"
    at = rec.get("applicants_total")
    if pt and at and pt > at:
        notes.append(f"investors with shares {pt:g} > applicants {at:g}")
    rec["notes"] = " | ".join(notes)
    return rec, ev, notes


FIELDS = ("participants_total", "participants_retail", "demand_multiple_total", "demand_multiple_retail", "demand_multiple_inst_dom",
          "dist_pct_retail", "price", "offer_size_tl", "nom_dist_total")


def run(codes: list[str] | None = None, show: bool = False) -> pd.DataFrame:
    uni = docs.universe()
    if codes:
        uni = uni[uni.code.isin(codes)]
    recs, evs = [], []
    for _, u in uni.iterrows():
        rec, ev, notes = one_ipo(u.code, u.name_bist, u.first_day)
        recs.append(rec)
        evs += ev
        if show:
            print(u.code, {k: v for k, v in rec.items() if k not in ("notes",) and not k.startswith("nom_")})
            for n in notes:
                print("   note:", n)
    wide = pd.DataFrame(recs)
    if not codes:
        wide.to_csv(OUT / "results_wide.csv", index=False, encoding="utf-8")
        pd.DataFrame(evs).to_csv(OUT / "results_fields.csv", index=False, encoding="utf-8")
    return wide


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", default="")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    wide = run(args.codes.split(",") if args.codes else None, args.show)
    n = len(wide)
    for f in FIELDS:
        if f in wide:
            st = wide[f + "__st"].fillna("-")
            print(f"{f:28s} value {wide[f].notna().sum():3d}/{n}  A {int((st == 'A').sum()):3d}  B {int((st == 'B').sum()):3d}  X {int((st == 'X').sum()):3d}  none {int((st == '-').sum()):3d}")


if __name__ == "__main__":
    main()
