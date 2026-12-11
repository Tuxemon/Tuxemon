# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
"""
Geometry for the "beside" touch layout.

In this layout the game is drawn into a rectangle at the top centre of a
larger window and the touch controls sit in the black margins around it,
instead of being drawn over the game.

The window is sized to an exact integer fraction of the device's screen,
so when SDL stretches it to fill the screen every window pixel becomes a
whole number of device pixels and the pixel art stays sharp.
"""

from __future__ import annotations

from dataclasses import dataclass

from pygame.rect import Rect

# Space kept between controls and the edges of their margin, in window pixels.
PADDING = 8


@dataclass(frozen=True)
class BesideLayout:
    """Window size and where the game is drawn inside it."""

    window_size: tuple[int, int]
    viewport: Rect
    divisor: int


@dataclass(frozen=True)
class ControlRects:
    """Where each touch control is drawn, in window coordinates."""

    dpad: Rect
    a_button: Rect
    b_button: Rect
    start_button: Rect


def compute_beside_layout(
    device_size: tuple[int, int],
    game_size: tuple[int, int],
) -> BesideLayout | None:
    """
    Pick a window size and game viewport for the beside layout.

    The window is ``device_size // divisor`` for the largest whole divisor
    that still fits the game. The game is placed at the top centre.

    Parameters:
        device_size: Size of the device's screen in pixels.
        game_size: Size the game draws at.

    Returns:
        The layout, or ``None`` if the game does not fit on the screen.
    """
    device_w, device_h = device_size
    # The app runs in landscape; some devices report portrait at startup.
    if device_h > device_w:
        device_w, device_h = device_h, device_w

    game_w, game_h = game_size
    divisor = min(device_w // game_w, device_h // game_h)
    if divisor < 1:
        return None

    window_w = device_w // divisor
    window_h = device_h // divisor
    viewport = Rect((window_w - game_w) // 2, 0, game_w, game_h)
    return BesideLayout((window_w, window_h), viewport, divisor)


def layout_controls(
    window_size: tuple[int, int],
    viewport: Rect,
    start_size: tuple[int, int],
) -> ControlRects:
    """
    Place the touch controls in the margins around the game.

    The D-pad goes in the bottom of the left margin, A and B in the bottom
    of the right margin, and MENU in the strip under the game (or the top
    of the right margin if that strip is too short).

    Parameters:
        window_size: Size of the whole window.
        viewport: Where the game is drawn.
        start_size: Size of the MENU button.

    Returns:
        A rect for each control.
    """
    window_w, window_h = window_size
    left_w = viewport.left
    right_x = viewport.right
    right_w = window_w - right_x
    bottom_h = window_h - viewport.bottom

    # D-pad: as wide as the left margin allows, but not taller than about
    # half the screen. On narrow (16:9) screens it may overlap the bottom
    # left corner of the game rather than becoming too small to use.
    dpad_size = min(left_w - 2 * PADDING, int(window_h * 0.45))
    dpad_size = max(dpad_size, int(window_h * 0.3))
    dpad = Rect(0, 0, dpad_size, dpad_size)
    dpad.centerx = max(left_w // 2, PADDING + dpad_size // 2)
    dpad.bottom = window_h - PADDING

    # A and B: arranged diagonally, A up and to the right of B.
    button_size = min((right_w - 3 * PADDING) // 2, int(window_h * 0.2))
    button_size = max(button_size, int(window_h * 0.14))
    a_button = Rect(0, 0, button_size, button_size)
    a_button.right = window_w - PADDING
    a_button.bottom = window_h - PADDING - int(button_size * 0.6)
    b_button = Rect(0, 0, button_size, button_size)
    b_button.right = a_button.left - PADDING
    b_button.bottom = window_h - PADDING

    start_w, start_h = start_size
    start_button = Rect(0, 0, start_w, start_h)
    if bottom_h >= start_h + 2 * PADDING:
        start_button.centerx = viewport.centerx
        start_button.centery = viewport.bottom + bottom_h // 2
    else:
        start_button.centerx = right_x + right_w // 2
        start_button.top = PADDING

    return ControlRects(dpad, a_button, b_button, start_button)
