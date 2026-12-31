"""GitHub Actions'taki iki test işi: her test dosyası tam birinde çalışır, yeni eklenen de kendiliğinden birine düşer."""
from fnmatch import fnmatch

import pytest
import yaml

from tests.test_disli_belge import ROOT

WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "testler.yml").read_text(encoding="utf-8"))
JOB = WORKFLOW["jobs"]["pytest"]
COMMAND = "python -m pytest -v -rs "


def arguments():
    """Her işin pytest'e verdiği değişkenler."""
    command = JOB["steps"][-1]["run"]
    assert command == COMMAND + "${{ matrix.testler }}"
    return [part["testler"].split() for part in JOB["strategy"]["matrix"]["include"]]


def runs(words, file):
    """Bu değişkenlerle pytest dosyayı çalıştırır mı? Tanınmayan seçenek (-k, -m…) testi düşürür."""
    chosen, dropped = [], []
    for word in words:
        option, sign, pattern = word.partition("=")
        if sign and option in ("--ignore", "--ignore-glob"):
            dropped.append(pattern)
        else:
            assert not word.startswith("-"), word
            chosen.append(word)
    return (not chosen or any(fnmatch(file, p) for p in chosen)) and not any(fnmatch(file, p) for p in dropped)


FILES = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "tests").rglob("test_*.py"))
NEW = ["tests/test_yeni.py", "tests/test_arayuz_yeni.py", "tests/test_app_yeni.py", "tests/test_apps.py"]


@pytest.mark.parametrize("file", [*FILES, *NEW])
def test_every_file_runs_in_exactly_one_job(file):
    assert [runs(words, file) for words in arguments()].count(True) == 1


def test_split_between_the_jobs():
    page, rest = ({file for file in FILES if runs(words, file)} for words in arguments())
    assert page == {file for file in FILES if file == "tests/test_app.py" or file.startswith("tests/test_arayuz_")}
    assert "tests/test_civata_beklenen.py" in rest


def test_a_failing_job_does_not_stop_the_other():
    assert JOB["strategy"]["fail-fast"] is False and list(WORKFLOW["jobs"]) == ["pytest"]
