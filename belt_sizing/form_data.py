"""Kayış-kasnak formu ile tasarım dosyası arasındaki dönüşüm. Streamlit'e bağlı değildir, hesap yapmaz.

Form, düz bir sözlüktür. Dosyadan gelen sayılar float ya da None (boş), kullanıcının yazdıkları metindir; sayı yazımının
kuralları mil formununkilerdir. Boş bırakılabilen alanda değeri program seçer; dosyada auto yazmakla o alanı hiç yazmamak
aynıdır, ikisi de formda boş alan ya da "Program seçsin"dir. Kasnağa özel alanların adı `small_` ve `large_` ile başlar.
Dosyanın yazımını (auto, true/false, köşeli liste) gösterecek hatalar burada, formun sözleriyle verilir; öteki
doğrulamalar `input_loader.parse_belt_input` ile yapılır.
"""

from __future__ import annotations

from typing import Any

from shaft_sizing import form_common
from shaft_sizing.form_common import (
    _block,
    _bool,
    _both,
    _choice,
    _merged,
    _name,
    _pair_of,
    _which,
    bore_data,
    bore_fields,
    dump_design,
    read_form,
    report_data,
)
from shaft_sizing.form_data import _dict, _NotRepresentable, _number, _required, _text, is_blank, is_positive
from shaft_sizing.form_words import in_form_words
from shaft_sizing.input_checks import REPORT_FIELDS
from shaft_sizing.input_loader import AUTO, InputError, is_auto

from .formatting import NAMES, plain
from .input_loader import COMMON, FIELDS, MATERIAL_OPTIONAL, MATERIAL_REQUIRED, PULLEY_FIELDS, ROOT, parse_belt_input
from .models import FLAT, TIMING, V, PulleyInput, VInput
from .tables import DRIVERS, MACHINES, PITCHES, PROFILES, flat_materials

PULLEYS = ("small", "large")
OWNERS = tuple(f"{name[:-1]}ğın" for name in NAMES)          # "Küçük kasnağın", "Büyük kasnağın"

# Seçim listeleri; ilk sıradaki, tür değişince görülen ilk değerdir
KINDS = {"Dar V kayışı": V, "Düz kayış": FLAT, "Dişli kayış": TIMING}
KIND_TITLES = {kind: title for title, kind in KINDS.items()}
PROGRAM = "Program seçsin"
POWER, TORQUE = ("Güç", "Küçük kasnaktaki tork")
FACTOR_TABLE, FACTOR_GIVEN = FACTOR_CHOICES = ("Tablodan", "Elle")
RATIO, LARGE = ("Oran d2/d1", "Çap d2")
TEETH = "z1 ve z2"
TEETH_CHOICES = (PROGRAM, TEETH)
PROFILE_CHOICES, PITCH_CHOICES = (PROGRAM, *PROFILES), (PROGRAM, *PITCHES)
MANUAL = "Elle gir"
AUTO_BODY, SOLID, WEB = BODY_CHOICES = ("Otomatik", "Dolu", "Perdeli")

# Biri yazılan alan çiftleri: seçim → (dosyadaki ve formdaki alan, iletideki ad)
LOADS = {POWER: ("power_kw", "Güç"), TORQUE: ("torque_nm", "Küçük kasnaktaki tork")}
SIZES = {RATIO: ("ratio", "Oran d2/d1"), LARGE: ("large_diameter_mm", "Büyük kasnağın çapı d2")}
SERVICE = {"driver": ("Tahrik", DRIVERS), "machine": ("İş makinesi", MACHINES)}
# Elle girilen malzeme: dosyadaki alan → (formdaki alan, iletideki ad, zorunlu mu)
MATERIAL_FIELDS = {
    name: (f"material_{name}", label, name in MATERIAL_REQUIRED)
    for name, label in {**MATERIAL_REQUIRED, **MATERIAL_OPTIONAL}.items()}
WIDTHS = {FLAT: "flat_width_mm", TIMING: "timing_width_mm"}      # genişlik iki türde ayrı alandır

# Boş alanda geçerli olan, soluk yazıyla
CHOSEN_HINT, NONE_HINT, TABLE_HINT, NOT_GIVEN = "program seçer", "yok", "tablodaki değer", "girilmedi"
MAX_BELTS_HINT, NO_BORE_HINT, HUB_HINT = plain(VInput.max_belts), "deliksiz", "deliğin iki katı"
DEFAULT_DENSITY = PulleyInput().density[0]
# Hesabın iletilerinde dosya yazımını gösteren parçalar → formdaki karşılığı
FORM_WORDS = {
    "'belt_drive.center_distance_mm' değerini büyütün ya da auto yazın": "Eksen aralığını büyütün ya da boş bırakın",
    "çapı 'belt_drive.large_diameter_mm' ile kendiniz yazın": "“Çap d2”yi seçip çapı kendiniz girin",
    "Kayış sayısı ('belt_drive.max_belts')": "En çok kayış sayısı"}


def pulley_field(i: int, name: str) -> str:
    """Kasnağa (0 küçük, 1 büyük) özel alanın formdaki adı."""
    return f"{PULLEYS[i]}_{name}"


def has_bore(form: dict[str, Any], i: int) -> bool:
    """Göbek deliği girilmiş mi? Yuva yalnız o zaman açılabilir."""
    return form_common.has_bore(form, pulley_field, i)


def hub_hint(form: dict[str, Any], i: int) -> str:
    return HUB_HINT if has_bore(form, i) else NONE_HINT


def form_words(text: str) -> str:
    """Hesabın iletisi, dosyadaki alan adları yerine formdaki karşılıklarıyla."""
    return in_form_words(text, FORM_WORDS, lambda _, i: NAMES[i - 1].lower())


# --------------------------------------------------------------------------- dosya → form

def _free(value: Any) -> float | None:
    """Program seçebilen sayı: auto ile yazılmamış olan aynıdır, boş alan."""
    return None if is_auto(value) else _number(value)


def _listed(value: Any, names: tuple[str, ...]) -> str:
    """Listedeki ad ya da "Program seçsin"."""
    return PROGRAM if value is None or is_auto(value) else _name(value, names)


def _convert_material(item: Any) -> dict[str, Any]:
    form: dict[str, Any] = {field: None for field, *_ in MATERIAL_FIELDS.values()}
    if isinstance(item, dict):
        _dict(item, set(MATERIAL_FIELDS))
        return form | {field: _number(item.get(name)) for name, (field, *_) in MATERIAL_FIELDS.items()} | {"material": MANUAL}
    return form | {"material": _name(item, flat_materials())}


def _convert_pulleys(belt: dict[str, Any]) -> dict[str, Any]:
    given = _block(belt, "pulleys", PULLEY_FIELDS)
    form = bore_fields(given, pulley_field, _number)
    columns = {name: _both(given.get(name), _free) for name in ("web_mm", "hub_diameter_mm")}
    columns["density_kg_m3"] = _both(given.get("density_kg_m3"), _number)
    for i in (0, 1):
        web, hub, density = (column[i] for column in columns.values())
        form[pulley_field(i, "body")] = AUTO_BODY if web is None else SOLID if web == 0 else WEB
        form |= {pulley_field(i, "web_mm"): web or None, pulley_field(i, "hub_diameter_mm"): hub,
                 pulley_field(i, "density_kg_m3"): density}
    return form


def _convert(data: Any) -> dict[str, Any]:
    top = _dict(data, {ROOT, "report"})
    belt = top.get(ROOT)
    kind = _name(belt.get("type"), KIND_TITLES) if isinstance(belt, dict) else None
    if kind is None:                             # türü bilinmeyen dosyanın hangi alanları taşıyacağı da bilinmez
        raise _NotRepresentable
    _dict(belt, {*COMMON, *FIELDS[kind]})
    form: dict[str, Any] = {"kind": KIND_TITLES[kind], "speed_rpm": _number(belt.get("speed_rpm")), "load": _which(belt, LOADS)}
    form |= {field: _number(belt.get(field)) for field, _ in LOADS.values()}

    if "service_factor" in belt and "service" in belt:
        raise _NotRepresentable
    service = _block(belt, "service", (*SERVICE, "hours_per_day"))
    form["factor"] = FACTOR_GIVEN if "service_factor" in belt else FACTOR_TABLE
    form["service_factor"] = _number(belt.get("service_factor"))
    form |= {name: _name(service.get(name), names) for name, (_, names) in SERVICE.items()}
    form["hours_per_day"] = _number(service.get("hours_per_day"))

    form["size"] = _which(belt, SIZES)
    form |= {field: _number(belt.get(field)) for field, _ in SIZES.values()}
    form |= {field: _free(belt.get(field)) for field in ("center_distance_mm", "small_diameter_mm", "belts")}
    form |= {field: _number(belt.get(field)) for field in ("max_belts", "belt_length_mm", "belt_teeth", "thickness_mm", "friction")}
    if form["belts"] is not None and form["max_belts"] is not None:
        raise _NotRepresentable
    form |= {"profile": _listed(belt.get("profile"), PROFILES), "pitch": _listed(belt.get("pitch"), PITCHES)}
    form |= {field: _free(belt.get("width_mm")) if kind == own else None for own, field in WIDTHS.items()}
    form["crossed"] = _bool(belt.get("crossed", False))
    form |= _convert_material(belt.get("material"))

    teeth = None if is_auto(belt.get("teeth")) else belt.get("teeth")
    if teeth is not None and "ratio" in belt:
        raise _NotRepresentable
    form["teeth"] = PROGRAM if teeth is None else TEETH
    form["z1"], form["z2"] = _pair_of(teeth, _number)

    form |= _convert_pulleys(belt)
    report = _dict(top.get("report"), set(REPORT_FIELDS))
    return form | {field: _text(report.get(field)) for field in REPORT_FIELDS}


def form_from_data(data: Any) -> dict[str, Any]:
    """Tasarım dosyasından okunmuş sözlüğü forma çevirir (bkz. shaft_sizing.form_common.read_form)."""
    return read_form(data, ROOT, parse_belt_input, _convert, "Tasarım dosyasının yapısı kayış-kasnak girdisine uymuyor.")


# --------------------------------------------------------------------------- form → dosya

def _filled(form: dict[str, Any], **fields: tuple[str, str]) -> dict[str, int | float]:
    """Boş bırakılabilen alanlardan dolu olanlar. fields: dosyadaki alan → (formdaki alan, iletideki ad)."""
    return {name: _required(form[field], label) for name, (field, label) in fields.items() if not is_blank(form[field])}


def _distance(form: dict[str, Any]) -> dict[str, int | float]:
    return _filled(form, center_distance_mm=("center_distance_mm", "Eksen aralığı a"))


def _large(form: dict[str, Any]) -> dict[str, int | float]:
    field, label = SIZES[form["size"]]
    return {field: _required(form[field], label)}


def _own_belt(form: dict[str, Any], field: str, label: str, ready: bool, needed: str) -> dict[str, int | float]:
    """Eldeki kayışın boyu ya da diş sayısı. ready: ona gereken seçimler (needed) yapılmış."""
    if is_blank(form[field]):
        return {}
    if not ready:
        raise InputError(f"{label} için {needed} girilmelidir; bunları program seçemez.")
    if not is_blank(form["center_distance_mm"]):
        raise InputError(f"{label} ile eksen aralığı a birlikte girilemez: a, kayışın boyundan bulunur. Birini boş bırakın.")
    return {field: _required(form[field], label)}


def _v_data(form: dict[str, Any]) -> dict[str, Any]:
    if form["size"] == LARGE and not is_blank(form["large_diameter_mm"]) and is_blank(form["small_diameter_mm"]):
        raise InputError("Büyük kasnağın çapı d2 girilmişse küçük kasnağın çapı d1 de girilmelidir. d1'i girin ya da "
                         f"“{RATIO}”i seçin.")
    chosen = {} if form["profile"] == PROGRAM else {"profile": form["profile"]}
    small = _filled(form, small_diameter_mm=("small_diameter_mm", "Küçük kasnağın çapı d1"))
    belts = _filled(form, belts=("belts", "Kayış sayısı z")) or _filled(form, max_belts=("max_belts", "En çok kayış sayısı"))
    return {**chosen, **small, **_large(form), **belts, **_distance(form),
            **_own_belt(form, "belt_length_mm", "Eldeki kayışın boyu L", bool(chosen and small), "kesit ve küçük kasnağın çapı d1 de")}


def _material(form: dict[str, Any]) -> str | dict[str, Any]:
    if (name := _choice(form["material"], "Kayışın malzemesi")) != MANUAL:
        return name
    return {name: _required(form[field], label) for name, (field, label, needed) in MATERIAL_FIELDS.items()
            if needed or not is_blank(form[field])}


def _flat_data(form: dict[str, Any]) -> dict[str, Any]:
    result = {"small_diameter_mm": _required(form["small_diameter_mm"], "Küçük kasnağın çapı d1"), **_large(form),
              **_distance(form), "material": _material(form)}
    if form["material"] == MANUAL or not is_blank(form["friction"]):
        result["friction"] = _required(form["friction"], "Sürtünme katsayısı μ")
    result["thickness_mm"] = _required(form["thickness_mm"], "Kayışın kalınlığı s")
    return result | _filled(form, width_mm=(WIDTHS[FLAT], "Genişlik b")) | ({"crossed": True} if form["crossed"] else {})


def _timing_data(form: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {} if form["pitch"] == PROGRAM else {"pitch": form["pitch"]}
    by_teeth = form["teeth"] == TEETH
    if by_teeth:
        z1, z2 = (_required(form[z], f"Diş sayısı {z}") for z in ("z1", "z2"))
        if z1 > z2:
            raise InputError(f"Küçük kasnak önce yazılır, z1 ≤ z2 olmalı (girilen: z1 = {plain(z1)}, z2 = {plain(z2)}). İki "
                             "değerin yerini değiştirin; devir ve yük de küçük kasnağındır.")
        result["teeth"] = [z1, z2]
    else:
        result["ratio"] = _required(form["ratio"], "Oran z2/z1")
    if width := _filled(form, width_mm=(WIDTHS[TIMING], "Genişlik b")):
        if form["pitch"] == PROGRAM:
            raise InputError("Genişlik b girilmişse hatve de seçilmelidir. Hatveyi seçin ya da genişliği boş bırakın.")
        result |= width
    return {**result, **_distance(form),
            **_own_belt(form, "belt_teeth", "Eldeki kayışın diş sayısı zb", by_teeth and form["pitch"] != PROGRAM,
                        "hatve ve diş sayıları da")}


def _service(form: dict[str, Any]) -> dict[str, Any]:
    if form["factor"] == FACTOR_GIVEN:
        return {"service_factor": _required(form["service_factor"], "İşletme faktörü C")}
    return {"service": {**{name: _choice(form[name], label) for name, (label, _) in SERVICE.items()},
                        "hours_per_day": _required(form["hours_per_day"], "Günde çalışma süresi")}}


def _web(form: dict[str, Any], i: int) -> int | float | str:
    body = form[pulley_field(i, "body")]
    if body != WEB:
        return 0 if body == SOLID else AUTO
    label = f"{NAMES[i]}, perde kalınlığı S"
    web = _required(form[pulley_field(i, "web_mm")], label)
    if web <= 0:
        raise InputError(f"{label} sıfırdan büyük olmalı. Dolu gövde için “{SOLID}”yu seçin.")
    if not has_bore(form, i) and is_blank(form[pulley_field(i, "hub_diameter_mm")]):
        raise InputError(f"{OWNERS[i]} perdesi için göbek çapı gerekir: deliği ya da göbek çapı Dh'yi girin ya da gövdeyi "
                         f"“{AUTO_BODY}” yapın.")
    return web


def _pulleys(form: dict[str, Any]) -> dict[str, Any]:
    """Kasnak gövdeleri: yalnız girilenler; iki kasnağınki eşitse tek değer."""
    def optional(i: int, name: str, label: str, empty: Any) -> Any:
        text = form[pulley_field(i, name)]
        return empty if is_blank(text) else _required(text, f"{NAMES[i]}, {label}")

    result = bore_data(form, pulley_field, NAMES, OWNERS)
    webs = [_web(form, i) for i in (0, 1)]
    hubs = [AUTO if form[pulley_field(i, "body")] == SOLID else optional(i, "hub_diameter_mm", "göbek çapı Dh", AUTO) for i in (0, 1)]
    for name, values in (("web_mm", webs), ("hub_diameter_mm", hubs)):
        if values != [AUTO, AUTO]:
            result[name] = _merged(*values)
    if not all(is_blank(form[pulley_field(i, "density_kg_m3")]) for i in (0, 1)):
        result["density_kg_m3"] = _merged(*(optional(i, "density_kg_m3", "yoğunluk", int(DEFAULT_DENSITY)) for i in (0, 1)))
    return result


def form_to_data(form: dict[str, Any]) -> dict[str, Any]:
    """Formu parse_belt_input'a verilecek sözlüğe çevirir. Boş zorunlu alanda ya da seçilmemiş listede InputError verir.

    Yalnız seçili türün ve seçili seçeneklerin alanları yazılır; programın seçeceği alanlar yazılmaz."""
    kind = KINDS[form["kind"]]
    field, label = LOADS[form["load"]]
    belt: dict[str, Any] = {"type": kind, field: _required(form[field], label),
                            "speed_rpm": _required(form["speed_rpm"], "Küçük kasnağın devri n1")}
    belt |= {V: _v_data, FLAT: _flat_data, TIMING: _timing_data}[kind](form)
    belt |= _service(form)
    if pulleys := _pulleys(form):
        belt["pulleys"] = pulleys
    data: dict[str, Any] = {ROOT: belt}
    if report := report_data(form):
        data["report"] = report
    return data


def dump_yaml(data: dict[str, Any]) -> bytes:
    """İndirilecek tasarım dosyası."""
    return dump_design(data, "Kayış-kasnak")
