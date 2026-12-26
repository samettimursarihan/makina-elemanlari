"""Dişli ve kayış sayfalarının ortak parçaları: tasarım dosyası ile form arasındaki dönüşümün genel yardımcıları ve sonucun
mil formuna aktarılması. Streamlit'e bağlı değildir, hesap yapmaz.

İki parçalı düzeneklerde ikililer hep (döndüren, döndürülen) sırasındadır: (pinyon, çark), (küçük kasnak, büyük kasnak).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from typing import Any

import yaml

from .form_data import (
    POWER_CHOICES,
    _dict,
    _NotRepresentable,
    _required,
    is_blank,
    is_positive,
    number_text,
    parse_number,
    refuse_other_page,
)
from .hub_bore import keyway_size
from .input_checks import REPORT_FIELDS, find_name
from .input_loader import DesignError, InputError
from .text_report import plain

FieldName = Callable[[int, str], str]            # (kaçıncı parça, alan) → formdaki ad


# --------------------------------------------------------------------------- dosya → form

def _block(data: dict[str, Any], name: str, allowed: tuple[str, ...]) -> dict[str, Any]:
    return _dict(data.get(name), set(allowed))


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _NotRepresentable
    return value


def _both(value: Any, convert) -> tuple[Any, Any]:
    """Tek değer ya da [birinci, ikinci]."""
    if not isinstance(value, list):
        return convert(value), convert(value)
    if len(value) != 2:
        raise _NotRepresentable
    return convert(value[0]), convert(value[1])


def _pair_of(value: Any, convert) -> tuple[Any, Any]:
    """İki öğeli liste; yoksa iki boş alan."""
    if value is not None and not isinstance(value, list):
        raise _NotRepresentable
    return _both(value, convert)


def _which(data: dict[str, Any], choices: dict[str, tuple[str, str]]) -> str:
    """Alan çiftinden dosyada yazılı olanın formdaki seçimi; ikisi de yoksa ilki."""
    given = [choice for choice, (field, _) in choices.items() if field in data]
    if len(given) > 1:
        raise _NotRepresentable
    return given[0] if given else next(iter(choices))


def _name(value: Any, names: Iterable[str]) -> str | None:
    if value is None:
        return None
    if (name := find_name(value, tuple(names))) is None:
        raise _NotRepresentable
    return name


def bore_fields(data: dict[str, Any], field: FieldName, number: Callable[[Any], float | None]) -> dict[str, Any]:
    """Göbek delikleri ve feder yuvaları. 0 mm deliksiz demektir, formda boş alandır."""
    bores, keyways = _both(data.get("bore_mm"), number), _both(data.get("keyway", False), _bool)
    form: dict[str, Any] = {}
    for i in (0, 1):
        form[field(i, "bore_mm")] = bores[i] or None
        form[field(i, "keyway")] = keyways[i]
    return form


def read_form(data: Any, root: str, parse: Callable[[Any], Any], convert: Callable[[Any], dict[str, Any]],
              misfit: str) -> dict[str, Any]:
    """Tasarım dosyasından okunmuş sözlüğü forma çevirir.

    Okunabilen ama hesaba uymayan değerler (ör. güç 0) ve eksik alanlar forma aktarılır; kullanıcı formda düzeltir. Forma
    sığmayan dosyada (convert _NotRepresentable verir) ayrıştırıcının hatası yükseltilir. misfit: ayrıştırıcının kabul ettiği
    ama forma sığmayan dosyanın iletisi.
    """
    refuse_other_page(data, root)
    problem = InputError(misfit)
    try:
        parse(data)
    except InputError as exc:
        problem = exc
    except (OverflowError, TypeError, RecursionError):
        problem = InputError("Dosyada kabul edilmeyen bir değer var (ör. çok büyük sayı).")
    try:
        return convert(data)
    except _NotRepresentable:
        raise problem from None


# --------------------------------------------------------------------------- form → dosya

def _choice(value: str | None, label: str) -> str:
    if not value:
        raise InputError(f"{label} seçilmedi. Listeden seçin.")
    return value


def _merged(first: Any, second: Any) -> Any:
    """İki parçanın değeri eşitse tek değer, değilse [birinci, ikinci]."""
    return first if first == second else [first, second]


def has_bore(form: dict[str, Any], field: FieldName, i: int) -> bool:
    """Göbek deliği girilmiş mi? Yuva yalnız o zaman açılabilir."""
    return is_positive(form[field(i, "bore_mm")])


def bore_data(form: dict[str, Any], field: FieldName, titles: tuple[str, str], owners: tuple[str, str]) -> dict[str, Any]:
    """Göbek delikleri ve feder yuvaları. Delik boş ya da 0 iken yuva yazılmaz. titles: 'Pinyon', owners: 'Pinyonun'."""
    bores, keyways = [], []
    for i, (title, owner) in enumerate(zip(titles, owners)):
        text = form[field(i, "bore_mm")]
        bore = 0 if is_blank(text) else _required(text, f"{title}, göbek deliği")
        keyway = has_bore(form, field, i) and bool(form[field(i, "keyway")])
        if keyway:
            try:
                keyway_size(bore)
            except DesignError as exc:
                raise InputError(f"{owner} {plain(bore)} mm çaplı deliğine feder yuvası açılamaz: DIN 6885 tablosu "
                                 "12 < d ≤ 50 mm içindir. Çapı değiştirin ya da feder yuvasını kapatın.") from exc
        bores.append(bore)
        keyways.append(keyway)
    result: dict[str, Any] = {}
    if any(bores):
        result["bore_mm"] = _merged(*bores)
    if any(keyways):
        result["keyway"] = _merged(*keyways)
    return result


def report_data(form: dict[str, Any]) -> dict[str, str]:
    """PDF raporunun kapağındaki yazılardan dolu olanlar."""
    return {field: form[field].strip() for field in REPORT_FIELDS if not is_blank(form[field])}


def dump_design(data: dict[str, Any], title: str) -> bytes:
    """İndirilecek tasarım dosyası (UTF-8, Türkçe karakterler olduğu gibi; kısa listeler tek satırda)."""
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=math.inf, default_flow_style=None)
    return f"# {title} girdisi – arayüzden kaydedildi\n{body}".encode("utf-8")


def replaced(text: str, words: dict[str, str]) -> str:
    """Hesabın iletisi, dosyadaki alan adları (words'ün anahtarları) yerine formdaki karşılıklarıyla."""
    for old, new in words.items():
        text = text.replace(old, new)
    return text


# --------------------------------------------------------------------------- mile aktarma

SLOTS = tuple(POWER_CHOICES)                     # "1. eleman", "2. eleman"
# Birinci parça ikinciyi döndürür: birincinin mili gücü ona verir, ikinci kendi miline verir
DRIVES = (False, True)


def _significant(value: float, digits: int) -> float:
    return float(f"{value:.{digits}g}")


def transferred_power(power_kw: float | None, torque: float, speed_rpm: float) -> float:
    """Girilen güç; tork girildiyse torktan [N·mm] ve devirden bulunan, 6 anlamlı basamakla."""
    return _significant(torque / 1e3 * 2 * math.pi * speed_rpm / 60000, 6) if power_kw is None else power_kw


def transferred_mass(mass: float | None) -> float | None:
    return None if mass is None else _significant(mass, 4)


def power_slot(i: int, slot: int) -> int:
    """Gücü mile veren eleman: aktarılan parça döndürülense (çark, büyük kasnak) kendisi, döndürense öteki eleman."""
    return slot if DRIVES[i] else 1 - slot


def _change(old: Any, new: float) -> str:
    """'5 → 11'; eski değer aynıysa ya da okunamıyorsa yalnız yenisi."""
    try:
        before = None if is_blank(old) else parse_number(old, "") if isinstance(old, str) else float(old)
    except InputError:
        before = None
    return number_text(new) if before is None or before == new else f"{number_text(before)} → {number_text(new)}"


def preview(kind: str, text: str, values: dict[str, Any], i: int, slot: int) -> str:
    """Aktarmadan önce: mil formuna ne yazılacağı. kind: elemanın türü, text: elemana yazılacaklar."""
    mass = " Kütle hesaplanamadığı için yazılmaz." if values["mass_kg"] is None else ""
    return (f"Yazılacaklar: {SLOTS[slot]} {kind}; {text}; güç {number_text(values['power_kw'])} kW, devir "
            f"{number_text(values['speed_rpm'])} d/dk; güç girişi {SLOTS[power_slot(i, slot)]}.{mass}")


def written(title: str, text: str, before: dict[str, Any], values: dict[str, Any], i: int, slot: int, no_mass: str,
            unchanged: str) -> str:
    """Aktarmadan sonra mil sayfasındaki bilgi. before: mil formunun aktarmadan önceki hali; no_mass: kütle yoksa yazılan."""
    mass = f" {no_mass}" if values["mass_kg"] is None else ""
    return (f"{title} {SLOTS[slot]}a yazıldı: {text}; güç girişi {SLOTS[power_slot(i, slot)]}. Milin gücü "
            f"{_change(before['power_kw'], values['power_kw'])} kW, devri {_change(before['speed_rpm'], values['speed_rpm'])} "
            f"d/dk oldu.{mass} {unchanged}")
