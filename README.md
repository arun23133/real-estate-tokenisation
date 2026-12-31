# Real Estate Tokenisation

A **fractional real-estate investment platform**: property listing and
valuation, fractional shares, a KYC/whitelist state machine, primary issuance
and rule-checked secondary transfers (lockup, holding cap, whitelist), rent
distribution with expenses and withholding tax, and portfolio analytics
(gross/net yield, cap-rate valuation, IRR, concentration) — as a tested
Python application (stdlib only), a REST API with a web demo UI, a CLI, and
dependency-free Solidity contracts.

> ⚠️ **Unaudited, testnet / educational use only.** The Solidity contracts
> have not been security-audited and must not represent real property or
> investor funds. Fractional real-estate shares are typically a regulated
> security — this demo is not an offering and not investment advice. All
> example data is labelled demo data; no real properties, investors or
> returns are claimed.

## Why this exists

Fractional property platforms live or die on compliance and reconciliation:
only verified investors may hold shares, transfers must respect lockups and
concentration caps, and rent must split to the last paisa. This project
encodes those rules as executable, tested logic:

- **KYC state machine** — `pending → documents_submitted → verified/rejected`,
  with expiry, suspension and re-application paths; illegal jumps raise.
  Eligibility also checks expiry date, sanctions flag and blocked jurisdictions.
- **Transfer rules** — both parties whitelisted, lockup enforced from
  acquisition date, per-investor holding cap, paused/sold properties blocked,
  cash settlement reconciled both sides.
- **Rent maths with an explicit order of operations** — gross → expenses →
  withholding % → pro-rata payouts quantised to 0.01, dust to the largest
  holder so payouts sum *exactly*; double distribution per period is blocked.
  Rent is split over **all** shares: unsold treasury shares earn the
  issuer's share, so holders of 3% of shares receive 3% of rent, not 100%.
- **Derived pricing** — share price is always `valuation / total_shares`,
  never stored twice, so revaluations can't disagree with quotes.
- **Analytics** — gross/net yield, break-even occupancy, cap-rate valuation,
  cash-on-cash, projected cashflows with rent growth, IRR by bisection,
  HHI concentration, blended portfolio yield.
- **Tamper-evident audit trail** — hash-chained record of every mutation.

## Features

**Python (stdlib only, Python 3.10+)**
- `real_estate/platform.py` — thread-safe application service: listings,
  revaluation history, investors/KYC, cash ledger, primary sales, secondary
  transfers, rent distribution, portfolio & property analytics.
- `real_estate/kyc.py` — whitelist state machine + eligibility violations.
- `real_estate/rent.py` — distributable-rent and pro-rata split maths.
- `real_estate/analytics.py` — yield, cap-rate, NPV/IRR, cashflow projection, HHI.
- `real_estate/audit.py` — append-only SHA-256 hash-chained audit trail.
- `real_estate/server.py` — REST API (`http.server`) + web demo UI, typed
  JSON errors mapped to HTTP status codes.
- `real_estate/cli.py` — `demo`, `analyse`, `portfolio`, `serve`.

**Solidity (`^0.8.20`, no external dependencies)**
- `contracts/PropertyToken.sol` — whole-share, whitelist-only token:
  batch whitelisting, holding cap, lockup, freeze, pause, compliance-officer
  role, `canTransfer` reason codes for UIs, logged forced transfer
  (court-order/lost-wallet recovery), two-step ownership.
- `contracts/RentDistributor.sol` — epoch-based pro-rata rent claims in a
  payout token, claim deadline, unclaimed reclaim, pause, reentrancy guard.
  Known limitation documented in-contract: claims use balance at claim time
  vs the epoch supply snapshot, so production needs snapshots/merkle claims.

## Architecture

```
web/index.html ──► server.py (REST, validation, error mapping)
cli.py ──────────► platform.py (application service, locks, audit writes)
                        ├── models.py    domain types + derived pricing
                        ├── kyc.py       state machine + eligibility (pure)
                        ├── rent.py      distribution maths (pure, Decimal)
                        ├── analytics.py yield / IRR / HHI (pure)
                        └── audit.py     hash-chained trail
contracts/*.sol — on-chain mirror of share/rent semantics
```

Design choices: pure rule/maths modules are independently testable; state
sits behind the platform service so in-memory dicts can be swapped for
Postgres; typed errors carry HTTP status; all money is `Decimal`.
See `docs/ARCHITECTURE.md`.

## Quickstart

```bash
git clone https://github.com/arun23133/real-estate-tokenisation.git
cd real-estate-tokenisation
python3 -m real_estate.cli demo
python3 -m real_estate.cli analyse --property prop-belagavi-01 --years 5 --exit-valuation 65000000
python3 -m real_estate.cli portfolio --investor investor-demo-1
python3 examples/demo.py
python3 -m unittest discover -s tests -v
python3 -m real_estate.cli serve          # API + UI on http://127.0.0.1:8766
# or: docker build -t real-estate . && docker run -p 8766:8766 real-estate
```

Real output (demo data):

```json
$ python3 -m real_estate.cli analyse --exit-valuation 65000000
{
  "property_id": "prop-belagavi-01",
  "share_price": "5000",
  "gross_yield_percent": "7.200",
  "net_yield_percent": "6.00",
  "break_even_occupancy_percent": "16.66666666666666666666666667",
  "shares_sold": 300,
  "shares_remaining": 9700,
  "projected_cashflows_whole_property": [
    "-50000000", "3000000", "3150000.00", "3307500.0000",
    "3472875.000000", "68646518.75000000"
  ],
  "projected_irr_percent": "11.345856"
}
```

The demo lists two properties (Belagavi residences, Pune office suites —
both demo), onboards two KYC-verified demo investors, sells fractional
shares at ₹5,000/share and distributes a quarter's rent after expenses and
10% withholding.

## API sketch

`GET /api/health|stats|properties|properties/{id}|properties/{id}/analytics|portfolio/{id}|audit` ·
`POST /api/properties`, `POST /api/investors`, `POST /api/investors/{id}/kyc`,
`POST /api/investors/{id}/deposit`, `POST /api/buy`, `POST /api/transfer`,
`POST /api/rent`

## Honest positioning & limitations

Built to production *engineering* standards (typed errors, Decimal money,
concurrency locks, audit chain, 51 tests, CI, Docker) — but it is a
reference implementation, not a live investment platform: state is
in-memory, there is no authn/z, no payment rails, no real KYC provider, no
legal structure (SPV/trust) behind the shares, and the contracts are
unaudited. Production would need all of those plus securities-law advice
for the target jurisdiction. Those are roadmap items, not hidden gaps.

## Roadmap

- Postgres persistence; JWT auth with investor/admin/compliance roles
- Real KYC provider + document storage; secondary-market order book
- Snapshot/merkle rent claims on-chain; Foundry tests; contract audit
- Tax reporting exports (withholding certificates, capital-gains lots)

## Tests

51 tests (`tests/`): platform flows and guards, KYC machine, analytics/IRR,
rent reconciliation, audit tamper-detection, REST API and CLI.

Contracts compile cleanly with solc 0.8.26 (optimizer enabled); that is
not an audit — see the warning at the top.

## License

MIT — see `LICENSE`. Contributions welcome, see `CONTRIBUTING.md`.
