import re
import tomllib
from pathlib import Path

from packaging.version import VERSION_PATTERN

import HABApp.__check_dependency_packages__
from HABApp import __version__


def test_installation_check() -> None:
    re_name = re.compile(r'^([A-Za-z_-]{3,})')
    pyproject = Path(__file__).parent.parent / 'pyproject.toml'
    assert pyproject.is_file()

    with pyproject.open('rb') as f:
        data = tomllib.load(f)
    base_deps = data['dependency-groups']['base']

    found = set()
    for entry in base_deps:
        # Plain requirement strings only - no "{include-group = ...}" entries expected here
        assert isinstance(entry, str)
        found.add(re_name.search(entry).group(1))

    coded = set(HABApp.__check_dependency_packages__.get_dependencies())

    assert coded == found


def test_version() -> None:
    check = re.compile(VERSION_PATTERN, re.VERBOSE | re.IGNORECASE)
    assert check.fullmatch(__version__)
