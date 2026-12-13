from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Account:
    balance: Decimal = Decimal("0.00")
    history: list[tuple[str, Decimal]] = field(default_factory=list)

    def deposit(self, amount) -> Decimal:
        amount = money(amount)
        if amount <= 0:
            raise ValueError("deposit must be positive")
        self.balance += amount
        self.history.append(("deposit", amount))
        return self.balance

    def withdraw(self, amount) -> Decimal:
        amount = money(amount)
        if amount <= 0:
            raise ValueError("withdrawal must be positive")
        if amount > self.balance:
            raise ValueError("insufficient funds")
        self.balance -= amount
        self.history.append(("withdraw", amount))
        return self.balance

    def transfer(self, other: "Account", amount) -> Decimal:
        self.withdraw(amount)
        other.deposit(amount)
        return self.balance


def split_bill(total, people: int) -> Decimal:
    if people <= 0:
        raise ValueError("people must be positive")
    return money(money(total) / people)


def reconcile(account: Account, expected) -> Decimal:
    return money(account.balance - money(expected))


def apply_interest(balance, rate) -> Decimal:
    if rate < 0:
        raise ValueError("rate cannot be negative")
    return money(money(balance) * (1 + rate))


def withdraw_with_fee(account: Account, amount, fee) -> Decimal:
    fee = money(fee)
    if fee < 0:
        raise ValueError("fee cannot be negative")
    total = money(amount) + fee
    if total > account.balance:
        raise ValueError("insufficient funds for amount and fee")
    account.withdraw(total)
    return account.balance
