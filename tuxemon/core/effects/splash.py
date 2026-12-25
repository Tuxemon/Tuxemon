# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tuxemon import formula
from tuxemon.core.core_effect import CoreEffect, TechEffectResult
from tuxemon.core.effects.damage import MULTI_TARGET_MODIFIER

if TYPE_CHECKING:
    from tuxemon.monster.monster import Monster
    from tuxemon.session import Session
    from tuxemon.technique.technique import Technique


@dataclass
class SplashEffect(CoreEffect):
    """
    Applies the "splash" effect to a technique.

    If the technique misses, the damage is reduced by dividing it with the
    specified divisor. Otherwise, full damage is applied to the technique's
    targets. When more than one enemy is hit at once, damage is cut to 75%.

    **Parameters**

    - ``divisor``: Integer value used to reduce damage when the technique
      misses. Damage is divided by this value.

    **Example**

    .. code-block:: json

        "effects": [
            "splash 2"
        ]
    """

    name = "splash"
    divisor: int

    def apply_tech_target(
        self, session: Session, tech: Technique, user: Monster, target: Monster
    ) -> TechEffectResult:
        hit = session.client.combat_session.get_tech_hit(user)
        tech.hit = tech.accuracy >= hit

        damage, mult = formula.simple_damage_calculate(tech, user, target)
        targets = session.client.combat_session.get_targets(tech, user, target)

        partial_hit = False
        if not tech.hit:
            damage //= self.divisor
            partial_hit = True

        enemy_side = session.client.combat_session.get_own_monsters(target)
        if sum(1 for m in targets if m in enemy_side) > 1:
            damage = int(damage * MULTI_TARGET_MODIFIER)

        if targets:
            for monster in targets:
                monster.current_hp = max(0, monster.current_hp - damage)
                # to avoid double registration in the self._damage_map
                if monster != target:
                    session.client.combat_session.enqueue_damage(
                        user, monster, damage
                    )

        extras = ["combat_splash_partial"] if partial_hit and damage else []
        return TechEffectResult(
            name=tech.name,
            success=bool(damage),
            damage=damage,
            should_tackle=bool(damage),
            element_multiplier=mult,
            extras=extras,
        )
