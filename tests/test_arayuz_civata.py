"""Cıvata bağlantısı sayfası: sonuçlar, form, tablolar, dosyalar, hatalar."""
import re

import pytest
import yaml

from bolt_sizing import form_data as bfd
from tests.arayuz_ornekleri import (
    BOLT,
    BOLT_PLOTS,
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
from tests.test_civata_form import data_of

NAMES = ("Cıvata", "Sıkma momenti Ms [N·m]", "Ön gerilme FM [kN]", "Akma emniyeti SA", "Uyarı sayısı")


def dump(data):
    return yaml.safe_dump(data, allow_unicode=True).encode("utf-8")


@pytest.fixture
def at(quick, downloads):  # noqa: F811
    return start(BOLT)


def edit(at, **fields):
    return put(at, BOLT, **fields)


def saved(downloads, name="kapak"):  # noqa: F811
    return yaml.safe_load(downloads[f"{name}.yaml"])["bolted_joint"]


def frame(at, column):
    return next((d.value for d in at.dataframe if column in d.value.columns), None)


def change_table(at, field, edited=None, added=(), deleted=()):
    """Tarayıcının bildirdiği tablo değişikliği."""
    at.session_state[f"civata_{field}_{at.session_state['civata_rev']}"] = {
        "edited_rows": edited or {}, "added_rows": list(added), "deleted_rows": list(deleted)}
    return ok(at.run())


def rows(at, field):
    editor = next(d for d in at.data_editor if d.key.startswith(f"civata_{field}_"))
    return editor.value.fillna("").values.tolist()


# ------------------------------------------------------------------ beklenen değerler

EXPECTED = {
    # ad: durum | cıvata (altı) | Ms | FM | SA | uyarı, not | denemeler
    "kapak": ("UYGUN", "8 × M10", "kalite 8.8, l = 60 mm", "38,4", "18,4", "1,51", 0, 0, 6),
    "sac": ("UYGUN", "4 × M12", "kalite 8.8", "84,0", "33,8", "1,23", 0, 1, 3),
    "konsol": ("UYGUN", "4 × M10", "kalite 8.8, l = 50 mm", "49,0", "23,5", "1,18", 0, 1, 17),
    "uzar": ("UYGUN", "1 × M12", "kalite 10.9", "75,0", "36,6", "1,18", 0, 0, None),
    "contali": ("UYGUN", "12 × M16", "kalite 8.8, l = 50 mm", "186", "60,2", "1,26", 0, 1, None),
}


@pytest.mark.parametrize("name", EXPECTED)
def test_expected_values(at, downloads, name):  # noqa: F811
    choose(at, name, BOLT)
    status, bolt, caption, torque, force, safety, warnings, notes, tried = EXPECTED[name]
    assert verdict(at) == status and metrics(at) == dict(zip(NAMES, (bolt, torque, force, safety, str(warnings))))
    assert [c.value for c in at.main.caption][:3] == [caption, "en az 1,1", f"ayrıca {notes} not"]
    table = frame(at, "Durum")
    assert (None if table is None else len(table)) == tried and ("Seçim" in tabs(at)) == (tried is not None)
    assert at.title[0].value == "Cıvata bağlantısı" and [i.proto.imgs[0].caption for i in at.image] == list(BOLT_PLOTS)
    assert not at.error and at.selectbox(key="civata_example").value == name and (frame(at, "x' [mm]") is not None) == (name == "konsol")
    wanted = {k: v for k, v in data_of(name)["bolted_joint"].items() if v != "auto"}
    assert saved(downloads, name) == wanted


def test_nothing_is_chosen(at, fake_files, downloads):  # noqa: F811
    upload(at, dump(data_of("S1")))
    assert verdict(at) == "YETERSİZ" and metrics(at) == dict.fromkeys(NAMES, "–") and len(frame(at, "Durum")) == 21
    text = "\n".join(texts(at))
    assert "**Denenen ölçü ve kalitelerin hiçbiri uygun değil.**" in text and "Denemeler Seçim sekmesindedir." in text
    assert "- delik parçaya sığmıyor: dış çap DA'yı büyütün" in text and "- yorulma dayanımı tabloda yok: “Cıvata” sekmesinde" in text
    assert "Seçilmiş bir cıvata olmadan çizilecek bir şey yok." in text and "Uyarı yok." in text and not at.image
    press(at, "civata_make_pdf")
    assert "girdi_civata_rapor.pdf" in downloads


def test_state_column_is_beside_the_size(at):
    table = frame(at, "Durum")
    assert list(table.columns) == ["Kalite", "Ölçü", "Durum", "FM [N]", "Ms [N·m]", "SA", "SD", "Fkal [N]"]
    assert table.values.tolist()[-1][:3] == ["8.8", "M10", "UYGUN"] and table.values.tolist()[1][:3] == ["8.8", "M4", "uygun değil: akma"]


def test_summary_and_steps(at):
    choose(at, "konsol", BOLT)
    text = "\n".join(texts(at))
    assert "**4 × M10, kalite 8.8, l = 50 mm**" in text
    checks = next(m.value for m in at.markdown if m.value.startswith("**Kontroller**"))
    assert "- akma: SA = 1,179 ≥ istenen 1,1 → uygun" in checks and checks.count("\n- ") == 4
    table = frame(at, "x' [mm]").values.tolist()
    assert len(table) == 4 and sum("en çok zorlanan" in row[-1] for row in table) == 1
    assert "Montajda ön gerilme FM" in set(frame(at, "Büyüklük")["Büyüklük"])
    titles = [e.label for e in at.main.expander]
    assert titles[:2] == ["1\\. Seçim", "2\\. Cıvata başına yük"] and titles[-1] == "Varsayımlar" and len(titles) == len(at.code) + 1
    assert any(i.value.startswith("**NOT:** Oturma girilmedi; ön gerilmenin") for i in at.info)


def test_failures(at):
    choose(at, "uzar", BOLT)
    edit(at, torque_nm="120")
    assert verdict(at) == "YETERSİZ" and metrics(at)["Akma emniyeti SA"].startswith("0,7")
    reasons = next(m.value for m in at.markdown if m.value.startswith("**YETERSİZ gerekçeleri**"))
    assert "- akma: SA = " in reasons


@pytest.mark.parametrize("name", ["kapak", "konsol", "uzar", "contali", "S1", "B7", "B8", "B11", "G3"])
def test_texts_do_not_show_the_file_format(at, name):
    upload(at, dump(data_of(name)))
    everything = "\n".join([*texts(at), *(c.value for c in at.code), *(w.label for w in (*at.text_input, *at.selectbox, *at.toggle))])
    for word in ("true", "false", "auto", "bolted_joint", "YAML", "_mm", "settling"):
        assert word not in everything
    grades = re.compile(r"(?<!\d)(?:3|4|5|6|8|10|12)\.[689](?!\d)")                # 8.8 bir addır
    assert not re.search(r"\d\.\d", grades.sub("", everything.replace("(7,5 = 7.5)", "")))


# ------------------------------------------------------------------ form

def visible(at):
    """Ekrandaki form alanları; tablolar dahil."""
    keys = [w.key for w in (*at.text_input, *at.selectbox, *at.toggle, *at.data_editor) if w.key]
    return {key.removeprefix("civata_").rsplit("_", 1)[0] for key in keys if key.startswith("civata_")} - {"exampl", "example", "civata"}


def expected_fields(at):
    form = at.session_state["civata_current"]
    return set(form) - bfd.hidden_fields(form)


def test_visible_fields_are_those_that_are_written(at):
    """Ekranda görünen alanlar, dosyaya yazılabilenlerle aynıdır."""
    assert visible(at) == expected_fields(at) and "hole_mm" not in visible(at)
    steps = ({"size": "M12"}, {"body": "Boy l"}, {"body": "Şaft parçaları"}, {"gasket": True}, {"parts": "Alan AD"}, {"parts": "Rijitlik CD"},
             {"settling": "Oturma δo"}, {"nut": "Gövdeye açılmış diş"}, {"preload": "Kuvvet FM"}, {"preload": "Yükün katı"},
             {"size": "Program seçsin"}, {"axial": "Kuvvet"}, {"axial": "Yok"}, {"shear_n": "5"}, {"stiffness": "CD/Cz elle"},
             {"stiffness": "Girilmedi"}, {"loading": "Cıvata grubu"}, {"size": "M12×1,25"}, {"stiffness": "Sıkılan parçalardan"})
    for step in steps:
        edit(at, **step)
        assert visible(at) == expected_fields(at), step


def test_hidden_fields_keep_their_text(at, downloads):  # noqa: F811
    edit(at, size="M10", hole_mm="10,5", bearing_friction_diameter_mm="15", body="Boy l", length_mm="65")
    assert saved(downloads)["grip"]["hole_mm"] == 10.5 and saved(downloads)["bolt"] == {"length_mm": 65}
    edit(at, size="Program seçsin")
    assert not {"size", "bolt", "bearing_friction_diameter_mm"} & set(saved(downloads)) and "hole_mm" not in saved(downloads)["grip"]
    edit(at, size="M10")
    assert [widget(at, f, BOLT).value for f in ("hole_mm", "bearing_friction_diameter_mm", "body", "length_mm")] == ["10,5", "15", "Boy l", "65"]
    edit(at, axial="Yok", preload="Kuvvet FM", preload_n="20000")
    assert not shown(at, "load_ratio", BOLT) and not {"load_ratio", "pressure"} & set(saved(downloads))
    edit(at, axial="Basınç ve çap")
    assert [widget(at, f, BOLT).value for f in ("load_ratio", "pressure_bar", "pressure_diameter_mm")] == ["0", "10", "250"]
    edit(at, stiffness="CD/Cz elle", stiffness_ratio="4")
    assert not {"grip", "bolt", "settling"} & set(saved(downloads)) and not shown(at, "settling", BOLT)
    edit(at, stiffness="Sıkılan parçalardan")
    assert saved(downloads)["grip"] == {"layers": [20, 25], "hole_mm": 10.5} and saved(downloads)["settling"] == {"roughness_um": 16}


def test_placeholders(at):
    edit(at, size="M10")
    fields = ("shear_n", "load_ratio", "min_clamp_n", "joint_friction", "surfaces", "thread_friction", "head_friction",
              "bearing_friction_diameter_mm", "fatigue_limit_mpa", "thread_pressure_mpa", "safety_yield", "safety_slip",
              "outer_diameter_mm", "hole_mm", "bearing_diameter_mm", "bolt_modulus_mpa", "pressure_bar", "roughness_um")
    assert [widget(at, f, BOLT).placeholder for f in fields] == [
        "yok", "1 (durağan)", "0", "0,15", "1", "0,15", "0,15", "1,4·d", "tablodan", "denetlenmez", "1,1", "1,5", "geniş", "tablodan", "tablodan",
        "210000", "", ""]
    edit(at, parts="Alan AD")
    assert widget(at, "area_mm2", BOLT).placeholder == ""


# ------------------------------------------------------------------ tablolar

def test_group_table(at, downloads):  # noqa: F811
    choose(at, "konsol", BOLT)
    change_table(at, "positions", {0: {"x_mm": "-70"}}, [{"x_mm": "0", "y_mm": "0,5"}, {"x_mm": None, "y_mm": None}], [3])
    assert saved(downloads, "konsol")["group"]["positions_mm"] == [[-70, 80], [60, 80], [-60, -80], [0, 0.5]]
    assert not at.error and len(frame(at, "x' [mm]")) == 4
    change_table(at, "positions", added=[{"x_mm": "5"}])
    assert at.error[0].value == "Girdi hatası: Cıvata yerleri, 5. satır: y boş." and not at.metric
    change_table(at, "positions", deleted=[0, 1, 2])
    assert at.error[0].value == "Girdi hatası: Cıvata yerleri: en az 2 satır doldurun."


def test_thread_in_the_shank_table(at, downloads):  # noqa: F811
    choose(at, "uzar", BOLT)
    assert rows(at, "segments") == [["9", "52"], ["d3", "18"]]
    change_table(at, "segments", {0: {"length_mm": "40"}}, [{"diameter_mm": "D3", "length_mm": "12"}])
    assert not at.error and saved(downloads, "uzar")["bolt"]["segments_mm"] == [[9, 40], ["d3", 18], ["d3", 12]]


def test_rows_of_a_hidden_table_stay(at, downloads):  # noqa: F811
    """Tablo gizlenip geri gelince ve sayfa değişince eklenen satırlar durur."""
    choose(at, "uzar", BOLT)
    change_table(at, "segments", {0: {"length_mm": "40"}}, [{"diameter_mm": "d3", "length_mm": "12"}])
    edit(at, body="Boy l", length_mm="90")
    assert saved(downloads, "uzar")["bolt"] == {"length_mm": 90}
    edit(at, body="Şaft parçaları")
    assert rows(at, "segments") == [["9", "40"], ["d3", "18"], ["d3", "12"]] and not at.error
    edit(at, stiffness="Girilmedi", axial="Yok")
    ok(at.switch_page("ui/mil.py").run())
    ok(at.switch_page(BOLT).run())
    edit(at, stiffness="Sıkılan parçalardan", axial="Kuvvet")
    assert rows(at, "segments") == [["9", "40"], ["d3", "18"], ["d3", "12"]] and rows(at, "layers") == [["70", ""]]


def test_rows_are_not_applied_twice(at, downloads):  # noqa: F811
    """Tablonun gizlendiği çizim yarıda kesilirse Streamlit tablonun bildirdiklerini saklar; sonraki çizimde yinelenmezler."""
    choose(at, "uzar", BOLT)
    key, edits = f"civata_segments_{at.session_state['civata_rev']}", ({}, [{"diameter_mm": "d3", "length_mm": "12"}], [0])
    change_table(at, "segments", *edits)
    edit(at, body="Boy l", length_mm="90")
    at.session_state[key] = dict(zip(("edited_rows", "added_rows", "deleted_rows"), edits))
    edit(at, count="2")
    edit(at, body="Şaft parçaları")
    assert saved(downloads, "uzar")["bolt"]["segments_mm"] == [["d3", 18], ["d3", 12]]


# ------------------------------------------------------------------ dosyalar

def test_only_a_pdf_is_made(at, fake_files, downloads):  # noqa: F811
    assert [b.label for b in at.main.button] == ["PDF üret"] and not any("Mile aktar" in m.value for m in at.markdown)
    press(at, "civata_make_pdf")
    assert "kapak_civata_rapor.pdf" in downloads and fake_files["pdf_models"] == [None] and not fake_files["data"]
    assert not any("STEP" in c.value for c in at.caption)
    edit(at, count="9")
    assert [i.value for i in at.info if "Girdi değişti" in i.value] == ["Girdi değişti; önceki PDF dosyası geçersiz. Dosyayı yeniden üretin."]
    assert file_names(at, BOLT) == ["kapak_sehim.png"]
    press(at, "civata_make_pdf")
    assert not any("Girdi değişti" in i.value for i in at.info)


def test_pdf_does_not_need_cadquery(at, fake_files, downloads, monkeypatch):  # noqa: F811
    monkeypatch.setattr("shaft_sizing.step_worker.cadquery_available", lambda: False)
    press(at, "civata_make_pdf")
    assert "kapak_civata_rapor.pdf" in downloads and not any("cadquery" in text for text in texts(at))


def test_real_files():
    """Çizimler ve PDF gerçekten üretilir."""
    pytest.importorskip("reportlab")
    at = start(BOLT)
    assert [i.proto.imgs[0].caption for i in at.image] == ["Bağlantı kesiti", "Ön gerilme üçgeni", "Emniyetler"]
    press(at, "civata_make_pdf")
    assert not at.error and file_names(at, BOLT) == ["kapak_civata_rapor.pdf", "kapak_emniyet.png", "kapak_kesit.png", "kapak_ucgen.png"]


# ------------------------------------------------------------------ hatalar ve dosya açma

@pytest.mark.parametrize("fields, message", [
    ({"count": "8o"}, "Cıvata sayısı z: “8o” bir sayı değil."), ({"pressure_bar": ""}, "Basınç boş. Bir değer girin."),
    ({"pressure_bar": "0"}, "Basınç sıfırdan büyük olmalı (girilen: 0)."), ({"count": "-3"}, "Cıvata sayısı 1…200 arasında bir tam sayı olmalı"),
    ({"axial": "Yok"}, "Bağlantıda yük yok;"), ({"size": "M12", "hole_mm": "11"}, "Delik cıvatadan küçük olamaz")])
def test_input_error_removes_the_old_result(at, fake_files, fields, message):  # noqa: F811
    press(at, "civata_make_pdf")
    edit(at, **fields)
    assert len(at.error) == 1 and at.error[0].value.startswith(f"Girdi hatası: {message}")
    assert not at.metric and not at.image and not at.main.dataframe and not at.get("download_button") and not file_names(at, BOLT)
    choose(at, "sac", BOLT)
    assert verdict(at) == "UYGUN"


def test_grouped_number_is_told(at):
    edit(at, axial="Kuvvet", axial_n="20.000")
    assert any("“20.000”, 20 olarak okundu" in m.value for m in at.markdown)


def test_save_and_open_again(at, downloads):  # noqa: F811
    choose(at, "uzar", BOLT)
    edit(at, hole_mm="13", safety_yield="1,15", project="Deneme: 1", thread_friction="0,1")
    raw, before = downloads["uzar.yaml"], (metrics(at), [c.value for c in at.code])
    assert raw.decode("utf-8").startswith("# Cıvata bağlantısı girdisi – arayüzden kaydedildi\n")
    choose(at, "kapak", BOLT)
    upload(at, raw, "Kayıt 1.yaml")
    assert (metrics(at), [c.value for c in at.code]) == before and downloads["Kayıt_1.yaml"] == raw
    assert widget(at, "project", BOLT).value == "Deneme: 1" and at.selectbox(key="civata_example").value is None


def test_files_opened_one_after_the_other(at):
    for name in ("G1", "sac", "S1", "B7", "uzar", "B12", "konsol", "contali", "B4", "kapak"):
        upload(at, dump(data_of(name)), f"{name}.yaml")
        assert not any("Girdi" in e.value or "Hesap" in e.value for e in at.error) and at.session_state["civata_stem"] == name


def test_unreadable_file(at):
    upload(at, b"bolted_joint: [5")
    assert at.error[0].value.startswith("Tasarım dosyası açılamadı. ") and "YAML" not in at.error[0].value and not at.metric
    edit(at, count="9")
    assert not at.error and verdict(at)
