# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
from unittest.mock import MagicMock, patch

from tuxemon.core.core_effect import StatusEffectResult
from tuxemon.states.combat_state import CombatState


def run_handle_status(use_success, extras=None):
    state = MagicMock()
    state.text_anim.compute_text_anim_time.return_value = 1.0
    state.combat_session.apply_status.return_value = StatusEffectResult(
        name="flinching", success=True, extras=extras or []
    )
    status = MagicMock()
    status.name = "flinching"
    status.use_success = use_success
    status.use_failure = None
    target = MagicMock()
    target.name = "Rockitten"
    with patch("tuxemon.states.combat_state.T") as mock_t:
        mock_t.format.side_effect = lambda template, ctx: template
        mock_t.translate.side_effect = lambda s: s
        CombatState._handle_status(state, status, target)
    return state


def published(state):
    return [c.args[0] for c in state.event_bus.publish.call_args_list]


def test_silent_status_plays_no_sound_or_animation():
    """A status whose text moved to gain time must not keep playing its
    sound at the end of every round."""
    state = run_handle_status(use_success=None)
    assert published(state) == []
    state.text_anim.add_text_animation.assert_not_called()


def test_announced_status_plays_sound_and_animation():
    state = run_handle_status(use_success="{target} is hurt by poison.")
    assert published(state) == ["play_sound_combat", "play_animation_combat"]
    state.text_anim.add_text_animation.assert_called_once()


def test_extras_alone_still_trigger_sound():
    state = run_handle_status(use_success=None, extras=["something"])
    assert published(state) == ["play_sound_combat", "play_animation_combat"]


def test_extras_alone_have_no_leading_blank_line():
    state = run_handle_status(use_success=None, extras=["A is hurt!"])
    state.text_anim.compute_text_anim_time.assert_called_once_with(
        "A is hurt!"
    )


def test_message_and_extras_are_joined_by_newline():
    state = run_handle_status(use_success="first", extras=["second"])
    state.text_anim.compute_text_anim_time.assert_called_once_with(
        "first\nsecond"
    )
