# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, ClassVar

from pygame import SRCALPHA
from pygame.font import Font
from pygame.surface import Surface
from pygame.transform import scale as scale_surface

from tuxemon.animation_entity import AnimationManager
from tuxemon.db import LoopMode
from tuxemon.locale.locale import T
from tuxemon.menu.menu import PopUpMenu
from tuxemon.platform.const.graphics import BLACK_COLOR, FONT_SIZE_ARBATA
from tuxemon.tools import transform_resource_filename

if TYPE_CHECKING:
    from tuxemon.base_client import BaseClient
    from tuxemon.platform.events import PlayerInput

logger = logging.getLogger(__name__)

# The "press any key" prompt stays fully visible for this long (seconds)...
PROMPT_HOLD_TIME = 2.0
# ...and then fades out over this long (seconds).
PROMPT_FADE_TIME = 0.5


class IntroState(PopUpMenu[Callable[[], None]]):
    """The state responsible for the splash screen."""

    name: ClassVar[str] = "IntroState"

    def __init__(self, client: BaseClient, **kwargs: Any) -> None:
        super().__init__(client=client, **kwargs)

        self.triggered = False
        self.elapsed = 0.0
        self.prompt = self._render_prompt(T.translate("menu_intro"))
        self.anim_manager = AnimationManager()

        try:
            intro_sprite = self.anim_manager.get_sprite(
                slug="intro", loop=LoopMode.INFINITE
            )

            self.sprites.add(intro_sprite)

            self.client.current_music.play("music_main_theme")

        except Exception as e:
            logger.warning(f"Could not load intro animation: {e}. Skipping.")
            self.client.replace_state("StartState")

    def _render_prompt(self, text: str) -> Surface:
        """
        Render the prompt in Arbata, pixel perfect.

        The text is drawn at Arbata's native size (one font pixel per nominal
        pixel) without antialiasing, with a one-pixel drop shadow, and the
        result is scaled up by the whole-number screen scale with
        nearest-neighbour sampling so every font pixel stays a crisp square.
        """
        font_path = transform_resource_filename(
            "font", self.client.config.locale.arbata_font_file
        )
        font = Font(font_path, FONT_SIZE_ARBATA)
        fg = font.render(text, False, self.font_color)
        bg = font.render(text, False, self.font_shadow_color)

        w, h = fg.get_size()
        native = Surface((w + 1, h + 1), SRCALPHA)
        native.blit(bg, (1, 1))
        native.blit(fg, (0, 0))

        factor = max(1, int(self.client.context.scaling.scale_int(1)))
        return scale_surface(
            native, (native.get_width() * factor, native.get_height() * factor)
        )

    def _prompt_alpha(self) -> int:
        fade = (self.elapsed - PROMPT_HOLD_TIME) / PROMPT_FADE_TIME
        return round(255 * (1.0 - min(max(fade, 0.0), 1.0)))

    def process_event(self, event: PlayerInput) -> PlayerInput | None:
        if event.pressed and not self.triggered:
            self.client.replace_state("StartState")
        return None

    def update(self, dt: float) -> None:
        super().update(dt)
        self.sprites.update(dt)
        self.elapsed += dt

    def draw(self, surface: Surface) -> None:
        if not self.triggered:
            surface.fill(BLACK_COLOR)
            self.sprites.draw(surface)
            alpha = self._prompt_alpha()
            if alpha <= 0:
                return
            self.prompt.set_alpha(alpha)
            rect = surface.get_rect()
            label_rect = self.prompt.get_rect(
                center=(rect.centerx, rect.height // 4)
            )
            surface.blit(self.prompt, label_rect)
