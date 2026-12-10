**************************************
Testing rules
**************************************

.. WARNING::
   | Testing is not a stable feature and breaking changes are to be expected
     Use only if you are willing to adapt your tests to new versions of HABApp!

HABApp ships with fixtures for `pytest <https://docs.pytest.org/>`_ that allow to test rules
without a running openHAB, MQTT broker or HABApp instance.
Everything is replaced by an in-memory implementation however
it's still possible to test against a running openHAB instance or MQTT broker.

- Items are created from a declaration and behave like normal HABApp items.
- Commands and updates which are sent to openHAB or published to MQTT are looped back
  and immediately processed as if they came from the respective system.
- Time is simulated and only moves forward when the test tells it to, so schedulers and
  ``watch_update``/``watch_change`` run instantly and deterministically.

The fixtures are asynchronous, so ``pytest-asyncio`` is required.
The examples assume ``asyncio_mode = auto`` in the pytest configuration.


Setup
======================================
Expose the HABApp fixtures to pytest by importing them in the ``conftest.py`` of your test folder:

.. literalinclude:: ../tests_user/conftest.py
   :language: python
   :caption: conftest.py

Optionally the environment variable ``HABAPP_TESTING__HABAPP_CONFIG`` can contain the path to a HABApp
``config.yml``. It will be used for the location, the holidays and the MQTT/openHAB settings.
Without it defaults are used.


Example
======================================
The following rule is tested in the examples below:

.. literalinclude:: ../tests_user/rules/rule_a.py
   :language: python
   :caption: rule_a.py

.. literalinclude:: ../tests_user/tests/test_rule_a.py
   :language: python
   :lines: 2-
   :caption: test_rule_a.py

The rule is created inside a fixture that requests ``rule_testing``,
the items it uses are declared in the ``user_items`` fixture and the passing of time is controlled through
``time_control``.


Fixtures
======================================

.. list-table::
   :widths: 25 75
   :header-rows: 1

   * - Fixture
     - Description
   * - ``user_items``
     - Override this fixture and return a :class:`~HABApp.testing.UserItems` object to create the items
       which the rules need. The items are created before the test starts.
   * - ``rule_testing``
     - Has to be requested by every test or fixture that instantiates a :class:`~HABApp.Rule`.
       It makes it possible to create rules in a test.
   * - ``time_control``
     - Returns a :class:`~HABApp.testing.UserTimeControl` to move the simulated time forward.
   * - ``user_start_time``
     - Override this fixture to set the time the test starts at.
       It has to return a :class:`~HABApp.testing.UserStartTimeOptions`.
       Default is the current time rounded down to the full hour and the time does not move on its own.
   * - ``oh_sent_events``
     - Returns a :class:`~HABApp.testing.SentOhEventHistory` which records all commands and updates
       which were sent to openHAB items.
   * - ``rule_registry``
     - Holds all rules that were created in the test.
       ``rule_registry.get_rule('Testing.<ClassName>')`` returns the rule with that name,
       ``rule_registry.get_rule(None)`` returns a list with all rules.
       A ``KeyError`` is raised if there is no rule or multiple rules with the given name.


Items
======================================
Items are declared with :class:`~HABApp.testing.UserItems`.
The ``add`` method takes the item type, the name and optionally the initial value (and ``last_value``) and returns
the object so calls can be chained. The type is either the item class or the name as a string
(e.g. ``'Number'`` or ``'NumberItem'``).

Supported types are ``Item``, ``MqttItem``, ``MqttPairItem`` (additional parameter ``write_topic``),
``Thing`` (name only) and all openHAB items (additional parameters ``label``, ``tags``, ``groups`` and ``metadata``).

.. code-block:: python

    @pytest.fixture
    def user_items() -> UserItems:
        return (
            UserItems()
            .add('Number', 'nr_item', 5)
            .add('Switch', 'sw_item', 'OFF')
            .add(Item, 'my_item')
        )

.. NOTE::
   Items can only be added in the ``user_items`` fixture. Adding items after the items have been created
   raises a ``RuntimeError``.
   Items which don't have to exist beforehand can still be created by the rule itself, e.g. with
   ``get_create_item``.

Commands and updates which are sent to openHAB items through ``oh_send_command`` or ``oh_post_update``
as well as values published with an ``MqttItem`` are looped back:
The item value is set and the corresponding events are posted to the event bus.


Time
======================================
:class:`~HABApp.testing.UserTimeControl` controls the simulated time.
It is only possible to go forward in time, a ``ValueError`` is raised otherwise.
Everything that is due while advancing (scheduler jobs, ``watch_update``, ``watch_change``, ...)
runs at the correct point in time.

.. list-table::
   :widths: 30 70
   :header-rows: 1

   * - Function
     - Description
   * - ``await time_control.advance(diff)``
     - Advance the time by ``diff``. Accepts seconds (``int`` or ``float``), a ``whenever.TimeDelta``
       or a ``datetime.timedelta``.
   * - ``await time_control.advance_to(target)``
     - Advance the time to the ``whenever.Instant`` ``target``.
   * - ``await time_control.sleep()``
     - Don't change the time but give pending tasks the chance to run.
       This is required for ``async`` callbacks (see ``test_str_item_part`` above).

The start time can be changed by overriding ``user_start_time``.
``start`` can be an ``Instant``, a ``ZonedDateTime`` or an ``OffsetDateTime`` from ``whenever``.
Set ``keep_ticking=True`` if the time should continue to move in real time after the start
(default is ``False``) however it does not trigger the scheduler / watches.

.. code-block:: python

    from whenever import Instant
    from HABApp.testing import UserStartTimeOptions

    @pytest.fixture
    def user_start_time() -> UserStartTimeOptions:
        return UserStartTimeOptions(start=Instant.from_utc(2024, 4, 30, 10, 32))


Sent openHAB events
======================================
:class:`~HABApp.testing.SentOhEventHistory` records every command and update which was sent to an openHAB item.
Each entry is a :class:`~HABApp.testing.SentItemCommandEvent` or a :class:`~HABApp.testing.SentItemUpdateEvent`
(both derive from :class:`~HABApp.testing.SentOpenHABEvent`) with the attributes ``name``, ``value``,
``source`` and ``instant``. For commands ``value`` is the resulting item value.

.. list-table::
   :widths: 30 70
   :header-rows: 1

   * - Member
     - Description
   * - ``commands(item=None)``
     - List of all sent commands, optionally filtered by item (name or item object).
   * - ``updates(item=None)``
     - List of all posted updates, optionally filtered by item (name or item object).
   * - ``last_command(item)``
     - The last command that was sent to the item. Raises an ``AssertionError`` if there was none.
   * - ``last_update(item)``
     - The last update that was posted for the item. Raises an ``AssertionError`` if there was none.
   * - ``clear()``
     - Remove all recorded events.
   * - ``len(history)``, ``iter(history)``
     - Number of recorded events and iteration over them in the order they were sent.

.. code-block:: python

    async def test_sent_events(rule_a: RuleA, time_control: UserTimeControl, oh_sent_events: SentOhEventHistory) -> None:
        StringItem.get_item('str_test_item').oh_send_command('Change')
        await time_control.sleep()

        assert oh_sent_events.last_command('str_test_item').value == 'Change'
        assert oh_sent_events.last_update('str_test_item').value == 'Updated Change'


Errors in rules
======================================
Exceptions that are raised in rule callbacks (e.g. event listeners or scheduled functions) are logged.
If there are any left at the end of the test, the test fails.


API
======================================

.. autoclass:: HABApp.testing.UserItems
   :members: add

.. autoclass:: HABApp.testing.UserTimeControl
   :members: advance, advance_to, sleep

.. autoclass:: HABApp.testing.UserStartTimeOptions

.. autoclass:: HABApp.testing.SentOhEventHistory
   :members: commands, updates, last_command, last_update, clear

.. autoclass:: HABApp.testing.SentOpenHABEvent

.. autoclass:: HABApp.testing.SentItemCommandEvent

.. autoclass:: HABApp.testing.SentItemUpdateEvent
