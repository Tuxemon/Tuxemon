# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
"""This module initializes the display, pygame, translations, and databases."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

import pygame as pg

from tuxemon.platform.const.sizes import NATIVE_RESOLUTION
from tuxemon.platform.const.sizes import TILE_SIZE as NATIVE_TILE_SIZE
from tuxemon.platform.touch_layout import BesideLayout, compute_beside_layout
from tuxemon.scaling import (
    DefaultScaling,
    ScalingStrategy,
    make_default_scaling,
)
from tuxemon.user_config import CONFIG

logger = logging.getLogger(__name__)


@dataclass
class DisplayContext:
    screen: pg.Surface
    rect: pg.Rect
    resolution: tuple[int, int]
    tile_size: tuple[int, int]
    scale: int
    scaling: ScalingStrategy
    # Where the game is drawn inside the window, when the window is larger
    # than the game (the "beside" touch layout). None means the game fills
    # the window.
    viewport: pg.Rect | None = None


_default_surface = pg.Surface((1, 1))
_default_rect = _default_surface.get_rect()

DISPLAY_CONTEXT: DisplayContext = DisplayContext(
    screen=_default_surface,
    rect=_default_rect,
    resolution=(1, 1),
    tile_size=(1, 1),
    scale=1,
    scaling=DefaultScaling(1),
)


DEV_TOOLS = CONFIG.dev_tools

# Multiple of NATIVE_RESOLUTION (256x144) the game draws at on Android.
# 3 -> 768x432 (about 2.8x fewer pixels than 1280x720); 2 -> 512x288 is
# faster still but text looks chunkier.
ANDROID_RENDER_SCALE = 3


def _get_device_size() -> tuple[int, int] | None:
    """Size of the screen the game is running on, if pygame can tell."""
    try:
        sizes = pg.display.get_desktop_sizes()
        if sizes:
            return sizes[0]
    except (AttributeError, pg.error):
        pass
    info = pg.display.Info()
    if info.current_w > 0 and info.current_h > 0:
        return (info.current_w, info.current_h)
    return None


def _get_window_size() -> tuple[int, int] | None:
    """Size in pixels of the space the window was actually given."""
    try:
        size = pg.display.get_window_size()
    except (AttributeError, pg.error):
        return None
    if size[0] > 0 and size[1] > 0:
        return size
    return None


def _get_beside_layout(
    is_android: bool, game_size: tuple[int, int]
) -> BesideLayout | None:
    """
    Work out the "beside" touch layout, if it is turned on.

    On Android the window is sized to an exact fraction of the screen so
    SDL's stretch is a whole-number multiple. On desktop (for testing, with
    the overlay turned on) the configured resolution is used as the screen.
    """
    controller = CONFIG.controller
    if controller.touch_layout != "beside":
        return None
    if not (is_android or controller.overlay):
        return None

    device_size = _get_device_size() if is_android else CONFIG.resolution
    if device_size is None:
        logger.warning("Screen size unknown; using overlay touch layout")
        return None

    layout = compute_beside_layout(device_size, game_size)
    if layout is None:
        logger.warning(
            f"Screen {device_size} too small for game {game_size}; "
            "using overlay touch layout"
        )
    return layout


def pygame_init() -> DisplayContext:
    """Initializes Pygame, display, translations, and databases."""
    global DISPLAY_CONTEXT

    core_init()

    is_android = bool(os.environ.get("ANDROID_PRIVATE"))
    if is_android:
        # Keep pixel art crisp when SDL stretches the window to the screen.
        os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "0")

    logger.debug("pygame init")
    pg.init()
    pg.display.set_caption(CONFIG.window_caption)

    # Desktop testing of the beside layout draws the game at the Android
    # size too, so there is room for the margins inside the window.
    beside_on_desktop = (
        not is_android
        and CONFIG.controller.overlay
        and CONFIG.controller.touch_layout == "beside"
    )

    if is_android or beside_on_desktop:
        # All drawing is done in software on the CPU, so cost grows with the
        # number of pixels. Render at a small multiple of the native
        # resolution and let SDL stretch it to the phone's screen instead of
        # drawing at the desktop default (1280x720, 5x native).
        resolution = (
            NATIVE_RESOLUTION[0] * ANDROID_RENDER_SCALE,
            NATIVE_RESOLUTION[1] * ANDROID_RENDER_SCALE,
        )
        scaling = DefaultScaling(ANDROID_RENDER_SCALE)
    else:
        resolution = CONFIG.resolution
        scaling = make_default_scaling(CONFIG, NATIVE_RESOLUTION)

    fullscreen = pg.FULLSCREEN if CONFIG.fullscreen else 0
    flags = pg.HWSURFACE | pg.DOUBLEBUF | fullscreen

    if CONFIG.vsync:
        pg.display.set_allow_screensaver()

    beside = _get_beside_layout(is_android, resolution)
    viewport: pg.Rect | None = None
    if beside is None:
        screen = pg.display.set_mode(resolution, flags, vsync=CONFIG.vsync)
    else:
        # The window is bigger than the game. The game draws into a
        # subsurface (which shares the window's pixels, so there is no
        # extra copy) and the touch controls fill the margins.
        if is_android:
            # Hide the status and navigation bars, so the whole screen is
            # available and the stretch stays a whole number.
            flags |= pg.FULLSCREEN
        window = pg.display.set_mode(
            beside.window_size, flags, vsync=CONFIG.vsync
        )
        if is_android:
            # The screen size reported at startup includes any system bars
            # or cutouts that stay visible. If the space the app actually
            # got is different, size the window to fit that instead, or
            # SDL would shrink it by an uneven amount.
            actual = _get_window_size()
            if actual is not None:
                refit = compute_beside_layout(actual, resolution)
                if (
                    refit is not None
                    and refit.window_size != beside.window_size
                ):
                    logger.info(f"Window is {actual}; refitting layout")
                    beside = refit
                    window = pg.display.set_mode(
                        beside.window_size, flags, vsync=CONFIG.vsync
                    )
        window.fill((0, 0, 0))
        viewport = beside.viewport
        screen = window.subsurface(viewport)
        logger.info(
            f"Beside touch layout: window {beside.window_size}, game at "
            f"{tuple(viewport)}, screen divisor {beside.divisor}"
        )
    rect = screen.get_rect()

    pg.mouse.set_visible(not CONFIG.controller.hide_mouse)

    DISPLAY_CONTEXT = DisplayContext(
        screen=screen,
        rect=rect,
        resolution=resolution,
        tile_size=scaling.scale_point(NATIVE_TILE_SIZE),
        scale=scaling._scale,
        scaling=scaling,
        viewport=viewport,
    )

    return DISPLAY_CONTEXT


def headless_init() -> DisplayContext:
    """Initializes game components for a headless environment."""
    global DISPLAY_CONTEXT

    logger.debug("headless init")

    os.environ["SDL_VIDEODRIVER"] = "dummy"

    core_init()

    pg.display.init()
    pg.font.init()

    screen = pg.Surface(CONFIG.resolution)
    rect = screen.get_rect()

    DISPLAY_CONTEXT = DisplayContext(
        screen=screen,
        rect=rect,
        resolution=CONFIG.resolution,
        tile_size=NATIVE_TILE_SIZE,
        scale=1,
        scaling=DefaultScaling(1),
    )

    return DISPLAY_CONTEXT


def core_init() -> None:
    from tuxemon.database.runtime import db
    from tuxemon.locale.locale import T

    T.initialize_translations(recompile=CONFIG.recompile_translations)
    db.load()
    logger.debug("Initializing core systems")
