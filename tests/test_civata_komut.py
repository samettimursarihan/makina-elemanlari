"""Komut satırı: python -m bolt_sizing dosya [--output-dir klasör] [--pdf]"""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import bolt_sizing.__main__ as cli
from bolt_sizing.__main__ import main
from bolt_sizing.report import print_bolt_report
from tests.civata_ornekleri import CASES, EXAMPLES, joint_design

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """Çıktı klasörü verilmezse 'cikti' çalışma klasöründe açılır."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(folder, name, **changes):
    data = yaml.safe_load((EXAMPLES / f"{name}.yaml").read_text(encoding="utf-8")) if name not in CASES else \
        {"bolted_joint": yaml.safe_load("{" + CASES[name][0] + "}")}
    path = folder / "bağlantı.yaml"
    path.write_text(yaml.safe_dump(data | {"bolted_joint": data["bolted_joint"] | changes}, allow_unicode=True), encoding="utf-8")
    return str(path)


def report(name):
    lines = []
    print_bolt_report(joint_design(name), lines.append)
    return "\n".join(lines) + "\n"


def names(folder):
    return sorted(p.name for p in folder.iterdir())


@pytest.mark.parametrize("name", ["konsol", "S1"])
def test_without_options_only_the_report(folder, capsys, name):
    assert main([write(folder, name)]) == 0
    captured = capsys.readouterr()
    assert captured.out == report(name) and captured.err == "" and names(folder) == ["bağlantı.yaml"]


def test_output_dir_adds_the_plots(folder, capsys):
    assert main([str(EXAMPLES / "konsol.yaml"), "--output-dir", "yeni/çıktı"]) == 0
    out, target = capsys.readouterr().out, folder / "yeni" / "çıktı"
    order = ("grup", "kesit", "ucgen", "emniyet")
    assert names(target) == sorted(f"konsol_{p}.png" for p in order) and names(folder) == ["yeni"]
    assert out.startswith(report("konsol") + "\nPNG dosyaları:\n")
    assert out.splitlines()[-4:] == [f"  {(target / f'konsol_{p}.png').resolve()}" for p in order]


def test_pdf_goes_to_the_default_folder(folder, capsys):
    pytest.importorskip("reportlab")
    assert main([str(EXAMPLES / "sac.yaml"), "--pdf"]) == 0
    assert names(folder / "cikti") == ["sac_civata_rapor.pdf", "sac_emniyet.png"]
    assert capsys.readouterr().out.splitlines()[-1] == f"PDF raporu: {(folder / 'cikti' / 'sac_civata_rapor.pdf').resolve()}"


def test_old_files_are_not_mistaken_for_the_result(folder, capsys):
    """Seçim yapılamayınca önceki çalıştırmanın çizimleri klasörde kalmaz; PDF yine yazılır."""
    pytest.importorskip("reportlab")
    assert main([write(folder, "konsol"), "--pdf"]) == 0 and len(names(folder / "cikti")) == 5
    capsys.readouterr()
    assert main([write(folder, "S1"), "--pdf"]) == 0
    assert names(folder / "cikti") == ["bağlantı_civata_rapor.pdf"]
    out = capsys.readouterr().out
    assert out.startswith(report("S1")) and "PNG" not in out and "PDF raporu: " in out


def test_unwritable_file_is_a_turkish_error(folder, capsys):
    (folder / "dolu").write_text("klasör değil")
    assert main([str(EXAMPLES / "kapak.yaml"), "--output-dir", "dolu"]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("HATA: Dosya yazılamadı: ") and "dolu" in captured.err


@pytest.mark.parametrize("options", [[], ["--pdf"], ["--output-dir", "a"]])
def test_input_and_design_errors(folder, capsys, options):
    for changes in ({"count": 0}, {"size": "M10", "grip": {"layers": [20], "hole_mm": 9}}):
        assert main([write(folder, "kapak", **changes), *options]) == 1
        captured = capsys.readouterr()
        assert captured.out == "" and captured.err.startswith("HATA: ") and names(folder) == ["bağlantı.yaml"]


def test_missing_reportlab_is_told_before_the_calculation(folder, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "reportlab", None)
    assert main([str(EXAMPLES / "kapak.yaml"), "--pdf"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "reportlab gerekli" in captured.err and names(folder) == []


def test_no_step_option(capsys):
    with pytest.raises(SystemExit) as info:
        cli.main([str(EXAMPLES / "kapak.yaml"), "--step"])
    assert info.value.code == 2


def test_process(folder):
    proc = subprocess.run([sys.executable, "-m", "bolt_sizing", str(EXAMPLES / "sac.yaml"), "--output-dir", str(folder)],
                          cwd=ROOT, capture_output=True, encoding="utf-8")
    assert (proc.returncode, proc.stderr) == (0, "") and (folder / "sac_emniyet.png").exists()
