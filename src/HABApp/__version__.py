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

from importlib.metadata import PackageNotFoundError, version


try:
    # Normal case: HABApp has been installed (pip install, Docker image, ...) and the version
    # that setuptools_scm baked in at build time is available from the package metadata.
    __version__ = version('HABApp')
except PackageNotFoundError:
    # Running directly from a git checkout without an installed package (e.g. tests, docs build).
    # Compute the version the same way it would be computed at build time.
    try:
        from pathlib import Path

        from setuptools_scm import get_version

        # src/HABApp/__version__.py -> src/HABApp -> src -> repo root
        _repo_root = Path(__file__).resolve().parents[2]
        __version__ = get_version(root=_repo_root)
    except Exception:
        __version__ = '0.0.0+unknown'
