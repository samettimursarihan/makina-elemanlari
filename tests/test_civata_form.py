"""Cıvata formu ile tasarım dosyası arasındaki dönüşüm: gidiş-dönüş, yazılan ve gizlenen alanlar, tablolar, iletiler."""
import copy
import dataclasses

import pytest
import yaml

from belt_sizing import form_data as kfd
from bolt_sizing import design_joint, parse_bolt_input
from bolt_sizing import form_data as bfd
from bolt_sizing.form_data import dump_yaml, form_from_data, form_to_data, form_words
from bolt_sizing.models import JointInput
from bolt_sizing.report import advice_lines, assumption_lines, calculation_sections, check_lines
from gear_sizing import form_data as gfd
from shaft_sizing import form_data as fd
from shaft_sizing.form_data import number_text
from shaft_sizing.input_loader import InputError
from tests.civata_ornekleri import CASES, EXAMPLE_NAMES, EXAMPLES, EXTRA, NAMES, joint_design
from tests.test_civata_girdi import ERRORS, GRIP, GROUP, RANGES, _joint

HEADER = "# Cıvata bağlantısı girdisi – arayüzden kaydedildi\n"
FILE_WORDS = ("bolted_joint", "_mm", "_n'", "auto", "{force", "YAML", "true", "false", "[[", "liste", "settling")


def data_of(name):
    if name in EXAMPLE_NAMES:
        return yaml.safe_load((EXAMPLES / f"{name}.yaml").read_text(encoding="utf-8"))
    return {"bolted_joint": yaml.safe_load("{" + (EXTRA[name] if name in EXTRA else CASES[name][0]) + "}")}


def parsed(data):
    """Ayrıştırılmış girdi; dosyada hangi alanların yazıldığı dışında."""
    return dataclasses.replace(parse_bolt_input(data), given=frozenset())


def as_text(form):
    """Alanlardaki gibi: sayılar virgüllü metin, boşlar boş metin; tablolarda da."""
    def text(value):
        return number_text(value) if value is None or isinstance(value, float) else value
    return {k: [{c: text(v) for c, v in row.items()} for row in value] if isinstance(value, list) else text(value)
            for k, value in form.items()}


def saved(name="kapak", **fields):
    """Alanları değiştirilmiş formun dosyaya yazılan bolted_joint bloğu."""
    return form_to_data(form_from_data(data_of(name)) | fields)["bolted_joint"]


def message(name="kapak", **fields):
    """Alanları değiştirilmiş formla hesabın verdiği hata, formun sözleriyle."""
    form = form_from_data(data_of(name)) | fields
    with pytest.raises(ValueError) as info:
        design_joint(parse_bolt_input(form_to_data(form)))
    return form_words(str(info.value), form)


# ------------------------------------------------------------------ gidiş-dönüş

@pytest.mark.parametrize("name", NAMES)
def test_round_trip(name):
    data = data_of(name)
    before, expected = copy.deepcopy(data), parsed(data)
    form = form_from_data(data)
    assert data == before
    for given in (form, as_text(form)):
        out = form_to_data(given)
        assert parsed(out) == expected
        text = dump_yaml(out).decode("utf-8")
        assert text.startswith(HEADER) and "auto" not in text
        assert parsed(yaml.safe_load(text)) == expected and form_from_data(yaml.safe_load(text)) == form
    assert design_joint(parse_bolt_input(out)).status == joint_design(name).status


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_example_is_written_back_as_it_is(name):
    """Fazladan alan yazılmaz; auto yazmakla yazmamak aynıdır."""
    data = data_of(name)
    data["bolted_joint"] = {k: v for k, v in data["bolted_joint"].items() if v != "auto"}
    assert form_to_data(form_from_data(data_of(name))) == data


def test_every_field_goes_and_comes_back():
    report = {"project": "Kapak", "author": "Ad"}
    first = {"size": "m12X1.25", "grade": "10.9", "count": 6, "pressure": {"pressure_bar": 20, "diameter_mm": 100}, "shear_n": 50,
             "load_ratio": -0.5, "load_plane_factor": 0.5, "min_clamp_n": 100, "joint": {"friction": 0.2, "surfaces": 2},
             "grip": {"layers": [10, [12.5, 70000]], "gasket": {"thickness_mm": 2, "modulus_mpa": 1500, "area_mm2": 300},
                      "outer_diameter_mm": 40, "hole_mm": 13, "bearing_diameter_mm": 18},
             "bolt": {"length_mm": 45, "modulus_mpa": 200000}, "tapped": {"depth_mm": 20, "material": "celik 500"},
             "friction": [0.1, 0.12], "bearing_friction_diameter_mm": 16, "preload": {"torque_nm": 75}, "settling": {"roughness_um": 25},
             "safety": {"yield": 1.2, "fatigue": 2, "slip": 1.8}, "fatigue_limit_mpa": 45, "thread_pressure_mpa": 200}
    second = first | {"grip": {"layers": [30], "stiffness_n_mm": 1e6}, "settling": {"um": 0}, "preload": {"load_multiple": 3},
                      "bolt": {"segments_mm": [[9, 12], [" D3 ", 18]]}}
    second.pop("pressure")
    third = {"group": GROUP, "stiffness_ratio": 3, "grade": 12.9, "preload": {"yield_ratio": 0.7}, "tapped": {"depth_mm": 12}}
    for joint in (first, second | {"axial_n": 900}, third):
        data = {"bolted_joint": joint, "report": report}
        out = form_to_data(form_from_data(data))
        assert parsed(out) == parsed(data) and out["report"] == report
        assert parse_bolt_input(out).given == parse_bolt_input(data).given


def test_auto_and_a_missing_field_are_the_same():
    bare = {"grip": GRIP, "axial_n": 900}
    data = {"bolted_joint": bare | {"size": "AUTO", "grade": "auto", "preload": "auto"}}
    assert form_from_data(data) == form_from_data({"bolted_joint": bare}) and form_to_data(form_from_data(data)) == {"bolted_joint": bare}


def test_lists_have_every_choice():
    assert bfd.SIZE_CHOICES[:4] == ("Program seçsin", "M3", "M4", "M5") and "M12×1,25" in bfd.SIZE_CHOICES and len(bfd.SIZE_CHOICES) == 26
    assert bfd.GRADE_CHOICES == ("Program seçsin", "3.6", "4.6", "4.8", "5.6", "5.8", "6.6", "6.8", "6.9", "8.8", "10.9", "12.9")
    assert bfd.LOADING_CHOICES == ("Eş yüklü cıvatalar", "Cıvata grubu") and bfd.AXIAL_CHOICES == ("Yok", "Kuvvet", "Basınç ve çap")
    assert bfd.NUT_CHOICES == ("Somun", "Gövdeye açılmış diş")
    assert bfd.BODY_MATERIALS == ("Denetlenmesin", "Çelik 360", "Çelik 500", "Çelik 800", "GG25")
    assert bfd.STIFFNESS_CHOICES == ("Sıkılan parçalardan", "CD/Cz elle", "Girilmedi")
    assert bfd.PARTS_CHOICES == ("Dış çap DA", "Alan AD", "Rijitlik CD") == tuple(bfd.PARTS_FIELDS)
    assert bfd.BODY_CHOICES == ("Program seçsin", "Boy l", "Şaft parçaları")
    assert bfd.PRELOAD_CHOICES == ("Program bulsun", "Kuvvet FM", "Sıkma momenti", "Akma oranı", "Yükün katı")
    assert bfd.SETTLING_CHOICES == ("Hesaba katma", "Pürüzlülük Rz", "Oturma δo")


@pytest.mark.parametrize("grade", bfd.GRADES)
def test_every_grade_and_size_is_read_back(grade):
    assert parse_bolt_input({"bolted_joint": saved(grade=grade)}).grade == grade
    for text, name in bfd.SIZES.items():
        assert saved("sac", size=text)["size"] == name and form_from_data({"bolted_joint": {"size": name}})["size"] == text


# ------------------------------------------------------------------ ne yazılır

def test_blank_fields_are_not_written():
    """Boş alanda soluk yazıyla görünen değer geçerlidir."""
    form = form_from_data({"bolted_joint": {"size": "M10", "grip": GRIP, "axial_n": 900, "shear_n": 5}})
    for blank in (None, "", "  "):
        fields = dict.fromkeys((*bfd.HINTS, "outer_diameter_mm"), blank) | {"shear_n": "5"}
        assert form_to_data(form | fields)["bolted_joint"] == {"size": "M10", "axial_n": 900, "shear_n": 5, "grip": GRIP}
    d = JointInput()
    shown = {"count": d.count, "load_plane_factor": d.load_plane_factor, "min_clamp_n": d.min_clamp, "joint_friction": d.joint_friction,
             "surfaces": d.surfaces, "thread_friction": d.thread_friction, "head_friction": d.head_friction,
             "safety_yield": d.yield_safety, "safety_fatigue": d.fatigue_safety, "safety_slip": d.slip_safety,
             "bolt_modulus_mpa": d.bolt.modulus}
    assert {field: bfd.HINTS[field] for field in shown} == {field: number_text(float(value)) for field, value in shown.items()}
    assert bfd.HINTS["load_ratio"] == "1 (durağan)" and bfd.HINTS["bearing_friction_diameter_mm"] == "1,4·d"
    assert (bfd.HINTS["outer_diameter_mm"], bfd.HINTS["hole_mm"], bfd.HINTS["shear_n"]) == ("geniş", "tablodan", "yok")


# Bütün alanları dolu form: seçimler gizleyince hiçbiri dosyaya yazılmamalıdır
FULL = {
    "count": "4", "axial": "Kuvvet", "axial_n": "9000", "pressure_bar": "10", "pressure_diameter_mm": "250", "shear_n": "500",
    "positions": [{"x_mm": "0", "y_mm": "0"}, {"x_mm": "60", "y_mm": "0"}], "force_x": "1", "force_y": "2", "force_z": "3",
    "point_x": "4", "point_y": "5", "point_z": "6", "load_ratio": "0", "min_clamp_n": "100", "load_plane_factor": "0,5",
    "joint_friction": "0,2", "surfaces": "2", "size": "M12", "grade": "8.8", "nut": "Gövdeye açılmış diş", "depth_mm": "18",
    "body_material": "GG25", "thread_friction": "0,12", "head_friction": "0,14", "bearing_friction_diameter_mm": "17",
    "fatigue_limit_mpa": "50", "thread_pressure_mpa": "300", "safety_yield": "1,2", "safety_fatigue": "1,6", "safety_slip": "1,7",
    "stiffness": "Sıkılan parçalardan", "stiffness_ratio": "4", "layers": [{"thickness_mm": "20", "modulus_mpa": "110000"}],
    "gasket": True, "gasket_thickness_mm": "2", "gasket_modulus_mpa": "1500", "gasket_area_mm2": "900", "parts": "Dış çap DA",
    "outer_diameter_mm": "50", "area_mm2": "400", "stiffness_n_mm": "1000000", "hole_mm": "13", "bearing_diameter_mm": "18",
    "body": "Boy l", "length_mm": "45", "segments": [{"diameter_mm": "9", "length_mm": "12"}], "bolt_modulus_mpa": "200000",
    "preload": "Program bulsun", "preload_n": "30000", "torque_nm": "80", "yield_ratio": "0,6", "load_multiple": "3",
    "settling": "Hesaba katma", "roughness_um": "16", "settling_um": "5"}


def full(**fields):
    return form_to_data(form_from_data(data_of("kapak")) | FULL | fields)["bolted_joint"]


def test_only_the_chosen_way_is_written():
    data = full()
    assert set(data) == {"size", "grade", "count", "axial_n", "shear_n", "load_ratio", "min_clamp_n", "load_plane_factor", "joint", "grip",
                         "bolt", "tapped", "friction", "bearing_friction_diameter_mm", "fatigue_limit_mpa", "thread_pressure_mpa", "safety"}
    assert data["friction"] == [0.12, 0.14] and data["tapped"] == {"depth_mm": 18, "material": "GG25"}
    assert data["grip"] == {"layers": [[20, 110000]], "gasket": {"thickness_mm": 2, "modulus_mpa": 1500, "area_mm2": 900},
                            "outer_diameter_mm": 50, "hole_mm": 13, "bearing_diameter_mm": 18}
    assert data["bolt"] == {"length_mm": 45, "modulus_mpa": 200000}
    parse_bolt_input({"bolted_joint": data})
    pressure = full(axial="Basınç ve çap")
    assert pressure["pressure"] == {"pressure_bar": 10, "diameter_mm": 250} and "axial_n" not in pressure
    assert not {"axial_n", "pressure"} & set(full(axial="Yok"))
    group = full(loading="Cıvata grubu")
    assert group["group"] == {"positions_mm": [[0, 0], [60, 0]], "force_n": [1, 2, 3], "point_mm": [4, 5, 6]}
    assert not {"count", "axial_n", "pressure", "shear_n"} & set(group) and "group" not in data
    assert "tapped" not in full(nut="Somun") and full(body_material="Denetlenmesin")["tapped"] == {"depth_mm": 18}
    assert full(parts="Alan AD")["grip"].keys() == {"layers", "gasket", "area_mm2", "hole_mm", "bearing_diameter_mm"}
    assert full(parts="Rijitlik CD")["grip"].keys() == {"layers", "stiffness_n_mm", "hole_mm", "bearing_diameter_mm"}      # conta da yok
    assert "gasket" not in full(gasket=False)["grip"]
    assert full(body="Şaft parçaları")["bolt"] == {"segments_mm": [[9, 12]], "modulus_mpa": 200000}
    assert full(body="Program seçsin")["bolt"] == {"modulus_mpa": 200000}
    for choice, wanted in (("Kuvvet FM", {"force_n": 30000}), ("Sıkma momenti", {"torque_nm": 80}), ("Akma oranı", {"yield_ratio": 0.6}),
                           ("Yükün katı", {"load_multiple": 3})):
        assert full(preload=choice)["preload"] == wanted and "preload" not in data
    assert full(settling="Pürüzlülük Rz")["settling"] == {"roughness_um": 16} and full(settling="Oturma δo")["settling"] == {"um": 5}


def test_program_chosen_size_hides_what_belongs_to_a_size():
    hidden = {"hole_mm", "bearing_diameter_mm", "bearing_friction_diameter_mm", "body", "length_mm", "segments"}
    for body in bfd.BODY_CHOICES:
        form = form_from_data(data_of("kapak")) | FULL | {"size": "Program seçsin", "body": body, "nut": "Somun"}
        data = form_to_data(form)["bolted_joint"]
        assert hidden <= bfd.hidden_fields(form) and "size" not in data and "bearing_friction_diameter_mm" not in data
        assert data["grip"].keys() == {"layers", "gasket", "outer_diameter_mm"} and data["bolt"] == {"modulus_mpa": 200000}
        parse_bolt_input({"bolted_joint": data})


def test_without_a_load_its_fields_are_not_written():
    no_load = {"axial": "Yok", "shear_n": "", "preload": "Sıkma momenti"}
    data = full(**no_load)
    assert not {"load_ratio", "min_clamp_n", "load_plane_factor", "axial_n", "shear_n"} & set(data)
    parse_bolt_input({"bolted_joint": data})
    for load in ({"axial": "Kuvvet"}, {"axial": "Basınç ve çap"}, {"shear_n": "5"}, {"loading": "Cıvata grubu"}):
        assert {"load_ratio", "min_clamp_n", "load_plane_factor"} <= set(full(**no_load | load)), load


@pytest.mark.parametrize("stiffness, field", [("CD/Cz elle", "stiffness_ratio"), ("Girilmedi", None)])
def test_without_parts_their_fields_are_not_written(stiffness, field):
    data = full(stiffness=stiffness, settling="Oturma δo", axial="Yok")
    assert not {"grip", "bolt", "settling"} & set(data) and data.get("stiffness_ratio") == (4 if field else None)
    parse_bolt_input({"bolted_joint": data})


def test_one_friction_may_stay_blank():
    assert saved(thread_friction="0,1")["friction"] == [0.1, 0.15] and saved(head_friction="0,2")["friction"] == [0.15, 0.2]
    assert saved(thread_friction="0,1", head_friction="0,1")["friction"] == 0.1 and "friction" not in saved()


# ------------------------------------------------------------------ tablolar

EMPTY = {"thickness_mm": None, "modulus_mpa": ""}


def test_empty_rows_are_skipped():
    rows = [EMPTY, {"thickness_mm": "12", "modulus_mpa": None}, {}, {"thickness_mm": "8,5", "modulus_mpa": "70000"}, EMPTY]
    assert saved(layers=rows)["grip"]["layers"] == [12, [8.5, 70000]]
    places = [{"x_mm": "0", "y_mm": "-5"}, {"x_mm": "", "y_mm": None}, {"x_mm": "−7,5", "y_mm": "0"}]
    assert saved("konsol", positions=places)["group"]["positions_mm"] == [[0, -5], [-7.5, 0]]


def test_thread_may_be_written_in_the_shank_table():
    for word in ("d3", "D3", " d3 "):
        rows = [{"diameter_mm": "9", "length_mm": "52"}, {"diameter_mm": word, "length_mm": "18"}, {"diameter_mm": "", "length_mm": ""}]
        assert saved("uzar", segments=rows) == data_of("uzar")["bolted_joint"]
    assert [row["diameter_mm"] for row in form_from_data(data_of("uzar"))["segments"]] == [9, "d3"]


@pytest.mark.parametrize("name, fields, wanted", [
    ("kapak", {"layers": []}, "Sıkılan parçalar tablosu boş. En az bir satır doldurun."),
    ("kapak", {"layers": [EMPTY] * 3}, "Sıkılan parçalar tablosu boş. En az bir satır doldurun."),
    ("kapak", {"layers": [{"thickness_mm": "1"}] * 11}, "Sıkılan parçalar: en çok 10 satır yazılabilir (girilen: 11)."),
    ("kapak", {"layers": [EMPTY, {"modulus_mpa": "5"}]}, "Sıkılan parçalar, 2. satır: kalınlık boş."),
    ("kapak", {"layers": [EMPTY, {"thickness_mm": "0"}]}, "Parçanın kalınlığı (2. satır) sıfırdan büyük olmalı (girilen: 0)."),
    ("kapak", {"layers": [{"thickness_mm": "8o"}]}, "Sıkılan parçalar, 1. satır, kalınlık: “8o” bir sayı değil. Birim ya da boşluk "
                                                    "eklemeden yalnız sayı yazın (ör. 7,5)."),
    ("konsol", {"positions": [{"x_mm": "1", "y_mm": "2"}]}, "Cıvata yerleri: en az 2 satır doldurun."),
    ("konsol", {"positions": [{"x_mm": "1", "y_mm": "2"}, {"x_mm": "3"}]}, "Cıvata yerleri, 2. satır: y boş."),
    ("konsol", {"positions": [{"x_mm": str(i), "y_mm": "2"} for i in range(201)]},
     "Cıvata yerleri: en çok 200 satır yazılabilir (girilen: 201)."),
    ("konsol", {"positions": [{"x_mm": "1", "y_mm": "2"}] * 2}, "Cıvata yerleri: 1. ve 2. cıvata aynı yerde (1; 2). Birini silin ya da "
                                                                "yerini değiştirin."),
    ("uzar", {"segments": []}, "Şaft parçaları tablosu boş. En az bir satır doldurun."),
    ("uzar", {"segments": [{"diameter_mm": "d3"}]}, "Şaft parçaları, 1. satır: boy boş."),
    ("uzar", {"segments": [{"diameter_mm": "d2", "length_mm": "5"}]}, "Şaft parçaları, 1. satır, çap: “d2” bir sayı değil. Birim ya da "
                                                                      "boşluk eklemeden yalnız sayı yazın (ör. 7,5)."),
    ("uzar", {"segments": [{}, {"diameter_mm": "14", "length_mm": "5"}]},
     "2. satırdaki şaft parçası deliğe sığmıyor (çap 14 mm, dh = 13,5 mm)."),
    ("uzar", {"segments": [{}, {"diameter_mm": "9", "length_mm": "-5"}]}, "Şaft parçasının boyu (2. satır) sıfırdan büyük olmalı "
                                                                          "(girilen: -5)."),
])
def test_table_messages_give_the_row_on_the_screen(name, fields, wanted):
    assert message(name, **fields) == wanted


# ------------------------------------------------------------------ iletiler

MESSAGES = [
    ("kapak", {"axial": "Yok"}, "Bağlantıda yük yok; ön gerilme yükten bulunamaz. Ön gerilme için “Kuvvet FM”, “Sıkma momenti” ya da "
                                "“Akma oranı”nı seçin ya da “Yük” sekmesinde yük girin."),
    ("kapak", {"stiffness": "Girilmedi"}, "Cıvatalara eksenel kuvvet geliyor; yükün ne kadarının cıvataya gittiği rijitliklerden bulunur. "
                                          "“Parçalar” sekmesinde sıkılan parçaları ya da CD/Cz oranını girin."),
    ("uzar", {"hole_mm": "11,9"}, "Delik cıvatadan küçük olamaz (dh = 11,9 mm, M12 için d = 12 mm)."),
    ("uzar", {"hole_mm": "17"}, "Başın oturma çapı delikten büyük olmalı (dw = 16,63 mm, dh = 17 mm)."),
    ("uzar", {"bearing_diameter_mm": "13"}, "Başın oturma çapı delikten büyük olmalı (dw = 13 mm, dh = 13,5 mm)."),
    ("uzar", {"outer_diameter_mm": "13"}, "Delik parçaya sığmıyor: DA = 13 mm, M12 için delik dh = 13,5 mm. Dış çap DA'yı büyütün ya da "
                                          "daha küçük bir cıvata seçin."),
    ("uzar", {"size": "M36", "outer_diameter_mm": "", "body": "Program seçsin"},
     "Yük değişken, M36 ölçüsünün 10.9 kalitede yorulma dayanımı ise tabloda yok (tablo: 6.9, 8.8, 10.9 ve 12.9 kalitede M4…M30). "
     "“Cıvata” sekmesinde yorulma dayanımı σA'yı girin."),
    ("G3", {"preload": "Program bulsun"}, "Ön gerilme yükten bulunamıyor: cıvataları ayıran ya da kaydıran bir yük yok. Ön gerilme için "
                                          "“Kuvvet FM”, “Sıkma momenti” ya da “Akma oranı”nı seçin."),
    ("G2", {"force_x": "3000"}, "Bu dizilim momenti taşıyamaz: bütün cıvatalar bir doğru üzerinde, kuvvet ise bu doğru etrafında 270,00 N·m "
                                "moment doğuruyor. Doğrunun dışına da cıvata koyun ya da kuvvetin etkidiği noktayı değiştirin."),
    ("konsol", dict.fromkeys(bfd.FORCES, "0"), "Gruba etkiyen kuvvetin üç bileşeni de 0. Fx, Fy ya da Fz'den en az birini girin."),
    ("konsol", {"point_z": ""}, "Kuvvetin etkidiği nokta, Z boş. Bir değer girin."), ("konsol", {"force_x": ""}, "Kuvvet Fx boş. Bir değer girin."),
    ("contali", {"head_friction": "0,6"}, "Sürtünme katsayısı μ (baş altında) 0,05…0,5 arasında olmalı (girilen: 0,6)."),
    ("contali", {"thread_friction": "0,6"}, "Sürtünme katsayısı μ (dişte) 0,05…0,5 arasında olmalı (girilen: 0,6)."),
    ("kapak", {"count": "2,5"}, "Cıvata sayısı 1…200 arasında bir tam sayı olmalı (girilen: 2,5)."),
    ("kapak", {"count": "0"}, "Cıvata sayısı 1…200 arasında bir tam sayı olmalı (girilen: 0)."),
    ("sac", {"shear_n": "0"}, "Enine kuvvet sıfırdan büyük olmalı (girilen: 0)."),
    ("kapak", {"pressure_bar": ""}, "Basınç boş. Bir değer girin."), ("kapak", {"roughness_um": ""}, "Yüzey pürüzlülüğü Rz boş. Bir değer girin."),
    ("kapak", {"axial": "Kuvvet"}, "Eksenel kuvvet F boş. Bir değer girin."), ("kapak", {"parts": "Alan AD"}, "Eşdeğer silindirin alanı AD boş. "
                                                                                                              "Bir değer girin."),
    ("contali", {"depth_mm": ""}, "Vidalama derinliği boş. Bir değer girin."), ("uzar", {"torque_nm": "75 N"}, "Sıkma momenti Ms: “75 N” bir "
     "sayı değil. Birim ya da boşluk eklemeden yalnız sayı yazın (ör. 7,5)."),
    ("sac", {"stiffness": "CD/Cz elle"}, "Rijitlik oranı CD/Cz boş. Bir değer girin."),
    ("sac", {"body": "Boy l", "stiffness": "Sıkılan parçalardan", "layers": [{"thickness_mm": "5"}]}, "Cıvatanın boyu l boş. Bir değer girin."),
]


@pytest.mark.parametrize("name, fields, wanted", MESSAGES, ids=range(len(MESSAGES)))
def test_messages_use_the_words_of_the_form(name, fields, wanted):
    assert message(name, **fields) == wanted


def test_no_message_shows_the_file():
    """2. aşamadaki bütün hatalı girdiler: forma sığanların iletisi formun sözleriyledir."""
    shown = 0
    for joint in (*(joint for joint, _ in ERRORS), *(_joint(field, value) for field, _, bad in RANGES for value in bad)):
        try:
            form = form_from_data({"bolted_joint": joint})
        except InputError:
            continue                                             # dosya açılamadı: iletide dosyanın alanı yazar
        with pytest.raises(ValueError) as info:
            design_joint(parse_bolt_input(form_to_data(form)))
        text, shown = form_words(str(info.value), form), shown + 1
        assert not any(word in text for word in FILE_WORDS), text
    assert shown > 60


@pytest.mark.parametrize("name", NAMES)
def test_results_use_the_words_of_the_form(name):
    """Uyarılar, notlar, gerekçeler, seçim önerileri ve hesap adımları."""
    design, lines = joint_design(name), []
    for _, write in calculation_sections(design):
        write(lines.append)
    lines += [*assumption_lines(design.inp), *(advice_lines(design) if design.result is None else
                                               [*design.result.failures, *(n.text for n in design.result.notices), *check_lines(design.inp, design.result)])]
    for line in lines:
        text = form_words(line)
        assert not any(word in text for word in FILE_WORDS), text
        assert text == line or "'" in line


def test_advice_of_every_kind():
    form = {"size": "Program seçsin", "nut": "Gövdeye açılmış diş", "depth_mm": "3", "body_material": "GG25", "outer_diameter_mm": "16",
            "body": "Program seçsin"}
    lines = [form_words(line) for line in advice_lines(design_joint(parse_bolt_input({"bolted_joint": saved("uzar", **form)})))]
    assert "vidalama derinliği: vidalama derinliğini büyütün ya da daha dayanıklı bir gövde seçin" in lines
    assert "delik parçaya sığmıyor: dış çap DA'yı büyütün" in lines
    short = saved("uzar", grade="Program seçsin", body="Boy l", length_mm="40")
    assert "cıvata boyu: “Boy l”yi büyütün ya da cıvatanın gövdesinde “Program seçsin”i seçin" in [
        form_words(line) for line in advice_lines(design_joint(parse_bolt_input({"bolted_joint": short})))]


# ------------------------------------------------------------------ dosya → form

@pytest.mark.parametrize("name, fields, field, wanted", [
    ("kapak", {"count": 0}, "count", 0), ("uzar", {"axial_n": -5}, "axial_n", -5), ("uzar", {"axial_n": None}, "axial", "Kuvvet"),
    ("kapak", {"grip": {}}, "layers", []), ("kapak", {"grip": None}, "stiffness", "Sıkılan parçalardan"),
    ("konsol", {"group": {"force_n": [1, 2, 3]}}, "force_y", 2), ("uzar", {"grip": {"layers": [70], "hole_mm": 5}}, "hole_mm", 5),
    ("contali", {"tapped": {}}, "nut", "Gövdeye açılmış diş"), ("contali", {"preload": {"yield_ratio": 5}}, "yield_ratio", 5),
    ("sac", {"axial_n": 900}, "stiffness", "Girilmedi")])
def test_unsuitable_values_reach_the_form(name, fields, field, wanted):
    """Hesap kabul etmese de okunabilen değerler gelir; kullanıcı formda düzeltir."""
    data = data_of(name)
    data["bolted_joint"] |= fields
    with pytest.raises(InputError):
        parse_bolt_input(data)
    form = form_from_data(data)
    assert form[field] == wanted
    with pytest.raises(InputError):
        parse_bolt_input(form_to_data(form))


@pytest.mark.parametrize("joint", [
    {"shear_n": 5, "yeni": 1}, {"size": "M7"}, {"grade": 9.8}, {"grade": True}, {"size": 10}, {"shear_n": "beş"}, {"friction": [0.1]},
    {"grip": GRIP | {"da": 5}}, {"shear_n": 5, "tapped": {"depth_mm": 5, "material": "Bakır"}}, {"group": GROUP | {"force_n": [1, 2]}},
    {"group": GROUP | {"positions_mm": [[0, 0], [1]]}}, {"group": GROUP, "stiffness_ratio": 2, "count": 2}, {"group": GROUP, "shear_n": 2},
    {"axial_n": 5, "pressure": {"pressure_bar": 1, "diameter_mm": 2}, "grip": GRIP}, {"shear_n": 5, "grip": GRIP, "stiffness_ratio": 3},
    {"shear_n": 5, "grip": GRIP | {"area_mm2": 5, "outer_diameter_mm": 50}}, {"shear_n": 5, "grip": GRIP | {"layers": [[1, 2, 3]]}},
    {"shear_n": 5, "grip": GRIP | {"stiffness_n_mm": 5, "gasket": {"thickness_mm": 2, "modulus_mpa": 5, "area_mm2": 5}}},
    {"shear_n": 5, "grip": GRIP, "settling": {"um": 5, "roughness_um": 5}}, {"shear_n": 5, "grip": GRIP, "settling": {}},
    {"shear_n": 5, "preload": {}}, {"shear_n": 5, "preload": 5000}, {"shear_n": 5, "preload": {"force_n": 5, "torque_nm": 5}},
    {"shear_n": 5, "settling": {"um": 5}}, {"shear_n": 5, "bolt": {"modulus_mpa": 5}}, {"shear_n": 5, "bolt": {}},
    {"shear_n": 5, "grip": GRIP | {"hole_mm": 12}}, {"shear_n": 5, "grip": GRIP | {"bearing_diameter_mm": 12}},
    {"shear_n": 5, "bearing_friction_diameter_mm": 12}, {"shear_n": 5, "grip": GRIP, "bolt": {"length_mm": 60}},
    {"shear_n": 5, "grip": GRIP, "bolt": {"segments_mm": [[8, 45]]}},
    {"size": "M10", "shear_n": 5, "grip": GRIP, "bolt": {"segments_mm": [[8, 45]], "length_mm": 60}},
    {"size": "M10", "shear_n": 5, "grip": GRIP, "bolt": {"segments_mm": [["d2", 45]]}},
    {"preload": {"force_n": 5}, "load_ratio": 0}, {"preload": {"force_n": 5}, "min_clamp_n": 0},
    {"preload": {"force_n": 5}, "load_plane_factor": 1}])
def test_file_that_does_not_fit_the_form(joint):
    """Formda görünmeyecek ya da kaybolacak bir değer varsa dosya açılmaz, ayrıştırıcının iletisi gösterilir."""
    with pytest.raises(InputError) as expected:
        parse_bolt_input({"bolted_joint": joint})
    with pytest.raises(InputError) as got:
        form_from_data({"bolted_joint": joint})
    assert str(got.value) == str(expected.value)


@pytest.mark.parametrize("data", [None, 5, [], {}, {"bolted_joint": []}, {"count": 5}, {"bolted_joint": {}, "cad": {}}])
def test_not_a_bolt_design(data):
    with pytest.raises(InputError):
        form_from_data(data)


BOLT = "Bu bir cıvata bağlantısı tasarımı; Cıvata bağlantısı sayfasında açın."


@pytest.mark.parametrize("read, path, message", [
    (bfd, "tasarim_cad", "Bu bir mil tasarımı; Mil sayfasında açın."), (bfd, "disli/duz", "Bu bir dişli tasarımı; Dişli çifti sayfasında açın."),
    (bfd, "kayis/duz", "Bu bir kayış-kasnak tasarımı; Kayış-kasnak sayfasında açın."),
    (fd, "civata/kapak", BOLT), (gfd, "civata/kapak", BOLT), (kfd, "civata/kapak", BOLT)])
def test_design_of_another_page(read, path, message):
    data = yaml.safe_load((EXAMPLES.parent / f"{path}.yaml").read_text(encoding="utf-8"))
    with pytest.raises(InputError) as info:
        read.form_from_data(data)
    assert str(info.value) == message
