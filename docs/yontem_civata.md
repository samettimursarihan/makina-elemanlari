# Cıvata Bağlantısı Hesabı: Yöntem, Girdiler ve Varsayımlar

Bu belge `bolt_sizing` paketinin hesap yöntemini, girdi alanlarını ve
varsayımlarını anlatır. Öteki hesapların belgeleri: [mil](yontem.md),
[dişli çifti](yontem_disli.md), [kayış-kasnak](yontem_kayis.md).

- [Kullanım](#kullanım)
- [Tasarım dosyası](#tasarım-dosyası)
- [Diş ve dayanım](#diş-ve-dayanım)
- [Cıvata başına yük](#cıvata-başına-yük)
- [Cıvatanın rijitliği](#cıvatanın-rijitliği)
- [Parçaların rijitliği](#parçaların-rijitliği)
- [Ön gerilme ve oturma](#ön-gerilme-ve-oturma)
- [Sıkma ve çözme momenti](#sıkma-ve-çözme-momenti)
- [İşletmede kuvvetler](#işletmede-kuvvetler)
- [Gerilmeler ve emniyetler](#gerilmeler-ve-emniyetler)
- [Seçim ve karar](#seçim-ve-karar)
- [Uyarılar ve notlar](#uyarılar-ve-notlar)
- [Hata mı, YETERSİZ mi?](#hata-mı-yetersiz-mi)
- [Çizimler ve PDF raporu](#çizimler-ve-pdf-raporu)
- [Tablolar](#tablolar)
- [Ders formülleriyle karşılaştırırken](#ders-formülleriyle-karşılaştırırken)
- [Varsayımlar](#varsayımlar)
- [Kapsam dışı](#kapsam-dışı)
- [Doğrulama](#doğrulama)
- [Kaynaklar](#kaynaklar)

## Kullanım

Ön gerilmeli cıvata bağlantısının ön gerilmesini, sıkma momentini, akmaya, yorulmaya ve
kaymaya karşı emniyetini hesaplar. Ölçüsü ve kalitesi verilmiş cıvatayı denetler; `auto`
yazılan ya da hiç yazılmayan ölçü ve kaliteyi kendi seçer.

```bash
python -m bolt_sizing examples/civata/kapak.yaml    # basınçlı kabın kapağı: ölçüyü program seçer
python -m bolt_sizing examples/civata/sac.yaml      # enine yükü sürtünmeyle taşıyan sac bağlantısı: kaliteyi program seçer
python -m bolt_sizing examples/civata/konsol.yaml   # cıvata grubu: ölçü ve kaliteyi program seçer
python -m bolt_sizing examples/civata/uzar.yaml     # inceltilmiş şaftlı cıvata, sıkma momenti verilmiş
python -m bolt_sizing examples/civata/contali.yaml  # contalı kapak, dökme demir gövdeye vidalanan cıvatalar

python -m bolt_sizing <dosya> --pdf          # çizimler ve PDF raporu da üretilir
```

| Seçenek | Üretilen |
|---|---|
| yok | Yalnız terminal raporu; dosya yazılmaz |
| `--output-dir klasör` | Çizimler (PNG), bu klasöre |
| `--pdf` | Çizimler ve `<ad>_civata_rapor.pdf` |

`--pdf` için klasör verilmezse dosyalar `cikti` klasörüne yazılır. `<ad>`, tasarım dosyasının
adıdır. STEP modeli yoktur.

Çıkış kodu, sonuç YETERSİZ olsa da 0'dır; girdi hatasında, hesaplanamayan tasarımda ve dosya
yazılamazsa 1'dir.

Uzunluklar mm, kuvvetler N, gerilmeler MPa, rijitlikler N/mm, oturma µm'dir. Aksi yazılmadıkça
kuvvetler bir cıvatadadır.

## Tasarım dosyası

Dosyanın en üst seviyesinde `bolted_joint` ve isteğe bağlı `report` bulunur. Mil, dişli ve
kayış tasarımları bu programla açılmaz; ileti doğru programı yazar.

`bolted_joint` alanlarının hepsi isteğe bağlıdır; koşullar tablonun altındadır:

| Alan | Açıklama | Aralık | Varsayılan |
|---|---|---|---|
| `size` | Ölçü (tablodaki adlar) ya da `auto` | | `auto` |
| `grade` | Kalite ya da `auto`; sayı ya da metin yazılabilir | 3.6…12.9 | `auto` |
| `count` | Cıvata sayısı z | tam sayı, 1…200 | 1 |
| `axial_n` | Bağlantıyı ayırmaya çalışan toplam eksenel kuvvet F | > 0 | yok |
| `pressure` | `{pressure_bar, diameter_mm}`: F = p·π/4·D², 1 bar = 0,1 MPa | > 0 | yok |
| `shear_n` | Sürtünmeyle taşınan toplam enine kuvvet FQ | > 0 | yok |
| `group` | `{positions_mm, force_n, point_mm}`: cıvata grubu | 2…200 cıvata | yok |
| `load_ratio` | R = en küçük yük / en büyük yük; 1 durağan, 0 sıfırla en büyük arasında, −1 tam değişken | −1…1 | 1 |
| `grip` | Sıkılan parçalar (aşağıda) | | yok |
| `stiffness_ratio` | CD/Cz elle | > 0 | yok |
| `load_plane_factor` | n = l/lk: kuvvetin etkidiği düzlemler arası / sıkma boyu | 0…1 | 1 |
| `bolt` | `{segments_mm, length_mm, modulus_mpa}`: şaft parçaları `[[çap, boy], …]` (dişli kısımda çap yerine `d3`) ya da cıvata boyu; E | > 0 | `modulus_mpa` 210000 |
| `tapped` | `{depth_mm, material}`: somun yerine gövdeye açılmış diş; `material` isteğe bağlı | `depth_mm` > 0 | somun |
| `friction` | Sürtünme katsayısı μ; tek sayı ya da `[dişte, baş altında]` | 0,05…0,5 | 0,15 |
| `bearing_friction_diameter_mm` | Baş altındaki ortalama sürtünme çapı DK | > 0 | 1,4·d |
| `joint` | `{friction, surfaces}`: parçalar arasındaki μT ve sürtünen yüzey sayısı i | 0,05…1; tam sayı, 1…10 | 0,15; 1 |
| `preload` | Ön gerilme: `{force_n}`, `{torque_nm}`, `{yield_ratio}` ya da `{load_multiple}`, tam biri; ya da `auto` | `yield_ratio` 0,05…1; ötekiler > 0 | `auto` |
| `settling` | Oturma: `{um}` (toplam) ya da `{roughness_um}` (Rz, tablodan), tam biri | `um` ≥ 0; 0 < Rz ≤ 160 | hesaba katılmaz |
| `min_clamp_n` | Bir cıvatada kalması istenen en küçük sıkma kuvveti Fmin | ≥ 0 | 0 |
| `safety` | `{yield, fatigue, slip}`: istenen akma, yorulma ve kayma emniyetleri | 1…10 | 1,1; 1,5; 1,5 |
| `fatigue_limit_mpa` | Yorulma dayanımı σA, tablonun yerine | > 0 | tablodan |
| `thread_pressure_mpa` | Dişte izin verilen yüzey basıncı | > 0 | denetlenmez |

`grip` bloğundaki alanlar:

| Alan | Açıklama | Aralık | Varsayılan |
|---|---|---|---|
| `layers` | Parçalar; her biri kalınlık ya da `[kalınlık, E]` | 1…10 parça, > 0 | zorunlu; E = 210000 |
| `gasket` | Conta: `{thickness_mm, modulus_mpa, area_mm2}`, üçü de zorunlu; alan bir cıvataya düşen | > 0 | yok |
| `outer_diameter_mm` | Parçaların dış çapı DA | > dh | parça geniş |
| `hole_mm` | Delik çapı dh | ≥ d | tablodan |
| `bearing_diameter_mm` | Başın oturma çapı dw | > dh | tablodan |
| `area_mm2` | Eşdeğer silindirin alanı AD, elle | > 0 | hesaplanır |
| `stiffness_n_mm` | Parçaların rijitliği CD, elle | > 0 | hesaplanır |

Sıkma boyu lk, parçaların ve contanın kalınlıkları toplamıdır.

Birlikte yazılamayanlar:

- `group` ile `count`, `axial_n`, `pressure`, `shear_n`
- `axial_n` ile `pressure`
- `grip` ile `stiffness_ratio`
- `outer_diameter_mm`, `area_mm2` ve `stiffness_n_mm`'den ikisi; `stiffness_n_mm` ile `gasket`
- `segments_mm` ile `length_mm`

Koşullar:

- `bolt` ve `settling` yalnız `grip` varken yazılır.
- `size: auto` iken `hole_mm`, `bearing_diameter_mm`, `bearing_friction_diameter_mm`,
  `segments_mm` ve `length_mm` yazılamaz; her ölçünün kendi değeri kullanılır.
- Ölçü verilmişken delik cıvatadan küçük (dh < d), sayı olarak yazılan bir şaft çapı da delikten
  büyük olamaz; eşit olabilirler.
- Cıvatalara eksenel kuvvet geliyorsa `grip` ya da `stiffness_ratio` gerekir.
- Hiç yük yoksa ön gerilme `force_n`, `torque_nm` ya da `yield_ratio` ile verilir; `load_ratio`,
  `min_clamp_n` ve `load_plane_factor` yazılamaz.

Üst düzeydeki `report: {project, author}` hesabı ve terminal raporunu etkilemez. Ölçü ve malzeme
adlarında büyük/küçük harf ve Türkçe harfsiz yazım fark etmez.

## Diş ve dayanım

```
d2 = d − 0,649519·P        d3 = d − 1,226869·P        H1 = 0,541266·P        (üç ondalığa yuvarlanır)
ds = (d2 + d3)/2           As = π/4·ds²
σAk = (birinci rakam)·(ikinci rakam)·10               8.8 → 640, 10.9 → 900, 12.9 → 1080 MPa
```

Amin, As ile en ince şaft parçasının alanının küçüğüdür; dT buna karşılık gelen çaptır (ds ya da
şaftın çapı). `segments_mm`'de çapı `d3` yazılan parça dişli kısımdır, burada sayılmaz: dişin
gerilme kesiti As zaten hesaptadır. Sayı olarak yazılan her çap sayılır.

## Cıvata başına yük

Yük en büyük değerinde t = 1, en küçüğünde t = R'dir; bütün bileşenler birlikte değişir. Grup
yoksa cıvatalar eş yüklüdür: Fiş = F/z, Q = FQ/z.

**Grup.** x sağa, y yukarı, z parçadan dışarıdır: Fz > 0 bağlantıyı ayırır. `point_mm` kuvvetin
etkidiği noktadır, z = 0 birleşme yüzeyidir. Koordinatlar cıvataların ağırlık merkezine (xs, ys)
taşınır: x' = x − xs, y' = y − ys, rx = X − xs, ry = Y − ys.

```
Mx = ry·Fz − Z·Fy        My = Z·Fx − rx·Fz        Mz = rx·Fy − ry·Fx

Fiş = Fz/z + a·x' + b·y'
Σx'²·a + Σx'y'·b = −My        Σx'y'·a + Σy'²·b = Mx        (a ve b bu iki denklemden)

J = Σ(x'² + y'²)        Qx = Fx/z − Mz·y'/J        Qy = Fy/z + Mz·x'/J        Q = √(Qx² + Qy²)
```

Bütün cıvatalar bir doğru üzerindeyse moment yalnız doğru boyunca dağıtılır. Doğru etrafında
moment varsa bu dizilim onu taşıyamaz, hata verilir.

Aşağıdaki en büyük ve en küçük değerler bütün cıvatalar ve yükün iki ucu üzerinden alınır.

## Cıvatanın rijitliği

`segments_mm` verildiyse 1/Cz = Σ l/(E·π/4·çap²); `d3` yazılan parçada çap, ölçünün d3'üdür.
Verilmediyse:

- Cıvatanın boyu l, somunluda lk + m + 2P'den, gövdeye vidalananda lk + `depth_mm`'den küçük
  olmayan ilk standart boydur. En uzun standart boy yetmiyorsa hesaplanan boyun kendisi alınır.
  `length_mm` verildiyse l odur.
- Diş boyu b = 2d + 6 (l ≤ 125), 2d + 12 (l ≤ 200), 2d + 25 (üstü).
- Dişsiz şaft lş = l − b, en az 0. lş > lk çıkarsa tam dişli cıvata kabul edilir, lş = 0.

```
1/Cz = lş/(E·π/4·d²) + (lk − lş)/(E·π/4·d3²)
```

Gövdeye vidalananda gövdedeki diş en az l − lk derinliğinde olmalıdır; raporda yazılır.

## Parçaların rijitliği

Parçalar eşdeğer bir silindirle temsil edilir. DA verilmediyse DA = dw + lk alınır:

```
DA < dw:              AD = π/4·(DA² − dh²)
dw ≤ DA ≤ dw + lk:    AD = π/4·(dw² − dh²) + π/8·dw·(DA − dw)·{[(lk·dw/DA²)^(1/3) + 1]² − 1}
DA > dw + lk:         ikinci bağıntı, DA = dw + lk ile

1/CD = Σ li/(Ei·AD) + lconta/(Econta·Aconta)
Φ = Cz/(Cz + CD) = 1/(1 + CD/Cz)        Φe = n·Φ
```

Φe, eksenel yükün cıvataya giden payıdır. Gövdeye vidalananda da aynı bağıntı kullanılır.

## Ön gerilme ve oturma

FM montajdaki, Fön = FM − Fo oturmadan sonra kalan ön gerilmedir.

```
Fo = δo/(1/Cz + 1/CD)        δo = diş + k·(baş ya da somun altı) + j·(ara yüzey)        (Rz ile, tablodan)
```

Somunluda k = 2, j = parça sayısı − 1; gövdeye vidalananda k = 1, j = parça sayısı. Conta da bir
parça sayılır.

| `preload` | FM |
|---|---|
| `force_n` | Verilen değer |
| `torque_nm` | Ms bağıntısından |
| `yield_ratio` | oran·σAk·Amin |
| `load_multiple` | kat·Fiş,maks |
| `auto` | Fo + en büyük{ 2,5·Fiş,maks ; (1 − Φe)·t·Fiş + max(Fmin, SK·\|t\|·Q/(μT·i)) }; contalı bağlantıda 2,5 yerine 3,5 |

`auto`'da SK istenen kayma emniyetidir. `auto` ya da `load_multiple` iken yükten bulunan ön gerilme
(Fo eklenmeden) sıfır ya da eksi çıkarsa, örneğin yük yalnız bastırıyorsa, hata verilir.

## Sıkma ve çözme momenti

```
tan β = P/(π·d2)        tan ρ' = μdiş/cos 30°
Mdiş = FM·d2/2·tan(β + ρ')        Mbaş = FM·μbaş·DK/2        Ms = Mdiş + Mbaş
Mç = FM·[d2/2·tan(ρ' − β) + μbaş·DK/2]
```

## İşletmede kuvvetler

Ön gerilmesi F0 olan cıvatanın kuvveti:

```
B(t) = max(0; F0 + Φe·t·Fiş; t·Fiş)
Fmaks = en büyük B, F0 = FM ile
Fkal = en küçük [Fön − (1 − Φe)·t·Fiş]
SK = en küçük μT·i·max(0; Fön − (1 − Φe)·t·Fiş)/(|t|·Q)
```

B'nin üçüncü terimi parçalar ayrılınca geçerlidir: yükün tamamı cıvatadadır. Fmaks oturmadan
önceki ön gerilmeyle bulunur. Fkal kalan ön gerilmedir, raporda eksi değeri de yazılır.

## Gerilmeler ve emniyetler

```
σM = FM/Amin        τ = Mdiş/(π/16·dT³)        σv,M = √(σM² + 3·τ²)        (montajda)
σ = max(FM; Fmaks)/Amin        σv = √(σ² + 3·τ²)        SA = σAk/σv        (işletmede)
σg = max|B(1) − B(R)|/(2·Amin), F0 = Fön ile        SD = σA/σg
p = max(FM; Fmaks)/[(m/P)·π·d2·H1]
```

Gövdeye vidalananda p'de m yerine `depth_mm` kullanılır. Yük cıvatanın kuvvetini değiştirmiyorsa
(σg = 0) yorulma denetlenmez, σA aranmaz.

## Seçim ve karar

Ölçü ve kalite verilmişse tek deneme yapılır; sonuç, yetersiz de olsa odur. Değilse:

1. `grade: auto` iken 8.8, 10.9 ve 12.9 sırayla denenir.
2. `size: auto` iken her kalitede kaba dişli ölçüler (M3…M48) küçükten büyüğe denenir, ilk
   uygun ölçüde durulur; sonra öteki kaliteye geçilir. Delik parçaya sığmıyorsa o kalitede daha
   büyük ölçüler denenmez. Böylece rapordaki tabloda kalitelerin gerektirdiği ölçüler yan yana
   görülür.
3. Seçilen, sıradaki ilk kalitenin uygun ölçüsüdür. Hiçbiri uymazsa seçim yapılmaz, sonuç
   YETERSİZ'dir; rapor ne yapılabileceğini yazar.

UYGUN koşulları (karşılaştırmalarda bağıl 10⁻⁹ pay vardır):

| Kısa ad | Koşul |
|---|---|
| akma | SA ≥ istenen |
| yorulma | SD ≥ istenen; yalnız σg > 0 iken |
| kalan ön gerilme | Fkal > 0 ve Fkal ≥ Fmin |
| kayma | SK ≥ istenen; yalnız enine kuvvet varken |
| diş basıncı | p ≤ `thread_pressure_mpa`; yalnız verildiyse |
| vidalama derinliği | `depth_mm` ≥ tablodaki derinlik; yalnız `material` yazıldıysa |
| cıvata boyu | Verilen `length_mm` ≥ lk + m, gövdeye vidalananda ≥ lk + `depth_mm` |

Hesaplanamayan deneme tabloda nedeniyle görünür:

| Kod | Neden |
|---|---|
| `no_fatigue` | yorulma dayanımı tabloda yok (`fatigue_limit_mpa` yazılabilir) |
| `no_room` | delik parçaya sığmıyor: DA ≤ dh |

Ölçü ve kalite verilmişken ikisi de hatadır. `no_room` ölçü verilmişse kalite `auto` olsa da
hatadır.

## Uyarılar ve notlar

Sonucu (UYGUN / YETERSİZ) değiştirmezler.

| Tür | Kod | Ne zaman |
|---|---|---|
| UYARI | `low_preload` | Fön/Fiş,maks < 2,5 (contalı bağlantıda 3,5) |
| UYARI | `not_self_locking` | β ≥ ρ': diş otoblokajlı değil |
| UYARI | `unloaded_bolt` | Bir cıvatada Fön + Φe·t·Fiş < 0: bastıran yük ön gerilmeyi sıfırlıyor |
| UYARI | `engagement_table` | Bu kalite ve hatve için vidalama derinliği tabloda yok |
| NOT | `no_settling` | `settling` yazılmadı, oturma kaybı hesaba katılmadı |
| NOT | `segment_sum` | `segments_mm` boylarının toplamı lk'dan 0,01 mm'den çok farklı |
| NOT | `thread_segment` | Amin'i `segments_mm`'e sayı olarak yazılmış bir parça belirliyor ve çapı d3'ten en çok 0,01 mm farklı; dişli kısımsa `d3` yazılmalıdır |
| NOT | `full_thread` | Bu boyda dişsiz kısım lk'dan uzun olurdu, tam dişli cıvata kabul edildi |
| NOT | `nonstandard_length` | Cıvatanın boyu standart boylar arasında yok |

## Hata mı, YETERSİZ mi?

Girdi tutarsızsa ya da hesap yapılamıyorsa hata verilir. Hesap yapılabiliyor ama bağlantı
yetmiyorsa sonuç YETERSİZ'dir.

| Durum | Sonuç |
|---|---|
| Aralık dışı değer; bilinmeyen, eksik ya da birlikte verilemeyen alan | Hata |
| Bilinmeyen ölçü, kalite ya da malzeme (geçerli adlar listelenir) | Hata |
| Aynı yerde iki cıvata; grubun kuvvetinin üç bileşeni de 0 | Hata |
| dw ≤ dh; ölçü verilmişken DA ≤ dh | Hata |
| Ölçü verilmişken dh < d ya da sayı olarak yazılan bir şaft çapı > dh | Hata |
| Bir doğru üzerindeki cıvatalarda doğru etrafında moment | Hata |
| Ön gerilme yükten bulunamıyor | Hata |
| Ölçü ve kalite verilmiş, yük değişken, σA tabloda yok | Hata |
| Değerler hesap yapılamayacak kadar büyük ya da küçük | Hata |
| Yukarıdaki yedi koşuldan biri sağlanmıyor | YETERSİZ |
| Seçimde hiçbir deneme uygun değil | YETERSİZ |

## Çizimler ve PDF raporu

**Çizimler.** Yalnız tasarımda karşılığı olanlar yazılır; bu tasarımda çizilmeyen dosyanın
önceki çalıştırmadan kalanı silinir. Seçim yapılamadıysa yalnız grubun çizimi vardır.

| Dosya | Ne zaman | İçerik |
|---|---|---|
| `<ad>_grup.png` | `group` varken | Cıvataların yerleri, ağırlık merkezi, kuvvetin etkidiği nokta ve düzlem içi kuvvet; her cıvatada Q oku ve Fiş |
| `<ad>_kesit.png` | `grip` varken | Bir cıvatanın ekseninden ölçekli kesit: parçalar, conta, delik, cıvata, somun ya da gövde; lk, l, dh, DA |
| `<ad>_ucgen.png` | En büyük Fiş sıfırdan büyükken | Ön gerilme üçgeni ve işletme noktaları; FM, Fön, Fo, B, Fkal |
| `<ad>_emniyet.png` | Seçim yapıldıysa | Sınırı olan her koşulun değeri / istenen değeri |

- **Grup.** Q oklarının boyu Q ile orantılıdır. 20'den çok cıvatada Fiş yalnız en çok
  zorlananın yanına yazılır. Nokta, cıvatalardan çok uzaktaysa (grubun yarı genişliğinin 1,75
  katı) çizimin kenarına konur ve ağırlık merkezine uzaklığı yazılır.
- **Kesit.** Baş ve somun köşeden köşeye görünür: e = s/cos 30°. Başın yüksekliği k ve anahtar
  ağzı s yalnız çizimde kullanılır. DA verilmediyse parçalar dw + lk genişliğinde, kenarları
  kesik çizgiyle çizilir. `segments_mm` verildiyse diş somunun altına 2P taşar.
- **Emniyetler.** Çubuklar 3'te kesilir, değer yanlarında yazılıdır. Üst sınırı olan diş
  basıncında oran, izin verilen / p'dir.

**Ön gerilme üçgeni** en büyük Fiş'i alan cıvata içindir. Kuvvet parçaların içinden etkiyorsa
(n < 1) parçaların bir bölümü cıvatayla birlikte uzar; doğruların eğimleri buna göredir:

```
1/Cz' = 1/Cz + (1 − n)/CD        CD' = CD/n        Cz'/(Cz' + CD') = n·Φ = Φe
```

Cıvatanın doğrusu 0'dan Fön'e Cz' eğimiyle çıkar, parçalarınki Fön'den CD' eğimiyle iner. Fiş'in
Φe payı cıvatanın kuvvetini artırır, kalanı parçalarınkini azaltır. n = 0 iken CD' sonsuzdur,
parçaların doğrusu diktir. Parçalar ayrılmışsa Fkal 0 çizilir, B = Fiş olur ve ayrıldıkları
yazılır. R 1'den farklıysa en küçük yükün noktası da konur, cıvatanın kuvvetinin değiştiği aralık
taranır. `stiffness_ratio` ile verilen bağlantıda Cz = 1 ve CD = `stiffness_ratio` alınır: üçgenin
biçimi doğrudur, uzamalar ölçeksizdir.

**PDF raporu.** Girdiler (her değerin yanında girildiği, tablodan ya da varsayılan olduğu),
numaralı hesap bölümleri, özet, çizimler, varsayımlar ve kaynaklar. Hesap adımları terminal
raporununkilerdir. Seçim yapılamadıysa da yazılır; denemelerin tablosu B bölümündedir.

## Tablolar

**Kaba diş** (DIN 13; dw ISO 4014, dh ISO 273 orta, m ISO 4032; mm, As mm²):

| Ölçü | P | d2 | d3 | H1 | As | dw | dh | m |
|---|---|---|---|---|---|---|---|---|
| M3 | 0,5 | 2,675 | 2,387 | 0,271 | 5,031 | 4,57 | 3,4 | 2,4 |
| M4 | 0,7 | 3,545 | 3,141 | 0,379 | 8,777 | 5,88 | 4,5 | 3,2 |
| M5 | 0,8 | 4,480 | 4,019 | 0,433 | 14,183 | 6,88 | 5,5 | 4,7 |
| M6 | 1 | 5,350 | 4,773 | 0,541 | 20,121 | 8,88 | 6,6 | 5,2 |
| M8 | 1,25 | 7,188 | 6,466 | 0,677 | 36,606 | 11,63 | 9 | 6,8 |
| M10 | 1,5 | 9,026 | 8,160 | 0,812 | 57,994 | 14,63 | 11 | 8,4 |
| M12 | 1,75 | 10,863 | 9,853 | 0,947 | 84,264 | 16,63 | 13,5 | 10,8 |
| M14 | 2 | 12,701 | 11,546 | 1,083 | 115,437 | 19,64 | 15,5 | 12,8 |
| M16 | 2 | 14,701 | 13,546 | 1,083 | 156,666 | 22,49 | 17,5 | 14,8 |
| M20 | 2,5 | 18,376 | 16,933 | 1,353 | 244,794 | 28,19 | 22 | 18 |
| M24 | 3 | 22,051 | 20,319 | 1,624 | 352,490 | 33,61 | 26 | 21,5 |
| M30 | 3,5 | 27,727 | 25,706 | 1,894 | 560,595 | 42,75 | 33 | 25,6 |
| M36 | 4 | 33,402 | 31,093 | 2,165 | 816,737 | 51,11 | 39 | 31 |
| M42 | 4,5 | 39,077 | 36,479 | 2,436 | 1120,902 | 59,95 | 45 | 34 |
| M48 | 5 | 44,752 | 41,866 | 2,706 | 1473,147 | 69,45 | 52 | 38 |

**İnce diş** (dw, dh ve m aynı d'nin kaba dişlisinden):

| Ölçü | d2 | d3 | H1 | As |
|---|---|---|---|---|
| M8x1 | 7,350 | 6,773 | 0,541 | 39,164 |
| M10x1.25 | 9,188 | 8,466 | 0,677 | 61,195 |
| M12x1.25 | 11,188 | 10,466 | 0,677 | 92,067 |
| M16x1.5 | 15,026 | 14,160 | 0,812 | 167,255 |
| M20x1.5 | 19,026 | 18,160 | 0,812 | 271,512 |
| M24x2 | 22,701 | 21,546 | 1,083 | 384,413 |
| M30x2 | 28,701 | 27,546 | 1,083 | 621,196 |
| M36x3 | 34,051 | 32,319 | 1,624 | 864,915 |
| M42x3 | 40,051 | 38,319 | 1,624 | 1205,951 |
| M48x3 | 46,051 | 44,319 | 1,624 | 1603,535 |

**Akma sınırı** σAk [MPa]:

| Kalite | 3.6 | 4.6 | 4.8 | 5.6 | 5.8 | 6.6 | 6.8 | 6.9 | 8.8 | 10.9 | 12.9 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| σAk | 180 | 240 | 320 | 300 | 400 | 360 | 480 | 540 | 640 | 900 | 1080 |

**Altı köşe baş** [mm] (ISO 4014): yüksekliği k ve anahtar ağzı s, yalnız kesit çiziminde:

| Ölçü | M3 | M4 | M5 | M6 | M8 | M10 | M12 | M14 | M16 | M20 | M24 | M30 | M36 | M42 | M48 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| k | 2 | 2,8 | 3,5 | 4 | 5,3 | 6,4 | 7,5 | 8,8 | 10 | 12,5 | 15 | 18,7 | 22,5 | 26 | 30 |
| s | 5,5 | 7 | 8 | 10 | 13 | 16 | 18 | 21 | 24 | 30 | 36 | 46 | 55 | 65 | 75 |

**Yorulma dayanımı** σA [MPa]; öbür kalite ve ölçülerde tablo yoktur:

| Kalite | M4–M8 | M10–M16 | M20–M30 |
|---|---|---|---|
| 12.9 ve 10.9 | 70 | 60 | 50 |
| 8.8 ve 6.9 | 60 | 50 | 40 |

**En küçük vidalama derinliği**, d'nin katı (önce d/P < 9, sonra d/P ≥ 9):

| Malzeme | 8.8 ve altı | 10.9 | 12.9 |
|---|---|---|---|
| Çelik 360 | 1 ; 1,25 | 1,25 ; 1,4 | 1,4 ; yok |
| Çelik 500 | 0,9 ; 1 | 1 ; 1,2 | 1,2 ; yok |
| Çelik 800 | 0,8 ; 0,8 | 0,9 ; 0,9 | 1 ; yok |
| GG25 | 1 ; 1,25 | 1,25 ; 1,4 | 1,4 ; yok |

**Oturma** [µm]: dişte, baş ya da somun altında, ara yüzeyde (VDI 2230):

| Rz | yalnız eksenel yük | enine kuvvet de varsa |
|---|---|---|
| Rz < 10 | 3; 2,5; 1,5 | 3; 3; 2 |
| 10 ≤ Rz < 40 | 3; 3; 2 | 3; 4,5; 2,5 |
| 40 ≤ Rz ≤ 160 | 3; 4; 3 | 3; 6,5; 3,5 |

**Standart cıvata boyları** [mm]: 6; 8; 10; 12; 16; 20; 25; 30; 35; 40; 45; 50; 55; 60; 65; 70; 80; 90; 100; 110; 120; 130; 140; 150; 160; 180; 200; 220; 240; 260; 280; 300; 320; 340; 360; 380; 400; 420; 440; 460; 480; 500

## Ders formülleriyle karşılaştırırken

- **Sıkma momenti.** Kaynaklar tan(β + ρ') yerine tan β + tan ρ' alır; μ = 0,15 ve M10'da sıkma
  momenti bu yüzden yaklaşık %0,5 farklıdır.
- **Gerilme kesiti.** Kaynakların bazılarında As ve d3 tablodan yuvarlanmış okunur; burada
  çaplar üç ondalığa yuvarlanır, As yuvarlanmaz.
- **Cıvatanın rijitliği.** Sorularda şaftın çapı ve boyu verilir; aynı değerler `segments_mm` ile
  yazılınca aynı Cz bulunur; dişli kısmın çapı `d3` yazılır. Verilmezse program cıvatanın boyunu
  ve dişli kısmını kendi belirler.
- **Emniyet.** SA montajdaki değil, işletmedeki eşdeğer gerilmeyle bulunur; burulma sıkmadan
  sonra da hesapta kalır.

## Varsayımlar

- Cıvata ve parçalar akma sınırına kadar doğrusal davranır.
- Grupta moment, ağırlık merkezinden doğrusal dağılır; birleşme yüzeyi açılmaz ve rijittir.
- Enine kuvvet yalnız parçalar arasındaki sürtünmeyle taşınır, cıvata gövdesi kesmeye çalışmaz.
- Burulma gerilmesi sıkmadan sonra azalmaz (güvenli yan).
- Başın ve somunun esnekliği ile rondelalar hesaba katılmaz.
- Ön gerilme anlık yüklerden sonra da korunur.

## Kapsam dışı

Sıkma yöntemindeki dağılım, baş altındaki yüzey basıncı, cıvatada eğilme, sıcaklık farkı, uygun
(sıkı geçme) cıvata ve hareket vidası.

## Doğrulama

Testlerdeki beklenen değerler ayrı bir programla bulunmuştur. Bunlara ek olarak:

- **Yayımlanmış örnekler:** 14 kitap ve uygulama sorusu, 40 değer (%1).
- **Denge:** rastgele gruplarda cıvata kuvvetlerinin toplamı ve momentleri verilen kuvvetinkine
  eşittir; grup döndürülünce, aynalanınca ve kaydırılınca cıvata kuvvetleri değişmez.
- **Yay modeli:** parçaların n'lik kısmı cıvatayla paralel, kalanı cıvataya seri bağlı yay olarak
  çözülünce cıvataya giden pay yine Φe = n·Φ çıkar.
- **Ön gerilme:** `auto` ile bulunan ön gerilme binde bir azaltılınca en az bir ölçüt bozulur.
- **Seçim:** seçilen ölçünün bir küçüğü aynı kalitede yetmez.
- **Rapor satırları:** rapordaki sayısal satırlar, yazılan sayılardan yeniden hesaplanır; rastgele
  tasarımlar da denenir.

## Kaynaklar

- DIN 13: metrik diş
- ISO 4014, ISO 4032 ve ISO 273: cıvata başı, somun ve delik
- ISO 898-1: cıvata kaliteleri
- VDI 2230: eşdeğer silindir, oturma, yorulma dayanımı ve vidalama derinliği
- M. Gediktaş ve ark., *Makina Elemanları Problemleri*: sayısal karşılaştırma örnekleri
- İTÜ Makina Elemanları I uygulamaları: sayısal karşılaştırma örnekleri
