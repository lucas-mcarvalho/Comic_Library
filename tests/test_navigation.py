import unittest

from app.reader.navigation import arrow_goes_back, build_spreads, click_goes_back, screen_order, spread_index


class SpreadsTest(unittest.TestCase):
    def test_single_pages(self):
        self.assertEqual(build_spreads(3, double_page=False), [(0,), (1,), (2,)])

    def test_double_pages_keep_the_cover_alone(self):
        self.assertEqual(build_spreads(6, double_page=True), [(0,), (1, 2), (3, 4), (5,)])
        self.assertEqual(build_spreads(5, double_page=True), [(0,), (1, 2), (3, 4)])

    def test_wide_pages_stay_alone(self):
        self.assertEqual(
            build_spreads(8, double_page=True, wide_pages=frozenset({3})),
            [(0,), (1, 2), (3,), (4, 5), (6, 7)],
        )
        self.assertEqual(build_spreads(5, double_page=True, wide_pages=frozenset({2})), [(0,), (1,), (2,), (3, 4)])

    def test_tiny_comics(self):
        self.assertEqual(build_spreads(0, double_page=True), [])
        self.assertEqual(build_spreads(1, double_page=True), [(0,)])
        self.assertEqual(build_spreads(2, double_page=True), [(0,), (1,)])

    def test_spread_index(self):
        spreads = build_spreads(6, double_page=True)
        self.assertEqual([spread_index(spreads, page) for page in range(6)], [0, 1, 1, 2, 2, 3])
        self.assertEqual(spread_index(spreads, -5), 0)
        self.assertEqual(spread_index(spreads, 99), 3)
        self.assertEqual(spread_index([], 3), 0)


class RightToLeftTest(unittest.TestCase):
    def test_screen_order(self):
        self.assertEqual(screen_order((1, 2), right_to_left=False), (1, 2))
        self.assertEqual(screen_order((1, 2), right_to_left=True), (2, 1))
        self.assertEqual(screen_order((0,), right_to_left=True), (0,))

    def test_clicks_are_mirrored(self):
        width = 900
        # Leitura ocidental: terço esquerdo volta
        self.assertTrue(click_goes_back(100, width, right_to_left=False))
        self.assertFalse(click_goes_back(450, width, right_to_left=False))
        self.assertFalse(click_goes_back(800, width, right_to_left=False))
        # Mangá: terço direito volta, o resto avança
        self.assertFalse(click_goes_back(100, width, right_to_left=True))
        self.assertFalse(click_goes_back(450, width, right_to_left=True))
        self.assertTrue(click_goes_back(800, width, right_to_left=True))

    def test_arrows_are_swapped(self):
        self.assertTrue(arrow_goes_back(key_is_left=True, right_to_left=False))
        self.assertFalse(arrow_goes_back(key_is_left=False, right_to_left=False))
        self.assertFalse(arrow_goes_back(key_is_left=True, right_to_left=True))
        self.assertTrue(arrow_goes_back(key_is_left=False, right_to_left=True))


if __name__ == "__main__":
    unittest.main()
