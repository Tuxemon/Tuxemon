# SPDX-License-Identifier: GPL-3.0
# Copyright (c) 2014-2026 William Edwards <shadowapex@gmail.com>, Benjamin Bean <superman2k5@gmail.com>
import unittest

from pygame.rect import Rect

from tuxemon.platform.touch_layout import (
    TOUCH_REACH,
    compute_beside_layout,
    layout_controls,
    pick_control,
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

    def test_buttons_are_large(self):
        # A and B fill most of the 201px right margin.
        self.assertGreaterEqual(self.rects.a_button.width, 130)
        self.assertEqual(self.rects.a_button.size, self.rects.b_button.size)

    def test_sides(self):
        self.assertLess(self.rects.dpad.right, self.viewport.left + 1)
        self.assertGreaterEqual(self.rects.a_button.left, self.viewport.right)
        self.assertGreaterEqual(self.rects.b_button.left, self.viewport.right)
        self.assertGreaterEqual(
            self.rects.start_button.top, self.viewport.bottom
        )


class TestLayoutWithSystemBars(unittest.TestCase):
    """Space left once a status bar and navigation bar take their share."""

    def test_still_exact_divisor_and_no_overlap(self):
        layout = compute_beside_layout((2112, 1000), GAME)
        assert layout is not None
        self.assertEqual(layout.divisor, 2)
        self.assertEqual(layout.window_size, (1056, 500))
        rects = layout_controls(layout.window_size, layout.viewport, START)
        window = Rect((0, 0), layout.window_size)
        for rect in vars(rects).values():
            self.assertTrue(window.contains(rect), rect)
            self.assertFalse(layout.viewport.colliderect(rect), rect)


class TestPickControl(unittest.TestCase):
    def setUp(self):
        layout = compute_beside_layout((2340, 1080), GAME)
        assert layout is not None
        self.h = layout.window_size[1]
        self.viewport = layout.viewport
        self.rects = layout_controls(layout.window_size, self.viewport, START)

    def pick(self, pos):
        return pick_control(pos, self.rects, self.viewport, self.h)

    def test_on_each_button(self):
        self.assertEqual(self.pick(self.rects.a_button.center), "a")
        self.assertEqual(self.pick(self.rects.b_button.center), "b")
        self.assertEqual(self.pick(self.rects.start_button.center), "start")

    def test_near_miss_still_counts(self):
        a = self.rects.a_button
        self.assertEqual(self.pick((a.centerx, a.top - 20)), "a")
        b = self.rects.b_button
        self.assertEqual(self.pick((b.left - 20, b.centery)), "b")
        start = self.rects.start_button
        self.assertEqual(self.pick((start.left - 30, start.centery)), "start")

    def test_too_far_away(self):
        reach = self.h * TOUCH_REACH
        a = self.rects.a_button
        self.assertIsNone(self.pick((a.centerx, int(a.top - reach - 5))))

    def test_between_a_and_b_goes_to_nearer(self):
        a, b = self.rects.a_button, self.rects.b_button
        self.assertEqual(self.pick((a.centerx, a.bottom + 1)), "a")
        self.assertEqual(self.pick((b.centerx, b.top - 1)), "b")

    def test_dpad_directions(self):
        d = self.rects.dpad
        q = d.width // 3
        self.assertEqual(self.pick((d.centerx, d.centery - q)), "up")
        self.assertEqual(self.pick((d.centerx, d.centery + q)), "down")
        self.assertEqual(self.pick((d.centerx - q, d.centery)), "left")
        self.assertEqual(self.pick((d.centerx + q, d.centery)), "right")

    def test_dpad_corners_and_beyond_arms(self):
        d = self.rects.dpad
        # The blank corners of the cross pick the nearer direction.
        self.assertEqual(self.pick((d.right - 5, d.top + 15)), "right")
        self.assertEqual(self.pick((d.left + 15, d.top + 5)), "up")
        # Past the end of an arm, still that direction.
        self.assertEqual(self.pick((d.centerx, d.top - 30)), "up")
        self.assertEqual(self.pick((d.right + 4, d.centery)), "right")

    def test_dpad_middle_is_dead_zone(self):
        self.assertIsNone(self.pick(self.rects.dpad.center))

    def test_menu_not_pressed_from_game_area(self):
        start = self.rects.start_button
        self.assertIsNone(self.pick((start.centerx, self.viewport.bottom - 5)))
