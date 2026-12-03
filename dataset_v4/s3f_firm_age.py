"""Step 3f - founding year of the issuer and its age at the listing (30 Nov 2026, column OK'd by the user).

Sources (all known at t0): the price report, the audited statements of the prospectus (note 1, "organisation and
nature of operations", is within their first pages) and the prospectus' first part. A sentence counts when it says
that the company was founded ("... yılında kurulmuştur", "... tarihinde kurulmuş", "kuruluş tarihi: ...") and is
about the issuer itself: sentences about a subsidiary, an associate, a joint venture or the parent are left out, and
so is a change of legal form ("anonim şirkete dönüştürülmüştür", "nev'i değişikliği"), which is not a founding.
Years after the listing or before 1850 are rejected.

The founding year is the one the documents give; two documents (or two pages) giving the same year -> A, one -> B,
different years -> X, listed in data/v4/out/firm_age_conflicts.csv for review against the pages (a manual entry with
document and page goes to data/manual/firm_age_manual.csv, which this step applies last).

Output: data/v4/out/firm_age.csv.  Run: uv run python dataset_v4/s3f_firm_age.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from dataset_v4 import docs  # noqa: E402
from dataset_v4.common import MANUAL, OUT, V4, fold, page_text, page_text_all  # noqa: E402

MONTH = r"(?:ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik)"
# a date in figures ("15.06.1961") or with the month's name ("11 ekim 1988", ISKPL)
DATE = r"(?:(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*((?:18|19|20)\d{2})|\d{1,2}\s*" + MONTH + r"\s*((?:18|19|20)\d{2}))"
# the founding verb only: "kurulu güç", "kurulan kapasite", "yönetim kurulu", "kurulum" are other words
VERB = r"kurul(?:mustur|mus|du|mustu|arak|duktan)(?![a-z])"
YEAR_WORD = r"y[i1ı]l[i1ı]nda"                    # "yılında" also as the OCR prints it ("y1linda", KCAER)
GAP = r"(?:[^.;]|\.(?=\d)){0,200}?"              # to the verb within the sentence; dots inside numbers ("100.000 TL") allowed
PATS = [
    re.compile(DATE + r"\s*tarihinde" + GAP + VERB),
    re.compile(r"((?:18|19|20)\d{2})\s*" + YEAR_WORD + GAP + VERB),
    re.compile(r"kurulus\s*(?:tarihi|yili)\s*[:\-]?\s*(?:" + DATE + r"|((?:18|19|20)\d{2}))"),
    # "kuruluşu 3 Ekim 2011 tarihinde tescil edilmiş" (UNLU)
    re.compile(r"kurulusu\s*" + DATE + r"\s*tarihinde\s*tescil"),
    # "Şirket, Temmuz 2015'te kurulmuş olup" (QUAGR), "2003'te kurulmuştur" (1 Dec 2026)
    re.compile(r"(?:" + MONTH + r"\s*)?((?:18|19|20)\d{2})\s*'?\s*(?:te|de|ta|da)\b" + GAP + VERB),
]
# a history table: "1973 Şirket, İstanbul'da kuruldu." (KLKIM), "2006... Şirket, GY Enerji ... Limited Şirketi olarak
# kurulmuştur" (GWIND): the year, then the issuer's defined term "Şirket", then the verb (1 Dec 2026)
TIMELINE = re.compile(r"((?:18|19|20)\d{2})\s*(?:\.{2,}|[-–:])?\s*[s$]irket\b\W{0,3}" + r"(?:[^.;]|\.(?=\d)){0,140}?" + VERB)
ABBREV = re.compile(r"\b(a)\s*\.\s*([s$])\s*\.|\b(ltd|sti|tic|san|vb|no)\s*\.")
OTHER = re.compile(r"bagli\s*ortaklik|istirak|ortak\s*girisim|ana\s*ortak|hakim\s*ortak|grup\s*sirketi|kardes\s*sirket|"
                   r"bagli\s*ortaklig|bagli\s*ortakliklar|kontrol\s*gucu|ait\s*olacak|%\s*100|yuzde\s*yuz|sahip\s*oldugu|"
                   r"ozkaynak\s*yontemi|(?<![a-z])subesi?(?![a-z])|branch|pay\s*sahibi\s*oldu")
# the issuer as an audit report names it: '("Şirket")', "(Şirket veya Naturelgaz)", "(bundan sonra Şirket olarak
# anılacaktır)", '("Aydem Yenilenebilir")'; or a sentence that begins with "Şirket," ("$irket" as the OCR reads it)
DEFINED = re.compile(r"\(\s*[\"'“”]?\s*(?:sirket|grup)\b|\(\s*bundan\s*sonra[^)]{0,40}sirket|\(\s*[\"“'][a-z ]{3,40}[\"”']\s*\)|^\W{0,3}[s$]irket\b|^\W{0,3}grup\b")
FORM = re.compile(r"donusturul|nev.?i\s*degisikli|tur\s*degisikli|unvan\s*degisikli|tescil\s*edilmis.*donus")
KINDS = (("ftr", None), ("bdr", 20), ("izahname", 60))
# item 6.1.3 of the prospectus, "İhraççının kuruluş tarihi ve süresi" (1 Dec 2026, the review's I10): the item is about
# the issuer by definition, so no subsidiary can be mistaken for it. The year is taken from the first sentence after the
# heading that founds or registers the company ("... tarihinde ... tescil edilerek kurulmuştur"), not from one that
# changes its legal form or title.
ITEM_613 = re.compile(r"ihracc[i1l]n[i1l]n\s*kurulus\s*tarihi(?:\s*ve\s*suresi)?")
FORM_CHANGE = re.compile(r"donus|nev.?\s?i|tur\s*degis|unvan\w*\s*degis|bolunme\w*\s*(?:ile|yoluyla)?\s*devr")


def item_613(text: str, listing_year: int) -> tuple[int, str, bool] | None:
    """(founding year, quote, strict) from item 6.1.3 on a prospectus page, or None. strict = the year is tied to the
    founding act ("... tarihinde", "... yılında"); a looser year (a field "tescil tarihi ...", or a date the OCR misspelt,
    "6 zemmuz 2010", AVPGY) never gives a value by itself but still reveals a conflict with another document."""
    h = ITEM_613.search(text)
    if not h:
        return None
    window = text[h.end():h.end() + 600]
    window = re.split(r"(?<![\d.])6\.1\.4|(?<![\d.])6\.2", window)[0]
    for sent in re.split(r"(?<=[a-z)])\.\s+", window):
        if not (re.search(VERB, sent) or re.search(r"tescil", sent)) or FORM_CHANGE.search(sent):
            continue
        # the date must be the one of the founding act ("19.08.1983 tarihinde tescil edilerek kurulmuştur", "2008 yılında"),
        # not a field "tescil tarihi 13.03.1991 olup süresiz olarak kurulmuştur": that can be the registration of a later
        # legal form (ONRYT, founded 1980 by its audit report and price report; found by the blind sample C6, 1 Dec 2026)
        m = re.search(DATE + r"\s*tarihinde", sent)
        y = int(m.group(3) or m.group(4)) if m else None
        if y is None:
            m2 = re.search(r"(?<!\d)((?:18|19|20)\d{2})\s*" + YEAR_WORD, sent)
            y = int(m2.group(1)) if m2 else None
        if y is not None and 1850 <= y <= listing_year:
            return y, sent[:200], True
        m3 = re.search(r"(?<!\d)((?:18|19|20)\d{2})(?!\d)", sent)
        if m3 and 1850 <= int(m3.group(1)) <= listing_year:
            return int(m3.group(1)), sent[:200], False
    return None


LEGAL = r"(?:a\s*\.?\s*[s$]\s*\.?|anonim\s*sirketi|ltd\.?\s*sti\.?|limited\s*sirketi)"
DEF_TERM = re.compile(r"\(\s*[\"'“”]?\s*(?:sirket|grup)\b|\(\s*bundan\s*sonra[^)]{0,40}sirket")
DEF_NAME = re.compile(r"\(\s*[\"“'][a-z ]{3,40}[\"”']\s*\)")


def about_issuer(sent: str, kind: str, phrase: str, first: str, issuer_page: bool = False, peer_page: bool = True) -> bool:
    """Is the sentence about the issuer itself (1 Dec 2026)?
    * the defined term of an audit report, '... A.Ş. ("Şirket")' or '(bundan sonra Şirket olarak anılacaktır)', counts
      when a Turkish legal form stands right before it (a subsidiary abroad, "Balsu Agro Chile SpA (Şirket)", does not)
      or the sentence begins with it; a quoted name, '("Aydem Yenilenebilir")', counts when it holds the issuer's name;
    * in an audit report a sentence that begins with "Şirket," is about the reporting entity;
    * in a price report or the prospectus the issuer's short name must stand in full ("Balsu Gıda", "Pasifik Holding"):
      a bare "Şirket" also opens the descriptions of peer companies, and one word of the name also names subsidiaries
      ("Pasifik Elektron")."""
    m = DEF_TERM.search(sent)
    if m:
        before = sent[max(0, m.start() - 90):m.start()]
        if not before.strip() or re.search(LEGAL + r"\s*,?\s*$", before):
            return True
    q = DEF_NAME.search(sent)
    if q and first and first in q.group(0):
        return True
    starts = bool(re.match(r"\W{0,3}[s$]irket\b|\W{0,3}grup\b|\W{0,3}ihrac+[i1]\b", sent))     # also "İhraççı, ..." (BINHO)
    if kind == "bdr" or issuer_page or not peer_page:
        # an audit report's own sentence "Şirket, ..." / a price-report or prospectus page that describes no peer
        # companies: "Şirket" is their defined term for the issuer (1 Dec 2026: the full name need not stand on the
        # page, which the OCR often prints without spaces, "bogazicibeton")
        if starts:
            return True
    # (a last word of three letters or fewer is an abbreviation of the short name, "1000 yatirimlar hol." for HOLDING)
    end = "" if (phrase and len(phrase.split()[-1]) <= 3) else r"(?![a-z0-9])"
    hits = list(re.finditer(rf"(?<![a-z0-9]){re.escape(phrase)}" + end, sent)) if phrase else []
    if len(phrase.split()) >= 2 and hits:
        # the name as whole words only: "enda enerji" stands inside "tirenda enerji", a subsidiary (ENDAE, the review of
        # 1 Dec 2026)
        # the name is the subject only if no other company is named between it and the founding statement (BALSU, 1 Dec
        # 2026: "Balsu Gıda Sanayi ve Ticaret A.Ş. 6.750.000 100 ... Kavacık Uluslararası Yönetim Danışmanlık A.Ş. (Kavacık
        # A.Ş.) Kavacık A.Ş., 10 Mayıs 2018 tarihinde kurulmuştur" is about Kavacık)
        tail = sent[hits[-1].end():]
        # a legal form followed by "unvanıyla" / "olarak" is the issuer's former name (RNPOL: "... 1995 yılında Sümer Yatak
        # Sanayi ve Ticaret Limited Şirketi unvanıyla kurulmuş"), not another company
        forms = re.findall(r"(?<![a-z])(?:a\s*[s$]|ltd(?!\W{0,3}sti)|sti|anonim\s*sirketi|limited\s*sirketi|limited(?!\s*sirketi))(?![a-z])"
                           r"(?!\W{0,3}(?:unvan|olarak|seklinde))", tail)
        return len(forms) <= 1
    return False


def years_in(text: str, listing_year: int, phrase: str, first: str, kind: str, issuer_page: bool = False,
             peer_page: bool = True) -> list[tuple[int, str]]:
    """The checks look only at the words leading to the founding statement (160 characters before it): OCR text often
    has no full stops, and a page heading such as "X A.Ş. ve Bağlı Ortaklıkları" would otherwise join the sentence."""
    out = []
    # "A.Ş." and "Ltd. Şti." do not end a sentence (MTRKS: "Matriks Bilgi Dağıtım Hizmetleri A.Ş. 20.08.2003 tarihinde
    # ... kurulmuştur")
    text = ABBREV.sub(lambda m: (m.group(1) + m.group(2)) if m.group(1) else m.group(3), text)
    for sent in re.split(r"(?<=[.;])\s+", text):
        if "kurul" not in sent:
            continue
        for m in TIMELINE.finditer(sent):
            near = sent[max(0, m.start() - 90):m.end()]
            if OTHER.search(near) or FORM.search(near):
                continue
            y = int(m.group(1))
            if 1850 <= y <= listing_year and (kind == "bdr" or issuer_page or not peer_page):
                out.append((y, sent[max(0, m.start() - 160):m.end()].strip()[-240:]))
        for k_pat, pat in enumerate(PATS):
            if k_pat == 4 and not re.match(r"\W{0,3}[s$]irket\b", sent):
                continue                 # "... 1914'te kurulmuş" names any company (EKSUN: a peer); only "Şirket, ..."
            for m in pat.finditer(sent):
                a = max(0, m.start() - 160)
                win = sent[a:m.end()]
                near = sent[max(0, m.start() - 90):m.end()]          # a subsidiary or a change of form is named close by
                if OTHER.search(near) or FORM.search(near):
                    continue
                # "Şirket" right before the year or the date is the subject of the sentence (ENDAE: "... Şirket 1993 yılında
                # Enda Enerji Üretim ve Dağıtım A.Ş. unvanıyla kurulmuş", under a former name; 1 Dec 2026)
                subject = bool(re.search(r"(?<![a-z(\"'])[s$]irket,?\s*$", sent[max(0, m.start() - 12):m.start()]))   # not "(Şirket)"
                if not (subject and (kind == "bdr" or not peer_page)) and                         not about_issuer(sent[a if a else 0:m.end()] if a else sent[:m.end()], kind, phrase, first, issuer_page, peer_page):
                    continue
                g = [x for x in m.groups() if x]
                y = int(next(x for x in g if len(x) == 4))
                if 1850 <= y <= listing_year:
                    out.append((y, win.strip()[-240:]))
    return out


def main() -> None:
    rows, conflicts = [], []
    for _, u in docs.universe().iterrows():
        ly = pd.Timestamp(u.first_day).year
        generic = {"enerji", "yatirim", "sanayi", "ticaret", "holding", "teknoloji", "gayrimenkul", "ortakligi", "yonetimi", "turizm",
                   "gida", "insaat", "uretim", "elektrik", "kimya", "tekstil", "makina", "makine", "sistemleri", "hizmetleri",
                   "pazarlama", "lojistik", "saglik", "yazilim", "otomotiv", "madencilik", "tarim", "metal", "plastik", "beton",
                   "kagit", "deri", "celik", "demir", "cam", "boya", "kablo", "grup", "group", "global", "yenilenebilir", "dagitim"}
        names = [w for w in re.findall(r"[a-z0-9]+", fold(str(u.name_bist))) if len(w) >= 3 and w not in generic]
        phrase = " ".join(re.findall(r"[a-z0-9]+", fold(str(u.name_bist))))      # the short name in full: "balsu gida"
        name_word = names[0] if names else ""
        found = []
        for kind, maxp in KINDS:
            first = None                       # the first statement of each document about the issuer
            for disc in docs.index(u.code)["disclosures"]:
                if disc["kind"] != kind or first:
                    continue
                for f, d in docs.file_docs(u.code, disc):
                    if first:
                        break
                    for p in d["pages"]:
                        if maxp and p["n"] > maxp:
                            break
                        t = re.sub(r"\s+", " ", fold(page_text_all(p)))
                        # "Şirket, ... kurulmuştur" also opens the description of a peer in a price report (OBAMS p46: Dias
                        # Branco 1951; SSAAT: Missoni 1953; QUICK p98: 1925): a page counts as being about the issuer only if
                        # it names no peers, prints the issuer's own name word (also glued, "bogazicibeton") and stands in the
                        # first 30 pages, the company section (1 Dec 2026)
                        peer_page = (bool(re.search(r"benzer\s*sirket|emsal|carpan|karsilastirilabilir|rakip", t)) or (kind == "ftr" and p["n"] > 30)
                                     or not name_word or not re.search(r"(?<![a-z])" + re.escape(name_word), t))
                        issuer_page = (kind != "bdr" and len(phrase.split()) >= 1 and not peer_page
                                       and bool(re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", t)))
                        ys = years_in(t, ly, phrase, name_word, kind, issuer_page, peer_page)
                        if ys:
                            y, q = ys[0]
                            first = {"year": y, "kind": kind, "file": f["file"], "page": p["n"], "quote": q}
                            break
            if first:
                found.append(first)
        # item 6.1.3 of the prospectus (all parts known at t0)
        s613 = None
        for disc in docs.index(u.code)["disclosures"]:
            if disc["kind"] not in ("izahname", "izahm") or s613:
                continue
            for f, d in docs.file_docs(u.code, disc):
                for p in d["pages"]:
                    r613 = item_613(re.sub(r"\s+", " ", fold(page_text_all(p))), ly)
                    if r613:
                        s613 = {"year": r613[0], "kind": "izahname 6.1.3" if r613[2] else "izahname 6.1.3 (loose)",
                                "file": f["file"], "page": p["n"], "quote": r613[1]}
                        break
                if s613:
                    break
        if s613:
            found = [x for x in found if not (x["kind"] == "izahname" and x["year"] == s613["year"])] + [s613]
        uniq = found
        years = sorted({x["year"] for x in uniq})
        rec = {"code": u.code, "first_day": str(u.first_day)[:10], "n_statements": len(uniq)}
        y613 = next((x["year"] for x in uniq if x["kind"].startswith("izahname 6.1.3")), None)
        if len(uniq) == 1 and uniq[0]["kind"] == "izahname 6.1.3 (loose)":
            rec.update(founded=None, founded__st="")          # a loose 6.1.3 year alone is not published
        elif len(years) == 1:
            rec.update(founded=years[0], founded__st="A" if len(uniq) >= 2 else "B")
        elif y613 is not None and len(years) > 1:
            # item 6.1.3 against another document: the item can date a later registration (ONRYT), the other a group's
            # history (ARASE): nothing is published, both are listed for review
            rec.update(founded=None, founded__st="X")
            conflicts += [{"code": u.code, **x, "kept": False} for x in uniq]
        elif len(years) > 1 and any(x["kind"] == "bdr" for x in uniq):
            # documents disagree: the audit report's note 1, which describes the reporting entity itself, decides
            # (NTGAZ, SMRTG, KCAER: the price report's sentence was about a subsidiary or a glossary line)
            yb = next(x["year"] for x in uniq if x["kind"] == "bdr")
            rec.update(founded=yb, founded__st="B")
            conflicts += [{"code": u.code, **x, "kept": x["kind"] == "bdr"} for x in uniq]
        elif len(years) > 1:
            rec.update(founded=None, founded__st="X")
            conflicts += [{"code": u.code, **x, "kept": False} for x in uniq]
        else:
            rec.update(founded=None, founded__st="")
        rec["evidence"] = " || ".join(f"[{x['kind']} {x['file']} p{x['page']}] {x['year']}: {x['quote'][:140]}" for x in uniq[:4])
        rows.append(rec)
    r = pd.DataFrame(rows)
    # second reading of the single-reading (B) founding years (3 Dec 2026, data/v4/verification/second_reading/):
    # the same year read again, by the founding rule, in two documents -> status A. A year the second reading corrected
    # is entered in firm_age_manual.csv with document and page (applied below, status M).
    sec = V4 / "verification" / "second_reading" / "firm_age_check.csv"
    if sec.exists():
        s = pd.read_csv(sec)
        ok = s[(s.verdict == "CONFIRMED") & s.second_document.notna()].set_index("code").founded_verified
        up = r.code.isin(ok.index) & (r.founded__st == "B")
        up &= pd.Series([ok.get(c) == y for c, y in zip(r.code, r.founded)], index=r.index)
        r.loc[up, "founded__st"] = "A"
        r.loc[up, "evidence"] = r.loc[up, "evidence"] + " || second reading (3 Dec 2026): same year in two documents"
    man = MANUAL / "firm_age_manual.csv"
    if man.exists():
        m = pd.read_csv(man)
        for _, x in m.iterrows():
            i = r.index[r.code == x.code]
            if pd.isna(x.founded):                   # a decision to withhold: the documents disagree (BALSU)
                r.loc[i, "founded"] = None
                r.loc[i, "founded__st"] = "X"
            else:
                r.loc[i, "founded"] = int(x.founded)
                r.loc[i, "founded__st"] = "M"
            r.loc[i, "evidence"] = f"manual: {x.document} p{x.page}: {x.note}"
    r["firm_age_years"] = [pd.Timestamp(fd).year - y if pd.notna(y) else None for fd, y in zip(r.first_day, r.founded)]
    r.to_csv(OUT / "firm_age.csv", index=False, encoding="utf-8")
    pd.DataFrame(conflicts).to_csv(OUT / "firm_age_conflicts.csv", index=False, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    st = r.founded__st.fillna("")
    print(f"founding year: {int(r.founded.notna().sum())}/{len(r)}; A {int((st == 'A').sum())}, B {int((st == 'B').sum())}, "
          f"X (documents disagree) {int((st == 'X').sum())}, manual {int((st == 'M').sum())}, none found {int((st == '').sum())}")


if __name__ == "__main__":
    main()
