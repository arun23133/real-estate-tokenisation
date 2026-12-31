"""End-to-end demo with DEMO DATA ONLY (not a real offering).
Run from repo root:  python3 examples/demo.py
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from real_estate.demo_data import seed_demo

if __name__ == "__main__":
    platform = seed_demo()
    print("DEMO DATA — illustrative only, not investment advice")
    print(json.dumps(platform.stats(), indent=2))
    print("Analytics:", json.dumps(platform.property_analytics(
        "prop-belagavi-01", 5, "65000000"), indent=2))
    print("Portfolio:", json.dumps(platform.portfolio("investor-demo-1"), indent=2))
