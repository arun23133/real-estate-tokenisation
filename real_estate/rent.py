"""Rent distribution maths: expenses, withholding tax, pro-rata payouts.

Order of operations (documented because it changes who bears what):
  gross rent -> minus property expenses -> minus withholding % -> payouts.
Payouts are quantised to paise/cents (0.01) rounding down; residual dust
goes to the largest holder so payouts sum *exactly* to the distributable
amount — reconciliation never has a mystery remainder.
"""
from __future__ import annotations
from decimal import Decimal, ROUND_DOWN
from .errors import ValidationError
from .models import require_non_negative

CENT = Decimal("0.01")

def distributable(gross_rent, expenses, withholding_percent) -> tuple[Decimal, Decimal]:
    """Return (net_distributable, withholding_amount)."""
    gross = require_non_negative(gross_rent, "gross_rent")
    exp = require_non_negative(expenses, "expenses")
    pct = require_non_negative(withholding_percent, "withholding_percent")
    if pct > Decimal(100):
        raise ValidationError("withholding_percent must be 0..100")
    if exp > gross:
        raise ValidationError("expenses exceed gross rent for this period")
    after_expenses = gross - exp
    withholding = (after_expenses * pct / Decimal(100)).quantize(CENT, rounding=ROUND_DOWN)
    return after_expenses - withholding, withholding

def split_rent(net_amount, share_holdings: dict[str, int]) -> dict[str, Decimal]:
    net = require_non_negative(net_amount, "net_amount")
    holders = {}
    for k, v in share_holdings.items():
        if isinstance(v, bool) or int(v) != v:
            raise ValidationError(f"shares for {k!r} must be a whole number")
        if int(v) > 0:
            holders[k] = int(v)
    if not holders:
        raise ValidationError("no shareholders to distribute rent to")
    total_shares = sum(holders.values())
    payouts = {k: (net * Decimal(v) / Decimal(total_shares)).quantize(CENT, rounding=ROUND_DOWN)
               for k, v in holders.items()}
    dust = net - sum(payouts.values(), Decimal(0))
    if dust:
        largest = sorted(holders, key=lambda k: (-holders[k], k))[0]
        payouts[largest] += dust
    return payouts

def per_share_rent(net_amount, total_shares: int) -> Decimal:
    if isinstance(total_shares, bool) or int(total_shares) != total_shares or int(total_shares) <= 0:
        raise ValidationError("total_shares must be a positive whole number")
    return require_non_negative(net_amount, "net_amount") / Decimal(int(total_shares))
