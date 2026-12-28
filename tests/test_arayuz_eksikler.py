"""Arayüzün, hata eklenerek bulunan sınanmamış yerleri: alanların sekmesi ve açıklaması, sekmelerin içeriği, hatırlanan alanlar,
kaydedilen dosyanın yazımı, formdaki iletiler."""
import json
import re

import pytest
import yaml
from numpy.linalg import LinAlgError

import shaft_sizing.pipeline
from belt_sizing import form_data as kfd
from gear_sizing import form_data as gfd
from shaft_sizing import form_data as fd
from shaft_sizing.input_loader import InputError
from tests.arayuz_ornekleri import (
    BELT,
    GEAR,
    SHAFT,
    choose,
    downloads,  # noqa: F401
    fake_files,  # noqa: F401
    ok,
    put,
    quick,  # noqa: F401
    shown,
    start,
    texts,
    upload,
    widget,
)
from tests.kayis_ornekleri import case
from tests.test_selection import EXAMPLES

CONVEYOR = {SHAFT: "konveyor_giris.yaml", GEAR: "disli/konveyor_disli.yaml", BELT: "kayis/konveyor_kayis.yaml"}
KINDS = ("Dar V kayışı", "Düz kayış", "Dişli kayış")


def dump(data):
    return yaml.safe_dump(data, allow_unicode=True).encode("utf-8")


def fields_in(tab):
    """Sekmedeki alanların adları (sayfanın ön eki ve sıra eki olmadan)."""
    widgets = (*tab.text_input, *tab.selectbox, *tab.toggle)
    return {re.fullmatch(r"kayis_(.+)_\d+", w.key)[1] for w in widgets}


def tab(at, label, where=None):
    return next(t for t in (where or at.main).tabs if t.label == label)


# ------------------------------------------------------------------ kayış formu

LOAD = {"load", "power_kw", "speed_rpm", "factor", "driver", "machine", "hours_per_day"}
BELT_TAB = {
    "Dar V kayışı": {"profile", "small_diameter_mm", "size", "ratio", "belts", "max_belts", "center_distance_mm", "belt_length_mm"},
    "Düz kayış": {"small_diameter_mm", "thickness_mm", "size", "ratio", "center_distance_mm", "flat_width_mm", "material",
                  "friction", "crossed"},
    "Dişli kayış": {"pitch", "teeth", "ratio", "timing_width_mm", "center_distance_mm", "belt_teeth"}}
BODY = {f"{pulley}_{name}" for pulley in ("small", "large") for name in ("bore_mm", "keyway", "body", "hub_diameter_mm",
                                                                         "density_kg_m3")}
CAPTIONS = {"Dar V kayışı": ["Çaplar ve L etken ölçülerdir. a yazılırsa en yakın standart boy seçilir; L yazılırsa a ondan bulunur."],
            "Düz kayış": [], "Dişli kayış": ["a yazılırsa en yakın standart boy seçilir; zb yazılırsa a ondan bulunur."]}


@pytest.mark.parametrize("kind", KINDS)
def test_tab_and_note_of_every_belt_field(quick, kind):  # noqa: F811
    at = put(start(BELT), BELT, kind=kind)
    tabs = at.sidebar.tabs
    assert [t.label for t in tabs] == ["Yük", "Kayış ve kasnaklar", "Kasnak gövdesi", "Rapor"]
    assert [fields_in(t) for t in tabs] == [LOAD, BELT_TAB[kind], BODY, {"project", "author"}]
    timing = ["Tablodaki değer dişli kayışta 1,4 ile çarpılır."] if kind == "Dişli kayış" else []
    assert [[c.value for c in t.caption] for t in tabs] == [
        ["Küçük kasnak döndürür; güç, tork ve devir onundur.", *timing], CAPTIONS[kind],
        ["Otomatik: delikli kasnak, yer varsa perdeli yapılır. Delik yazılınca program o mile sığan kasnağı seçer."],
        ["PDF raporunun kapağında yazılır."]]
    # Kasnağın alanları kendi başlığının altında
    small, large = tabs[2].columns
    assert [box.markdown[0].value for box in (small, large)] == ["**Küçük kasnak**", "**Büyük kasnak**"]
    assert all(w.key.startswith("kayis_small_") for w in small.text_input) and all(
        w.key.startswith("kayis_large_") for w in large.text_input)


def test_reason_when_nothing_can_be_chosen(quick):  # noqa: F811
    at = upload(start(BELT), dump(case("V7")))
    assert [m.value for m in tab(at, "Özet").markdown] == [
        "**YETERSİZ gerekçesi**\n- Denenen kesit ve çapların hiçbiri uygun değil. Denemeler Seçim sekmesindedir."]


# ------------------------------------------------------------------ ortak parçalar

@pytest.mark.parametrize("page", [GEAR, BELT])
def test_notices_and_steps(quick, page):  # noqa: F811
    at = start(page)
    if page == GEAR:
        choose(at, "duz", GEAR)
    notices = tab(at, "Uyarılar")
    assert [i.value for i in notices.info] == ["Uyarı yok."] and not notices.warning
    steps = tab(at, "Hesap adımları").expander
    assert [e.proto.expanded for e in steps] == [True] + [False] * (len(steps) - 1)
    assert steps[0].label.startswith("1\\. ") and steps[-1].label == "Varsayımlar"
    assert all(len(e.code) == 1 for e in steps[:-1]) and not steps[-1].code
    lines = steps[-1].markdown[0].value.splitlines()
    assert len(lines) >= 3 and all(line.startswith("- ") for line in lines)


@pytest.mark.parametrize("page, bore, keyway, size", [(GEAR, "pinion_bore_mm", "pinion_keyway", "28"), (BELT, "large_bore_mm", "large_keyway", "50")])
def test_keyway_switch_is_remembered(quick, page, bore, keyway, size):  # noqa: F811
    """Kullanıcının çevirdiği anahtar, delik silinip yeniden yazılınca da öyle durur."""
    at = start(page)
    assert widget(at, keyway, page).value is True
    put(at, page, **{keyway: False})
    put(at, page, **{bore: ""})
    assert not shown(at, keyway, page)
    put(at, page, power_kw="9")                                   # arada başka bir alan değişse de
    put(at, page, **{bore: size})
    assert widget(at, keyway, page).value is False
    put(at, page, **{keyway: True, bore: "0"})
    put(at, page, **{bore: size})
    assert widget(at, keyway, page).value is True


def test_fields_of_a_kind_are_remembered(quick):  # noqa: F811
    at = start(BELT)
    typed = {"Dar V kayışı": {"profile": "SPA", "belts": "3", "belt_length_mm": "1500"},
             "Düz kayış": {"thickness_mm": "5", "material": "Pamuk", "friction": "0,31", "flat_width_mm": "125", "crossed": True},
             "Dişli kayış": {"pitch": "H", "teeth": "z1 ve z2", "z1": "19", "z2": "41", "timing_width_mm": "38,1", "belt_teeth": "90"}}
    for kind, fields in typed.items():
        put(at, BELT, kind=kind)
        put(at, BELT, **fields)
    for kind in (*KINDS, *KINDS):
        put(at, BELT, kind=kind)
        assert {field: widget(at, field, BELT).value for field in typed[kind]} == typed[kind]


# ------------------------------------------------------------------ kaydedilen dosya

SAVED = {GEAR: ("delikli", gfd), BELT: ("govdeli", kfd), SHAFT: ("tasarim_cad", fd)}


@pytest.mark.parametrize("page", SAVED)
def test_saved_file_is_readable(quick, downloads, page):  # noqa: F811
    """Türkçe harfler olduğu gibi, alanlar formdaki sırayla yazılır."""
    name, module = SAVED[page]
    at = put(start(page), page, author="Şükrü Çağdaş İğneoğlu", project="Öğütücü ıIğĞ")
    text = downloads[f"{name}.yaml"].decode("utf-8")
    assert "Şükrü Çağdaş İğneoğlu" in text and "Öğütücü ıIğĞ" in text and "\\u" not in text and "\\x" not in text
    data = module.form_to_data(module.form_from_data(yaml.safe_load(text)))
    assert list(yaml.safe_load(text)) == list(data)
    block = next(iter(data)) if page != SHAFT else None
    written = yaml.safe_load(text)[block] if block else yaml.safe_load(text)
    assert list(written) == list(data[block] if block else data) and list(written) != sorted(written)
    order = [text.index(f"{field}:") for field in written]
    assert order == sorted(order) and not at.error


def test_order_of_the_fields_in_the_file():
    form = kfd.form_from_data(case("govdeli"))
    keys = re.findall(r"^  (\w+):", kfd.dump_yaml(kfd.form_to_data(form)).decode("utf-8"), re.M)
    assert keys == ["type", "power_kw", "speed_rpm", "ratio", "service", "pulleys"]


@pytest.mark.parametrize("read", [gfd.form_from_data, kfd.form_from_data])
def test_file_with_only_elements_is_a_shaft_design(read):
    with pytest.raises(InputError) as info:
        read({"elements": []})
    assert str(info.value) == "Bu bir mil tasarımı; Mil sayfasında açın."


# ------------------------------------------------------------------ sayfada görünen ileti

@pytest.mark.parametrize("page, field, text, wanted", [
    (SHAFT, "power_kw", "0", "Güç sıfırdan büyük olmalı (girilen: 0)."),
    (GEAR, "wheel_bore_mm", "-5", "Göbek deliği (çark) en az 0 olmalı (girilen: -5)."),
    (BELT, "small_bore_mm", "-5", "Göbek deliği (küçük kasnak) en az 0 olmalı (girilen: -5).")])
def test_message_on_the_page(quick, page, field, text, wanted):  # noqa: F811
    at = put(start(page), page, **{field: text})
    assert [e.value for e in at.error] == [f"Girdi hatası: {wanted}"]


@pytest.mark.parametrize("page, data, wanted", [
    (SHAFT, {"power_input": 5}, "Gücü mile veren eleman ('power_input') 1 ya da 2 olmalı (girilen: 5)."),
    (GEAR, {"gear_pair": {"quality": 3}}, "Kalite ('gear_pair.quality') 4…12 arasında bir tam sayı olmalı (girilen: 3)."),
    (BELT, {"belt_drive": {"speed_rpm": "hızlı"}}, "'belt_drive.speed_rpm' bir sayı olmalı (girilen: 'hızlı').")])
def test_opened_file_keeps_the_field_names(quick, page, data, wanted):  # noqa: F811
    """Dosyada düzeltilecek yer, dosyadaki adıyla yazılır."""
    example = yaml.safe_load((EXAMPLES / CONVEYOR[page]).read_text(encoding="utf-8"))
    for name, value in data.items():
        example[name] = example[name] | value if isinstance(value, dict) else value
    at = upload(start(page), dump(example))
    assert at.error[0].value == f"Tasarım dosyası açılamadı. {wanted}"


def test_message_names_the_element_on_the_page(quick):  # noqa: F811
    """Dosyadaki tek feder 2. elemanındır."""
    example = yaml.safe_load((EXAMPLES / "siki_gecme.yaml").read_text(encoding="utf-8"))
    example["keys"][0]["hub_width_mm"] = 0
    at = upload(start(), dump(example))
    assert [e.value for e in at.error] == ["Girdi hatası: Göbek genişliği (2. feder) sıfırdan büyük olmalı (girilen: 0)."]


def test_message_of_the_library_is_not_shown(quick, monkeypatch):  # noqa: F811
    """Matris kütüphanesinin İngilizce iletisi girdi hatası diye yazılmaz."""
    def broken(self):
        raise LinAlgError("Matrix is not positive definite")
    at = start()
    monkeypatch.setattr(shaft_sizing.pipeline.Analysis, "run", broken)
    widget(at, "power_kw", SHAFT).set_value("6")
    ok(at.run())
    assert "Matrix" not in " ".join(texts(at)) and at.error[0].value.startswith("Hesap beklenmeyen bir hatayla durdu")


def test_part_list_columns(quick):  # noqa: F811
    """Dar ekranda da kesilmeyen sütun genişlikleri; "Durum" kalan yeri alır."""
    at = start()
    frame = tab(at, "Parça listesi").dataframe[0]
    columns = json.loads(frame.proto.columns)
    assert {name: spec["width"] for name, spec in columns.items() if spec.get("width")} == {
        "Konum": 60, "Parça": 72, "Ölçü [mm]": 74, "Değerler": 270, "Montaj": 64}
