"""Kayış-kasnak sayfası: sonuçlar, form, dosyalar, hatalar."""
import re

import pytest
import yaml

from belt_sizing import form_data as kfd
from tests.arayuz_ornekleri import (
    BELT,
    BELT_PLOTS,
    choose,
    downloads,  # noqa: F401
    fake_files,  # noqa: F401
    file_names,
    metrics,
    ok,
    press,
    put,
    quick,  # noqa: F401
    shown,
    start,
    tabs,
    texts,
    upload,
    verdict,
    widget,
)
from tests.kayis_ornekleri import EXAMPLE_NAMES, case, changed, example

NAMES = ("Eksen aralığı a [mm]", "Kapasite [kW]", "Mil kuvveti Fr [N]", "Uyarı sayısı")
MAKE = ("kayis_make_both", "kayis_make_pdf", "kayis_make_step")


def dump(data):
    return yaml.safe_dump(data, allow_unicode=True).encode("utf-8")


@pytest.fixture
def at(quick, downloads):  # noqa: F811
    return start(BELT)


def edit(at, **fields):
    return put(at, BELT, **fields)


def saved(downloads, name="govdeli"):  # noqa: F811
    return yaml.safe_load(downloads[f"{name}.yaml"])["belt_drive"]


def table(at):
    return next((d.value for d in at.dataframe if "Durum" in d.value.columns), None)


# ------------------------------------------------------------------ beklenen değerler

EXPECTED = {
    # ad: durum | ilk sayı (altı) | a | kapasite (en az) | Fr | uyarı, not | Seçim tablosunun satırı
    "govdeli": ("UYGUN", "5", "SPZ, 1400 mm", "382,9", "14,52", "14,30", "2764,4", 0, 0, 6),
    "v_secili": ("UYGUN", "4", "SPB, 2800 mm", "836,7", "50,57", "45,00", "4727,0", 0, 0, None),
    "duz": ("UYGUN", "180", "Kösele HG", "1300,0", "21,70", "20,35", "4002,1", 0, 0, None),
    "disli_kayis": ("UYGUN", "50,8", "H, 60 diş", "206,3", "7,26", "6,72", "1216,4", 0, 0, 1),
    "F2": ("UYGUN", "100", "elle girilen malzeme", "680,0", "20,95", "17,77", "2607,6", 0, 0, None),
    "K9": ("UYGUN", "5", "SPZ, 1400 mm", "382,9", "14,52", "14,30", "2764,4", 0, 2, 6),
    "T3": ("YETERSİZ", "76,2", "H, 54 diş", "187,7", "10,26", "11,25", "2290,9", 2, 0, None),
    "K4": ("YETERSİZ", "2", "SPZ, 710 mm", "205,0", "1,78", "1,65", "551,4", 0, 0, None),
    "K12": ("YETERSİZ", "6,4", "XL, 50 diş", "49,5", "0,06", "0,02", "11,2", 1, 0, None),
}


def check(at, status, first, caption, a, capacity, wanted, force, warnings, notes, rows):
    title = "Kayış sayısı z" if caption.startswith("SP") else "Genişlik b [mm]"
    assert verdict(at) == status
    assert metrics(at) == {title: first} | dict(zip(NAMES, (a, capacity, force, str(warnings))))
    assert [c.value for c in at.main.caption][:3] == [caption, f"en az {wanted}", f"ayrıca {notes} not"]
    assert (None if table(at) is None else len(table(at))) == rows and ("Seçim" in tabs(at)) == (rows is not None)


@pytest.mark.parametrize("name", EXPECTED)
def test_expected_values(at, downloads, name):  # noqa: F811
    if name in EXAMPLE_NAMES:
        choose(at, name, BELT)
        assert at.selectbox(key="kayis_example").value == name and yaml.safe_load(downloads[f"{name}.yaml"]) == example(name)
    else:
        upload(at, dump(case(name)))
    check(at, *EXPECTED[name])
    assert at.title[0].value == "Kayış-kasnak" and [i.proto.imgs[0].caption for i in at.image] == list(BELT_PLOTS)
    assert not any(e.value.startswith("Girdi") for e in at.error)


def test_failures_after_an_edit(at):
    edit(at, power_kw="20")
    check(at, "UYGUN", "5", "SPA, 1800 mm", "499,6", "27,22", "26,00", "4014,0", 0, 0, 5)
    choose(at, "v_secili", BELT)
    edit(at, belts="2")
    check(at, "YETERSİZ", "2", "SPB, 2800 mm", "836,7", "25,29", "45,00", "4727,0", 0, 0, None)
    reasons = next(m.value for m in at.markdown if m.value.startswith("**YETERSİZ gerekçeleri**"))
    assert "kayış sayısı" in reasons and reasons.count("\n- ") == 1


def test_nothing_is_chosen(at, fake_files, downloads):  # noqa: F811
    upload(at, dump(case("V7")))
    assert verdict(at) == "YETERSİZ" and metrics(at) == dict.fromkeys(("Kayış sayısı z", *NAMES), "–")
    assert any(m.value == "**Denenen kesit ve çapların hiçbiri uygun değil.**" for m in at.markdown)
    assert len(table(at)) == 31 and [at.button(key=k).disabled for k in (*MAKE, "kayis_send")] == [True, False, True, True]
    assert any("Seçilmiş bir kayış olmadan" in c.value for c in at.caption)
    press(at, "kayis_make_pdf")
    assert "girdi_kayis_rapor.pdf" in downloads and not at.error[1:]


def test_state_column_is_beside_the_sizes(at):
    assert list(table(at).columns)[:5] == ["Kesit", "d1 [mm]", "d2 [mm]", "Durum", "a [mm]"]
    rows = table(at).values.tolist()
    assert rows[-1][3] == "UYGUN" and all(row[3].startswith("uygun değil: ") for row in rows[:-1])
    assert rows[-1][:3] == ["SPZ", "112", "280"] and rows[-1][-1] == "5"
    choose(at, "disli_kayis", BELT)
    assert list(table(at).columns)[:4] == ["Hatve", "z1", "z2", "Durum"] and table(at).values.tolist()[0][:4] == ["H", "18", "36", "UYGUN"]


def test_summary_and_steps(at):
    text = "\n".join(texts(at))
    assert "**SPZ dar V kayışı, L = 1400 mm, z = 5 adet**" in text
    assert ("**Kayışı germek için:** dururken bir kolda F0 = 1430,8 N; kola vurulunca titreşim fkol = 83,2 Hz") in text
    checks = next(m.value for m in at.markdown if m.value.startswith("**Kontroller**"))
    assert "- hız: V = 8,503 ≤ Vmax = 42 m/s → uygun" in checks and checks.count("\n- ") == 5
    frame = next(d.value for d in at.dataframe if "Büyüklük" in d.value.columns)
    assert list(frame.columns) == ["Büyüklük", "Küçük kasnak", "Büyük kasnak"] and "Kütle [kg]" in set(frame["Büyüklük"])
    titles = [e.label for e in at.main.expander]
    assert titles[0] == "1\\. Tork ve hesap gücü" and titles[-1] == "Varsayımlar" and len(titles) == len(at.code) + 1 == 8


@pytest.mark.parametrize("name", ["govdeli", "duz", "disli_kayis", "F2", "K12", "V7", "T3"])
def test_texts_do_not_show_the_file_format(at, name):
    upload(at, dump(case(name)))
    everything = "\n".join([*texts(at), *(w.label for w in (*at.text_input, *at.selectbox, *at.toggle))])
    for word in ("true", "false", "auto", "belt_drive", "YAML", "_mm"):
        assert word not in everything
    assert not re.search(r"\d\.\d", everything.replace("(7,5 = 7.5)", ""))      # ondalık virgül


# ------------------------------------------------------------------ form

COMMON = ["load", "power_kw", "speed_rpm", "factor", "driver", "machine", "hours_per_day", "center_distance_mm", "small_bore_mm",
          "large_body", "project"]
FIELDS = {"Dar V kayışı": ["profile", "small_diameter_mm", "size", "ratio", "belts", "max_belts", "belt_length_mm"],
          "Düz kayış": ["small_diameter_mm", "thickness_mm", "size", "ratio", "flat_width_mm", "material", "friction", "crossed"],
          "Dişli kayış": ["pitch", "teeth", "ratio", "timing_width_mm", "belt_teeth"]}


def test_each_kind_has_its_own_fields(at):
    own = {field for fields in FIELDS.values() for field in fields}
    for kind, fields in FIELDS.items():
        edit(at, kind=kind)
        assert all(shown(at, field, BELT) for field in (*COMMON, *fields))
        assert not any(shown(at, field, BELT) for field in own - set(fields))
        assert any(c.value.endswith("dişli kayışta 1,4 ile çarpılır.") for c in at.sidebar.caption) == (kind == "Dişli kayış")
        assert any(c.value == "Küçük kasnak döndürür; güç, tork ve devir onundur." for c in at.sidebar.caption)


def test_common_fields_stay_when_the_kind_changes(at, downloads):  # noqa: F811
    edit(at, power_kw="9", small_diameter_mm="140", ratio="2,2", center_distance_mm="620", profile="SPA", belts="4",
         small_bore_mm="24")
    edit(at, kind="Düz kayış")
    fields = {"power_kw": "9", "small_diameter_mm": "140", "ratio": "2,2", "center_distance_mm": "620", "small_bore_mm": "24"}
    assert {f: widget(at, f, BELT).value for f in fields} == fields
    assert at.error[0].value.startswith("Girdi hatası: Kayışın malzemesi seçilmedi.") and not at.metric
    edit(at, material="Pamuk", thickness_mm="4", flat_width_mm="125", crossed=True)
    data = saved(downloads)
    assert data["type"] == "flat" and not {"profile", "belts"} & set(data) and data["crossed"] is True and data["width_mm"] == 125
    edit(at, kind="Dişli kayış")
    assert widget(at, "ratio", BELT).value == "2,2" and widget(at, "timing_width_mm", BELT).value == ""
    assert not {"material", "thickness_mm", "width_mm", "crossed", "small_diameter_mm"} & set(saved(downloads))
    edit(at, kind="Dar V kayışı")                                   # öteki türün yazılanı da durur
    assert [widget(at, f, BELT).value for f in ("profile", "belts", "small_diameter_mm")] == ["SPA", "4", "140"]
    edit(at, kind="Düz kayış")
    assert [widget(at, f, BELT).value for f in ("material", "flat_width_mm", "crossed")] == ["Pamuk", "125", True]


def test_hidden_fields_keep_their_text(at, downloads):  # noqa: F811
    edit(at, max_belts="4", belts="5")
    assert not shown(at, "max_belts", BELT) and "max_belts" not in saved(downloads)
    edit(at, belts="")
    assert widget(at, "max_belts", BELT).value == "4" and saved(downloads)["max_belts"] == 4
    edit(at, small_diameter_mm="112", size="Çap d2", large_diameter_mm="280")
    assert not shown(at, "ratio", BELT) and "ratio" not in saved(downloads) and saved(downloads)["large_diameter_mm"] == 280
    edit(at, size="Oran d2/d1")
    assert widget(at, "ratio", BELT).value == "2,5" and "large_diameter_mm" not in saved(downloads)
    edit(at, size="Çap d2")
    assert widget(at, "large_diameter_mm", BELT).value == "280"
    edit(at, factor="Elle", service_factor="1,5")
    assert not shown(at, "driver", BELT)
    edit(at, factor="Tablodan")
    assert [widget(at, f, BELT).value for f in ("driver", "machine", "hours_per_day")] == ["normal kalkış", "ağır", "12"]
    edit(at, load="Küçük kasnaktaki tork", torque_nm="72")
    edit(at, load="Güç")
    assert widget(at, "power_kw", BELT).value == "11" and "torque_nm" not in saved(downloads)


def test_teeth(at, downloads):  # noqa: F811
    choose(at, "disli_kayis", BELT)
    edit(at, teeth="z1 ve z2", z1="18", z2="36", pitch="H")
    assert not shown(at, "ratio", BELT) and saved(downloads, "disli_kayis")["teeth"] == [18, 36] and table(at) is None
    edit(at, teeth="Program seçsin")
    assert widget(at, "ratio", BELT).value == "2" and not shown(at, "z1", BELT)
    edit(at, teeth="z1 ve z2")
    assert [widget(at, z, BELT).value for z in ("z1", "z2")] == ["18", "36"]


def test_pulley_body(at, downloads):  # noqa: F811
    assert widget(at, "small_keyway", BELT).value is True and widget(at, "small_hub_diameter_mm", BELT).placeholder == "deliğin iki katı"
    edit(at, small_bore_mm="")
    closed = next(t for t in at.toggle if "small_keyway_off" in t.key)
    assert closed.disabled and closed.value is False and not shown(at, "small_keyway", BELT)
    assert widget(at, "small_hub_diameter_mm", BELT).placeholder == "yok"
    assert saved(downloads)["pulleys"] == {"bore_mm": [0, 50], "keyway": [False, True]}
    edit(at, small_bore_mm="42")
    assert widget(at, "small_keyway", BELT).value is True and yaml.safe_load(downloads["govdeli.yaml"]) == example("govdeli")
    assert not shown(at, "large_web_mm", BELT)
    edit(at, large_hub_diameter_mm="110", large_body="Dolu")
    assert not shown(at, "large_hub_diameter_mm", BELT) and saved(downloads)["pulleys"]["web_mm"] == ["auto", 0]
    assert "hub_diameter_mm" not in saved(downloads)["pulleys"]
    edit(at, large_body="Perdeli")
    assert at.error[0].value == "Girdi hatası: Büyük kasnak, perde kalınlığı S boş. Bir değer girin."
    edit(at, large_web_mm="15")
    assert widget(at, "large_hub_diameter_mm", BELT).value == "110" and saved(downloads)["pulleys"]["web_mm"] == ["auto", 15]


def test_placeholders(at):
    def hints(*fields):
        return [widget(at, field, BELT).placeholder for field in fields]
    chosen = "program seçer"
    assert hints("small_diameter_mm", "belts", "center_distance_mm", "belt_length_mm", "max_belts") == [chosen] * 3 + ["yok", "5"]
    assert hints("small_bore_mm", "small_density_kg_m3", "power_kw", "ratio") == ["deliksiz", "7200", "", ""]
    choose(at, "duz", BELT)
    assert hints("center_distance_mm", "flat_width_mm", "friction", "small_diameter_mm") == [chosen, chosen, "tablodaki değer", ""]
    edit(at, material="Elle gir")
    names = [field for field, *_ in kfd.MATERIAL_FIELDS.values()]
    assert hints("friction", *names) == [""] * 4 + ["girilmedi"] * 3
    choose(at, "disli_kayis", BELT)
    assert hints("timing_width_mm", "center_distance_mm", "belt_teeth", "ratio") == [chosen, chosen, "yok", ""]


def test_manual_material(at, downloads):  # noqa: F811
    choose(at, "duz", BELT)
    edit(at, material="Elle gir")
    assert "Emniyetli gerilme σem boş" not in at.error[0].value or not at.metric
    edit(at, material_allowable_stress_mpa="6", material_bending_modulus_mpa="40", material_density_kg_m3="1150")
    assert at.error[0].value == "Girdi hatası: Sürtünme katsayısı μ boş. Bir değer girin."
    edit(at, friction="0,4")
    assert not at.error and [c.value for c in at.main.caption][0] == "elle girilen malzeme"
    assert saved(downloads, "duz")["material"] == {"allowable_stress_mpa": 6, "bending_modulus_mpa": 40, "density_kg_m3": 1150}


def test_grouped_number_is_told(at):
    edit(at, speed_rpm="1.450")
    assert any("“1.450”, 1,45 olarak okundu" in m.value for m in at.markdown)


# ------------------------------------------------------------------ dosyalar

def test_files(at, fake_files, downloads):  # noqa: F811
    press(at, "kayis_make_both")
    assert "govdeli_kasnak.step" in downloads and "govdeli_kayis_rapor.pdf" in downloads
    assert fake_files["data"] == [example("govdeli")] and fake_files["pdf_models"][0].masses == (3.39886, 10.88798)
    captions = [c.value for c in at.caption]
    assert "Küçük 3,399 kg, büyük 10,89 kg" in captions and not any(c.startswith("Bu PDF'te") for c in captions)
    edit(at, power_kw="10")
    assert any(i.value.startswith("Girdi değişti;") for i in at.info) and file_names(at, BELT) == ["govdeli_sehim.png"]
    press(at, "kayis_make_pdf")
    assert fake_files["pdf_models"][-1] is None and any(c.value.startswith("Bu PDF'te STEP modelinin") for c in at.caption)


@pytest.mark.parametrize("name, reason", [
    ("K4", "gövde: "), ("K12", "kasnaklar değiyor: en dış yarıçapların (bilezikle) toplamı 49,81 mm ≥ a = 49,52 mm"),
    ("V7", "STEP modeli üretilemez")])
def test_step_is_off_when_it_cannot_be_built(at, fake_files, downloads, name, reason):  # noqa: F811
    upload(at, dump(case(name)))
    assert [at.button(key=k).disabled for k in MAKE] == [True, False, True]
    assert any(reason in c.value for c in at.main.caption)
    press(at, "kayis_make_pdf")
    assert "girdi_kayis_rapor.pdf" in downloads and not fake_files["data"]


def test_step_is_off_without_cadquery(at, monkeypatch):
    monkeypatch.setattr("shaft_sizing.step_worker.cadquery_available", lambda: False)
    ok(at.run())
    assert [at.button(key=k).disabled for k in MAKE] == [True, False, True]
    assert any("cadquery kurulu değil" in c.value for c in at.caption)


# ------------------------------------------------------------------ hatalar ve dosya açma

def test_input_error_removes_the_old_result(at, fake_files):  # noqa: F811
    press(at, "kayis_make_both")
    edit(at, power_kw="8o")
    assert [e.value for e in at.error] == ["Girdi hatası: Güç: “8o” bir sayı değil. Birim ya da boşluk eklemeden yalnız sayı "
                                          "yazın (ör. 7,5)."]
    assert not at.metric and not at.image and not at.dataframe and not at.get("download_button") and not file_names(at, BELT)
    edit(at, power_kw="11")
    assert verdict(at) == "UYGUN"


@pytest.mark.parametrize("name, fields, message", [
    ("v_secili", {"center_distance_mm": "300"}, "Eksen aralığını büyütün ya da boş bırakın."),
    ("v_secili", {"small_diameter_mm": "1000", "size": "Oran d2/d1", "ratio": "3"}, "“Çap d2”yi seçip çapı kendiniz girin."),
    ("govdeli", {"belt_length_mm": "1400"}, "Eldeki kayışın boyu L için kesit ve küçük kasnağın çapı d1 de girilmelidir")])
def test_messages(at, name, fields, message):
    choose(at, name, BELT)
    edit(at, **fields)
    assert len(at.error) == 1 and message in at.error[0].value and "belt_drive" not in at.error[0].value and not at.metric


def test_save_and_open_again(at, downloads):  # noqa: F811
    edit(at, large_body="Perdeli", large_web_mm="15", large_density_kg_m3="7850", max_belts="6", project="Deneme: 1. kademe")
    raw, before = downloads["govdeli.yaml"], (metrics(at), [c.value for c in at.code])
    assert raw.decode("utf-8").startswith("# Kayış-kasnak girdisi – arayüzden kaydedildi\n")
    choose(at, "duz", BELT)
    upload(at, raw, "Kayıt 1.yaml")
    assert (metrics(at), [c.value for c in at.code]) == before and downloads["Kayıt_1.yaml"] == raw
    assert widget(at, "project", BELT).value == "Deneme: 1. kademe" and at.selectbox(key="kayis_example").value is None


def test_files_opened_one_after_the_other(at):
    """Yükleme kutusundaki dosyanın yerine art arda yenisi konur."""
    for name in ("K1", "duz", "T3", "V2", "F1", "K12", "V7", "disli_kayis", "K10", "F2", "govdeli"):
        upload(at, dump(case(name)), f"{name}.yaml")
        assert not any("Girdi" in e.value or "Hesap" in e.value for e in at.error) and at.session_state["kayis_stem"] == name


def test_unreadable_file(at):
    upload(at, b"belt_drive: [5")
    assert at.error[0].value.startswith("Tasarım dosyası açılamadı. ") and "YAML" not in at.error[0].value and not at.metric
    edit(at, power_kw="12")
    assert not at.error and verdict(at)
    upload(at, dump(changed(example("v"), yeni=1)))
    assert "yeni" in at.error[0].value


def test_real_plots():
    """Çizimler gerçekten üretilip sayfada gösterilir."""
    at = start(BELT)
    assert [i.proto.imgs[0].caption for i in at.image] == ["Kayış düzeni", "Kasnak kesitleri", "Yiv ayrıntısı", "Seçim diyagramı"]
    assert file_names(at, BELT) == ["govdeli_duzen.png", "govdeli_kasnaklar.png", "govdeli_secim.png", "govdeli_yiv.png"]
