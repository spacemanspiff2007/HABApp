from typing import TYPE_CHECKING, Final

from HABAppTests import EventWaiter, ItemWaiter, OpenhabTmpItem, TestBaseRule
from HABAppTests.errors import TestCaseFailed

from HABApp.openhab.events import ItemStateUpdatedEventFilter
from HABApp.openhab.items import GroupItem, NumberItem, OpenhabItem, SwitchItem


if TYPE_CHECKING:
    from HABAppTests.openhab_tmp_item import ItemApiKwargs


class GroupTestBase(TestBaseRule):
    def __init__(self, item_type: str, group_items: int = 2, *,
                 group_function: str | None, group_function_params: list[str] | None = None) -> None:
        super().__init__()

        assert group_items > 0

        self._item_type: Final = item_type
        self._group_function: Final = group_function
        self._group_function_params: Final = group_function_params

        self.group_item: Final = OpenhabTmpItem('Group')
        self.items: Final = tuple(OpenhabTmpItem(item_type) for _ in range(group_items))

    def set_up(self) -> None:
        for item in self.items:
            item.create_item(groups=[self.group_item.name])

        kwargs: ItemApiKwargs = {'group_type': self._item_type}
        if self._group_function:
            kwargs['group_function'] = self._group_function
        if self._group_function_params:
            kwargs['group_function_params'] = self._group_function_params

        self.group_item.create_item(**kwargs)

    def tear_down(self) -> None:
        for item in self.items:
            item.remove()
        self.group_item.remove()

    def get_group_item(self) -> GroupItem:
        return GroupItem.get_item(self.group_item.name)

    def get_group_items[T: OpenhabItem](self, cls: type[T]) -> tuple[T, ...]:
        return tuple(cls.get_item(item.name) for item in self.items)


class TestOpenhabGroupFunctionOr(GroupTestBase):

    def __init__(self) -> None:
        super().__init__('Switch', 2, group_function='OR', group_function_params=['ON', 'OFF'])

        self.add_test('Group function', self.test_group_update)
        self.add_test('Group member change', self.add_item_to_grp)

    def test_group_update(self) -> None:
        item1, item2 = self.get_group_items(SwitchItem)
        group = self.get_group_item()

        with ItemWaiter(group) as waiter:
            waiter.wait_for_state(None)

            item1.oh_post_update('ON')
            waiter.wait_for_state('ON')

            item1.oh_post_update('OFF')
            waiter.wait_for_state('OFF')

            item2.oh_post_update('ON')
            waiter.wait_for_state('ON')

    def add_item_to_grp(self) -> None:
        new_item = OpenhabTmpItem('Switch')
        try:
            with EventWaiter(self.group_item.name, ItemStateUpdatedEventFilter()) as w:
                new_item.create_item(groups=[self.group_item.name])
                event = w.wait_for_event()
                while event.name != self.group_item.name:
                    w.wait_for_event()
        except TestCaseFailed:
            return None
        finally:
            new_item.remove()

        msg = f'Event for group {self.group_item.name} received but expected none!'
        raise TestCaseFailed(msg)


TestOpenhabGroupFunctionOr()


class TestOpenhabGroupFunctionSum(GroupTestBase):

    def __init__(self) -> None:
        super().__init__('Number', 2, group_function='SUM')

        self.add_test('Group function sum', self.test_sum)

    def test_sum(self) -> None:
        item1, item2 = self.get_group_items(NumberItem)
        group = self.get_group_item()

        with ItemWaiter(group) as waiter:
            waiter.wait_for_state(None)

        item1.oh_post_update(1)
        item2.oh_post_update(2)

        with ItemWaiter(group) as waiter:
            waiter.wait_for_state(3)

        item2.oh_post_update(3)

        with ItemWaiter(group) as waiter:
            waiter.wait_for_state(4)


TestOpenhabGroupFunctionSum()
