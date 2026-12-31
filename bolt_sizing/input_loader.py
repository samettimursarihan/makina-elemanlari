"""Cıvata bağlantısının tasarım dosyasını okur, doğrular ve JointInput'a çevirir (mm, N, N·mm, MPa)."""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from shaft_sizing.input_checks import (
    PairWords,
    _above_zero,
    _at_least,
    _both,
    _exactly_one,
    _in_range,
    _integer,
    _name,
    _parse_report,
    _two_items,
    read_design,
)
from shaft_sizing.input_loader import AUTO, InputError, _as_number, _check_keys, is_auto, refuse_other_design
from shaft_sizing.text_report import plain
from shaft_sizing.verdict import TOL

from .models import (
    FORCE,
    LOAD_MULTIPLE,
    TORQUE,
    YIELD_RATIO,
    BoltBody,
    Gasket,
    GripInput,
    GroupInput,
    JointInput,
    Layer,
    Preload,
    Settling,
    Tapped,
)
from .stiffness import bearing_diameter, hole_diameter
from .tables import ENGAGEMENT, GRADES, MAX_ROUGHNESS, STEEL_MODULUS, THREADS

ROOT = "bolted_joint"
FIELDS = ("size", "grade", "count", "axial_n", "pressure", "shear_n", "group", "load_ratio", "grip", "stiffness_ratio",
          "load_plane_factor", "bolt", "tapped", "friction", "bearing_friction_diameter_mm", "joint", "preload", "settling",
          "min_clamp_n", "safety", "fatigue_limit_mpa", "thread_pressure_mpa")
BLOCKS = {                                   # alt blok → (zorunlu, isteğe bağlı alanlar)
    "pressure": (("pressure_bar", "diameter_mm"), ()),
    "group": (("positions_mm", "force_n", "point_mm"), ()),
    "grip": (("layers",), ("gasket", "outer_diameter_mm", "hole_mm", "bearing_diameter_mm", "area_mm2", "stiffness_n_mm")),
    "bolt": ((), ("segments_mm", "length_mm", "modulus_mpa")),
    "tapped": (("depth_mm",), ("material",)),
    "joint": ((), ("friction", "surfaces")),
    "preload": ((), (FORCE, TORQUE, YIELD_RATIO, LOAD_MULTIPLE)),
    "settling": ((), ("um", "roughness_um")),
    "safety": ((), ("yield", "fatigue", "slip")),
}
THREAD_ROOT = "d3"                           # şaft parçasının çapı yerine: dişli kısım
GASKET_FIELDS = ("thickness_mm", "modulus_mpa", "area_mm2")
LOADS = ("axial_n", "pressure", "shear_n", "group")
NEEDS_SIZE = ("grip.hole_mm", "grip.bearing_diameter_mm", "bearing_friction_diameter_mm", "bolt.segments_mm", "bolt.length_mm")
NEEDS_LOAD = ("load_ratio", "min_clamp_n", "load_plane_factor")
FRICTION = PairWords("[dişte, baş altında]", ("dişte", "baş altında"), "yüzey", "yüzeye", "baş altında")
MAX_COUNT = 200
MAX_LAYERS = 10
BAR = 0.1                                    # [MPa]


def _path(name: str) -> str:
    return f"{ROOT}.{name}"


def _together(first: str, second: str, why: str) -> InputError:
    return InputError(f"'{_path(first)}' ile '{_path(second)}' birlikte verilemez: {why}")


def _list(value: Any, path: str, low: int, high: int, what: str) -> list:
    if not isinstance(value, list) or not low <= len(value) <= high:
        raise InputError(f"'{path}' {low}…{high} öğeli bir liste olmalı: {what} (girilen: {_shown(value)}).")
    return value


def _shown(value: Any) -> str:
    return f"{len(value)} öğeli liste" if isinstance(value, list) else repr(value)


def _numbers(value: Any, path: str, count: int, what: str) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) != count:
        raise InputError(f"'{path}' {count} öğeli bir liste olmalı: {what} (girilen: {value!r}).")
    return tuple(_as_number(v, f"{path}[{i}]") for i, v in enumerate(value, start=1))


def _positive_pair(value: Any, path: str, words: PairWords, labels: tuple[str, str]) -> tuple[float, float]:
    first, second = _two_items(value, path, words)
    return _above_zero(first, f"{path}[1]", labels[0]), _above_zero(second, f"{path}[2]", labels[1])


# ------------------------------------------------------------------ alt bloklar

def _parse_group(given: dict[str, Any]) -> GroupInput:
    path = _path("group")
    items = _list(given["positions_mm"], f"{path}.positions_mm", 2, MAX_COUNT, "[[x, y], …], her cıvata için bir yer")
    positions = tuple(_numbers(item, f"{path}.positions_mm[{i}]", 2, "[x, y]") for i, item in enumerate(items, start=1))
    seen: dict[tuple[float, float], int] = {}
    for i, place in enumerate(positions, start=1):
        if place in seen:
            raise InputError(f"'{path}.positions_mm': {seen[place]}. ve {i}. cıvata aynı yerde ({plain(place[0])}; "
                             f"{plain(place[1])}). Birini silin ya da yerini değiştirin.")
        seen[place] = i
    force = _numbers(given["force_n"], f"{path}.force_n", 3, "[Fx, Fy, Fz]")
    if not any(force):
        raise InputError(f"Gruba etkiyen kuvvetin ('{path}.force_n') üç bileşeni de 0. Fx, Fy ya da Fz'den en az birini girin.")
    return GroupInput(positions, force, _numbers(given["point_mm"], f"{path}.point_mm", 3, "[x, y, z]"))


def _parse_layer(item: Any, path: str) -> Layer:
    if not isinstance(item, list):
        return Layer(_above_zero(item, path, "Parçanın kalınlığı"))
    words = PairWords("[kalınlık, E]", ("", ""), "", "", "")
    return Layer(*_positive_pair(item, path, words, ("Parçanın kalınlığı", "Parçanın elastiklik modülü E")), given=True)


def _parse_grip(given: dict[str, Any]) -> GripInput:
    path = _path("grip")
    layers = _list(given["layers"], f"{path}.layers", 1, MAX_LAYERS, "her parça için kalınlık ya da [kalınlık, E]")
    gasket = None
    if "gasket" in given:
        _check_keys(given["gasket"], dict.fromkeys(GASKET_FIELDS), f"{path}.gasket")
        gasket = Gasket(*(_above_zero(given["gasket"][name], f"{path}.gasket.{name}", label) for name, label in zip(
            GASKET_FIELDS, ("Contanın kalınlığı", "Contanın elastiklik modülü E", "Contanın bir cıvataya düşen alanı"))))
    ways = [name for name in ("outer_diameter_mm", "area_mm2", "stiffness_n_mm") if name in given]
    if len(ways) > 1:
        names = " ile ".join(f"'{path}.{name}'" for name in ways)
        raise InputError(f"{names} birlikte verilemez: parçaların rijitliği bunlardan yalnız biriyle bulunur. Birini bırakın.")
    if "stiffness_n_mm" in given and gasket is not None:
        raise _together("grip.stiffness_n_mm", "grip.gasket", "elle girilen rijitlik contayı da içerir. Birini silin.")

    def optional(name: str, label: str) -> float | None:
        return _above_zero(given[name], f"{path}.{name}", label) if name in given else None
    return GripInput(
        tuple(_parse_layer(item, f"{path}.layers[{i}]") for i, item in enumerate(layers, start=1)), gasket,
        outer_diameter=optional("outer_diameter_mm", "Parçaların dış çapı DA"), hole=optional("hole_mm", "Deliğin çapı dh"),
        bearing_diameter=optional("bearing_diameter_mm", "Başın oturma çapı dw"),
        area=optional("area_mm2", "Eşdeğer silindirin alanı AD"), stiffness=optional("stiffness_n_mm", "Parçaların rijitliği CD"))


def is_thread_root(value: Any) -> bool:
    """Şaft parçasının çapı yerine d3 mü yazılmış?"""
    return isinstance(value, str) and value.strip().lower() == THREAD_ROOT


def _parse_segment(item: Any, path: str) -> tuple[float | None, float]:
    diameter, length = _two_items(item, path, PairWords("[çap, boy]", ("", ""), "", "", ""))
    if isinstance(diameter, str) and not is_thread_root(diameter):
        raise InputError(f"'{path}[1]' bir sayı ya da {THREAD_ROOT} (dişli kısım) olmalı (girilen: {diameter!r}).")
    return (None if is_thread_root(diameter) else _above_zero(diameter, f"{path}[1]", "Şaft parçasının çapı"),
            _above_zero(length, f"{path}[2]", "Şaft parçasının boyu"))


def _parse_bolt(given: dict[str, Any]) -> BoltBody:
    path = _path("bolt")
    if "segments_mm" in given and "length_mm" in given:
        raise _together("bolt.segments_mm", "bolt.length_mm", "parçalı yazılan şaftta boylar zaten bellidir. Birini silin.")
    segments = length = None
    if "segments_mm" in given:
        items = given["segments_mm"]
        if not isinstance(items, list) or not items:
            raise InputError(f"'{path}.segments_mm' bir liste olmalı: [[çap, boy], …] (girilen: {items!r}).")
        segments = tuple(_parse_segment(item, f"{path}.segments_mm[{i}]") for i, item in enumerate(items, start=1))
    if "length_mm" in given:
        length = _above_zero(given["length_mm"], f"{path}.length_mm", "Cıvatanın boyu")
    return BoltBody(segments, length, _above_zero(given.get("modulus_mpa", STEEL_MODULUS), f"{path}.modulus_mpa",
                                                  "Cıvatanın elastiklik modülü E"))


def _parse_tapped(given: dict[str, Any]) -> Tapped:
    path = _path("tapped")
    material = None
    if "material" in given:
        material = _name(given["material"], f"{path}.material", "malzeme", tuple(ENGAGEMENT),
                         " Listede yoksa alanı silin; vidalama derinliği denetlenmez.")
    return Tapped(_above_zero(given["depth_mm"], f"{path}.depth_mm", "Vidalama derinliği"), material)


def _parse_preload(value: Any) -> Preload:
    path, names = _path("preload"), BLOCKS["preload"][1]
    if is_auto(value):
        return Preload()
    if not isinstance(value, dict):
        raise InputError(f"'{path}' {AUTO} ya da {', '.join(f'{{{name}}}' for name in names)} bloklarından biri olmalı "
                         f"(girilen: {value!r}).")
    _check_keys(value, {}, path, set(names))
    if len(value) != 1:
        raise InputError(f"'{path}' içinde {', '.join(names)} alanlarından tam biri yazılmalı "
                         f"(girilen: {', '.join(value) or 'hiçbiri'}).")
    (kind, number), = value.items()
    where = f"{path}.{kind}"
    if kind == YIELD_RATIO:
        return Preload(kind, _in_range(number, where, "Montajda akma sınırının kullanılan oranı", 0.05, 1))
    label = {FORCE: "Ön gerilme kuvveti", TORQUE: "Sıkma momenti", LOAD_MULTIPLE: "Ön gerilmenin eksenel yüke oranı"}[kind]
    return Preload(kind, _above_zero(number, where, label) * (1e3 if kind == TORQUE else 1))


def _parse_settling(given: dict[str, Any]) -> Settling:
    path = _path("settling")
    if _exactly_one(given, ("um", "roughness_um"), path) == "um":
        return Settling(loss=_at_least(given["um"], f"{path}.um", "Oturma [µm]", 0))
    return Settling(roughness=_above_zero(given["roughness_um"], f"{path}.roughness_um", "Yüzey pürüzlülüğü Rz [µm]", MAX_ROUGHNESS))


# ------------------------------------------------------------------ birlikte yazılamayan ve gerekli alanlar

def _check_combinations(joint: dict[str, Any], given: frozenset[str], size: str | None, preload: Preload) -> None:
    if size is None and (names := [name for name in NEEDS_SIZE if name in given]):
        raise InputError(f"'{_path(names[0])}' yalnız cıvatanın ölçüsü verildiyse yazılabilir: '{_path('size')}' {AUTO} iken her "
                         f"ölçünün kendi değeri kullanılır. Ölçüyü yazın ya da bu alanı silin.")
    if "group" in joint:
        for name in ("count", "axial_n", "pressure", "shear_n"):
            if name in joint:
                raise _together("group", name, "grupta cıvata sayısı yerlerden, yükler force_n'den bulunur. Birini silin.")
    if "axial_n" in joint and "pressure" in joint:
        raise _together("axial_n", "pressure", "eksenel kuvvet basınçtan bulunur. Birini silin.")
    if "grip" in joint and "stiffness_ratio" in joint:
        raise _together("grip", "stiffness_ratio", "CD/Cz sıkılan parçalardan hesaplanır. Birini silin.")
    for name in ("bolt", "settling"):
        if name in joint and "grip" not in joint:
            raise InputError(f"'{_path(name)}' yalnız '{_path('grip')}' ile birlikte yazılabilir. Sıkılan parçaları girin ya da "
                             "bu alanı silin.")
    if not any(name in joint for name in LOADS):
        if preload.kind not in (FORCE, TORQUE, YIELD_RATIO):
            raise InputError(f"Bağlantıda yük yok; ön gerilme yükten bulunamaz. '{_path('preload')}' için {FORCE}, {TORQUE} ya da "
                             f"{YIELD_RATIO} yazın ya da {', '.join(LOADS)} alanlarından biriyle yük girin.")
        if names := [name for name in NEEDS_LOAD if name in joint]:
            raise InputError(f"'{_path(names[0])}' yalnız yük varken yazılabilir. Yük ({', '.join(LOADS)}) girin ya da bu alanı "
                             "silin.")


def _check_bearing(grip: GripInput, size: str) -> None:
    head, hole = bearing_diameter(grip, THREADS[size]), hole_diameter(grip, THREADS[size])
    if (grip.hole is not None or grip.bearing_diameter is not None) and head <= hole * (1 + TOL):
        field = "bearing_diameter_mm" if grip.bearing_diameter is not None else "hole_mm"
        raise InputError(f"'{_path(f'grip.{field}')}': başın oturma çapı delikten büyük olmalı (dw = {plain(head)} mm, dh = "
                         f"{plain(hole)} mm).")


def _check_hole(grip: GripInput, body: BoltBody, size: str) -> None:
    """Cıvata ve şaftının her parçası delikten geçmelidir."""
    thread = THREADS[size]
    hole = hole_diameter(grip, thread)
    if hole < thread.d * (1 - TOL):
        raise InputError(f"'{_path('grip.hole_mm')}': delik cıvatadan küçük olamaz (dh = {plain(hole)} mm, {size} için d = "
                         f"{plain(thread.d)} mm).")
    for i, (diameter, _) in enumerate(body.segments or (), start=1):
        if diameter is not None and diameter > hole * (1 + TOL):
            raise InputError(f"'{_path('bolt.segments_mm')}[{i}][1]': şaft parçası deliğe sığmıyor (çap {plain(diameter)} mm, dh = "
                             f"{plain(hole)} mm).")


# ------------------------------------------------------------------ dosya

def _given_fields(joint: dict[str, Any]) -> frozenset[str]:
    """Yazılı alanlar; alt bloklardakiler 'grip.hole_mm' biçiminde."""
    inner = (f"{name}.{field}" for name in BLOCKS if isinstance(joint.get(name), dict) for field in joint[name])
    return frozenset((*joint, *inner))


def _parse_grade(value: Any) -> str | None:
    if is_auto(value):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = f"{_as_number(value, _path('grade')):g}"
    return _name(value, _path("grade"), "kalite", (*GRADES, AUTO))


def parse_bolt_input(data: Any) -> JointInput:
    """Tasarım dosyasından okunmuş sözlüğü (bolted_joint dahil, dosyanın tamamı) doğrular."""
    if isinstance(data, dict) and ROOT not in data:
        refuse_other_design(data, "bearings", "elements", "gear_pair", "belt_drive")
    _check_keys(data, {ROOT: None}, optional={"report"})
    joint = data[ROOT]
    _check_keys(joint, {}, ROOT, set(FIELDS))
    for name, (required, optional) in BLOCKS.items():
        if name in joint and name != "preload":
            _check_keys(joint[name], dict.fromkeys(required), _path(name), set(optional))

    size = joint.get("size", AUTO)
    size = None if is_auto(size) else _name(size, _path("size"), "ölçü", (*THREADS, AUTO))
    preload, given = _parse_preload(joint.get("preload", AUTO)), _given_fields(joint)
    _check_combinations(joint, given, size, preload)

    def optional(name: str, check: Callable[..., Any], *args: Any) -> dict[str, Any]:
        """Yazılıysa {JointInput alanı: denetlenmiş değer}; yazılmadıysa varsayılan kalır."""
        field, *rest = args
        *block, key = name.split(".")
        source = joint.get(block[0], {}) if block else joint
        return {field: check(source[key], _path(name), *rest)} if key in source else {}

    pressure = axial = None
    if "pressure" in joint:
        pressure = tuple(_above_zero(joint["pressure"][name], _path(f"pressure.{name}"), label)
                         for name, label in (("pressure_bar", "Basınç"), ("diameter_mm", "Basıncın etkidiği çap")))
        axial = pressure[0] * BAR * math.pi / 4 * pressure[1] * pressure[1]
    elif "axial_n" in joint:
        axial = _above_zero(joint["axial_n"], _path("axial_n"), "Eksenel kuvvet")
    group = _parse_group(joint["group"]) if "group" in joint else None
    friction = _both(joint.get("friction", JointInput.thread_friction), _path("friction"),
                     lambda v, p: _in_range(v, p, "Sürtünme katsayısı μ", 0.05, 0.5), FRICTION)
    inp = JointInput(
        size=size, grade=_parse_grade(joint.get("grade", AUTO)), axial=axial, pressure=pressure, group=group,
        count=len(group.positions) if group else _integer(joint.get("count", 1), _path("count"), "Cıvata sayısı", 1, MAX_COUNT),
        grip=_parse_grip(joint["grip"]) if "grip" in joint else None,
        bolt=_parse_bolt(joint["bolt"]) if "bolt" in joint else BoltBody(),
        tapped=_parse_tapped(joint["tapped"]) if "tapped" in joint else None,
        thread_friction=friction[0], head_friction=friction[1], preload=preload,
        settling=_parse_settling(joint["settling"]) if "settling" in joint else None,
        **optional("shear_n", _above_zero, "shear", "Enine kuvvet"),
        **optional("load_ratio", _in_range, "load_ratio", "Yük oranı R (en küçük / en büyük)", -1, 1),
        **optional("stiffness_ratio", _above_zero, "stiffness_ratio", "Rijitlik oranı CD/Cz"),
        **optional("load_plane_factor", _in_range, "load_plane_factor", "Yükün etkidiği düzlemlerin faktörü n", 0, 1),
        **optional("bearing_friction_diameter_mm", _above_zero, "bearing_friction_diameter", "Baş altı sürtünme çapı DK"),
        **optional("joint.friction", _in_range, "joint_friction", "Parçalar arasındaki sürtünme katsayısı μT", 0.05, 1),
        **optional("joint.surfaces", _integer, "surfaces", "Sürtünen yüzey sayısı i", 1, 10),
        **optional("min_clamp_n", _at_least, "min_clamp", "En küçük sıkma kuvveti", 0),
        **optional("safety.yield", _in_range, "yield_safety", "Akma emniyeti", 1, 10),
        **optional("safety.fatigue", _in_range, "fatigue_safety", "Yorulma emniyeti", 1, 10),
        **optional("safety.slip", _in_range, "slip_safety", "Kayma emniyeti", 1, 10),
        **optional("fatigue_limit_mpa", _above_zero, "fatigue_limit", "Yorulma dayanımı σA"),
        **optional("thread_pressure_mpa", _above_zero, "thread_pressure", "Dişte izin verilen yüzey basıncı"),
        given=given, **_parse_report(data))
    if inp.grip is not None and size is not None:
        _check_hole(inp.grip, inp.bolt, size)
        _check_bearing(inp.grip, size)
    if inp.has_axial and inp.grip is None and inp.stiffness_ratio is None:
        raise InputError(f"Cıvatalara eksenel kuvvet geliyor; yükün ne kadarının cıvataya gittiği rijitliklerden bulunur. Sıkılan "
                         f"parçaları '{_path('grip')}' ile ya da CD/Cz oranını '{_path('stiffness_ratio')}' ile girin.")
    return inp


def load_bolt_input(path: str | Path) -> JointInput:
    """Cıvata bağlantısının tasarım dosyasını okur ve doğrular."""
    return parse_bolt_input(read_design(path))
