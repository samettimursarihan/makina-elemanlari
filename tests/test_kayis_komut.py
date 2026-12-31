"""Komut satırı: python -m belt_sizing dosya [--output-dir klasör] [--pdf] [--step]"""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from belt_sizing import cad_model
from belt_sizing.__main__ import main
from belt_sizing.cad_model import BeltModelResult, CadError
from belt_sizing.report import print_belt_report
from tests.kayis_ornekleri import EXAMPLES, case, changed, design, example

ROOT = Path(__file__).resolve().parents[1]
V_PLOTS = ["_duzen.png", "_kasnaklar.png", "_secim.png", "_yiv.png"]
FLAT_PLOTS = ["_duzen.png", "_gerilme.png", "_hiz.png", "_kasnaklar.png"]


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """Çıktı klasörü verilmezse 'cikti' çalışma klasöründe açılır."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def fake_step(monkeypatch):
    """STEP'i cadquery'siz yazar; kullanılan yolları tutar."""
    paths = []

    def create(inp, r, path):
        if (problem := cad_model._problem(inp, r)) is not None:
            raise CadError(problem)
        path.write_text("ISO-10303-21;")
        paths.append(path)
        return BeltModelResult(path, (1000.0, 2000.0), (7.2, 14.4), ("deneme uyarısı",))
    monkeypatch.setattr(cad_model, "import_cadquery", lambda: None)
    monkeypatch.setattr(cad_model, "create_belt_step", create)
    return paths


def write(folder, data):
    path = folder / "kayış.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return str(path)


def report(name):
    lines = []
    print_belt_report(design(case(name)), lines.append)
    return "\n".join(lines) + "\n"


def names(folder):
    return sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize("name", ["govdeli", "V7", "K4"])
def test_without_options_only_the_report(folder, capsys, name):
    path = write(folder, case(name))
    assert main([path]) == 0
    captured = capsys.readouterr()
    assert captured.out == report(name) and captured.err == ""
    assert names(folder) == ["kayış.yaml"]


def test_output_dir_adds_the_plots(folder, capsys):
    assert main([str(EXAMPLES / "govdeli.yaml"), "--output-dir", "yeni/çıktı"]) == 0
    out = capsys.readouterr().out
    target = folder / "yeni" / "çıktı"
    assert names(target) == [f"govdeli{p}" for p in V_PLOTS] and names(folder) == ["yeni"]
    assert out.startswith(report("govdeli") + "\nPNG dosyaları:\n")
    assert out.splitlines()[-4:] == [f"  {(target / f'govdeli_{p}.png').resolve()}" for p in ("duzen", "kasnaklar", "yiv", "secim")]


def test_pdf_goes_to_the_default_folder(folder, capsys):
    pytest.importorskip("reportlab")
    assert main([str(EXAMPLES / "duz.yaml"), "--pdf"]) == 0
    assert names(folder / "cikti") == [f"duz{p}" for p in FLAT_PLOTS] + ["duz_kayis_rapor.pdf"]
    out = capsys.readouterr().out
    assert out.splitlines()[-1] == f"PDF raporu: {(folder / 'cikti' / 'duz_kayis_rapor.pdf').resolve()}" and "STEP" not in out


def test_step(folder, capsys, fake_step):
    assert main([str(EXAMPLES / "disli_kayis.yaml"), "--step", "--output-dir", "a"]) == 0
    assert names(folder / "a") == ["disli_kayis_dis.png", "disli_kayis_duzen.png", "disli_kayis_kasnak.step",
                                   "disli_kayis_kasnaklar.png", "disli_kayis_secim.png"]
    path = (folder / "a" / "disli_kayis_kasnak.step").resolve()
    assert capsys.readouterr().out.splitlines()[-2:] == [f"STEP modeli: {path}", "  UYARI: deneme uyarısı"]


def test_step_values_reach_the_pdf(folder, fake_step):
    pytest.importorskip("reportlab")
    fitz = pytest.importorskip("pymupdf")
    assert main([str(EXAMPLES / "v_secili.yaml"), "--step", "--pdf"]) == 0
    with fitz.open(folder / "cikti" / "v_secili_kayis_rapor.pdf") as doc:
        text = " ".join(" ".join(p.get_text() for p in doc).split())
    assert ("Küçük kasnak 1000,0 7200 7,200 v_secili_kasnak.step Büyük kasnak 2000,0 7200 14,40 "
            "v_secili_kasnak.step") in text


@pytest.mark.parametrize("name, reason, plots", [
    ("V7", "HATA: Seçim yapılamadığı için STEP modeli üretilemez.", ["_secim.png"]),
    ("K4", "HATA: STEP modeli üretilemez: gövde: küçük kasnakta", V_PLOTS)])
def test_pdf_is_written_even_without_a_model(folder, capsys, fake_step, name, reason, plots):
    pytest.importorskip("reportlab")
    assert main([write(folder, case(name)), "--step", "--pdf"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith(reason) and captured.out.startswith(report(name)) and "PDF raporu: " in captured.out
    assert names(folder / "cikti") == sorted([f"kayış{p}" for p in plots] + ["kayış_kayis_rapor.pdf"]) and fake_step == []


def test_old_files_are_not_mistaken_for_the_result(folder, capsys, fake_step):
    """Model ya da çizim üretilemiyorsa önceki çalıştırmanınkiler klasörde kalmaz."""
    assert main([write(folder, case("K3")), "--step"]) == 0
    assert names(folder / "cikti") == sorted([*(f"kayış{p}" for p in V_PLOTS), "kayış_kasnak.step"])
    assert main([write(folder, case("K4")), "--step"]) == 1
    assert names(folder / "cikti") == [f"kayış{p}" for p in V_PLOTS]
    assert main([write(folder, case("V7")), "--step"]) == 1
    assert names(folder / "cikti") == ["kayış_secim.png"]


def test_unwritable_file_is_a_turkish_error(folder, capsys):
    (folder / "dolu").write_text("klasör değil")
    assert main([str(EXAMPLES / "duz.yaml"), "--output-dir", "dolu"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("HATA: Dosya yazılamadı: ") and "dolu" in captured.err


@pytest.mark.parametrize("locked", ["old", "new"])
def test_pdf_is_written_even_if_the_model_file_is_locked(folder, capsys, fake_step, monkeypatch, locked):
    """Eski model silinemiyor ya da yenisi yazılamıyor; dosya başka bir programda açık."""
    pytest.importorskip("reportlab")
    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))
    if locked == "new":
        monkeypatch.setattr(cad_model, "create_belt_step", lambda inp, r, path: refuse(path))
    else:
        unlink = Path.unlink
        monkeypatch.setattr(Path, "unlink", lambda self, missing_ok=False: (
            refuse(self) if self.suffix == ".step" else unlink(self, missing_ok)))
    assert main([str(EXAMPLES / "govdeli.yaml"), "--step", "--pdf"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("HATA: Dosya yazılamadı: ") and "govdeli_kasnak.step" in captured.err
    assert "STEP modeli: " not in captured.out and "PDF raporu: " in captured.out
    assert names(folder / "cikti") == sorted([f"govdeli{p}" for p in V_PLOTS] + ["govdeli_kayis_rapor.pdf"])


def test_missing_cadquery_is_told_before_the_calculation(folder, capsys, monkeypatch):
    def missing():
        raise CadError("cadquery yok")
    monkeypatch.setattr(cad_model, "import_cadquery", missing)
    assert main([str(EXAMPLES / "duz.yaml"), "--step"]) == 1
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", "HATA: cadquery yok\n") and names(folder) == []


@pytest.mark.parametrize("options", [[], ["--pdf"], ["--output-dir", "a"]])
def test_input_and_design_errors(folder, capsys, options):
    for data, message in ((changed(example("v"), speed_rpm=-5), "HATA: "),
                          (changed(example("v_secili"), center_distance_mm=200), "HATA: ")):
        assert main([write(folder, data), *options]) == 1
        captured = capsys.readouterr()
        assert captured.out == "" and captured.err.startswith(message) and names(folder) == ["kayış.yaml"]


def test_process_with_cadquery_ends_cleanly(folder):
    pytest.importorskip("cadquery")
    proc = subprocess.run([sys.executable, "-m", "belt_sizing", str(EXAMPLES / "govdeli.yaml"), "--step", "--output-dir", str(folder)],
                          cwd=ROOT, capture_output=True, encoding="utf-8")
    assert (proc.returncode, proc.stderr) == (0, "") and f"STEP modeli: {folder.resolve()}" in proc.stdout
    assert (folder / "govdeli_kasnak.step").read_bytes().startswith(b"ISO-10303-21")
