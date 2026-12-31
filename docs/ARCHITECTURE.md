# Architecture & QA notes

## Layers
1. **Pure domain** (`models`, `kyc`, `rent`, `analytics`): no I/O, Decimal
   money, independently unit-tested. Share price/yields are derived
   properties, never stored, eliminating a whole class of inconsistency.
2. **Application service** (`platform.RealEstatePlatform`): owns state,
   locks around every mutation, cash ledger, audit writes, and cross-entity
   rules (whitelist both sides, lockup from acquisition date, holding cap,
   one rent distribution per period).
3. **Adapters** (`server`, `cli`, `web`): transport validation, typed-error
   to HTTP-status mapping, no stack-trace leakage.
4. **Contracts**: whitelist share token + epoch rent distributor mirroring
   the Python rules; documented snapshot limitation in `RentDistributor`.

## Key decisions
- **KYC as an explicit state machine** with a transition table — illegal
  transitions are unrepresentable through the API.
- **Rent order of operations** (gross → expenses → withholding → split) is
  fixed and documented; payouts quantise to 0.01 with dust to the largest
  holder so the distribution reconciles to the paisa.
- **IRR by bisection** on NPV: robust for single-sign-change property
  cashflows, raises a typed error when no break-even rate exists.
- **Whole shares** (decimals = 0 on-chain) match the Python model exactly.
- **In-memory state** behind the service interface is a deliberate scope
  line; persistence + auth are the first roadmap items.

## QA
- 51 unittest cases: trading guards, KYC transitions/eligibility, rent
  reconciliation, IRR vs known values and NPV-at-IRR ≈ 0, audit tamper
  detection, live HTTP API on an ephemeral port, CLI output.
- CI runs the suite on Python 3.10–3.12 plus a CLI smoke test.
- Solidity: all contracts compile cleanly with solc 0.8.26 (optimizer on,
  no errors/warnings). Compilation is not an audit and not a test suite —
  add Foundry tests and a third-party audit before any deployment.
