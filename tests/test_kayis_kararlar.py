"""Değen kasnaklar: tek denemede YETERSİZ, seçimde sıradakine geçilir; raporda ve modelde nedeni yazılır. Geçersiz katı."""
import pytest

from belt_sizing.cad_model import step_problem
from belt_sizing.report import candidate_rows, check_lines, print_belt_report
from tests.kayis_ornekleri import belt, case, changed, design, example

REASON = "kasnaklar değiyor: en dış yarıçapların (bilezikle) toplamı 49,81 mm ≥ a = 49,52 mm; eksen aralığını büyütün"
CLOSE = belt("type: timing, power_kw: 0.015, speed_rpm: 100, ratio: 1.62, center_distance_mm: 200, service_factor: 1.5")
GAP = "kasnakların arası: "


def report(found):
    lines = []
    print_belt_report(found, lines.append)
    return lines


def test_touching_pulleys_are_not_acceptable():
    found = design(case("K12"))
    r = found.result
    assert found.status == r.status == "YETERSİZ" and r.failures == (REASON,) and [n.code for n in r.notices] == ["center_distance"]
    assert step_problem(found) == f"STEP modeli üretilemez: {REASON}."
    assert (r.belt_teeth, r.width) == (50, 6.4)
    assert (r.center_distance, r.capacity, r.shaft_force) == pytest.approx((49.5234, 0.0567779, 11.24859), rel=1e-5)
    assert report(found)[-3:] == [f"  • {REASON}", "", "SONUÇ: YETERSİZ"]


def test_selection_goes_on_after_touching_pulleys():
    found = design(CLOSE)
    tried, r = found.candidates, found.result
    assert len(tried) == 18 and found.status == "UYGUN" and (r.size, r.teeth, r.belt_teeth) == ("L", (12, 19), 56)
    assert (r.center_distance, r.width, r.capacity, r.shaft_force) == pytest.approx((192.589, 19.1, 0.0269186, 118.11), rel=1e-5)
    assert [n.code for n in r.notices] == ["center_distance"] and step_problem(found) is None
    assert (tried[16].size, tried[16].small, tried[16].large, tried[16].reason) == ("XL", 60, 97, "kasnaklar değiyor")
    assert candidate_rows(found)[16][-1] == "uygun değil: kasnaklar değiyor"
    only = design(changed(CLOSE, pitch="XL"))
    assert len(only.candidates) == 17 and only.result is None and only.status == "YETERSİZ"


def test_flanges_and_the_limit():
    """Sınır bilezikledir: bileziksiz ölçülseydi zb 50'de kasnaklar değmez sayılırdı. Tam değme de değmedir."""
    r = design(case("K12")).result
    bare = sum(b.outer_diameter / 2 for b in r.bodies)
    flanged = r.bodies[0].flange_diameter / 2 + r.bodies[1].outer_diameter / 2
    assert bare < r.center_distance < flanged
    from belt_sizing.design import contact_failures
    assert contact_failures(r.bodies, flanged) and contact_failures(r.bodies, flanged * (1 + 5e-10))
    assert contact_failures(r.bodies, flanged * (1 + 2e-9)) == ()


@pytest.mark.parametrize("data, text", [
    (example("disli_kayis"), "en dış yarıçapların toplamı = 109,776 < a = 206,334 mm → uygun"),
    (case("K12"), "en dış yarıçapların toplamı = 49,811 ≥ a = 49,523 mm → SAĞLANMIYOR"),
    (example("v"), None), (example("duz"), None)])
def test_check_line(data, text):
    found = design(data)
    assert [line for line in check_lines(found.inp, found.result) if line.startswith(GAP)] == ([] if text is None else [GAP + text])


@pytest.mark.parametrize("fields, wanted", [
    ({}, "b ≤ d1, kasnaklar birbirine değmiyor"), ({"teeth": [18, 36], "ratio": ...}, "z1 ≥ zmin, kasnaklar birbirine değmiyor"),
    ({"pulleys": {"bore_mm": 20}}, "b ≤ d1, kasnaklar birbirine değmiyor, iki kasnakta s ≥ δ (cidar)")])
def test_wanted_line(fields, wanted):
    lines = report(design(changed(example("disli_kayis"), **fields)))
    assert f"Aranan: P(b) ≥ Ph, V ≤ Vmax, {wanted}; uygun olan ilk deneme seçilir." in lines


def test_both_reasons_are_told():
    """Değen kasnakların biri de deliğe yetmiyor."""
    found = design(changed(case("K12"), pulleys={"bore_mm": [45, 0]}))
    assert [f.partition(":")[0] for f in found.result.failures] == ["kasnaklar değiyor", "gövde"]
    assert step_problem(found) == f"STEP modeli üretilemez: {'; '.join(found.result.failures)}."


def test_single_but_invalid_solid_is_an_error(monkeypatch):
    cq = pytest.importorskip("cadquery")
    from belt_sizing.cad_model import CadError, build_pulley
    from gear_sizing.cad_model import build_gear
    from shaft_sizing.cad_model import build_shaft
    from shaft_sizing.input_loader import load_input
    from tests.disli_ornekleri import design as gear_design
    from tests.disli_ornekleri import example as gear_example
    from tests.kayis_ornekleri import EXAMPLES
    r, gear = design(case("K1")).result, gear_design(gear_example("duz"))
    steps = load_input(EXAMPLES.parent / "tasarim_cad.yaml").fatigue.steps
    monkeypatch.setattr(cq.Shape, "isValid", lambda self: False)
    for build in (lambda: build_pulley(r, 0), lambda: build_gear(gear.inp, gear.result, 0), lambda: build_shaft(steps)):
        with pytest.raises(CadError, match="tek ve geçerli bir katı değil"):
            build()
