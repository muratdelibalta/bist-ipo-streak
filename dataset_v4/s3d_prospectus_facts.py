"""Step 3d - two facts of the offer from the prospectus (30 Nov 2026, columns chosen by the user).

1. Price stabilisation (o_price_stabilisation, 1/0): the prospectus states in a fixed item ("26.5 Fiyat istikrarı
   işlemlerinin planlanıp planlanmadığı") and again in its summary whether stabilisation is planned:
   "... fiyat istikrarı işlemlerinin gerçekleştirilmesi planlanmaktadır" / "... planlanmamaktadır". Every such
   sentence in the prospectus (every cached page of the parts known at t0, kinds izahname and izahm) and in the
   price report counts.
   All of them say the same -> that value; A when two or more sentences say it, B when one does; they disagree -> X.
2. Use of proceeds: the passage of the prospectus that gives the shares of the company's proceeds by use ("Halka
   arzın gerekçesi ve halka arz gelirlerinin kullanım yerleri", the table "Fonun Kullanım Yeri / Oranı") is cut out
   and written to data/v4/out/proceeds_passages.csv. The passages vary too much for a rule (ranges, mixed uses,
   no shares at all); they are coded into three shares (investment, debt repayment, working capital) by two
   independent readers (verification/proceeds_coding_*.csv) and only agreeing codes are published (step 5).

Output: data/v4/out/prospectus_facts.csv, proceeds_passages.csv.  Run: uv run python dataset_v4/s3d_prospectus_facts.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import MANUAL, OUT, fold, page_text, page_text_all  # noqa: E402

MAX_PAGE = 45
STAB = re.compile(r"fiyat\s*istikrar\w*")
# the verbs also as the OCR prints them ("planlanmektedir", ARASE; 1 Dec 2026)
POS = re.compile(r"(?<!\w)(planl[ae]n?m[ae]kt[ae]d[i1l]r|gerceklestirilecektir|yapilacaktir|bulunulacaktir|bulunacaktir)(?!\w)")
NEG = re.compile(r"(?<!\w)(planl[ae]n?m[ae]m[ae]kt[ae]d[i1l]r|yapilmayacaktir|gerceklestirilmeyecektir|bulunulmayacaktir|bulunmayacaktir|"
                 r"soz konusu degildir|ongorulmemektedir|"
                 # the item's heading answered by "Yoktur" (EKDMR: "26.5. ... planlanıp planlanmadığı: yoktur")
                 r"planlanmadig\w*\s*[:;]?\s*yoktur)(?!\w)")
# Items 26.5.2 and 26.5.3 are filled in only when stabilisation is planned (1 Dec 2026): the period ("... zaman
# aralığı: payların borsada işlem görmeye başlamasından itibaren 30 gündür", ISSEN) or the broker that will carry it
# out ("... işlemleri gerçekleştirebilecek aracı kurumun ticaret unvanı: Bulls Yatırım Menkul Değerler A.Ş.", BULGS).
# "Yoktur" or a dash there gives nothing. OCR forms: "istikran", "arahg1", "giin", "unvam", "a.$".
STAB_OCR = re.compile(r"fiyat\s*istikra\w*")
DETAIL_TIME = re.compile(r"zaman\s*ara\w{0,4}\s*:\s*(?!\s*yok)[^:]{0,120}?(?<!\d)\d{1,2}\s*(?:is\s*)?g\S{0,2}n(?:\w{0,5})(?!\w)")
DETAIL_BROKER = re.compile(r"arac\S\s*kurum\w*\s*ticaret\s*unva\w*\s*:\s*(?!\s*yok)[^:]{3,80}?(?:a\.\s*[s$~]|anonim)")
# item 26.5.1, also filled in only when it is planned: "... garantinin olmadığına ilişkin açıklama: Halk Yatırım, Şirket
# paylarına yönelik olarak fiyat istikrarı işlemlerinde bulunmayı planlamaktadır" (ARASE, KBORU)
DETAIL_GUARANTEE = re.compile(r"garantinin\s*o\w*mad\w*\s*il\w*sk\w*\s*a\S{0,3}[il1]klama\W{0,3}:?\s*(?!\s*yok)[^:]{5,250}?"
                              r"(?:planl[ae]m[ae]kt[ae]d[i1l]r|planl[ae]nm[ae]kt[ae]d[i1l]r|bulunabilecektir|bulunacaktir)")
# the daily purchase programme of recent prospectuses ("günlük alım uygulaması ... süresi: ... 10 işlem günü"); not a
# stabilisation statement (see statements())
DAILY = re.compile(r"gunluk\s*al[il1]m\s*uygulama\w*\s*sure\w*\s*:?\s*[^:]{0,160}?\d{1,2}\s*(?:\(\w+\)\s*)?(?:islem\s*)?g\S{0,2}n")
HEAD = re.compile(r"planlan\w{0,3}\s*planlanmad\w*\s*[:;]?")
# the first letter misread too: "rlanlanmamaktadir" (PSGYO, 2 Dec 2026; 26.5.1-26.5.4 all "yoktur")
NEG_LOOSE = re.compile(r"lanl[ae][nr]?m[ae]m[ae]kt[ae]d[i1l]r|yoktur|lanlan?mam")
POS_LOOSE = re.compile(r"planl[ae][nr]?m[ae]kt[ae]d[i1l]r|gerceklestirilecektir|yapilacaktir")
# a lock-up commitment names stabilisation in an exception ("... fiyat istikrarı işlemleri neticesinde ... edinebileceği
# paylar hariçtir"); that standard clause does not say whether stabilisation is planned
LOCKUP = re.compile(r"harictir|haric\s*olmak|edinebilece|elde\s*edebilece")
# "kullanım" as the OCR prints it too ("kullanm", "kullamm", 1 Dec 2026)
PROCEEDS = re.compile(r"(gelirlerinin|gelirinin|fonun|fonlarin|kaynagin)\s*kul+a?n?\w{0,3}m\s*(yer|alan|oran)")
PCT = re.compile(r"%\s?\d{1,3}|\d{1,3}\s?%|yuzde\s?\d")
# the heading of item 28.2 itself (1 Dec 2026): under it the uses are often given in TL amounts or in ranges a few pages
# on (MEDTR: heading p33, "%5 ila %10" p36), so the passage is taken without a percentage, with the two next pages
HEADING = re.compile(r"halka\s*arz\w{0,3}\s*gerekce\w*\s*ve\s*halka\s*arz\w{0,6}\s*(?:elde\s*edilecek\s*)?(?:gel|geh|gcl|fon)\w*\s*kul+\w{0,6}\s*yer")
NEXT_ITEM = re.compile(r"(?<![\d.])(?:28\.3|29\.\s?[a-z1]|29\.1)")


def statements(text: str) -> list[tuple[int, str]]:
    """(+1 / 0, quote) for every sentence that says whether price stabilisation is planned."""
    out = []
    for m in STAB_OCR.finditer(text):
        start = max(text.rfind(".", 0, m.start()), m.start() - 200) + 1
        end = text.find(".", m.end())
        end = len(text) if end < 0 else end
        sent = text[start:end]
        if len(sent) > 400 or "planlanip planlanmadig" in sent and not (POS.search(sent) or NEG.search(sent)):
            continue
        if LOCKUP.search(sent):
            continue
        # a condition is not the plan (GESAN: "ek satış hakkı kullanılmaz ise fiyat istikrarına ilişkin işlemler
        # gerçekleştirilmeyecektir": stabilisation is planned with the additional sale; 1 Dec 2026)
        if re.search(r"(?<!\w)(ise|halinde|takdirde|durumunda)(?!\w)", sent):
            continue
        neg, pos = NEG.search(sent), POS.search(sent)
        # the verb must be about stabilisation itself, not about a payment named in the sentence (PASEU: "... fiyat
        # istikrarı işlemlerinde kullanılacak fonlar sebebiyle ... herhangi bir faiz ödemesi yapılmayacaktır", 1 Dec 2026)
        for v in ("neg", "pos"):
            mv = neg if v == "neg" else pos
            if mv and re.search(r"(odeme\w*|faiz\w*|ucret\w*|komisyon\w*|bedel\w*)\s*(?:\w+\s*){0,2}$", sent[max(0, mv.start() - 40):mv.start()]):
                if v == "neg":
                    neg = None
                else:
                    pos = None
        if neg and not pos:
            out.append((0, sent.strip()[:300]))
        elif pos and not neg:
            out.append((1, sent.strip()[:300]))
    for m in STAB_OCR.finditer(text):
        win = text[m.start():m.start() + 300]
        d = DETAIL_TIME.search(win) or DETAIL_BROKER.search(win)
        if d:
            out.append((1, win[:d.end()].strip()[:300]))
    # the answer to the heading of item 26.5, read up to 80 characters after it whatever the punctuation, and without
    # word boundaries (the review of 1 Dec 2026: CVKMD "fiyatistikrariislemleriplanlanmamaktadir" glued by the OCR;
    # NETCD "planlanmadigt: t.c.+ planlarmamaktadir", the dots of the stamp end the sentence)
    for h in HEAD.finditer(text):
        win = text[h.end():h.end() + 80]
        neg, pos = NEG_LOOSE.search(win), POS_LOOSE.search(win)
        if neg and (not pos or neg.start() <= pos.start()):
            out.append((0, text[h.start():h.end() + neg.end()].strip()[:300]))
        elif pos:
            out.append((1, text[h.start():h.end() + pos.end()].strip()[:300]))
    for d in DETAIL_GUARANTEE.finditer(text):
        out.append((1, text[d.start():d.end()].strip()[:300]))
    # (the daily purchase programme, "günlük alım uygulaması", is NOT stabilisation: the prospectuses keep it apart -
    # ALFAS item 26.5 "planlanmamaktadır" and the purchase commitment in another item; the review of 1 Dec 2026. DAILY
    # is kept only to name the commitment, it gives no statement)
    return out


def doc_text(code: str, kind: str, max_page: int | None) -> list[tuple[str, int, str]]:
    res = []
    for disc in docs.index(code)["disclosures"]:
        if disc["kind"] != kind:
            continue
        for f, d in docs.file_docs(code, disc):
            for p in d["pages"]:
                if max_page and p["n"] > max_page:
                    break
                res.append((f["file"], p["n"], re.sub(r"\s+", " ", fold(page_text_all(p)))))
    return res


def main() -> None:
    rows, passages = [], []
    for _, u in docs.universe().iterrows():
        # first part of the prospectus and the later parts of its main text (kind izahm): every cached page; scanned
        # pages are in the cache only where they were read by OCR
        iz = doc_text(u.code, "izahname", None) + doc_text(u.code, "izahm", None)
        ft = doc_text(u.code, "ftr", None)
        found = [(v, "izahname", f, n, q) for f, n, t in iz for v, q in statements(t)] + \
                [(v, "ftr", f, n, q) for f, n, t in ft for v, q in statements(t)]
        # one sentence can match twice ("... planlanıp planlanmadığı: ... planlanmaktadır"): a statement counts once
        # per page; A needs two pages (the summary and item 26.5, or the prospectus and the price report)
        seen, uniq = set(), []
        for x in found:
            if (x[1], x[2], x[3]) not in seen:
                seen.add((x[1], x[2], x[3]))
                uniq.append(x)
        found = uniq
        vals = {v for v, *_ in found}
        if len(vals) == 1:
            val = vals.pop()
            st = "A" if len(found) >= 2 else "B"
        elif len(vals) > 1:
            val, st = None, "X"
        else:
            val, st = None, ""
        rows.append({"code": u.code, "stabilisation": val, "stabilisation__st": st, "n_statements": len(found),
                     "docs": ";".join(sorted({k for _, k, *_ in found})),
                     "quote": " || ".join(f"[{k} {f} p{n}] {q}" for _, k, f, n, q in found[:3]),
                     "izahname_pages_read": len(iz), "izahname_scanned_unread": sum(1 for _, _, t in iz if not t.strip())})
        # use of proceeds: every page of the prospectus with the heading and a percentage; the table often runs on to the
        # next page, whose beginning is added when the heading stands low on its page (1 Dec 2026)
        nxt = {(f, n): t for f, n, t in iz}
        got = 0
        for f, n, t in iz:
            h = HEADING.search(t)
            if h:
                # the item from its heading up to item 28.3 / 29, over at most two more pages
                text = t[max(0, h.start() - 200):h.start() + 3000]
                for k in (1, 2):
                    if NEXT_ITEM.search(text[220:]) or not nxt.get((f, n + k)):
                        break
                    text += f" [next page {k}] " + nxt[(f, n + k)][:3000]
                passages.append({"code": u.code, "file": f, "page": n, "passage": text})
                got += 1
                continue
            m = PROCEEDS.search(t)
            if not m:
                continue
            text = t[max(0, m.start() - 200):m.start() + 2500]
            if len(t) - m.start() < 1500 and nxt.get((f, n + 1)):
                text += " [next page] " + nxt[(f, n + 1)][:1500]
            if PCT.search(text[200:]):
                passages.append({"code": u.code, "file": f, "page": n, "passage": text})
                got += 1
        if not got:
            # no prospectus passage (no prospectus on KAP, VBTYZ; or its pages unread): the price report repeats the
            # item ("Halka arz gelirinin kullanım yerleri", known at t0), with a percentage
            for f, n, t in ft:
                m = HEADING.search(t) or PROCEEDS.search(t)
                if m:
                    text = t[max(0, m.start() - 200):m.start() + 3000]
                    if PCT.search(text[200:]):
                        passages.append({"code": u.code, "file": f, "page": n, "passage": text})
    r = pd.DataFrame(rows)
    # manual entries with document and page (data/manual/stabilisation_manual.csv: code, value, document, page, note),
    # for statements the OCR prints beyond any rule (ALFAS: "pfanlahmaftiaktadir"); status M
    man = MANUAL / "stabilisation_manual.csv"
    if man.exists():
        for x in pd.read_csv(man).itertuples():
            i = r.index[r.code == x.code]
            r.loc[i, "stabilisation"] = float(x.value)
            r.loc[i, "stabilisation__st"] = "M"
            r.loc[i, "quote"] = f"manual: {x.document} p{x.page}: {x.note}"
    r.to_csv(OUT / "prospectus_facts.csv", index=False, encoding="utf-8")
    pd.DataFrame(passages).to_csv(OUT / "proceeds_passages.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"price stabilisation: planned {int((r.stabilisation == 1).sum())}, not planned {int((r.stabilisation == 0).sum())}, "
          f"conflicting (X) {int((r.stabilisation__st == 'X').sum())}, no statement {int((r.stabilisation__st == '').sum())}; "
          f"A {int((r.stabilisation__st == 'A').sum())}, B {int((r.stabilisation__st == 'B').sum())}")
    print(f"use-of-proceeds passages: {len(passages)} pages in {len({p['code'] for p in passages})} IPOs")


if __name__ == "__main__":
    main()
