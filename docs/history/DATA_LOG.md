# Data set log (29 November – 2 December 2026)

The day-by-day log of the data set rebuild (data set v4), in Turkish, as written during the work. The earlier part of
the project log (pipeline v1–v3 and test runs on an earlier data set) is not part of this repository.

## 29 Kasım 2026 — veri setinin denetimi ve yeniden kurulması (v4)

Kullanıcı ham veri tablosunda bir ayrıştırma hatası (KTSKR yatırımcı sayısı) görünce çıkarmanın tamamının denetlenmesini, sütun tanımlarının
değiştirilmesini, her şeyin tek komutla yeniden üretilebilmesini ve bağımsız bir ajanın doğrulama yapmasını istedi. **Hiçbir model eğitilmedi.**
12 Kasım koşusunun kodu (`src/ipostreak`, `scripts`), verisi ve sonuçları değiştirilmedi; yeni iş `dataset_v4/` paketinde, çıktılar `data/v4/out/`.

- **Tek komut:** `uv run python veri_seti_olustur.py` (adımlar: `s0_universe` → `s1_pages` → `s2_results` → `s3_offer` → `s4_financials` →
  `s5_assemble`). Yalnız ayrıştırma: `--from 2`. Testler: `tests/test_dataset_v4.py` (19 test; bulunan her hata bir test).
- **Eski veride bulunan hatalar:** MAGEN halka arz değil (MAREN'in kod değişikliği, aynı arz iki kez); GMTAS arzsız işlem görme; LIDER, MHRGY,
  ZGYO başka şirketlerin belgelerine bağlıydı (üç harften kısa marka adları atılıyordu); KTSKR'de pay adedi yatırımcı sayısı sanılmıştı;
  düzeltilmiş sonuç duyuruları okunmuyordu (14 arz; NTGAZ 268.570 → 210.240); fiyat tespit raporlarının yalnız ilk 20 sayfası zayıf OCR ile
  okunmuş ve arz başına tek rapor bildirimi indirilmişti (77 arz için 122 ek belge indirildi). Evren 234 → 232.
- **Yeni yöntem:** sayfa önbelleği (sözcük koordinatlarıyla; taranmış sayfalar PP-OCR ile), koordinat tabanlı tablo okuma, her alan için iki
  bağımsız okuma ve durum harfi (A, B+, B, X), ham birimler (logaritma yok), belge alıntısı.
- **Sütun değişiklikleri (kullanıcı kararı):** C'den “zarar etti mi” ve “net kâr değişimi” çıktı; F/K, FD/FAVÖK, PD/DD, Net borç/FAVÖK, PEG
  eklendi (arz öncesi sermayeyle); iskonto O'ya taşındı. O'dan “borsada satış”, “Yıldız Pazar”, “fiyat aralığı” çıktı. D'den “sonuç duyurusu
  yok” ve “milyon TL başına yatırımcı” çıktı; arz sonrası F/K, PD/DD, FD/FAVÖK eklendi. R tanımları değişmedi, değerler yeni evrenle
  yeniden hesaplandı. Talep katı = talep edilen ÷ planlanan nominal.
- **Bağımsız doğrulama (D/O, rastgele 36 arz):** ilk karşılaştırmada 575 alanın 518'i aynı; ajan altı gerçek hata buldu, ikisi sistematikti
  (dağıtım tablosunun “planlanan” bölümüne yazılması, 15 arz; sermaye artırımı okunamayınca “tamamı ortak satışı” sayılması, 23 arz). Hepsi
  düzeltildi; yeniden karşılaştırmada 412 alanın 411'i aynı. Ayrıntı: `data/v4/verification/`, rapor §6.6.
- **Olay:** OCR'ı hızlandırmak için ekran kartında (DirectML) 4–5 paralel işlem çalıştırıldı; 14:33'te ekran kartı sürücüsü kilitlendi
  (DXGI_ERROR_DEVICE_HUNG, LiveKernelEvent 141) ve bilgisayar 14:37, 14:47, 14:49'da üç kez yeniden başladı (ikisi hata kodsuz, biri 0x124).
  OCR artık yalnızca işlemcide, iki düşük öncelikli işçiyle çalışıyor (`s1_pages.py --device cpu`, varsayılan); sayfa başına ~10 sn.
- **Açık:** fiyat tespit raporlarının OCR'ı sürüyor (C bloğu ve iskonto ona bağlı); SPK'nın resmî ilk halka arz tablosuna otomatik erişim
  reddedildi; 15 arzda sermaye okunamadı; izahnameler okunmadı. Liste: rapor §6.7, `data/v4/out/problems.csv`.

### 29 Kasım akşamı: C bloğunun yeniden yazılması, üç kör sınav, OCR bulguları

- **İlk finansal okuyucu geçemedi.** Bağımsız okuma (18 arz) 181 değerin 35'ini yanlış buldu; hiçbiri yanlış okunmuş rakam değil, hepsi yanlış
  sütun / tablo / birim seçimi. `s4_financials.py` baştan yazıldı: tablo bütün okunur (tek bilanço tablosu, tek gelir tablosu), tahmin sütunlu,
  yabancı paralı ya da birimi bilinemeyen tablo kaynak olmaz, özdeşlikler zorunlu (özkaynak ≤ toplam varlık, brüt kâr ≤ hasılat, toplam varlık =
  toplam kaynak), eski sütun yayımlanmaz, net borç yalnız nakit + iki ana borçlanma satırı okunmuşsa hesaplanır.
- **Kör sınavlar (çıktı karşılaştırmadan önce donduruldu, her seferinde iki ajan okudu):** ikinci örnek (16 arz) 96 değerde 10 yanlış (ATATP'de
  “mn TL” tablonun TL sanılması, 9 değer; BMSTL'de baş aşağı okunmuş bir sayı); üçüncü örnek (10 arz) 73 değerde 3 yanlış (TUREX'te net kârın
  bilançonun özkaynak bloğundan alınması; HUNER'de başka bir iskontonun halka arz iskontosu sanılması, durum A). Her neden için genel kural ve
  test eklendi (47 test). Düzeltmelerden sonra üç örnekte de yanlış yok, ama bu kör bir sonuç değil; son düzeltmelerden sonra kör sınav
  yapılmadı. Kör hata oranı %19 → %10 → %4.
- **OCR bulgusu:** motorun yazı yönü sınıflandırıcısı kısa rakam kutularını kimi zaman baş aşağı okuyor (“2019” → “6102”); en az 61 sayfa, 28 arz
  (`qa_ocr_flips.py`). Önlemler: ayıraçsız uzun sayı elenir, okunamayan başlık tarihi sütununu korur, finansal tablo sayfaları sınıflandırıcı
  kapalı ikinci kez okunur (4b adımı; iki okuma aynıysa B+, farklıysa X, boş hücre ikinci okumadan dolar).
- **İskonto okuyucusu yenilendi:** yalnızca raporun “halka arz iskontosu” dediği oran alınır (SUWEN %15 → %20, TCKRC %20 → %27, HUNER %15 → %20;
  çelişkiyle geri çekilen değer 11 → 1).
- **Süre:** işlemcide OCR sayfa başına 12–25 sn (üç çekirdekli işçi); ilk verdiğim tahminler (3 saat, 8–9 saat) yanlıştı. Kalan raporların
  okunması 30 Kasım sabahına sarkıyor.
- **Dürüst durum:** D ve O blokları tam ve doğrulanmış; C bloğu kısmi (rapor OCR'ı bitmedi) ve en zayıf blok; FAVÖK'e dayalı üç sütun pratikte
  boş. Ayrıntı: rapor §6.4, §6.6, §6.7, §6.9, §6.10.\n\n### 29 Kasım akşamı (2): Opus 5.5 bağımsız incelemesi ve sonrası

- **İnceleme (kullanıcının isteği; Opus 5.5, en yüksek düzey; salt okunur; tam metin `data/v4/verification/review_opus/review.md`):**
  C bloğu o hâliyle kullanılamaz. Hiçbir örneğe girmemiş arzlarda 5 şirkette 17 yanlış oran, 3'ü A durumunda: en yeni sütun kaybolunca eski
  sütunun güncel diye yayımlanması (HOROZ, BEGYO, DOFER, ISKPL), dokuz aylık sütunun mali yıl sanılması (SMRTG), düz yıl başlıklı projeksiyon
  tablosunun gerçek sanılması (GOKNR). D bloğunda bireysel sütunları “yüksek başvurulu bireysel” dilimi dışarıda bırakıyordu (43 arz; SUNTK %12 →
  %73); tam 1,0 olan üç talep katı dağıtımı ölçüyordu. O bloğunda fiyat aralığıyla satılan 4 arzın fiyatı t0'da bilinmiyordu. Raporda üç yanlış
  ifade vardı. İkinci OCR geçişi hangi tablonun seçildiğini değiştiriyordu (BALSU, AKHAN). Sağlam bulunanlar: 5. adımın aritmetiği, zaman
  tutarlılığı, D/O doğrulamasının yeniden üretimi, kör sınav protokolü.
- **Yapılanlar:** dönem kuralları yeniden yazıldı (en yeni sütun ya da hiç; listeleme ayında ya da sonrasında tarihli sütunu olan tablo
  projeksiyondur; bilanço en çok 8 ay eski olabilir; Nisan'dan sonraki listelemelerde mali yıl bir önceki yıl; mali yıl bilançoyla uyuşmazsa ikisi
  de geri çekilir; çeyrek sütunu çeyrek sonu; tek açıklama ara dönem grubuna yayılmaz); ayıracı bozuk tarih ve tutarlar onarılıyor; ikinci okuma
  yalnızca doğrular, çelişir ya da doldurur; bireysel sütunları iki dilimin toplamı; talebi açıklamayan üç duyurunun katı geri çekildi; talep
  katında A yalnızca yayımlanan tanım doğrulanınca; “EBITDA” etiketi; birim korumaları her tabloya; sayfa önbelleği özeti
  (`qa_manifest.py`); rapordaki yanlış ifadeler düzeltildi, inceleme bölümü eklendi (§6.11). 56 test.
- **Düzeltilmeyenler (karar bekliyor):** fiyat aralıklı 4 arz; arz sonrası oranların t1 bilgisi taşımaması; net kârın kapsamı; git deposu yok;
  önbelleğin ekran kartı olmadan aynı çıkıp çıkmayacağı sınanmadı.
- **Dördüncü kör sınav** (incelemeden sonraki hâl; 10 arz; `sample_C4.py`): sonucu rapor §6.6'da.

### 29 Kasım gecesi: OCR tamamlandı, gerçekleşen arz, son kör sınav

- **OCR:** bütün fiyat tespit raporları okundu (207 arz, 13.267 sayfa) 20:07'de. Son 3.750 sayfa kullanıcının izniyle tek bir ekran kartı işlemiyle
  ve `dataset_v4/gpu_watchdog.ps1` gözcüsüyle okundu (en çok 75°C, uyarı yok). Gözcü ilk yarım saatte yalnız başlatıcı süreci izliyordu (venv
  python.exe gerçek işlemi alt süreç olarak başlatır); düzeltildi. Finansal tablo sayfalarının ikinci okuması (1.576 sayfa) tamamlandı.
- **Kullanıcı kararı:** C bloğu arz öncesini anlatır; D'deki arz sonrası F/K ve PD/DD gerçekleşen arzla (yeni `s3b_realised.py`: fiilen ihraç edilen
  pay; 223/232 kesinleşti, 9 boş; plandan sapan MERCN, ENDAE, SERNT). Arz sonrası FD/FAVÖK çıkarıldı (arz öncesiyle aynı sayı).
- **Fiyat aralıklı 4 arz:** izahnameler okundu (HTTBT ve BIOEN'de bireysel tavandan; AYDEM'de aralık içinde 5 fiyat ya da fiyattan bağımsız; MERCN
  Borsa'da değişken fiyat). Karar veri seti tamamlanınca verilecek; dört arzı çıkarmak da seçenek.
- **Tek komutla yeniden kurulum:** `uv run python veri_seti_olustur.py --from 2` 4 dakikada; günlük `data/v4/build_2026-11-29_night.log`,
  önbellek özeti `data/v4/out/pages_manifest.csv`. C bloğu: bilanço 166, gelir tablosu 161 arz. Testler 61/61.
- **Beşinci kör sınav:** K–Z kodlarından 10 arz (`sample_C5.py`), sonucu rapor §6.6'da.

## 30 Kasım – 1 Aralık 2026 gecesi: boşlukların arz bazında analizi, izahnameler, yeniden üretilebilirlik

- **Belgeler:** izahnamenin bütün kısımları ve denetim raporları KAP'tan (istekler arası en az 4 sn, hiç 429 yok); KAP dondurulmuş dizinin
  dışında konu süzgeçsiz arandı (`s0f_kap_search.py`). 13 arzın KAP'ta izahnamesi yok (dizindeki bütün İzahname bildirimleriyle tek tek
  denetlendi); GESAN, KBORU, MARBL'in fiyat tespit raporu yok. OCR yalnız yönetici güç sınırıyla tek ekran kartı işlemi ve gözcüyle
  (`night_ocr.py`; yeniden başlatma yok, en çok ~63°C); sabahki yeni sayfalar işlemcide.
- **Yeni sütunlar:** fiyat istikrarı (133), fon kullanım yeri (iki bağımsız kodlama, 101/97/97), konsorsiyum liderinin son 365 gündeki arzı,
  firma yaşı (159), `x_financial_company`. İki belge (fiyat tespit raporu + denetim raporu, durum A2); elle değerler `data/manual/` (belge ve sayfayla).
- **İnceleme:** bir inceleyici ajan (`data/v4/verification/review_night/review.md`); uygulananlar ve uygulanmayanlar rapor §6.13'te.
- **Yeniden üretilebilirlik:** `veri_seti_olustur.py --offline` beş kez baştan; kurulum 2=3 ve 4=5 bayt bayt aynı (son sha256 a39df1c1…,
  `data/v4/repro/repro.json`, anlık görüntü `data/v4/snapshots/2026-12-01_final/`). Denetim iki gerçek hata buldu ve düzeltildi: KAP arama
  bulgularının üzerine yazılması (MEDTR, PNLSN, SUNTK, KCAER) ve envantere girmeyen ATATP, KIMMR izahnameleri. 92 test.
- **Açık:** kiralama yükümlülüklerinin net borca girip girmeyeceği, TMS 29 işareti, günlük alım sütunu, fiyat aralıklı 4 arz, 2020 arzlarıyla
  lider penceresi, fiyat istikrarı ve fon kullanımı için ~22.000 okunmamış taranmış izahname sayfası (kullanıcı kararı). Model eğitilmedi.

### 1 Aralık gündüz: okunmamış izahname sayfaları ve kapatılabilen diğer sütunlar

- Güç sınırlı tek GPU işlemiyle ~36.000 taranmış izahname/denetim raporu sayfası okundu (`s1c_prospectus_sweep.py`, üç tur; derleme
  betiğine eklendi). Yeni kurallar (97 test): borç etiketleri ve "borç satırı yoksa 0" (yalnız blok tamamen borç dışı satırlardan oluşuyorsa),
  çift dipnot numarası, izahnamenin ortaklık tablosu, bitişik iskonto, madde 6.1.3, 28.2 paragrafı, izahname konusuyla yayımlanmış satış
  duyuruları. Fon kullanımı 4. ve 5. parti iki bağımsız kodlayıcıyla.
- Kapsam (sabah → akşam): fiyat istikrarı 133 → 211; fon kullanımı 101/97/97 → 189/183/186; firma yaşı 159 → 186; FD/FAVÖK 69 → 76.
- Son iki derleme bayt bayt aynı (sha256 2874e244…). Kör örneklem C6 ONRYT'de yanlış bir kuruluş yılını yakaladı; kural düzeltildi.
- Açık: FD/FAVÖK ve net borç/FAVÖK'te ~144 "basılı ama okunamadı" hücre, AKFYE sermayesi/iskontosu, kiralama tanımı, TMS 29, fiyat aralıklı 4 arz.

## 2 Aralık 2026 — tek komutla yeniden üretim ve eksik hücre ajanları

**Yeniden üretim (boş önbellekten).** Sayfa önbelleği günlerce, değişen sayfa seçim kurallarıyla büyüdü; boş önbellekten ilk deneme 489 yerine 498 boş hücre verdi (18 hücre farkı). Çözüm: hangi sayfaların okunduğu artık bir girdi: `data/v4/page_readings.csv` (`tools/sayfa_okuma_listesi.py`; 2995 belge, 63.502 OCR sayfası ve ana okuması, 2497 ikinci okuma), `veri_seti_olustur.py` adım 1m-1n. `OCR_HAFIZA` ortam değişkeni eski bir önbellekteki okumayı (PDF sha256'sı tutarsa) yeniden kullanır. OCR belirlenimciliği: `tools/ocr_tekrar_testi.py`, 240 sayfada 19.030 sayıdan hiçbiri değişmedi. Sonuç: `AIE683-paper/temiz_kurulum2` (boş önbellek) = build17 = build16; veri seti sha256 f585ca6f…, durum tablosu ve 34 çıktı dosyası bayt bayt aynı.

**Eksik hücre ajanları** (`data/v4/verification/gap_agent/`, `tools/eksik_ajan/`): okuyucu A, kör okuyucu B, düzeltme okuyucuları C1/C2, dönem okuyucuları P1/P2; yalnız iki bağımsız okumanın aynı verdiği değerler `fin_manual.csv`'ye girdi (yeni `unit` sütunu; `fy`/`bs_date` satırları). Model sütunlarında boş hücre 862 → 489. Mevcut değerlerde bulunan hatalar düzeltildi (PENTA USD tablosu, PSGYO ×1000, CONSE, CVKMD, KLSER, GLRMK, ODINE, UNLU, ATATP, EYGYO; eski dönemler GZNMI, SMRTG, MCARD). Açık kaynak değerlendirmesi: yaklaşık 16 hücre (BIST işlem görmeye başlama duyuruları). Kalan kararlar kullanıcıda. Testler 130. Model eğitilmedi.

**Astra karşılaştırması (2 Aralık öğleden sonra).** `dataset_astra.csv` hücre hücre karşılaştırıldı (38 arz). Sayfa görüntüsünde doğrulanıp girildi: AHGAZ FY2021 yeniden düzenlenmiş gelir tablosu ve amortisman (6 model hücresi), LXGYO amortismanı (blok toplamı 1 TL içinde), 38 dönem/bilanço tarihi alanı; GLRMK bilanço tarihi 2024-12 -> 2024-09 düzeltildi (`tools/eksik_ajan/astra_katki.py`). Reddedilenler (bizim değer doğru): PENTA, PSGYO, UNLU, CONSE, ODINE, FZLGY, GZNMI, SMRTG, MCARD, ONRYT. Boş hücre 489 -> 483 (build18, sha256 f9d164af...).

**v4.1 donduruldu ve veri seti raporu (2 Aralık akşam).** Anlık kopya `data/v4/snapshots/2026-12-02_v4.1/` (sha256 f9d164af...). Yeni rapor `AIE683-paper/veri_seti_v4_1.html` (`report_src/veri_seti_v41.py` + `veri_seti_v41_sablon.html`): bütün veri seti hücre hücre (durum renkleri, boşluk nedeni, ajan notu), sütun kapsamı, eksik analizi. 180 bekleyen boşluk 13 kategoride (K1-K13; 42 hücre ek kontrolle denenebilir: K7 blok toplamı, K8 üçüncü kodlayıcı, K10 kuruluş yılı, K12 sınır kontrolü). Ayrıca: tek okumalı (B) sütunlar için kör örneklem önerisi; 13 yeni payı olmayan arzda x_new_shares_nominal boş (0 olmalı), KTSKR gerçekleşen yeni pay 0 olmalı.

**Astra v4 hata raporu (2 Aralık gece, v4_verisetindeki_hatalar.html, 147 hücre):** 142 öneri birebir uygulandı, 5 bilerek uygulanmadı (AKFIS/BORLS/SEGMN bireysel-kurumsal talep katında ilk grup tahsisi paydası: 164 arzın tanımı karışmasın diye sütun kararına bırakıldı). Değişiklikler: arz fiyatı belgedeki fiyat (bülten baz fiyatı fiyat adımına yuvarlıyor; AVPGY, BORLS, LILAK, SNICA); toplam talep katı = talep / planlanan arz (ek satış hariç, satış öncesi ilan), basılı kat yalnız yedek (TL yazılmış talep ve dağıtım sütunu tekrarı korunur: DCTTR, KBORU, MARBL); t0 aynı gün okunan son belgeye kaydırıldı (23 arz, 10 sn - 3 sa 50 dk; known_at_t0 artık t1 sonrası belgeyi almaz); 7 arzda gerçekleşen yeni pay (data/manual/realised_manual.csv); 13 arzda yeni pay 0; kuruşlu sermayeler ve MTRKS (offer_manual override); bireysel dağıtım oranı nominal tutarlardan; nihai fiyattaki iskonto aralıklı arzlarda doğrusal; IHAAS (68,86/0/0) ve SDTTR (wc 10) kullanıcı kararıyla. build22 sha256 410647e1..., boş C/O/D 460 -> 443, 130 test. Açık: HATSN (2023-09-22) evrende yok (KAP isim eşleşmesi başarısız); diğer elenen adaylar kontrol edilmeli.
