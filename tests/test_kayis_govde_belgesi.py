"""docs/yontem_kayis.md'nin kasnak gövdesiyle ilgili tabloları, sınırları ve kodları programdakilerle aynı mı?"""
import re
from pathlib import Path

from belt_sizing import body, input_loader
from belt_sizing import design as design_module
from belt_sizing.models import PulleyInput
from belt_sizing.report import BODY_ASSUMPTIONS, HORIZONTAL
from belt_sizing.tables import CROWNS, FLAT_FACES, FLAT_WIDTHS, GROOVES, PROFILES, TOOTH_SPACES, WIDE_PULLEY
from shaft_sizing.text_report import plain
from tests.kayis_ornekleri import design, example
from tests.test_kayis_belge import DOC, ROWS

TEXT = " ".join(DOC.split())


def test_pulley_fields():
    part = DOC[DOC.index("`pulleys` bloğundaki alanlar"):]
    lines = part[part.index("\n|"):].lstrip("\n").split("\n\n")[0].splitlines()[2:]
    rows = {line.split("`")[1]: line for line in lines}
    assert tuple(rows) == input_loader.PULLEY_FIELDS
    assert f"≥ {plain(body.MIN_HUB_RATIO)}·delik" in rows["hub_diameter_mm"]
    assert f"({plain(body.HUB_RATIO)}·delik)" in rows["hub_diameter_mm"]
    assert f"| {plain(PulleyInput().density[0])} (" in rows["density_kg_m3"]


def test_grooves():
    for name, g in GROOVES.items():
        assert [name, *map(plain, (g.width, PROFILES[name].groove, g.depth, g.small_angle_limit, g.rim, g.belt_height))] in ROWS


def test_tooth_spaces():
    for name, t in TOOTH_SPACES.items():
        assert [name, *map(plain, (t.pitch_line, t.bottom_width, t.depth, t.flank_degrees, t.root_radius, t.tip_radius,
                                   t.flange_height, t.flange_width))] in ROWS
        assert [name, "; ".join(f"{plain(b)}: {plain(with_flange)} / {plain(without)}"
                                for b, (with_flange, without) in t.faces.items())] in ROWS


def test_flat_pulleys():
    assert FLAT_FACES[:-2] == FLAT_WIDTHS and f"düz kayışınkiler; {FLAT_FACES[-2]}; {FLAT_FACES[-1]}" in DOC
    for limit, narrow, wide in CROWNS:
        assert [f"≤ {limit}", plain(narrow), plain(wide)] in ROWS
    assert f"B ≤ {WIDE_PULLEY} mm | h [mm], B > {WIDE_PULLEY} mm" in DOC


def test_rules():
    for text in (f"{plain(body.FLAT_RIM_SHARE)}·d + {body.RIM_ALLOWANCE} | hg + {body.RIM_ALLOWANCE} |",
                 f"S = Bt/{body.WEB_SHARE}, tam mm'ye yukarı yuvarlanır, en az {body.MIN_WEB} mm",
                 f"Dh = {plain(body.HUB_RATIO)}·delik", f"(Di − Dh)/2 ≥ {body.WEB_HEIGHT} mm ve (Bt − S)/2 ≥ {body.WEB_DEPTH} mm",
                 f"b > {body.FLAT_FACE_LIMIT} mm ise {plain(body.FLAT_FACE_SHARE)}·b, {body.FLAT_FACE_STEP} mm'nin katına",
                 f"a ≥ {body.LARGE_FLANGE_DISTANCE}·d1 ise büyük kasnak da", f"V > {plain(design_module.CAST_IRON_SPEED)} m/s"):
        assert text in TEXT, text


def test_notices_of_each_pulley():
    source = Path(design_module.__file__).read_text(encoding="utf-8")
    codes = re.findall(r'Notice\((WARNING|NOTE), f"([a-z_]+)_\{i\}"', source)
    assert codes == [("WARNING", "thin_rim"), ("NOTE", "no_web")]
    for kind, code in codes:
        assert [{"WARNING": "UYARI", "NOTE": "NOT"}[kind], f"`{code}_1`, `_2`"] in [r[:2] for r in ROWS]


def test_assumptions():
    for line in (*BODY_ASSUMPTIONS, HORIZONTAL):
        assert line in TEXT, line


def test_outputs():
    """Çizimlerin tablosu, dosya adları, seçenekler, modeldeki adlar ve sınır."""
    from belt_sizing import cad_model, pipeline
    table = {row[0]: row[1] for row in ROWS if row[0].startswith("`<ad>_") and row[0].endswith(".png`")}
    assert set(table) == {f"`<ad>_{name}.png`" for name in pipeline.FILES}
    kinds = {"düz": "duz", "dar V": "v", "dişli": "disli_kayis"}
    for file, text in table.items():
        used = {kind for kind, name in kinds.items() if file[len("`<ad>_"):-len(".png`")] in {
            stem for _, stem, _ in pipeline._plots(design(example(name)))}}
        assert used == (set(kinds) if text == "hepsi" else set(text.split(", "))), file
    help_text = Path(design_module.__file__).with_name("__main__.py").read_text(encoding="utf-8")
    for option in re.findall(r'"(--[a-z-]+)"', help_text):
        assert any(row[0].startswith(f"`{option}") for row in ROWS), option
    for name in (cad_model.ASSEMBLY_NAME, *cad_model.PART_NAMES, "<ad>_kasnak.step", "<ad>_kayis_rapor.pdf"):
        assert f"`{name}`" in DOC, name
    assert cad_model.VOLUME_TOL == 1e-6 and "hesaplanandan 10⁻⁶'dan (oran) çok sapıyorsa" in TEXT
    assert "dosya üretmez" not in TEXT
