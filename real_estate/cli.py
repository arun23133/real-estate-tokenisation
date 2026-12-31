"""CLI: demo | analyse | portfolio | serve.  python3 -m real_estate.cli demo"""
from __future__ import annotations
import argparse, json, sys
from .demo_data import seed_demo
from .errors import RealEstateError

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="real-estate", description="Fractional real-estate platform (demo)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="run the labelled demo scenario end-to-end")
    a = sub.add_parser("analyse", help="yield/IRR analytics for a demo property")
    a.add_argument("--property", default="prop-belagavi-01"); a.add_argument("--years", type=int, default=5)
    a.add_argument("--exit-valuation", default=None)
    pf = sub.add_parser("portfolio", help="demo investor portfolio")
    pf.add_argument("--investor", default="investor-demo-1")
    s = sub.add_parser("serve", help="start REST API + web demo")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8766)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "demo":
            p = seed_demo()
            print("DEMO DATA — illustrative only, not a real offering or investment advice")
            print(json.dumps({"stats": p.stats(),
                              "properties": [x.to_dict() for x in p.properties.values()],
                              "portfolio_investor_demo_1": p.portfolio("investor-demo-1"),
                              "distributions": [d.to_dict() for d in p.distributions.values()]}, indent=2))
        elif args.cmd == "analyse":
            print(json.dumps(seed_demo().property_analytics(args.property, args.years,
                                                            args.exit_valuation), indent=2))
        elif args.cmd == "portfolio":
            print(json.dumps(seed_demo().portfolio(args.investor), indent=2))
        elif args.cmd == "serve":
            from .server import serve; serve(args.host, args.port)
    except RealEstateError as exc:
        print(f"error [{exc.code}]: {exc}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
