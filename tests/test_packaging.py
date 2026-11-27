import re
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

def test_readme_lists_every_dashboard_api_call():
    """The README's "Dashboard API calls" section must name each SDK method the app can call."""
    called = set()
    for source in (ROOT / "app").glob("*.py"):
        called |= set(re.findall(r"(?:\borg|organizations|networks)\.([a-z]+[A-Z]\w*)\(", source.read_text(encoding="utf-8")))
    assert len(called) >= 14, called
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme[readme.index("## Dashboard API calls"):readme.index("## Logging")]
    assert not [name for name in sorted(called) if f"`{name}`" not in section]
    # And the README names nothing the app does not call.
    listed = set(re.findall(r"`((?:get|update|rollbacks)[A-Z]\w*)`", section))
    assert listed == called, listed ^ called
