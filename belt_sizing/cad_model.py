"""Kasnakların STEP modeli. cadquery yalnızca burada ve yalnızca gerektiğinde import edilir.

Ölçüler mm'dir. Eksenler Z'dedir; küçük kasnağın merkezi orijinde, büyüğünki x = a'dadır. İki kasnağın da genişliğinin
ortası z = 0'dadır. Kayış modele girmez.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shaft_sizing.cad_model import CadError, check_model_volume, import_cadquery, write_step
from shaft_sizing.hub_bore import keyway_size

from .design import PULLEYS, body_failures, contact_failures
from .models import BeltDesign, BeltInput, BeltResult, Pair, PulleyBody, TimingResult
from .profile import Line, half_section, tooth_pieces

VOLUME_TOL = 1e-6                # hacmin hesaplanandan izin verilen sapması (oran); yüzeyler düzlem, silindir ve koni
ASSEMBLY_NAME, PART_NAMES = "kayis_kasnak", ("kucuk_kasnak", "buyuk_kasnak")


@dataclass(frozen=True)
class BeltModelResult:
    path: Path
    volumes: Pair                    # [mm³]
    masses: Pair                     # [kg]
    warnings: tuple[str, ...] = ()   # mil ve dişli modelleriyle ortak alan; kasnaklarda uyarı yoktur


# ------------------------------------------------------------------ gövde

def _revolved(cq, r: BeltResult, i: int):
    """V ve düz kasnak: eksenel yarım kesitin döndürülmesi; delik ve perdenin iki yanı kesitin içindedir."""
    z, radius = half_section(r, i)
    points = list(zip(radius.tolist(), z.tolist()))[:-1]
    return cq.Workplane("XZ").polyline(points).close().revolve(360, (0, 0, 0), (0, 1, 0))


def _toothed_wire(cq, pitch: str, teeth: int):
    """Dişli kasnağın çevresi, gerçek doğru ve yaylarla; komşu boşlukların arasındaki dış yay tek parçadır."""
    def vector(point):
        return cq.Vector(*point, 0)

    edges = []
    for k in range(teeth):
        *pieces, outer = tooth_pieces(pitch, teeth, k)[1:]
        for piece in pieces:
            edges.append(cq.Edge.makeLine(vector(piece.start), vector(piece.end)) if isinstance(piece, Line) else
                         cq.Edge.makeThreePointArc(*map(vector, (piece.start, piece.middle, piece.end))))
        half = outer.end_angle - outer.start_angle                # dişin ortasına kadar; ötesi komşu boşluğun
        edges.append(cq.Edge.makeThreePointArc(*(vector(outer.at(outer.start_angle + part * half)) for part in (0, 1, 2))))
    return cq.Wire.assembleEdges(edges)


def _ring(cq, outer: float, inner: float, start: float, height: float):
    plane = cq.Workplane("XY", origin=(0, 0, start)).circle(outer / 2)
    return (plane.circle(inner / 2) if inner else plane).extrude(height)


def _toothed(cq, r: TimingResult, i: int):
    """Dişli kasnak: uzatılmış diş çevresi, bilezikler; sonra perdenin iki yanı ve delik kesilir."""
    body, face = r.bodies[i], r.bodies[i].face_width
    wire = _toothed_wire(cq, r.size, r.teeth[i])
    solid = cq.Workplane(obj=cq.Solid.extrudeLinear(wire, [], cq.Vector(0, 0, face))).translate((0, 0, -face / 2))
    if body.flange_diameter is not None:
        thickness = (body.total_width - face) / 2
        for start in (-body.total_width / 2, face / 2):
            solid = solid.union(_ring(cq, body.flange_diameter, 0, start, thickness))
    if body.web is not None:
        depth = (body.total_width - body.web) / 2
        for start in (-body.total_width / 2, body.web / 2):
            solid = solid.cut(_ring(cq, body.rim_inner, body.hub_diameter, start, depth))
    if body.bore:
        solid = solid.cut(_ring(cq, body.bore, 0, -body.total_width / 2, body.total_width))
    return solid


def _cut_keyway(cq, solid, body: PulleyBody):
    width, depth = keyway_size(body.bore)
    top = body.bore / 2 + depth
    return solid.cut(cq.Workplane("XY", origin=(0, top / 2, -body.total_width / 2)).rect(width, top).extrude(body.total_width))


def build_pulley(r: BeltResult, i: int):
    """Kasnağı, merkezi orijinde tek katı olarak kurar (cadquery Solid)."""
    cq = import_cadquery()
    body = r.bodies[i]
    solid = _toothed(cq, r, i) if isinstance(r, TimingResult) else _revolved(cq, r, i)
    if body.keyway:
        solid = _cut_keyway(cq, solid, body)
    solids = solid.solids().vals()
    if len(solids) != 1 or not solids[0].isValid():
        raise CadError(f"CAD modeli tek ve geçerli bir katı değil ({PULLEYS[i]}, katı sayısı: {len(solids)}).")
    check_model_volume(PULLEYS[i], solids[0].Volume(), body.volume, VOLUME_TOL)
    return solids[0]


# ------------------------------------------------------------------ dosya

def _problem(inp: BeltInput, r: BeltResult | None) -> str | None:
    if r is None:
        return "Seçim yapılamadığı için STEP modeli üretilemez."
    failures = (*contact_failures(r.bodies, r.center_distance), *body_failures(inp, r.bodies))
    return f"STEP modeli üretilemez: {'; '.join(failures)}." if failures else None


def step_problem(design: BeltDesign) -> str | None:
    """Modelin yapılamama nedeni; yapılabiliyorsa None."""
    return _problem(design.inp, design.result)


def create_belt_step(inp: BeltInput, r: BeltResult | None, path: str | Path) -> BeltModelResult:
    """İki kasnağı yerlerinde, adlı parçalar olarak tek STEP dosyasına yazar."""
    if (problem := _problem(inp, r)) is not None:
        raise CadError(problem)
    cq = import_cadquery()
    path, volumes = Path(path), []
    try:
        assembly = cq.Assembly(name=ASSEMBLY_NAME)
        for i, (part, x) in enumerate(zip(PART_NAMES, (0, r.center_distance))):
            solid = build_pulley(r, i)
            volumes.append(solid.Volume())
            assembly.add(solid, name=part, loc=cq.Location(cq.Vector(x, 0, 0)))
        write_step(path, assembly.export)
    except (CadError, OSError):
        raise
    except Exception as exc:         # OpenCASCADE hataları
        raise CadError(f"STEP modeli üretilemedi: CAD çekirdeği hata verdi ({type(exc).__name__}).") from exc
    masses = tuple(volume * body.density / 1e9 for volume, body in zip(volumes, r.bodies))
    return BeltModelResult(path, (volumes[0], volumes[1]), (masses[0], masses[1]))
