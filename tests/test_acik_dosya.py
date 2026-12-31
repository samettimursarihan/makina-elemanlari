"""Çıktı dosyası başka bir programda açıkken dört komut satırı: Türkçe ileti, çıkış kodu 1, istenen PDF yine yazılır.

Yazılamayan dosyanın yerine aynı adda bir klasör konur."""
import pytest

import belt_sizing.__main__ as belt_main
import bolt_sizing.__main__ as bolt_main
import gear_sizing.__main__ as gear_main
import shaft_sizing.__main__ as shaft_main
from belt_sizing import cad_model as belt_cad
from gear_sizing import cad_model as gear_cad
from shaft_sizing.cad_model import write_step
from shaft_sizing.text_report import unwritable
from tests.kayis_ornekleri import EXAMPLES

ROOT = EXAMPLES.parent
# program → (main, tasarım, STEP dosyasının, bir çizimin ve PDF'in sonu)
PROGRAMS = {"mil": (shaft_main.main, ROOT / "tasarim_cad.yaml", "_mil.step", "_profil.png", "_rapor.pdf"),
            "dişli": (gear_main.main, ROOT / "disli" / "delikli.yaml", "_disli.step", "_cift.png", "_disli_rapor.pdf"),
            "kayış": (belt_main.main, ROOT / "kayis" / "govdeli.yaml", "_kasnak.step", "_duzen.png", "_kayis_rapor.pdf"),
            "cıvata": (bolt_main.main, ROOT / "civata" / "kapak.yaml", None, "_kesit.png", "_civata_rapor.pdf")}


@pytest.fixture(autouse=True)
def quick_model(monkeypatch):
    """cadquery'siz: dosyayı gerçek modeldeki gibi yazar, ama içi boştur."""
    def fake(inp, result, path):
        write_step(path, lambda file: open(file, "w").close())
        raise AssertionError("dosya yazılabildi")
    for module, name in ((shaft_main, "create_step_model"), (gear_cad, "create_gear_step"), (belt_cad, "create_belt_step")):
        monkeypatch.setattr(module, name, fake)
        monkeypatch.setattr(module, "import_cadquery", lambda: None)


def run(name, folder, blocked, *options):
    main, source, *_ = PROGRAMS[name]
    target = folder / f"{source.stem}{blocked}"
    target.mkdir(parents=True)
    (target / "içi dolu").write_text("")
    return main([str(source), "--output-dir", str(folder), *options]), target


@pytest.mark.parametrize("name", [name for name, (_, _, step, *_) in PROGRAMS.items() if step])
def test_only_the_model_cannot_be_written(name, tmp_path, capsys):
    pytest.importorskip("reportlab")
    code, target = run(name, tmp_path, PROGRAMS[name][2], "--step", "--pdf")
    captured = capsys.readouterr()
    assert code == 1 and captured.err == (f"HATA: Dosya yazılamadı: {target}. Dosya başka bir programda açıksa kapatın, "
                                          "klasörü denetleyin.\n")
    assert "PDF raporu: " in captured.out and "STEP modeli: " not in captured.out
    assert (tmp_path / f"{PROGRAMS[name][1].stem}{PROGRAMS[name][4]}").read_bytes().startswith(b"%PDF")


@pytest.mark.parametrize("name", PROGRAMS)
@pytest.mark.parametrize("kind", ["çizim", "pdf"])
def test_other_files(name, kind, tmp_path, capsys):
    pytest.importorskip("reportlab")
    code, target = run(name, tmp_path, PROGRAMS[name][3 if kind == "çizim" else 4], "--pdf")
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("HATA: Dosya yazılamadı: ") and target.name in err and err.count("\n") == 1


def test_message_without_a_file_name():
    assert unwritable(OSError("disk dolu")).startswith("Dosya yazılamadı: disk dolu. Dosya")
