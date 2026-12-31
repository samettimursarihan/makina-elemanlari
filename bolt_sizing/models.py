"""Cıvata bağlantısı hesabının veri modelleri. Birimler: mm, N, N·mm, MPa, N/mm; oturma µm."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from shaft_sizing.verdict import Notice

from .tables import STEEL_MODULUS, Thread

T = TypeVar("T")

AUTO, FORCE, TORQUE, YIELD_RATIO, LOAD_MULTIPLE = "auto", "force_n", "torque_nm", "yield_ratio", "load_multiple"


# ------------------------------------------------------------------ girdiler

@dataclass(frozen=True)
class GroupInput:
    """Cıvata grubu ve ona etkiyen kuvvet: x sağa, y yukarı, z parçadan dışarı; z = 0 birleşme yüzeyi."""
    positions: tuple[tuple[float, float], ...]
    force: tuple[float, float, float]
    point: tuple[float, float, float]


@dataclass(frozen=True)
class Layer:
    thickness: float
    modulus: float = STEEL_MODULUS
    given: bool = False                  # E yazıldı


@dataclass(frozen=True)
class Gasket:
    thickness: float
    modulus: float
    area: float                          # bir cıvataya düşen


@dataclass(frozen=True)
class GripInput:
    """Sıkılan parçalar."""
    layers: tuple[Layer, ...]
    gasket: Gasket | None = None
    outer_diameter: float | None = None  # DA; None: parça geniş
    hole: float | None = None            # dh; None: tablodan
    bearing_diameter: float | None = None    # dw; None: tablodan
    area: float | None = None            # AD elle
    stiffness: float | None = None       # CD elle

    @property
    def length(self) -> float:
        """lk, conta dahil."""
        return sum(layer.thickness for layer in self.layers) + (self.gasket.thickness if self.gasket else 0.0)

    @property
    def parts(self) -> int:
        """Conta da bir parça sayılır."""
        return len(self.layers) + (self.gasket is not None)


@dataclass(frozen=True)
class BoltBody:
    segments: tuple[tuple[float | None, float], ...] | None = None       # (çap, boy); çap None: dişli kısım, d3
    length: float | None = None          # l; None: program seçer
    modulus: float = STEEL_MODULUS


@dataclass(frozen=True)
class Tapped:
    """Somun yerine gövdeye açılmış diş."""
    depth: float
    material: str | None = None


@dataclass(frozen=True)
class Preload:
    kind: str = AUTO                     # auto | force_n | torque_nm | yield_ratio | load_multiple
    value: float = 0.0                   # torque_nm'de N·mm


@dataclass(frozen=True)
class Settling:
    """Oturma: toplamı ya da yüzey pürüzlülüğü, biri dolu."""
    loss: float | None = None            # δo [µm]
    roughness: float | None = None       # Rz [µm]


@dataclass(frozen=True)
class JointInput:
    size: str | None = None              # None: program seçer (kalitede de)
    grade: str | None = None
    count: int = 1                       # z
    axial: float | None = None           # bağlantıdaki toplam eksenel kuvvet; basınçtan da bulunmuş olabilir
    pressure: tuple[float, float] | None = None      # basınç [bar] ve çap; axial bundan bulundu
    shear: float | None = None
    group: GroupInput | None = None
    load_ratio: float = 1.0              # R
    grip: GripInput | None = None
    stiffness_ratio: float | None = None     # CD/Cz elle
    load_plane_factor: float = 1.0       # n
    bolt: BoltBody = BoltBody()
    tapped: Tapped | None = None
    thread_friction: float = 0.15
    head_friction: float = 0.15
    bearing_friction_diameter: float | None = None   # DK; None: 1,4·d
    joint_friction: float = 0.15         # μT
    surfaces: int = 1                    # i
    preload: Preload = Preload()
    settling: Settling | None = None
    min_clamp: float = 0.0
    yield_safety: float = 1.1
    fatigue_safety: float = 1.5
    slip_safety: float = 1.5
    fatigue_limit: float | None = None   # σA elle
    thread_pressure: float | None = None     # izin verilen; None: denetlenmez
    given: frozenset[str] = frozenset()  # tasarım dosyasında yazılı alanlar ('grip.hole_mm' gibi alt alanlar da)
    project: str = ""                    # yalnız PDF raporunda
    author: str = ""

    @property
    def has_axial(self) -> bool:
        """Cıvatalara eksenel kuvvet geliyor mu?"""
        if self.group is None:
            return self.axial is not None
        (fx, fy, fz), z = self.group.force, self.group.point[2]
        return fz != 0 or z * fx != 0 or z * fy != 0

    @property
    def has_shear(self) -> bool:
        """Cıvatalara enine kuvvet geliyor mu?"""
        if self.group is None:
            return self.shear is not None
        return self.group.force[0] != 0 or self.group.force[1] != 0


# ------------------------------------------------------------------ sonuçlar

@dataclass(frozen=True)
class BoltLoad:
    """En büyük yükte (t = 1) bir cıvataya düşen kuvvet."""
    axial: float                         # Fiş; artı ayırır, eksi bastırır
    shear_x: float
    shear_y: float
    shear: float                         # Q
    x: float = 0.0                       # ağırlık merkezinden
    y: float = 0.0


@dataclass(frozen=True)
class GroupResult:
    """Grubun denklemleri; kuvvet ağırlık merkezine taşınmış olarak."""
    center: tuple[float, float]          # xs, ys
    arm: tuple[float, float]             # rx, ry
    moment: tuple[float, float, float]   # Mx, My, Mz
    sums: tuple[float, float, float]     # Σx'², Σy'², Σx'y'
    slope: tuple[float, float]           # a, b [N/mm]
    direction: tuple[float, float] | None    # cıvatalar bir doğru üzerindeyse doğrunun yönü


@dataclass(frozen=True)
class Stiffness:
    """Yayların sonucu; grip yoksa yalnız phi doludur."""
    phi: float                           # Φ
    grip_length: float | None = None     # lk
    bolt_length: float | None = None     # l
    needed_length: float | None = None   # l en az bu kadar olmalı (somun ya da vidalama derinliğiyle)
    thread_length: float | None = None   # b
    shank: float | None = None           # lş
    full_thread: bool = False            # dişsiz kısım lk'dan uzun olurdu
    bolt: float | None = None            # Cz
    outer_diameter: float | None = None  # hesapta kullanılan DA
    area: float | None = None            # AD
    parts: float | None = None           # CD


@dataclass(frozen=True)
class Peak(Generic[T]):
    """Bütün cıvatalar ve iki yük ucu arasında en elverişsiz değer."""
    value: T
    index: int                           # kaçıncı cıvata
    level: float                         # t: 1 ya da R


@dataclass(frozen=True)
class JointResult:
    """Bir ölçü ve kalitenin bütün hesabı; kuvvetler bir cıvatada."""
    thread: Thread
    grade: str
    yield_strength: float                # σAk
    count: int
    loads: tuple[BoltLoad, ...]          # grup yoksa tek öğe: cıvatalar eş yüklü
    group: GroupResult | None
    axial_max: Peak[float]               # Fiş,maks
    shear_max: Peak[float]               # Q,maks
    stiffness: Stiffness
    phi_e: float                         # Φe = n·Φ
    settling: float                      # δo [µm]
    settling_loss: float                 # Fo
    lead_angle: float                    # β [rad]
    friction_angle: float                # ρ' [rad]
    friction_diameter: float             # DK
    torque_factor: tuple[float, float]   # (Mdiş/FM, Mbaş/FM) [mm]
    thread_torque: float                 # Mdiş
    tightening_torque: float             # Ms
    loosening_torque: float              # Mç
    needed: tuple[Peak[float], ...]      # auto'da gereken ön gerilmeler (Fo eklenmeden): (k·Fiş,maks varsa, sıkma ve kayma)
    mounting: float                      # FM
    preload: float                       # Fön = FM − Fo
    maximum: Peak[float]                 # Fmaks
    clamp: Peak[float]                   # Fkal
    clamps: tuple[float, ...]            # cıvata cıvata kalan ön gerilme
    slips: tuple[float | None, ...]      # cıvata cıvata SK; enine kuvveti olmayanda None
    area: float                          # Amin
    area_diameter: float                 # dT
    reduced_shank: bool                  # Amin şafttan
    mounting_stress: float               # σM
    shear_stress: float                  # τ
    mounting_equivalent: float           # σv,M
    stress: float                        # σ
    equivalent: float                    # σv
    yield_safety: float                  # SA
    amplitude: Peak[float] | None        # σg; yük durağansa ya da genlik sıfırsa None
    fatigue_limit: float | None          # σA
    fatigue_safety: float | None         # SD
    engaged: float                       # taşıyan diş boyu: m ya da depth_mm
    thread_pressure: float               # p
    engagement_factor: float | None      # en küçük vidalama derinliği / d
    slip_safety: Peak[float] | None      # SK
    failures: tuple[str, ...]            # sağlanmayan koşullar, sayılarıyla
    notices: tuple[Notice, ...]
    status: str


@dataclass(frozen=True)
class Candidate:
    """Bir deneme; hesaplanamadıysa result None, problem nedenin kodudur."""
    size: str
    grade: str
    result: JointResult | None = None
    problem: str | None = None
    ok: bool = False
    reason: str = ""                     # seçilemiyorsa kısaca nedeni


@dataclass(frozen=True)
class JointDesign:
    inp: JointInput
    candidates: tuple[Candidate, ...]
    result: JointResult | None           # seçim yoksa None
    status: str
