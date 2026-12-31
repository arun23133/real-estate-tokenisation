"""DEMO DATA ONLY — illustrative property/investors, not a real offering.
Fractional real-estate shares are typically a regulated security; this demo
is not an offer to sell anything."""
from .platform import RealEstatePlatform

def seed_demo(platform: RealEstatePlatform | None = None) -> RealEstatePlatform:
    p = platform or RealEstatePlatform()
    p.list_property("prop-belagavi-01", "Laxmi Nagar Residences (demo)", "Belagavi", "IN",
                    "50000000", 10000, "3600000", "600000", "INR",
                    min_investment_shares=10, max_holding_percent="25", lockup_days=90)
    p.list_property("prop-pune-01", "Hinjewadi Office Suites (demo)", "Pune", "IN",
                    "120000000", 20000, "10800000", "1800000", "INR",
                    min_investment_shares=10, max_holding_percent="20", lockup_days=180)
    for inv, name, cash in [("investor-demo-1", "Demo Investor One", "2000000"),
                            ("investor-demo-2", "Demo Investor Two", "1500000")]:
        p.register_investor(inv, name, "IN"); p.verify_investor(inv); p.deposit_cash(inv, cash)
    p.buy_primary("prop-belagavi-01", "investor-demo-1", 200)   # 200 x ₹5,000
    p.buy_primary("prop-belagavi-01", "investor-demo-2", 100)
    p.distribute_rent("prop-belagavi-01", "2026-Q1", "900000", "150000", "10")
    return p
