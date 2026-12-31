import unittest
from decimal import Decimal
from real_estate import kyc, analytics
from real_estate.models import Investor, KYCStatus
from real_estate.rent import distributable, split_rent, per_share_rent
from real_estate.audit import AuditTrail
from real_estate.errors import ComplianceError, ValidationError

def investor(status=KYCStatus.PENDING, **kw):
    inv = Investor("inv1", "Test", kw.pop("country", "IN"), **kw); inv.kyc_status = status; return inv

class TestKYC(unittest.TestCase):
    def test_happy_path(self):
        inv = investor(); kyc.transition(inv, KYCStatus.DOCUMENTS_SUBMITTED)
        kyc.transition(inv, KYCStatus.VERIFIED, "2030-01-01")
        self.assertTrue(kyc.is_whitelisted(inv, today="2026-01-01"))
    def test_cannot_skip_documents(self):
        with self.assertRaises(ComplianceError): kyc.transition(investor(), KYCStatus.VERIFIED)
    def test_rejected_can_reapply(self):
        inv = investor(KYCStatus.REJECTED); kyc.transition(inv, KYCStatus.PENDING)
        self.assertEqual(inv.kyc_status, KYCStatus.PENDING)
    def test_expired_kyc_not_whitelisted(self):
        inv = investor(KYCStatus.VERIFIED); inv.kyc_expires_on = "2025-01-01"
        self.assertFalse(kyc.is_whitelisted(inv, today="2026-01-01"))
        self.assertIn("expired", kyc.eligibility_violations(inv, "2026-01-01")[0])
    def test_sanctions_and_blocked_country(self):
        self.assertFalse(kyc.is_whitelisted(investor(KYCStatus.VERIFIED, sanctions_flag=True)))
        self.assertFalse(kyc.is_whitelisted(investor(KYCStatus.VERIFIED, country="KP")))
    def test_suspended_not_whitelisted(self):
        self.assertFalse(kyc.is_whitelisted(investor(KYCStatus.SUSPENDED)))

class TestAnalytics(unittest.TestCase):
    def test_cap_rate_valuation(self):
        self.assertEqual(analytics.cap_rate_valuation("600000", "6"), Decimal("10000000"))
    def test_cash_on_cash(self):
        self.assertEqual(analytics.cash_on_cash_percent("60000", "1000000"), Decimal("6.0"))
    def test_irr_known_case(self):
        # -100, +110 after 1 year => 10%
        self.assertAlmostEqual(float(analytics.irr_percent([Decimal(-100), Decimal(110)])), 10.0, places=4)
    def test_irr_undefined_all_positive(self):
        with self.assertRaises(ValidationError): analytics.irr_percent([Decimal(100), Decimal(110)])
    def test_npv_at_irr_is_zero(self):
        flows = analytics.projected_cashflows("1000000", "60000", 5, "1300000", "5")
        irr = analytics.irr_percent(flows)
        self.assertAlmostEqual(float(analytics.npv(flows, irr)), 0.0, delta=1.0)
    def test_projected_cashflows_shape(self):
        flows = analytics.projected_cashflows("1000", "100", 3, "1100", "10")
        self.assertEqual(flows[0], Decimal("-1000")); self.assertEqual(len(flows), 4)
        self.assertEqual(flows[-1], Decimal("121") + Decimal("1100"))
    def test_hhi(self):
        self.assertEqual(analytics.hhi_concentration({"a": Decimal(50), "b": Decimal(50)}), Decimal("0.50"))
    def test_break_even_occupancy(self):
        self.assertEqual(analytics.break_even_occupancy_percent("120000", "720000"),
                         Decimal("16.66666666666666666666666667"))

class TestRent(unittest.TestCase):
    def test_distributable_order_of_operations(self):
        net, withholding = distributable("900000", "150000", "10")
        self.assertEqual((net, withholding), (Decimal("675000.00"), Decimal("75000.00")))
    def test_expenses_exceeding_rent_rejected(self):
        with self.assertRaises(ValidationError): distributable("100", "200", "10")
    def test_split_sums_exactly(self):
        payouts = split_rent(Decimal("100.00"), {"a": 1, "b": 1, "c": 1})
        self.assertEqual(sum(payouts.values()), Decimal("100.00"))
    def test_split_pro_rata(self):
        payouts = split_rent(Decimal("675000"), {"a": 200, "b": 100})
        self.assertEqual(payouts["a"], Decimal("450000.00"))
    def test_per_share_rent(self):
        self.assertEqual(per_share_rent("675000", 300), Decimal("2250"))
    def test_audit_chain_and_tamper(self):
        a = AuditTrail(); a.append("x", "buy", "prop1"); a.append("y", "rent", "prop1")
        self.assertTrue(a.verify())
        object.__setattr__(a._entries[1], "details", "forged"); self.assertFalse(a.verify())
if __name__ == "__main__": unittest.main()
