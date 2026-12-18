from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Final, Literal, Self, override

from pydantic import ConfigDict, Field, Json

from HABApp.openhab.definitions.websockets.base import SERIALIZE_TO_JSON_STR, BaseEvent, BaseModel, BaseOutEvent
from HABApp.openhab.definitions.websockets.item_value_types import (
    OPENHAB_VALUE_TYPE_ADAPTER,
    OpenHabEventValueLastChangeType,
    OpenHabEventValueLastUpdateType,
    OpenHabTimeSeriesEntryType,
    OpenHabValueType,
)
from HABApp.openhab.events.item_events import GroupStateChangedEvent as TargetGroupStateChangedEvent
from HABApp.openhab.events.item_events import GroupStateUpdatedEvent as TargetGroupStateUpdatedEvent
from HABApp.openhab.events.item_events import ItemAddedEvent as TargetItemAddedEvent
from HABApp.openhab.events.item_events import ItemCommandEvent as TargetItemCommandEvent
from HABApp.openhab.events.item_events import ItemRemovedEvent as TargetItemRemovedEvent
from HABApp.openhab.events.item_events import ItemStateChangedEvent as TargetItemStateChangedEvent
from HABApp.openhab.events.item_events import ItemStateEvent as TargetItemStateEvent
from HABApp.openhab.events.item_events import ItemStatePredictedEvent as TargetItemStatePredictedEvent
from HABApp.openhab.events.item_events import ItemStateUpdatedEvent as TargetItemStateUpdatedEvent
from HABApp.openhab.events.item_events import ItemUpdatedEvent as TargetItemUpdatedEvent


class ItemStateEvent(BaseEvent):
    type: Literal['ItemStateEvent']
    payload: Json[OpenHabValueType]

    @override
    def to_event(self) -> TargetItemStateEvent:
        payload = self.payload
        return TargetItemStateEvent(
            name=self.topic[14:-6], value=payload.get_value()
        )


class ItemStateUpdatedEvent(BaseEvent):
    type: Literal['ItemStateUpdatedEvent']
    payload: Json[OpenHabEventValueLastUpdateType]

    @override
    def to_event(self) -> TargetItemStateUpdatedEvent:
        payload = self.payload
        return TargetItemStateUpdatedEvent(
            name=self.topic[14:-13], value=payload.get_value(),
            last_state_update=None,  # payload.last_update.to_instant() if payload.last_update else None,
            source=self.source
        )


class ItemStateChangedEvent(BaseEvent):
    type: Literal['ItemStateChangedEvent']
    payload: Json[OpenHabEventValueLastChangeType]

    @override
    def to_event(self) -> TargetItemStateChangedEvent:
        new: Final = self.payload
        extra: Final = new.model_extra
        old: Final = OPENHAB_VALUE_TYPE_ADAPTER.validate_python({'type': extra['oldType'], 'value': extra['oldValue']})
        return TargetItemStateChangedEvent(
            name=self.topic[14:-13],
            value=new.get_value(),
            old_value=old.get_value(),
            last_state_change=None,  # new.last_change.to_instant() if new.last_change else None,
            last_state_update=None,  # new.last_update.to_instant() if new.last_update else None,
            source=self.source
        )


class ItemCommandEvent(BaseEvent):
    type: Literal['ItemCommandEvent']
    payload: Json[OpenHabValueType]

    @override
    def to_event(self) -> TargetItemCommandEvent:
        payload = self.payload
        return TargetItemCommandEvent(
            name=self.topic[14:-8], value=payload.get_value(), source=self.source
        )


class PredictedPayloadModel(BaseModel):
    type: str = Field(alias='predictedType')
    value: str = Field(alias='predictedValue')
    is_confirmation: bool = Field(alias='isConfirmation')


class ItemStatePredictedEvent(BaseEvent):
    type: Literal['ItemStatePredictedEvent']
    payload: Json[PredictedPayloadModel]

    @override
    def to_event(self) -> TargetItemStatePredictedEvent:
        payload = self.payload
        value = OPENHAB_VALUE_TYPE_ADAPTER.validate_python({'type': payload.type, 'value': payload.value})
        return TargetItemStatePredictedEvent(
            name=self.topic[14:-15], value=value.get_value(), is_confirmation=payload.is_confirmation
        )


class GroupStateUpdatedEvent(BaseEvent):
    type: Literal['GroupStateUpdatedEvent']
    payload: Json[OpenHabValueType]

    @override
    def to_event(self) -> TargetGroupStateUpdatedEvent:
        parts = self.topic.split('/')
        payload = self.payload
        return TargetGroupStateUpdatedEvent(
            name=parts[2], item=parts[3], value=payload.get_value()
        )


class GroupStateChangedEvent(BaseEvent):
    type: Literal['GroupItemStateChangedEvent']
    payload: Json[OpenHabValueType]

    @override
    def to_event(self) -> TargetGroupStateChangedEvent:
        parts: Final = self.topic.split('/')
        new: Final = self.payload
        extra: Final = new.model_extra
        old: Final = OPENHAB_VALUE_TYPE_ADAPTER.validate_python(
            {'type': extra['oldType'], 'value': extra['oldValue']}
        )
        return TargetGroupStateChangedEvent(
            name=parts[2], item=parts[3],
            value=new.get_value(),
            old_value=old.get_value()
        )


# https://github.com/openhab/openhab-core/blob/main/bundles/org.openhab.core/src/main/java/org/openhab/core/items/dto/ItemDTO.java
class ItemDtoModel(BaseModel):
    type: str
    name: str
    label: str | None = None
    category: str | None = None
    tags: frozenset[str]
    groups: frozenset[str] = Field(alias='groupNames')


# https://github.com/openhab/openhab-core/blob/main/bundles/org.openhab.core/src/main/java/org/openhab/core/items/dto/GroupFunctionDTO.java
class GroupFunctionDTOModel(BaseModel):
    name: str
    params: tuple[str, ...] | None = None


# https://github.com/openhab/openhab-core/blob/main/bundles/org.openhab.core/src/main/java/org/openhab/core/items/dto/GroupItemDTO.java
class GroupItemDtoModel(ItemDtoModel):
    group_type: str | None = Field(default=None, alias='groupType')
    group_function: GroupFunctionDTOModel | None = Field(default=None, alias='function')


# https://github.com/openhab/openhab-core/blob/main/bundles/org.openhab.core/src/main/java/org/openhab/core/items/events/ItemAddedEvent.java
class ItemAddedEvent(BaseEvent):
    type: Literal['ItemAddedEvent']
    payload: Json[GroupItemDtoModel]

    @override
    def to_event(self) -> TargetItemAddedEvent:
        payload = self.payload
        return TargetItemAddedEvent(
            type=payload.type, name=payload.name, label=payload.label, tags=payload.tags, group_names=payload.groups
        )


class ItemUpdatedEvent(BaseEvent):
    type: Literal['ItemUpdatedEvent']
    payload: Json[tuple[GroupItemDtoModel, GroupItemDtoModel]]

    @override
    def to_event(self) -> TargetItemUpdatedEvent:
        new, old = self.payload
        return TargetItemUpdatedEvent(
            type=new.type, name=new.name, label=new.label, tags=new.tags, group_names=new.groups
        )


class ItemRemovedEvent(BaseEvent):
    type: Literal['ItemRemovedEvent']
    payload: Json[GroupItemDtoModel]

    @override
    def to_event(self) -> TargetItemRemovedEvent:
        payload = self.payload
        return TargetItemRemovedEvent(
            type=payload.type, name=payload.name, label=payload.label, tags=payload.tags, groups=payload.groups
        )


# ----------------------------------------------------------------------------------------------------------------------
# Outgoing events
# ----------------------------------------------------------------------------------------------------------------------
class ItemStateSendEvent(BaseOutEvent):
    type: Literal['ItemStateEvent'] = 'ItemStateEvent'
    topic: str
    payload: Annotated[OpenHabValueType, SERIALIZE_TO_JSON_STR]

    @classmethod
    def create(cls, name: str, payload: OpenHabValueType, *, source: str | None = None) -> Self:
        src = 'HABApp' if source is None else f'HABApp.{source:s}'
        return cls(
            type='ItemStateEvent', topic=f'openhab/items/{name:s}/state', payload=payload, source=src
        )


class ItemCommandSendEvent(BaseOutEvent):
    type: Literal['ItemCommandEvent'] = 'ItemCommandEvent'
    topic: str
    payload: Annotated[OpenHabValueType, SERIALIZE_TO_JSON_STR]

    @classmethod
    def create(cls, name: str, payload: OpenHabValueType, *, source: str | None = None) -> Self:
        src = 'HABApp' if source is None else f'HABApp.{source:s}'
        return cls(
            type='ItemCommandEvent', topic=f'openhab/items/{name:s}/command', payload=payload, source=src
        )


type TimeSeriesPolicyStr = Literal['ADD', 'REPLACE']


class ItemTimeSeriesPayloadModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    time_series: tuple[OpenHabTimeSeriesEntryType, ...] = Field(alias='timeSeries')
    policy: TimeSeriesPolicyStr = 'ADD'


class ItemTimeSeriesSendEvent(BaseOutEvent):
    type: Literal['ItemTimeSeriesEvent'] = 'ItemTimeSeriesEvent'
    topic: str
    payload: Annotated[ItemTimeSeriesPayloadModel, SERIALIZE_TO_JSON_STR]

    @classmethod
    def create(cls, name: str, time_series: Sequence[OpenHabTimeSeriesEntryType], *,
               policy: TimeSeriesPolicyStr = 'ADD', source: str | None = None) -> Self:
        src = 'HABApp' if source is None else f'HABApp.{source:s}'
        payload = ItemTimeSeriesPayloadModel(time_series=tuple(time_series), policy=policy)
        return cls(
            type='ItemTimeSeriesEvent', topic=f'openhab/items/{name:s}/timeseries', payload=payload, source=src
        )
