"""RealEstatePlatform — application service.

Primary issuance sells shares from the platform treasury holding; secondary
transfers move shares investor-to-investor under compliance rules (both
parties whitelisted, lockup, max-holding cap, property not paused/sold).
Every mutation is audit-logged (hash-chained) and thread-safe. State is
in-memory behind a small interface for a future DB-backed implementation.
Cash balances are tracked so rent payouts and purchase costs reconcile.
"""
from __future__ import annotations
import logging, threading
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from . import analytics, kyc
from .audit import AuditTrail
from .errors import (ComplianceError, ConflictError, InsufficientBalanceError,
                     NotFoundError, ValidationError)
from .models import (Investor, KYCStatus, Property, PropertyStatus,
                     RentDistribution, require_id, require_int, require_non_negative, require_positive)
from .rent import distributable, split_rent

log = logging.getLogger("real_estate.platform")
TREASURY = "treasury"

class RealEstatePlatform:
    def __init__(self):
        self.properties: dict[str, Property] = {}
        self.investors: dict[str, Investor] = {}
        self.holdings: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.cash: dict[str, Decimal] = defaultdict(Decimal)
        self.acquired_on: dict[tuple[str, str], str] = {}  # (property, investor) -> ISO date
        self.distributions: dict[str, RentDistribution] = {}
        self.audit = AuditTrail(); self._lock = threading.RLock(); self._seq = 0

    def _next_id(self, prefix): self._seq += 1; return f"{prefix}-{self._seq:06d}"

    # ---- properties -----------------------------------------------------
    def list_property(self, property_id, name, city, country, valuation, total_shares,
                      annual_rent, annual_expenses="0", currency="INR",
                      min_investment_shares=1, max_holding_percent="25", lockup_days=90,
                      occupancy_percent="100") -> Property:
        with self._lock:
            if property_id in self.properties: raise ConflictError(f"property {property_id!r} exists")
            prop = Property(property_id, name, city, country, require_positive(valuation, "valuation"),
                            total_shares, require_non_negative(annual_rent, "annual_rent"),
                            require_non_negative(annual_expenses, "annual_expenses"),
                            currency, min_investment_shares=min_investment_shares,
                            max_holding_percent=require_positive(max_holding_percent, "max_holding_percent"),
                            lockup_days=lockup_days,
                            occupancy_percent=require_non_negative(occupancy_percent, "occupancy_percent"))
            self.properties[property_id] = prop
            self.holdings[property_id][TREASURY] = prop.total_shares
            self.audit.append("platform", "property.listed", property_id,
                              f"{name} valuation {valuation} shares {total_shares}")
            return prop

    def get_property(self, property_id) -> Property:
        try: return self.properties[property_id]
        except KeyError as exc: raise NotFoundError(f"property {property_id!r} not found") from exc

    def revalue(self, property_id, new_valuation, note="revaluation") -> Property:
        with self._lock:
            prop = self.get_property(property_id)
            prop.valuation = require_positive(new_valuation, "new_valuation")
            prop.valuation_history.append({"valuation": str(prop.valuation), "note": note,
                                           "at": datetime.now(timezone.utc).isoformat()})
            self.audit.append("platform", "property.revalued", property_id, str(prop.valuation))
            return prop

    def set_property_status(self, property_id, status: str) -> Property:
        with self._lock:
            prop = self.get_property(property_id)
            try: prop.status = PropertyStatus(status)
            except ValueError as exc: raise ValidationError(f"unknown status {status!r}") from exc
            self.audit.append("platform", "property.status", property_id, status); return prop

    # ---- investors / KYC --------------------------------------------------
    def register_investor(self, investor_id, name, country, email="", accredited=False) -> Investor:
        with self._lock:
            if investor_id in self.investors: raise ConflictError(f"investor {investor_id!r} exists")
            inv = Investor(investor_id, name, country, email, accredited=bool(accredited))
            self.investors[investor_id] = inv
            self.audit.append(investor_id, "investor.registered", investor_id, country); return inv

    def get_investor(self, investor_id) -> Investor:
        try: return self.investors[investor_id]
        except KeyError as exc: raise NotFoundError(f"investor {investor_id!r} not found") from exc

    def kyc_transition(self, investor_id, target: str, expires_on="") -> Investor:
        with self._lock:
            inv = self.get_investor(investor_id)
            try: target_status = KYCStatus(target)
            except ValueError as exc: raise ValidationError(f"unknown KYC status {target!r}") from exc
            kyc.transition(inv, target_status, expires_on)
            self.audit.append("compliance", f"kyc.{target}", investor_id); return inv

    def verify_investor(self, investor_id, expires_on="2099-12-31") -> Investor:
        """Convenience: pending -> documents -> verified (still via the machine)."""
        inv = self.get_investor(investor_id)
        if inv.kyc_status == KYCStatus.PENDING:
            self.kyc_transition(investor_id, "documents_submitted")
        return self.kyc_transition(investor_id, "verified", expires_on)

    def deposit_cash(self, investor_id, amount) -> Decimal:
        with self._lock:
            self.get_investor(investor_id)
            self.cash[investor_id] += require_positive(amount, "amount")
            self.audit.append(investor_id, "cash.deposited", investor_id, str(amount))
            return self.cash[investor_id]

    # ---- trading ----------------------------------------------------------
    def _check_investor_eligible(self, investor_id, today=None):
        violations = kyc.eligibility_violations(self.get_investor(investor_id), today)
        if violations: raise ComplianceError("; ".join(violations))

    def _check_holding_cap(self, prop: Property, investor_id, additional_shares: int):
        held = self.holdings[prop.property_id][investor_id] + additional_shares
        cap = Decimal(prop.total_shares) * prop.max_holding_percent / Decimal(100)
        if Decimal(held) > cap:
            raise ComplianceError(f"holding cap: {held} shares would exceed "
                                  f"{prop.max_holding_percent}% of {prop.total_shares}")

    def buy_primary(self, property_id, investor_id, shares, today=None) -> dict:
        with self._lock:
            prop = self.get_property(property_id)
            shares = require_int(shares, "shares", 1, prop.total_shares)
            if prop.status != PropertyStatus.OPEN:
                raise ComplianceError(f"property is {prop.status.value}, not open for primary sale")
            if shares < prop.min_investment_shares:
                raise ValidationError(f"minimum investment is {prop.min_investment_shares} shares")
            self._check_investor_eligible(investor_id, today)
            self._check_holding_cap(prop, investor_id, shares)
            if self.holdings[property_id][TREASURY] < shares:
                raise InsufficientBalanceError("not enough shares left in primary issuance")
            cost = prop.share_price * Decimal(shares)
            if self.cash[investor_id] < cost:
                raise InsufficientBalanceError(f"need {cost} {prop.currency}, cash balance {self.cash[investor_id]}")
            self.cash[investor_id] -= cost; self.cash[TREASURY] += cost
            self.holdings[property_id][TREASURY] -= shares
            self.holdings[property_id][investor_id] += shares
            # Conservative lot model: a new purchase restarts the lockup clock
            # for the whole holding, so freshly bought shares can never be
            # flipped immediately under an old acquisition date.
            self.acquired_on[(property_id, investor_id)] = today or date.today().isoformat()
            if self.holdings[property_id][TREASURY] == 0: prop.status = PropertyStatus.FUNDED
            self.audit.append(investor_id, "shares.bought_primary", property_id, f"{shares} @ {prop.share_price}")
            return {"property_id": property_id, "investor_id": investor_id, "shares": shares,
                    "share_price": str(prop.share_price), "cost": str(cost), "currency": prop.currency}

    def transfer_shares(self, property_id, sender, recipient, shares, price_per_share=None,
                        today=None) -> dict:
        """Secondary transfer with full rule checks; optional cash settlement."""
        with self._lock:
            prop = self.get_property(property_id)
            shares = require_int(shares, "shares", 1, prop.total_shares)
            if sender == recipient: raise ValidationError("sender and recipient must differ")
            if prop.status in (PropertyStatus.PAUSED, PropertyStatus.SOLD):
                raise ComplianceError(f"transfers blocked: property is {prop.status.value}")
            self._check_investor_eligible(sender, today)
            self._check_investor_eligible(recipient, today)
            acquired = self.acquired_on.get((property_id, sender))
            today_d = date.fromisoformat(today) if today else date.today()
            if acquired and prop.lockup_days:
                unlock = date.fromisoformat(acquired) + timedelta(days=prop.lockup_days)
                if today_d < unlock:
                    raise ComplianceError(f"lockup: shares unlock on {unlock.isoformat()}")
            if self.holdings[property_id][sender] < shares:
                raise InsufficientBalanceError(f"{sender} holds {self.holdings[property_id][sender]} shares")
            self._check_holding_cap(prop, recipient, shares)
            price = require_positive(price_per_share, "price_per_share") \
                if price_per_share is not None else prop.share_price
            cost = price * Decimal(shares)
            if self.cash[recipient] < cost:
                raise InsufficientBalanceError(f"recipient needs {cost}, has {self.cash[recipient]}")
            self.cash[recipient] -= cost; self.cash[sender] += cost
            self.holdings[property_id][sender] -= shares
            self.holdings[property_id][recipient] += shares
            self.acquired_on[(property_id, recipient)] = today_d.isoformat()  # see buy_primary lot note
            self.audit.append(sender, "shares.transferred", property_id, f"{shares} -> {recipient} @ {price}")
            return {"property_id": property_id, "from": sender, "to": recipient, "shares": shares,
                    "price_per_share": str(price), "cost": str(cost)}

    # ---- rent -------------------------------------------------------------
    def distribute_rent(self, property_id, period, gross_rent, expenses="0",
                        withholding_percent="10") -> RentDistribution:
        with self._lock:
            prop = self.get_property(property_id)
            if not isinstance(period, str) or not period.strip():
                raise ValidationError("period is required (e.g. 2026-Q1)")
            if any(d.property_id == property_id and d.period == period for d in self.distributions.values()):
                raise ConflictError(f"rent already distributed for {property_id} period {period}")
            net, withholding = distributable(gross_rent, expenses, withholding_percent)
            # Rent is pro-rata over ALL shares. Unsold treasury shares earn
            # their share for the issuer; paying 100% of rent to holders of
            # e.g. 3% of shares would massively overstate investor yield.
            holders = {k: v for k, v in self.holdings[property_id].items() if v > 0}
            if not any(k != TREASURY for k in holders):
                raise ValidationError("no investor shareholders to distribute rent to")
            payouts = split_rent(net, holders)
            for investor_id, amount in payouts.items(): self.cash[investor_id] += amount
            dist = RentDistribution(self._next_id("RENT"), property_id, period,
                                    require_non_negative(gross_rent, "gross_rent"),
                                    require_non_negative(expenses, "expenses"),
                                    require_non_negative(withholding_percent, "withholding_percent"),
                                    net, payouts,
                                    datetime.now(timezone.utc).isoformat())
            self.distributions[dist.distribution_id] = dist
            self.audit.append("platform", "rent.distributed", property_id,
                              f"{period} net {net} withholding {withholding}")
            return dist

    # ---- reporting ----------------------------------------------------------
    def portfolio(self, investor_id) -> dict:
        self.get_investor(investor_id)
        rows, total_value, total_income, weights = [], Decimal(0), Decimal(0), {}
        for prop in self.properties.values():
            shares = self.holdings[prop.property_id].get(investor_id, 0)
            if not shares: continue
            value = prop.share_price * Decimal(shares)
            income = prop.net_annual_income * Decimal(shares) / Decimal(prop.total_shares)
            total_value += value; total_income += income; weights[prop.property_id] = value
            rows.append({"property_id": prop.property_id, "name": prop.name, "city": prop.city,
                         "shares": shares, "ownership_percent": str(Decimal(shares) / Decimal(prop.total_shares) * 100),
                         "value": str(value), "share_price": str(prop.share_price),
                         "expected_net_annual_income": str(income),
                         "net_yield_percent": str(prop.net_yield_percent), "currency": prop.currency})
        return {"investor_id": investor_id, "cash": str(self.cash[investor_id]), "holdings": rows,
                "total_value": str(total_value), "expected_net_annual_income": str(total_income),
                "blended_net_yield_percent": str(total_income / total_value * 100) if total_value else "0",
                "hhi_concentration": str(analytics.hhi_concentration(weights)) if weights else "0"}

    def property_analytics(self, property_id, hold_years=5, exit_valuation=None,
                           rent_growth_percent="5") -> dict:
        prop = self.get_property(property_id)
        exit_value = require_non_negative(exit_valuation, "exit_valuation") \
            if exit_valuation is not None else prop.valuation
        flows = analytics.projected_cashflows(prop.valuation, prop.net_annual_income,
                                              hold_years, exit_value, rent_growth_percent)
        result = {"property_id": property_id, "share_price": str(prop.share_price),
                  "gross_yield_percent": str(prop.gross_yield_percent),
                  "net_yield_percent": str(prop.net_yield_percent),
                  "break_even_occupancy_percent": str(analytics.break_even_occupancy_percent(
                      prop.annual_expenses, prop.annual_rent)) if prop.annual_rent else None,
                  "shares_sold": prop.total_shares - self.holdings[property_id][TREASURY],
                  "shares_remaining": self.holdings[property_id][TREASURY],
                  "projected_cashflows_whole_property": [str(f) for f in flows]}
        try: result["projected_irr_percent"] = str(analytics.irr_percent(flows))
        except ValidationError as exc: result["projected_irr_percent"] = None; result["irr_note"] = str(exc)
        return result

    def stats(self) -> dict:
        return {"properties": len(self.properties), "investors": len(self.investors),
                "verified_investors": sum(1 for i in self.investors.values()
                                          if i.kyc_status == KYCStatus.VERIFIED),
                "distributions": len(self.distributions),
                "total_valuation": str(sum((p.valuation for p in self.properties.values()), Decimal(0))),
                "audit_entries": len(self.audit.entries), "audit_head": self.audit.head_hash,
                "audit_valid": self.audit.verify()}
