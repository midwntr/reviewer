import unittest
from decimal import Decimal

from ledger import Account, money, split_bill

from ledger.core import apply_interest, reconcile, withdraw_with_fee


class LedgerTests(unittest.TestCase):
    def test_money_rounds_half_up(self) -> None:
        self.assertEqual(money("1.005"), Decimal("1.01"))

    def test_deposit_increases_balance(self) -> None:
        account = Account()
        self.assertEqual(account.deposit("10.00"), Decimal("10.00"))
        self.assertEqual(account.history, [("deposit", Decimal("10.00"))])

    def test_deposit_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            Account().deposit(0)

    def test_deposit_negative_raises(self) -> None:
        with self.assertRaises(ValueError):
            Account().deposit("-1.00")

    def test_withdraw_exact_balance(self) -> None:
        account = Account(balance=Decimal("10.00"))
        self.assertEqual(account.withdraw("10.00"), Decimal("0.00"))

    def test_withdraw_more_than_balance_raises(self) -> None:
        account = Account(balance=Decimal("10.00"))
        with self.assertRaises(ValueError):
            account.withdraw("10.01")

    def test_withdraw_zero_raises(self) -> None:
        with self.assertRaises(ValueError):
            Account(balance=Decimal("10.00")).withdraw(0)

    def test_transfer_moves_money(self) -> None:
        source = Account(balance=Decimal("20.00"))
        target = Account()
        source.transfer(target, "5.00")
        self.assertEqual(source.balance, Decimal("15.00"))
        self.assertEqual(target.balance, Decimal("5.00"))

    def test_split_bill_even(self) -> None:
        self.assertEqual(split_bill("10.00", 4), Decimal("2.50"))

    def test_split_bill_rounds(self) -> None:
        self.assertEqual(split_bill("10.00", 3), Decimal("3.33"))

    def test_split_bill_zero_people_raises(self) -> None:
        with self.assertRaises(ValueError):
            split_bill("10.00", 0)

    def test_reconcile_difference(self) -> None:
        account = Account(balance=Decimal("9.00"))
        self.assertEqual(reconcile(account, "10.00"), Decimal("-1.00"))
        self.assertEqual(reconcile(account, "9.00"), Decimal("0.00"))


    def test_apply_interest(self) -> None:
        self.assertEqual(apply_interest("100.00", Decimal("0.05")), Decimal("105.00"))

    def test_apply_interest_zero_rate(self) -> None:
        self.assertEqual(apply_interest("100.00", 0), Decimal("100.00"))

    def test_apply_interest_negative_rate_raises(self) -> None:
        with self.assertRaises(ValueError):
            apply_interest("100.00", Decimal("-0.01"))

    def test_withdraw_with_fee(self) -> None:
        account = Account(balance=Decimal("20.00"))
        self.assertEqual(withdraw_with_fee(account, "5.00", "1.00"), Decimal("14.00"))

    def test_withdraw_with_fee_exact_balance(self) -> None:
        account = Account(balance=Decimal("6.00"))
        self.assertEqual(withdraw_with_fee(account, "5.00", "1.00"), Decimal("0.00"))

    def test_withdraw_with_fee_too_much_raises(self) -> None:
        account = Account(balance=Decimal("5.99"))
        with self.assertRaises(ValueError):
            withdraw_with_fee(account, "5.00", "1.00")

    def test_withdraw_with_negative_fee_raises(self) -> None:
        account = Account(balance=Decimal("20.00"))
        with self.assertRaises(ValueError):
            withdraw_with_fee(account, "5.00", "-1.00")


if __name__ == "__main__":
    unittest.main()
