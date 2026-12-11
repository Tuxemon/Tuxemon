# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
import unittest

from pygame.rect import Rect

from tuxemon.platform.touch_layout import (
    compute_beside_layout,
    layout_controls,
)

GAME = (768, 432)
START = (160, 72)


class TestComputeBesideLayout(unittest.TestCase):
    def test_wide_phone_uses_exact_divisor(self):
        layout = compute_beside_layout((2340, 1080), GAME)
        assert layout is not None
        self.assertEqual(layout.divisor, 2)
        self.assertEqual(layout.window_size, (1170, 540))
        self.assertEqual(layout.viewport, Rect(201, 0, 768, 432))

    def test_portrait_report_is_treated_as_landscape(self):
        layout = compute_beside_layout((1080, 2340), GAME)
        assert layout is not None
        self.assertEqual(layout.window_size, (1170, 540))

    def test_game_at_top_centre(self):
        layout = compute_beside_layout((1920, 1080), GAME)
        assert layout is not None
        self.assertEqual(layout.viewport.top, 0)
        w = layout.window_size[0]
        self.assertEqual(layout.viewport.left, w - layout.viewport.right)

    def test_too_small_screen(self):
        self.assertIsNone(compute_beside_layout((640, 360), GAME))


class TestLayoutControls(unittest.TestCase):
    def setUp(self):
        layout = compute_beside_layout((2340, 1080), GAME)
        assert layout is not None
        self.window = Rect((0, 0), layout.window_size)
        self.viewport = layout.viewport
        self.rects = layout_controls(layout.window_size, self.viewport, START)

    def test_controls_inside_window(self):
        for rect in vars(self.rects).values():
            self.assertTrue(self.window.contains(rect), rect)

    def test_controls_do_not_cover_game_on_wide_phone(self):
        for rect in vars(self.rects).values():
            self.assertFalse(self.viewport.colliderect(rect), rect)

    def test_controls_do_not_overlap_each_other(self):
        rects = list(vars(self.rects).values())
        for i, a in enumerate(rects):
            for b in rects[i + 1 :]:
                self.assertFalse(a.colliderect(b), (a, b))

    def test_sides(self):
        self.assertLess(self.rects.dpad.right, self.viewport.left + 1)
        self.assertGreaterEqual(self.rects.a_button.left, self.viewport.right)
        self.assertGreaterEqual(self.rects.b_button.left, self.viewport.right)
        self.assertGreaterEqual(
            self.rects.start_button.top, self.viewport.bottom
        )
