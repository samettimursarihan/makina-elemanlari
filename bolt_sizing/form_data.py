"""Cıvata bağlantısı formu ile tasarım dosyası arasındaki dönüşüm. Streamlit'e bağlı değildir, hesap yapmaz.

Form, düz bir sözlüktür; tablolar satır sözlüklerinin listesidir. Dosyadan gelen sayılar float ya da None (boş), kullanıcının
yazdıkları metindir; sayı yazımının kuralları mil formununkilerdir. Boş alanda varsayılan geçerlidir ya da değeri program
seçer; dosyaya yazılmaz. Seçimler yüzünden gizlenen alan da yazılmaz ama formda durur. Dosyanın yazımını (auto, liste)
gösterecek hatalar burada, formun sözleriyle verilir; öteki doğrulamalar `input_loader.parse_bolt_input` ile yapılır.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from shaft_sizing.form_common import _block, _both, _merged, _name, _which, dump_design, read_form, report_data
from shaft_sizing.form_data import (
    _dict,
    _filled,
    _list,
    _NotRepresentable,
    _number,
    _required,
    _table,
    _table_value,
    _text,
    is_blank,
)
from shaft_sizing.form_words import in_form_words
from shaft_sizing.input_checks import REPORT_FIELDS
from shaft_sizing.input_loader import InputError, is_auto
from shaft_sizing.text_report import plain

from .input_loader import (
    BLOCKS,
    FIELDS,
    GASKET_FIELDS,
    MAX_COUNT,
    MAX_LAYERS,
    ROOT,
    THREAD_ROOT,
    is_thread_root,
    parse_bolt_input,
)
from .models import FORCE, LOAD_MULTIPLE, TORQUE, YIELD_RATIO, JointInput
from .report import size_text
from .tables import ENGAGEMENT, GRADES, STEEL_MODULUS, THREADS

# Seçim listeleri; ilk sıradaki, dosyada yazılı olmayan bölümün formdaki ilk değeridir
PROGRAM = "Program seçsin"
ALIKE, GROUP = LOADING_CHOICES = ("Eş yüklü cıvatalar", "Cıvata grubu")
NO_AXIAL, AXIAL, PRESSURE = AXIAL_CHOICES = ("Yok", "Kuvvet", "Basınç ve çap")
SIZES = {size_text(name): name for name in THREADS}          # "M12×1,25" → "M12x1.25"
SIZE_CHOICES, GRADE_CHOICES = (PROGRAM, *SIZES), (PROGRAM, *GRADES)
NUT, TAPPED = NUT_CHOICES = ("Somun", "Gövdeye açılmış diş")
UNCHECKED = "Denetlenmesin"
BODY_MATERIALS = (UNCHECKED, *ENGAGEMENT)
PARTS, RATIO, NOT_GIVEN = STIFFNESS_CHOICES = ("Sıkılan parçalardan", "CD/Cz elle", "Girilmedi")
OUTER, AREA, STIFFNESS = PARTS_CHOICES = ("Dış çap DA", "Alan AD", "Rijitlik CD")
LENGTH, SEGMENTS = "Boy l", "Şaft parçaları"
BODY_CHOICES = (PROGRAM, LENGTH, SEGMENTS)
FOUND, IGNORED = "Program bulsun", "Hesaba katma"

# Biri yazılan alanlar: seçim → (dosyadaki alan, formdaki alan, iletideki ad)
PRELOADS = {"Kuvvet FM": (FORCE, "preload_n", "Ön gerilme kuvveti FM"), "Sıkma momenti": (TORQUE, "torque_nm", "Sıkma momenti Ms"),
            "Akma oranı": (YIELD_RATIO, "yield_ratio", "Akma sınırının kullanılan oranı"),
            "Yükün katı": (LOAD_MULTIPLE, "load_multiple", "Ön gerilmenin eksenel yüke oranı")}
SETTLINGS = {"Pürüzlülük Rz": ("roughness_um", "roughness_um", "Yüzey pürüzlülüğü Rz"),
             "Oturma δo": ("um", "settling_um", "Oturma δo")}
PARTS_FIELDS = {OUTER: ("outer_diameter_mm", "Parçaların dış çapı DA"), AREA: ("area_mm2", "Eşdeğer silindirin alanı AD"),
                STIFFNESS: ("stiffness_n_mm", "Parçaların rijitliği CD")}
PRELOAD_CHOICES, SETTLING_CHOICES = (FOUND, *PRELOADS), (IGNORED, *SETTLINGS)

FORCES = {"force_x": "Fx", "force_y": "Fy", "force_z": "Fz"}
POINTS = {"point_x": "X", "point_y": "Y", "point_z": "Z"}
SAFETY = {"yield": ("safety_yield", "Akma emniyeti"), "fatigue": ("safety_fatigue", "Yorulma emniyeti"),
          "slip": ("safety_slip", "Kayma emniyeti")}
GASKET = {name: (f"gasket_{name}", label) for name, label in zip(
    GASKET_FIELDS, ("Contanın kalınlığı", "Contanın elastiklik modülü E", "Contanın bir cıvataya düşen alanı"))}
# Ön eki olmayan, boş bırakılabilen alanlar: dosyadaki yol → (formdaki alan, iletideki ad)
OPTIONAL = {
    "load_ratio": ("load_ratio", "Yük oranı R"), "min_clamp_n": ("min_clamp_n", "Kalması istenen sıkma kuvveti Fmin"),
    "load_plane_factor": ("load_plane_factor", "Yükün etkidiği düzlemlerin faktörü n"),
    "joint.friction": ("joint_friction", "Parçalar arasındaki sürtünme μT"), "joint.surfaces": ("surfaces", "Sürtünen yüzey sayısı i"),
    "bearing_friction_diameter_mm": ("bearing_friction_diameter_mm", "Baş altı sürtünme çapı DK"),
    "fatigue_limit_mpa": ("fatigue_limit_mpa", "Yorulma dayanımı σA"),
    "thread_pressure_mpa": ("thread_pressure_mpa", "Dişte izin verilen basınç"),
    **{f"safety.{name}": field for name, field in SAFETY.items()},
    "grip.hole_mm": ("hole_mm", "Deliğin çapı dh"), "grip.bearing_diameter_mm": ("bearing_diameter_mm", "Başın oturma çapı dw"),
    "bolt.modulus_mpa": ("bolt_modulus_mpa", "Cıvatanın elastiklik modülü E")}
FRICTION = {"thread_friction": "Dişteki sürtünme", "head_friction": "Baş altındaki sürtünme"}

# Tablolar: sütun → iletideki ad
POSITION_COLUMNS = {"x_mm": "x", "y_mm": "y"}
LAYER_COLUMNS = {"thickness_mm": "kalınlık", "modulus_mpa": "E"}
SEGMENT_COLUMNS = {"diameter_mm": "çap", "length_mm": "boy"}
TABLES = {"positions": POSITION_COLUMNS, "layers": LAYER_COLUMNS, "segments": SEGMENT_COLUMNS}

# Boş alanda geçerli olan, soluk yazıyla
_DEFAULTS = JointInput()
HINTS = {
    "count": plain(_DEFAULTS.count), "shear_n": "yok", "load_ratio": f"{plain(_DEFAULTS.load_ratio)} (durağan)",
    "min_clamp_n": plain(_DEFAULTS.min_clamp), "load_plane_factor": plain(_DEFAULTS.load_plane_factor),
    "joint_friction": plain(_DEFAULTS.joint_friction), "surfaces": plain(_DEFAULTS.surfaces),
    "thread_friction": plain(_DEFAULTS.thread_friction), "head_friction": plain(_DEFAULTS.head_friction),
    "bearing_friction_diameter_mm": "1,4·d", "fatigue_limit_mpa": "tablodan", "thread_pressure_mpa": "denetlenmez",
    "safety_yield": plain(_DEFAULTS.yield_safety), "safety_fatigue": plain(_DEFAULTS.fatigue_safety),
    "safety_slip": plain(_DEFAULTS.slip_safety), "outer_diameter_mm": "geniş", "hole_mm": "tablodan",
    "bearing_diameter_mm": "tablodan", "bolt_modulus_mpa": plain(STEEL_MODULUS)}

_BY_HAND = "“Kuvvet FM”, “Sıkma momenti” ya da “Akma oranı”nı seçin"
# Hesabın iletilerinde dosya yazımını gösteren parçalar → formdaki karşılığı
FORM_WORDS = {
    "'bolted_joint.preload' için force_n, torque_nm ya da yield_ratio yazın ya da axial_n, pressure, shear_n, group alanlarından "
    "biriyle yük girin": f"Ön gerilme için {_BY_HAND} ya da “Yük” sekmesinde yük girin",
    "'bolted_joint.preload' için force_n, torque_nm ya da yield_ratio yazın": f"Ön gerilme için {_BY_HAND}",
    "'bolted_joint.group.positions_mm' ile doğrunun dışına da": "Doğrunun dışına da",
    "Sıkılan parçaları 'bolted_joint.grip' ile ya da CD/Cz oranını 'bolted_joint.stiffness_ratio' ile girin":
        "“Parçalar” sekmesinde sıkılan parçaları ya da CD/Cz oranını girin",
    "'bolted_joint.grip.hole_mm': delik": "Delik", "'bolted_joint.grip.hole_mm': başın": "Başın",
    "'bolted_joint.grip.bearing_diameter_mm': başın": "Başın", "'bolted_joint.group.positions_mm': ": "Cıvata yerleri: ",
    "'bolted_joint.grip.outer_diameter_mm' değerini": "dış çap DA'yı",
    "'bolted_joint.fatigue_limit_mpa' ile σA değerini girin": "“Cıvata” sekmesinde yorulma dayanımı σA'yı girin",
    "'bolted_joint.bolt.length_mm' değerini büyütün ya da alanı silin, boyu program seçsin":
        "“Boy l”yi büyütün ya da cıvatanın gövdesinde “Program seçsin”i seçin",
    "'bolted_joint.tapped.depth_mm' değerini": "vidalama derinliğini"}
_SEGMENT = re.compile(r"'bolted_joint\.bolt\.segments_mm\[(\d+)\]\[1\]': şaft")
_SENTENCE = re.compile(r"(?<=\. )dış")                       # cümle başına gelen söz
# Dosyadaki liste → formdaki tablo
_LISTS = {"layers": "layers", "segments_mm": "segments"}


def _row_number(form: Mapping[str, Any] | None, table: str, i: int) -> int:
    """Tablonun i. dolu satırının ekrandaki sırası; boş satırlar da sayılır."""
    if form is None:
        return i
    used = [number for number, row in enumerate(form[table], start=1) if _filled(row, TABLES[table])]
    return used[i - 1] if i <= len(used) else i


def form_words(text: str, form: Mapping[str, Any] | None = None) -> str:
    """Hesabın iletisi, dosyadaki alan adları yerine formdaki karşılıklarıyla. form verilirse satır sırası da ekrandakidir."""
    def place(name: str, i: int) -> str | None:
        if name == "friction":
            return ("dişte", "baş altında")[i - 1]
        return f"{_row_number(form, _LISTS[name], i)}. satır" if name in _LISTS else None
    text = _SEGMENT.sub(lambda m: f"{_row_number(form, 'segments', int(m[1]))}. satırdaki şaft", text)
    return _SENTENCE.sub("Dış", in_form_words(text, FORM_WORDS, place))


# --------------------------------------------------------------------------- formun durumu

def has_load(form: Mapping[str, Any]) -> bool:
    """Yük girilmiş mi? R, n ve Fmin yalnız o zaman vardır."""
    return form["loading"] == GROUP or form["axial"] != NO_AXIAL or not is_blank(form["shear_n"])


def hidden_fields(form: Mapping[str, Any]) -> set[str]:
    """Seçimlere göre formda görünmeyen, dosyaya da yazılmayan alanlar."""
    hidden: set[str] = set()

    def hide(when: bool, *fields: str) -> None:
        if when:
            hidden.update(fields)
    group, parts, sized = form["loading"] == GROUP, form["stiffness"] == PARTS, form["size"] != PROGRAM
    hide(group, "count", "axial", "axial_n", "pressure_bar", "pressure_diameter_mm", "shear_n")
    hide(not group, "positions", *FORCES, *POINTS)
    hide(form["axial"] != AXIAL, "axial_n")
    hide(form["axial"] != PRESSURE, "pressure_bar", "pressure_diameter_mm")
    hide(not has_load(form), "load_ratio", "min_clamp_n", "load_plane_factor")
    hide(form["nut"] != TAPPED, "depth_mm", "body_material")
    hide(form["stiffness"] != RATIO, "stiffness_ratio")
    hide(not parts, "layers", "parts", *(field for field, _ in PARTS_FIELDS.values()), "hole_mm", "bearing_diameter_mm", "body",
         "length_mm", "segments", "bolt_modulus_mpa", "settling", *(field for _, field, _ in SETTLINGS.values()))
    hide(not parts or form["parts"] == STIFFNESS, "gasket")
    hide("gasket" in hidden or not form["gasket"], *(field for field, _ in GASKET.values()))
    hide(not sized, "hole_mm", "bearing_diameter_mm", "bearing_friction_diameter_mm", "body", "length_mm", "segments")
    hide(form["body"] != LENGTH, "length_mm")
    hide(form["body"] != SEGMENTS, "segments")
    for choice, (field, _) in PARTS_FIELDS.items():
        hide(form["parts"] != choice, field)
    for choice, (_, field, _) in PRELOADS.items():
        hide(form["preload"] != choice, field)
    for choice, (_, field, _) in SETTLINGS.items():
        hide(form["settling"] != choice, field)
    return hidden


# --------------------------------------------------------------------------- dosya → form

def _items(value: Any, columns: Mapping[str, str], count: int) -> dict[str, Any]:
    """Listedeki sayılar sütunlarına; yazılmayanlar boş."""
    values = _list(value)
    if len(values) not in (0, count):
        raise _NotRepresentable
    return dict(zip(columns, map(_number, values or [None] * count)))


def _layer(item: Any) -> dict[str, Any]:
    thickness, modulus = item if isinstance(item, list) and len(item) == 2 else (item, None)
    return {"thickness_mm": _number(thickness), "modulus_mpa": _number(modulus)}


def _segment(item: Any) -> dict[str, Any]:
    if not isinstance(item, list) or len(item) != 2:
        raise _NotRepresentable
    return {"diameter_mm": THREAD_ROOT if is_thread_root(item[0]) else _number(item[0]), "length_mm": _number(item[1])}


def _kind(data: dict[str, Any], choices: Mapping[str, tuple[str, str, str]], none: str) -> tuple[str, dict[str, Any]]:
    """(seçim, {formdaki alan: değer}); hiçbiri yazılı değilse none."""
    chosen = _which(data, {choice: (name, "") for choice, (name, *_) in choices.items()}) if data else none
    return chosen, {field: _number(data.get(name)) for name, field, _ in choices.values()}


def _listed_grade(value: Any) -> str:
    if value is None or is_auto(value):
        return PROGRAM
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = f"{_number(value):g}"
    return _name(value, GRADES)


def _convert(data: Any) -> dict[str, Any]:
    top = _dict(data, {ROOT, "report"})
    if not isinstance(top.get(ROOT), dict):
        raise _NotRepresentable
    joint = _dict(top[ROOT], set(FIELDS))
    blocks = {name: _block(joint, name, (*required, *optional)) for name, (required, optional) in BLOCKS.items() if name != "preload"}
    pressure, group, grip, bolt, tapped = (blocks[name] for name in ("pressure", "group", "grip", "bolt", "tapped"))
    size = joint.get("size")
    form: dict[str, Any] = {
        "loading": GROUP if "group" in joint else ALIKE, "count": _number(joint.get("count")),
        "axial": PRESSURE if "pressure" in joint else AXIAL if "axial_n" in joint else NO_AXIAL,
        "axial_n": _number(joint.get("axial_n")), "shear_n": _number(joint.get("shear_n")),
        "pressure_bar": _number(pressure.get("pressure_bar")), "pressure_diameter_mm": _number(pressure.get("diameter_mm")),
        "positions": [_items(item, POSITION_COLUMNS, 2) for item in _list(group.get("positions_mm"))],
        **_items(group.get("force_n"), FORCES, 3), **_items(group.get("point_mm"), POINTS, 3),
        "size": PROGRAM if size is None or is_auto(size) else size_text(_name(size, THREADS)), "grade": _listed_grade(joint.get("grade")),
        "nut": TAPPED if "tapped" in joint else NUT, "depth_mm": _number(tapped.get("depth_mm")),
        "body_material": _name(tapped.get("material"), ENGAGEMENT) or UNCHECKED,
        "stiffness": PARTS if "grip" in joint else RATIO if "stiffness_ratio" in joint else NOT_GIVEN,
        "stiffness_ratio": _number(joint.get("stiffness_ratio")),
        "layers": [_layer(item) for item in _list(grip.get("layers"))],
        "parts": _which(grip, PARTS_FIELDS), **{field: _number(grip.get(field)) for field, _ in PARTS_FIELDS.values()},
        "gasket": "gasket" in grip,
        "body": SEGMENTS if "segments_mm" in bolt else LENGTH if "length_mm" in bolt else PROGRAM,
        "length_mm": _number(bolt.get("length_mm")), "segments": [_segment(item) for item in _list(bolt.get("segments_mm"))]}
    form |= dict(zip(FRICTION, _both(joint.get("friction"), _number)))
    gasket = _dict(grip.get("gasket"), set(GASKET))
    form |= {field: _number(gasket.get(name)) for name, (field, _) in GASKET.items()}
    for path, (field, _) in OPTIONAL.items():
        block, _, name = path.rpartition(".")
        form[field] = _number((blocks[block] if block else joint).get(name))
    preload = joint.get("preload")
    form["preload"], values = _kind({} if is_auto(preload) else _dict(preload, set(BLOCKS["preload"][1])), PRELOADS, FOUND)
    form["settling"], more = _kind(blocks["settling"], SETTLINGS, IGNORED)
    form |= values | more
    if _lost(form, joint, grip, bolt):
        raise _NotRepresentable
    report = _dict(top.get("report"), set(REPORT_FIELDS))
    return form | {field: _text(report.get(field)) for field in REPORT_FIELDS}


def _lost(form: dict[str, Any], joint: dict[str, Any], grip: dict[str, Any], bolt: dict[str, Any]) -> bool:
    """Dosyada yazılı bir değer, birlikte yazılamadığı başka bir alan yüzünden formda görünmeyecek mi?"""
    hidden = hidden_fields(form)
    return (any(not is_blank(form[field]) for field in hidden if field not in TABLES and field not in _CHOICE_FIELDS)
            or any(form[table] for table in TABLES if table in hidden)
            or "axial_n" in joint and "pressure" in joint or "gasket" in grip and "gasket" in hidden
            or "body" in hidden and form["body"] != PROGRAM or "segments_mm" in bolt and "length_mm" in bolt
            or form["stiffness"] != PARTS and ("bolt" in joint or "settling" in joint)
            or {} in (joint.get("preload"), joint.get("settling")))


_CHOICE_FIELDS = ("axial", "parts", "gasket", "body", "body_material", "settling")


def form_from_data(data: Any) -> dict[str, Any]:
    """Tasarım dosyasından okunmuş sözlüğü forma çevirir (bkz. shaft_sizing.form_common.read_form)."""
    return read_form(data, ROOT, parse_bolt_input, _convert, "Tasarım dosyasının yapısı cıvata bağlantısı girdisine uymuyor.")


# --------------------------------------------------------------------------- form → dosya

def _segment_cell(column: str, value: Any, label: str) -> str | int | float:
    """Çap yerine d3 (dişli kısım) da yazılabilir."""
    return THREAD_ROOT if column == "diameter_mm" and is_thread_root(value) else _table_value(column, value, label)


def _rows(form: dict[str, Any], table: str, title: str, low: int, high: int | None, **kwargs: Any) -> list[dict[str, Any]]:
    """Tablonun dolu satırları; sayıları low…high arasında değilse InputError."""
    rows = _table(form[table], title, TABLES[table], **kwargs)
    if len(rows) < low:
        raise InputError(f"{title}: en az {low} satır doldurun." if low > 1 else f"{title} tablosu boş. En az bir satır doldurun.")
    if high is not None and len(rows) > high:
        raise InputError(f"{title}: en çok {high} satır yazılabilir (girilen: {len(rows)}).")
    return rows


def _load_data(form: dict[str, Any]) -> dict[str, Any]:
    if form["loading"] == GROUP:
        places = _rows(form, "positions", "Cıvata yerleri", 2, MAX_COUNT)
        return {"group": {
            "positions_mm": [list(row.values()) for row in places],
            "force_n": [_required(form[field], f"Kuvvet {label}") for field, label in FORCES.items()],
            "point_mm": [_required(form[field], f"Kuvvetin etkidiği nokta, {label}") for field, label in POINTS.items()]}}
    data: dict[str, Any] = {}
    if not is_blank(form["count"]):
        data["count"] = _required(form["count"], "Cıvata sayısı z")
    if form["axial"] == AXIAL:
        data["axial_n"] = _required(form["axial_n"], "Eksenel kuvvet F")
    elif form["axial"] == PRESSURE:
        data["pressure"] = {"pressure_bar": _required(form["pressure_bar"], "Basınç"),
                            "diameter_mm": _required(form["pressure_diameter_mm"], "Basıncın etkidiği çap")}
    if not is_blank(form["shear_n"]):
        data["shear_n"] = _required(form["shear_n"], "Enine kuvvet FQ")
    return data


def _grip_data(form: dict[str, Any], hidden: set[str]) -> dict[str, Any]:
    if form["stiffness"] == RATIO:
        return {"stiffness_ratio": _required(form["stiffness_ratio"], "Rijitlik oranı CD/Cz")}
    if form["stiffness"] == NOT_GIVEN:
        return {}
    rows = _rows(form, "layers", "Sıkılan parçalar", 1, MAX_LAYERS, optional=("modulus_mpa",))
    grip: dict[str, Any] = {"layers": [list(row.values()) if len(row) > 1 else row["thickness_mm"] for row in rows]}
    if form["gasket"] and "gasket" not in hidden:
        grip["gasket"] = {name: _required(form[field], label) for name, (field, label) in GASKET.items()}
    field, label = PARTS_FIELDS[form["parts"]]
    if form["parts"] != OUTER or not is_blank(form[field]):          # dış çap boşsa parça geniştir
        grip[field] = _required(form[field], label)
    result: dict[str, Any] = {"grip": grip}
    if "length_mm" not in hidden:
        result["bolt"] = {"length_mm": _required(form["length_mm"], "Cıvatanın boyu l")}
    elif "segments" not in hidden:
        segments = _rows(form, "segments", "Şaft parçaları", 1, None, cell=_segment_cell)
        result["bolt"] = {"segments_mm": [list(row.values()) for row in segments]}
    if form["settling"] != IGNORED:
        name, field, label = SETTLINGS[form["settling"]]
        result["settling"] = {name: _required(form[field], label)}
    return result


def _friction(form: dict[str, Any]) -> dict[str, Any]:
    if all(is_blank(form[field]) for field in FRICTION):
        return {}
    return {"friction": _merged(*(getattr(_DEFAULTS, field) if is_blank(form[field]) else _required(form[field], label)
                                  for field, label in FRICTION.items()))}


def form_to_data(form: dict[str, Any]) -> dict[str, Any]:
    """Formu parse_bolt_input'a verilecek sözlüğe çevirir. Boş zorunlu alanda InputError verir.

    Yalnız görünen ve dolu alanlar yazılır; boş bırakılanda varsayılan geçerlidir ya da değeri program seçer."""
    hidden = hidden_fields(form)
    joint: dict[str, Any] = {}
    if form["size"] != PROGRAM:
        joint["size"] = SIZES[form["size"]]
    if form["grade"] != PROGRAM:
        joint["grade"] = float(form["grade"])
    joint |= _load_data(form) | _grip_data(form, hidden)
    if form["nut"] == TAPPED:
        joint["tapped"] = {"depth_mm": _required(form["depth_mm"], "Vidalama derinliği")}
        if form["body_material"] != UNCHECKED:
            joint["tapped"]["material"] = form["body_material"]
    joint |= _friction(form)
    if form["preload"] != FOUND:
        name, field, label = PRELOADS[form["preload"]]
        joint["preload"] = {name: _required(form[field], label)}
    for path, (field, label) in OPTIONAL.items():
        if field not in hidden and not is_blank(form[field]):
            block, _, name = path.rpartition(".")
            (joint.setdefault(block, {}) if block else joint)[name] = _required(form[field], label)
    data: dict[str, Any] = {ROOT: joint}
    if report := report_data(form):
        data["report"] = report
    return data


def dump_yaml(data: dict[str, Any]) -> bytes:
    """İndirilecek tasarım dosyası."""
    return dump_design(data, "Cıvata bağlantısı")
