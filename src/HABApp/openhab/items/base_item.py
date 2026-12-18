import datetime
from collections.abc import Callable, Mapping
from typing import Any, Final, NamedTuple, Self, override

from immutables import Map
from pydantic import ValidationError
from whenever import Instant, OffsetDateTime, ZonedDateTime

from HABApp.core.const import MISSING
from HABApp.core.internals import EventBus
from HABApp.core.items import BaseValueItem
from HABApp.core.lib.funcs import compare as _compare
from HABApp.openhab.connection.handler import OpenHabSyncInterface
from HABApp.openhab.definitions.helper import convert_to_instant, get_source
from HABApp.openhab.definitions.websockets.item_events import TimeSeriesPolicyStr
from HABApp.openhab.items._event_builder import OutgoingCommandEvent, OutgoingStateEvent


class MetaData(NamedTuple):
    value: str
    config: Mapping[str, Any] = Map()


class OpenhabItem(BaseValueItem):
    """Base class for items which exists in OpenHAB.

    :ivar str name:
    :ivar Any value:
    :ivar Any last_value:
    :ivar str | None label:
    :ivar frozenset[str] tags:
    :ivar frozenset[str] groups:
    :ivar Mapping[str, MetaData] metadata:
    """

    _update_to_oh: OutgoingStateEvent
    _command_to_oh: OutgoingCommandEvent

    def __init__(self, name: str, initial_value: Any = None, last_value: Any = None,
                 label: str | None = None, tags: frozenset[str] = frozenset(), groups: frozenset[str] = frozenset(),
                 metadata: Mapping[str, MetaData] = Map(), *,
                 event_bus: EventBus, interface: OpenHabSyncInterface) -> None:

        super().__init__(name, initial_value=initial_value, last_value=last_value, event_bus=event_bus)

        self.label: str | None = label
        self.tags: frozenset[str] = tags
        self.groups: frozenset[str] = groups
        self.metadata: Mapping[str, MetaData] = metadata

        self._oh: Final = interface

    def _update_item_definition(self, item: Self) -> None:
        self.label = item.label
        self.tags = item.tags
        self.groups = item.groups
        self.metadata = item.metadata

    @staticmethod
    def _state_from_oh_str(state: str):
        """Gets called to convert the state if it is not None"""
        raise NotImplementedError()

    @classmethod
    def _state_from_oh_str_or_none(cls, name: str, value: str, log_func: Callable[[str], None] | None = None) -> Any:
        """Gets called to convert the state if it is not None. If conversion fails None will be returned"""
        try:
            return cls._state_from_oh_str(value)
        except ValidationError:
            if log_func:
                log_func(f'Invalid value for {cls.__name__:s} {name:s}: "{value}"! Using None instead')
            return None

    def oh_send_command(self, value: Any = MISSING, *, source: str | None = None) -> None:
        """Send a command to the openHAB item

        :param value: (optional) value to be sent. If not specified the current item value will be used.
        :param source: (optional) source where this command comes from
        """
        new_value: Final = self.value if value is MISSING else value

        # noinspection protected-member
        self._oh._send_websocket_event(
            self._command_to_oh.create_event(self._name, new_value, source=get_source(source))
        )

    # For the openhab items HABApp internal commands make not much sense
    # so we send the commands to openHAB
    @override
    def command_value(self, value: Any) -> None:
        """Send a command to the openHAB item, the same as oh_send_command

        :param value: value to be sent
        """
        self.oh_send_command(value)

    def oh_post_update(self, value: Any = MISSING, *, source: str | None = None) -> None:
        """Post an update to the openHAB item

        :param value: (optional) value to be posted. If not specified the current item value will be used.
        :param source: (optional) source where this update comes from
        """
        new_value: Final = self.value if value is MISSING else value

        # noinspection protected-member
        self._oh._send_websocket_event(
            self._update_to_oh.create_event(self._name, new_value, source=get_source(source))
        )

    def oh_post_time_series(
            self, values: Mapping[datetime.datetime | Instant | ZonedDateTime | OffsetDateTime, Any],
            *, policy: TimeSeriesPolicyStr = 'ADD', source: str | None = None) -> None:
        """Post a time series of future (or past) values to the openHAB item.

        This requires a websocket connection with an access token that has admin privileges and the item has to
        be linked to a persistence service which supports writing time series.

        :param values: Mapping of timestamp to value, e.g. a ``dict``. ``timestamp`` may be a
            :class:`~datetime.datetime` or a ``whenever`` ``Instant``, ``ZonedDateTime`` or ``OffsetDateTime``
        :param policy: ``ADD`` adds the values to the already persisted data, ``REPLACE`` replaces all persisted
            values which are newer than the earliest of the given timestamps
        :param source: (optional) source where this time series comes from
        """
        entries: Final = {convert_to_instant(ts): value for ts, value in values.items()}

        # noinspection protected-member
        self._oh._send_websocket_event(
            self._update_to_oh.create_time_series_event(
                self._name, entries, policy=policy, source=get_source(source)
            )
        )

    def oh_post_update_if(self, new_value, *, equal=MISSING, eq=MISSING, not_equal=MISSING, ne=MISSING,
                          lower_than=MISSING, lt=MISSING, lower_equal=MISSING, le=MISSING,
                          greater_than=MISSING, gt=MISSING, greater_equal=MISSING, ge=MISSING,
                          is_=MISSING, is_not=MISSING,
                          source: str | None = None) -> bool:
        """
        Post a value depending on the current state of the item. If one of the comparisons is true the new state
        will be posted.

        :param new_value: new value to post
        :param equal: item state has to be equal to the passed value
        :param eq: item state has to be equal to the passed value
        :param not_equal: item state has to be not equal to the passed value
        :param ne: item state has to be not equal to the passed value
        :param lower_than: item state has to be lower than the passed value
        :param lt: item state has to be lower than the passed value
        :param lower_equal: item state has to be lower equal the passed value
        :param le: item state has to be lower equal the passed value
        :param greater_than: item state has to be greater than the passed value
        :param gt: item state has to be greater than the passed value
        :param greater_equal: item state has to be greater equal the passed value
        :param ge: item state has to be greater equal the passed value
        :param is_: item state has to be the same object as the passt value (e.g. None)
        :param is_not: item state has to be not the same object as the passt value (e.g. None)
        :param source: (optional) source where this update comes from

        :return: `True` if the new value was posted else `False`
        """

        if _compare(self.value, equal=equal, eq=eq, not_equal=not_equal, ne=ne,
                    lower_than=lower_than, lt=lt, lower_equal=lower_equal, le=le,
                    greater_than=greater_than, gt=gt, greater_equal=greater_equal, ge=ge, is_=is_, is_not=is_not):
            self.oh_post_update(new_value, source=source)
            return True
        return False

    def get_persistence_data(self, persistence: str | None = None,
                             start_time: datetime.datetime | None = None,
                             end_time: datetime.datetime | None = None):
        """Query historical data from the OpenHAB persistence service

        :param persistence: name of the persistence service (e.g. ``rrd4j``, ``mapdb``). If not set default will be used
        :param start_time: return only items which are newer than this
        :param end_time: return only items which are older than this
        """

        return self._oh.get_persistence_data(
            self._name, persistence, start_time, end_time
        )
