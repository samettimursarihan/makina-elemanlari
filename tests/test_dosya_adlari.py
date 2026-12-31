"""Dört programın aynı adlı tasarımları aynı klasöre yazıldığında hiçbir dosya ötekinin üstüne yazılmaz."""
import pytest
import yaml

import belt_sizing.__main__ as belt_main
import bolt_sizing.__main__ as bolt_main
import gear_sizing.__main__ as gear_main
import shaft_sizing.__main__ as shaft_main
from belt_sizing import cad_model as belt_cad
from belt_sizing.pipeline import FILES
from bolt_sizing.pipeline import FILES as BOLT_FILES
from gear_sizing import cad_model as gear_cad
from shaft_sizing.cad_model import write_step
from shaft_sizing.pipeline import PDF_ENDINGS, pdf_path
from tests.kayis_ornekleri import EXAMPLES

ROOT = EXAMPLES.parent
DESIGNS = (("mil", shaft_main.main, ROOT / "tasarim_cad.yaml"), ("mil", shaft_main.main, ROOT / "kasnak_disli.yaml"),
           ("dişli", gear_main.main, ROOT / "disli" / "delikli.yaml"),
           ("kayış", belt_main.main, ROOT / "kayis" / "govdeli.yaml"), ("kayış", belt_main.main, ROOT / "kayis" / "duz.yaml"),
           ("kayış", belt_main.main, ROOT / "kayis" / "disli_kayis.yaml"),
           ("cıvata", bolt_main.main, ROOT / "civata" / "konsol.yaml"), ("cıvata", bolt_main.main, ROOT / "civata" / "sac.yaml"))


@pytest.fixture(autouse=True)
def quick_model(monkeypatch):
    """cadquery'siz: dosya yazılır, sonra yazılamamış gibi davranılır; PDF yine üretilir."""
    def fake(inp, result, path):
        write_step(path, lambda file: open(file, "w").close())
        raise OSError("model yok")
    for module, name in ((shaft_main, "create_step_model"), (gear_cad, "create_gear_step"), (belt_cad, "create_belt_step")):
        monkeypatch.setattr(module, name, fake)
        monkeypatch.setattr(module, "import_cadquery", lambda: None)


def test_designs_with_the_same_name_do_not_overwrite_each_other(tmp_path, capsys):
    pytest.importorskip("reportlab")
    written: dict[str, set[str]] = {}
    for number, (program, main, source) in enumerate(DESIGNS):
        folder, design = tmp_path / str(number), tmp_path / f"girdi{number}" / "ayni.yaml"
        design.parent.mkdir()
        design.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        step = program != "cıvata"                    # cıvatanın STEP modeli yok
        assert main([str(design), "--output-dir", str(folder), "--pdf", *(["--step"] if step else [])]) == step
        assert "PDF raporu: " in capsys.readouterr().out
        names = {p.name for p in folder.iterdir()}
        assert {p.rpartition(".")[2] for p in names} == {"png", "pdf"} | ({"step"} if step else set())
        written.setdefault(program, set()).update(names)
    written["kayış"] |= {f"ayni_{name}.png" for name in FILES}        # başka bir türün eski çizimleri silinir
    assert written["cıvata"] == {*(f"ayni_{name}.png" for name in BOLT_FILES), "ayni_civata_rapor.pdf"}
    everything = [name for names in written.values() for name in names]
    assert len(everything) == len(set(everything)) and len(everything) >= 18
    assert {n for n in everything if n.endswith(".pdf")} == {"ayni_rapor.pdf", "ayni_disli_rapor.pdf", "ayni_kayis_rapor.pdf",
                                                              "ayni_civata_rapor.pdf"}


def test_every_program_has_its_own_report_name(tmp_path):
    assert len(set(PDF_ENDINGS.values())) == len(PDF_ENDINGS)
    assert pdf_path("gear_sizing", tmp_path, "a.b") == tmp_path / "a.b_disli_rapor.pdf"


# ------------------------------------------------------------------ mil raporunda güç

@pytest.mark.parametrize("power, watts, torque, kilowatts", [
    (0.0375, "37,5", "37,5 / 104,720 = 0,358", "0,0375"), (1.2345, "1234,5", "1234,5 / 104,720 = 11,789", "1,2345"),
    (5, "5000", "5000 / 104,720 = 47,746", "5,000"), (0.07, "70", "70 / 104,720 = 0,668", "0,070")])
def test_power_is_not_rounded(tmp_path, capsys, power, watts, torque, kilowatts):
    pytest.importorskip("reportlab")
    fitz = pytest.importorskip("pymupdf")
    data = yaml.safe_load((ROOT / "ornek.yaml").read_text(encoding="utf-8")) | {"power_kw": power}
    path = tmp_path / "girdi.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert shaft_main.main([str(path), "--output-dir", str(tmp_path), "--pdf"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith(f"Güç P = {watts} W, devir") for line in lines) and f"  = {torque} N·m" in lines
    with fitz.open(tmp_path / "girdi_rapor.pdf") as doc:
        text = " ".join(" ".join(page.get_text() for page in doc).split())
    assert f"Güç P {kilowatts} kW" in text
