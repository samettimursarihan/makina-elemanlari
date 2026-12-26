"""Üç paketin şekilleri pyplot'a kaydedilmez: başka bir iş parçacığının plt.close("all") çağrısı çizimi bozamaz."""
import threading
from pathlib import Path

import matplotlib.pyplot as plt
import pytest

import belt_sizing.pipeline
import gear_sizing.pipeline
import shaft_sizing.pipeline
from belt_sizing import chart_plotting
from belt_sizing import plotting as belt_drawings
from gear_sizing import plotting as gear_drawings
from shaft_sizing.input_loader import load_input
from tests.disli_ornekleri import design as gear_design
from tests.disli_ornekleri import example as gear_example
from tests.kayis_ornekleri import EXAMPLES
from tests.kayis_ornekleri import design as belt_design
from tests.kayis_ornekleri import example as belt_example

SHAFTS = EXAMPLES.parent


def draw_all(folder):
    """Üç paketin çizimleri: {dosya: PNG}. Mil: kuvvet şeması, sehim ve Smith çizimleri de olan tasarımlar."""
    images = []
    for name in ("tasarim_rijitlik", "kasnak_disli"):
        analysis = shaft_sizing.pipeline.Analysis(load_input(SHAFTS / f"{name}.yaml"))
        images += shaft_sizing.pipeline.create_plots(analysis, folder, name)
    images += gear_sizing.pipeline.create_plots(gear_design(gear_example("delikli")), folder, "delikli")
    for name in ("govdeli", "duz", "disli_kayis"):
        images += belt_sizing.pipeline.create_plots(belt_design(belt_example(name)), folder, name)
    return {path.name: path.read_bytes() for _, path in images}


@pytest.fixture
def closer():
    """Streamlit gibi: başka bir iş parçacığı, birkaç ms arayla bütün pyplot şekillerini kapatır."""
    stop, calls = threading.Event(), []

    def run():
        while not stop.wait(0.003):
            plt.close("all")
            calls.append(1)
    thread = threading.Thread(target=run, daemon=True)
    yield lambda: (thread.start(), calls)[1]
    stop.set()
    if thread.ident is not None:
        thread.join(10)


def test_drawings_survive_close_all(tmp_path, closer):
    quiet = draw_all(tmp_path / "a")
    calls = closer()
    disturbed = draw_all(tmp_path / "b")
    assert len(calls) > 20 and len(quiet) > 20
    assert [name for name in quiet if quiet[name] != disturbed[name]] == [] and quiet.keys() == disturbed.keys()


def test_figures_are_not_registered():
    before = plt.get_fignums()
    gear, belt, flat = (gear_design(gear_example("duz")), belt_design(belt_example("v")), belt_design(belt_example("duz")))
    figures = [build(gear.inp, gear.result) for build in (gear_drawings.build_pair_figure, gear_drawings.build_mesh_figure,
                                                          gear_drawings.build_root_figure)]
    figures += [belt_drawings.build_layout_figure(belt.inp, belt.result), chart_plotting.build_selection_figure(belt),
                chart_plotting.build_stress_figure(flat.inp, flat.result)]
    assert plt.get_fignums() == before and all(fig.canvas.manager is None for fig in figures)


def test_only_one_place_creates_figures():
    for package in ("shaft_sizing", "gear_sizing", "belt_sizing"):
        for path in (SHAFTS.parent / package).glob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "pyplot as" not in source and "import pyplot" not in source, path.name
            assert (" Figure(" in source) == (Path(package, path.name) == Path("shaft_sizing", "plotting.py")), path.name
