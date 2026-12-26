"""Kayış hesabının sonucundan mil hesabına girilecek değerler ve bunların mil formuna yazılışını anlatan metinler."""

from __future__ import annotations

from typing import Any

from shaft_sizing.form_common import preview, transferred_mass, transferred_power, written
from shaft_sizing.form_data import number_text

from .formatting import NAMES
from .models import BeltDesign

ASSUMPTION = ("Küçük kasnağın büyüğünü döndürdüğü kabul edilir: küçük kasnak gücü milinden alır, büyük kasnak kendi miline "
              "verir. Güç girişi buna göre seçilir.")
UNCHANGED = ("Elemanın yeri, kayışın çekme yönü, dönüş yönü ve bağlantısı değişmedi, denetleyin. k, işletme faktörü C'yi "
             "içerir; gücü ayrıca C ile çarpmayın.")


def shaft_values(design: BeltDesign, i: int) -> dict[str, Any]:
    """Mil hesabında kasnağa (0 küçük, 1 büyük) ve mile girilecek değerler. Seçilmiş bir kayış gerekir.

    Kasnak çapı etken çaptır. Mil programı k'yi en az 1 kabul eder; 1'den küçük çıkan yerine 1 verilir, güvenli yanda kalır.
    """
    inp, r = design.inp, design.result
    return {
        "power_kw": transferred_power(inp.power_kw, r.torque[0], inp.speed_rpm),
        "speed_rpm": round(r.rpm[i], 4),
        "diameter_mm": round(r.diameter[i], 4),
        "force_factor": max(1.0, round(r.force_factor[i], 5)),
        "mass_kg": transferred_mass(r.bodies[i].mass),
    }


def _pulley_text(values: dict[str, Any]) -> str:
    """'kasnak çapı 112 mm, mil kuvveti katsayısı k = 2,13695, kütle 3,399 kg'"""
    mass = "" if values["mass_kg"] is None else f", kütle {number_text(values['mass_kg'])} kg"
    return (f"kasnak çapı {number_text(values['diameter_mm'])} mm, mil kuvveti katsayısı k = "
            f"{number_text(values['force_factor'])}{mass}")


def preview_text(values: dict[str, Any], i: int, slot: int) -> str:
    """Aktarmadan önce: mil formuna ne yazılacağı."""
    return preview("Kasnak", _pulley_text(values), values, i, slot)


def transfer_text(before: dict[str, Any], values: dict[str, Any], i: int, slot: int) -> str:
    """Aktarmadan sonra mil sayfasındaki bilgi. before: mil formunun aktarmadan önceki hali."""
    return written(NAMES[i], _pulley_text(values), before, values, i, slot,
                   "Kasnağın kütlesi hesaplanamadı, kütle alanı değişmedi.", UNCHANGED)
