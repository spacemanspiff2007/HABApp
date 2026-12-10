import pytest
from whenever import TimeDelta

from HABApp.openhab.items import NumberItem, StringItem
from HABApp.testing import UserItems, UserTimeControl

# this import works because in the rule file we create the rule with the helper function
from tests_user.rules.rule_a import RuleA


@pytest.fixture
def user_items() -> UserItems:
    """Create all items which are required for the tests"""
    items = UserItems()
    items.add('Number', 'nr_test_item')
    items.add('String', 'str_test_item')
    return items


@pytest.fixture
def rule_a(rule_testing) -> RuleA:
    """Create the rule. We do it in a fixture so we can easily reuse it for our tests"""
    return RuleA('test_item')


async def test_nr_item_part(rule_a: RuleA, time_control: UserTimeControl) -> None:
    nr = NumberItem.get_item('nr_test_item')
    nr.oh_post_update(0)

    await time_control.advance(60)

    assert nr.value == 1

    await time_control.advance(TimeDelta(minutes=2))

    assert nr.value == 3
    # This would check for the expected result, but because there is the bug it's 3
    # assert nr.value == 10


async def test_str_item_part(rule_a: RuleA, time_control: UserTimeControl) -> None:
    str_item = StringItem.get_item('str_test_item')
    str_item.oh_post_update('Initial')

    assert str_item.value == 'Initial'

    str_item.oh_send_command('Change')
    assert str_item.value == 'Change'

    # Sleep which allows processing of all events, here the sent command
    await time_control.sleep()

    assert str_item.value == 'Updated Change'
