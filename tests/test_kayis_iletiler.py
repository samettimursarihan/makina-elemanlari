"""Uyarı, not ve hata iletilerinin tam metni; sayılar elle hesaplanıp karşılaştırılmıştır."""
import pytest

from belt_sizing.design import NotComputable
from shaft_sizing.input_loader import DesignError
from tests.kayis_ornekleri import belt, case, design

TEXTS = [
    ("small_wrap", case("V5"), "Küçük kasnaktaki sarılma açısı küçük: β1 = 112,4° < 120°. Eksen aralığını büyütün ya da oranı "
                               "küçültün."),
    ("center_distance", case("V5"), "Eksen aralığı a = 422,2 mm, önerilen (0,7…2)·(d1 + d2) = 455,0…1300,0 mm aralığının dışında."),
    ("center_distance_shift", case("V5"), "Eksen aralığı standart boy yüzünden 380 mm yerine 422,2 mm oldu (%11,1 büyüdü)."),
    ("ratio_deviation", belt("type: v, power_kw: 2, speed_rpm: 1000, profile: SPA, small_diameter_mm: 100, ratio: 1.18, "
                             "service_factor: 1"), "d2/d1 = 1,120, istenen 1,18 oranından %5,1 sapıyor."),
    ("nonstandard_diameter", case("V2"), "d2 = 236 mm, SPZ kesitinin standart çapları (R20, 63…630 mm) arasında yok."),
    ("nonstandard_diameter", case("F1"), "d2 = 300 mm, düz kayış kasnağının standart çapları (R20, 40…2000 mm) arasında yok."),
]


@pytest.mark.parametrize("code, data, text", TEXTS, ids=[f"{code}-{i}" for i, (code, *_) in enumerate(TEXTS)])
def test_notice(code, data, text):
    (notice,) = [n for n in design(data).result.notices if n.code == code]
    assert notice.text == text and notice.kind == ("NOT" if code.startswith("nonstandard") else "UYARI")


def test_distance_that_became_shorter():
    data = belt("type: v, power_kw: 2, speed_rpm: 1000, profile: SPB, small_diameter_mm: 140, ratio: 1, service_factor: 1, "
                "center_distance_mm: 7000")          # en uzun SPB kayışı 8000 mm: a = (8000 − π·140)/2 = 3780,1 mm
    (notice,) = [n for n in design(data).result.notices if n.code == "center_distance_shift"]
    assert notice.text == "Eksen aralığı standart boy yüzünden 7000 mm yerine 3780,1 mm oldu (%46,0 küçüldü)."


def test_two_nonstandard_diameters():
    data = belt("type: flat, power_kw: 1, speed_rpm: 700, small_diameter_mm: 199, large_diameter_mm: 201.5, material: Pamuk, "
                "thickness_mm: 2, service_factor: 1")
    (notice,) = [n for n in design(data).result.notices if n.code == "nonstandard_diameter"]
    assert notice.text == ("d1 = 199 mm ve d2 = 201,5 mm, düz kayış kasnağının standart çapları (R20, 40…2000 mm) arasında yok.")


def test_few_mesh():
    data = belt("type: timing, power_kw: 0.37, speed_rpm: 1450, pitch: L, teeth: [10, 130], center_distance_mm: 215, "
                "service_factor: 1")
    with pytest.raises(DesignError) as error:
        design(data)
    assert isinstance(error.value, NotComputable) and error.value.code == "few_mesh"
    assert str(error.value) == ("Küçük kasnakta yalnız 2 diş kavrıyor (β1 = 82,5°, z1 = 10); en az 3 diş kavramalı. z1'i ya da eksen "
                                "aralığını büyütün.")
