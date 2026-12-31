"""docs/yontem_civata.md, programdaki alanlar, varsayılanlar, tablolar, sınırlar ve uyarılarla aynı mı?"""
import math
import re
from pathlib import Path

import pytest

from bolt_sizing import design as design_module
from bolt_sizing import input_loader, pipeline, plotting, report
from bolt_sizing import __main__ as command
from bolt_sizing.chart_plotting import LONGEST, preload_triangle
from bolt_sizing.design import design_joint
from bolt_sizing.models import BoltBody, JointInput
from bolt_sizing.tables import (
    COARSE_SIZES,
    ENGAGEMENT,
    FATIGUE_LIMITS,
    GRADES,
    HEADS,
    LENGTHS,
    MAX_ROUGHNESS,
    SETTLING,
    THREAD_LENGTHS,
    THREADS,
    TRIED_GRADES,
    yield_strength,
)
from shaft_sizing.pipeline import PDF_ENDINGS
from shaft_sizing.text_report import plain
from tests.test_civata_beklenen import EXPECTED_EXAMPLES
from tests.test_civata_girdi import parse
from tests.test_disli_belge import ROOT

DOC = (ROOT / "docs" / "yontem_civata.md").read_text(encoding="utf-8")
ROWS = [[cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]] for line in DOC.splitlines() if line.startswith("|")]
TEXT = " ".join(DOC.split())


def field_rows(title):
    """Başlığın altındaki ilk tablo: {alan: [açıklama, aralık, varsayılan]}"""
    part = DOC[DOC.index(title):]
    lines = part[part.index("\n|"):].lstrip("\n").split("\n\n")[0].splitlines()[2:]
    cells = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]
    return {re.fullmatch(r"`([a-z_0-9]+)`", row[0])[1]: row[1:] for row in cells}


FIELDS = field_rows("`bolted_joint` alanlarının hepsi")
GRIP = field_rows("`grip` bloğundaki alanlar:")


def test_every_input_field_is_described():
    assert tuple(FIELDS) == input_loader.FIELDS
    required, optional = input_loader.BLOCKS["grip"]
    assert set(GRIP) == {*required, *optional} and [name for name, row in GRIP.items() if row[2].startswith("zorunlu")] == [*required]


@pytest.mark.parametrize("block", [name for name in input_loader.BLOCKS if name != "grip"])
def test_fields_of_the_blocks(block):
    required, optional = input_loader.BLOCKS[block]
    described = {name for part in re.findall(r"`\{(.*?)\}`", FIELDS[block][0]) for name in part.split(", ")}
    assert described == {*required, *optional}


def test_gasket_fields():
    assert re.search(r"`\{(.*?)\}`", GRIP["gasket"][0])[1].split(", ") == [*input_loader.GASKET_FIELDS]


def test_defaults():
    d = JointInput()
    expected = {
        "count": plain(d.count), "load_ratio": plain(d.load_ratio), "load_plane_factor": plain(d.load_plane_factor),
        "bolt": f"`modulus_mpa` {plain(BoltBody().modulus)}", "friction": plain(d.thread_friction), "min_clamp_n": plain(d.min_clamp),
        "bearing_friction_diameter_mm": f"{plain(design_module.FRICTION_DIAMETER)}·d",
        "joint": f"{plain(d.joint_friction)}; {d.surfaces}", "preload": f"`{d.preload.kind}`",
        "safety": "; ".join(map(plain, (d.yield_safety, d.fatigue_safety, d.slip_safety))), "size": "`auto`", "grade": "`auto`"}
    assert {name: FIELDS[name][2] for name in expected} == expected and d.head_friction == d.thread_friction
    assert d.settling is None and FIELDS["settling"][2] == "hesaba katılmaz"
    for name in ("axial_n", "pressure", "shear_n", "group", "grip", "stiffness_ratio"):
        assert FIELDS[name][2] == "yok"


def test_ranges_written_in_the_table():
    assert FIELDS["count"][1] == f"tam sayı, 1…{input_loader.MAX_COUNT}" and FIELDS["group"][1] == f"2…{input_loader.MAX_COUNT} cıvata"
    assert GRIP["layers"][1] == f"1…{input_loader.MAX_LAYERS} parça, > 0" and f"Rz ≤ {MAX_ROUGHNESS}" in FIELDS["settling"][1]
    source = Path(input_loader.__file__).read_text(encoding="utf-8")
    for field, low, high in (("load_ratio", "-1", "1"), ("load_plane_factor", "0", "1"), ("friction", "0.05", "0.5"),
                             ("joint", "0.05", "1"), ("safety", "1", "10"), ("preload", "0.05", "1")):
        assert f"{low}, {high})" in source                       # sınırların kendisi test_civata_girdi.py'de sınanır
        assert f"{low}…{high}".replace(".", ",").replace("-", "−") in FIELDS[field][1], field


def test_examples():
    assert re.findall(r"examples/civata/(\w+)\.yaml", DOC) == list(EXPECTED_EXAMPLES)


def three(value):
    return f"{value:.3f}".replace(".", ",")


def test_threads():
    for name, t in THREADS.items():
        sizes = [three(v) for v in (t.d2, t.d3, t.h1, t.area)]
        row = [name, plain(t.pitch), *sizes, *map(plain, (t.head, t.hole, t.nut))] if name in COARSE_SIZES else [name, *sizes]
        assert row in ROWS, name
    assert [row[0] for row in ROWS if row[0] in THREADS] == list(THREADS)


def test_strength_tables():
    assert ["Kalite", *GRADES] in ROWS and ["σAk", *(plain(yield_strength(g)) for g in GRADES)] in ROWS
    for grades, rows in FATIGUE_LIMITS.items():
        assert ["Kalite", *(f"M{low}–M{high}" for (low, high), _ in rows)] in ROWS
        assert [" ve ".join(grades), *(str(value) for _, value in rows)] in ROWS
    for grade in TRIED_GRADES:
        assert f"{grade} → {plain(yield_strength(grade))}" in DOC


def test_engagement_settling_and_lengths():
    for material, columns in ENGAGEMENT.items():
        assert [material, *(" ; ".join("yok" if v is None else plain(v) for v in pair) for pair in columns)] in ROWS
    for name, (_, axial, both) in zip(("Rz < 10", "10 ≤ Rz < 40", "40 ≤ Rz ≤ 160"), SETTLING, strict=True):
        assert [name, *("; ".join(map(plain, parts)) for parts in (axial, both))] in ROWS
    assert [limit for limit, *_ in SETTLING] == [10, 40, 160]
    assert "]: " + "; ".join(map(str, LENGTHS)) + "\n" in DOC
    (first, a), (second, b), (last, c) = THREAD_LENGTHS
    assert f"b = 2d + {a} (l ≤ {first}), 2d + {b} (l ≤ {second}), 2d + {c} (üstü)" in DOC and last == math.inf


def test_every_notice_and_problem_is_described():
    source = Path(design_module.__file__).read_text(encoding="utf-8")
    codes = re.findall(r'Notice\((WARNING|NOTE), "([a-z_]+)"', source)
    assert len(codes) == 9
    listed = [row[:2] for row in ROWS if row[0] in ("UYARI", "NOT")]
    assert sorted(listed) == sorted([{"WARNING": "UYARI", "NOTE": "NOT"}[kind], f"`{code}`"] for kind, code in codes)
    for code, reason in design_module.PROBLEMS.items():
        assert any(row[0] == f"`{code}`" and row[1].startswith(reason) for row in ROWS), code


def test_every_condition_is_described():
    source = Path(design_module.__file__).read_text(encoding="utf-8")
    conditions = list(dict.fromkeys(re.findall(r'_(?:above|below)\("([^"]+)"', source)))
    part = DOC[DOC.index("| Kısa ad |"):].split("\n\n")[0].splitlines()[2:]
    listed = [line.split("|")[1].strip() for line in part]
    assert sorted(listed) == sorted(conditions) and len(listed) == 7


def test_limits_and_assumptions_in_the_text():
    k, with_gasket = plain(design_module.PRELOAD_FACTOR), plain(design_module.GASKET_PRELOAD_FACTOR)
    for text in (f"Fön/Fiş,maks < {k} (contalı bağlantıda {with_gasket})", f"{k}·Fiş,maks", f"{k} yerine {with_gasket}",
                 f"lk'dan {plain(design_module.SEGMENT_TOLERANCE)} mm'den çok farklı", "bağıl 10⁻⁹ pay"):
        assert text in TEXT, text
    for line in (report.LINEAR, report.GROUP_ASSUMPTION, report.SHEAR_ASSUMPTION, *report.ASSUMPTIONS):
        assert line.partition("Kapsam dışı: ")[2].lower() in TEXT.lower() if line.startswith("Kapsam") else f"- {line}" in TEXT, line


def test_command_line_options(capsys):
    """Seçenek tablosu programın seçenekleriyle, PDF'in adı da yazılan dosyanınkiyle aynı."""
    with pytest.raises(SystemExit):
        command.main(["--help"])
    options = set(re.findall(r"--[a-z-]+", capsys.readouterr().out)) - {"--help"}
    part = DOC[DOC.index("| Seçenek | Üretilen |"):].split("\n\n")[0].splitlines()[2:]
    listed = [line.strip("| ").split(" | ") for line in part]
    assert {re.match(r"`(--[a-z-]+)", name)[1] for name, _ in listed if name != "yok"} == options == {"--output-dir", "--pdf"}
    assert f"`<ad>_{PDF_ENDINGS['bolt_sizing']}.pdf`" in dict(listed)["`--pdf`"]


def test_drawings():
    listed = re.findall(r"^\| `<ad>_(\w+)\.png` \|", DOC, re.M)
    assert tuple(listed) == pipeline.FILES
    for text in (f"Çubuklar {plain(LONGEST)}'te kesilir", f"{plotting.MANY}'den çok cıvatada", f"yarı genişliğinin {plain(plotting.FAR)} katı"):
        assert text in TEXT, text


def test_heads_in_the_table():
    """Başın yüksekliği ve anahtar ağzı; baş tablosu kaba dişli ölçülerin hepsini kapsar."""
    assert ["Ölçü", *COARSE_SIZES] in ROWS and [f"M{plain(d)}" for d in HEADS] == list(COARSE_SIZES)
    for name, column in (("k", 0), ("s", 1)):
        assert [name, *(plain(size[column]) for size in HEADS.values())] in ROWS


def test_slopes_of_the_triangle():
    """Belgedeki Cz' ve CD' bağıntıları çizilen eğimleri verir; cıvatanın payı Φe'dir."""
    assert "1/Cz' = 1/Cz + (1 − n)/CD        CD' = CD/n        Cz'/(Cz' + CD') = n·Φ = Φe" in DOC
    n = 0.4
    design = design_joint(parse(size="M12", grade="8.8", axial_n=9000, grip={"layers": [20, 25]}, load_plane_factor=n))
    t, s = preload_triangle(design.inp, design.result), design.result.stiffness
    assert (1 / t.bolt, t.parts) == pytest.approx((1 / s.bolt + (1 - n) / s.parts, s.parts / n), rel=1e-12)
    assert t.bolt / (t.bolt + t.parts) == pytest.approx(design.result.phi_e, rel=1e-12)


def test_difference_from_the_course_formula():
    """tan β + tan ρ' ile tan(β + ρ') arasındaki fark: μ = 0,15 ve M10'da sıkma momentinde yaklaşık %0,5."""
    d2 = THREADS["M10"].d2
    lead, angle, in_thread, under_head, _ = design_module.torque_factors(THREADS["M10"], 0.15, 0.15, 14)
    simple = d2 / 2 * (math.tan(lead) + math.tan(angle)) + under_head
    assert (in_thread + under_head) / simple - 1 == pytest.approx(0.005, abs=0.0005)
    assert "yaklaşık %0,5" in DOC and "tan β + tan ρ'" in DOC


def test_contents_and_forbidden_words():
    headings = re.findall(r"^## (.+)$", DOC, re.M)
    links = re.findall(r"^- \[(.+)\]\(#(.+)\)$", DOC, re.M)
    assert [title for title, _ in links] == headings
    for title, anchor in links:
        assert anchor == re.sub(r"[^\w\- ]", "", title.lower().replace("i̇", "i")).replace(" ", "-"), title
    assert "YAML" not in DOC and "@" not in DOC
