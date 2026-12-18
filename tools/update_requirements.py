from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tomllib
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent


def _read_min_python_version() -> str:
    # Read the lower bound straight from "requires-python" in pyproject.toml instead of
    # duplicating/hardcoding it here - so the two can never silently drift apart.
    pyproject = tomllib.loads((REPO_ROOT / 'pyproject.toml').read_text('utf-8'))
    requires_python: str = pyproject['project']['requires-python'].replace(' ', '')

    if m := re.fullmatch(r'>=(3\.\d\d)', requires_python):
        return m.group(1)

    msg = f'Unsupported requires-python specifier {requires_python!r} (expected a ">=X.Y" lower bound)'
    raise ValueError(msg)


# Passed explicitly (as "--python-version") to every compile below: without it, uv falls back
# to whichever interpreter it happens to discover as the default on the machine/runner (e.g.
# the newest one installed), NOT to the project's "requires-python" floor - which would
# silently (and wrongly) narrow the resolved/supported range depending on who/where the compile
# is run.
# Combined with "--universal" this is a *lower bound*, not an exact pin: the resulting file
# stays valid (with markers where needed) for every Python version above it too.
MIN_PYTHON_VERSION = _read_min_python_version()

REQUIREMENTS_TESTS = REPO_ROOT / 'requirements_tests.txt'
REQUIREMENTS_SETUP = REPO_ROOT / 'requirements_setup.txt'
REQUIREMENTS_DEV = REPO_ROOT / 'requirements.txt'
REQUIREMENTS_DOCS = REPO_ROOT / 'docs' / 'requirements.txt'


def compile_group(*, group: str, output: Path, upgrade: bool, constraint: Path | None = None) -> None:
    output_rel = output.relative_to(REPO_ROOT)
    cmd = [
        'uv', 'pip', 'compile',
        '--group', group,
        '--universal',
        '--python-version', MIN_PYTHON_VERSION,
        '--output-file', str(output_rel),
    ]
    if constraint is not None:
        cmd += ['--constraint', str(constraint.relative_to(REPO_ROOT))]
    if upgrade:
        cmd.append('--upgrade')

    print(f'Compiling {output_rel} ...')
    # cwd=REPO_ROOT so uv picks up ./pyproject.toml automatically and so the relative paths
    # above resolve correctly.
    # Note: pyproject.toml must NOT also be passed as a positional source file - doing so
    # makes uv additionally resolve the project's own (dynamic) [project.dependencies],
    # which duplicates/confuses the resolution.
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--upgrade', action='store_true',
        help='Bump every pin to the latest version allowed by the ranges in pyproject.toml'
    )
    args = parser.parse_args()

    # When --output-file already exists, uv reads the versions already pinned in it and reuses them if they still
    # satisfy the current constraints — it only resolves to something newer when forced to
    # (e.g. the old pin no longer matches an updated pyproject.toml requirement).
    do_upgrade = args.upgrade

    # "dev" is the largest group. compiled first, unconstrained, as
    # the ground truth every other (smaller) group below is kept consistent with.
    compile_group(group='dev', output=REQUIREMENTS_DEV, upgrade=do_upgrade)

    # Single universal file (markers cover the whole supported Python-version/platform matrix)
    # used by every CI test-matrix entry, tox, and the slotscheck job. Constrained against
    # requirements.txt (see module docstring) so it always agrees with the ground truth.
    compile_group(
        group='tests', output=REQUIREMENTS_TESTS, upgrade=do_upgrade, constraint=REQUIREMENTS_DEV
    )

    # Ships as the published package's exact runtime dependencies, see
    # [tool.setuptools.dynamic] in pyproject.toml. Constrained against requirements.txt
    # (see module docstring) so it always agrees with what CI actually tested.
    compile_group(
        group='base', output=REQUIREMENTS_SETUP, upgrade=do_upgrade, constraint=REQUIREMENTS_DEV
    )

    # The docs build - constrained against requirements.txt for the same reason as above.
    compile_group(
        group='docs', output=REQUIREMENTS_DOCS, upgrade=do_upgrade, constraint=REQUIREMENTS_DEV
    )


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)
