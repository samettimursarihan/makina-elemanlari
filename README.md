# Makina Elemanları Hesap Aracı

[![Testler](https://github.com/samettimursarihan/makina-elemanlari/actions/workflows/testler.yml/badge.svg)](https://github.com/samettimursarihan/makina-elemanlari/actions/workflows/testler.yml)

Kayış-kasnak, dişli çifti ve mil hesaplayan Python programı. Üç hesap birbirine bağlıdır: kasnağın ya da
dişlinin çapı, kuvveti, devri ve kütlesi tek düğmeyle mil hesabına aktarılır. Hesaplar adım adım
gösterilir; her birinin PDF raporu ve STEP modeli üretilir. Tarayıcıda Türkçe arayüzü, ayrıca komut satırı vardır.

![Konveyör tahriki: iki kasnak, iki V kayışı, helis dişli çifti, giriş ve çıkış milleri](docs/konveyor_montaj.png)

*Aşağıdaki [konveyör tahriki](#uçtan-uca-örnek-konveyör-tahriki): kasnaklar mavi, dişliler turuncu, miller gri; hepsi
programın ürettiği STEP modelleri. Kayışlar gösterim için eklendi; rulmanlar ve federler çizilmedi.*

> **Uyarı:** Eğitim amaçlıdır; gerçek tasarımda yetkili mühendis kontrolü gerekir.

## Üç hesap

| | Kayış-kasnak | Dişli çifti | Mil |
|---|---|---|---|
| Kapsam | düz kayış, dar V kayışı (SPZ, SPA, SPB, SPC), dişli kayış (XL, L, H, XH, XXH) | düz ve helis alın dişlisi, profil kaydırmalı | iki yataklı kademeli mil; iki eleman (dişli, kasnak, kaplin) ve ek kuvvetler |
| Programın seçtikleri | kesit ya da hatve, kasnaklar, kayış sayısı ya da genişlik, standart boy | modül, profil kaydırmanın iki dişliye dağılımı | rulmanlar, feder boyu, sıkı geçme, kamalı mil profili |
| Denetlenenler | güç, hız, gerilme, eğilme frekansı, kasnağın cidarı | diş dibi ve yüzey basıncı emniyeti (DIN 3990), alttan kesme, girişim, kavrama oranı, delikli gövde | statik ve yorulma emniyeti, rulman ömrü, montaj, omuzlar, sehim, kritik devir, burulma |
| STEP modeli | delikli, feder yuvalı iki kasnak | gerçek diş profilli iki dişli | yuvarlatma, pah, feder yuvası ve kamalarıyla mil |
| Yöntem ve varsayımlar | [docs/yontem_kayis.md](docs/yontem_kayis.md) | [docs/yontem_disli.md](docs/yontem_disli.md) | [docs/yontem.md](docs/yontem.md) |

## Uçtan uca örnek: konveyör tahriki

1450 d/dk ile dönen 4 kW'lık motor, V kayışı ve tek kademeli bir redüktörle konveyörün milini 145 d/dk ile döndürür.
Her adımın sonucu sonrakinin girdisidir; dört tasarım arayüzdeki örnek listelerinde de vardır.

| Adım | Girilen | Sonuç |
|---|---|---|
| 1. [Kayış-kasnak](examples/kayis/konveyor_kayis.yaml) | 4 kW, 1450 d/dk, oran 2,5; ağır iş makinesi, günde 16 saat | 2 adet SPZ 1400 kayış; kasnaklar Ø112 / Ø280 mm, a = 382,9 mm; kapasite 5,81 kW, gereken 5,20 kW; mil kuvveti 1005,2 N |
| 2. [Dişli çifti](examples/disli/konveyor_disli.yaml) | 580 d/dk, z = 19 / 76, mn = 2,5 mm, β = 15°, a = 125 mm, 16MnCr5 | profil kaydırma 0,4666 / 0,4039; diş dibinde SF = 4,225 / 4,184 (en az 1,4), yüzeyde SH = 1,861 (en az 1,2) |
| 3. [Giriş mili](examples/konveyor_giris.yaml) | büyük kasnak ve pinyon aktarılır; Re = 335 MPa, hedef emniyet 2, hedef ömür 20.000 saat | d_min = 17,22 mm; en düşük S_yorulma 2,320 (pinyon feder yuvası, Ø25); rulmanlar 6306 / 6005, ömür 35.972 / 20.638 saat; sehim 24,07 µm (sınır 45); birinci kritik devir 34.185 d/dk |
| 4. [Çıkış mili](examples/konveyor_cikis.yaml) | çark aktarılır, sağ uçta kaplin; malzeme ve hedefler aynı | d_min = 24,58 mm; en düşük S_yorulma 11,913 (çark feder yuvası, Ø50), S_akma 6,181 (Ø35); rulmanlar 6008 / 6008, ömür 270.373 / 61.610 saat; sehim 2,65 µm (sınır 45); birinci kritik devir 53.430 d/dk |

Devir 1450 → 580 → 145 d/dk, tork 26,34 → 65,86 → 263,43 N·m olur. Dört sonuç da **UYGUN**. İki milde birer uyarı
vardır: en büyük burulma (0,0212 ve 0,0221 rad/m) önerilen 0,005 rad/m sınırını aşar.

| Kayış düzeni | Dişli çifti |
|---|---|
| ![Kayış düzeni: iki kasnak, sarılma açıları, eksen aralığı ve mil kuvvetleri](docs/konveyor_kayis_duzen.png) | ![Kavrama konumunda pinyon ve çark](docs/konveyor_disli_cift.png) |

PDF raporları: [kayış-kasnak](docs/konveyor_kayis_rapor.pdf) · [dişli çifti](docs/konveyor_disli_rapor.pdf)

## Kurulum

Python 3.13 ile test edilir.

```bash
git clone https://github.com/samettimursarihan/makina-elemanlari.git
cd makina-elemanlari
pip install -r requirements-app.txt      # arayüz, hesap ve PDF
pip install -r requirements-cad.txt      # isteğe bağlı: STEP modeli
```

## Kullanım

**Arayüz:** Windows'ta `arayuz.bat` dosyasına çift tıklayın ya da şunu çalıştırın:

```bash
python -m streamlit run app.py
```

Üst menüde üç sayfa vardır: Mil, Dişli çifti, Kayış-kasnak. Örnek tasarım hazır açılır; soldaki değerleri
değiştirince sonuç yenilenir. Dişli ve kayış sayfasındaki "Mile aktar", sonucu mil sayfasında seçtiğiniz elemana
yazar. Tasarımınızı "Tasarımı kaydet" ile saklayıp "Kayıtlı tasarımı aç (.yaml)" ile geri yükleyebilirsiniz.

![Mil sayfası, konveyörün giriş mili: girdiler solda; genel sonuç, kuvvetler ve kritik kesitler sağda](docs/arayuz_ozet.png)

**Komut satırı:** Dosyalar `cikti/` klasörüne yazılır.

```bash
python -m belt_sizing examples/kayis/konveyor_kayis.yaml --pdf --step
python -m gear_sizing examples/disli/konveyor_disli.yaml --pdf --step
python -m shaft_sizing examples/konveyor_giris.yaml --pdf --step
```

<details>
<summary>Diğer ekran görüntüleri</summary>

| Kayış-kasnak sayfası | Dişli çifti sayfası |
|---|---|
| ![Kayış-kasnak sayfası: sonuç, Mile aktar kutusu ve özet](docs/arayuz_kayis.png) | ![Dişli çifti sayfası: sonuç, Mile aktar kutusu ve özet](docs/arayuz_disli.png) |

| Kasnak mile aktarılınca | PDF ve STEP üretimi |
|---|---|
| ![Mil sayfasında aktarılan değerleri yazan bilgi kutusu ve geri alma düğmesi](docs/arayuz_aktarma.png) | ![Parça listesi ve indirme düğmeleri](docs/arayuz_pdf_step.png) |

| Hesap adımları | Uyarılar |
|---|---|
| ![Hesap adımları sekmesi](docs/arayuz_hesap.png) | ![Uyarılar sekmesi](docs/arayuz_uyarilar.png) |

| YETERSİZ sonuç | Hatalı girdi |
|---|---|
| ![Monte edilemeyen rulman](docs/arayuz_yetersiz.png) | ![Girdi hatası mesajı](docs/arayuz_hata.png) |

</details>

## Mil örnekleri

`examples/` klasöründe on bir mil, `examples/disli/` ve `examples/kayis/` klasörlerinde beş dişli ve altı kayış tasarımı vardır.
Aşağıda dört milin sonucu yazılıdır.

<details>
<summary>Düz dişli ve kaplin · ara mil · sıkı geçme · kamalı mil</summary>

### Düz dişli ve kaplin

[examples/tasarim_rijitlik.yaml](examples/tasarim_rijitlik.yaml): 5 kW, 1000 d/dk,
St 50 çeliği (Re = 295 MPa), hedef emniyet katsayısı 2, hedef rulman ömrü 20.000
saat, 2,0 kg dişli ve 1,5 kg kaplin.

| Büyüklük | Sonuç |
|---|---|
| Statik hesapla minimum çap | 16,54 mm |
| En düşük yorulma emniyet katsayısı | 6,295 (dişli feder yuvası, Ø30) |
| Rulmanlar (A / B) | 6005 / 6005, hesaplanan ömür 214.103 saat |
| Dişli federi / kaplin federi | 8×7×22 / 6×6×28 mm, form A |
| En büyük sehim | 22,48 µm (sağ uç), sınır 100 µm |
| Birinci kritik devir | 29.181 d/dk, n/n_kr = 0,0343 |
| Burulma | **Uyarı:** ortalama 0,0126, en büyük 0,0256 rad/m (Ø22 kademesi); önerilen sınır 0,005 rad/m |
| Genel sonuç | **UYGUN** (2 uyarı, 4 not) |

Üretilen dosyalar: [PDF rapor](docs/ornek_rapor.pdf) · [STEP modeli](docs/ornek_mil.step)

![Rijitlik sekmesi: karar, özet tablo, kritik devirler ve sehim eğrisi](docs/arayuz_rijitlik.png)

### İki helis dişlili ara mil

[examples/ara_mil.yaml](examples/ara_mil.yaml): 5,5 kW, 400 d/dk, Re = 335 MPa, hedef emniyet
katsayısı 2, hedef rulman ömrü 20.000 saat. Güç 1. dişliden girer, 2. dişliden çıkar; helis açıları 12°.

![Kuvvet şeması: iki dişliye etkiyen Ft, Fr ve Fa, mile sol uçtan bakış](docs/ara_mil_kuvvetler.png)

| Büyüklük | Sonuç |
|---|---|
| Yatak tepkileri (A / B) | 1983,0 N / 3030,6 N; sabit yatak A ayrıca 465,2 N eksenel |
| Statik hesapla minimum çap | 23,37 mm |
| En düşük yorulma emniyet katsayısı | 3,190 (2. dişli feder yuvası, Ø35) |
| Rulmanlar (A / B) | 6206 / 6306, hesaplanan ömür 44.703 / 38.822 saat |
| Federler | iki dişlide de 10×8×40 mm, form A |
| En büyük sehim | 39,81 µm (yataklar arası), sınır 100 µm |
| Birinci kritik devir | 36.286 d/dk, n/n_kr = 0,0110 |
| Omuz kontrolü | **Not:** 1. dişlinin solunda, 2. dişlinin sağında ve A yatağının solunda omuz yok |
| Genel sonuç | **UYGUN** (1 uyarı, 2 not) |

Serbest yatak makaralı seçilirse B yatağı 6306 yerine NU 206 olur.

### Sıkı geçmeli helis dişli

[examples/siki_gecme.yaml](examples/siki_gecme.yaml): 22 kW, 960 d/dk, Re = 335 MPa, dur-kalk çalışma;
helis dişli mile sıkı geçmeyle, kaplin federle bağlanır.

![Sıkı geçmeli örnek: solda dişlinin ve kaplinin bağlantı girdileri, sağda parça listesi](docs/arayuz_gobek.png)

| Büyüklük | Sonuç |
|---|---|
| Yatak tepkileri (A / B) | 2086,1 N / 1859,1 N; sabit yatak A ayrıca 977,3 N eksenel |
| Statik hesapla minimum çap | 24,87 mm |
| En düşük yorulma emniyet katsayısı | 3,753 (dişli sıkı geçmesi, Ø42) |
| Rulmanlar (A / B) | 6306 / 6207, hesaplanan ömür 20.874 / 53.180 saat |
| Dişlinin sıkı geçmesi | H7/t6: kayma emniyeti 2,48; akma emniyeti göbekte 1,35, milde 2,33 |
| Göbeği takma | 242 °C'ye ısıtarak ya da 92,85 kN presleme kuvvetiyle |
| Kaplin federi | 8×7×70 mm, form A |
| En büyük sehim | 33,46 µm (sağ uç), sınır 90 µm |
| Birinci kritik devir | 33.010 d/dk, n/n_kr = 0,0291 |
| Genel sonuç | **UYGUN** (1 uyarı, 2 not) |

Üretilen dosya: [PDF rapor](docs/siki_gecme_rapor.pdf)

### Kamalı mil

[examples/kamali_mil.yaml](examples/kamali_mil.yaml): 15 kW, 730 d/dk, Re = 335 MPa, ters dönen çalışma;
düz dişli kamalı mile, kaplin federle bağlanır.

![Kamalı milin STEP modeli: solda sekiz kamalı kademe, sağ uçta kaplinin feder yuvası](docs/kamali_mil_model.png)

| Büyüklük | Sonuç |
|---|---|
| Kamalı mil profili | 8×36×42 (ISO 14), içten merkezleme |
| Kamalarda yan yüzey basıncı | 13,98 MPa, izin verilen 40 MPa |
| En düşük yorulma emniyet katsayısı | 2,385 (kaplin feder yuvası, Ø30) |
| Rulmanlar (A / B) | 6006 / 6007, hesaplanan ömür 22.242 / 40.130 saat |
| En büyük sehim | 38,10 µm (sağ uç), sınır 95 µm |
| Birinci kritik devir | 29.743 d/dk, n/n_kr = 0,0245 |
| Genel sonuç | **UYGUN** (1 uyarı, 2 not) |

Üretilen dosya: [STEP modeli](docs/kamali_mil.step)

</details>

## Doğrulama

- 65 ders ve sınav sorusundaki 233 değer, kaynaktaki cevaplardan en çok %0,92 farklı çıktı.
- Aynı yöntemler ayrı bir programda ikinci kez yazıldı; 57.000 rastgele kayış, 22.500 dişli çifti ve 8.956 milde kararlar
  ve seçilen parçalar hep aynı çıktı.
- Milin sehmi ve kritik devri üç boyutlu bir hesapla karşılaştırıldı.
- Testler GitHub Actions ile çalışır (Python 3.13, Ubuntu).

### Ders ve sınav sorularıyla karşılaştırma

Kaynaklardaki sorular programla çözülüp kaynaktaki cevaplarla karşılaştırıldı:
65 soruda 233 değer; en büyük fark %0,92.
Testlerde izin verilen sınır %1'dir ([tests/test_ders_sorulari.py](tests/test_ders_sorulari.py)).

<details>
<summary>Soru tablosu</summary>

| Hesap | Kaynak | Soru | Karşılaştırılan büyüklük | En büyük fark (%) |
|---|---|---|---|---|
| mil | Gediktaş | 3.5.1 | presleme kuvveti | 0,00 |
| mil | Gediktaş | 3.5.2 | yüzey basıncı | 0,02 |
| mil | Gediktaş | 3.5.3 | yüzey basıncı, kayma momenti, ısıtma sıcaklığı | 0,50 |
| mil | Gediktaş | 3.5.4 | gerekli basınç, gerekli sıkılık, ısıtma sıcaklığı | 0,38 |
| mil | Gediktaş | 3.5.10 | yüzey basıncı | 0,02 |
| mil | Gediktaş | 3.7.2.10 | yan yüzey basıncı | 0,91 |
| mil | Gediktaş | 4.1 | tork, Ft, Fr, yatak tepkileri, moment | 0,12 |
| mil | Gediktaş | 4.2 | tork, Ft, Fr, moment, eğilme gerilmesi, kayma gerilmesi | 0,16 |
| mil | Gediktaş | 4.3 | yatak tepkileri, moment | 0,02 |
| mil | Gediktaş | 4.4 | yatak tepkileri, moment | 0,13 |
| mil | Gediktaş | 4.5 | yatak tepkileri, moment | 0,09 |
| mil | Gediktaş | 4.6 | yatak tepkileri, moment, çap | 0,11 |
| mil | Gediktaş | 4.9 | çap | 0,02 |
| mil | Gediktaş | 4.11 | yatak tepkileri, moment | 0,03 |
| mil | Gediktaş | 4.12 | yatak tepkileri, moment | 0,06 |
| mil | Gediktaş | 6.3.3 | yatak tepkileri, ömür oranı | 0,00 |
| mil | Gediktaş | 6.3.6 | eşdeğer yük, ömür | 0,69 |
| mil | Gediktaş | 6.3.19 | yatak tepkileri, gerekli C | 0,13 |
| mil | Gediktaş | 6.3.20 | gerekli C | 0,08 |
| mil | Gediktaş | 9.4 | yatak tepkileri, moment | 0,01 |
| mil | Gediktaş | 9.6 | tork, Ft, Fr, yatak tepkileri | 0,04 |
| mil | Gediktaş | 9.14 | yatak tepkileri | 0,20 |
| mil | İTÜ Makina Elemanları I | final 14.01.2005, soru 6 | yatak tepkileri, gerekli C | 0,03 |
| mil | İTÜ Makina Elemanları I | 2. yıliçi 19.12.2005, soru 5 | rijitlik, birinci kritik devir | 0,02 |
| mil | İTÜ Makina Elemanları I | final 12.08.2011, soru 5 | gerekli C | 0,00 |
| mil | İTÜ Makina Elemanları I | final 07.08.2009, soru 5 | ömür | 0,00 |
| mil | İTÜ Makina Elemanları I | çözümlü soru, kren tekeri | gerekli basınç, gerekli sıkılık, göbeğin kaldırdığı basınç, ısıtma sıcaklığı | 0,27 |
| mil | İTÜ Makina Elemanları I | çözümlü soru, küçük dişli | tork, gerekli basınç, gerekli sıkılık | 0,10 |
| mil | İTÜ Mekanik Titreşimler | 1. vize, soru 9 | birinci kritik devir | 0,11 |
| mil | İTÜ Mekanik Titreşimler | 2. vize 09.12.2013, soru 1 | birinci kritik devir | 0,00 |
| mil | İTÜ Mekanik Titreşimler | 1. vize, soru 3 | rijitlik, doğal frekans | 0,09 |
| mil | İTÜ Mekanik Titreşimler | 1. vize, soru 8 | rijitlik, doğal frekans | 0,10 |
| mil | Mukavemet 2 | kademeli mil | dönme açısı | 0,04 |
| mil | Mukavemet 2 | dört torklu mil | tork, kayma gerilmesi | 0,03 |
| dişli | Gediktaş | 9.4 | Ft | 0,00 |
| dişli | Gediktaş | 9.5 | Ft, Fn | 0,04 |
| dişli | Gediktaş | 9.6 | Ft, Fr | 0,02 |
| dişli | Gediktaş | 9.10 | eksen aralığı, Ft, Fr, Fa | 0,04 |
| dişli | Gediktaş | 9.11 | taksimat çapı, Ft, Fr, Fa | 0,03 |
| dişli | Gediktaş | 9.12 | taksimat çapı, baş çapı, taban çapı | 0,00 |
| dişli | Gediktaş | 9.14 | Ft, Fr | 0,00 |
| kayış | Gediktaş | 7.3 | hız, Ft, sarılma açısı, eğilme gerilmesi, çekme gerilmesi, toplam gerilme | 0,82 |
| kayış | Gediktaş | 7.5 | hız, Ft, sarılma açısı | 0,68 |
| kayış | Gediktaş | 7.6 | F1, F2, Ft, hız, mil kuvveti, güç | 0,86 |
| kayış | Gediktaş | 7.7 | hız, Ft, sarılma açısı, F1, F2, çekme gerilmesi, toplam gerilme, kayış boyu, eğilme frekansı | 0,30 |
| kayış | Gediktaş | 7.8 | hız, sarılma açısı, iletilebilen güç | 0,92 |
| kayış | Gediktaş | 7.14 | Ft, hız, F1, F2, gerekli genişlik | 0,38 |
| kayış | Gediktaş | 7.15 | Ft, hız, F1, F2, gerekli genişlik | 0,79 |
| kayış | Gediktaş | 7.17 | hız, kayış boyu | 0,07 |
| kayış | Gediktaş | 7.18 | sarılma açısı, hız | 0,40 |
| kayış | Gediktaş | 7.19 | sarılma açısı, hız, kayış boyu | 0,19 |
| kayış | Gediktaş | 7.20 | sarılma açısı, hız | 0,25 |
| kayış | Gediktaş | 7.21 | hız, eğilme gerilmesi, santrifüj gerilmesi, çekme gerilmesi, F1, F2, iletilebilen güç | 0,33 |
| kayış | Gediktaş | 7.22 | hız, Ft, F1, F2, çekme gerilmesi, eğilme gerilmesi, santrifüj gerilmesi, toplam gerilme, sarılma açısı | 0,87 |
| cıvata | Gediktaş | 3.6.17 | sıkma momenti, çekme gerilmesi | 0,49 |
| cıvata | Gediktaş | 3.6.19 | cıvata rijitliği | 0,41 |
| cıvata | Gediktaş | 3.6.20 | cıvata rijitliği, parça rijitliği | 0,17 |
| cıvata | Gediktaş | 3.6.24 | en büyük cıvata kuvveti, en büyük gerilme | 0,12 |
| cıvata | Gediktaş | 3.6.26 | sıkma momenti | 0,45 |
| cıvata | Gediktaş | 3.6.27 | en büyük cıvata kuvveti, parça rijitliği, sıkma momenti | 0,72 |
| cıvata | Gediktaş | 3.6.28 | parça rijitliği, ek cıvata kuvveti, en büyük gerilme, gerilme genliği, sıkma momenti | 0,45 |
| cıvata | Gediktaş | 3.6.29 | işletme kuvveti, ek cıvata kuvveti, en büyük gerilme, gerilme genliği | 0,40 |
| cıvata | Gediktaş | 3.6.32 | en büyük cıvata kuvveti, sıkma momenti | 0,54 |
| cıvata | Gediktaş | 3.6.33 | cıvata rijitliği, ek cıvata kuvveti, montajdaki eşdeğer gerilme, gerilme genliği, yorulma emniyeti | 0,34 |
| cıvata | Gediktaş | 3.6.34 | kalan ön gerilme | 0,11 |
| cıvata | Gediktaş | 3.6.36 | sıkma momenti, çözme momenti, kalan ön gerilme, gerilme genliği, montajdaki eşdeğer gerilme | 0,23 |
| cıvata | İTÜ Makina Elemanları I | uygulama 4, soru 1 | ön gerilme, sıkma momenti | 0,48 |
| cıvata | İTÜ Makina Elemanları I | uygulama 4, soru 2 | ön gerilme, işletme kuvveti | 0,44 |

</details>

Kaynaklar: Gediktaş ve diğ., *Makina Elemanları Problemleri*; İTÜ Makina Elemanları I
ve Mekanik Titreşimler sınavları; Mukavemet 2 ders örnekleri.

- Kaynaklar basit kiriş formülünü kullandığı için rijitlik soruları kayma etkisi kapalıyken çözülür. Kitabın santrifüj
  kuvvetini ihmal ettiği kayış sorularında program da ihmal eder.
- Kitabın kayış bölümündeki 22 sorudan 13'ü tablodadır. Gergi kasnaklı dördünde (7.14, 7.15, 7.21, 7.22) sarılma açısı
  kitaptan alınır, gergi kasnağı hesaplanmaz. Tabloda olmayanlardan dördünün konusu programın kapsamında değildir; beşinde
  kitap ara değerleri iki haneye yuvarladığı için fark %1'i aşar.
- Bu karşılaştırmada olmayanlar: milde yorulma emniyeti, feder boyu ve eğim; dişlide diş dibi ve yüzey emniyeti; dar V ve
  dişli kayış. Onlar ikinci programla ve testlerle denetlenir. Değişken burulma için kaynaklarda çözülmüş soru bulunamadı.

### İkinci programla karşılaştırma

Üç hesabın yöntemi ayrı bir programda ikinci kez yazıldı, rastgele üretilen tasarımlarda sonuçlar karşılaştırıldı
(sayılara iki programın da hesaplanamaz bulduğu tasarımlar dahildir):

| Hesap | Tasarım | Karşılaştırılanlar | Sayılardaki fark |
|---|---|---|---|
| Kayış-kasnak | 57.000 | seçim denemeleri, güç, kuvvetler, gerilmeler, kasnak gövdesi, kütle, uyarılar, karar | milyonda birin altında |
| Dişli çifti | 22.500 | geometri, kuvvetler, faktörler, SF ve SH, modül seçimi, gövde, kütle, uyarılar, karar | milyonda birin altında |
| Mil | 8.956 | kuvvetler, çap, βk, yorulma, rulman, feder, sıkı geçme, kamalı mil, montaj, omuzlar, sehim, kritik devir, burulma, karar | %0,1'in altında |

Kararlar ve seçilen parçalar hep aynı çıktı. İkinci program bu depoda yoktur.

### Üç boyutlu hesapla karşılaştırma

Kayma etkisi, ayrı yapılmış bir üç boyutlu doğrusal elastisite hesabıyla karşılaştırıldı:
düz Ø30 mm mil, ortada 1000 N ve 2 kg, yataklar arası uzaklık l, yatakların dışında 15'er mm uç.
Hesapta geometri eksenel simetrik, yük birinci harmonik olarak alındı; çözücü bu depoda yoktur.

| l/d | Sehim, kayma kapalı [µm] | Sehim, kayma açık [µm] | Sehim, 3B [µm] | n_kr1, kayma kapalı [d/dk] | n_kr1, kayma açık [d/dk] | n_kr1, 3B [d/dk] |
|---|---|---|---|---|---|---|
| 3 | 1,819 | 2,262 | 2,244 | 149.039 | 133.716 | 134.230 |
| 4 | 4,311 | 4,903 | 4,879 | 95.235 | 89.309 | 89.519 |
| 6 | 14,551 | 15,438 | 15,402 | 50.167 | 48.699 | 48.753 |
| 10 | 67,367 | 68,846 | 68,784 | 21.936 | 21.697 | 21.706 |

Kayma etkisi açıkken fark sehimde %1'den, birinci kritik devirde %0,5'ten azdır. Basit kiriş
teorisi l/d = 3 için sehmi %19 düşük, kritik devri %11 yüksek verir.

### Testler

- Beklenen değerler programdan bağımsız hesaplanmıştır; sonuçlar bunlarla karşılaştırılır.
- Raporlardaki sayısal hesap satırları ayrıştırılıp yazılan sayılardan yeniden hesaplanır; sonuç tabloları hücre hücre
  denetlenir.
- Kuvvet ve moment dengesi ayrıca denetlenir. Mil aynalanınca ya da uçtan uca çevrilince sonuçlar da aynı biçimde değişir.
  Bir kayış ya da dişli çiftinin iki parçası iki ayrı mile aktarılınca kuvvetler birbirini götürür.
- Diş dibi eğrisi, dişi açan takımın hareketi benzetilerek denetlenir; kayış kuvvetleri sürtünme denkleminin sayısal
  çözümüyle karşılaştırılır.
- STEP modellerinin hacmi analitik hesapla karşılaştırılır; dosya yeniden okunarak kontrol edilir.
- Çizimlerdeki yazıların üst üste binmediği, hatalı girdi, YETERSİZ sonuç, PDF içeriği ve arayüz davranışı da test edilir.
- Bu sayfadaki örnek tablolarının ve soru tablosunun sayıları da programın sonuçlarıyla karşılaştırılır.

```bash
python -m pytest
```

Testler hesapların seçilen yönteme uyduğunu gösterir; sonuçlar deneyle karşılaştırılmamıştır. Üç boyutlu karşılaştırma
yalnız düz milin sehmi ve birinci kritik devri için yapılmıştır.

## Sınırlar

**Kayış-kasnak**
- İki kasnak vardır; gergi kasnağı, klasik V kayışı (A, B, C) ve poli-V yoktur.
- Kayış ömrü hesaplanmaz. V kayışında güç değerleri üreticiye göre değişir; sipariş öncesi kayışın kataloğuna bakılmalıdır.
- Kasnağın cidar, perde ve göbek ölçüleri tasarım kurallarıdır, gerilme hesabı değildir.

**Dişli çifti**
- Yalnız dıştan çalışan alın dişlisi; iç, konik, planet dişli ve sonsuz vida yoktur.
- Sürekli çalışma ve sabit yük kabul edilir; yenme, aşınma ve ısınma hesaplanmaz.
- Ölçüler boşluksuz anma ölçüleridir; diş kalınlığı payı ve yan boşluk yoktur.

**Mil**
- Milde tam iki eleman vardır; öbür yükler ek kuvvet olarak girilir.
- Burkulma kontrol edilmez, eksenel kuvvetin sehme etkisi hesaba katılmaz.
- Burulma türü seçilmezse burulma sabit kabul edilir. Değişken burulmada eğilme ve burulma
  genliklerinin aynı anda etkidiği, çevrim sayısının sınırsız olduğu varsayılır.
- Elle girilen βk hem eğilme hem burulma genliğine uygulanır; otomatik βk'de ikisi ayrıdır.
- Otomatik βk yalnız kademe, feder yuvası, sıkı geçme ve kamalı mil için vardır; segman yuvası ve
  delik gibi çentiklerde βk'yi kullanıcı girer. Kamalı milde göbeğin kenar etkisini ve kama çıkışını
  içermez.
- Sıkı geçmede göbek düz halka sayılır; radyal kuvvetin ve devrilme momentinin yüzey basıncına
  etkisi hesaplanmaz.
- Kamalı kademe iç çaplı düz mil sayılır; bu yüzden gerçek sehim hesaplanandan biraz küçük, kritik
  devir biraz büyüktür.
- Rijitlik hesabında yataklar rijit alınır. Gerçek yataklar esnektir; bu yüzden
  gerçek kritik devir hesaplanandan düşük, gerçek sehim daha büyüktür.
- Kritik devirde jiroskopik etki yoktur ve yalnız ilk üç mod kontrol edilir.
- Feder yuvası ve göbeklerin rijitliğe etkisi ihmal edilir.
- Kaplinin yalnızca tork ilettiği kabul edilir. Ağırlıklar ihmal edilir; önemliyse ek kuvvet olarak
  girilebilir.
- Makaralı rulman yalnız NU tipidir ve yalnız serbest yatakta kullanılır.
- Omuz kontrolü yalnız kademe çaplarına bakar; omuz yüksekliği, segman ve somun hesaplanmaz.
- Sıkı geçme dışındaki geçme toleransları kontrol edilmez.

**Arayüz**
- Ondalık ayırıcı virgül ya da nokta olabilir (7,5 = 7.5); binlik ayırıcı kullanılmaz. "20.000" yazılırsa 20 okunur ve
  hemen altında uyarı çıkar.
- Özel rulman kataloğu yalnızca komut satırında kullanılabilir.

## Dosyalar

| Konum | İçerik |
|---|---|
| `belt_sizing/` | Kayış-kasnak: hesap, girdi okuma, rapor, çizim, STEP |
| `gear_sizing/` | Dişli çifti: hesap, girdi okuma, rapor, çizim, STEP |
| `shaft_sizing/` | Mil: hesap, girdi okuma, rapor, çizim, STEP; üç hesabın ortak parçaları |
| `app.py`, `ui/` | Streamlit arayüzü ve üç sayfası; hesap yapmaz |
| `examples/` | Mil tasarımları; `disli/` ve `kayis/` içinde ötekiler |
| `docs/` | Yöntem belgeleri, örnek raporlar ve görüntüler |
| `tests/` | Testler |

## English summary

A Python tool for three linked machine element calculations: belt drives, gear pairs and shafts. The diameter,
force, speed and mass of a pulley or gear are transferred to the shaft calculation with one button.

- **Belt drives:** flat, narrow V (SPZ to SPC) and timing belts (XL to XXH). The tool selects the section or pitch, the
  pulleys, the number of belts or the width, and a standard length, and sizes the pulley bodies.
- **Gear pairs:** external spur and helical gears with profile shift. Root and flank safety follow DIN 3990; the tool can
  select the module and checks undercut, interference, contact ratio and the rim around the bore.
- **Shafts:** stepped shafts on two bearings with two elements (gears, pulleys, couplings) and extra forces. Static and
  fatigue safety (Smith diagram, notch factors per DIN 743-2), bearing selection, keys, interference fits and splines,
  assembly checks, deflection, critical speeds and twist (Timoshenko beam elements).

Each calculation shows its steps and exports a PDF report and a STEP model. The interface and the reports are in Turkish.

The results were compared with 233 values from 65 textbook and exam problems (largest difference 0.92%). A separately
written second program gave the same decisions on 57,000 random belt drives, 22,500 gear pairs and 8,956 shafts. For plain
shafts with l/d from 3 to 10, deflection and the first critical speed agree with a separate 3D linear elasticity
calculation within 1% and 0.5%.

For educational use only: real designs must be checked by a qualified engineer. Developed with the help of AI (Claude).

## Hazırlayan ve lisans

Hazırlayan: Samet Timur Sarıhan, İTÜ Makina Mühendisliği öğrencisi

Kod, yapay zekâ (Claude) desteğiyle geliştirildi.

Lisans: [MIT](LICENSE)
