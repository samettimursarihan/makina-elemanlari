"""Kayış raporunun yazım yardımcıları: sayılar ve değerlerin kaynağı; ortak olanlar shaft_sizing.text_report'tadır."""

from __future__ import annotations

import math
from decimal import Decimal

from shaft_sizing.report import fmt
from shaft_sizing.text_report import ASSUMED, FROM_TABLE, GIVEN, _sig, _size, plain, significant      # noqa: F401  (buradan da alınır)

NAMES = ("Küçük kasnak", "Büyük kasnak")


def _exact(value: float) -> str:
    """Tablodaki sabit, bütün basamaklarıyla: '0,000068435'."""
    return format(Decimal(repr(value)), "f").replace(".", ",")


def _deg(angle: float) -> str:
    return f"{fmt(math.degrees(angle), 4)}°"


def mass_text(mass: float | None) -> str:
    """Kütle [kg]; gövde yetersizse '–'."""
    return "–" if mass is None else significant(mass, 4)
