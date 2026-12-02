# Veri seti v4: bağımsız gece incelemesi (1 Aralık 2026, 03:40-05:00)

Kapsam: kurallar, kod ve şu an `data/v4/out/` altında duran değerler. Hiçbir ağır iş, OCR, ekran kartı işi ya da
`veri_seti_olustur.py` çalıştırılmadı. Yapılanlar: kodun okunması; adımların fonksiyonlarının, proje dışındaki kazıma
betiklerinden, yalnız okuyarak çağrılması (önbellekten sayfa metni, `statements()`, `years_in()`, `discount_readings()`);
`tests/test_dataset_v4.py` (önbelleksiz, `-B -p no:cacheprovider`: 88 test geçti); PyMuPDF ile tek tek sayfa görüntüsü
(`img/` altında 24 PNG). Projeye yazılan tek şey bu dosya ve `img/` altındaki PNG'ler.

İncelenen durum (dosya saatleri): `dataset_v4.csv` 03:35:28, `fin_wide_final.csv` 03:35:23, `fin_wide_bdr.csv` 03:33:49,
`fin_wide.csv` **01:59:46**, `s4_financials.py` **03:31:25**, `data/v4/docs/LXGYO.json` **03:44:57**, `qa_gaps` çıktıları
03:36:26. Arka planda OCR sürüyor (bkz. 0.1).

---

## 0. Önce okunması gereken iki durum notu

**0.1 Arka plandaki OCR şu an ekran kartında çalışıyor.** `data/v4/night_ocr.log`: "03:48:31 pages:data/v4/out/ocr_unread.csv:
GPU process 21156, watchdog 9824"; daha önce "bdr: GPU process 12560", "ftr: GPU process 7164". `dataset_v4/night_ocr.py`:
`GPU_UNTIL = dt.datetime(2026, 12, 7, 0, 0)` ("23:36 on 30 Nov the user lifted the 07:00 limit"). Kullanıcının kalıcı kuralı
("No GPU jobs on this PC": 29 Kasım'da üç, 30 Kasım'da tek izlenen süreçle bir kez daha yeniden başlatma; ekran kartı ne
kullanılır ne önerilir) ile çelişiyor. Veriyle ilgili değil ama en acil risk; kullanıcıyla teyit edilmeli. Ben hiçbir sürece
dokunmadım.

**0.2 Şu anki veri seti tek bir kod ve girdi durumundan üretilmemiş.** Fiyat tespit raporu okumaları (`fin_wide.csv`,
`fin_readings.csv`) 01:59'daki kodla üretildi; 1 Aralık'ın fiyat tespit raporu kuralları (`s4_financials.py` 03:31) bu
değerlere yansımadı. Örnek: BAHKM'ın amortismanı hâlâ yeni kuralın düşürdüğü "Amortisman Giderleri" satırından (bkz. 3, #3).
Belge listeleri s5'ten sonra değişti (LXGYO.json 03:44:57; "Konsolide Olmayan" rapor s5'te hâlâ kullanılıyordu, bkz. 3, #4).
`qa_gaps` (03:36) s3d'nin (03:34) görmediği OCR sayfalarını gördü: SMRTG `izahname_1009748_1.pdf` s.38 ve SUNTK
`izahname_1026063_1.pdf` s.7'de 26.5 cümlesi var ve mevcut kural onları yakalıyor (denedim), ama veri setinde ikisi de boş.
Sonuç: şu anki hiçbir değer "bu kodun çıktısı" diye alıntılanmamalı; OCR durduktan sonra tek komutla, sırayla yeniden kurulmalı.

---

## 1. Öncelikli liste

### Kritik

**K1. O bloğuna t1 bilgisi sızıyor: satış duyurusuyla sonuç duyurusu çeliştiğinde sonuç duyurusunun "planlanan" toplamı
kazanıyor.** `s3_offer.py`: `base = put("offered_base", prefer="sonuc" if sonuc_ok else None)`. Sonuç duyurusunun "planlanan"
sütunu, iptal edilen ortak satışını ya da kullanılan ek satışı içerebiliyor; bu da doğrudan talebin sonucudur.
- SEGMN: satış duyurusu (`tssd_1299930_1.pdf` s.1, görüntüyle doğrulandı) "35.000.000 TL ... yeni pay ile mevcut ortakların
  ... 24.000.000 TL olmak üzere, toplam 59.000.000 TL". Veri seti: x_shares_offered_nominal 35.000.000, o_offer_size_tl
  1.050.000.000 (t0'da 1.770.000.000), o_free_float_pct 19,55 (t0'da 32,96), o_share_existing_pct 0 (t0'da 40,68). Talep
  39.381.294 < 59.000.000: ortak satışı iptal edilmiş; bu bilgi t0 sütunlarına girmiş.
- AKFIS: satış duyurusu okuması 95.487.612 (yeni 66.841.328), sonuç 66.841.328 kazanmış; o_share_existing_pct 0,
  o_free_float_pct 10,50 (t0'da yaklaşık 15,0). Talep 76.436.393 (OCR okuması; görüntüyle bakmadım).
- BORLS: satış duyurusu 47.000.000, sonuç 51.700.000 = 47 milyon × 1,10: kullanılan ek satış dahil (has_additional_sale 1,
  talep 230 milyon). Sütun tanımı "additional sale excluded" diyor.
- Yalnız sonuçtan gelen offered_base 49 arzda var; bunlarda aynı sızıntı fark edilemez. Öneri: O sütunları yalnız t0
  belgesinden; çelişkide t0 belgesi ya da X; sonuç duyurusu yalnız okuma doğrulaması için.

**K2. O bloğunun bazı değerleri t0'dan günler sonra yayımlanan belgelerden geliyor.** t0 = t1'den önceki son
tssd/ftr/izahname/birincil (`s5_assemble.py` satır 146); `izahm` ve `bdr` bu listede yok, ama okunuyorlar. Fiyat istikrarı
değerinin tek kaynağı t0'dan sonra yayımlanan 5 arz var: ARASE (+4,2 gün, `izahname_974479_1.pdf`), ASTOR (+8,1 gün,
`izahname_1095003_1.pdf` "İzahnamede Meydana Gelen Değişiklikler"), CWENE (+5,8 gün, "İzahnamedeki Değişiklikler"),
PASEU (+3,9 gün), HRKET (+3,8 gün). Fon kullanım kodlamasının pasajı t0'dan sonra yayımlanan 6 arz var: ASTOR, EKSUN, EUPWR,
PASEU, SEGMN (+10 gün, `izahname_1301370_1.pdf` "İzahnamedeki Değişiklikler"), SARAE. t0'dan sonra yayımlanan 26 `bdr`
bildirimi de var (çoğu dakikalar sonra; BRLSM 1 saat). Öneri: her değerin kaynağının yayım zamanı ≤ t0 olsun ya da t0
tanımı değişsin; kaynağın zamanı sütun olarak saklansın.

**K3. `o_price_stabilisation` iki farklı mekanizmayı karıştırıyor ("günlük alım uygulaması" = 1 kuralı savunulamaz).**
İzahnameler günlük alım taahhüdünü açıkça fiyat istikrarından ayırıyor:
- ALFAS `izahname_1076864_1.pdf` s.34 (görüntü): "26.5. Fiyat istikrarı işlemlerinin planlanıp planlanmadığı:
  Planlanmamaktadır. Halka Arz Eden Pay Sahibi'nin Günlük Alım Emri Taahhüdüne ilişkin açıklamalara ... 27.4 numaralı
  bölümünde yer verilmektedir." Aracı kurum Deniz Yatırım, yani BIGCH'in kurumu.
- QUAGR `izahname_920710_1.pdf` s.30, HEDEF `izahname_969098_1.pdf` s.35, MACKO `izahname_1102736_1.pdf` s.47: "26.5 ...
  yoktur / planlanmamaktadır. 26.6 Halka arz teşvikleri: günlük alım emri taahhüdü ... 5 işlem günü".
- `DAILY` düzenli ifadesi yalnız "günlük alım **uygulaması** süresi" kalıbını tanıyor. Aynı mekanizmayı Info Yatırım "günlük
  alım **emri taahhüdü** süresi" diye yazıyor. Böylece aynı şey bir kurumda 1, ötekinde 0 oluyor. Kural BIGCH'in kendi OCR
  metninde de çalışmıyor ("gunluk alum uygulamasi siresi", `izahname_1143529_1.pdf` s.49); test yalnız temiz metinle geçiyor.
- Öneri: `o_price_stabilisation` yalnız 26.5 (ve 26.5.1-3) olsun. Ayrı bir sütun açılsın: `o_daily_purchase` (0/1, gün
  sayısı, kaynak tutarı); kaynağı 26.6/27.4.

**K4. Firma yaşı kuralı (1 Aralık, tırnaklı kısa ad) bağlı ortaklığın kuruluşunu ihraççınınki diye alıyor.** İki yanlış
değer, ikisi de sayfa görüntüsüyle doğrulandı:
- ENDAE: veri seti 2010, yaş 15. Sayfa: "Şirket 1993 yılında 'Enda Enerji Üretim ve Dağıtım A.Ş.' unvanıyla kurulmuş"
  (`ftr_1385629_1.pdf` s.20), yani yaş 32. 2010, "Enda'nın tek pay sahibi olduğu Tirenda Tire Enerji Üretim A.Ş.
  ("Tirenda") kurulmuştur" cümlesinden geliyor (s.25). İki neden var. `about_issuer` içindeki `first in q.group(0)` bir alt
  dizi denetimi: "enda", "tirenda" içinde geçiyor. "tek pay sahibi olduğu" da OTHER'da yok (yalnız "sahip olduğu" var).
  Doğru cümle ise sayfa başlığıyla birleştiği için "Şirket," ile başlamıyor ve reddediliyor.
- HEDEF: veri seti 2012, yaş 9. Sayfa: "Şirket, 22.02.2011 tarihinde Hedef Finansal Hizmetler A.Ş. unvanı ile ...
  kurulmuştur" (`ftr_969105_1.pdf` s.7), yani yaş 10. 2012, "(Hedef GSYO) ... 29.03.2012 tarihinde ... kurulmuştur"
  cümlesinden (s.13): %74,92'si alınan bir iştirak.
- Öneri: ad denetimi tam sözcükle yapılsın. Kısa adın parantezli tanımı ihraççının unvanından gelmiyorsa reddedilsin.
  İzahnamenin sabit maddesi 6.1.3 "İhraççının kuruluş tarihi" birinci kaynak olsun (bkz. 2, I10).

**K5. Şu anki değerler karışık durumdan (bkz. 0.2).** Yeniden kurulmadan alıntılanmamalı.

### Önemli

**I1. EBITDA hesabı kısmi amortisman satırını alıyor ve raporun kendi FAVÖK'ünü eziyor.** 1 Aralık kuralı yalnız
"Amortisman giderleri"ni düşürüyor. "Amortisman ve itfa payları/giderleri" (gider kırılımları) hâlâ okunuyor.
- CVKMD: x_depreciation 115.084. Bu, "Genel Yönetim Giderleri" tablosundaki "Amortisman ve itfa payları" satırı
  (`ftr_1130659_1.pdf` s.19, görüntü). Aynı sayfa "FAVÖK Marjı %49,8" diyor; raporun FAVÖK'ü 481.804.225 (B+), hesaplanan
  x_ebitda 420.535.228 (-%12,7). Fark %25'in altında kaldığı için problems.csv'ye de düşmüyor.
- Benzer olarak inanılmaz küçük amortismanlar: ASTOR 264 TL (B, `ftrannex_1091114_1.pdf` s.8), GOLDA 15.888 (B+), ADGYO
  83.317 (B+). Yayımlanan 99 amortismandan 25'inin satırında "düzeltme" yok.
- Öneri: amortisman yalnız nakit akış düzeltme satırından ya da "niteliklerine göre giderler" toplamından alınsın. Hesaplanan
  ve raporun FAVÖK'ü %5'ten fazla farklıysa X olsun. Amortisman/hasılat ya da amortisman/esas faaliyet kârı için alt sınır
  konsun.

**I2. Konsorsiyum lideri sayımı ad değişikliğini ve eş liderleri görmüyor; t0'ı önceki kurulumdan okuyor.**
- GLRMK o_lead_ipos_365d = 0. "QNB FINANS YATIRIM" (OZYSR 29.05.2024, HOROZ 07.06.2024) ile "QNB YATIRIM" (GLRMK t0
  31.12.2024) ayrı sayılıyor; doğrusu 2. Bu, KAP yayıncı unvanlarından çıkarım: aynı kurumun yeniden adlandırılması. Sayfa
  görüntüsü yok, kaynak KAP üst verisi.
- EKIM izahname kapağı (`izahname_1621257_1.pdf` s.1, görüntü) iki satış aracısı sayıyor: Ak Yatırım ve Vakıf Yatırım.
  İzahname ve fiyat tespit raporunu Vakıf yayımlamış; sayım yalnız Ak (sonuç duyurusu yayıncısı) üzerinden yapılıyor.
- `s3c_lead_manager.py` t0'ı `offer_wide.csv`'den arıyor ama orada t0 sütunu yok; sonra önceki kurulumun `dataset_v4.csv`
  dosyasına düşüyor. Temiz bir kurulumda t0 = ilk işlem günü olur (bkz. 6, R2).
- Durum "A" yalnız iki yayıncının aynı olduğunu söylüyor, sayının doğruluğunu değil.

**I3. s4d'nin "eski bilançoyu koru" kuralı (REEDR) s4'ün temel kuralıyla çelişiyor.** s4 "an older column is never taken"
diyor. s4d ise daha yeni bilanço bir kez yanlış okununca (`izahname_1193519` 30.06.2023, özkaynak 12.554.286) öteki belgenin
31.03.2023 bilançosunu yayımlıyor. Sonuç: REEDR x_equity 1.294.860.652 ve c_pb 5,60. İki kör okuyucunun 30.06.2023 toplam
özkaynağıyla (1.519.335.990) c_pb yaklaşık 4,77 olur. Toplam varlıklar 2.490.862.890 (B) doğru okunmuştu ama o da atıldı.
Halka arzdan önce bedelli sermaye artırımı ya da yeniden değerleme yapan bir GYO'da 3-6 ayda 2 katlık özkaynak artışı
gerçektir; kural böyle bir doğru değeri de atar. Öneri: tutarsız kalemleri X yapmak ya da elle girmek (M), eski döneme
dönmemek.

**I4. Borçlanma tanımı arzdan arza değişiyor (kiralama yükümlülükleri).** KOTON'da "başka satırda aynı tutar" kuralı (A2)
kiralamasız satırı seçti: debt_short 1.091.519.875 (grup satırı 2.238.204.736), debt_long 107.889.1xx (grup 1.478.050.xxx).
MASFN ve LXGYO'da satır kiralamayı içeriyor (MASFN debt_long 429.521.896 = banka 322.309.160 + kiralama 107.212.736).
TFRS 16'dan sonra FAVÖK kira giderini içermiyor; FD/FAVÖK'te net borç kiralamayı ya hep içermeli ya hiç. Öneri: "Kiralama
işlemlerinden borçlar" ayrı okunsun; net borç tek tanımla kurulsun; `x_lease_in_debt` işareti eklensin.

**I5. Fon kullanım payları normalize değil; "0" doldurma kuralı bir karşı örnekte yanlış.** Pay toplamları: EUPWR 142,5;
KAYSE 110; ASTOR 107,5; ISKPL 97,5; OBAMS 95; SEGYO 90. Aralıkların orta noktası toplanınca "payı" ölçmüyor (EUPWR yatırım
97,5 ve işletme sermayesi 30 aynı anda olamaz). SEGYO `izahname_1033112_1.pdf` s.18 (görüntü): %60-70 borç, "kalan
%20-30" konut projesi, "kullanılmayan kısım olması durumunda" İzmir deprem güçlendirme. s3g kalan %10'u "other 0" yazıyor;
"listelenen kullanımlar gelirin tamamıdır" varsayımı bu sayfada tutmuyor. Öneri: toplamı 100'e normalize etmek ya da
aralığı (alt/üst) yayımlamak; toplam 100 ± 5 değilse sıfır doldurmamak. Şu an yalnız 44/232 kodlu.

**I6. Finansal şirket kuralı yalnız boşluk etiketi ve adla çalışıyor.** `FIN_FIRM` aracı kurumları kaçırıyor: A1CAP
("A1 CAPITAL YATIRIM", c_ev_ebitda 3,38 yayımlanmış) ve SKYMD ("SEKER YATIRIM", marj %0,17). UNLU ve BULGS (GSYO, marj
%281) da dışarıda. Kural s5'te uygulanmıyor: listede olan OYYAT'ın (aracı kurum; "hasılat" menkul kıymet satışlarını
içeriyor) c_profit_margin_pct 0,73, c_ev_ebitda 8,66 ve c_netdebt_ebitda 0,64 değerleri yayımlanmış. Aynı listedeki öteki 10
şirket ise "not defined" etiketi taşıyor. Öneri: `x_financial_firm` sütunu (izahnamedeki faaliyet/NACE ya da KAP sektörü) ve
s5'te tutarlı uygulama.

**I7. TMS 29 kırılması.** 2023 yıl sonundan itibaren denetimli tablolar satın alma gücüne göre yeniden düzenlenmiş:
BAHKM `izahname_1320653_3.pdf` s.14, SEGMN `izahname_1299915_1.pdf` s.11, EKIM s.9, LXGYO s.10 başlıkları. Önceki yıllar
nominal. Bu yüzden c_revenue_growth_pct ve c_peg örneklemin bir kısmında reel, bir kısmında nominal (2022'de enflasyon %70-85).
F/K da net parasal kazanç/kayıptan etkileniyor: SEGMN'de net parasal kayıp -486.624.321, net kâr 15.513.477, c_pe yaklaşık
278. Öneri: `x_tms29` işareti; c_peg'i bırakmak ya da yalnız TMS 29 içinde tanımlamak.

**I8. Sermaye kuralları yanlış aday üretebiliyor.** `FTR_CAPITAL[0]` SVGYO'da "çıkarılmış sermayesi 28.875.628,04 TL nakden
artırılmış" (`ftr_1560380_1.pdf` s.10) cümlesini sermaye diye okudu. Satış duyurusu (874.600.000) kazandığı için zarar
olmadı; satış duyurusu olmayan bir arzda yanlış değer B olarak yayımlanırdı. ctx süzgecinde "artırılmış/nakden/bedelli" yok.
İzahname kapağı (izkapak) EKIM'de offered_base'i 132.000.000 okudu: yalnız yeni pay; kapakta 30.000.000 ortak satışı da var.
Sonuç duyurusu kurtardı; o yoksa yanlış değer yayımlanırdı.

**I9. Boşluk nedenleri, anahtar sözcük bulunmasını "basılı" sayıyor.** Ayrıntı bölüm 2'de. Kısaca: fiyat istikrarında
"basılı" denen 19 arzın 7'si TCMB/enflasyon ya da DFİF metni, 2'si kilitlenme istisnası. EBITDA kalıbı "amortisman"
içerdiği için hemen her rapor "basılı" görünüyor. Fon kullanımında 105 eşleşmeden yalnız 22'sinde % işareti var. Metin
katmanlı taranmış sayfa "okunmamış" sayılıyor.

**I10. Firma yaşı sabit madde 6.1.3'ü kullanmıyor; bölünme ve dönüşümler tanımsız.** Her izahnamede "6.1.3. İhraççının
kuruluş tarihi ve süresi" var: ATATP `izahname_937342_1.pdf` s.40 "Şirket 24.02.1997 tarihinde ... tescil edilerek",
LXGYO `izahname_1560407_1.pdf` s.69. Bölünmeyle kurulan şirketler yaş 0-1 alıyor: EYGYO ("tam bölünme yoluyla 15 Eylül 2021
... kurulmuştur", `izahname_1088196_1.pdf` s.12), KZBGY ("Sinpaş GYO bünyesinden kısmi olarak bölünerek 30 Mart 2021"). Tanım
bunu söylemeli ya da ayrı işaret konmalı.

**I11. Fiyat aralığıyla satılan 4 arzda (BIOEN, AYDEM, MERCN, HTTBT) o_price ve buna bağlı her O/C değeri t0'da
bilinmiyordu.** Bunlar problems.csv'de var, ama değerler durum değişmeden yayımlanıyor. Öneri: t0 modelleri için X ya da
aralığın orta noktası.

### Küçük

- M1. `s3d_prospectus_facts.py` belge dizesi "first part, first 45 pages" diyor; kod bütün sayfaları okuyor (`MAX_PAGE`
  kullanılmıyor).
- M2. `dataset_v4_columns.csv`'de C sütunlarının kaynağı hâlâ "price determination report"; değerlerin bir kısmı denetim
  raporundan (src bdr/both). Tanımlar güncellenmeli.
- M3. MTRKS x_capital_before 19.500.604: 7.419.980 / %38,05 bölmesinden türetilmiş, hiçbir sayfada basılı değil. Aynı raporda
  "Pay Adedi 19.500.000" basılı (`ftrannex_921226_1.pdf` s.54, görüntü). KTSKR de türetilmiş. Etki %0,003 ama "her değer bir
  sayfaya bağlı" ilkesine aykırı.
- M4. Fiyat istikrarı düzenli ifadeleri bitişik OCR'ı kaçırıyor: CVKMD "fiyatistikrariislemleriplanlanmamaktadir"
  (`(?<!\w)` yüzünden); NETCD "planlarmamaktadir".
- M5. 14 `ftrannex` dosyasının yayım zamanı yok (MEDTR, MANAS, ORCAY, IHAAS, PNLSN×3, SUNTK×4, KCAER×3); zaman denetimi
  yapılamıyor.
- M6. NOTE_PAGE kuralı yalnız `bdr` için. Fiyat tespit raporları da iştirak tablolarını basıyor (ISSEN tipi risk ftr tarafında
  sürüyor).
- M7. "Ana pay sahipleri" (`sh`) sayfalarını hiçbir değer kuralı okumuyor. `izahname_capital` yalnız `izahname` türünün ilk 60
  sayfasına bakıyor, `izahm`'e bakmıyor; tablo kuralı (`FTR_CAPITAL[4]`) yalnız ftr'de çalışıyor. Bu sayfaların OCR'ı şu an
  boşa.
- M8. LXGYO'da (şu anki çıktı) bilanço konsolide raporlardan (`izahname_1560469_1.pdf`), gelir tablosu konsolide olmayan
  rapordan (`izahname_1560471_1.pdf`) geliyor. Tek arzda iki raporlama birimi karışıyor; yeniden kurulumla düzelmesi
  beklenir, denetlenmeli.

---

## 2. Görev 1: Sütunlar (t0/t1, ileri bakış, tanım)

| Sütun | Değerlendirme | Öneri |
|---|---|---|
| o_price | Sabit fiyatlı arzda t0'da biliniyor. Fiyat aralıklı 4 arzda t1 bilgisi (I11). Çelişkide `bulten` (ilk işlem günü referans fiyatı) tercih ediliyor; çelişki şu an 0. | Aralıklı arzda X ya da orta nokta; bulten yalnız doğrulama. |
| o_offer_size_tl, o_free_float_pct, o_share_existing_pct | Tanım doğru; uygulama K1'deki t1 sızıntısını taşıyor (SEGMN, AKFIS, BORLS). | Yalnız t0 belgesi. |
| o_has_additional_sale | Satış duyurusu yoksa kapaktan "0" çıkarımı yapılıyor (BOBET, KTSKR, KIMMR, CEMZY, EGEGY, EKIM). Kapakta ek satışın hiç geçmemesi, ek satış olmadığını kanıtlamaz. | Kapaktan yalnız 1; 0 için izahname 25.x maddesi. |
| o_valuation_discount_pct | t0, sağlam. Sınamalarım doğru çıktı (ARASE 16,0; MTRKS 15,2). | - |
| o_price_stabilisation | K3: iki mekanizma karışıyor. Kaynak t0 sonrası olabiliyor (K2). | Yalnız 26.5; ayrı `o_daily_purchase`. |
| o_proceeds_* | Paylar normalize değil (I5); yalnız %19 dolu; bazı pasajlar t0 sonrası (K2). | Normalize ya da aralık; tarih denetimi. |
| o_lead_ipos_365d | Ad değişikliği ve eş lider sorunu (I2). İlk yıl (28.01.2022 öncesi) penceresi kesik, sayılar sistematik olarak düşük. | Kurum kimliği sözlüğü, eş liderler; ilk yılda X ya da 2020 arzlarıyla tamamlama (BIST bülteni elde). |
| c_firm_age_years | K4, I10. Ay bilgisi atılıyor (yıl farkı). | 6.1.3 birinci kaynak; bölünme işareti. |
| c_mcap_tl | t0; doğru. | - |
| c_profit_margin_pct, c_roe_pct | Net kâr (toplam) ile özkaynağın (toplam, azınlık dahil) aynı birimden gelmesi gerekiyor; LXGYO'da ana ortaklık payı kullanılmış (bkz. 3, #4). | Toplam ya da ana ortaklık, tek tanım; `net_profit_parent` zaten okunuyor. |
| c_revenue_growth_pct, c_peg | TMS 29 kırılması (I7); c_peg yüksek enflasyonda nominal büyümeyle anlamsız, %56 dolu. | c_peg bırakılsın; büyümeye `x_tms29` işareti. |
| c_ev_ebitda, c_netdebt_ebitda | EBITDA kısmi amortisman (I1), kiralama tanımı (I4), finansal şirketler (I6). | I1, I4, I6'daki düzeltmeler. |
| c_equity_to_assets_pct, c_pb, c_pe | Bilanço tarihi "en son bilanço" değil, bazen daha eski (I3, REEDR). | I3. |
| d_* | t1; tanımlar tutarlı. Satış yöntemi (talep toplama / borsada satış) t0'da biliniyor ama yalnız D'nin boşluk nedeni olarak görünüyor (136 hücre). | Ayrı O sütunu. |

Eklenebilecek sütunlar (kaynakları elde):
- `o_daily_purchase` (0/1, gün, kaynak tutarı): izahname 26.6/27.4. Örnekler: QUAGR `izahname_920710_1.pdf` s.30, HEDEF
  `izahname_969098_1.pdf` s.35, BIGCH `izahname_1143529_1.pdf` s.49, ALFAS s.34.
- `o_lockup_days` (satmama taahhüdü): fiyat tespit raporunun özet kutusu. Örnekler: ELITE `ftr_975450_1.pdf` s.12 "180 gün",
  OBASE `ftr_1047476_1.pdf` s.10 "1 yıl"; izahname 27.x.
- `o_sale_method` (sabit fiyatla talep toplama / Borsa'da satış): satış duyurusu ve izahname 25.x. Örnek: ARASE "Sabit
  Fiyatla Talep Toplama Yöntemi".
- `o_planned_retail_pct`: satış duyurusundaki dağıtım esasları. Planlanan pay t0'da biliniyor; d_alloc_retail_pct t1.
- `x_tms29`, `x_financial_firm`, `x_lease_in_debt`, `x_source_publish_ts` (her değerin kaynağının yayım zamanı).

---

## 3. Görev 3: Doğruluk (sayfa görüntüsüyle)

Aşağıdaki 26 satırın hepsi sayfa görüntüsüyle karşılaştırıldı (40'tan fazla tekil değer). Görüntüsüz iki fark (GLRMK,
REEDR) tablonun altında ayrıca yazıldı. PNG'ler `img/` altında.

| # | Kod | Sütun / girdi | Veri setindeki değer | Sayfadaki değer | Belge, sayfa | Sonuç |
|---|---|---|---|---|---|---|
| 1 | ENDAE | c_firm_age_years (kuruluş) | 15 (2010, B) | 1993, yaş 32 | `ftr_1385629_1.pdf` s.20 (2010 = Tirenda, s.25) | **FARKLI** |
| 2 | HEDEF | c_firm_age_years (kuruluş) | 9 (2012, B) | 22.02.2011, yaş 10 | `ftr_969105_1.pdf` s.7 (2012 = Hedef GSYO, s.13) | **FARKLI** |
| 3 | BAHKM | x_depreciation, buna bağlı x_ebitda, c_ev_ebitda, c_netdebt_ebitda | 3.195.110 (B); 97.876.426; 23,70; 0,252 | Nakit akış "Amortisman ve itfa gideri ile ilgili düzeltmeler" 2023: 8.584.761; buna göre 103.266.077; yaklaşık 22,46; 0,239 | `izahname_1320653_3.pdf` s.14; 3.195.110, `ftr_1320643_1.pdf` s.50'deki "Amortisman Giderleri" (üretim giderleri kırılımı) | **FARKLI** (eski kodun çıktısı) |
| 4 | LXGYO | x_net_profit, buna bağlı c_profit_margin_pct, c_roe_pct | -153.961.714 (B); -19,18; -9,57 | "DÖNEM KÂRI (ZARARI)" -144.601.182; -18,02; -8,99. Bizimki "Ana ortaklık payları" | `izahname_1560469_1.pdf` s.10 | **FARKLI** |
| 5 | LXGYO | x_net_profit_prev | -144.491.377 | -233.766.878 | aynı sayfa | **FARKLI** |
| 6 | EKIM | x_revenue (A2) | 15.361.882.723 | 15.361.882.723 | `izahname_1621260_1.pdf` s.9 | aynı |
| 7 | EKIM | x_operating_profit | 111.879.462 | 111.879.462 | s.9 | aynı |
| 8 | EKIM | x_depreciation | 3.710.663.240 | 3.710.663.240 | s.12 | aynı |
| 9 | EKIM | x_net_profit | -2.177.623.491 | (2.177.623.491) | s.12 | aynı |
| 10 | EKIM | sermaye öncesi / sonrası / yeni pay | 700.000.000 / 832.000.000 / 132.000.000 | aynı | `izahname_1621257_1.pdf` s.1 (kapak) | aynı |
| 11 | EKIM | x_shares_offered_nominal | 162.000.000 | 132 milyon yeni + 30 milyon ortak | aynı kapak | aynı (izkapak'ın kendi adayı 132 milyondu, yanlıştı) |
| 12 | ARASE | x_capital_before | 67.000.000 | "Nominal Sermaye Tutarı 67.000.000" | `ftr_973285_1.pdf` s.13 | aynı |
| 13 | ARASE | o_valuation_discount_pct, o_price | 16,0; 110 | 16,0%; 110,00 | aynı sayfa | aynı |
| 14 | KLRHO | x_capital_before (pay sahipleri tablosu kuralı) | 650.000.000 | TOPLAM 650.000.000 / 100 | `ftr_1039543_1.pdf` s.17 | aynı |
| 15 | DAPGM | x_capital_before (izahname cümlesi), kuruluş yılı | 200.000.000; 1981 | "çıkarılmış sermayesi 200.000.000 TL'dir"; tescil 04.06.1981 | `izahname_1001362_1.pdf` s.4 (hukukçu raporu) | aynı |
| 16 | NETGL | o_price_stabilisation | 1 | 26.5 "... gerçekleştirilmesi planlanmaktadır" | `izahname_1659205_1.pdf` s.93 | aynı |
| 17 | MTRKS | o_valuation_discount_pct (aritmetik kuralı) | 15,2 | "İskonto Oranı 15,2%" (1 - 28,00/33,01) | `ftrannex_921226_1.pdf` s.54 | aynı |
| 18 | MTRKS | x_capital_before | 19.500.604 (türetilmiş) | "Pay Adedi 19.500.000" | aynı sayfa | küçük fark (M3) |
| 19 | KAYSE | x_revenue, x_net_profit, x_net_profit_prev, x_revenue_prev (Nisan mali yılı) | 5.138.188.878; 1.353.666.740; -26.218.972; 2.841.531.388 | aynı (30.04.2022 / 30.04.2021) | `ftr_1147725_1.pdf` s.11 | aynı |
| 20 | SEGMN | hasılat, esas faaliyet kârı, net kâr, önceki yıl | 1.660.448.050; 507.574.345; 15.513.477; 1.480.644.113; 5.785.740 | aynı | `izahname_1299915_1.pdf` s.11 | aynı |
| 21 | SEGMN | x_shares_offered_nominal, o_offer_size_tl, o_free_float_pct, o_share_existing_pct | 35.000.000; 1,05 milyar; 19,55; 0 | toplam 59.000.000 (35 milyon yeni + 24 milyon ortak); 1,77 milyar; 32,96; 40,68 | `tssd_1299930_1.pdf` s.1 | **FARKLI** (K1) |
| 22 | SEGYO | o_proceeds_* | yatırım 25 / borç 65 / işletme sermayesi 0 / diğer 0 | %60-70 borç, "kalan %20-30" konut, artan kısım deprem güçlendirme | `izahname_1033112_1.pdf` s.18 | orta noktalar doğru; "diğer 0" sayfayla uyuşmuyor (I5) |
| 23 | CVKMD | x_depreciation, buna bağlı x_ebitda | 115.084; 420.535.228 | 115.084, G.Y. giderleri kırılımı; FAVÖK marjı %49,8, raporun FAVÖK'ü 481.804.225 | `ftr_1130659_1.pdf` s.19 | **FARKLI** (I1) |
| 24 | CVKMD | o_price_stabilisation | boş | 26.5 "Fiyat istikrarı işlemleri planlanmamaktadır", yani 0 | `izahname_1130622_1.pdf` s.1 | boşluk kapatılabilir |
| 25 | NETCD | o_price_stabilisation | boş | 26.5 "Planlanmamaktadır", yani 0 | `izahname_1546357_1.pdf` s.27 | boşluk kapatılabilir |
| 26 | ALFAS | o_price_stabilisation | boş | 26.5 "Planlanmamaktadır", yani 0 | `izahname_1076864_1.pdf` s.34 | boşluk kapatılabilir |

Görüntüsüz iki fark:
- GLRMK o_lead_ipos_365d: 0. Olması gereken 2 (QNB ad değişikliği, KAP yayıncı üst verisi; I2).
- REEDR x_equity 1.294.860.652 (31.03.2023), c_pb 5,60. İki kör okuyucu ve hattın kendi notu, 30.06.2023 bilançosunda özkaynağın
  1.519.335.990 olduğunu söylüyor (`izahname_1193519`); buna göre c_pb yaklaşık 4,77 (I3).

C6 örneğindeki 9 farkın bugünkü durumu: BAHKM amortismanı aynı yanlış değerde (eski kod). LXGYO net kâr ve önceki yıl aynı
(eski belge listesi). REEDR'de "düzeltme" eski dönem bilançosuna geçiş oldu; okuyucuların değeriyle hâlâ farklı. MASFN
kiralama farkı tanım sorunu olarak duruyor (I4). Yani 9 farkın hiçbiri şu anki veri setinde okuyucularla eşit değil.

---

## 4. Görev 2: Boşluklar

**Elimizdeki belgelerle kapatılabilir olanlar (belge ve sayfa):**
- o_price_stabilisation:
  - Görüntüyle doğrulananlar: CVKMD `izahname_1130622_1.pdf` s.1 → 0; NETCD `izahname_1546357_1.pdf` s.27 → 0; ALFAS
    `izahname_1076864_1.pdf` s.34 → 0.
  - Önbellekte metni var, kural yakalıyor, yeniden kurulumda dolmalı (iki kör okuyucuyla tutarlı): SMRTG
    `izahname_1009748_1.pdf` s.38 → 1; SUNTK `izahname_1026063_1.pdf` s.7 → 1.
  - Kör okuyucuların sayfaları: REEDR `izahname_1193511_1.pdf` s.42 → 1; MASFN `izahname_1635170_1.pdf` s.193 → 1; BAHKM
    `izahname_1320647` s.55 → 1; SVGYO `izahname_1560358` s.62 → 0; SARAE `izahname_1624169/1624219` s.293 → 0 (SARAE dolu).
- c_firm_age_years:
  - Görüntüyle doğrulananlar: ENDAE `ftr_1385629_1.pdf` s.20 → 1993; HEDEF `ftr_969105_1.pdf` s.7 → 2011.
  - Metinle görülen: ATATP `izahname_937342_1.pdf` s.40 (6.1.3) → 1997.
  - Kör okuyucuların sayfaları: BAHKM bdr not 1 s.16 → 2010; CEMZY `izahname_1327514` s.16 → 1994; SEGMN
    `izahname_1299915` s.14 → 1958; ONRYT `ftr_1287817` s.10 → 1980.
- C girdileri: ONRYT bilançosu `izahname_1287800` s.7-8 (72 dpi tarama; temiz kopya `izahname_1287724` s.55-57); BOBET
  borçlanmaları `izahname_937291` s.8-9; SARAE amortismanı `izahname_1624172` s.12 (metin katmanı); NETCD amortismanı
  `izahname_1546360_3` s.14. Hepsi kör okuyuculara göre.

**Gerçek yokluk:** 13 arzda izahnamenin hiçbir kısmı elde yok (KLKIM, EDATA, VBTYZ, KARYE, MANAS, ORCAY, MAREN, ANGEN,
IHAAS, MIATK, PSGYO, INVES, ENSRI). Bunların fiyat istikrarı ve fon kullanımı boşlukları "belgede basılı değil" değil,
"izahname elde değil". DOFRB'de 26. maddeyi taşıyan kısım elde değil.

**Yanlış sınıflandırılmış görünenler (`qa_gaps.py`):**
- "input not read: printed in a held document", basılı cevabı değil, anahtar sözcüğün bulunmasını sayıyor.
  - Fiyat istikrarındaki 19 arzın 7'sinde kanıt makro metin ya da DFİF: TRILC (`izahname_911222`, TCMB), GOKNR (DFİF),
    TCKRC (kısaltmalar listesi), BALSU (DFİF gideri), VAKFA (TCMB), MEYSU (DFİF), FRMPL (sektör metni), GOLDA (TCMB).
    FZLGY ve KZGYO'da kanıt kilitlenme istisnası.
  - EBITDA kalıbı "amortisman" içerdiği için muhasebe politikası metni bile "basılı" sayılıyor; 100 eşleşmenin 19'unda yalnız
    "amortisman" var.
  - Fon kullanımında 105 eşleşmenin 62'si 28.2 başlığı, yalnız 22'sinde % işareti var.
  - Kuruluşta 75 eşleşmenin yalnız 4'ü 6.1.3 maddesi; PENTA'nın kanıtı Deloitte'un "kurulmuş olan DTTL" basmakalıp metni,
    BASGZ'ninki BOTAŞ cümlesi.
  - Öneri: kalıpları cevaba bağlamak (26.5 başlığı ve fiil, % ile 28.2, 6.1.3) ve ancak bunlar varsa "basılı" demek.
- "Okunmamış sayfa" tanımı `"ocr" not in p and (scan or not text)`: metin katmanı olan taranmış sayfalar okunmamış sayılıyor.
  ALFAS s.34'ün metin katmanında cevap var ve s3d bu sayfayı okuyor, ama neden "not on any read page (scanned pages
  unread)". Ayrıca okunmamış sayfa sayısı bütün `izahm` kısımlarını kapsıyor (yüzlerce sayfa), bu yüzden ikinci sınıf
  neredeyse her arza düşüyor.
- "not defined: financial company" adla belirleniyor ve s5'te uygulanmıyor (I6). OYYAT için oran yayımlanmış, öteki 10 için
  "tanımsız" deniyor.

---

## 5. Görev 4: 30 Kasım / 1 Aralık kuralları

| Kural | Yanlış değer üretebilir mi? Karşı örnek |
|---|---|
| s4: NOTE_PAGE (denetim raporunun dipnot sayfaları atlanır) | Karşı örnek bulamadım; dipnot başlığının ilk 700 karakterde olması makul. Yalnız `bdr`'de çalışıyor; ftr'de iştirak tabloları riski sürüyor (M6). |
| s4: ilk sütunun solundaki "19.1." alt not numarası atılır | Karşı örnek bulamadım (konum ve <100 koşulu dar). |
| s4: iki satıra bölünmüş "Sürdürülen faaliyetler vergi öncesi / dönem karı" net kâr sayılmaz | Karşı örnek bulamadım. |
| s4: sayfa birimi "tutarlar aksi belirtilmedikçe bin TL" | Tablonun kendi "(TL)" birimini de (1,0) birimsiz gibi ezip ×1000 yapıyor. "Aksi belirtilmedikçe" istisnası tam olarak bu, ve medyan denetimi yalnız 1e9 üstünü yakalıyor. Somut örnek bulamadım; risk ftr sayfalarında. |
| s4: arithmetic_discount | MTRKS doğru (görüntü). Sayfadaki her "pay başına değer" ile her "halka arz fiyatı" çifti deneniyor; yöntem başına değerler basılı bir sayfada tesadüfi eşleşme olabilir. Yalnız "tek aday" koşuluyla sınırlı, kabul edilebilir. |
| s4: amortismanda nakit akış düzeltme satırı öncelikli; düz "Amortisman giderleri" okunmaz | **Yetersiz.** "Amortisman ve itfa payları/giderleri" gider kırılımı hâlâ okunuyor: CVKMD 115.084 (`ftr_1130659_1.pdf` s.19), ASTOR 264, GOLDA 15.888, ADGYO 83.317. Öteki kısmi tablo `unit_unknown` ile düşünce tek değer kalıyor ve "several values → X" koruması işlemiyor. `adj` süzgeci tabloda herhangi bir satırda "düzeltme" arıyor, değerin satırında değil. |
| s4: aynı ayda biten ardışık üç yıl sütunu mali yıldır (KAYSE) | KAYSE doğru (görüntü), BORSK (31 Mart yılları) tutarlı. Risk: üç yılın ilk çeyreğini yan yana koyan bir tablo (3 aylık, ay sayısı yazılmamış) mali yıl sanılır. Örnek bulamadım. |
| s0d: "Konsolide Olmayan" konsolidenin yanında düşer | Kural doğru, ama şu anki veri seti onu uygulamadan üretildi (LXGYO solo gelir tablosu kullanılıyor). Ayrıca bkz. M8: tek arzda iki birim karışabiliyor. |
| s4d: daha yeni bilanço bir kez okunmuş ve öteki belgenin eski bilançosundan 2 kattan fazla uzaksa alınmaz | **Çelişkili** (I3): eski dönemi yayımlıyor; doğru okunmuş toplam varlıkları da atıyor; meşru 2 katlık artışta yanlış sonuç verir. |
| s4d: "A2", öteki belge tutarı aynı kalemin başka satırında basıyorsa | Tanımı belirsizleştiriyor: KOTON'da kiralamasız satır A2 oldu, MASFN/LXGYO'da kiralamalı satır (I4). Durum "A2" iki belgenin anlaştığını değil, iki satır tanımından birinin seçildiğini gösteriyor. |
| s4d: tek basamak farkta metin katmanı kazanır | Karşı örnek bulamadım (CWENE, SDTTR uygun). |
| s4d: ortak çarpan (1000 ya da TMS 29) önce | "Büyük olan alınır" yalnız farklı satırlara uygulanıyor. Tek belgede okunan satır öteki satın alma gücünde kalıyor (AHSGY: gelir tablosu ftr'den, operating_profit_prev bdr'den). Bugün oranlara girmiyor, ama karışım olası. |
| s4d: elle girişler (fin_manual.csv, durum M) | 5 giriş belge ve sayfayla; uygun. |
| s3_offer: değerlemedeki "ödenmiş sermayesi X ... pay başına" | ARASE, BASGZ, GWIND doğru görünüyor (ARASE görüntüyle). `k_pat >= 2` kalıplarına sayfa sınırı yok; yöntem tablolarında öteki şirketlerin "pay başına" değerleri risk. |
| s3_offer: geçmiş artış "X TL'den Y TL'ye artırılmış" | TEZOL doğru. "artırılmış olup ... artırılacak" birlikte geçtiğinde ctx süzgeci var. |
| s3_offer: pay sahipleri tablosunun iki %100 toplamı | KLRHO doğru (görüntü). Risk: denetimli tablo notundaki "Ödenmiş sermaye" tablosu (iki bilanço tarihi, ikisi de %100) bilanço tarihindeki sermayeyi verir, halka arz öncesindekini değil. Yalnız başka kaynak yoksa kullanılıyor; kabul edilebilir. |
| s3_offer: izahnamedeki "Şirket'in çıkarılmış sermayesi X TL'dir" | DAPGM doğru (görüntü; hukukçu raporu sayfası). |
| s3_offer: satış duyurusu yoksa izahname kapağı | Sermaye için çalışıyor (EKIM doğru), offered_base için yanlış aday üretiyor (EKIM 132 milyon). Kapakta ek satış geçmeyince 0 yazılıyor (bkz. 2). |
| (eski) s3_offer: FTR_CAPITAL[0] | SVGYO "28.875.628,04 TL nakden artırılmış" sermaye diye okundu (I8). |
| s3f: tarihçe satırları, "Temmuz 2015'te", A.Ş. cümle sonu değil, sayılar içinde nokta | Sorun görmedim. |
| s3f: başka şirket adı arayla geçiyorsa red ("unvanıyla" istisnası); şube hariç; sayfa >30, ad sözcüğü yok ya da emsal sözcükleri varsa ihraççı sayfası değil | **Yanlış değer üretiyor** (K4): tırnaklı kısa ad denetimi alt dizi (ENDAE: "enda" ⊂ "tirenda"; HEDEF: "(hedef gsyo)"). "tek pay sahibi olduğu" OTHER'da yok. Doğru cümle sayfa başlığıyla birleşince reddediliyor (ENDAE s.20, HEDEF s.7 "Şirket, 22.02.2011"). |
| s3d: "26.5 ...: Yoktur" = 0; 26.5.1-3 doluysa = 1 | Uygun. NETGL doğru (görüntü). |
| s3d: süreli "günlük alım uygulaması" = 1 | **Savunulamaz** (K3: ALFAS, QUAGR, HEDEF, MACKO). |
| s3d: kilitlenme istisnası, koşul cümlesi, ödeme fiilleri atılır | Koşul süzgeci (`ise|halinde|takdirde|durumunda`) cümlenin herhangi bir yerinde çalışıyor; OCR'da nokta düştüğünde 26.3 başlığındaki "durumunda" 26.5 cümlesine karışabilir. Bu bir boşluk üretir, yanlış değer değil. |
| s3d: OCR fiil biçimleri; sonraki sayfa eklenen fon pasajları | Bitişik OCR kaçıyor (M4). |
| s3g: hiçbir kodlayıcının pay vermediği kategori 0 | **Karşı örnek**: SEGYO (I5). Toplam 100 denetimi yok. |
| s3e: readable(), damga üstü sayfa numarası, sonda sayfaları, kendi içindekileri olan belgeler, "Ana pay sahipleri" | Değer üretmiyor, kapsama etki ediyor. "Ana pay sahipleri" sayfalarının tüketicisi yok (M7). Hedef sayfalar gece hattında 3 tur, tek komutta 2 tur okunuyor (R3). |
| qa_gaps: üç nedenli ayrım, finansal şirketler | Bölüm 4 ve I6. |

---

## 6. Görev 5: Yeniden üretilebilirlik (`veri_seti_olustur.py`)

- R1. **Durum karışıklığı** (0.2). Tek komut sırayla çalışınca bu olmaz. Ama şu anki çıktı, gece betikleri
  (`night_pipeline*.py`, `night_ocr.py`) ve tek komut dışı çalıştırmalardan geliyor. Kurulumun başına "OCR süreci çalışıyor mu"
  denetimi konmalı.
- R2. **s3c önceki kurulumun çıktısına bağlı.** t0'ı `offer_wide.csv`'den arıyor (sütun yok), sonra önceki `dataset_v4.csv`'den
  okuyor. Temiz kurulumda t0 = ilk işlem günü olur ve sayım değişir. t0 ayrı bir adımda (s5'ten önce) hesaplanmalı ya da s5'te
  sayılmalı.
- R3. **Gece hattı tek komuttan farklı.** `night_pipeline3.py` hedef sayfaları 3 tur okuyor (tek komut 2 tur). OCR'ı
  `night_ocr.py` ile ekran kartında yapıyor, `--text-pdfs-only` ve `--no-ocr` adımları var. Önbellekte GPU (DirectML) ve CPU
  okumaları karışık. Belge dizesi "baştan üretmek aynı sözcükleri vermeyebilir (sınanmadı)" diyor. Yeniden kurulumun asıl
  girdisi (sayfa önbelleği) tek komutla yeniden yaratılamıyor. `pages_manifest.csv/sha256` yazılıyor ama hiçbir adım
  beklenen bir manifestle karşılaştırmıyor; en azından kurulum, kullandığı manifest özetini çıktıya yazmalı.
- R4. `data/v4/docs/*.json` yerinde değiştiriliyor (s0, s0d, s0e, s0f). `--from 2` o anki duruma dayanıyor; `--offline`
  kayıtlı arama sonuçlarını kullanıyor. Belge listelerinin özeti de çıktıya yazılmalı.
- R5. Elle girdiler pasaj dosyasına bağlı değil. Fon kodlamaları `proceeds_batches/passages_batch1.csv` üzerinden yapıldı;
  kurulum sonrası `proceeds_passages.csv` değişince kodlanan sayfanın hâlâ aynı pasaj olduğu denetlenmiyor. Kodlayıcılar
  pasajın dışındaki sayfaları görüntüden okudu (kural 8), bu nedenle değer pasajdan yeniden üretilemez. Kodlama satırına
  dosya, sayfa ve pasaj özeti yazılıp s3g'de denetlenmeli.
- R6. İkinci OCR geçişi ortama bağlı (`.venv-ocr` yoksa atlanıyor). Aynı ad ve aynı sha256 dosyasıyla farklı durumlu (B /
  B+ / X) bir veri seti çıkabiliyor. Uyarı basılıyor ama çıktıya yazılmıyor.
- R7. Proje git deposu değil. Çıktıyla birlikte kod sürümünü belirleyen bir kayıt yok (gece doğrulamalarındaki
  `pipeline_snapshot_*` dosyaları gibi, her kurulumda bütün `dataset_v4/*.py` özetleri `out/` altına yazılmalı).
- R8. Sıra ve eksik adım açısından: `s1b_unread_pages` (1k) tek komuta eklenmiş, iyi. Ama "Ana pay sahipleri" OCR'ının
  tüketicisi yok (M7). Testler temiz metinle yazılmış (DAILY testi temiz cümle; BIGCH'in gerçek OCR metni eşleşmiyor):
  testlere gerçek önbellek satırları eklenmeli.

---

## 7. Ek

Sayfa görüntüleri (`img/`): ALFAS_izahname_1076864_1_p34, ARASE_ftr_973285_1_p13, BAHKM_ftr_1320643_1_p50,
BAHKM_izahname_1320653_3_p14 (kesit), CVKMD_izahname_1130622_1_p1, CVKMD_ftr_1130659_1_p19, DAPGM_izahname_1001362_1_p4,
EKIM_izahname_1621257_1_p1, EKIM_izahname_1621260_1_p9/p12 (kesit), ENDAE_ftr_1385629_1_p20/p25 (kesit),
HEDEF_ftr_969105_1_p7/p13 (kesit), KAYSE_ftr_1147725_1_p11, KLRHO_ftr_1039543_1_p17, LXGYO_izahname_1560469_1_p10,
MTRKS_ftrannex_921226_1_p54, NETCD_izahname_1546357_1_p27 (iki kesit), NETGL_izahname_1659205_1_p93,
SEGMN_izahname_1299915_1_p11, SEGMN_tssd_1299930_1_p1 (kesit), SEGYO_izahname_1033112_1_p18.

Kullanılan kazıma betikleri proje dışında (oturumun geçici klasörü): sayfa metni arama, `statements()` taraması, firma yaşı
hata ayıklama, iskonto okumaları, sayfa çizimi. Hiçbiri proje dosyası yazmadı.
