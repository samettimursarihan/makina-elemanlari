"""Dişlinin gövdesi: göbek deliği, feder yuvası (DIN 6885), diş dibi altında kalan kalınlık, kütle. Uzunluklar mm."""

from __future__ import annotations

import math

from shaft_sizing.hub_bore import bore_reach, keyway_area, keyway_depth, keyway_size

__all__ = ["MIN_RIM", "RIM_CONSTANTS", "RIM_FAIL", "RIM_OK", "RIM_THIN", "RIM_TOL", "THIN_RIM", "bore_reach",
           "corner_at_root", "gear_mass", "keyway_area", "keyway_depth", "keyway_size", "net_area", "rim_factor", "rim_state",
           "rim_thickness"]

THIN_RIM = 1.2                   # sR/h bundan küçükse diş dibi gerilmesi YB ile büyür
MIN_RIM = 0.5                    # sR/h bu değerde ya da altındaysa gövde yetersiz
RIM_TOL = 1e-9
RIM_CONSTANTS = (1.6, 2.242)     # YB = 1,6·ln(2,242·h/sR)

RIM_OK, RIM_THIN, RIM_FAIL = "uygun", "ince", "yetersiz"


def rim_thickness(root_diameter: float, bore: float, keyway: bool) -> float | None:
    """sR: delik (varsa yuvanın tabanı) ile diş dibi arasında kalan kalınlık; deliksiz dişlide None."""
    return (root_diameter - bore) / 2 - keyway_depth(bore, keyway) if bore else None


def corner_at_root(root_diameter: float, bore: float, keyway: bool) -> bool:
    """Feder yuvasının köşesi diş dibi dairesine ulaşıyor mu? sR yuvanın ortasında ölçülür, köşe daha dışarıdadır."""
    return keyway and bore_reach(bore, keyway) >= root_diameter / 2


def rim_state(rim: float | None, tooth_height: float, corner: bool = False) -> str:
    """corner: yuvanın köşesi diş dibinde (corner_at_root); gövde sR ne olursa olsun yetersizdir."""
    if corner:
        return RIM_FAIL
    if rim is None or rim / tooth_height >= THIN_RIM - RIM_TOL:
        return RIM_OK
    return RIM_FAIL if rim / tooth_height <= MIN_RIM + RIM_TOL else RIM_THIN


def rim_factor(rim: float | None, tooth_height: float, state: str | None = None) -> float:
    """YB: ince gövdede diş dibi gerilmesini büyüten faktör; gövde yetersizse formülün sınırdaki değeri."""
    state = state or rim_state(rim, tooth_height)
    if state == RIM_OK:
        return 1.0
    factor, constant = RIM_CONSTANTS
    return factor * math.log(constant / (MIN_RIM if state == RIM_FAIL else rim / tooth_height))


def net_area(area: float, bore: float, keyway: bool) -> float:
    """Dişlinin, delik ve yuva düşülmüş enine kesit alanı [mm²]."""
    return area - math.pi * bore ** 2 / 4 - keyway_area(bore, keyway)


def gear_mass(area: float, width: float, density: float, bore: float, keyway: bool, rim: float | None,
              corner: bool) -> float | None:
    """Gövdesi boşaltılmamış dişlinin kütlesi [kg]; delik, yuva ya da yuvanın köşesi diş dibine ulaşıyorsa None."""
    if corner or rim is not None and rim <= 0:
        return None
    return density * 1e-9 * width * net_area(area, bore, keyway)
