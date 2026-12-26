"""Dişli çiftinin sonucundan mil hesabına girilecek değerler ve bunların mil formuna yazılışını anlatan metinler."""

from __future__ import annotations

import math
from typing import Any

from shaft_sizing.form_common import (  # noqa: F401  (ortak adlar buradan da alınabilir)
    DRIVES,
    SLOTS,
    _change,
    _significant,
    power_slot,
    preview,
    transferred_mass,
    transferred_power,
    written,
)
from shaft_sizing.form_data import HAND_CHOICES, number_text

from .models import GEAR_NAMES, GearDesign

OPPOSITE = {"right": "left", "left": "right"}
HAND_NAMES = {hand: name for name, hand in HAND_CHOICES.items()}
ASSUMPTION = ("Pinyonun çarkı döndürdüğü kabul edilir: pinyon gücü milinden alır, çark miline verir. Güç girişi buna göre "
              "seçilir.")
UNCHANGED = ("Elemanın yeri, kavrama yeri, dönüş yönü ve bağlantısı değişmedi, denetleyin. KA aktarılmaz; mil hesabı anma "
             "torkuyla yapılır.")


def gear_hand(design: GearDesign, i: int) -> str | None:
    """Dişlinin helis yönü (right | left); düz dişlide None. Çarkınki pinyonunkinin tersidir."""
    if design.inp.helix_angle == 0:
        return None
    return design.inp.pinion_hand if i == 0 else OPPOSITE[design.inp.pinion_hand]


def shaft_values(design: GearDesign, i: int) -> dict[str, Any]:
    """Mil hesabında dişliye (0 pinyon, 1 çark) ve mile girilecek değerler. Seçilmiş bir modül gerekir."""
    inp, r = design.inp, design.result
    return {
        "power_kw": transferred_power(inp.power_kw, r.torque, inp.speed_rpm),
        "speed_rpm": round(r.speed_rpm[i], 4),
        "hand": gear_hand(design, i),
        "pitch_diameter_mm": round(r.dw[i], 4),
        "pressure_angle_deg": round(math.degrees(r.alpha_wn), 4),
        "helix_angle_deg": round(math.degrees(r.beta_w), 4),
        "mass_kg": transferred_mass(r.mass[i]),
    }


def _gear_text(values: dict[str, Any]) -> str:
    """'yuvarlanma dairesi çapı 201,0309 mm, …, kütle 8,188 kg'"""
    hand = "" if values["hand"] is None else f" ({HAND_NAMES[values['hand']]})"
    mass = "" if values["mass_kg"] is None else f", kütle {number_text(values['mass_kg'])} kg"
    return (f"yuvarlanma dairesi çapı {number_text(values['pitch_diameter_mm'])} mm, kavrama açısı "
            f"{number_text(values['pressure_angle_deg'])}°, helis açısı {number_text(values['helix_angle_deg'])}°{hand}{mass}")


def preview_text(values: dict[str, Any], i: int, slot: int) -> str:
    """Aktarmadan önce: mil formuna ne yazılacağı."""
    return preview("Dişli", _gear_text(values), values, i, slot)


def transfer_text(before: dict[str, Any], values: dict[str, Any], i: int, slot: int) -> str:
    """Aktarmadan sonra mil sayfasındaki bilgi. before: mil formunun aktarmadan önceki hali."""
    return written(GEAR_NAMES[i].capitalize(), _gear_text(values), before, values, i, slot,
                   "Dişlinin kütlesi hesaplanamadı, kütle alanı değişmedi.", UNCHANGED)
