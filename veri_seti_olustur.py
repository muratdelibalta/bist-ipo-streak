"""Veri setini baştan kurar (data set v4). Tek komut:

    uv run python veri_seti_olustur.py

Adımlar (her biri dataset_v4/ altında ayrı bir betik; hiçbir adım model eğitmez):
  0  s0_universe    düzeltilmiş evren ve belge bağlantıları; eksik KAP belgelerini indirir
  0b-0f             izahname envanteri, denetim raporları ve ana metnin bütün kısımlarının indirilmesi (4 sn arayla),
                    belge listelerine bağlanması, izahname eki ya da başka konu başlığıyla yayımlanan fiyat tespit raporları
  1  s1_pages       her belge sayfası sözcük koordinatlarıyla önbelleğe alınır (taranmış sayfalar OCR ile); izahnamede
                    yalnız içindekiler, basılı sayfa numaraları ve 26., 28. madde ile "Ana pay sahipleri" sayfaları (1c-1j);
                    1m-1n projenin dondurulmuş sayfa okuma listesi (data/v4/page_readings.csv): listedeki her sayfa okunur,
                    ana okuması listedeki gibi seçilir, ikinci okumaları yapılır
  2  s2_results     sonuç duyuruları  -> talep alanları (D)
  3  s3_offer       satış duyuruları (yoksa izahname kapağı), fiyat tespit raporu, izahname -> arz koşulları (O), sermaye
  3b s3b_realised   gerçekleşen arz: fiilen ihraç edilen yeni pay (D'deki arz sonrası F/K ve PD/DD için)
  3c-3g             konsorsiyum lideri; fiyat istikrarı ve fon kullanım yeri paragrafları; kuruluş yılı; fon kullanımının
                    iki bağımsız kodlamasının birleştirilmesi (data/manual/proceeds_coding_a.csv, _b.csv)
  4  s4_financials  fiyat tespit raporları ve izahnamedeki denetim raporları -> finansal kalemler (C girdileri), iskonto;
                    4g s4d iki belgenin karşılaştırılması (elle kararlar: data/manual/fin_manual.csv, belge ve sayfayla;
                    "unit" sütunu 1000 = değer bin TL'lik tablodan okundu; "fy" ve "bs_date" satırları dönemi değiştirir)
  5  s5_assemble    veri seti, durum tablosu, sütun sözlüğü, sorun listesi; qa_gaps boş hücrelerin nedenleri

Seçenekler:
  --offline            ağ kullanma (eksik belge varsa durur)
  --no-ocr             OCR çalıştırma; sayfa önbelleği olduğu gibi kullanılır
  --from N             N. adımdan başla (ör. --from 2: yalnız ayrıştırma ve birleştirme, birkaç dakika)
  --refresh-downloads  ham veriyi de baştan indir: dondurulmuş hattın 01-05 ve 08. adımlarını çalıştırır
                       (Borsa İstanbul bültenleri, KAP dizini, evren, belgeler, etiketler; saatler sürer)

Girdiler (hepsi bu komutun dışında üretilir; dürüst liste):
  * data/v4/pages/  SAYFA ÖNBELLEĞİ: 2-5. adımların asıl girdisi. İçeriğinin özeti her kurulumda
    data/v4/out/pages_manifest.csv dosyasına yazılır. Önbellek tek seferde üretilmedi: fiyat tespit raporlarının çoğu
    29 Kasım 2026 14:50'ye kadar ekran kartında, kalanı işlemcide okundu; ikinci okumalar ("ocr2") sonradan eklendi;
    sayfa seçim kuralları da yol boyunca değişti. Bu yüzden HANGİ sayfaların okunduğu bir girdidir:
  * data/v4/page_readings.csv  dondurulmuş sayfa okuma listesi (tools/sayfa_okuma_listesi.py ile önbellekten yazılır;
    belge, sayfa, ana okuma, ikinci okuma). 1m-1n adımları boş bir önbelleği bu listeye göre tamamlar.
    OCR'ın kendisi belirlenimcidir (2 Aralık 2026 sınaması, tools/ocr_tekrar_testi.py: 240 sayfanın 238'i sözcüğü
    sözcüğüne aynı, 19.030 sayıdan hiçbiri değişmedi; data/v4/verification/ocr_repro/).
    Ortam değişkeni OCR_HAFIZA=<başka bir önbelleğin pages klasörü>: o önbellekte okunmuş bir sayfa (PDF'in sha256'sı
    tutuyorsa) yeniden OCR'lanmaz, oradan alınır; sıfırdan kurulum günler yerine bir saat sürer.
  * data/manual/v4_universe_fixes.csv  evren ve belge bağlantısı düzeltmeleri (elle yazıldı).
  * Dondurulmuş hattın çıktıları: data/processed/universe.csv, data/processed/labels.csv, KAP dizini, Borsa İstanbul
    günlük paneli (R sütunları ve arz fiyatının ikinci kaynağı) ve src/ipostreak kodu.
  * data/raw/kap/  indirilen KAP belgeleri.
Proje bir git deposu değildir; kod sürümü için tek kayıt dosyaların kendisidir.
OCR yalnızca işlemcide çalışır (varsayılan). 29 Kasım 2026'da ekran kartında paralel OCR bu bilgisayarı üç kez
çökertti; o günden beri OCR varsayılan olarak işlemcide çalışır. `--ocr-device gpu` ekran kartında TEK bir OCR işlemi çalıştırır
(aynı gün 18:43'ten sonra kullanıcının izniyle, dataset_v4/gpu_watchdog.ps1 gözcüsüyle kullanıldı; birden çok paralel işlem asla). İşlemcide, üç çekirdekli bir işçiyle
sayfa başına 12-25 sn sürer; bütün belgeleri baştan okumak (yaklaşık 13.000 taranmış sayfa) bir günden uzun sürer, bu yüzden
sayfa önbelleği saklanır.

4b adımı: finansal tablo satırı taşıyan her taranmış sayfa ikinci kez, başka çözünürlükte ve yazı yönü sınıflandırıcısı
kapalı okunur (ilk geçiş kimi hücreleri baş aşağı okuyor: "2019" yerine "6102"). İki okuma aynıysa değer B+ olur,
farklıysa geri çekilir; ilk okumanın boş bıraktığı hücreyi ikinci okuma doldurur (durum B).
OCR ortamı (yalnız 1. adım, taranmış sayfa önbellekte yoksa gerekir):
    uv venv .venv-ocr --python 3.12
    uv pip install --python .venv-ocr/Scripts/python.exe "pymupdf==1.25.5" "onnxruntime-directml==1.24.4" numpy \\
        opencv-python-headless pyclipper shapely pyyaml pillow six tqdm
    uv pip install --python .venv-ocr/Scripts/python.exe --no-deps "rapidocr-onnxruntime==1.4.4"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OCR_PY = ROOT / ".venv-ocr" / "Scripts" / "python.exe"


def run(cmd: list[str], title: str) -> None:
    print(f"\n=== {time.strftime('%H:%M:%S')} {title}", flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"adım başarısız: {title} (çıkış kodu {r.returncode})")


def missing_pages(kinds: tuple[str, ...] = ("sonuc", "tssd", "ftr")) -> int:
    """Number of linked PDF files of these kinds (result and sale announcements, price reports; "bdr" = audited
    statements of the prospectus) without a page cache."""
    n = 0
    for p in sorted((ROOT / "data" / "v4" / "docs").glob("*.json")):
        code = p.stem
        for d in json.loads(p.read_text(encoding="utf-8"))["disclosures"]:
            if d["kind"] not in kinds:
                continue
            for f in d["files"]:
                if f["file"].lower().endswith(".pdf") and (ROOT / "data" / "raw" / "kap" / code / f["file"]).exists():
                    n += not (ROOT / "data" / "v4" / "pages" / code / (f["file"].rsplit(".", 1)[0] + ".json.gz")).exists()
    return n


def main() -> None:
    # output redirected to a file on Windows defaults to cp1252, which cannot write the Turkish step titles (1 Dec 2026,
    # first reproducibility build stopped at its first line); the child steps run with -X utf8 already
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--no-ocr", action="store_true")
    ap.add_argument("--from", dest="start", type=int, default=0)
    ap.add_argument("--refresh-downloads", action="store_true")
    ap.add_argument("--ocr-device", choices=["cpu", "gpu"], default="cpu",
                    help="cpu (varsayılan) ya da gpu: ekran kartında tek bir OCR işlemi; gözcüyü (dataset_v4/gpu_watchdog.ps1) ayrıca başlatın")
    args = ap.parse_args()
    if args.ocr_device == "gpu":
        # 29-30 Nov 2026: the PC reset under GPU OCR; the GPU is used only under an administrator's power limit, which
        # dataset_v4/s1_pages.py checks itself (it refuses the GPU above 225 W). Run dataset_v4/gpu_watchdog.ps1 alongside.
        print("UYARI: ekran kartı yalnız yönetici güç sınırıyla (nvidia-smi -pl 200) kullanılır; sınır yoksa OCR adımı reddeder", flush=True)
    py = [sys.executable, "-X", "utf8"]
    if args.refresh_downloads:
        for script in ("01_download_bist_bulletins.py", "02_kap_index.py", "03_build_bist_panel.py", "04_build_universe.py",
                       "05_kap_download_docs.py", "08_build_labels.py"):
            run(py + [f"scripts/{script}"], f"dondurulmuş hat: {script}")
    if args.start <= 0:
        run(py + ["dataset_v4/s0_universe.py"] + (["--offline"] if args.offline else []), "0 evren ve belge bağlantıları")
        # the prospectus of each IPO (30 Nov 2026): inventory from the KAP index, download of the audited statements
        # (resumable; skipped with --offline), and their link to the document lists as kind "bdr"
        run(py + ["dataset_v4/s0b_prospectus.py"], "0b izahname envanteri (KAP dizininden)")
        # KAP searched without a subject filter for the IPOs without a price report or without any prospectus in the
        # frozen index (skipped offline; the saved hits are used); the inventory is then made again with the hits
        if not args.offline:
            run(py + ["dataset_v4/s0f_kap_search.py"], "0f KAP araması: dizinde olmayan fiyat tespit raporları ve izahnameler")
        run(py + ["dataset_v4/s0b_prospectus.py"], "0b izahname envanteri (arama sonuçlarıyla)")
        if not args.offline:
            run(py + ["dataset_v4/s0c_prospectus_download.py"], "0c izahnamelerin denetimden geçmiş mali tabloları (KAP'tan indirme, 4 sn arayla)")
            # all parts of the main text (1 Dec 2026): the items needed (26.5 price stabilisation, 28.2 use of proceeds,
            # "Ana pay sahipleri") stand in any part; only their pages are read by OCR (step 1g-1j)
            run(py + ["dataset_v4/s0c_prospectus_download.py", "--main"], "0c izahname ana metninin bütün kısımları (KAP'tan, 4 sn arayla)")
        run(py + ["dataset_v4/s0d_link_bdr.py"], "0d denetim raporlarının ve izahname kısımlarının belge listelerine bağlanması")
        # price reports outside the frozen KAP index (step 0f above) and those published as a prospectus annex are linked
        run(py + ["dataset_v4/s0e_ftr_annex.py"], "0e izahname eki ya da başka konu başlığıyla yayımlanan fiyat tespit raporları")
    if args.start <= 1:
        n = missing_pages()
        if n == 0:
            print("\n=== 1 sayfa önbelleği tam (OCR gerekmiyor)")
        elif args.no_ocr:
            print(f"\n=== 1 UYARI: {n} belgenin sayfa önbelleği yok ve --no-ocr verildi; bu belgeler okunmayacak")
        elif not OCR_PY.exists():
            raise SystemExit(f"{n} belgenin sayfa önbelleği yok ve OCR ortamı (.venv-ocr) kurulu değil; kurulum komutları bu dosyanın başında")
        else:
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--kinds", "sonuc,tssd,ftr", "--device", args.ocr_device, "--threads", "4",
                 "--affinity", "555" if args.ocr_device == "cpu" else "FFF"],
                f"1 sayfa önbelleği ({n} belge; işlemcide, sayfa başına 12-25 sn)")
        nb = missing_pages(("bdr",))
        if nb and not args.no_ocr and OCR_PY.exists():
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--kinds", "bdr", "--ocr-max-page", "16", "--device", args.ocr_device,
                 "--threads", "4", "--affinity", "555" if args.ocr_device == "cpu" else "FFF"],
                f"1b denetim raporlarının sayfa önbelleği ({nb} belge; taranmış sayfalar 16. sayfaya kadar)")
        if not args.no_ocr and OCR_PY.exists():
            dev = ["--device", args.ocr_device, "--threads", "4", "--affinity", "555" if args.ocr_device == "cpu" else "FFF"]
            # prospectus (1 Dec 2026): table of contents of the first part, printed page numbers of the later parts, then
            # only the pages of items 26 (price stabilisation) and 28 (use of proceeds)
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--kinds", "izahname", "--ocr-max-page", "8"] + dev,
                "1c izahnamelerin ilk kısmı (içindekiler sayfaları)")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--kinds", "izahm", "--no-ocr"],
                "1d izahnamenin sonraki kısımları (yalnız metin katmanı; taranmış sayfalar yalnız gerektiğinde OCR'lanır)")
            run(py + ["dataset_v4/s3e_toc.py", "pagenums"], "1e sonraki kısımların basılı sayfa numaraları için sayfa listesi")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_pagenums.csv"] + dev,
                "1f basılı sayfa numaralarının OCR'ı")
            # three rounds (as the night run of 1 Dec 2026): a listing also holds pages read only for their printed page
            # number (parts not placed yet); once read, the next listing places those parts and adds their item pages.
            # On 1 Dec the third round found nothing new to read.
            for k_round, sfx in ((1, ("1g", "1h")), (2, ("1i", "1j")), (3, ("1i3", "1j3"))):
                run(py + ["dataset_v4/s3e_toc.py", "targets"], f"{sfx[0]} içindekilerden 26., 28. madde ve ana pay sahipleri sayfaları ({k_round}. tur)")
                run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_targets.csv"] + dev,
                    f"{sfx[1]} bu sayfaların OCR'ı ({k_round}. tur)")
            # a file cached first under another kind (a prospectus part from its text layer) and linked later as an
            # audit report keeps its unread scans: they are listed and read here (1 Dec 2026)
            run(py + ["dataset_v4/s1b_unread_pages.py"], "1k OCR'sız kalmış taranmış sayfaların listesi (denetim raporu, fiyat tespit raporu, duyurular)")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_unread.csv"] + dev,
                "1l bu sayfaların OCR'ı")
            # the frozen list of the project's page readings (2 Dec 2026, tools/sayfa_okuma_listesi.py): the cache was
            # built over several days under changing page-selection rules; a build from scratch reads every page on the
            # list, sets the main reading as listed and makes the second readings, and so ends with the same cache
            readings = ROOT / "data" / "v4" / "page_readings.csv"
            if readings.exists():
                run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", str(readings)] + dev,
                    "1m projenin dondurulmuş sayfa okuma listesi (data/v4/page_readings.csv)")
                run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--second-pass", str(readings)] + dev,
                    "1n listedeki sayfaların ikinci okuması")
    for k, script, title in ((2, "s2_results.py", "2 sonuç duyuruları"), (3, "s3_offer.py", "3 satış duyuruları"),
                             (3, "s3b_realised.py", "3b gerçekleşen arz (fiilen ihraç edilen yeni pay)"),
                             (3, "s3c_lead_manager.py", "3c konsorsiyum lideri ve son 1 yıldaki arz sayısı"),
                             (3, "s3d_prospectus_facts.py", "3d fiyat istikrarı ve fon kullanım yeri paragrafları (izahname)"),
                             (3, "s3f_firm_age.py", "3f kuruluş yılı ve firma yaşı"),
                             (3, "s3g_proceeds_merge.py", "3g fon kullanım yerinin iki bağımsız kodlamasının birleştirilmesi"),
                             (4, "s4_financials.py", "4 fiyat tespit raporları")):
        if args.start <= k:
            run(py + [f"dataset_v4/{script}"], title)
        # the prospectuses whose table of contents could not place items 26 and 28 (1 Dec 2026, the user's decision):
        # round 1 reads the unread scans of the second half of the main text, round 2 the rest for the IPOs still
        # without the statement or the passage; step 3d is run again after each round. Pages already read are skipped.
        if script == "s3d_prospectus_facts.py" and args.start <= 3 and not args.no_ocr and OCR_PY.exists():
            dev = ["--device", args.ocr_device, "--threads", "4", "--affinity", "555" if args.ocr_device == "cpu" else "FFF"]
            for rnd in (1, 2):
                run(py + ["dataset_v4/s1c_prospectus_sweep.py", "--round", str(rnd)],
                    f"3d-{rnd} 26. ve 28. maddesi bulunamayan izahnamelerin okunmamış taranmış sayfaları ({rnd}. tur)")
                run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", f"data/v4/out/ocr_sweep_round{rnd}.csv"] + dev,
                    f"3d-{rnd} bu sayfaların OCR'ı")
                run(py + ["dataset_v4/s3d_prospectus_facts.py"], f"3d fiyat istikrarı ve fon kullanım yeri ({rnd}. turdan sonra)")
            # the scans with a text layer (taken as read by rounds 1-2): OCR'd beside the layer (ISVEA, 1 Dec 2026)
            run(py + ["dataset_v4/s1c_prospectus_sweep.py", "--round", "4"], "3d-4 metin katmanlı taramalar (sözcük sırası bozuk olabilir)")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_sweep_round4.csv", "--keep-text-main"] + dev,
                "3d-4 bu sayfaların OCR'ı (metin katmanı ana okuma kalır)")
            run(py + ["dataset_v4/s3d_prospectus_facts.py"], "3d fiyat istikrarı ve fon kullanım yeri (4. turdan sonra)")
        # the IPOs still without a founding year: the first half of their prospectus (item 6.1.3), then step 3f again
        if script == "s3f_firm_age.py" and args.start <= 3 and not args.no_ocr and OCR_PY.exists():
            dev = ["--device", args.ocr_device, "--threads", "4", "--affinity", "555" if args.ocr_device == "cpu" else "FFF"]
            run(py + ["dataset_v4/s1c_prospectus_sweep.py", "--round", "3"], "3f-3 kuruluş yılı bulunamayan izahnamelerin ilk yarısı")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_sweep_round3.csv"] + dev,
                "3f-3 bu sayfaların OCR'ı")
            run(py + ["dataset_v4/s3f_firm_age.py"], "3f kuruluş yılı ve firma yaşı (3. turdan sonra)")
            run(py + ["dataset_v4/s1c_prospectus_sweep.py", "--round", "5"], "3f-5 kuruluş yılı için metin katmanlı taramalar")
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--ocr-pages", "data/v4/out/ocr_sweep_round5.csv", "--keep-text-main"] + dev,
                "3f-5 bu sayfaların OCR'ı (metin katmanı ana okuma kalır)")
            run(py + ["dataset_v4/s3f_firm_age.py"], "3f kuruluş yılı ve firma yaşı (5. turdan sonra)")
    if args.start <= 4:
        run(py + ["dataset_v4/s4_financials.py", "--source", "bdr"], "4d izahnamedeki denetimden geçmiş mali tablolar")
    # scanned pages with statement lines are read a second time (another resolution, no text direction classifier),
    # then step 4 is repeated with both readings
    second = ROOT / "data" / "v4" / "out" / "second_pass_pages.csv"
    if args.start <= 4 and (args.no_ocr or not OCR_PY.exists()):
        print("\n=== 4b UYARI: ikinci OCR geçişi ATLANDI (" + ("--no-ocr verildi" if args.no_ocr else "OCR ortamı .venv-ocr yok") +
              "); önbellekte ikinci okuması olmayan sayfalardaki değerler tek okumaya dayanır (durum B)", flush=True)
    if args.start <= 4 and not args.no_ocr and OCR_PY.exists() and second.exists() and len(second.read_text(encoding="utf-8").splitlines()) > 1:
        run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--second-pass", str(second), "--device", args.ocr_device, "--threads", "4",
             "--affinity", "AAA" if args.ocr_device == "cpu" else "FFF"],
            "4b finansal tablo sayfalarının ikinci OCR geçişi (yön sınıflandırıcısı kapalı)")
        run(py + ["dataset_v4/s4_financials.py"], "4c fiyat tespit raporları (ikinci geçişle)")
        second_b = ROOT / "data" / "v4" / "out" / "second_pass_pages_bdr.csv"
        if second_b.exists() and len(second_b.read_text(encoding="utf-8").splitlines()) > 1:
            run([str(OCR_PY), "-X", "utf8", "dataset_v4/s1_pages.py", "--second-pass", str(second_b), "--device", args.ocr_device, "--threads", "4",
                 "--affinity", "AAA" if args.ocr_device == "cpu" else "FFF"],
                "4e denetim raporu sayfalarının ikinci OCR geçişi")
            run(py + ["dataset_v4/s4_financials.py", "--source", "bdr"], "4f denetim raporları (ikinci geçişle)")
    if args.start <= 4:
        run(py + ["dataset_v4/s4d_two_documents.py"], "4g iki belgenin karşılaştırılması (fiyat tespit raporu ve denetim raporu)")
    if args.start <= 5:
        run(py + ["dataset_v4/s5_assemble.py"], "5 veri seti")
        run(py + ["dataset_v4/qa_coverage.py"], "5b C bloğunun kapsamı (rapor okundu mu, tablo bulundu mu)")
        run(py + ["dataset_v4/qa_ocr_flips.py"], "5c OCR denetimi (baş aşağı okunan kutular)")
        run(py + ["dataset_v4/qa_manifest.py"], "5d sayfa önbelleğinin içerik özeti")
        run(py + ["dataset_v4/qa_gaps.py"], "5e boş hücrelerin arz bazında nedenleri ve belgelerdeki kanıtı")
    out = ROOT / "data" / "v4" / "out" / "dataset_v4.csv"
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (out.parent / "dataset_v4.sha256").write_text(digest + "  dataset_v4.csv\n", encoding="utf-8", newline="\n")
    # the code and the manual inputs this output was built with (the review of 1 Dec 2026: no code version was kept);
    # src/ipostreak is included because the steps import it (kap and universe in step 0, features in steps 5 and 6:
    # the R block and label_known_at), and pyproject.toml / uv.lock because library versions change outputs (3 Dec 2026)
    rows = []
    for f in sorted(list((ROOT / "dataset_v4").glob("*.py")) + list((ROOT / "src" / "ipostreak").glob("*.py"))
                    + list((ROOT / "data" / "manual").rglob("*.csv"))
                    + list((ROOT / "data" / "manual").glob("*.md")) + [ROOT / "veri_seti_olustur.py"]
                    + [p for p in (ROOT / "data" / "v4" / "page_readings.csv", ROOT / "pyproject.toml", ROOT / "uv.lock")
                       if p.exists()]):
        rows.append(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(ROOT).as_posix()}")
    # LF line ends on every system, so that `sha256sum -c` reads the file names (3 Dec 2026)
    (out.parent / "code_manifest.sha256").write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    print(f"\nbitti: {out}\nsha256 {digest}")
    # step 6: the released data set (v5) = this build minus the columns of the author's feature selection
    if (ROOT / "data" / "manual" / "v5_feature_selection.csv").exists():
        run(py + ["dataset_v4/s6_release.py"], "6 yayımlanan veri seti v5 (data/dataset/v5/)")


if __name__ == "__main__":
    main()
