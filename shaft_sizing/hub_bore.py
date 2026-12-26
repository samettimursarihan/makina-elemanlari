"""Göbek deliği ve feder yuvası (DIN 6885); dişli ve kayış paketlerinin ortak hesabı. Uzunluklar mm."""

from __future__ import annotations

import math

from .keys import key_size_for


def keyway_size(bore: float) -> tuple[float, float]:
    """Delik çapına göre yuvanın genişliği b ve göbekteki derinliği t2. Tablo dışındaki çapta DesignError."""
    size = key_size_for(bore * 1e-3, "Göbek deliği")
    return round(size.b * 1e3, 9), round(size.t2 * 1e3, 9)


def keyway_depth(bore: float, keyway: bool) -> float:
    """t2; yuva yoksa 0."""
    return keyway_size(bore)[1] if keyway else 0.0


def bore_reach(bore: float, keyway: bool) -> float:
    """Deliğin merkezden en uzak noktası: feder yuvası varsa yuvanın köşesi."""
    return math.hypot(bore / 2 + keyway_size(bore)[1], keyway_size(bore)[0] / 2) if keyway else bore / 2


def keyway_area(bore: float, keyway: bool) -> float:
    """Yuvanın delik dairesinin dışında kalan alanı [mm²]."""
    if not keyway:
        return 0.0
    (width, depth), radius = keyway_size(bore), bore / 2
    return width * (radius + depth) - (width / 2 * math.sqrt(radius ** 2 - width ** 2 / 4)
                                       + radius ** 2 * math.asin(width / (2 * radius)))
