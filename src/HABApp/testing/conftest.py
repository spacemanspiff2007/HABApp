# ruff: noqa: PLR0913, S101

import os
from collections.abc import AsyncGenerator, Generator
from pathlib import Path, PurePath
from types import ModuleType
from typing import Any, Final, Literal
from unittest.mock import Mock

import eascheduler
import pytest
import time_machine
from easyconfig.yaml import yaml_safe as _yaml_safe
from whenever import Instant
from whenever import patch_current_time as _patch_current_time
from whenever._utils import _TimePatch

import HABApp.rule.rule as rule_module
from HABApp.config import ApplicationConfig
from HABApp.config.models.mqtt import MqttConfig
from HABApp.core.internals import EventBus, ExecutorFactory, ItemRegistry
from HABApp.core.items.base_item_times_data import ItemTimesBackup
from HABApp.core.lib import DebouncedCallRegistry
from HABApp.core.lib.asyncio import AsyncioProvider
from HABApp.core.provider import HABAPP_PROVIDER, HabAppObjProvider
from HABApp.mqtt import MqttAsyncInterface, MqttInterface
from HABApp.mqtt.connection.messages import MessagesHandler
from HABApp.mqtt.connection.messages import MessagesHandler as MqttMessagesHandler
from HABApp.openhab.connection.handler import OpenHabAsyncInterface, OpenHabSyncInterface
from HABApp.openhab.item_registry_handler import OhItemRegistryHandler
from HABApp.parameters import registry as parameter_registry_module
from HABApp.parameters.registry import ParameterFile, ParameterRegistry
from HABApp.rule.rule_hook import HABAppRuleHook
from HABApp.testing.executor import HABAppTestingExecutorFactory
from HABApp.testing.inspect_habapp import find_in_modules
from HABApp.testing.items import UserItemFactory, UserItems
from HABApp.testing.mqtt import MqttLoopbackQueue
from HABApp.testing.oh import OhHttpLoopbackQueue, OhWebsocketLoopbackQueue, SentOhEventHistory
from HABApp.testing.rules import RuleRegistry
from HABApp.testing.scheduler import HABAppTestingScheduler, get_holiday, get_location
from HABApp.testing.time import HABAppTestingAsyncioProvider, PatchedTimeHelper, UserStartTimeOptions, UserTimeControl
from HABApp.util.rate_limiter.registry import RateLimiterRegistry


# Environment variable names which control testing
_ENV_PATH_TO_CONFIG: Final = 'HABAPP_TESTING__HABAPP_CONFIG'


@pytest.fixture(scope='session')
def habapp_config() -> ApplicationConfig | None:

    if not (env_value := os.environ.get(_ENV_PATH_TO_CONFIG)):
        return None

    path = Path(env_value)

    if not path.is_file():
        pytest.fail(reason=f'HABApp config does not exist: {path}')

    with path.open('r', encoding='utf-8') as file:
        cfg: dict[str, Any] = _yaml_safe.load(file)

    return ApplicationConfig.model_validate(cfg)


@pytest.fixture(scope='session')
def set_scheduler_config(habapp_config: ApplicationConfig | None) -> Literal['set_scheduler_config']:
    lat, long, elev = get_location(habapp_config)
    eascheduler.set_location(lat, long, elev)

    country, subdivision = get_holiday(habapp_config)
    eascheduler.setup_holidays(country, subdivision or None)

    return 'set_scheduler_config'


@pytest.fixture
def user_start_time() -> UserStartTimeOptions:
    return UserStartTimeOptions(start=Instant.now().round('hour', mode='floor'), keep_ticking=False)


@pytest.fixture
def patch_time_whenever(user_start_time: UserStartTimeOptions) -> Generator[_TimePatch, None, None]:
    with _patch_current_time(user_start_time.start, keep_ticking=user_start_time.keep_ticking) as p:
        yield p


@pytest.fixture
def patch_time_stdlib(user_start_time: UserStartTimeOptions) -> Generator[time_machine.Traveller, None, None]:
    start: Final = user_start_time.start
    instant: Final = start if isinstance(start, Instant) else start.to_instant()

    with time_machine.travel(instant.to_stdlib(), tick=user_start_time.keep_ticking) as traveller:
        yield traveller


@pytest.fixture
def patched_time_helper(patch_time_whenever: _TimePatch, patch_time_stdlib: time_machine.Traveller) -> PatchedTimeHelper:
    return PatchedTimeHelper(patch_time_whenever, patch_time_stdlib)


@pytest.fixture
async def asyncio_provider(patched_time_helper: PatchedTimeHelper) -> AsyncGenerator[HABAppTestingAsyncioProvider, Any]:

    asyncio: Final = HABAppTestingAsyncioProvider(patched_time_helper)

    yield asyncio

    for t in asyncio._tasks:
        t.cancel()
    await asyncio.wait_for_tasks()


@pytest.fixture
def time_control(asyncio_provider: HABAppTestingAsyncioProvider) -> UserTimeControl:
    return UserTimeControl(asyncio_provider)


@pytest.fixture
def item_registry() -> ItemRegistry:
    return ItemRegistry()


@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()


@pytest.fixture
def item_times_backup() -> ItemTimesBackup:
    return Mock(ItemTimesBackup)


@pytest.fixture(autouse=True)
def testing_scheduler(monkeypatch: pytest.MonkeyPatch,
                      asyncio_provider: HABAppTestingAsyncioProvider) -> Generator[HABAppTestingScheduler, Any, None]:

    scheduler: Final = HABAppTestingScheduler(asyncio_provider)

    def func(event_loop: Any, enabled: Any = None) -> HABAppTestingScheduler:
        return scheduler

    monkeypatch.setattr('HABApp.rule.scheduler.job_builder.AsyncHABAppScheduler', func)

    yield scheduler

    scheduler.remove_all()


@pytest.fixture(scope='session')
def habapp_provider_modules() -> tuple[tuple[ModuleType, str, Any], ...]:
    return tuple(find_in_modules(lambda x: x is HABAPP_PROVIDER))


@pytest.fixture
def debounced_call_registry(asyncio_provider: HABAppTestingAsyncioProvider) -> DebouncedCallRegistry:
    return DebouncedCallRegistry(asyncio_provider)


@pytest.fixture
def habapp_rate_limiter_registry() -> RateLimiterRegistry:
    return RateLimiterRegistry()


@pytest.fixture(autouse=True)
async def habapp_provider(  # noqa: PLR0913, PLR0917
        monkeypatch: pytest.MonkeyPatch, habapp_provider_modules: tuple[tuple[ModuleType, str, Any], ...],
        item_registry: ItemRegistry, event_bus: EventBus, item_times_backup: ItemTimesBackup,
        asyncio_provider: HABAppTestingAsyncioProvider, debounced_call_registry: DebouncedCallRegistry,
        interface_mqtt: MqttInterface, testing_executor_factory: HABAppTestingExecutorFactory,
        habapp_rate_limiter_registry: RateLimiterRegistry, parameter_registry: ParameterRegistry
) -> AsyncGenerator[HabAppObjProvider, Any]:

    provider: Final = HabAppObjProvider()

    for module, name, _ in habapp_provider_modules:
        monkeypatch.setattr(module, name, provider)

    provider.add_object(item_registry, ItemRegistry)
    provider.add_object(event_bus, EventBus)
    provider.add_object(item_times_backup, ItemTimesBackup)
    provider.add_object(asyncio_provider, AsyncioProvider)
    provider.add_object(debounced_call_registry, DebouncedCallRegistry)
    provider.add_object(interface_mqtt, MqttInterface)
    provider.add_object(testing_executor_factory, ExecutorFactory)
    provider.add_object(habapp_rate_limiter_registry, RateLimiterRegistry )
    provider.add_object(parameter_registry, ParameterRegistry)

    async with provider:
        yield provider


@pytest.fixture
def rule_registry() -> RuleRegistry:
    return RuleRegistry()


@pytest.fixture
def parameter_registry(habapp_config: ApplicationConfig | None, event_bus: EventBus,
                       monkeypatch: pytest.MonkeyPatch) -> ParameterRegistry:

    if habapp_config is None or habapp_config.directories.params is None:

        # Testing implementation which prevents writing to disk, so parameters work
        # even though no params folder is configured/existing.
        class TestingParameterFile(ParameterFile):
            def save(self) -> None:
                pass

        monkeypatch.setattr(parameter_registry_module, 'ParameterFile', TestingParameterFile)

        cfg: Final = ApplicationConfig()
        cfg.directories.params = PurePath('<CONFIG_OR_PATH_NOT_SET>')
        return ParameterRegistry(config=cfg, event_bus=event_bus)

    registry: Final = ParameterRegistry(config=habapp_config, event_bus=event_bus)

    # todo: implement file load
    return registry


@pytest.fixture
def user_items() -> UserItems:
    return UserItems()


@pytest.fixture
def oh_item_registry_handler(item_registry: ItemRegistry) -> OhItemRegistryHandler:
    return OhItemRegistryHandler(item_registry)


@pytest.fixture
def interface_oh(interface_oh_async: OpenHabAsyncInterface) -> OpenHabSyncInterface:
    return OpenHabSyncInterface(interface_oh_async)


@pytest.fixture
def oh_sent_events() -> SentOhEventHistory:
    return SentOhEventHistory()


@pytest.fixture
def oh_ws_loopbackqueue(event_bus: EventBus, item_registry: ItemRegistry,
                        oh_sent_events: SentOhEventHistory) -> OhWebsocketLoopbackQueue:
    return OhWebsocketLoopbackQueue(event_bus=event_bus, item_registry=item_registry, history=oh_sent_events)


@pytest.fixture
def oh_http_loopbackqueue(event_bus: EventBus, item_registry: ItemRegistry,
                          oh_sent_events: SentOhEventHistory) -> OhHttpLoopbackQueue:
    return OhHttpLoopbackQueue(event_bus=event_bus, item_registry=item_registry, history=oh_sent_events)


@pytest.fixture
def interface_oh_async(oh_ws_loopbackqueue: OhWebsocketLoopbackQueue, oh_http_loopbackqueue: OhHttpLoopbackQueue,
                       item_registry: ItemRegistry) -> OpenHabAsyncInterface:

    return OpenHabAsyncInterface(
        websocket_queue=oh_ws_loopbackqueue, http_queue=oh_http_loopbackqueue, client=Mock(), ir=item_registry
    )


@pytest.fixture
def mqtt_msg_handler(event_bus: EventBus, item_registry: ItemRegistry,
                     asyncio_provider: HABAppTestingAsyncioProvider) -> MessagesHandler:
    return MqttMessagesHandler(None, event_bus, item_registry, asyncio_provider)


@pytest.fixture
def mqtt_loopback_queue(mqtt_msg_handler: MessagesHandler) -> MqttLoopbackQueue:
    return MqttLoopbackQueue(mqtt_msg_handler)


@pytest.fixture
def interface_mqtt_async(habapp_config: ApplicationConfig | None,
                         mqtt_loopback_queue: MqttLoopbackQueue) -> MqttAsyncInterface:

    return MqttAsyncInterface(
        publish_queue=mqtt_loopback_queue, subscription_handler=Mock(),
        config=MqttConfig() if habapp_config is None else habapp_config.mqtt
    )


@pytest.fixture
def interface_mqtt(interface_mqtt_async: MqttAsyncInterface, mqtt_msg_handler: MessagesHandler) -> MqttInterface:
    i = MqttInterface(interface_mqtt_async)

    # noinspection PyFinal

    # we have to assign it here otherwise we have a cyclic dependency
    mqtt_msg_handler._interface = i

    return i


@pytest.fixture
def user_item_factory(event_bus: EventBus, item_registry: ItemRegistry,
                      oh_item_registry_handler: OhItemRegistryHandler,
                      interface_oh: OpenHabSyncInterface, interface_mqtt: MqttInterface) -> UserItemFactory:
    return UserItemFactory(
        event_bus=event_bus, item_registry=item_registry,
        oh_registry_handler=oh_item_registry_handler, if_oh=interface_oh, if_mqtt=interface_mqtt
    )


@pytest.fixture(autouse=True)
async def create_testing_items(user_items: UserItems, user_item_factory: UserItemFactory,
                               habapp_provider: HabAppObjProvider) -> Literal['create_testing_items']:

    await user_item_factory.create_items(user_items)

    return 'create_testing_items'


@pytest.fixture
async def testing_executor_factory(event_bus: EventBus) -> AsyncGenerator[HABAppTestingExecutorFactory, Any]:

    f: Final = HABAppTestingExecutorFactory(event_bus)

    yield f

    if f.errors:
        count: Final = len(f.errors)
        kinds: Final = ', '.join(type(e).__name__ for e in f.errors)
        msg: Final = (
            f'{count} unhandled exception{"" if count == 1 else "s"} occurred in rule callbacks during the test: '
            f'{kinds} (see the captured log for details)'
        )
        pytest.fail(msg)


@pytest.fixture
async def rule_hook(
        monkeypatch: pytest.MonkeyPatch, item_registry: ItemRegistry,
        event_bus: EventBus, rule_registry: RuleRegistry,
        interface_oh: OpenHabSyncInterface, interface_oh_async: OpenHabAsyncInterface,
        interface_mqtt: MqttInterface, interface_mqtt_async: MqttAsyncInterface,
        testing_executor_factory: HABAppTestingExecutorFactory
) -> AsyncGenerator[HABAppRuleHook, Any]:

    # Patch the hook so we can instantiate the rules
    hook = HABAppRuleHook(
        rule_registry.register_rule,
        rule_registry.suggest_rule_name,
        rule_registry,
        rule_file=None,
        loop=None,
        async_http_client=None,
        item_registry=item_registry,
        event_bus=event_bus,
        executor_factory=testing_executor_factory,
        oh_interface_sync=interface_oh,
        oh_interface_async=interface_oh_async,
        mqtt_interface_sync=interface_mqtt,
        mqtt_interface_async=interface_mqtt_async,
    )
    monkeypatch.setattr(rule_module, '_get_rule_hook', lambda: hook)

    yield hook


@pytest.fixture
async def rule_testing(rule_hook: HABAppRuleHook) -> None:
    return None

# ----------------------------------------------------------------------------------------------------------------------
# CodeGen
# ----------------------------------------------------------------------------------------------------------------------
# - all: { select: {include: '.*', exclude_foreign: True, exclude: '^_'}}

__all__ = (
    'asyncio_provider',
    'create_testing_items',
    'debounced_call_registry',
    'event_bus',
    'habapp_config',
    'habapp_provider',
    'habapp_provider_modules',
    'habapp_rate_limiter_registry',
    'interface_mqtt',
    'interface_mqtt_async',
    'interface_oh',
    'interface_oh_async',
    'item_registry',
    'item_times_backup',
    'mqtt_loopback_queue',
    'mqtt_msg_handler',
    'oh_http_loopbackqueue',
    'oh_item_registry_handler',
    'oh_sent_events',
    'oh_ws_loopbackqueue',
    'parameter_registry',
    'patch_time_stdlib',
    'patch_time_whenever',
    'patched_time_helper',
    'rule_hook',
    'rule_registry',
    'rule_testing',
    'set_scheduler_config',
    'testing_executor_factory',
    'testing_scheduler',
    'time_control',
    'user_item_factory',
    'user_items',
    'user_start_time',
)
