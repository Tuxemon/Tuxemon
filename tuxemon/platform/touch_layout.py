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

# How far outside a control a touch still counts as pressing it, as a
# fraction of the window height. Touches between two controls go to the
# nearer one.
TOUCH_REACH = 0.15

# Touches this close to the middle of the D-pad, as a fraction of its
# width, press no direction.
DPAD_DEAD_ZONE = 0.1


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
        start_size: Size of the MENU button. It may be given a narrower
            rect if there is not room for it.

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
    dpad_size = max(dpad_size, int(window_h * 0.25))
    dpad = Rect(0, 0, dpad_size, dpad_size)
    dpad.centerx = max(left_w // 2, PADDING + dpad_size // 2)
    dpad.bottom = window_h - PADDING

    # A and B: stacked diagonally, A above and to the right of B. The
    # right margin is tall, so stacking them lets each be nearly as wide
    # as the margin instead of half of it.
    inner_w = right_w - 2 * PADDING
    button_size = min(int(inner_w * 0.75), int(window_h * 0.3))
    button_size = max(button_size, int(window_h * 0.14))
    b_button = Rect(0, 0, button_size, button_size)
    b_button.left = min(right_x + PADDING, window_w - PADDING - button_size)
    b_button.bottom = window_h - PADDING
    a_button = Rect(0, 0, button_size, button_size)
    a_button.right = window_w - PADDING
    a_button.bottom = b_button.top - PADDING

    start_w, start_h = start_size
    start_button = Rect(0, 0, start_w, start_h)
    if bottom_h >= start_h + 2 * PADDING:
        start_button.centerx = viewport.centerx
        start_button.centery = viewport.bottom + bottom_h // 2
    else:
        # Top of the right margin, narrowed if the margin is too thin.
        start_button.width = min(start_w, right_w - 2 * PADDING)
        start_button.centerx = right_x + right_w // 2
        start_button.top = PADDING

    return ControlRects(dpad, a_button, b_button, start_button)


def _distance_to_rect(pos: tuple[int, int], rect: Rect) -> float:
    """Distance from pos to the nearest point of rect (0 if inside)."""
    dx = max(rect.left - pos[0], 0, pos[0] - (rect.right - 1))
    dy = max(rect.top - pos[1], 0, pos[1] - (rect.bottom - 1))
    return float((dx * dx + dy * dy) ** 0.5)


def pick_control(
    pos: tuple[int, int],
    controls: ControlRects,
    viewport: Rect,
    window_height: int,
) -> str | None:
    """
    Work out which control a touch at pos is meant for.

    Each control can be pressed from anywhere within a zone around it, not
    only on its picture, since nothing else on the screen takes touches.
    The D-pad's direction is taken from where the touch is relative to its
    middle, so a thumb that strays past the end of an arm still presses
    that direction. MENU's zone stops at the edge of the game, so taps on
    the game don't open the menu by accident.

    Parameters:
        pos: Touch position in window coordinates.
        controls: Where the controls are.
        viewport: Where the game is drawn.
        window_height: Height of the window.

    Returns:
        "up", "down", "left", "right", "a", "b", "start", or None.
    """
    reach = window_height * TOUCH_REACH
    candidates = [
        ("dpad", controls.dpad),
        ("a", controls.a_button),
        ("b", controls.b_button),
    ]
    if not viewport.collidepoint(pos):
        candidates.append(("start", controls.start_button))

    best: str | None = None
    best_distance = reach
    for name, rect in candidates:
        distance = _distance_to_rect(pos, rect)
        if distance <= best_distance:
            best, best_distance = name, distance

    if best != "dpad":
        return best

    dpad = controls.dpad
    dx = pos[0] - dpad.centerx
    dy = pos[1] - dpad.centery
    if (dx * dx + dy * dy) ** 0.5 < dpad.width * DPAD_DEAD_ZONE:
        return None
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"
