from collections.abc import Mapping
from typing import Any, Final, Self, override

from whenever import Instant

from HABApp.openhab.definitions.websockets import (
    ItemCommandSendEvent,
    ItemStateSendEvent,
    ItemTimeSeriesSendEvent,
)
from HABApp.openhab.definitions.websockets import item_value_types as item_value_types_module
from HABApp.openhab.definitions.websockets.base import BaseOutEvent
from HABApp.openhab.definitions.websockets.item_events import TimeSeriesPolicyStr
from HABApp.openhab.definitions.websockets.item_value_types import ItemValueBase


def _get_time_series_type(value: ItemValueBase) -> type[ItemValueBase]:
    """Look up the TimeSeries variant of an ``ItemValueBase`` model by name convention, e.g.
    ``DecimalTypeModel`` -> ``DecimalTimeSeriesTypeModel``
    """
    suffix = 'TypeModel'
    name = type(value).__name__
    ts_name = f'{name.removesuffix(suffix)}TimeSeries{suffix}'
    if (ts_cls := getattr(item_value_types_module, ts_name, None)) is None:
        msg = f'{name} does not support time series values'
        raise ValueError(msg)
    return ts_cls

# Todo: This is a back hack, think of something better!
def _to_time_series_entry(value: ItemValueBase, timestamp: Instant) -> ItemValueBase:
    ts_cls = _get_time_series_type(value)
    return ts_cls(timestamp=timestamp, **value.model_dump(by_alias=True))


class OutgoingEventBase[T: ItemCommandSendEvent | ItemStateSendEvent]:
    __slots__ = ('_event', '_name', '_types')

    def __init__(self, name: str, *types: str | type[ItemValueBase], event: type[T]) -> None:
        self._event: Final = event
        self._name: Final = name
        self._types: Final = tuple(self._check_type(t, check_existing=False) for t in types)

        if not issubclass(event, BaseOutEvent):
            msg = f'Expected {BaseOutEvent.__name__}, got {event}'
            raise TypeError(msg)

        if len(set(self._types)) != len(self._types):
            msg = 'Duplicate entries in types'
            raise ValueError(msg)

    def _check_type(self, other: Any, *, check_existing: bool = True) -> type[ItemValueBase]:
        if isinstance(other, str):
            suffix = 'TypeModel'
            available = {
                name.removesuffix(suffix): getattr(item_value_types_module, name)
                for name in dir(item_value_types_module) if name.endswith(suffix)
            }
            if (other := available.get(other)) is None:
                msg = f'Unknown type: {other}! Available: {", ".join(sorted(available))}'
                raise ValueError(msg)

        if not issubclass(other, ItemValueBase):
            msg = f'Expected ItemValueBase, got {other}'
            raise TypeError(msg)

        if check_existing and other in self._types:
            msg = f'{other.__name__} already in {self._name:s}'
            raise ValueError(msg)
        return other

    def __or__(self, other: type[ItemValueBase]) -> Self:
        to_add = self._check_type(other)
        return self.__class__(self._name, *self._types, to_add)

    def supported_event_names(self) -> tuple[str, ...]:
        return tuple(t.__name__ for t in self._types)

    def create_event(self, name: str, value: Any, *, source: str | None = None) -> T:
        return self._event.create(name, self._convert_value(value), source=source)

    def _convert_value(self, value: Any) -> ItemValueBase:
        for t in self._types:
            if (r := t.from_value(value)) is not None:
                return r

        if isinstance(value, ItemValueBase):
            return value

        msg = f"Invalid value: '{value}' ({type(value)}) for {self._name:s}"
        raise ValueError(msg)

    def __repr__(self) -> str:
        return f'{self.__class__.__name__}{self._name:s}({", ".join(self.supported_event_names())})'


class OutgoingStateEvent(OutgoingEventBase[ItemStateSendEvent]):

    @override
    def __init__(self, name: str, *types: str | type[ItemValueBase]) -> None:
        super().__init__(name, *types, event=ItemStateSendEvent)

    def create_time_series_event(self, name: str, values: Mapping[Instant, Any], *,
                                 policy: TimeSeriesPolicyStr = 'ADD',
                                 source: str | None = None) -> ItemTimeSeriesSendEvent:
        entries = tuple(
            _to_time_series_entry(self._convert_value(value), timestamp) for timestamp, value in values.items()
        )
        return ItemTimeSeriesSendEvent.create(name, entries, policy=policy, source=source)


class OutgoingCommandEvent(OutgoingEventBase[ItemCommandSendEvent]):
    @override
    def __init__(self, name: str, *types: str | type[ItemValueBase]) -> None:
        super().__init__(name, *types, event=ItemCommandSendEvent)
