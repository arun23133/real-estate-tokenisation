"""Portfolio analytics: yield, cap-rate valuation, IRR, concentration.

IRR is solved by bisection on NPV (robust for the single-sign-change
cashflows typical of a property hold: outflow, rent inflows, exit inflow).
No numpy — stdlib Decimal/float only, with the float boundary documented.
"""
from __future__ import annotations
from decimal import Decimal
from .errors import ValidationError
from .models import require_positive, require_non_negative

def cap_rate_valuation(net_operating_income, cap_rate_percent) -> Decimal:
    noi = require_non_negative(net_operating_income, "net_operating_income")
    cap = require_positive(cap_rate_percent, "cap_rate_percent")
    return noi / (cap / Decimal(100))

def _signed(value, field_name) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be numeric")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
    except Exception as exc:
        raise ValidationError(f"{field_name} must be numeric") from exc
    if d.is_nan() or d.is_infinite():
        raise ValidationError(f"{field_name} must be finite")
    return d

def cash_on_cash_percent(annual_net_income, invested) -> Decimal:
    # Negative net income is real (loss-making property) and must not raise.
    return _signed(annual_net_income, "annual_net_income") \
        / require_positive(invested, "invested") * Decimal(100)

def projected_cashflows(invested, annual_net_rent_share, years, exit_value_share,
                        rent_growth_percent="0") -> list[Decimal]:
    """Year 0 outflow, years 1..n rent (growing), exit added in final year."""
    invested = require_positive(invested, "invested")
    rent = _signed(annual_net_rent_share, "annual_net_rent_share")
    exit_value = require_non_negative(exit_value_share, "exit_value_share")
    if isinstance(years, bool) or int(years) != years:
        raise ValidationError("years must be a whole number 1..50")
    years = int(years)
    if not (1 <= years <= 50): raise ValidationError("years must be 1..50")
    growth_pct = _signed(rent_growth_percent, "rent_growth_percent")
    if growth_pct <= Decimal(-100):
        raise ValidationError("rent_growth_percent must be greater than -100")
    growth = Decimal(1) + growth_pct / Decimal(100)
    flows = [-invested]
    for year in range(1, years + 1):
        flow = rent * (growth ** (year - 1))
        if year == years: flow += exit_value
        flows.append(flow)
    return flows

def npv(cashflows, discount_rate_percent) -> Decimal:
    rate = _signed(discount_rate_percent, "discount_rate_percent")
    if rate <= Decimal(-100):
        raise ValidationError("discount_rate_percent must be greater than -100")
    r = rate / Decimal(100)
    return sum((_signed(cf, "cashflow") / ((Decimal(1) + r) ** i) for i, cf in enumerate(cashflows)), Decimal(0))

def irr_percent(cashflows, lo=-90.0, hi=1000.0) -> Decimal:
    """Internal rate of return (%/period) via bisection. Raises if NPV does
    not change sign over the bracket (e.g. all-positive cashflows)."""
    flows = [float(_signed(cf, "cashflow")) for cf in cashflows]
    if len(flows) < 2: raise ValidationError("need at least 2 cashflows for IRR")
    def f(rate): return sum(cf / (1 + rate) ** i for i, cf in enumerate(flows))
    flo, fhi = f(lo / 100), f(hi / 100)
    if flo == 0: return Decimal(str(lo))
    if flo * fhi > 0:
        raise ValidationError("IRR undefined: NPV does not change sign (no break-even rate)")
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid / 100) * flo > 0: lo, flo = mid, f(mid / 100)
        else: hi = mid
    return Decimal(str(round((lo + hi) / 2, 6)))

def hhi_concentration(weights: dict[str, Decimal]) -> Decimal:
    """Herfindahl index 0..1 of portfolio weights (1 = single asset)."""
    weights = {k: require_non_negative(v, f"weight[{k}]") for k, v in weights.items()}
    total = sum(weights.values(), Decimal(0))
    if total <= 0: raise ValidationError("weights must sum to > 0")
    return sum(((w / total) ** 2 for w in weights.values()), Decimal(0))

def break_even_occupancy_percent(annual_expenses, annual_rent_at_full_occupancy) -> Decimal:
    rent = require_positive(annual_rent_at_full_occupancy, "annual_rent")
    return require_non_negative(annual_expenses, "annual_expenses") / rent * Decimal(100)
