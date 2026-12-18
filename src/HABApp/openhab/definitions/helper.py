from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel
from whenever import SYSTEM_TZ, Instant, OffsetDateTime, PlainDateTime, ZonedDateTime

from HABApp.core.internals.context import get_current_context_or_none
from HABApp.core.types import HSB, RGB
from HABApp.openhab.definitions.websockets.item_value_types import RawTypeModel


def convert_to_oh_str(obj: Any) -> str:
    if isinstance(obj, (str, int, float)):
        return str(obj)

    if isinstance(obj, datetime):
        # Add timezone (if not yet defined) to string, then remove anything below ms.
        # 2018-11-19T09:47:38.284000+0100 -> 2018-11-19T09:47:38.284+0100
        return obj.astimezone(None).strftime('%Y-%m-%dT%H:%M:%S.%f%z')

    if obj is None:
        return 'NULL'

    if isinstance(obj, RGB):
        obj = obj.to_hsb()

    if isinstance(obj, (list, tuple, set, frozenset)):
        return ','.join(convert_to_oh_str(x) for x in obj)

    if isinstance(obj, BaseModel):
        return obj.model_dump_json()

    if isinstance(obj, HSB):
        # noinspection PyProtectedMember
        return f'{obj._hue:.2f},{obj._saturation:.2f},{obj._brightness:.2f}'

    if isinstance(obj, bytes):
        return RawTypeModel.from_value(obj).value

    # https://whenever.readthedocs.io/en/latest/overview.html#iso-8601
    if isinstance(obj, (Instant, PlainDateTime, ZonedDateTime, OffsetDateTime)):
        return obj.format_iso()

    raise ValueError()


def convert_to_instant(value: Instant | ZonedDateTime | OffsetDateTime | datetime) -> Instant:
    if isinstance(value, Instant):
        return value
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return OffsetDateTime(value).to_instant()
        return PlainDateTime(value).assume_tz(SYSTEM_TZ).to_instant()
    if isinstance(value, (ZonedDateTime, OffsetDateTime)):
        return value.to_instant()

    msg = f'Invalid timestamp: {value!r} ({type(value)})'
    raise TypeError(msg)


def map_null_str(value: str | None) -> str | None:
    if value in ('NULL', 'UNDEF'):
        return None
    return value


def get_source(source: str | None) -> str | None:
    if source is not None:
        # use source from user
        return source

    # try building it automatically through the rule context
    if (ctx := get_current_context_or_none()) is None:
        return None

    return ctx.rule.rule_name
