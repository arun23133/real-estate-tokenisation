"""Domain models. Money/shares use Decimal; shares are whole units.

A property is divided into ``total_shares`` fractional shares. The share
price is always derived (valuation / total_shares), never stored twice,
so a revaluation can never disagree with the quoted price.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
from decimal import Decimal
from enum import Enum
from .errors import ValidationError

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")
def require_id(value, field_name):
    if not isinstance(value, str) or not _ID.match(value.strip()):
        raise ValidationError(f"{field_name} must be 2-64 chars [A-Za-z0-9_-], got {value!r}")
    return value.strip()
def require_positive(value, field_name) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be numeric")
    try: d = Decimal(str(value))
    except Exception as exc: raise ValidationError(f"{field_name} must be numeric") from exc
    if d.is_nan() or d.is_infinite() or d <= 0:
        raise ValidationError(f"{field_name} must be > 0, got {value!r}")
    return d
def require_non_negative(value, field_name) -> Decimal:
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be numeric")
    try:
        d = value if isinstance(value, Decimal) else Decimal(str(value))
    except Exception as exc:
        raise ValidationError(f"{field_name} must be numeric") from exc
    if d.is_nan() or d.is_infinite() or d < 0:
        raise ValidationError(f"{field_name} must be >= 0, got {value!r}")
    return d
def require_int(value, field_name, lo, hi) -> int:
    try: i = int(value)
    except Exception as exc: raise ValidationError(f"{field_name} must be an integer") from exc
    if str(value).strip() not in (str(i), f"+{i}") and not isinstance(value, int):
        # reject 1.5-style inputs that int() would silently truncate
        try:
            if Decimal(str(value)) != i: raise ValidationError(f"{field_name} must be a whole number")
        except ValidationError: raise
        except Exception: pass
    if not (lo <= i <= hi): raise ValidationError(f"{field_name} must be {lo}..{hi}, got {value!r}")
    return i

class PropertyStatus(str, Enum):
    DRAFT = "draft"; OPEN = "open"; FUNDED = "funded"; PAUSED = "paused"; SOLD = "sold"
class KYCStatus(str, Enum):
    PENDING = "pending"; DOCUMENTS_SUBMITTED = "documents_submitted"; VERIFIED = "verified"
    REJECTED = "rejected"; EXPIRED = "expired"; SUSPENDED = "suspended"

@dataclass
class Property:
    property_id: str; name: str; city: str; country: str
    valuation: Decimal; total_shares: int; annual_rent: Decimal
    annual_expenses: Decimal = Decimal("0"); currency: str = "INR"
    status: PropertyStatus = PropertyStatus.OPEN
    min_investment_shares: int = 1; max_holding_percent: Decimal = Decimal("25")
    lockup_days: int = 90; occupancy_percent: Decimal = Decimal("100")
    valuation_history: list = field(default_factory=list)
    def __post_init__(self):
        require_id(self.property_id, "property_id")
        if not self.name.strip() or not self.city.strip() or not self.country.strip():
            raise ValidationError("name, city and country are required")
        self.valuation = require_positive(self.valuation, "valuation")
        self.total_shares = require_int(self.total_shares, "total_shares", 1, 10_000_000)
        self.annual_rent = require_non_negative(self.annual_rent, "annual_rent")
        self.annual_expenses = require_non_negative(self.annual_expenses, "annual_expenses")
        self.occupancy_percent = require_non_negative(self.occupancy_percent, "occupancy_percent")
        self.max_holding_percent = require_positive(self.max_holding_percent, "max_holding_percent")
        if self.occupancy_percent > Decimal(100):
            raise ValidationError("occupancy_percent must be 0..100")
        if self.max_holding_percent > Decimal(100):
            raise ValidationError("max_holding_percent must be (0,100]")
        self.min_investment_shares = require_int(self.min_investment_shares, "min_investment_shares", 1, self.total_shares)
        if not str(self.currency).strip():
            raise ValidationError("currency is required")
        self.lockup_days = require_int(self.lockup_days, "lockup_days", 0, 3650)
        if not self.valuation_history:
            self.valuation_history = [{"valuation": str(self.valuation), "note": "initial listing"}]
    @property
    def share_price(self) -> Decimal: return self.valuation / Decimal(self.total_shares)
    @property
    def net_annual_income(self) -> Decimal:
        return self.annual_rent * self.occupancy_percent / Decimal(100) - self.annual_expenses
    @property
    def gross_yield_percent(self) -> Decimal:
        return self.annual_rent / self.valuation * Decimal(100)
    @property
    def net_yield_percent(self) -> Decimal:
        return self.net_annual_income / self.valuation * Decimal(100)
    def to_dict(self):
        d = _clean(asdict(self))
        d.update(share_price=str(self.share_price), net_annual_income=str(self.net_annual_income),
                 gross_yield_percent=str(self.gross_yield_percent),
                 net_yield_percent=str(self.net_yield_percent))
        return d

@dataclass
class Investor:
    investor_id: str; name: str; country: str; email: str = ""
    kyc_status: KYCStatus = KYCStatus.PENDING
    accredited: bool = False; sanctions_flag: bool = False
    kyc_expires_on: str = ""  # ISO date, empty = not verified yet
    def __post_init__(self):
        require_id(self.investor_id, "investor_id")
        if not self.name.strip() or not self.country.strip():
            raise ValidationError("name and country are required")
        if self.email and "@" not in self.email:
            raise ValidationError("email looks invalid")
    def to_dict(self): return _clean(asdict(self))

@dataclass
class RentDistribution:
    distribution_id: str; property_id: str; period: str; gross_rent: Decimal
    expenses: Decimal; withholding_percent: Decimal; net_distributable: Decimal
    payouts: dict; created_at: str
    def to_dict(self):
        return {"distribution_id": self.distribution_id, "property_id": self.property_id,
                "period": self.period, "gross_rent": str(self.gross_rent),
                "expenses": str(self.expenses), "withholding_percent": str(self.withholding_percent),
                "net_distributable": str(self.net_distributable),
                "payouts": {k: str(v) for k, v in self.payouts.items()},
                "created_at": self.created_at}

def _clean(d):
    return {k: (str(v) if isinstance(v, Decimal) else v.value if isinstance(v, Enum) else v)
            for k, v in d.items()}
