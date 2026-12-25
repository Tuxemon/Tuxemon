# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
"""
A successful capture ends the battle, so the party's monsters must be wound
down (conditions cleared, boosts dropped) before the combat session forgets
who was fighting.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from tuxemon.combat.session import CombatSession
from tuxemon.states.combat_state import CombatState


def make_state(players: list[MagicMock]) -> CombatState:
    state = object.__new__(CombatState)
    combat_session = CombatSession()
    combat_session.set_players(players)
    state.combat_session = combat_session
    state.session = MagicMock()
    state.ai_manager = MagicMock()
    state.notifier = MagicMock()
    state.text_area = MagicMock()
    return state


def test_capture_winds_down_party_before_session_reset() -> None:
    party_monster = MagicMock()
    player = MagicMock(monsters=[party_monster])
    wild_monster = MagicMock()
    wild = MagicMock(monsters=[wild_monster])
    wild_monster.get_owner.return_value = wild
    state = make_state([player, wild])

    state._on_capture_finished(wild_monster, is_captured=True)

    party_monster.end_combat.assert_called_once_with(state.session)
    assert state.combat_session.players == []


def test_failed_capture_leaves_battle_running() -> None:
    party_monster = MagicMock()
    player = MagicMock(monsters=[party_monster])
    wild_monster = MagicMock()
    wild = MagicMock(monsters=[wild_monster])
    state = make_state([player, wild])

    state._on_capture_finished(wild_monster, is_captured=False)

    party_monster.end_combat.assert_not_called()
    assert state.combat_session.players == [player, wild]
