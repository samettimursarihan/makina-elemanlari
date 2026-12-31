"""Cıvata hesabının tabloları: diş, kalite, standart boylar, yorulma dayanımı, vidalama derinliği, oturma."""

from __future__ import annotations

import math
from dataclasses import dataclass

from shaft_sizing.verdict import TOL


@dataclass(frozen=True)
class Thread:
    """Metrik diş [mm]; türetilen çaplar DIN 13'teki gibi üç ondalığa yuvarlanır."""
    name: str
    d: float
    pitch: float                         # P
    head: float                          # dw, başın oturma çapı (ISO 4014)
    hole: float                          # dh, delik (ISO 273, orta)
    nut: float                           # m, somun yüksekliği (ISO 4032)

    @property
    def d2(self) -> float:
        return round(self.d - 0.649519 * self.pitch, 3)

    @property
    def d3(self) -> float:
        return round(self.d - 1.226869 * self.pitch, 3)

    @property
    def h1(self) -> float:
        return round(0.541266 * self.pitch, 3)

    @property
    def ds(self) -> float:
        """Gerilme kesitinin çapı."""
        return (self.d2 + self.d3) / 2

    @property
    def area(self) -> float:
        """As, gerilme kesiti."""
        return math.pi / 4 * self.ds ** 2

    @property
    def fine(self) -> bool:
        """d/P ≥ 9: vidalama derinliği tablosunun ikinci sütunu."""
        return self.d / self.pitch >= 9 * (1 - TOL)

    @property
    def head_height(self) -> float:
        """k; yalnız çizim için."""
        return HEADS[self.d][0]

    @property
    def corners(self) -> float:
        """e = s/cos 30°, başın ve somunun köşeden köşeye genişliği; yalnız çizim için."""
        return HEADS[self.d][1] / math.cos(math.radians(30))


# d: (P, dw, dh, m)
COARSE = {
    3: (0.5, 4.57, 3.4, 2.4), 4: (0.7, 5.88, 4.5, 3.2), 5: (0.8, 6.88, 5.5, 4.7), 6: (1, 8.88, 6.6, 5.2),
    8: (1.25, 11.63, 9, 6.8), 10: (1.5, 14.63, 11, 8.4), 12: (1.75, 16.63, 13.5, 10.8), 14: (2, 19.64, 15.5, 12.8),
    16: (2, 22.49, 17.5, 14.8), 20: (2.5, 28.19, 22, 18), 24: (3, 33.61, 26, 21.5), 30: (3.5, 42.75, 33, 25.6),
    36: (4, 51.11, 39, 31), 42: (4.5, 59.95, 45, 34), 48: (5, 69.45, 52, 38),
}
# d: (k, başın yüksekliği; s, anahtar ağzı) (ISO 4014); yalnız çizim için
HEADS = {3: (2, 5.5), 4: (2.8, 7), 5: (3.5, 8), 6: (4, 10), 8: (5.3, 13), 10: (6.4, 16), 12: (7.5, 18), 14: (8.8, 21), 16: (10, 24),
         20: (12.5, 30), 24: (15, 36), 30: (18.7, 46), 36: (22.5, 55), 42: (26, 65), 48: (30, 75)}
FINE = {8: 1, 10: 1.25, 12: 1.25, 16: 1.5, 20: 1.5, 24: 2, 30: 2, 36: 3, 42: 3, 48: 3}      # d: P

COARSE_SIZES = tuple(f"M{d}" for d in COARSE)           # seçimde denenme sırası
THREADS = {name: Thread(name, d, *row) for name, (d, row) in zip(COARSE_SIZES, COARSE.items())} | {
    f"M{d}x{pitch:g}": Thread(f"M{d}x{pitch:g}", d, pitch, *COARSE[d][1:]) for d, pitch in FINE.items()}

GRADES = ("3.6", "4.6", "4.8", "5.6", "5.8", "6.6", "6.8", "6.9", "8.8", "10.9", "12.9")
TRIED_GRADES = ("8.8", "10.9", "12.9")                  # kalite auto iken sırayla

STEEL_MODULUS = 210000.0                                # [MPa]

# Standart cıvata boyları [mm]
LENGTHS = (6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200,
           220, 240, 260, 280, 300, 320, 340, 360, 380, 400, 420, 440, 460, 480, 500)

# Diş boyu b = 2d + ek: (en büyük l, ek)
THREAD_LENGTHS = ((125, 6), (200, 12), (math.inf, 25))

# σA [MPa]: kaliteler → ((en küçük d, en büyük d), değer)
FATIGUE_LIMITS = {
    ("12.9", "10.9"): (((4, 8), 70), ((10, 16), 60), ((20, 30), 50)),
    ("8.8", "6.9"): (((4, 8), 60), ((10, 16), 50), ((20, 30), 40)),
}

# En küçük vidalama derinliği, d'nin katı: malzeme → (8.8 ve altı, 10.9, 12.9), her biri (d/P < 9, d/P ≥ 9)
ENGAGEMENT = {
    "Çelik 360": ((1, 1.25), (1.25, 1.4), (1.4, None)),
    "Çelik 500": ((0.9, 1), (1, 1.2), (1.2, None)),
    "Çelik 800": ((0.8, 0.8), (0.9, 0.9), (1, None)),
    "GG25": ((1, 1.25), (1.25, 1.4), (1.4, None)),
}

# Oturma payları [µm]: Rz'nin üst sınırı (dahil değil; son satırda dahil) → yalnız eksenel yükte ve enine kuvvet de varken
# (diş, baş ya da somun altı, ara yüzey)
SETTLING = (
    (10, (3, 2.5, 1.5), (3, 3, 2)),
    (40, (3, 3, 2), (3, 4.5, 2.5)),
    (160, (3, 4, 3), (3, 6.5, 3.5)),
)
MAX_ROUGHNESS = SETTLING[-1][0]


def yield_strength(grade: str) -> float:
    """σAk [MPa]: kalitenin iki rakamından."""
    first, second = grade.split(".")
    return int(first) * int(second) * 10.0


def standard_length(needed: float) -> float:
    """needed'dan küçük olmayan ilk standart boy; listeyi aşarsa needed'ın kendisi."""
    return float(next((length for length in LENGTHS if length >= needed * (1 - TOL)), needed))


def thread_length(d: float, length: float) -> float:
    """b, cıvatanın dişli kısmı."""
    return 2 * d + next(extra for limit, extra in THREAD_LENGTHS if length <= limit * (1 + TOL))


def fatigue_limit(grade: str, d: float) -> float | None:
    """σA [MPa]; tabloda yoksa None."""
    for grades, rows in FATIGUE_LIMITS.items():
        if grade in grades:
            return next((float(value) for (low, high), value in rows if low <= d <= high), None)
    return None


def engagement_factor(material: str, grade: str, thread: Thread) -> float | None:
    """En küçük vidalama derinliği / d; tabloda yoksa None."""
    column = {"10.9": 1, "12.9": 2}.get(grade, 0)
    return ENGAGEMENT[material][column][thread.fine]


def settling_parts(roughness: float, shear: bool) -> tuple[float, float, float]:
    """Rz için oturma payları (diş, baş ya da somun altı, ara yüzey) [µm]."""
    row = next((row for row in SETTLING if roughness < row[0]), SETTLING[-1])
    return row[2 if shear else 1]
