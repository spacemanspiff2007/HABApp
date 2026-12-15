# Import datetime the way a user rule module would - this must stay in sync with
# the patched time even though the reference to the class was taken before the patch exists.
from datetime import UTC
from datetime import datetime as dt_datetime

from whenever import Instant

from HABApp.testing.conftest import *  # noqa: F403
from HABApp.testing.time import PatchedTimeHelper


def test_datetime_and_whenever_are_patched(patched_time_helper: PatchedTimeHelper) -> None:
    whenever_now = Instant.now().to_stdlib()
    stdlib_now = dt_datetime.now(UTC)
    assert whenever_now == stdlib_now

    patched_time_helper.advance(60)

    new_whenever_now = Instant.now().to_stdlib()
    new_stdlib_now = dt_datetime.now(UTC)

    # whenever and the stdlib datetime must still show the same (advanced) time
    assert new_whenever_now == new_stdlib_now
    assert new_whenever_now == whenever_now + (new_stdlib_now - stdlib_now)
    assert (new_stdlib_now - stdlib_now).total_seconds() == 60
