# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
"""
A trainer spotting the player and a wild encounter rolling on the same
step must not produce two stacked CombatStates.
"""

from unittest.mock import MagicMock, Mock, patch

from tuxemon.combat.utils import (
    battle_in_progress,
    trainer_battle_pending,
    wild_encounter_blocked,
)
from tuxemon.db import ParameterizableRule
from tuxemon.event.actions.random_battle import RandomBattleAction
from tuxemon.event.actions.start_battle import StartBattleAction
from tuxemon.event.running import RunningEvent


def make_session(states=(), queued=False, running=()):
    session = MagicMock()
    client = session.client
    client.active_state_names = list(states)
    client.has_queued_state.side_effect = lambda name: (
        queued and name == "CombatState"
    )
    client.event_engine.running_events = {
        i: ev for i, ev in enumerate(running)
    }
    return session


def make_running_event(action_types, action_index=0):
    map_event = Mock(id=1, priority=0, delay=None, timeout=None)
    actions = [ParameterizableRule(type=t) for t in action_types]
    event = RunningEvent(map_event, actions)
    event.running()
    event.action_index = action_index
    return event


TRAINER_SCRIPT = [
    "lock_controls",
    "pathfind_to_char",
    "char_talk",
    "unlock_controls",
    "start_battle",
    "char_talk",
]


def test_battle_in_progress_active():
    assert battle_in_progress(make_session(states=["CombatState"]))


def test_battle_in_progress_queued():
    assert battle_in_progress(make_session(queued=True))


def test_battle_in_progress_none():
    assert not battle_in_progress(make_session(states=["WorldState"]))


def test_trainer_battle_pending_before_battle_action():
    event = make_running_event(TRAINER_SCRIPT, action_index=0)
    assert trainer_battle_pending(make_session(running=[event]))


def test_trainer_battle_not_pending_after_battle_action():
    event = make_running_event(TRAINER_SCRIPT, action_index=5)
    assert not trainer_battle_pending(make_session(running=[event]))


def test_trainer_battle_ignores_unrelated_events():
    event = make_running_event(["random_encounter", "play_map_animation"])
    assert not trainer_battle_pending(make_session(running=[event]))


def test_trainer_battle_pending_before_random_battle():
    event = make_running_event(["char_talk", "random_battle"])
    assert trainer_battle_pending(make_session(running=[event]))


def test_wild_encounter_blocked_by_trainer():
    event = make_running_event(TRAINER_SCRIPT)
    assert wild_encounter_blocked(make_session(running=[event]))


def test_wild_encounter_not_blocked():
    assert not wild_encounter_blocked(make_session(states=["WorldState"]))


def test_start_battle_waits_for_running_battle():
    session = make_session(states=["WorldState", "CombatState"])
    action = StartBattleAction("player", "npc_trainer")

    with patch.object(StartBattleAction, "_begin") as begin:
        action.start(session)
        begin.assert_not_called()

        action.update(session, 0.1)
        begin.assert_not_called()
        assert not action.done

        # The other battle ends.
        session.client.active_state_names = ["WorldState"]
        action.update(session, 0.1)
        begin.assert_called_once_with(session)


def test_start_battle_starts_immediately_when_free():
    session = make_session(states=["WorldState"])
    action = StartBattleAction("player", "npc_trainer")

    with patch.object(StartBattleAction, "_begin") as begin:
        action.start(session)
        begin.assert_called_once_with(session)


def test_random_battle_waits_for_running_battle():
    session = make_session(states=["WorldState", "CombatState"])
    action = RandomBattleAction(1, 5, 10)

    with patch.object(RandomBattleAction, "_begin") as begin:
        action.start(session)
        begin.assert_not_called()

        action.update(session, 0.1)
        begin.assert_not_called()
        assert not action.done

        # The other battle ends.
        session.client.active_state_names = ["WorldState"]
        action.update(session, 0.1)
        begin.assert_called_once_with(session)


def test_random_battle_starts_immediately_when_free():
    session = make_session(states=["WorldState"])
    action = RandomBattleAction(1, 5, 10)

    with patch.object(RandomBattleAction, "_begin") as begin:
        action.start(session)
        begin.assert_called_once_with(session)


def test_random_battle_cleanup_while_waiting():
    session = make_session(states=["CombatState"])
    action = RandomBattleAction(1, 5, 10)

    action.start(session)
    action.cleanup(session)
    session.client.npc_manager.remove_npc.assert_not_called()
