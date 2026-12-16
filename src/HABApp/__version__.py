# Version scheme:
# YEAR.MONTH.COUNTER
# YEAR, MONTH are two digits and zero-padded
# COUNTER resets every month and starts with 0
# For example:
# - 23.09.0
# - 23.09.1
# - 23.10.0
#
# The version is derived from git tags/commit-distance by setuptools_scm (see pyproject.toml),
# so it is never hand-maintained here. A release tag (e.g. "26.11.1") yields that exact version.
# Commits after the last tag yield e.g. "26.11.2.devN+g<sha>" so every build is distinguishable.
from typing import Final


def _get_version() -> str:
    from importlib.metadata import PackageNotFoundError, version  # noqa: PLC0415

    try:
        # Normal case: HABApp has been installed (pip install, Docker image, ...) and the
        # version that setuptools_scm baked in at build time is available from the package
        # metadata.
        return version('HABApp')
    except PackageNotFoundError:
        pass

    # Running directly from a git checkout without an installed package (e.g. tests, docs
    # build). Compute the version the same way it would be computed at build time.
    try:
        from pathlib import Path  # noqa: PLC0415

        from setuptools_scm import get_version  # noqa: PLC0415

        # src/HABApp/__version__.py -> src/HABApp -> src -> repo root
        repo_root = Path(__file__).resolve().parent.parent.parent
        return get_version(root=repo_root)
    except Exception:
        return '0.0.0+unknown'


__version__: Final = _get_version()
del _get_version
