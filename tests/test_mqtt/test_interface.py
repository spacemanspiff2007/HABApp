from unittest.mock import Mock

import pytest

from HABApp.config.models.mqtt import MqttConfig
from HABApp.mqtt.connection.interface import MqttAsyncInterface, MqttInterface
from HABApp.mqtt.connection.subscribe import SubscriptionHandler
from HABApp.mqtt.items.mqtt_base import MqttBaseItem
from tests.helpers.inspect import assert_same_signature


def test_sync_async_signature() -> None:
    for name in set(dir(MqttAsyncInterface)) | set(dir(MqttInterface)):
        if name.startswith('_'):
            continue

        assert_same_signature(
            getattr(MqttAsyncInterface, name),
            getattr(MqttInterface, name),
            eval_str=False
        )


@pytest.fixture
def sub_handler() -> Mock:
    return Mock(SubscriptionHandler)


@pytest.fixture
def interface(sub_handler: Mock) -> MqttAsyncInterface:
    return MqttAsyncInterface(MqttConfig(), Mock(), sub_handler)


@pytest.fixture
def item() -> MqttBaseItem:
    return MqttBaseItem('my/item/topic', event_bus=Mock(), interface=Mock())


class TestSubscribe:
    def test_single_topic(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.subscribe('a/b')
        sub_handler.subscribe.assert_called_once_with((('a/b', None),))

    def test_single_topic_with_qos(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.subscribe('a/b', qos=1)
        sub_handler.subscribe.assert_called_once_with((('a/b', 1),))

    def test_single_item(self, interface: MqttAsyncInterface, sub_handler: Mock, item: MqttBaseItem) -> None:
        interface.subscribe(item)
        sub_handler.subscribe.assert_called_once_with(((item.name, None),))

    def test_list_of_topics(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.subscribe(['a/b', 'c/d'])
        sub_handler.subscribe.assert_called_once_with((('a/b', None), ('c/d', None)))

    def test_list_of_topics_with_default_qos(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.subscribe(['a/b', 'c/d'], qos=2)
        sub_handler.subscribe.assert_called_once_with((('a/b', 2), ('c/d', 2)))

    def test_list_of_topic_qos_pairs(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        # Regression test: this used to always raise a TypeError
        interface.subscribe([('a/b', 1), ('c/d', 2)])
        sub_handler.subscribe.assert_called_once_with((('a/b', 1), ('c/d', 2)))

    def test_mixed_list_overrides_default_qos(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.subscribe(['a/b', ('c/d', 2)], qos=1)
        sub_handler.subscribe.assert_called_once_with((('a/b', 1), ('c/d', 2)))

    def test_item_in_topic_qos_pair(
            self, interface: MqttAsyncInterface, sub_handler: Mock, item: MqttBaseItem) -> None:
        interface.subscribe([(item, 1)])
        sub_handler.subscribe.assert_called_once_with(((item.name, 1),))

    def test_invalid_qos_raises_and_does_not_call_handler(
            self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        with pytest.raises(ValueError, match='Invalid QOS value'):
            interface.subscribe('a/b', qos=5)
        sub_handler.subscribe.assert_not_called()

    def test_invalid_topic_type_raises_and_does_not_call_handler(
            self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        with pytest.raises(TypeError, match='Invalid topic type'):
            interface.subscribe(123)
        sub_handler.subscribe.assert_not_called()

    def test_invalid_qos_in_pair_raises_and_does_not_call_handler(
            self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        with pytest.raises(ValueError, match='Invalid QOS value'):
            interface.subscribe([('a/b', 9)])
        sub_handler.subscribe.assert_not_called()


class TestUnsubscribe:
    def test_single_topic(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.unsubscribe('a/b')
        sub_handler.unsubscribe.assert_called_once_with(('a/b',))

    def test_single_item(self, interface: MqttAsyncInterface, sub_handler: Mock, item: MqttBaseItem) -> None:
        interface.unsubscribe(item)
        sub_handler.unsubscribe.assert_called_once_with((item.name,))

    def test_list_of_topics(self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        interface.unsubscribe(['a/b', 'c/d'])
        sub_handler.unsubscribe.assert_called_once_with(('a/b', 'c/d'))

    def test_list_mixed_with_item(
            self, interface: MqttAsyncInterface, sub_handler: Mock, item: MqttBaseItem) -> None:
        interface.unsubscribe(['a/b', item])
        sub_handler.unsubscribe.assert_called_once_with(('a/b', item.name))

    def test_invalid_topic_type_raises_and_does_not_call_handler(
            self, interface: MqttAsyncInterface, sub_handler: Mock) -> None:
        with pytest.raises(TypeError, match='Invalid topic type'):
            interface.unsubscribe(123)
        sub_handler.unsubscribe.assert_not_called()
