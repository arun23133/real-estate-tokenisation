import unittest
from decimal import Decimal
from real_estate.platform import RealEstatePlatform
from real_estate.demo_data import seed_demo
from real_estate.errors import *

def make():
    p = RealEstatePlatform()
    p.list_property("prop1", "Demo Heights", "Belagavi", "IN", "10000000", 1000,
                    "720000", "120000", "INR", min_investment_shares=5,
                    max_holding_percent="25", lockup_days=90)
    for inv in ("alice", "bob"):
        p.register_investor(inv, inv.title(), "IN"); p.verify_investor(inv); p.deposit_cash(inv, "5000000")
    return p

class TestPlatform(unittest.TestCase):
    def test_share_price_derived(self):
        self.assertEqual(make().get_property("prop1").share_price, Decimal("10000"))
    def test_yields(self):
        prop = make().get_property("prop1")
        self.assertEqual(prop.gross_yield_percent, Decimal("7.2"))
        self.assertEqual(prop.net_yield_percent, Decimal("6.0"))
    def test_buy_primary(self):
        p = make(); out = p.buy_primary("prop1", "alice", 10)
        self.assertEqual(out["cost"], "100000"); self.assertEqual(p.holdings["prop1"]["alice"], 10)
    def test_buy_below_minimum(self):
        with self.assertRaises(ValidationError): make().buy_primary("prop1", "alice", 2)
    def test_buy_unverified_blocked(self):
        p = make(); p.register_investor("carol", "Carol", "IN"); p.deposit_cash("carol", "999999")
        with self.assertRaises(ComplianceError): p.buy_primary("prop1", "carol", 10)
    def test_holding_cap(self):
        with self.assertRaises(ComplianceError): make().buy_primary("prop1", "alice", 300)  # >25%
    def test_insufficient_cash(self):
        p = make(); p.register_investor("dave", "Dave", "IN"); p.verify_investor("dave")
        with self.assertRaises(InsufficientBalanceError): p.buy_primary("prop1", "dave", 10)
    def test_fractional_shares_rejected(self):
        with self.assertRaises(ValidationError): make().buy_primary("prop1", "alice", "1.5")
    def test_transfer_after_lockup(self):
        p = make(); p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        out = p.transfer_shares("prop1", "alice", "bob", 20, today="2026-06-01")
        self.assertEqual(out["cost"], "200000.00") if False else self.assertEqual(Decimal(out["cost"]), Decimal("200000"))
        self.assertEqual(p.holdings["prop1"]["bob"], 20)
    def test_transfer_during_lockup_blocked(self):
        p = make(); p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        with self.assertRaises(ComplianceError):
            p.transfer_shares("prop1", "alice", "bob", 10, today="2026-02-01")
    def test_transfer_to_unverified_blocked(self):
        p = make(); p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        p.register_investor("erin", "Erin", "IN"); p.deposit_cash("erin", "9999999")
        with self.assertRaises(ComplianceError):
            p.transfer_shares("prop1", "alice", "erin", 10, today="2026-06-01")
    def test_paused_property_blocks_transfer(self):
        p = make(); p.buy_primary("prop1", "alice", 50, today="2026-01-01")
        p.set_property_status("prop1", "paused")
        with self.assertRaises(ComplianceError):
            p.transfer_shares("prop1", "alice", "bob", 10, today="2026-06-01")
    def test_rent_distribution_with_withholding(self):
        p = make(); p.buy_primary("prop1", "alice", 200); p.buy_primary("prop1", "bob", 100)
        dist = p.distribute_rent("prop1", "2026-Q1", "180000", "30000", "10")
        self.assertEqual(dist.net_distributable, Decimal("135000.00"))
        self.assertEqual(sum(dist.payouts.values()), dist.net_distributable)
        # Alice holds 200/1000 shares = 20% of rent; treasury (700 unsold)
        # earns the issuer share. Paying her 2/3 would overstate yield.
        self.assertEqual(dist.payouts["alice"], Decimal("27000.00"))
        self.assertEqual(dist.payouts["bob"], Decimal("13500.00"))
        self.assertEqual(dist.payouts["treasury"], Decimal("94500.00"))
    def test_rent_double_distribution_guard(self):
        p = make(); p.buy_primary("prop1", "alice", 10)
        p.distribute_rent("prop1", "2026-Q1", "10000")
        with self.assertRaises(ConflictError): p.distribute_rent("prop1", "2026-Q1", "10000")
    def test_revaluation_updates_share_price_and_history(self):
        p = make(); p.revalue("prop1", "12000000", "annual appraisal")
        self.assertEqual(p.get_property("prop1").share_price, Decimal("12000"))
        self.assertEqual(len(p.get_property("prop1").valuation_history), 2)
    def test_portfolio(self):
        p = seed_demo(); pf = p.portfolio("investor-demo-1")
        self.assertEqual(pf["holdings"][0]["shares"], 200)
        self.assertEqual(Decimal(pf["total_value"]), Decimal("1000000"))
        self.assertEqual(Decimal(pf["hhi_concentration"]), Decimal("1"))
    def test_analytics_irr_present(self):
        a = seed_demo().property_analytics("prop-belagavi-01", 5, "65000000")
        self.assertIsNotNone(a["projected_irr_percent"])
        self.assertGreater(Decimal(a["projected_irr_percent"]), Decimal(0))
    def test_duplicate_property_and_investor(self):
        p = make()
        with self.assertRaises(ConflictError):
            p.list_property("prop1", "X", "Y", "IN", "100", 10, "10")
        with self.assertRaises(ConflictError): p.register_investor("alice", "Alice", "IN")
    def test_not_found(self):
        with self.assertRaises(NotFoundError): make().get_property("nope")
    def test_demo_stats_audit_valid(self):
        s = seed_demo().stats(); self.assertTrue(s["audit_valid"]); self.assertEqual(s["properties"], 2)
if __name__ == "__main__": unittest.main()
