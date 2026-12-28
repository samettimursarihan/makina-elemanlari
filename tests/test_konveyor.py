"""Uçtan uca örnek: konveyör tahriki. Dört tasarımın sonucu ve birbirine bağlantısı. Beklenen değerler ayrı bir
programla hesaplandı; yazıldıkları basamağa kadar karşılaştırılır."""
import copy
from functools import cache

import pytest
import yaml

from belt_sizing.design import design_belt
from belt_sizing.input_loader import load_belt_input
from belt_sizing.transfer import shaft_values as pulley_values
from gear_sizing.design import design_pair
from gear_sizing.input_loader import load_gear_input
from gear_sizing.transfer import shaft_values as gear_values
from shaft_sizing import form_data as fd
from shaft_sizing.cad_checks import KIND_NOTE, KIND_WARNING
from shaft_sizing.calculations import build_loads, torque_from_power
from shaft_sizing.form_common import DRIVES
from shaft_sizing.input_loader import load_input
from shaft_sizing.pipeline import Analysis
from tests.test_selection import EXAMPLES

SMALL, LARGE = PINION, WHEEL = 0, 1          # kayışın ve dişli çiftinin iki parçası
FIRST, SECOND = 0, 1                         # mildeki eleman


@cache
def belt():
    return design_belt(load_belt_input(EXAMPLES / "kayis" / "konveyor_kayis.yaml"))


@cache
def gears():
    return design_pair(load_gear_input(EXAMPLES / "disli" / "konveyor_disli.yaml"))


@cache
def shaft(name) -> Analysis:
    return Analysis(load_input(EXAMPLES / f"konveyor_{name}.yaml")).run()


def shaft_form(name):
    return fd.form_from_data(yaml.safe_load((EXAMPLES / f"konveyor_{name}.yaml").read_text(encoding="utf-8")))


def check(value, expected: str):
    """Değer, beklenenin yazıldığı basamağa yuvarlanınca aynı çıkar."""
    digits = len(expected.partition(".")[2])
    assert f"{value:.{digits}f}" == expected


def check_all(pairs):
    for value, expected in pairs:
        check(value, expected)


# ------------------------------------------------------------------ sonuçlar

def test_belt():
    d, r = belt(), belt().result
    assert (d.status, len(d.candidates), r.size, r.belts, r.diameter, r.length) == ("UYGUN", 6, "SPZ", 2, (112, 280), 1400)
    check_all([(r.center_distance, "382.872"), (r.rpm[0], "1450"), (r.rpm[1], "580"), (r.torque[0] / 1e3, "26.34"),
               (r.torque[1] / 1e3, "65.86"), (r.shaft_force, "1005.24"), (r.force_factor[0], "2.13695"),
               (r.force_factor[1], "2.13695"), (r.capacity, "5.809"), (r.design_power, "5.200"),
               (r.bodies[0].mass, "1.209"), (r.bodies[1].mass, "4.305")])
    assert r.capacity >= r.design_power and r.notices == () and all(b.web is not None for b in r.bodies)


def test_belt_input():
    """Oran 2,4 yazılsa da aynı kasnaklar seçilir; bu yüzden girilen değerler ayrıca karşılaştırılır."""
    inp = belt().inp
    assert (inp.power_kw, inp.speed_rpm, inp.ratio, inp.max_belts, inp.service) == (
        4, 1450, 2.5, 2, ("normal kalkış", "ağır", 16)) and inp.pulleys.bore == (28, 25)


def test_gears():
    d, r = gears(), gears().result
    assert d.status == "UYGUN" and r.notices == ()
    check_all([(r.x[0], "0.4666"), (r.x[1], "0.4039"), (r.dw[0], "50.000"), (r.dw[1], "200.000"),
               (r.s_f[0], "4.225"), (r.s_f[1], "4.184"), (r.s_h[0], "1.861"), (r.s_h[1], "1.861"),
               (r.speed_rpm[0], "580"), (r.speed_rpm[1], "145"), (r.torque / 1e3, "65.86"), (r.torque_wheel / 1e3, "263.43"),
               (r.mass[0], "0.4789"), (r.mass[1], "9.068")])


SHAFTS = {
    "giris": dict(d_min="17.22", moment="60.11", reactions=("2650.9", "1328.8"), fatigue=("Pinyon feder yuvası", "2.320"),
                  yielding="6.081", bearings=("6306", "6005"), life=("35972", "20638"),
                  keys=[("8", "7", "20", "B"), ("8", "7", "28", "A")], deflection="24.07", critical="34185",
                  twist=("0.0141", "0.0212")),
    "cikis": dict(d_min="24.58", moment="85.11", reactions=("1338.4", "1891.2"), fatigue=("Çark feder yuvası", "11.913"),
                  yielding="6.181", bearings=("6008", "6008"), life=("270373", "61610"),
                  keys=[("14", "9", "36", "B"), ("10", "8", "70", "A")], deflection="2.65", critical="53430",
                  twist=("0.0143", "0.0221")),
}


@pytest.mark.parametrize("name", SHAFTS)
def test_shaft(name):
    a, expected = shaft(name), SHAFTS[name]
    assert a.overall == "UYGUN"
    check_all([(a.res.min_diameter * 1e3, expected["d_min"]), (a.res.max_moment, expected["moment"])])
    lowest = a.lowest_fatigue()
    assert lowest.section.name == expected["fatigue"][0]
    check(lowest.governing.stress.safety_fatigue, expected["fatigue"][1])
    check(min(side.stress.safety_yield for s in a.fres.sections for side in s.sides if side.stress is not None), expected["yielding"])
    for bearing, force, designation, life in zip(a.sres.bearings, expected["reactions"], expected["bearings"], expected["life"],
                                                 strict=True):
        assert bearing.selected.name == designation
        check_all([(bearing.force, force), (bearing.life_hours, life)])
    assert [(f"{k.size.b * 1e3:g}", f"{k.size.h * 1e3:g}", f"{k.length * 1e3:g}", k.spec.form)
            for k in a.sres.keys] == expected["keys"]
    assert [n.kind for n in a.notices()] == [KIND_NOTE, KIND_WARNING]
    warning = a.notices()[1].text
    assert warning.startswith("Burulma: ortalama {}, en büyük {} rad/m".format(*(t.replace(".", ",") for t in expected["twist"])))


@pytest.mark.parametrize("name", SHAFTS)
def test_stiffness(name):
    stiff, expected = shaft(name).stiff, SHAFTS[name]
    check_all([(stiff.y_max.value * 1e6, expected["deflection"]), (stiff.critical[0].speed, expected["critical"])])


# ------------------------------------------------------------------ zincir

@pytest.mark.parametrize("name, place, slot, values, drives", [
    ("giris", fd.place_pulley, FIRST, lambda: pulley_values(belt(), LARGE), DRIVES[LARGE]),
    ("giris", fd.place_gear, SECOND, lambda: gear_values(gears(), PINION), DRIVES[PINION]),
    ("cikis", fd.place_gear, FIRST, lambda: gear_values(gears(), WHEEL), DRIVES[WHEEL])],
    ids=["büyük kasnak", "pinyon", "çark"])
def test_transfer_changes_nothing(name, place, slot, values, drives):
    """Mil dosyasında önceki adımların sonucu yazılıdır; bir dosya değişip öteki unutulursa burası kırılır."""
    form = shaft_form(name)
    before = copy.deepcopy(form)
    assert place(form, slot, values(), drives) == before


def force_on(name, slot):
    inp = shaft(name).inp
    forces, _ = build_loads(inp, torque_from_power(inp.power, inp.omega))
    force = next(f for f in forces if f.x == inp.elements[slot].x)
    return force.fx, force.fy, force.fz


def test_forces_on_the_two_gears_cancel():
    pinion, wheel = force_on("giris", SECOND), force_on("cikis", FIRST)
    assert pinion == pytest.approx([-f for f in wheel], rel=1e-9)
    for analysis, slot in ((shaft("giris"), SECOND), (shaft("cikis"), FIRST)):
        f = analysis.res.element_forces[slot]
        check_all([(f.tangential, "2634.29"), (f.radial, "1119.48"), (f.axial, "717.69")])
    assert sorted(map(abs, pinion)) == pytest.approx([717.69, 1119.48, 2634.29], abs=0.005)


def test_speed_and_torque_chain():
    b, g, first, second = belt(), gears(), shaft("giris"), shaft("cikis")
    assert b.result.rpm[LARGE] == g.inp.speed_rpm == pytest.approx(first.stiff.speed)
    assert g.result.speed_rpm[WHEEL] == pytest.approx(second.stiff.speed)
    assert b.result.torque[LARGE] == pytest.approx(g.result.torque) == pytest.approx(first.res.torque * 1e3)
    assert g.result.torque_wheel == pytest.approx(second.res.torque * 1e3)
    assert b.inp.power_kw == g.inp.power_kw == 4


def test_parts_fit_the_shafts():
    """Delik, parçanın takıldığı kademenin çapıdır; mildeki göbek genişliği parçanın genişliğidir."""
    def seat(name, slot):
        key = shaft(name).sres.keys[slot]
        return key.diameter * 1e3, key.spec.hub_width * 1e3
    pulley, g = belt(), gears()
    found = [(pulley.inp.pulleys.bore[LARGE], pulley.result.bodies[LARGE].total_width),
             *((g.inp.bore[i], g.result.width) for i in (PINION, WHEEL))]
    seats = [seat("giris", FIRST), seat("giris", SECOND), seat("cikis", FIRST)]
    assert found == [(25, 28), (25, 40), (50, 40)]
    for part, place in zip(found, seats, strict=True):
        assert part == pytest.approx(place)
    assert all(pulley.inp.pulleys.keyway) and all(g.inp.keyway)
