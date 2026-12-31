"""Dişli, kayış ve cıvata tasarım dosyalarının ortak denetleyicileri: aralık, tam sayı, seçenek, alt blok, ad, dosyayı okuma."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .fatigue_tables import ascii_key
from .hub_bore import keyway_size
from .input_loader import AUTO, DesignError, InputError, _as_number, _check_keys, is_auto
from .text_report import plain

REPORT_FIELDS = ("project", "author")


@dataclass(frozen=True)
class PairWords:
    """İkili alanların iletilerindeki sözler."""
    listed: str                      # '[pinyon, çark]'
    owners: tuple[str, str]          # 'pinyonun', 'çarkın' (deliği)
    item: str                        # 'dişli'
    to_item: str                     # 'dişliye'
    in_second: str                   # 'çarkta'


def _in_range(value: Any, path: str, label: str, low: float, high: float, unit: str = "") -> float:
    number = _as_number(value, path)
    if not low <= number <= high:
        raise InputError(f"{label} ('{path}') {plain(low)}…{plain(high)}{unit} arasında olmalı (girilen: {plain(number)}).")
    return number


def _above_zero(value: Any, path: str, label: str, high: float | None = None) -> float:
    number = _as_number(value, path)
    if number <= 0 or high is not None and number > high:
        limit = "sıfırdan büyük" + (f" ve en çok {plain(high)}" if high is not None else "")
        raise InputError(f"{label} ('{path}') {limit} olmalı (girilen: {plain(number)}).")
    return number


def _at_least(value: Any, path: str, label: str, low: float) -> float:
    number = _as_number(value, path)
    if number < low:
        raise InputError(f"{label} ('{path}') en az {plain(low)} olmalı (girilen: {plain(number)}).")
    return number


def _integer(value: Any, path: str, label: str, low: int, high: int) -> int:
    number = _as_number(value, path)
    if number != int(number) or not low <= number <= high:
        raise InputError(f"{label} ('{path}') {low}…{high} arasında bir tam sayı olmalı (girilen: {plain(number)}).")
    return int(number)


def _boolean(value: Any, path: str) -> bool:
    if not isinstance(value, bool):
        raise InputError(f"'{path}' true ya da false olmalı (girilen: {value!r}).")
    return value


def _two_items(value: Any, path: str, words: PairWords) -> list:
    if not isinstance(value, list) or len(value) != 2:
        raise InputError(f"'{path}' iki öğeli bir liste olmalı: {words.listed} (girilen: {value!r}).")
    return value


def _both(value: Any, path: str, check: Callable[[Any, str], Any], words: PairWords) -> tuple:
    """Tek değer ya da iki öğeli liste; tek değer ikisi için de geçerlidir."""
    if not isinstance(value, list):
        checked = check(value, path)
        return checked, checked
    first, second = _two_items(value, path, words)
    return check(first, f"{path}[1]"), check(second, f"{path}[2]")


def _parse_bores(block: dict[str, Any], root: str, words: PairWords) -> tuple[tuple[float, float], tuple[bool, bool]]:
    """bore_mm ve keyway: (delik çapları, feder yuvaları); yuva yalnız DIN 6885 tablosundaki deliğe açılır."""
    path = f"{root}.keyway"
    bore = _both(block.get("bore_mm", 0), f"{root}.bore_mm", lambda v, p: _at_least(v, p, "Göbek deliği", 0), words)
    keyway = _both(block.get("keyway", False), path, _boolean, words)
    for name, diameter, cut in zip(words.owners, bore, keyway):
        if cut and diameter == 0:
            raise InputError(f"Feder yuvası ('{path}') için delik gerekir; {name} deliği yok. '{root}.bore_mm' girin ya da "
                             f"yuvayı {words.item} {words.item} yazın: [false, true] yalnız {words.in_second} yuva açar.")
        if cut:
            try:
                keyway_size(diameter)
            except DesignError as exc:
                raise InputError(f"Feder yuvası ('{path}') {name} {plain(diameter)} mm çaplı deliğine açılamaz: DIN 6885 "
                                 f"tablosu 12 < d ≤ 50 mm içindir. Çapı değiştirin ya da o {words.to_item} false yazın.") from exc
    return bore, keyway


def _exactly_one(data: dict[str, Any], names: tuple[str, str], root: str) -> str:
    """İki alandan verileni; ikisi de varsa ya da ikisi de yoksa hata. root: iletide alanların önüne yazılan blok."""
    given = [n for n in names if n in data]
    both = f"'{root}.{names[0]}' ya da '{root}.{names[1]}'"
    if not given:
        raise InputError(f"Zorunlu alan eksik: {both}. Birini girin.")
    if len(given) == 2:
        raise InputError(f"{both} alanlarından yalnız biri verilmeli, ikisi birden değil.")
    return given[0]


def _block(data: dict[str, Any], name: str, required: tuple[str, ...], optional: tuple[str, ...],
           root: str) -> dict[str, Any]:
    """İsteğe bağlı alt blok; yoksa boş sözlük."""
    if data.get(name) is None:
        return {}
    _check_keys(data[name], dict.fromkeys(required), f"{root}.{name}", set(optional))
    return data[name]


def _parse_report(data: dict[str, Any]) -> dict[str, str]:
    """PDF raporunun kapağı: proje adı ve hazırlayan."""
    report = data.get("report")
    if report is None:
        return {}
    _check_keys(report, {}, "report", set(REPORT_FIELDS))
    for name, value in report.items():
        if value is not None and not isinstance(value, str):
            raise InputError(f"'report.{name}' bir metin olmalı (girilen: {value!r}).")
    return {name: (value or "").strip() for name, value in report.items()}


def find_name(name: Any, names: tuple[str, ...]) -> str | None:
    """Listedeki yazılışı; büyük/küçük harf ve Türkçe harfsiz yazım fark etmez. Yoksa None."""
    if not isinstance(name, str):
        return None
    return {ascii_key(n): n for n in names}.get(ascii_key(name))


def _name(value: Any, path: str, label: str, names: tuple[str, ...], hint: str = "") -> str:
    """Listedeki ad; büyük/küçük harf ve Türkçe harfsiz yazım fark etmez."""
    found = find_name(value, names)
    if found is None:
        raise InputError(f"Bilinmeyen {label} ('{path}'): {value!r}. Geçerli adlar: {', '.join(names)}.{hint}")
    return found


def _number_or_auto(limits: str, check: Callable[[Any, str], Any]) -> Callable[[Any, str], Any]:
    """auto'yu None yapan denetleyici; limits: iletideki geçerli aralık."""
    def checked(value: Any, path: str) -> Any:
        if is_auto(value):
            return None
        if isinstance(value, str) or value is None:
            raise InputError(f"'{path}' {limits} ya da {AUTO} olmalı (girilen: {value!r}).")
        return check(value, path)
    return checked


def read_design(path: str | Path) -> Any:
    """Tasarım dosyasının içeriği, doğrulanmamış."""
    p = Path(path)
    if not p.is_file():
        raise InputError(f"Tasarım dosyası bulunamadı: {p}")
    try:
        with p.open(encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise InputError(f"Tasarım dosyası okunamadı, biçim hatası var: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise InputError("Tasarım dosyası UTF-8 olarak okunamadı. Dosyayı UTF-8 kodlamasıyla kaydedin.") from exc
    except OSError as exc:
        raise InputError(f"Tasarım dosyası açılamadı: {p}. Dosya başka bir programda açıksa kapatın, okuma iznini denetleyin.") from exc
    if data is None:
        raise InputError("Tasarım dosyası boş.")
    return data
