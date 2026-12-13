import unittest

from inventory import Warehouse


class WarehouseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.warehouse = Warehouse()
        self.warehouse.add("widget", 10)

    def test_add_rejects_zero(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.add("widget", 0)

    def test_add_rejects_negative(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.add("widget", -1)

    def test_add_accumulates(self) -> None:
        item = self.warehouse.add("widget", 5)
        self.assertEqual(item.quantity, 15)

    def test_reserve_exact_available(self) -> None:
        item = self.warehouse.reserve("widget", 10)
        self.assertEqual(item.reserved, 10)
        self.assertEqual(item.available, 0)

    def test_reserve_more_than_available_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.reserve("widget", 11)

    def test_reserve_unknown_sku(self) -> None:
        with self.assertRaises(KeyError):
            self.warehouse.reserve("missing", 1)

    def test_reserve_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.reserve("widget", 0)

    def test_release_more_than_reserved_raises(self) -> None:
        self.warehouse.reserve("widget", 4)
        with self.assertRaises(ValueError):
            self.warehouse.release("widget", 5)

    def test_release_exact_reserved(self) -> None:
        self.warehouse.reserve("widget", 4)
        item = self.warehouse.release("widget", 4)
        self.assertEqual(item.reserved, 0)

    def test_ship_reduces_quantity_and_reserved(self) -> None:
        self.warehouse.reserve("widget", 3)
        item = self.warehouse.ship("widget", 3)
        self.assertEqual(item.quantity, 7)
        self.assertEqual(item.reserved, 0)

    def test_ship_unreserved_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.ship("widget", 1)

    def test_low_stock_is_strictly_below_threshold(self) -> None:
        self.warehouse.reserve("widget", 5)
        self.assertEqual([item.sku for item in self.warehouse.low_stock(5)], [])
        self.assertEqual([item.sku for item in self.warehouse.low_stock(6)], ["widget"])

    def test_low_stock_sorted_by_available(self) -> None:
        self.warehouse.add("gadget", 8)
        self.warehouse.reserve("gadget", 5)
        self.warehouse.reserve("widget", 8)
        self.assertEqual(
            [item.sku for item in self.warehouse.low_stock(10)],
            ["widget", "gadget"],
        )


    def test_adjust_positive(self) -> None:
        item = self.warehouse.adjust("widget", 5)
        self.assertEqual(item.quantity, 15)

    def test_adjust_negative(self) -> None:
        item = self.warehouse.adjust("widget", -4)
        self.assertEqual(item.quantity, 6)

    def test_adjust_below_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            self.warehouse.adjust("widget", -11)

    def test_adjust_exact_zero_allowed(self) -> None:
        item = self.warehouse.adjust("widget", -10)
        self.assertEqual(item.quantity, 0)

    def test_adjust_unknown_sku(self) -> None:
        with self.assertRaises(KeyError):
            self.warehouse.adjust("missing", 1)

    def test_total_units(self) -> None:
        self.warehouse.add("gadget", 3)
        self.assertEqual(self.warehouse.total_units(), 13)


if __name__ == "__main__":
    unittest.main()
