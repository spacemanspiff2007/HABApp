from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from HABApp.core.items import BaseValueItem


if TYPE_CHECKING:
    from HABApp.core.internals import EventBus
    from HABApp.mqtt.connection import MqttInterface


class MqttBaseItem(BaseValueItem):

    def __init__(self, name: str, initial_value: Any = None, last_value: Any = None, *,
                 interface: MqttInterface, event_bus: EventBus) -> None:
        super().__init__(name, initial_value, last_value, event_bus=event_bus)
        self._mqtt_interface: Final = interface
