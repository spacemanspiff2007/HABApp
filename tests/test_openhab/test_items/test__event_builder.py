import pytest
from whenever import Instant

from HABApp.openhab.definitions.websockets.item_events import ItemTimeSeriesSendEvent
from HABApp.openhab.definitions.websockets.item_value_types import DecimalTypeModel, UnDefTypeModel
from HABApp.openhab.items._event_builder import OutgoingStateEvent


def test_converter() -> None:
    a = OutgoingStateEvent('Asdf', UnDefTypeModel)
    b = a | DecimalTypeModel

    assert a.create_event('name', None).payload == UnDefTypeModel(type='UnDef', value='NULL')
    assert b.create_event('name', None).payload == UnDefTypeModel(type='UnDef', value='NULL')

    with pytest.raises(ValueError):
        a.create_event('name', 1)
    assert b.create_event('name', 1).payload == DecimalTypeModel(type='Decimal', value='1')

    assert str(b) == 'OutgoingStateEventAsdf(UnDefTypeModel, DecimalTypeModel)'


def test_time_series_converter() -> None:
    b = OutgoingStateEvent('Asdf', UnDefTypeModel, DecimalTypeModel)
    ts1 = Instant.from_timestamp(1_800_000_000)
    ts2 = Instant.from_timestamp(1_800_003_600)

    event = b.create_time_series_event('name', {ts1: None, ts2: 1}, policy='REPLACE')
    assert isinstance(event, ItemTimeSeriesSendEvent)
    assert event.topic == 'openhab/items/name/timeseries'
    assert event.payload.policy == 'REPLACE'

    entry_1, entry_2 = event.payload.time_series
    assert entry_1.timestamp == ts1
    assert entry_1.type == 'UnDef'
    assert entry_1.value == 'NULL'

    assert entry_2.timestamp == ts2
    assert entry_2.type == 'Decimal'
    assert entry_2.value == '1'

    with pytest.raises(ValueError):
        b.create_time_series_event('name', {ts1: 'invalid value'})
