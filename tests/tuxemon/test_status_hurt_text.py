# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
from unittest.mock import MagicMock, patch

import pytest

from tuxemon.combat.session import CombatSession
from tuxemon.core.core_effect import StatusEffectResult
from tuxemon.core.effects.elemental_shield import ElementalShieldBackEffect
from tuxemon.core.effects.harpooned import HarpoonedEffect
from tuxemon.core.effects.prickly import PricklyBackEffect
from tuxemon.core.effects.spiky import SpikyEffect
from tuxemon.db import EffectPhase
from tuxemon.monster.monster import Monster
from tuxemon.technique.technique import Technique


@pytest.fixture(autouse=True)
def plain_text():
    """Make T.format return the key and its parameters, for easy checks."""
    fake = MagicMock()
    fake.format.side_effect = lambda key, params: (key, params)
    targets = [
        "tuxemon.core.effects.prickly.T",
        "tuxemon.core.effects.elemental_shield.T",
        "tuxemon.core.effects.spiky.T",
        "tuxemon.core.effects.harpooned.T",
    ]
    patches = [patch(t, fake) for t in targets]
    for p in patches:
        p.start()
    yield
    for p in patches:
        p.stop()


def make_monster(name, hp=80, current_hp=80):
    mon = MagicMock(spec=Monster)
    mon.name = name
    mon.hp = hp
    mon.current_hp = current_hp
    mon.is_fainted = False
    mon.instance_id = name
    return mon


def make_status(host, phase):
    status = MagicMock()
    status.name = "status"
    status.host = host
    status.has_phase.side_effect = lambda p: p == phase
    return status


def make_session(attacker, host, tech_range):
    tech = MagicMock(spec=Technique)
    tech.hit = True
    tech.range = tech_range
    action = MagicMock()
    action.method = tech
    action.user = attacker
    action.target = host
    session = MagicMock()
    combat = session.client.combat_session
    combat.action_queue.get_last_action.return_value = action
    return session


@pytest.mark.parametrize(
    "effect, tech_range, key",
    [
        pytest.param(
            PricklyBackEffect(8, "touch:melee"),
            "melee",
            "combat_state_prickly_hurt",
            id="prickly",
        ),
        pytest.param(
            ElementalShieldBackEffect(16, "special"),
            "special",
            "combat_state_elemental_shield_hurt",
            id="elemental_shield",
        ),
    ],
)
def test_reflect_damage_is_announced(effect, tech_range, key):
    host = make_monster("Host")
    attacker = make_monster("Attacker")
    session = make_session(attacker, host, tech_range)
    status = make_status(host, EffectPhase.PERFORM_STATUS)

    result = effect.apply_status(session, status)

    assert result.success
    assert attacker.current_hp < 80
    assert result.extras == [(key, {"user": "Attacker", "target": "Host"})]


@pytest.mark.parametrize(
    "effect, tech_range",
    [
        pytest.param(
            PricklyBackEffect(8, "touch:melee"), "special", id="prickly"
        ),
        pytest.param(
            ElementalShieldBackEffect(16, "special"),
            "melee",
            id="elemental_shield",
        ),
    ],
)
def test_reflect_without_trigger_says_nothing(effect, tech_range):
    host = make_monster("Host")
    attacker = make_monster("Attacker")
    session = make_session(attacker, host, tech_range)
    status = make_status(host, EffectPhase.PERFORM_STATUS)

    result = effect.apply_status(session, status)

    assert not result.success
    assert result.extras == []
    assert attacker.current_hp == 80


SWAP_EFFECTS = [
    pytest.param(SpikyEffect, "combat_state_spiky_hurt", id="spiky"),
    pytest.param(
        HarpoonedEffect, "combat_state_harpooned_hurt", id="harpooned"
    ),
]


@pytest.mark.parametrize("effect_cls, key", SWAP_EFFECTS)
def test_swap_damage_is_announced(effect_cls, key):
    host = make_monster("Host")
    status = make_status(host, EffectPhase.SWAP_MONSTER)

    result = effect_cls(8).apply_status(MagicMock(), status)

    assert host.current_hp == 70
    assert result.extras == [(key, {"target": "Host"})]


@pytest.mark.parametrize("effect_cls, key", SWAP_EFFECTS)
def test_swap_effect_is_silent_outside_swap(effect_cls, key):
    host = make_monster("Host")
    status = make_status(host, EffectPhase.PERFORM_STATUS)

    result = effect_cls(8).apply_status(MagicMock(), status)

    assert host.current_hp == 80
    assert result.extras == []


def test_swap_messages_reach_monster_added_event():
    combat = MagicMock()
    entering = MagicMock()
    leaving = MagicMock()
    entering.status.current_status.use.return_value = StatusEffectResult(
        name="spiky", success=True, extras=["entering hurt"]
    )
    leaving.status.current_status.use.return_value = StatusEffectResult(
        name="other", success=True, extras=["leaving hurt"]
    )
    combat.active_monsters = []
    player = MagicMock()

    CombatSession.add_monster_into_play(
        combat, MagicMock(), player, entering, leaving
    )

    combat.event_bus.publish.assert_called_once_with(
        "monster_added",
        player=player,
        monster=entering,
        removed=leaving,
        messages=["entering hurt", "leaving hurt"],
    )
