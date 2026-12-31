"""KYC / whitelist state machine.

Legal transitions are explicit; anything else raises ComplianceError so an
investor can never jump pending -> verified without documents, and a
suspended investor cannot be silently re-verified.
  pending -> documents_submitted -> verified | rejected
  rejected -> pending (re-apply)     verified -> expired | suspended
  expired -> documents_submitted     suspended -> verified (admin review)
Eligibility is checked separately from status: expiry date, sanctions flag
and blocked jurisdictions all gate investing even for "verified" investors.
This is a demo rule-set, not a KYC provider integration.
"""
from __future__ import annotations
from datetime import date
from .errors import ComplianceError
from .models import Investor, KYCStatus

TRANSITIONS: dict[KYCStatus, set[KYCStatus]] = {
    KYCStatus.PENDING: {KYCStatus.DOCUMENTS_SUBMITTED},
    KYCStatus.DOCUMENTS_SUBMITTED: {KYCStatus.VERIFIED, KYCStatus.REJECTED},
    KYCStatus.REJECTED: {KYCStatus.PENDING},
    KYCStatus.VERIFIED: {KYCStatus.EXPIRED, KYCStatus.SUSPENDED},
    KYCStatus.EXPIRED: {KYCStatus.DOCUMENTS_SUBMITTED},
    KYCStatus.SUSPENDED: {KYCStatus.VERIFIED, KYCStatus.REJECTED},
}
BLOCKED_COUNTRIES = {"KP", "IR", "SY"}  # illustrative demo list

def transition(investor: Investor, target: KYCStatus, expires_on: str = "") -> Investor:
    if target not in TRANSITIONS[investor.kyc_status]:
        raise ComplianceError(
            f"KYC transition {investor.kyc_status.value} -> {target.value} is not allowed")
    if target == KYCStatus.VERIFIED and expires_on:
        try:
            date.fromisoformat(expires_on)
        except (TypeError, ValueError) as exc:
            raise ComplianceError("expires_on must be an ISO date (YYYY-MM-DD)") from exc
    investor.kyc_status = target
    if target == KYCStatus.VERIFIED and expires_on:
        investor.kyc_expires_on = expires_on
    return investor

def eligibility_violations(investor: Investor, today: str | None = None) -> list[str]:
    v = []
    if investor.kyc_status != KYCStatus.VERIFIED:
        v.append(f"KYC status is {investor.kyc_status.value}, not verified")
    if investor.sanctions_flag:
        v.append("investor is sanctions-flagged")
    if investor.country.upper() in BLOCKED_COUNTRIES:
        v.append(f"jurisdiction {investor.country} is blocked (demo list)")
    today = today or date.today().isoformat()
    if investor.kyc_status == KYCStatus.VERIFIED and investor.kyc_expires_on \
            and investor.kyc_expires_on < today:
        v.append(f"KYC expired on {investor.kyc_expires_on}")
    return v

def is_whitelisted(investor: Investor, today: str | None = None) -> bool:
    return not eligibility_violations(investor, today)
