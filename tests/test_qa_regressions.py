import unittest
from decimal import Decimal
from real_estate.analytics import cash_on_cash_percent, projected_cashflows
from real_estate.errors import ValidationError
from real_estate.platform import RealEstatePlatform

def make():
    p = RealEstatePlatform()
    p.list_property("prop1", "Demo", "Belagavi", "IN", "10000000", 1000,
                    "720000", "120000", "INR", min_investment_shares=5,
                    max_holding_percent="25", lockup_days=90)
    for inv in ("alice", "bob"):
        p.register_investor(inv, inv.title(), "IN"); p.verify_investor(inv); p.deposit_cash(inv, "5000000")
    return p

class TestQARegressions(unittest.TestCase):
    def test_rent_pro_rata_over_all_shares(self):
        p = make(); p.buy_primary("prop1", "alice", 100)  # 10% of shares
        dist = p.distribute_rent("prop1", "2026-Q1", "100000", "0", "0")
        self.assertEqual(dist.payouts["alice"], Decimal("10000.00"))
        self.assertEqual(dist.payouts["treasury"], Decimal("90000.00"))
    def test_new_purchase_restarts_lockup(self):
        p = make()
        p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        p.buy_primary("prop1", "alice", 10, today="2026-06-01")
        with self.assertRaises(Exception):
            p.transfer_shares("prop1", "alice", "bob", 10, today="2026-06-15")
    def test_zero_transfer_price_rejected(self):
        p = make(); p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        with self.assertRaises(ValidationError):
            p.transfer_shares("prop1", "alice", "bob", 10, price_per_share=0, today="2026-06-01")
    def test_negative_income_analytics(self):
        self.assertLess(cash_on_cash_percent("-5000", "100000"), 0)
        flows = projected_cashflows("100000", "-5000", 3, "90000")
        self.assertEqual(len(flows), 4)
if __name__ == "__main__":
    unittest.main()
