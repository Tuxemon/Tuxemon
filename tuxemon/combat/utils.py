# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
"""
Combat related code that can be independent of the combat state.
Code here might be shared by states, actions, conditions, etc.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

from tuxemon.combat.combat_context import CombatType
from tuxemon.db import BattleMusicModel, OutputBattle
from tuxemon.locale.locale import T
from tuxemon.menu.formatter import CurrencyFormatter

if TYPE_CHECKING:
    from tuxemon.entity.npc import NPC
    from tuxemon.monster.monster import Monster
    from tuxemon.session import Session


logger = logging.getLogger()

# Event actions that start a battle against a character (trainer).
TRAINER_BATTLE_ACTIONS = frozenset(
    {"start_battle", "start_double_battle", "random_battle"}
)


def battle_in_progress(session: Session) -> bool:
    """
    Whether a battle is already running or about to start.

    Every state on the stack is updated each frame, so a second CombatState
    pushed on top of another would leave the lower one running unseen.

    Parameters:
        session: Session object.

    Returns:
        True if a CombatState is on the stack or waiting in the state queue.
    """
    client = session.client
    return "CombatState" in client.active_state_names or (
        client.has_queued_state("CombatState")
    )


def trainer_battle_pending(session: Session) -> bool:
    """
    Whether a running map event is still due to start a trainer battle.

    A trainer who spots the player starts their event (lock controls,
    walk over, talk) on the same step that may roll a wild encounter.

    Parameters:
        session: Session object.

    Returns:
        True if a running event has a trainer battle action at or after
        its current action.
    """
    for running in session.client.event_engine.running_events.values():
        if not running.is_running():
            continue
        upcoming = running.actions[running.action_index :]
        if any(action.type in TRAINER_BATTLE_ACTIONS for action in upcoming):
            return True
    return False


def wild_encounter_blocked(session: Session) -> bool:
    """
    Whether a random wild encounter must not start right now.

    Parameters:
        session: Session object.

    Returns:
        True if a battle is already running or queued, or a trainer is
        about to challenge the player.
    """
    if battle_in_progress(session):
        logger.info("A battle is already in progress, skipping encounter.")
        return True
    if trainer_battle_pending(session):
        logger.info("A trainer battle is pending, skipping encounter.")
        return True
    return False


def check_battle_legal(character: NPC) -> bool:
    """
    Checks if the character has monsters fit for battle.

    Parameters:
        character: Character object.

    Returns:
        True if the character's monsters can fight, False otherwise.
    """
    if not character.monsters:
        logger.error(f"Cannot start battle, {character.name} has no monsters!")
        return False

    if character.party.is_fainted:
        logger.error(
            f"Cannot start battle, {character.name}'s monsters are all DEAD."
        )
        return False

    if character.party.no_tech:
        logger.error(
            f"Cannot start battle, {character.party.no_tech} has/have no techniques."
        )
        return False

    return True


def blackout_if_unfit(session: Session, *characters: NPC) -> bool:
    """
    Black out a human player who cannot legally battle, if opted in.
    When a battle would start but the participating player has no monsters
    fit to fight, and the ``blackout_no_monsters`` game variable is set to
    ``"true"`` (enabled by specific maps, e.g. the Spyder Hospital), send the
    player to their faint-teleport point and heal them, exactly as if they had
    lost the battle. The remaining actions of the triggering map event are
    cancelled so any follow-up (e.g. a trainer's post-battle dialog) is skipped.

    The teleport itself is an asynchronous screen transition, so the event
    engine is suspended until the destination map loads. Without this, the
    trainer event would re-trigger every frame during the fade (the player is
    still standing on the trigger tile), replaying the pre-battle dialog and
    re-locking controls, leaving the player stuck behind an orphaned dialog
    once the map changes. The engine resumes automatically in
    ``EventEngine.reset()`` when the new map is loaded.

    Parameters:
        session: Session.
        characters: The characters that would take part in the battle.
    Returns:
        True if a blackout was triggered, False otherwise.
    """
    player = next((char for char in characters if char.is_player), None)
    if player is None or check_battle_legal(player):
        return False

    if player.game_variables.get("blackout_no_monsters") != "true":
        return False

    if player.teleport_faint.is_default():
        logger.error(
            "blackout_no_monsters is set but teleport_faint is not, "
            "use 'set_teleport_faint'. Skipping blackout."
        )
        return False

    logger.info(f"{player.name} has no monsters fit to battle, blacking out.")
    event_engine = session.client.event_engine
    event_engine.execute_action("teleport_faint", ["player", "true"])
    event_engine.suspend()
    event_engine.cancel_all_events()
    return True


def check_repellent(character: NPC) -> bool:
    """
    Checks if the repellent is still active.
    """
    repellent_tracker = character.step_tracker.get_tracker("repellent")
    if repellent_tracker is None:
        return False
    return repellent_tracker.countdown > 0


def battlefield(session: Session, monster: Monster) -> None:
    """
    Record the useful properties of the last monster fought.

    Parameters:
        session: Session
        monster: The monster on the ground.
        players: All the remaining players.
    """
    set_var(session, "battle_last_monster_name", monster.name)
    set_var(session, "battle_last_monster_level", str(monster.level))
    set_var(session, "battle_last_monster_type", monster.types.primary.slug)


def get_battle_outcome_music(
    session: Session, default_music: BattleMusicModel, owner: NPC
) -> str | None:
    """
    Return the appropriate music track based on outcome and participants.
    Player-centric: only trigger music if a player is involved.
    """
    # Require at least one human player still active
    if not any(True for _ in session.client.combat_session.human_players):
        return None

    # Use override if present, else fall back to default
    active_music = owner.get_active_battle_music(default_music)

    # If the defeated was a player → defeat music
    if (
        owner.is_player
        and active_music.defeat_music
        and active_music.defeat_music.music
    ):
        return active_music.defeat_music.music

    # If the defeated was not a player → victory music
    if (
        not owner.is_player
        and active_music.victory_music
        and active_music.victory_music.music
    ):
        return active_music.victory_music.music

    return None


def track_battles(
    session: Session,
    output: OutputBattle,
    character: NPC,
    opponents: Sequence[NPC],
    turns: int,
    combat_type: CombatType,
    prize: int = 0,
) -> str:
    """
    Records the outcome of a battle for a given character and returns a formatted message.

    Parameters:
        session: The current game session.
        output: The result of the battle (won, lost, or draw).
        character: The character whose battle result is being tracked.
        opponents: The opposing characters in the battle.
        turns: Number of turns the battle lasted.
        combat_type: Type of combat (e.g., trainer, wild, horde).
        prize: Amount of money awarded for winning (if applicable).

    Returns:
        A formatted message describing the battle outcome.
    """
    location = character.current_map or "unknown"
    opponents = [op for op in opponents if op.slug != character.slug]

    if output == OutputBattle.WON:
        return _handle_win(
            session, character, opponents, turns, location, prize, combat_type
        )
    elif output == OutputBattle.LOST:
        return _handle_loss(
            session, character, opponents, turns, location, combat_type
        )
    else:
        return _handle_draw(
            session, character, opponents, turns, location, combat_type
        )


def _handle_win(
    session: Session,
    winner: NPC,
    losers: Sequence[NPC],
    turns: int,
    location: str,
    prize: int,
    combat_type: CombatType,
) -> str:
    """Handles the case where the human player won the battle."""
    info = {"name": winner.name}

    if combat_type == CombatType.TRAINER:
        for loser in losers:
            winner.battle_handler.record_battle(
                opponent=loser.slug,
                outcome=OutputBattle.WON,
                location=location,
                turns=turns,
            )

        if winner.is_player:
            set_var(session, "battle_last_result", OutputBattle.WON.value)
            set_var(session, "battle_last_winner", "player")
            money_manager = winner.money_controller.money_manager
            remaining = money_manager.apply_all_battle_shares(prize)
            money_manager.add_money(remaining)

            if remaining > 0:
                formatter = CurrencyFormatter()
                formatted_prize = formatter.format(remaining)
                info["prize"] = formatted_prize
                return T.format("combat_victory_trainer", info)
            else:
                return T.format("combat_victory", info)
        else:
            set_var(session, "battle_last_winner", winner.slug)
            set_var(session, "battle_last_trainer", winner.slug)
            return T.format("combat_victory", info)
    else:
        if winner.monsters[0].wild:
            info["name"] = winner.monsters[0].name
        return T.format("combat_victory", info)


def _handle_loss(
    session: Session,
    loser: NPC,
    winners: Sequence[NPC],
    turns: int,
    location: str,
    combat_type: CombatType,
) -> str:
    """Handles the case where the human player lost the battle."""
    info = {"name": loser.name}

    if combat_type == CombatType.TRAINER:
        if loser.is_player:
            set_var(session, "battle_last_result", OutputBattle.LOST.value)
            set_var(session, "battle_last_loser", "player")
        else:
            set_var(session, "battle_last_loser", loser.slug)
            set_var(session, "battle_last_trainer", loser.slug)

        for winner in winners:
            loser.battle_handler.record_battle(
                opponent=winner.slug,
                outcome=OutputBattle.LOST,
                location=location,
                turns=turns,
            )
        return T.format("combat_defeat", info)
    return ""


def _handle_draw(
    session: Session,
    player: NPC,
    players: Sequence[NPC],
    turns: int,
    location: str,
    combat_type: CombatType,
) -> str:
    """Handles the case where the battle was a draw."""
    defeat = list(players)
    defeat.remove(player)

    if combat_type == CombatType.TRAINER:
        set_var(session, "battle_last_result", OutputBattle.DRAW.value)
        for player_defeated in defeat:
            set_var(session, "battle_last_trainer", player_defeated.slug)
            player.battle_handler.record_battle(
                opponent=player_defeated.slug,
                outcome=OutputBattle.DRAW,
                location=location,
                turns=turns,
            )
    return T.translate("combat_draw")


def set_var(session: Session, key: str, value: str) -> None:
    """
    Registers variable in game_variables.

    Parameters:
        session: Session
        key: The key game variable.
        value: The value game variable.
    """
    client = session.client.event_engine
    var = f"{key}:{value}"
    client.execute_action("set_variable", [var], True)


def build_hud_text(
    menu: str,
    monster: Monster,
    is_right: bool,
    is_trainer: bool,
    is_status: bool,
) -> dict[str, str]:
    """
    Returns the text elements for use on the HUD.

    Parameters:
        menu: Combat menu (eg. MainCombatMenuState).
        monster: The monster fighting.
        is_right: Boolean side (true: right side, false: left side).
            right side (player), left side (opponent)
        is_trainer: Boolean battle (trainer: true, wild: false).
    """
    if menu == "MainParkMenuState" and is_right:
        # Special case for MainParkMenuState
        ball = T.translate("tuxeball_park").upper()
        owner = monster.get_owner()
        item = owner.bag.find_item("tuxeball_park")
        quantity = item.quantity if item else 0
        return {"line1": f"{ball}: {quantity}", "line2": ""}

    symbol = ""
    if not is_trainer and is_status and not is_right:
        symbol = "◉"

    return {
        "line1": f"{monster.name}{monster.gender_symbol} Lv.{monster.level}{symbol}",
        "line2": "",
    }
