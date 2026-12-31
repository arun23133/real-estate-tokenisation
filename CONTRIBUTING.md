# Contributing

Thanks for your interest in `real-estate-tokenisation`.

## Ground rules
- Python standard library only for runnable code (no new runtime dependencies).
- All money/quantity maths in `decimal.Decimal`; never float for balances.
- Solidity stays dependency-free and clearly marked unaudited/testnet-only.
- Demo data must stay labelled as demo data; never present it as real.
- Every behaviour change needs a test.

## Workflow
1. Fork and branch from `main`.
2. Run the suite: `python3 -m unittest discover -s tests -v`
3. Keep modules focused; validate inputs at the boundary and raise the typed
   errors in `real_estate/errors.py`.
4. Open a pull request describing the change and the test evidence.

## Reporting issues
Include the command/endpoint, input, expected vs actual output, and Python version.
