from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel

from HABApp.config.models.mqtt import QOS, MqttConfig
from HABApp.core.asyncio import run_func_from_async
from HABApp.core.const.json import dump_json
from HABApp.core.internals import ItemRegistryItem
from HABApp.mqtt.connection.publish import MqttPublishQueueType
from HABApp.mqtt.connection.subscribe import SubscriptionHandler
from HABApp.mqtt.util import MqttPublishOptions


if TYPE_CHECKING:
    from HABApp.mqtt.items.mqtt_base import MqttBaseItem


type MqttUserPayload = (
    str | bytes | bytearray | int | float | BaseModel | dict | list | set | frozenset | None
)


class MqttAsyncInterface:
    __slots__ = ('_config_pub', '_pub_queue', '_sub_handler')

    def __init__(self, config: MqttConfig, publish_queue: MqttPublishQueueType,
                 subscription_handler: SubscriptionHandler) -> None:

        self._pub_queue: Final = publish_queue
        self._config_pub: Final = config.publish
        self._sub_handler: Final = subscription_handler

    def publish(self, topic: str | MqttBaseItem, payload: MqttUserPayload, *,
                qos: QOS | None = None, retain: bool | None = None) -> None:
        """
        Publish a value under a certain topic.
        If qos and/or retain is not set the value from the configuration file will be used.

        :param topic: MQTT topic or item
        :param payload: MQTT Payload
        :param qos: QoS, can be 0, 1 or 2. If not specified the value from configuration file will be used.
        :param retain: retain message. If not specified the value from configuration file will be used.
        """
        if isinstance(topic, ItemRegistryItem):
            topic = topic.name

        data: MqttUserPayload

        if not isinstance(payload, (str, bytes, bytearray, int, float)):
            if isinstance(payload, BaseModel):
                data = payload.model_dump_json()
            elif isinstance(payload, (dict, list, set, frozenset)):
                data = dump_json(payload)
            elif payload is None:
                data = payload
            else:
                msg = f'Payload must be of type str, bytes, bytearray, int, float or None, got {type(payload).__name__}'
                raise TypeError(msg)
        else:
            data = payload

        if qos is None:
            qos = self._config_pub.qos
        if retain is None:
            retain = self._config_pub.retain

        self._pub_queue.put_nowait((topic, data, qos, retain))
        return None

    def publish_options(self, topic: str, *, qos: QOS | None = None, retain: bool | None = None) -> MqttPublishOptions:
        """Allows to store the topic, qos and retain settings for a topic. These values can then be used to publish

        :param topic: MQTT topic
        :param qos: QoS, can be 0, 1 or 2. If not specified the value from configuration file will be used.
        :param retain: retain message. If not specified the value from configuration file will be used.
        """
        return MqttPublishOptions(topic=topic, qos=qos, retain=retain, interface=self)

    @staticmethod
    def _validate_qos(value: Any) -> QOS | None:
        # don't let bool or floats which compare equal fall through but raise instead
        if value is None or (type(value) is int and value in (0, 1, 2)):
            return value

        msg: Final = f'Invalid QOS value: {value}'
        raise ValueError(msg)

    @staticmethod
    def _validate_topic(value: Any) -> str:
        if isinstance(value, str):
            return value

        if isinstance(value, ItemRegistryItem):
            return value.name

        msg: Final = f'Invalid topic type: {type(value).__name__}'
        raise TypeError(msg)

    def _get_topic_qos_pair(self, topic: str | MqttBaseItem | tuple[str, int | None], *,
                            default_qos: QOS | None = None) -> tuple[str, QOS | None]:

        if isinstance(topic, tuple):
            _topic, _qos = topic
            ret_topic: Final = self._validate_topic(_topic)
            ret_qos: Final = self._validate_qos(_qos)
            return ret_topic, ret_qos if ret_qos is not None else default_qos

        return self._validate_topic(topic), default_qos

    def subscribe(self, topic_or_topics: str | MqttBaseItem | Iterable[str] | Iterable[tuple[str, int | None]], *,
                  qos: QOS | None = None) -> None:
        """
        Subscribe to a MQTT topic. Note that subscriptions made this way are volatile and will only remain until
        the next restart.

        :param topic_or_topics: MQTT topic or multiple topic qos pairs to subscribe to
        :param qos: QoS, can be 0, 1 or 2.  If not specified value from configuration file will be used.
        """

        # rise early if the provided qos is invalid
        self._validate_qos(qos)

        topics: tuple[tuple[str, QOS | None], ...]

        if isinstance(topic_or_topics, (str, ItemRegistryItem)) or not isinstance(topic_or_topics, Iterable):
            topics = (self._get_topic_qos_pair(topic_or_topics, default_qos=qos),)
        else:
            topics = tuple(self._get_topic_qos_pair(obj, default_qos=qos) for obj in topic_or_topics)

        self._sub_handler.subscribe(topics)

    def unsubscribe(self, topic_or_topics: str | MqttBaseItem | Iterable[str | MqttBaseItem]) -> None:
        """
        Unsubscribe from a MQTT topic

        :param topic_or_topics: MQTT topic
        """
        topics: tuple[str, ...] = (
            (self._validate_topic(topic_or_topics),)
            if isinstance(topic_or_topics, (str, ItemRegistryItem)) or not isinstance(topic_or_topics, Iterable) else
            tuple(self._validate_topic(obj) for obj in topic_or_topics)
        )
        self._sub_handler.unsubscribe(topics)


class MqttInterface:
    __slots__ = ('_i',)

    def __init__(self, async_interface: MqttAsyncInterface) -> None:
        self._i: Final = async_interface

    def publish(self, topic: str | MqttBaseItem, payload: MqttUserPayload, *,
                qos: QOS | None = None, retain: bool | None = None) -> None:
        """
        Publish a value under a certain topic.
        If qos and/or retain is not set the value from the configuration file will be used.

        :param topic: MQTT topic or item
        :param payload: MQTT Payload
        :param qos: QoS, can be 0, 1 or 2. If not specified the value from configuration file will be used.
        :param retain: retain message. If not specified the value from configuration file will be used.
        """
        return run_func_from_async(self._i.publish, topic, payload, qos=qos, retain=retain)

    def publish_options(self, topic: str, *, qos: QOS | None = None, retain: bool | None = None) -> MqttPublishOptions:
        """Allows to store the topic, qos and retain settings for a topic. These values can then be used to publish

        :param topic: MQTT topic
        :param qos: QoS, can be 0, 1 or 2. If not specified the value from configuration file will be used.
        :param retain: retain message. If not specified the value from configuration file will be used.
        """
        return MqttPublishOptions(topic=topic, qos=qos, retain=retain, interface=self)

    def subscribe(self, topic_or_topics: str | MqttBaseItem | Iterable[str] | Iterable[tuple[str, int | None]], *,
                  qos: QOS | None = None) -> None:
        """
        Subscribe to a MQTT topic. Note that subscriptions made this way are volatile and will only remain until
        the next restart.

        :param topic_or_topics: MQTT topic or multiple topic qos pairs to subscribe to
        :param qos: QoS, can be 0, 1 or 2.  If not specified value from configuration file will be used.
        """
        return run_func_from_async(self._i.subscribe, topic_or_topics, qos=qos)

    def unsubscribe(self, topic_or_topics: str | MqttBaseItem | Iterable[str | MqttBaseItem]) -> None:
        """
        Unsubscribe from a MQTT topic

        :param topic_or_topics: MQTT topic
        """
        return run_func_from_async(self._i.unsubscribe, topic_or_topics)
