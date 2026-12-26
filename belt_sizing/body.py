"""Kasnağın gövdesi: dış ölçüler, delik ile yiv (diş) dibi arasında kalan cidar, perde, hacim ve kütle. Uzunluklar mm."""

from __future__ import annotations

import math

from shaft_sizing.hub_bore import bore_reach, keyway_area, keyway_depth

from .geometry import TOL, round_up
from .models import RIM_FAIL, RIM_OK, RIM_THIN, BeltInput, FlatInput, Pair, PulleyBody
from .profile import groove_angle, groove_widths, tooth_area
from .tables import FLAT_FACES, GROOVES, PROFILES, TOOTH_SPACES, crown_height, face_widths

HUB_RATIO, MIN_HUB_RATIO = 2.0, 1.6      # göbek çapı/delik: program seçerken, elle girilende en az
WEB_SHARE, MIN_WEB = 5, 6                # perde kalınlığı Bt/5, en az 6 mm
WEB_HEIGHT, WEB_DEPTH = 10, 3            # perdenin göbekle jant arasındaki yüksekliği ve iki yanındaki boşluk, en az
RIM_ALLOWANCE = 3                        # düz ve dişli kasnakta δ'nın sabit payı
FLAT_RIM_SHARE = 0.005
LARGE_FLANGE_DISTANCE = 8                # a, d1'in bu katından büyükse büyük kasnak da bileziklenir
FLAT_FACE_LIMIT, FLAT_FACE_SHARE, FLAT_FACE_STEP = 560, 1.1, 10


# ------------------------------------------------------------------ dış ölçüler

def flat_face(width: float) -> float:
    """Düz kayış kasnağının genişliği: kayışa yeten standart genişliğin bir sonrası."""
    if width > FLAT_FACE_LIMIT * (1 + TOL):
        return float(FLAT_FACE_STEP * round_up(FLAT_FACE_SHARE * width / FLAT_FACE_STEP))
    first = next(i for i, value in enumerate(FLAT_FACES) if value >= width * (1 - TOL))
    return float(FLAT_FACES[first + 1])


def has_flanges(i: int, center_distance: float, small_diameter: float) -> bool:
    """Dişli kayışta küçük kasnak hep, büyük kasnak uzun eksen aralığında iki yandan bileziklidir."""
    return i == 0 or center_distance >= LARGE_FLANGE_DISTANCE * small_diameter * (1 - TOL)


def _v_rim(name: str, diameter: float, belts: int) -> dict:
    """V kasnağının dış ölçüleri, δ ve delik ile yuva düşülmeden hacmi."""
    profile, groove = PROFILES[name], GROOVES[name]
    outer, face = diameter + 2 * profile.groove, (belts - 1) * profile.spacing + 2 * profile.edge
    volume = math.pi / 4 * outer ** 2 * face - belts * groove_volume(name, diameter)
    return dict(outer_diameter=outer, root_diameter=outer - 2 * groove.depth, face_width=face, total_width=face,
                groove_angle=groove_angle(name, diameter), rim=groove.rim, outer_volume=volume)


def groove_section(name: str, diameter: float) -> tuple[float, float]:
    """(A, r̄): bir yivin kesit alanı ve ağırlık merkezinin yarıçapı; diameter: etken çap."""
    (top, bottom), depth = groove_widths(name, diameter), GROOVES[name].depth
    outer = diameter / 2 + PROFILES[name].groove
    return (top + bottom) / 2 * depth, outer - depth / 3 * (top + 2 * bottom) / (top + bottom)


def groove_volume(name: str, diameter: float) -> float:
    area, radius = groove_section(name, diameter)
    return 2 * math.pi * radius * area


def _flat_rim(diameter: float, width: float) -> dict:
    face = flat_face(width)
    return dict(outer_diameter=diameter, root_diameter=diameter, face_width=face, total_width=face,
                rim=FLAT_RIM_SHARE * diameter + RIM_ALLOWANCE, crown=crown_height(diameter, face),
                outer_volume=math.pi / 4 * diameter ** 2 * face)


def _timing_rim(name: str, diameter: float, teeth: int, width: float, flanged: bool) -> dict:
    shape = TOOTH_SPACES[name]
    outer, face = diameter - shape.pitch_line, face_widths(name, width)[0 if flanged else 1]
    flange = outer + 2 * shape.flange_height if flanged else None
    volume = tooth_area(name, teeth) * face
    if flange is not None:
        volume += 2 * math.pi / 4 * flange ** 2 * shape.flange_width
    return dict(outer_diameter=outer, root_diameter=outer - 2 * shape.depth, face_width=face,
                total_width=face + (2 * shape.flange_width if flanged else 0), flange_diameter=flange,
                rim=shape.depth + RIM_ALLOWANCE, outer_volume=volume)


# ------------------------------------------------------------------ cidar, perde, hacim

def wall_state(wall: float | None, rim: float, root_diameter: float, bore: float, keyway: bool) -> str:
    """Delik (yuva) ile yiv dibi arasındaki cidar s'nin durumu. s yuvanın ortasında ölçülür, köşesi daha dışarıdadır."""
    if wall is None:
        return RIM_OK
    if wall <= TOL or keyway and bore_reach(bore, keyway) >= root_diameter / 2 * (1 - TOL):
        return RIM_FAIL
    return RIM_THIN if wall < rim * (1 - TOL) else RIM_OK


def _web(given: float | None, hub: float | None, inner: float, width: float) -> float | None:
    """Perdenin kalınlığı S; gövde doluysa None. given: girilen kalınlık, 0 dolu, None program karar verir."""
    if given == 0 or hub is None:
        return None
    web = float(max(MIN_WEB, round_up(width / WEB_SHARE))) if given is None else given
    fits = (inner - hub) / 2 >= WEB_HEIGHT * (1 - TOL) and (width - web) / 2 >= WEB_DEPTH * (1 - TOL)
    return web if fits else None


def _body(inp: BeltInput, i: int, outer_volume: float, **size) -> PulleyBody:
    given = inp.pulleys
    bore, keyway, density = given.bore[i], given.keyway[i], given.density[i]
    root, width, rim = size["root_diameter"], size["total_width"], size["rim"]
    wall = (root - bore) / 2 - keyway_depth(bore, keyway) if bore else None
    state = wall_state(wall, rim, root, bore, keyway)
    hub = given.hub_diameter[i] or (HUB_RATIO * bore if bore else None)
    inner = root - 2 * rim
    web = _web(given.web[i], hub, inner, width)
    if web is None:
        hub = inner = None
    volume = None
    if state != RIM_FAIL:
        volume = outer_volume - math.pi / 4 * bore ** 2 * width - keyway_area(bore, keyway) * width
        if web is not None:
            volume -= math.pi / 4 * (inner ** 2 - hub ** 2) * (width - web)
    return PulleyBody(**size, bore=bore, keyway=keyway, wall=wall, state=state, web=web, hub_diameter=hub, rim_inner=inner,
                      density=density, volume=volume, mass=None if volume is None else density * volume / 1e9)


Bodies = tuple[PulleyBody, PulleyBody]


def v_bodies(inp: BeltInput, name: str, diameters: Pair, belts: int) -> Bodies:
    return tuple(_body(inp, i, **_v_rim(name, d, belts)) for i, d in enumerate(diameters))


def flat_bodies(inp: FlatInput, diameters: Pair, width: float) -> Bodies:
    return tuple(_body(inp, i, **_flat_rim(d, width)) for i, d in enumerate(diameters))


def timing_bodies(inp: BeltInput, name: str, diameters: Pair, teeth: tuple[int, int], width: float,
                  center_distance: float) -> Bodies:
    return tuple(_body(inp, i, **_timing_rim(name, d, z, width, has_flanges(i, center_distance, diameters[0])))
                 for i, (d, z) in enumerate(zip(diameters, teeth)))


def web_was_dropped(inp: BeltInput, body: PulleyBody, i: int) -> bool:
    """Kalınlığı girilen perdeye yer yok, gövde dolu alındı."""
    return bool(inp.pulleys.web[i]) and body.web is None


def outermost_radius(body: PulleyBody) -> float:
    return (body.flange_diameter or body.outer_diameter) / 2
