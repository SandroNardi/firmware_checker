import tomllib
from pathlib import Path

import meraki

ROOT = Path(__file__).resolve().parent.parent


def test_requirements_match_pyproject():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    requirements = [line.strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert project["dependencies"] == requirements == ["meraki>=4.7,<5"]


def test_installed_sdk_is_in_the_supported_range():
    major, minor = (int(part) for part in meraki.__version__.split(".")[:2])
    assert major == 4 and minor >= 7
