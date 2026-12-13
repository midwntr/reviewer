import unittest

from scheduling import free_slots, merge_intervals, next_slot, overlaps
from scheduling.core import total_busy


class SchedulingTests(unittest.TestCase):
    def test_merge_empty(self) -> None:
        self.assertEqual(merge_intervals([]), [])

    def test_merge_touching(self) -> None:
        self.assertEqual(merge_intervals([(1, 3), (3, 5)]), [(1, 5)])

    def test_merge_overlapping(self) -> None:
        self.assertEqual(merge_intervals([(1, 4), (2, 6)]), [(1, 6)])

    def test_merge_disjoint_sorted(self) -> None:
        self.assertEqual(
            merge_intervals([(5, 6), (1, 2), (3, 4)]),
            [(1, 2), (3, 4), (5, 6)],
        )

    def test_overlaps_true(self) -> None:
        self.assertTrue(overlaps((0, 5), (3, 8)))

    def test_overlaps_touching_is_false(self) -> None:
        self.assertFalse(overlaps((0, 5), (5, 8)))

    def test_free_slots_between_meetings(self) -> None:
        self.assertEqual(
            free_slots([(2, 4), (6, 8)], 0, 10),
            [(0, 2), (4, 6), (8, 10)],
        )

    def test_free_slots_clips_outside_window(self) -> None:
        self.assertEqual(free_slots([(0, 3), (8, 12)], 5, 10), [(5, 8)])

    def test_free_slots_fully_booked(self) -> None:
        self.assertEqual(free_slots([(0, 10)], 0, 10), [])

    def test_next_slot_finds_gap(self) -> None:
        self.assertEqual(next_slot([(0, 3)], 0, 2), (3, 5))

    def test_next_slot_exact_gap(self) -> None:
        self.assertEqual(next_slot([(0, 3)], 0, 3), (3, 6))

    def test_next_slot_skips_small_gap(self) -> None:
        self.assertEqual(next_slot([(0, 2), (4, 6)], 0, 3), (6, 9))

    def test_next_slot_zero_duration_raises(self) -> None:
        with self.assertRaises(ValueError):
            next_slot([], 0, 0)

    def test_total_busy_merges(self) -> None:
        self.assertEqual(total_busy([(0, 4), (2, 6), (10, 11)]), 7)


if __name__ == "__main__":
    unittest.main()
