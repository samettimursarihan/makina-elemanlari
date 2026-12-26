"""Kayış hesabının sonucunun mil formuna yazılması: değerler, alanlar, kuvvetler, etki-tepki."""
import copy
import random

import pytest
import yaml

from belt_sizing.design import design_belt
from belt_sizing.input_loader import parse_belt_input
from belt_sizing.report import shaft_inputs
from belt_sizing.transfer import ASSUMPTION, preview_text, shaft_values, transfer_text
from gear_sizing.transfer import shaft_values as gear_values
from shaft_sizing import form_data as fd
from shaft_sizing.calculations import build_loads, torque_from_power
from shaft_sizing.form_common import DRIVES, power_slot
from shaft_sizing.form_data import parse_number
from shaft_sizing.input_loader import parse_input
from shaft_sizing.pipeline import Analysis
from tests.disli_ornekleri import design as gear_design
from tests.disli_ornekleri import example as gear_example
from tests.kayis_ornekleri import BODY_CASES, CASES, EXAMPLE_NAMES, EXAMPLES, belt, case, design, example

NAMES = ("power_kw", "speed_rpm", "diameter_mm", "force_factor", "mass_kg")
VALUES = {
    ("govdeli", 0): (11, 1450, 112, 2.13695, 3.399), ("govdeli", 1): (11, 580, 280, 2.13695, 10.89),
    ("v_secili", 0): (30, 1470, 200, 2.42557, 16.7), ("v_secili", 1): (30, 588, 500, 2.42557, 111.1),
    ("duz", 0): (18.5, 970, 250, 2.74678, 70.69), ("duz", 1): (18.5, 340.5839, 710, 2.73902, 570.1),
    ("disli_kayis", 0): (4, 1450, 72.7656, 1.68, 1.509), ("disli_kayis", 1): (4, 725, 145.5313, 1.68, 6.495),
    ("F2", 0): (13.6659, 1450, 180, 2.60764, 20.52), ("F2", 1): (13.6659, 519.738, 500, 2.59634, 158.3),
    ("K4", 0): (1.5, 1450, 63, 1.7583, None), ("K4", 1): (1.5, 730.8, 125, 1.7583, 1.464),
}
LOW_K = belt("type: flat, power_kw: 48.1, speed_rpm: 359, service_factor: 1.4, small_diameter_mm: 160, ratio: 1, "
             "material: Kauçuk-pamuk, thickness_mm: 6, crossed: true, center_distance_mm: 265, width_mm: 16")
SOLVED = [name for name in (*EXAMPLE_NAMES, *CASES, *BODY_CASES) if name != "V7"]


def shaft_form(name="tasarim_cad"):
    return fd.form_from_data(yaml.safe_load((EXAMPLES.parent / f"{name}.yaml").read_text(encoding="utf-8")))


def values_of(name, i):
    return shaft_values(design(case(name)), i)


# ------------------------------------------------------------------ değerler

@pytest.mark.parametrize("name, i", VALUES)
def test_shaft_values(name, i):
    assert values_of(name, i) == dict(zip(NAMES, VALUES[name, i]))


def test_force_factor_below_one_is_raised_to_one():
    found = design(LOW_K)
    assert found.result.force_factor == pytest.approx((1.91189, 0.63785), rel=1e-5)
    assert [shaft_values(found, i)["force_factor"] for i in (0, 1)] == [1.91189, 1]


@pytest.mark.parametrize("name", SOLVED)
def test_values_of_the_report(name):
    """Rapordaki "Mil hesabına" tablosu ile aktarılan sayılar aynıdır."""
    found = design(case(name))
    rows = dict(shaft_inputs(found.inp, found.result))
    for i in (0, 1):
        values = shaft_values(found, i)
        for field in NAMES[:3]:
            assert values[field] == parse_number(rows[field][i], ""), field
        assert values["force_factor"] == max(1, parse_number(rows["force_factor"][i], ""))


# ------------------------------------------------------------------ mil formu

WRITTEN = [{"element1", "gear_key_name", "gear_press_name", "gear_spline_name", "pulley_diameter_mm", "force_factor"},
           {"element2", "coupling_key_name", "coupling_press_name", "coupling_spline_name", "pulley_diameter_mm_2",
            "force_factor_2"}]


@pytest.mark.parametrize("source", ["tasarim_cad", "tasarim_rijitlik", "ara_mil", "kasnak_disli", "siki_gecme", "kamali_mil"])
@pytest.mark.parametrize("slot", [0, 1])
@pytest.mark.parametrize("i", [0, 1])
def test_place_pulley(source, slot, i):
    form = shaft_form(source) | {fd.element_field(slot, "pull_angle_deg"): "135", "rotation": "Saat yönünün tersi"}
    before, values = copy.deepcopy(form), values_of("govdeli", i)
    new = fd.place_pulley(form, slot, values, DRIVES[i])
    assert form == before
    assert new[f"element{slot + 1}"] == "Kasnak" and (new["power_kw"], new["speed_rpm"]) == (11, values["speed_rpm"])
    assert [new[fd.element_field(slot, n)] for n in NAMES[2:4]] == [values[n] for n in NAMES[2:4]]
    assert new[fd.element_field(slot, "pull_angle_deg")] == "135" and new[fd.MASS_SLOTS[slot]] == values["mass_kg"]
    assert new["power_input"] == f"{(slot if i else 1 - slot) + 1}. eleman"          # büyük kasnak verir, küçük alır
    allowed = WRITTEN[slot] | {"power_kw", "speed_rpm", "power_input", fd.MASS_SLOTS[slot]}
    other = {f for f in WRITTEN[1 - slot] if f.endswith("_name")}            # iki kasnakta adlara "1." ve "2." eklenir
    assert {f for f in new if new[f] != form[f]} <= allowed | other and set(new) == set(form)


def test_mass_field_stays_when_there_is_no_mass():
    form = shaft_form() | {"gear_mass_kg": "3,5"}
    new = fd.place_pulley(form, 0, values_of("K4", 0), False)
    assert new["gear_mass_kg"] == "3,5" and new["coupling_mass_kg"] == form["coupling_mass_kg"]


def test_names_follow_the_kind():
    """Adı değiştirilmemiş bağlantı yeni türün adını alır, kullanıcının verdiği ad durur."""
    form = shaft_form() | {"coupling_key_name": "Benim federim"}
    assert form["gear_key_name"] == "Dişli federi"
    assert fd.place_pulley(form, 0, values_of("govdeli", 0), False)["gear_key_name"] == "Kasnak federi"
    assert fd.place_pulley(form, 1, values_of("govdeli", 1), True)["coupling_key_name"] == "Benim federim"


def test_tables_are_copied():
    form = shaft_form()
    new = fd.place_pulley(form, 1, values_of("govdeli", 1), True)
    new["steps"][0]["diameter_mm"] = 99
    assert form["steps"][0]["diameter_mm"] != 99


# ------------------------------------------------------------------ kuvvetler

def random_belts(count, seed):
    """Üç türden, hesabı yapılabilen rastgele tasarımlar."""
    rng, found = random.Random(seed), 0
    while found < count:
        kind = ("flat", "v", "timing")[found % 3]
        data = {"type": kind, "speed_rpm": round(rng.uniform(150, 3000)), "service_factor": round(rng.uniform(1, 2), 2)}
        if rng.random() < 0.3:
            data["torque_nm"] = round(rng.uniform(5, 300), 1)
        else:
            data["power_kw"] = round(rng.uniform(0.3, 30), 2)
        data["ratio"] = round(rng.uniform(1, 5), 2)
        if kind == "flat":
            data |= {"small_diameter_mm": rng.choice([100, 160, 224, 315]), "material": rng.choice(["Kösele HG", "Pamuk", "Kauçuk-pamuk"]),
                     "thickness_mm": rng.choice([3, 4, 6]), "crossed": rng.random() < 0.3}
        try:
            result = design_belt(parse_belt_input({"belt_drive": data}))
        except ValueError:
            continue
        if result.result is not None:
            found += 1
            yield result


def force_on_the_shaft(form, slot):
    shaft = parse_input(fd.form_to_data(form))
    forces, _ = build_loads(shaft, torque_from_power(shaft.power, shaft.omega))
    force = next(f for f in forces if f.x == shaft.elements[slot].x)
    return force.fy, force.fz


def test_shaft_program_finds_the_same_force():
    base, rng, checked, kinds = shaft_form(), random.Random(7), 0, set()
    for found in random_belts(45, seed=11):
        for i in (0, 1):
            if found.result.force_factor[i] < 1:
                continue
            slot = rng.randint(0, 1)
            fy, fz = force_on_the_shaft(fd.place_pulley(base, slot, shaft_values(found, i), DRIVES[i]), slot)
            assert (fy ** 2 + fz ** 2) ** 0.5 == pytest.approx(found.result.shaft_force, rel=1e-5)
            checked += 1
            kinds.add(found.inp.type)
    assert checked > 80 and len(kinds) == 3


def test_action_and_reaction():
    """Küçük kasnak bir mile, büyük kasnak başka bir mile aktarılır; kayış iki kasnağı birbirine doğru çeker."""
    base, rng = shaft_form(), random.Random(5)
    for found in random_belts(30, seed=23):
        angle, total = rng.randint(0, 179), [0.0, 0.0]
        if min(found.result.force_factor) < 1:
            continue
        for i in (0, 1):
            slot = rng.randint(0, 1)
            form = fd.place_pulley(base, slot, shaft_values(found, i), DRIVES[i])
            form[fd.element_field(slot, "pull_angle_deg")] = float(angle + 180 * i)
            total = [a + b for a, b in zip(total, force_on_the_shaft(form, slot))]
        assert max(map(abs, total)) <= 1e-5 * found.result.shaft_force


# ------------------------------------------------------------------ metinler

def test_text_after_the_transfer():
    values = values_of("govdeli", 0)
    assert transfer_text(shaft_form(), values, 0, 0) == (
        "Küçük kasnak 1. elemana yazıldı: kasnak çapı 112 mm, mil kuvveti katsayısı k = 2,13695, kütle 3,399 kg; güç girişi "
        "2. eleman. Milin gücü 5 → 11 kW, devri 1000 → 1450 d/dk oldu. Elemanın yeri, kayışın çekme yönü, dönüş yönü ve "
        "bağlantısı değişmedi, denetleyin. k, işletme faktörü C'yi içerir; gücü ayrıca C ile çarpmayın.")
    assert ASSUMPTION == ("Küçük kasnağın büyüğünü döndürdüğü kabul edilir: küçük kasnak gücü milinden alır, büyük kasnak kendi "
                          "miline verir. Güç girişi buna göre seçilir.")


def test_text_without_mass():
    values = values_of("K4", 0)
    text = transfer_text(shaft_form(), values, 0, 0)
    assert " Kasnağın kütlesi hesaplanamadı, kütle alanı değişmedi. Elemanın yeri" in text and "kg" not in text
    assert "Kütle hesaplanamadığı için yazılmaz" in preview_text(values, 0, 0)


def test_preview_tells_the_same_power_input():
    values = values_of("govdeli", 1)
    assert preview_text(values, 1, 1) == ("Yazılacaklar: 2. eleman Kasnak; kasnak çapı 280 mm, mil kuvveti katsayısı k = "
                                          "2,13695, kütle 10,89 kg; güç 11 kW, devir 580 d/dk; güç girişi 2. eleman.")
    for i in (0, 1):
        for slot in (0, 1):
            name = fd.place_pulley(shaft_form(), slot, values_of("duz", i), DRIVES[i])["power_input"]
            assert name == f"{power_slot(i, slot) + 1}. eleman" and f"güç girişi {name}" in preview_text(values_of("duz", i), i, slot)


# ------------------------------------------------------------------ mil hesabının sonucu

def shaft_result(form):
    a = Analysis(parse_input(fd.form_to_data(form)))
    lowest = min(s.governing.stress.safety_fatigue for s in a.fres.sections if not s.unloaded)
    return (round(a.res.min_diameter * 1e3, 2), round(lowest, 3), [b.selected.name if b.selected else None for b in a.sres.bearings],
            a.overall)


@pytest.mark.parametrize("name, i, slot, wanted, power_input, mass", [
    ("govdeli", 0, 0, (21.89, 2.292, ["6305", "6305"], "UYGUN"), "2. eleman", 3.399),
    ("govdeli", 1, 1, (26.91, 0.954, ["6305", None], "YETERSİZ"), "2. eleman", 10.89),
    ("duz", 1, 0, (32.38, 1.313, ["6305", "6305"], "YETERSİZ"), "1. eleman", 570.1)])
def test_result_of_the_shaft(name, i, slot, wanted, power_input, mass):
    form = fd.place_pulley(shaft_form(), slot, values_of(name, i), DRIVES[i])
    assert shaft_result(form) == wanted
    assert form["power_input"] == power_input and form[fd.MASS_SLOTS[slot]] == mass


def test_countershaft():
    """Dişlinin çarkı mili döndürür, küçük kasnak gücü ondan alır."""
    form = fd.place_gear(shaft_form(), 0, gear_values(gear_design(gear_example("delikli")), 1), True)
    values = values_of("govdeli", 0)
    new = fd.place_pulley(form, 1, values, False)
    assert new["power_input"] == "1. eleman" and (new["element1"], new["element2"]) == ("Dişli", "Kasnak")
    assert "gücü 11 kW, devri 350,7692 → 1450 d/dk" in transfer_text(form, values, 0, 1)
    assert example("govdeli")["belt_drive"]["power_kw"] == 11
