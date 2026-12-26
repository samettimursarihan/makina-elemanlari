"""Kayış raporunun yazım yardımcıları: sayılar ve değerlerin kaynağı; ortak olanlar shaft_sizing.text_report'tadır."""

from __future__ import annotations

import math
from decimal import Decimal

from shaft_sizing.report import fmt
from shaft_sizing.text_report import plain, significant

NAMES = ("Küçük kasnak", "Büyük kasnak")
GIVEN, FROM_TABLE, ASSUMED = "girildi", "tablodan", "varsayılan"


def _sig(value: float) -> str:
    return significant(value, 6)


def _size(value: float) -> str:
    """Girilen ya da standart ölçü olduğu gibi, hesaplanan dört basamakla."""
    return plain(value) if abs(value - round(value, 3)) < 1e-9 else fmt(value, 4)


def _exact(value: float) -> str:
    """Tablodaki sabit, bütün basamaklarıyla: '0,000068435'."""
    return format(Decimal(repr(value)), "f").replace(".", ",")


def _deg(angle: float) -> str:
    return f"{fmt(math.degrees(angle), 4)}°"


def mass_text(mass: float | None) -> str:
    """Kütle [kg]; gövde yetersizse '–'."""
    return "–" if mass is None else significant(mass, 4)
