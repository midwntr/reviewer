import unittest

from textstats import mean, median, stdev, tokenize, top_k, word_counts


class TextStatsTests(unittest.TestCase):
    def test_tokenize_lowercases_and_splits(self) -> None:
        self.assertEqual(tokenize("Hello World hello"), ["hello", "world", "hello"])

    def test_word_counts(self) -> None:
        self.assertEqual(word_counts(["a", "b", "a"]), {"a": 2, "b": 1})

    def test_top_k_zero_returns_empty(self) -> None:
        self.assertEqual(top_k(["a"], 0), [])

    def test_top_k_negative_returns_empty(self) -> None:
        self.assertEqual(top_k(["a"], -3), [])

    def test_top_k_orders_by_count_then_name(self) -> None:
        tokens = ["b", "a", "b", "c", "a", "b"]
        self.assertEqual(top_k(tokens, 2), [("b", 3), ("a", 2)])

    def test_top_k_truncates(self) -> None:
        self.assertEqual(len(top_k(["a", "b", "c"], 2)), 2)

    def test_median_odd(self) -> None:
        self.assertEqual(median([3, 1, 2]), 2)

    def test_median_even(self) -> None:
        self.assertEqual(median([4, 1, 3, 2]), 2.5)

    def test_median_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            median([])

    def test_mean(self) -> None:
        self.assertEqual(mean([1, 2, 3]), 2)

    def test_mean_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            mean([])

    def test_stdev(self) -> None:
        self.assertAlmostEqual(stdev([2, 4, 4, 4, 5, 5, 7, 9]), 2.13809, places=4)

    def test_stdev_single_value_raises(self) -> None:
        with self.assertRaises(ValueError):
            stdev([1])


if __name__ == "__main__":
    unittest.main()
