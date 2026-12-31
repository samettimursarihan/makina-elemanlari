"""Dişli, kayış ve cıvata hesaplarının ortak karar parçaları: karşılaştırma payı, UYGUN/YETERSİZ, uyarı ve notlar, sınırın yazılışı."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from .assembly import DesignError
from .report import fmt
from .text_report import Out

TOL = 1e-9                               # karşılaştırmalarda bağıl pay
STATUS_OK = "UYGUN"
STATUS_FAIL = "YETERSİZ"
WARNING = "UYARI"
NOTE = "NOT"


@dataclass(frozen=True)
class Notice:
    kind: str                            # UYARI | NOT
    code: str
    text: str


@contextmanager
def finite_arithmetic() -> Iterator[None]:
    """İçindeki hesapta sayı taşarsa ya da sıfıra inerse (1e200 N·m gibi) DesignError."""
    try:
        yield
    except DesignError:
        raise
    except (ArithmeticError, ValueError) as exc:
        raise DesignError("Girilen değerler hesap yapılamayacak kadar büyük ya da küçük; birimlerini denetleyin.") from exc


def compare(value: float, limit: float, digits: int = 2) -> tuple[str, str]:
    """(değer, sınır) yazılışı; yuvarlanınca aynı görünüyorlarsa basamak artar. Sınırda gereksiz sıfır yazılmaz."""
    while value != limit and digits < 12 and fmt(value, digits) == fmt(limit, digits):
        digits += 1
    return fmt(value, digits), fmt(limit, digits).rstrip("0").rstrip(",")


def _above(name: str, symbol: str, value: float, limit: float, unit: str, digits: int = 2) -> str | None:
    """'hız: V = 43,25 > 42 m/s'; sınır aşılmıyorsa None."""
    if value <= limit * (1 + TOL):
        return None
    shown, bound = compare(value, limit, digits)
    return f"{name}: {symbol} = {shown} > {bound} {unit}"


def _below(name: str, symbol: str, value: float, limit: float, unit: str = "", digits: int = 2) -> str | None:
    """'akma: SA = 0,93 < 1,1'; değer sınırdan küçük değilse None."""
    if value >= limit * (1 - TOL):
        return None
    shown, bound = compare(value, limit, digits)
    return f"{name}: {symbol} = {shown} < {bound} {unit}".rstrip()


def _joined(*items: str | None) -> tuple[str, ...]:
    return tuple(item for item in items if item is not None)


def _check(name: str, symbol: str, value: float, limit: float | None, unit: str, bound: str = "", at_least: bool = False) -> str:
    """'hız: V = 8,50 ≤ 42 m/s → uygun'; limit None ise sınır verilmemiştir."""
    if limit is None:
        return f"{name}: {symbol} = {fmt(value, 3)} {unit}; sınır girilmedi, denetlenmez"
    ok = value >= limit * (1 - TOL) if at_least else value <= limit * (1 + TOL)
    shown, limit_text = compare(value, limit, 3)
    sign = ("≥" if ok else "<") if at_least else ("≤" if ok else ">")
    unit = unit and f" {unit}"
    return f"{name}: {symbol} = {shown} {sign} {bound}{limit_text}{unit} → {'uygun' if ok else 'SAĞLANMIYOR'}"


def print_notices(notices: Iterable[Notice], out: Out) -> None:
    """Özetin altında uyarılar, sonra notlar."""
    notices = tuple(notices)
    warnings = [n.text for n in notices if n.kind == WARNING]
    notes = [n.text for n in notices if n.kind != WARNING]
    for title, label, texts in (("Uyarılar (kararı değiştirmez):", "UYARI", warnings), ("Notlar:", "Not", notes)):
        if texts:
            out("")
            out(title)
            for text in texts:
                out(f"  • {label}: {text}")
