from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Final

from HABAppTests import ItemWaiter, TestBaseRule
from whenever import Instant

from HABApp.openhab.items import NumberItem


if TYPE_CHECKING:
    from HABApp.openhab.definitions.helpers import OpenhabPersistenceData


class TestPersistenceBase(TestBaseRule):
    def __init__(self, service_name: str, item_name: str) -> None:
        super().__init__()

        self.config.skip_on_failure = True
        self.item_name: Final = item_name
        self.service_name: Final = service_name

        self.add_test(f'Persistence {service_name} available', self.test_service_available)

    def set_up(self) -> None:
        i = NumberItem.get_item(self.item_name)
        if i.value is None:
            i.oh_post_update(0)
            ItemWaiter(self.item_name).wait_for_state(0)
        i.oh_post_update(int(i.value) + 1 if i.value < 10 else 0)

    def test_service_available(self) -> None:
        for cfg in self.oh.get_persistence_services():
            if cfg.id == self.service_name:
                break
        else:
            msg = f'Persistence service "{self.service_name}" not found!'
            raise ValueError(msg)

    def set_persistence_data(self, time: datetime, state: Any) -> None:
        return self.openhab.set_persistence_data(self.item_name, self.service_name, time, state)

    def get_persistence_data(self, start_time: datetime | None, end_time: datetime | None) -> OpenhabPersistenceData:
        return self.openhab.get_persistence_data(self.item_name, self.service_name, start_time, end_time)


class TestRRD4j(TestPersistenceBase):

    def __init__(self) -> None:
        super().__init__('rrd4j', 'RRD4jItem')
        self.add_test('RRD4J get', self.test_get)

    def test_get(self) -> None:
        now = datetime.now()
        d = self.get_persistence_data(now - timedelta(seconds=60), now)
        assert d.get_data()


TestRRD4j()


class TestMapDB(TestPersistenceBase):

    def __init__(self) -> None:
        super().__init__('mapdb', 'MapDbItem')
        self.add_test('MapDB get', self.test_get)

    def test_get(self) -> None:
        now = datetime.now()
        d = self.get_persistence_data(now - timedelta(seconds=60), now)
        assert d.get_data()


TestMapDB()


class TestInMemory(TestPersistenceBase):

    def __init__(self) -> None:
        super().__init__('inmemory', 'InMemoryItem')
        self.add_test('InMemory', self.test_in_memory)
        self.add_test('TimeSeries', self.test_time_series)
        self.add_test('TimeSeriesBug', self.test_time_series_bug)

    def test_in_memory(self) -> None:
        now = datetime.now().replace(microsecond=0) + timedelta(seconds=1)
        t1 = now + timedelta(milliseconds=100)
        t2 = now + timedelta(milliseconds=200)
        t3 = now + timedelta(milliseconds=300)

        self.set_persistence_data(t1, 5)
        self.set_persistence_data(t2, 6)
        self.set_persistence_data(t3, 7)

        value = self.get_persistence_data(now - timedelta(milliseconds=1), t3 + timedelta(milliseconds=1))
        objs = value.get_data()

        target = {t1.timestamp(): 5, t2.timestamp(): 6, t3.timestamp(): 7}
        assert objs == target

        with ItemWaiter(self.item_name, timeout=2) as waiter:
            waiter.wait_for_state(7)

    def test_time_series(self) -> None:
        now = Instant.now()

        item = NumberItem.get_item(self.item_name)
        item.oh_post_update(0)

        with ItemWaiter(item) as waiter:
            waiter.wait_for_state(0)

            target_values = {
                now.add(milliseconds=i * 500).round('millisecond'): i for i in range(1, 5)
            }
            item.oh_post_time_series(tuple(target_values.items()), policy='REPLACE')

            persistence_values = self.get_persistence_data(now.to_stdlib(), now.add(seconds=5).to_stdlib())

            now = Instant.now()
            received_values = {}
            for ts, value in persistence_values.data.items():
                instant = Instant.from_timestamp(ts).round('millisecond')
                if instant > now:
                    received_values[instant] = value

            assert received_values == target_values

            for i in range(1, 5):
                waiter.wait_for_state(i)

    def test_time_series_bug(self) -> None:
        time.sleep(0.1)

        log = logging.getLogger('Com')

        log.info('-' * 80)
        log.info('Send plain TimeSeries')
        log.info('-' * 80)

        item = NumberItem.get_item(self.item_name)
        item.oh_post_update(0)

        with ItemWaiter(item) as waiter:
            waiter.wait_for_state(0)

            now = Instant.now()
            target_values = {
                now.add(milliseconds=i * 500).round('millisecond'): i for i in range(1, 5)
            }
            item.oh_post_time_series(tuple(target_values.items()), policy='REPLACE')

            persistence_values = self.get_persistence_data(now.to_stdlib(), now.add(seconds=5).to_stdlib())

            received_values = {}
            for ts, value in persistence_values.data.items():
                instant = Instant.from_timestamp(ts).round('millisecond')
                received_values[instant] = value
            log.info(f'Received values: {received_values}')

            time.sleep(5)

        log.info('-' * 80)
        log.info('Send TimeSeries after persistence call')
        log.info('-' * 80)

        item = NumberItem.get_item(self.item_name)
        item.oh_post_update(0)

        with ItemWaiter(item) as waiter:
            waiter.wait_for_state(0)

            self.set_persistence_data(Instant.now().add(milliseconds=200).to_stdlib(), 10)

            now = Instant.now()
            target_values = {
                now.add(milliseconds=i * 500).round('millisecond'): i for i in range(1, 5)
            }
            item.oh_post_time_series(tuple(target_values.items()), policy='REPLACE')

            persistence_values = self.get_persistence_data(now.to_stdlib(), now.add(seconds=5).to_stdlib())

            received_values = {}
            for ts, value in persistence_values.data.items():
                instant = Instant.from_timestamp(ts).round('millisecond')
                received_values[instant] = value
            log.info(f'Received values: {received_values}')

            time.sleep(5)

        log.info('-' * 80)


TestInMemory()
