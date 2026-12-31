"""Dört sayfa arasında geçiş ve kayış sonucunun mile aktarılması."""
from pathlib import Path

import pytest
import yaml

from tests.arayuz_ornekleri import (
    BELT,
    BOLT,
    GEAR,
    PREFIX,
    SHAFT,
    choose,
    downloads,  # noqa: F401
    fake_files,  # noqa: F401
    file_names,
    go,
    metrics,
    ok,
    press,
    put,
    quick,  # noqa: F401
    start,
    texts,
    upload,
    verdict,
    widget,
)
from tests.kayis_ornekleri import EXAMPLES, case
from tests.test_arayuz_sayfalar import UNDO, has_undo, notes, shaft_metrics
from tests.test_arayuz_sayfalar import send as send_gear

FILES = {SHAFT: EXAMPLES.parent / "tasarim_cad.yaml", GEAR: EXAMPLES.parent / "disli" / "duz.yaml", BELT: EXAMPLES / "duz.yaml",
         BOLT: EXAMPLES.parent / "civata" / "konsol.yaml"}
MESSAGES = {SHAFT: "Bu bir mil tasarımı; Mil sayfasında açın.", GEAR: "Bu bir dişli tasarımı; Dişli çifti sayfasında açın.",
            BELT: "Bu bir kayış-kasnak tasarımı; Kayış-kasnak sayfasında açın.",
            BOLT: "Bu bir cıvata bağlantısı tasarımı; Cıvata bağlantısı sayfasında açın."}
START = ("16,54 mm", "6,295", "6005 / 6005", "UYGUN")


def send(at, pulley="Küçük kasnak", slot="1. eleman"):
    at.selectbox(key="kayis_transfer_pulley").set_value(pulley)
    at.selectbox(key="kayis_transfer_slot").set_value(slot)
    ok(at.run())
    return press(at, "kayis_send")


def fields_of(at, *fields):
    return [widget(at, field, SHAFT).value for field in fields]


# ------------------------------------------------------------------ geçiş

def test_every_page_keeps_what_was_typed(quick):  # noqa: F811
    at = start()
    put(at, SHAFT, project="Mil 7", locating="B")
    put(go(at, GEAR), GEAR, author="Ad", pinion_hand="Sol")
    go(at, BELT)
    put(at, BELT, kind="Düz kayış", material="Pamuk", thickness_mm="5", small_diameter_mm="160", crossed=True, small_bore_mm="30")
    at.selectbox(key="kayis_transfer_pulley").set_value("Büyük kasnak")
    at.selectbox(key="kayis_transfer_slot").set_value("2. eleman")
    ok(at.run())
    put(at, BELT, power_kw="8o")
    put(go(at, BOLT), BOLT, size="M12", hole_mm="13", grade="10.9", axial="Kuvvet", axial_n="9o", author="Ben")
    for page in (SHAFT, GEAR, BOLT, BELT):
        go(at, page)
    wanted = {"kind": "Düz kayış", "material": "Pamuk", "thickness_mm": "5", "crossed": True, "small_bore_mm": "30", "power_kw": "8o"}
    assert {f: widget(at, f, BELT).value for f in wanted} == wanted and "“8o” bir sayı değil" in at.error[0].value
    put(at, BELT, power_kw="11")
    assert at.selectbox(key="kayis_transfer_pulley").value == "Büyük kasnak"
    assert at.selectbox(key="kayis_transfer_slot").value == "2. eleman"
    put(at, BELT, kind="Dar V kayışı")                              # gizliyken de saklandı
    assert widget(at, "profile", BELT).value == "Program seçsin" and widget(at, "small_diameter_mm", BELT).value == "160"
    assert fields_of(go(at, SHAFT), "project", "locating") == ["Mil 7", "B"]
    assert [widget(go(at, GEAR), f).value for f in ("author", "pinion_hand")] == ["Ad", "Sol"]
    go(at, BOLT)
    wanted = {"size": "M12", "hole_mm": "13", "grade": "10.9", "axial": "Kuvvet", "axial_n": "9o", "author": "Ben"}
    assert {f: widget(at, f, BOLT).value for f in wanted} == wanted and "“9o” bir sayı değil" in at.error[0].value
    put(at, BOLT, axial="Basınç ve çap")                            # gizliyken de saklandı
    assert widget(at, "pressure_bar", BOLT).value == "10" and not at.error


def test_text_typed_just_before_leaving(quick):  # noqa: F811
    at = start(BELT)
    widget(at, "power_kw", BELT).set_value("7,5")
    go(at, SHAFT)
    assert widget(go(at, BELT), "power_kw", BELT).value == "7,5"
    widget(go(at, BOLT), "count", BOLT).set_value("9")
    go(at, BELT)
    assert widget(go(at, BOLT), "count", BOLT).value == "9"


def test_results_and_files_stay(quick, fake_files):  # noqa: F811
    at, before = start(), {}
    for page in (SHAFT, GEAR, BELT):
        press(go(at, page), f"{PREFIX[page]}make_both")
    press(go(at, BOLT), "civata_make_pdf")
    before = {page: file_names(at, page) for page in PREFIX}
    assert before[BELT] == ["govdeli_kasnak.step", "govdeli_kayis_rapor.pdf", "govdeli_sehim.png"] and all(map(len, before.values()))
    assert before[BOLT] == ["kapak_civata_rapor.pdf", "kapak_sehim.png"]
    for page in (SHAFT, BELT, BOLT, GEAR, BELT, BOLT):
        go(at, page)
        kinds = {"pdf"} if page == BOLT else {"step", "pdf"}
        assert len(at.get("download_button")) == 1 + len(kinds) and at.session_state[f"{PREFIX[page]}files"].keys() == kinds
    go(at, BELT)
    assert quick == ["mil", "disli", "kayis", "civata"] and {page: file_names(at, page) for page in PREFIX} == before
    # Bir sayfanın girdisi değişince yalnız onun dosyaları silinir
    put(at, BELT, power_kw="12")
    assert file_names(at, BELT) == ["govdeli_sehim.png"] and [file_names(at, p) for p in (SHAFT, GEAR)] == [before[SHAFT], before[GEAR]]
    put(go(at, SHAFT), SHAFT, power_kw="8o")
    assert file_names(at, SHAFT) == [] and file_names(at, GEAR) == before[GEAR] and file_names(at, BELT) == ["govdeli_sehim.png"]
    assert file_names(at, BOLT) == before[BOLT]
    put(go(at, BOLT), BOLT, count="9")
    assert file_names(at, BOLT) == ["kapak_sehim.png"] and file_names(at, GEAR) == before[GEAR]
    assert {p.name for p in Path(at.session_state["tmp"].name).iterdir()} <= {"mil", "disli", "kayis", "civata"}


@pytest.mark.parametrize("page, other", [(page, other) for page in PREFIX for other in PREFIX if page != other])
def test_design_of_another_page(quick, page, other):  # noqa: F811
    at, raw = start(page), FILES[other].read_bytes()
    upload(at, raw)
    assert at.error[0].value == f"Tasarım dosyası açılamadı. {MESSAGES[other]}" and "python" not in " ".join(texts(at))
    assert not at.metric
    go(at, other)
    assert upload(at, raw) and not at.error and at.metric
    assert not go(at, page).error and verdict(at) == "UYGUN"         # dönüşte eski hata yok


# ------------------------------------------------------------------ aktarma

SMALL = ("Küçük kasnak 1. elemana yazıldı: kasnak çapı 112 mm, mil kuvveti katsayısı k = 2,13695, kütle 3,399 kg; güç girişi "
         "2. eleman. Milin gücü 5 → 11 kW, devri 1000 → 1450 d/dk oldu. Elemanın yeri, kayışın çekme yönü, dönüş yönü ve "
         "bağlantısı değişmedi, denetleyin. k, işletme faktörü C'yi içerir; gücü ayrıca C ile çarpmayın.")


def test_small_pulley_to_the_first_element(quick):  # noqa: F811
    at = start()
    assert shaft_metrics(at) == START
    send(go(at, BELT))
    assert at.title[0].value == "Mil boyutlandırma" and notes(at) == [SMALL]
    assert shaft_metrics(at) == ("21,89 mm", "2,292", "6305 / 6305", "UYGUN")
    assert fields_of(at, "element1", "element2", "power_input", "pulley_diameter_mm", "force_factor", "gear_mass_kg", "power_kw",
                     "speed_rpm") == ["Kasnak", "Kaplin", "2. eleman", "112", "2,13695", "3,399", "11", "1450"]
    press(at, UNDO)
    assert shaft_metrics(at) == START and not notes(at) and not has_undo(at)
    assert fields_of(at, "element1", "power_kw") == ["Dişli", "5"]


@pytest.mark.parametrize("name, pulley, slot, result, power_input, mass", [
    ("govdeli", "Büyük kasnak", "2. eleman", ("26,91 mm", "0,954", "6305 / yok", "YETERSİZ"), "2. eleman", ("coupling_mass_kg", "10,89")),
    ("duz", "Büyük kasnak", "1. eleman", ("32,38 mm", "1,313", "6305 / 6305", "YETERSİZ"), "1. eleman", ("gear_mass_kg", "570,1"))])
def test_from_a_fresh_session(quick, name, pulley, slot, result, power_input, mass):  # noqa: F811
    """Doğrudan kayış sayfasından girilince aktarma varsayılan mil örneği üzerine yapılır."""
    at = start(BELT)
    if name != "govdeli":
        choose(at, name, BELT)
    send(at, pulley, slot)
    assert shaft_metrics(at) == result and fields_of(at, "power_input", mass[0]) == [power_input, mass[1]] and len(notes(at)) == 1


def test_countershaft(quick):  # noqa: F811
    """Dişlinin çarkı 1. elemana, ardından küçük kasnak 2. elemana."""
    at = send_gear(start(GEAR), "Çark", "1. eleman")
    send(go(at, BELT), "Küçük kasnak", "2. eleman")
    assert fields_of(at, "power_input", "element1", "element2") == ["1. eleman", "Dişli", "Kasnak"]
    assert "gücü 11 kW, devri 350,7692 → 1450 d/dk" in notes(at)[0]
    press(at, UNDO)                                                   # yalnız son aktarma geri alınır
    assert fields_of(at, "element1", "speed_rpm") == ["Dişli", "350,7692"]


def test_transfer_starts_from_the_last_typed_form(quick):  # noqa: F811
    at = start()
    put(at, SHAFT, project="Benim milim", coupling_x_mm="250", power_kw="8o")
    send(go(at, BELT))
    assert fields_of(at, "project", "coupling_x_mm") == ["Benim milim", "250"]
    assert "Milin gücü 11 kW, devri 1000 → 1450 d/dk oldu" in notes(at)[0]
    press(at, UNDO)
    assert fields_of(at, "power_kw", "coupling_x_mm") == ["8o", "250"]


@pytest.mark.parametrize("change", [lambda at: put(at, SHAFT, life_hours="10000"), lambda at: choose(at, "ara_mil", SHAFT),
                                    lambda at: upload(at, FILES[SHAFT].read_bytes())], ids=["alan", "örnek", "dosya"])
def test_note_goes_away_with_the_first_change(quick, change):  # noqa: F811
    at = send(start(BELT))
    go(go(at, BELT), SHAFT)                                           # sayfa değiştirmek düzenleme değildir
    assert notes(at) and has_undo(at)
    change(at)
    assert not notes(at) and not has_undo(at)


def test_pulley_without_mass(quick):  # noqa: F811
    at = start()
    put(at, SHAFT, stiffness_on=True, gear_mass_kg="3,5", coupling_mass_kg="1")
    upload(go(at, BELT), yaml.safe_dump(case("K4"), allow_unicode=True).encode("utf-8"))
    assert any("Kütle hesaplanamadığı için yazılmaz" in c.value for c in at.caption)
    send(at)
    assert "Kasnağın kütlesi hesaplanamadı, kütle alanı değişmedi." in notes(at)[0]
    assert fields_of(at, "gear_mass_kg", "coupling_mass_kg") == ["3,5", "1"]


def test_belt_page_is_not_changed_by_the_transfer(quick, downloads):  # noqa: F811
    at = start(BELT)
    put(at, BELT, power_kw="12")
    send(at)
    go(at, BELT)
    assert widget(at, "power_kw", BELT).value == "12" and yaml.safe_load(downloads["govdeli.yaml"])["belt_drive"]["power_kw"] == 12
    assert metrics(at)["Kayış sayısı z"]
