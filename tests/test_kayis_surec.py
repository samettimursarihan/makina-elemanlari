"""Kasnak STEP'inin ayrı süreci: zaman aşımı, bozuk sonuç, Türkçe hata (cadquery gerekmez)."""
import subprocess
import sys

import pytest

from belt_sizing import step_worker
from belt_sizing.cad_model import CadError
from tests.kayis_ornekleri import case, changed, example

WRITE = "import sys,json,os; i,s,r = sys.argv[1:4]; "
RESULT = "{'volumes': [1000.0, 2000.0], 'masses': [7.2, 14.4], 'warnings': ['uyarı']}"
DATA = example("v_secili")


def fake_worker(monkeypatch, code):
    monkeypatch.setattr(step_worker, "_worker_command",
                        lambda *paths: [sys.executable, "-c", WRITE + code, *map(str, paths)])


def test_timeout(monkeypatch, tmp_path):
    fake_worker(monkeypatch, "import time; open(s,'w').write('ISO-10303-21;'); time.sleep(60)")
    with pytest.raises(CadError, match="2 saniye içinde tamamlanamadı"):
        step_worker.generate_belt_step(DATA, tmp_path / "a.step", timeout=2)
    assert list(tmp_path.iterdir()) == []
    assert step_worker.STEP_TIMEOUT_S == 300


def test_default_timeout_is_used(monkeypatch, tmp_path):
    fake_worker(monkeypatch, "import time; time.sleep(60)")
    monkeypatch.setattr(step_worker, "STEP_TIMEOUT_S", 1.5)
    with pytest.raises(CadError, match="1.5 saniye"):
        step_worker.generate_belt_step(DATA, tmp_path / "a.step")


def test_exit_code_alone_does_not_decide(monkeypatch, tmp_path):
    fake_worker(monkeypatch, f"open(s,'w').write('ISO-10303-21;'); f = open(r,'w',encoding='utf-8'); json.dump({RESULT}, f); "
                             "f.close(); os._exit(139)")
    model = step_worker.generate_belt_step(DATA, tmp_path / "a.step")
    assert (model.volumes, model.masses, model.warnings) == ((1000, 2000), (7.2, 14.4), ("uyarı",)) and model.path.is_file()


@pytest.mark.parametrize("code, message", [
    ("pass", "geçerli bir sonuç vermeden"),
    ("open(s,'w').write('ISO-10303-21;'); open(r,'w').write('{bozuk')", "geçerli bir sonuç vermeden"),
    ("json.dump({'volumes': [1.0], 'masses': [1.0, 2.0], 'warnings': []}, open(r,'w'))", "geçerli bir sonuç vermeden"),
    ("json.dump({'volumes': [1.0, 0.0], 'masses': [1.0, 2.0], 'warnings': []}, open(r,'w'))", "hacim ya da kütle geçersiz"),
    (f"json.dump({RESULT}, open(r,'w'))", "STEP dosyası oluşmadı"),
])
def test_exit_code_zero_is_not_enough(monkeypatch, tmp_path, code, message):
    target = tmp_path / "a.step"
    target.write_text("ISO-10303-21; eski dosya")
    fake_worker(monkeypatch, code)
    with pytest.raises(CadError, match=message):
        step_worker.generate_belt_step(DATA, target)
    assert not target.exists()


@pytest.mark.parametrize("data, message", [
    (changed(DATA, speed_rpm=-1), "üretilemedi: "), (case("V7"), "Seçim yapılamadığı için"),
    (case("K4"), "küçük kasnakta delik ya da feder yuvası")])
def test_worker_reports_turkish_errors(tmp_path, data, message):
    with pytest.raises(CadError, match=message):
        step_worker.generate_belt_step(data, tmp_path / "a.step")


def test_this_process_does_not_load_cadquery():
    code = "import sys, belt_sizing.step_worker, belt_sizing.pipeline; assert 'cadquery' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True, cwd=step_worker.Path(__file__).resolve().parents[1])
