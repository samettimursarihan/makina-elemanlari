"""Kayış formu ile tasarım dosyası arasındaki dönüşüm: gidiş-dönüş, yazılan alanlar, gizlenen alanlar, hata iletileri."""
import copy
import dataclasses

import pytest
import yaml

from belt_sizing import form_data as kfd
from belt_sizing.design import design_belt
from belt_sizing.form_data import dump_yaml, form_from_data, form_to_data
from belt_sizing.input_loader import parse_belt_input
from belt_sizing.models import PulleyInput, VInput
from gear_sizing import form_data as gfd
from shaft_sizing import form_data as fd
from shaft_sizing.form_data import number_text
from shaft_sizing.input_loader import InputError
from tests.kayis_ornekleri import BODY_CASES, CASES, ERRORS, EXAMPLE_NAMES, EXAMPLES, belt, case, changed, example

ALL = (*EXAMPLE_NAMES, *CASES, *BODY_CASES)
HEADER = "# Kayış-kasnak girdisi – arayüzden kaydedildi\n"
CHOICES = ("driver", "machine", "material")


def parsed(data):
    """Ayrıştırılmış girdi; dosyada hangi alanların yazıldığı dışında."""
    inp = parse_belt_input(data)
    return dataclasses.replace(inp, given=frozenset(), pulleys=dataclasses.replace(inp.pulleys, given=frozenset()))


def as_text(form):
    """Alanlardaki gibi: sayılar virgüllü metin, boşlar boş metin."""
    return {k: number_text(v) if isinstance(v, float) or v is None and k not in CHOICES else v for k, v in form.items()}


def saved(name="v", **fields):
    """Alanları değiştirilmiş formun dosyaya yazılan belt_drive bloğu."""
    return form_to_data(form_from_data(case(name)) | fields)["belt_drive"]


# ------------------------------------------------------------------ gidiş-dönüş

@pytest.mark.parametrize("name", ALL)
def test_round_trip(name):
    data = case(name)
    before, expected = copy.deepcopy(data), parsed(data)
    form = form_from_data(data)
    assert data == before
    for given in (form, as_text(form)):
        out = form_to_data(given)
        assert parsed(out) == expected
        text = dump_yaml(out).decode("utf-8")
        assert text.startswith(HEADER) and "auto" not in text.replace("[auto", "").replace("auto]", "")
        assert parsed(yaml.safe_load(text)) == expected
        assert form_from_data(out) == form
    assert out.get("report") == data.get("report")


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_example_is_written_back_as_it_is(name):
    """Örneklerde fazladan alan yazılmaz."""
    assert form_to_data(form_from_data(example(name))) == example(name)


@pytest.mark.parametrize("name, fields", [
    ("v", {"profile": "auto", "small_diameter_mm": "auto", "belts": "auto", "center_distance_mm": "auto"}),
    ("duz", {"width_mm": "auto", "crossed": False}),
    ("disli_kayis", {"pitch": "AUTO", "teeth": "auto", "width_mm": "auto", "center_distance_mm": "auto"}),
    ("v", {"pulleys": {"web_mm": "auto", "hub_diameter_mm": ["auto", "auto"], "bore_mm": 0, "keyway": False}})])
def test_auto_and_a_missing_field_are_the_same(name, fields):
    data = changed(example(name), **fields)
    assert form_from_data(data) == form_from_data(example(name)) and form_to_data(form_from_data(data)) == example(name)


def test_names_are_found_without_turkish_letters():
    data = changed(example("duz"), type="FLAT", material="kosele hg", service={"driver": "Agir kalkis", "machine": "cok agir",
                                                                             "hours_per_day": 8})
    form = form_from_data(data)
    assert [form[f] for f in ("kind", "material", "driver", "machine")] == ["Düz kayış", "Kösele HG", "ağır kalkış", "çok ağır"]
    assert parsed(form_to_data(form)) == parsed(data)


def test_lists_have_every_choice():
    assert kfd.PROFILE_CHOICES == ("Program seçsin", "SPZ", "SPA", "SPB", "SPC")
    assert kfd.PITCH_CHOICES == ("Program seçsin", "XL", "L", "H", "XH", "XXH")
    assert tuple(kfd.KINDS) == ("Dar V kayışı", "Düz kayış", "Dişli kayış")
    assert kfd.BODY_CHOICES == ("Otomatik", "Dolu", "Perdeli")


# ------------------------------------------------------------------ ne yazılır

SHARED = {"load": "Küçük kasnaktaki tork", "torque_nm": "80", "speed_rpm": "900", "factor": "Elle", "service_factor": "1,2",
          "small_diameter_mm": "140", "ratio": "2", "center_distance_mm": "600", "small_bore_mm": "20", "large_keyway": True,
          "large_bore_mm": "30"}
# Her türün kendi alanlarından dolu olanlar: ötekilerin dosyasında görünmemelidir
OWN = {"profile": "SPA", "belts": "3", "max_belts": "4", "thickness_mm": "5", "flat_width_mm": "100", "material": "Pamuk",
       "friction": "0,3", "crossed": True, "pitch": "H", "z1": "20", "z2": "40", "timing_width_mm": "38,1"}


def test_changing_the_kind_keeps_the_common_fields():
    form = form_from_data(example("v")) | SHARED | OWN
    common = {"torque_nm": 80, "speed_rpm": 900, "service_factor": 1.2, "center_distance_mm": 600,
              "pulleys": {"bore_mm": [20, 30], "keyway": [False, True]}}
    v, flat, timing = (form_to_data(form | {"kind": kind})["belt_drive"] for kind in kfd.KINDS)
    assert v == {"type": "v", "profile": "SPA", "small_diameter_mm": 140, "ratio": 2, "belts": 3} | common
    assert flat == {"type": "flat", "small_diameter_mm": 140, "ratio": 2, "material": "Pamuk", "friction": 0.3, "thickness_mm": 5,
                    "width_mm": 100, "crossed": True} | common
    assert timing == {"type": "timing", "pitch": "H", "ratio": 2, "width_mm": 38.1} | common
    for data in (v, flat, timing):
        parse_belt_input({"belt_drive": data})


def test_width_of_the_two_kinds_are_separate():
    form = form_from_data(changed(example("disli_kayis"), pitch="H", width_mm=50.8))
    assert (form["timing_width_mm"], form["flat_width_mm"]) == (50.8, None)
    form = form_from_data(changed(example("duz"), width_mm=180))
    assert (form["timing_width_mm"], form["flat_width_mm"]) == (None, 180)
    # Birinin genişliği yazılı, ötekininki boşken tür değişirse genişliği yine program seçer
    own = {"small_diameter_mm": 140, "material": "Pamuk", "thickness_mm": 5}
    assert "width_mm" not in form_to_data(form | {"kind": "Dişli kayış", "pitch": "H"})["belt_drive"]
    timing = form_from_data(changed(example("disli_kayis"), pitch="H", width_mm=50.8))
    assert "width_mm" not in form_to_data(timing | own | {"kind": "Düz kayış"})["belt_drive"]


def test_program_chooses_the_blank_fields():
    blank = {"profile": "Program seçsin", "small_diameter_mm": "", "belts": " ", "max_belts": None, "center_distance_mm": "",
             "belt_length_mm": ""}
    assert saved("v_secili", size="Oran d2/d1", ratio="2,5", **blank).keys() == {"type", "power_kw", "speed_rpm", "ratio", "service"}
    assert parse_belt_input({"belt_drive": saved("v", **blank)}).max_belts == VInput.max_belts == int(kfd.MAX_BELTS_HINT)
    assert saved("disli_kayis", timing_width_mm="", belt_teeth="") == example("disli_kayis")["belt_drive"]
    assert "width_mm" not in saved("duz", flat_width_mm="") and "friction" not in saved("duz", friction="")


def test_ratio_or_large_diameter():
    fields = {"small_diameter_mm": "112", "ratio": "2,5", "large_diameter_mm": "300"}
    ratio, large = saved(**fields), saved(size="Çap d2", **fields)
    assert ratio["ratio"] == 2.5 and "large_diameter_mm" not in ratio
    assert large["large_diameter_mm"] == 300 and "ratio" not in large


def test_limit_of_the_belts_is_written_only_without_a_number():
    assert saved(max_belts="4")["max_belts"] == 4
    assert "max_belts" not in saved(belts="3", max_belts="4") and saved(belts="3", max_belts="4")["belts"] == 3


def test_teeth_or_ratio():
    fields = {"z1": "18", "z2": "36", "pitch": "H"}
    assert "teeth" not in saved("disli_kayis", **fields) and saved("disli_kayis", **fields)["ratio"] == 2
    own = saved("disli_kayis", teeth="z1 ve z2", belt_teeth="60", **fields)
    assert (own["teeth"], own["belt_teeth"]) == ([18, 36], 60) and "ratio" not in own


MANUAL = {"material": "Elle gir", "material_allowable_stress_mpa": "6", "material_bending_modulus_mpa": "40",
          "material_density_kg_m3": "1150", "friction": "0,4"}


def test_manual_material():
    wanted = {"allowable_stress_mpa": 6, "bending_modulus_mpa": 40, "density_kg_m3": 1150}
    assert saved("duz", **MANUAL)["material"] == wanted and saved("duz", **MANUAL)["friction"] == 0.4
    options = {"material_modulus_mpa": "600", "material_max_speed_ms": "30", "material_max_bend_frequency_hz": "20"}
    data = saved("duz", **MANUAL, **options)
    assert data["material"] == wanted | {"modulus_mpa": 600, "max_speed_ms": 30, "max_bend_frequency_hz": 20}
    m = parse_belt_input({"belt_drive": data}).material
    assert (m.allowable_stress, m.bending_modulus, m.density, m.modulus, m.max_speed, m.max_frequency) == (6, 40, 1150, 600, 30, 20)
    # Tablodaki malzeme seçilince elle girilenler yazılmaz
    assert saved("duz", **MANUAL | {"material": "Pamuk", "friction": ""})["material"] == "Pamuk"


# ------------------------------------------------------------------ kasnak gövdesi

@pytest.mark.parametrize("fields, wanted", [
    ({}, None),
    ({"small_bore_mm": "0", "large_bore_mm": ""}, None),
    ({"small_bore_mm": "28", "large_bore_mm": "28"}, {"bore_mm": 28}),
    ({"small_bore_mm": "28"}, {"bore_mm": [28, 0]}), ({"large_bore_mm": "28"}, {"bore_mm": [0, 28]}),
    ({"small_bore_mm": "28", "large_bore_mm": "32", "small_keyway": True, "large_keyway": True},
     {"bore_mm": [28, 32], "keyway": True}),
    ({"small_bore_mm": "", "large_bore_mm": "32", "small_keyway": True, "large_keyway": True},
     {"bore_mm": [0, 32], "keyway": [False, True]}),
    ({"small_body": "Dolu", "large_body": "Dolu"}, {"web_mm": 0}), ({"small_body": "Dolu"}, {"web_mm": [0, "auto"]}),
    ({"large_body": "Perdeli", "large_web_mm": "14", "large_hub_diameter_mm": "90"},
     {"web_mm": ["auto", 14], "hub_diameter_mm": ["auto", 90]}),
    ({"small_body": "Dolu", "small_hub_diameter_mm": "60", "small_web_mm": "9"}, {"web_mm": [0, "auto"]}),
    ({"small_web_mm": "9"}, None),
    ({"small_hub_diameter_mm": "60", "large_hub_diameter_mm": "60"}, {"hub_diameter_mm": 60}),
    ({"small_density_kg_m3": "7850"}, {"density_kg_m3": [7850, 7200]}),
    ({"large_density_kg_m3": "7850"}, {"density_kg_m3": [7200, 7850]}),
    ({"small_density_kg_m3": "2700", "large_density_kg_m3": "2700"}, {"density_kg_m3": 2700}),
])
def test_pulley_bodies(fields, wanted):
    data = saved(**fields)
    assert data.get("pulleys") == wanted
    parse_belt_input({"belt_drive": data})


def test_hub_diameter_of_a_solid_pulley_changes_nothing():
    """Dosyada tek değerle iki kasnağa verilen göbek çapı, dolu gövdeli kasnakta kullanılmaz; formda gizlidir."""
    data = changed(example("govdeli"), pulleys={"bore_mm": [42, 50], "web_mm": [0, 20], "hub_diameter_mm": 110})
    out = form_to_data(form_from_data(data))
    assert out["belt_drive"]["pulleys"]["hub_diameter_mm"] == ["auto", 110]
    first, second = (design_belt(parse_belt_input(d)).result for d in (data, out))
    assert first.bodies == second.bodies and first.status == second.status


def test_keyway_needs_a_bore():
    for bore in ("", "0", None, "8o"):
        assert not kfd.has_bore({"large_bore_mm": bore}, 1)
    assert kfd.has_bore({"large_bore_mm": "20"}, 1)


def test_hints_are_what_the_program_does():
    form = form_from_data(example("v"))
    assert [kfd.hub_hint(form | {"small_bore_mm": bore}, 0) for bore in ("", "28")] == ["yok", "deliğin iki katı"]
    assert (kfd.CHOSEN_HINT, kfd.NONE_HINT, kfd.TABLE_HINT, kfd.NOT_GIVEN) == ("program seçer", "yok", "tablodaki değer", "girilmedi")
    assert (kfd.MAX_BELTS_HINT, kfd.NO_BORE_HINT) == ("5", "deliksiz") and PulleyInput().density == (kfd.DEFAULT_DENSITY,) * 2 == (7200, 7200)


# ------------------------------------------------------------------ hata iletileri

V_LENGTH = "Eldeki kayışın boyu L için kesit ve küçük kasnağın çapı d1 de girilmelidir; bunları program seçemez."
TEETH = "Eldeki kayışın diş sayısı zb için hatve ve diş sayıları da girilmelidir; bunları program seçemez."
MESSAGES = [
    ("v", {"size": "Çap d2", "large_diameter_mm": "300"},
     "Büyük kasnağın çapı d2 girilmişse küçük kasnağın çapı d1 de girilmelidir. d1'i girin ya da “Oran d2/d1”i seçin."),
    ("V2", {"center_distance_mm": "400"},
     "Eldeki kayışın boyu L ile eksen aralığı a birlikte girilemez: a, kayışın boyundan bulunur. Birini boş bırakın."),
    ("T7", {"center_distance_mm": "140"},
     "Eldeki kayışın diş sayısı zb ile eksen aralığı a birlikte girilemez: a, kayışın boyundan bulunur. Birini boş bırakın."),
    ("v", {"belt_length_mm": "1400"}, V_LENGTH), ("v", {"belt_length_mm": "1400", "profile": "SPZ"}, V_LENGTH),
    ("v", {"belt_length_mm": "1400", "small_diameter_mm": "112"}, V_LENGTH),
    ("disli_kayis", {"belt_teeth": "60"}, TEETH), ("disli_kayis", {"belt_teeth": "60", "pitch": "H"}, TEETH),
    ("disli_kayis", {"belt_teeth": "60", "teeth": "z1 ve z2", "z1": "18", "z2": "36"}, TEETH),
    ("disli_kayis", {"timing_width_mm": "50,8"},
     "Genişlik b girilmişse hatve de seçilmelidir. Hatveyi seçin ya da genişliği boş bırakın."),
    ("disli_kayis", {"teeth": "z1 ve z2", "z1": "36", "z2": "18"},
     "Küçük kasnak önce yazılır, z1 ≤ z2 olmalı (girilen: z1 = 36, z2 = 18). İki değerin yerini değiştirin; devir ve yük de "
     "küçük kasnağındır."),
    ("govdeli", {"large_bore_mm": "60"},
     "Büyük kasnağın 60 mm çaplı deliğine feder yuvası açılamaz: DIN 6885 tablosu 12 < d ≤ 50 mm içindir. Çapı değiştirin ya "
     "da feder yuvasını kapatın."),
    ("govdeli", {"small_bore_mm": "10"},
     "Küçük kasnağın 10 mm çaplı deliğine feder yuvası açılamaz: DIN 6885 tablosu 12 < d ≤ 50 mm içindir. Çapı değiştirin ya "
     "da feder yuvasını kapatın."),
    ("govdeli", {"small_body": "Perdeli"}, "Küçük kasnak, perde kalınlığı S boş. Bir değer girin."),
    ("govdeli", {"large_body": "Perdeli", "large_web_mm": "0"},
     "Büyük kasnak, perde kalınlığı S sıfırdan büyük olmalı. Dolu gövde için “Dolu”yu seçin."),
    ("v", {"small_body": "Perdeli", "small_web_mm": "10"},
     "Küçük kasnağın perdesi için göbek çapı gerekir: deliği ya da göbek çapı Dh'yi girin ya da gövdeyi “Otomatik” yapın."),
    ("v", {"driver": None}, "Tahrik seçilmedi. Listeden seçin."), ("v", {"machine": None}, "İş makinesi seçilmedi. Listeden seçin."),
    ("duz", {"material": None}, "Kayışın malzemesi seçilmedi. Listeden seçin."),
    ("duz", MANUAL | {"friction": ""}, "Sürtünme katsayısı μ boş. Bir değer girin."),
    ("duz", MANUAL | {"material_density_kg_m3": ""}, "Yoğunluk boş. Bir değer girin."),
    ("duz", MANUAL | {"material_allowable_stress_mpa": ""}, "Emniyetli gerilme σem boş. Bir değer girin."),
    ("duz", MANUAL | {"material_bending_modulus_mpa": ""}, "Eğilmedeki elastiklik modülü Eb boş. Bir değer girin."),
    ("v", {"power_kw": ""}, "Güç boş. Bir değer girin."),
    ("v", {"load": "Küçük kasnaktaki tork"}, "Küçük kasnaktaki tork boş. Bir değer girin."),
    ("v", {"speed_rpm": None}, "Küçük kasnağın devri n1 boş. Bir değer girin."),
    ("v", {"hours_per_day": ""}, "Günde çalışma süresi boş. Bir değer girin."),
    ("v", {"factor": "Elle"}, "İşletme faktörü C boş. Bir değer girin."), ("v", {"ratio": ""}, "Oran d2/d1 boş. Bir değer girin."),
    ("v", {"size": "Çap d2"}, "Büyük kasnağın çapı d2 boş. Bir değer girin."),
    ("duz", {"small_diameter_mm": ""}, "Küçük kasnağın çapı d1 boş. Bir değer girin."),
    ("duz", {"thickness_mm": ""}, "Kayışın kalınlığı s boş. Bir değer girin."),
    ("disli_kayis", {"ratio": ""}, "Oran z2/z1 boş. Bir değer girin."),
    ("disli_kayis", {"teeth": "z1 ve z2", "z1": "18"}, "Diş sayısı z2 boş. Bir değer girin."),
    ("v", {"power_kw": "8o"}, "Güç: “8o” bir sayı değil. Birim ya da boşluk eklemeden yalnız sayı yazın (ör. 7,5)."),
    ("v", {"large_bore_mm": "8o"}, "Büyük kasnak, göbek deliği: “8o” bir sayı değil. Birim ya da boşluk eklemeden yalnız sayı "
                                   "yazın (ör. 7,5)."),
]


@pytest.mark.parametrize("name, fields, message", MESSAGES, ids=[f"{k}-{m[:30]}" for k, (_, _, m) in enumerate(MESSAGES)])
def test_messages_use_the_names_in_the_form(name, fields, message):
    with pytest.raises(InputError) as info:
        saved(name, **fields)
    assert str(info.value) == message
    for word in ("true", "false", "auto", "[", "belt_drive", "_mm", "YAML"):
        assert word not in str(info.value)


def test_messages_of_the_calculation():
    """Hesabın durduğu iletilerde de dosya yazımı görünmez."""
    texts = []
    for _, fields, _ in ERRORS:
        with pytest.raises(ValueError) as info:
            design_belt(parse_belt_input(belt(fields + ", service_factor: 1")))
        texts.append(str(info.value))
    shown = [kfd.form_words(text) for text in texts]
    assert sum(a != b for a, b in zip(texts, shown)) >= 3
    assert not any("belt_drive" in text or "auto" in text for text in shown)
    assert any(text.endswith("Eksen aralığını büyütün ya da boş bırakın.") for text in shown)
    assert any(text.endswith("ya da “Çap d2”yi seçip çapı kendiniz girin.") for text in shown)


# ------------------------------------------------------------------ dosya → form

@pytest.mark.parametrize("name, fields", [
    ("v", {"power_kw": 0}), ("v", {"power_kw": None}), ("v", {"small_diameter_mm": 5}), ("v", {"ratio": 90}), ("v", {"service": None}),
    ("disli_kayis", {"ratio": ..., "teeth": [40, 20]}), ("disli_kayis", {"ratio": ...}), ("duz", {"material": None}),
    ("v", {"pulleys": {"bore_mm": -4}}), ("v", {"belt_length_mm": 1400}), ("duz", {"thickness_mm": ...})])
def test_unsuitable_values_reach_the_form(name, fields):
    """Hesap kabul etmese de okunabilen değerler gelir; kullanıcı formda düzeltir."""
    data = changed(example(name), **fields)
    with pytest.raises(InputError):
        parse_belt_input(data)
    form = form_from_data(data)
    assert form["speed_rpm"] == data["belt_drive"]["speed_rpm"]
    if "teeth" in fields:
        assert (form["teeth"], form["z1"], form["z2"]) == ("z1 ve z2", 40, 20)


@pytest.mark.parametrize("name, fields", [
    ("v", {"torque_nm": 5}), ("v", {"yeni": 1}), ("v", {"type": ...}), ("v", {"type": "kırmızı"}), ("v", {"thickness_mm": 5}),
    ("v", {"profile": "SPX"}), ("v", {"large_diameter_mm": 300}), ("v", {"service_factor": 1.2}), ("v", {"power_kw": "beş"}),
    ("v", {"belts": 3, "max_belts": 4}), ("v", {"center_distance_mm": "uzak"}), ("v", {"service": {"driver": "yok"}}),
    ("duz", {"material": "Yok"}), ("duz", {"crossed": "evet"}), ("duz", {"material": {"allowable_stress_mpa": 1, "x": 2}}),
    ("disli_kayis", {"teeth": [1, 2, 3], "ratio": ...}), ("disli_kayis", {"teeth": 18, "ratio": ...}),
    ("disli_kayis", {"teeth": [18, 36]}), ("disli_kayis", {"pitch": "M8"}), ("v", {"pulleys": {"keyway": 1}}),
    ("v", {"pulleys": {"web_mm": [1, 2, 3]}}), ("v", {"pulleys": {"yok": 1}}), ("v", {"pulleys": [1]})])
def test_file_that_does_not_fit_the_form(name, fields):
    """Ayrıştırıcının iletisi gösterilir."""
    data = changed(example(name), **fields)
    with pytest.raises(InputError) as expected:
        parse_belt_input(data)
    with pytest.raises(InputError) as got:
        form_from_data(data)
    assert str(got.value) == str(expected.value)


@pytest.mark.parametrize("data", [None, 5, [], {}, {"belt_drive": []}, {"belt_drive": None}, {"power_kw": 5}])
def test_not_a_belt_design(data):
    with pytest.raises(InputError):
        form_from_data(data)


SHAFT = "Bu bir mil tasarımı; Mil sayfasında açın."
GEAR = "Bu bir dişli tasarımı; Dişli çifti sayfasında açın."
BELT = "Bu bir kayış-kasnak tasarımı; Kayış-kasnak sayfasında açın."


@pytest.mark.parametrize("read, path, message", [
    (kfd, "tasarim_cad", SHAFT), (kfd, "ara_mil", SHAFT), (gfd, "tasarim_cad", SHAFT), (kfd, "disli/duz", GEAR),
    (fd, "disli/duz", GEAR), (fd, "kayis/duz", BELT), (gfd, "kayis/duz", BELT)])
def test_design_of_another_page(read, path, message):
    data = yaml.safe_load((EXAMPLES.parent / f"{path}.yaml").read_text(encoding="utf-8"))
    with pytest.raises(InputError) as info:
        read.form_from_data(data)
    assert str(info.value) == message
