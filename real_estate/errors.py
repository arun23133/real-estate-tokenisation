"""Typed errors mapped to HTTP status / CLI exit codes by callers."""
class RealEstateError(Exception):
    code = "real_estate_error"; http_status = 400
class ValidationError(RealEstateError):
    code = "validation_error"; http_status = 422
class NotFoundError(RealEstateError):
    code = "not_found"; http_status = 404
class ConflictError(RealEstateError):
    code = "conflict"; http_status = 409
class ComplianceError(RealEstateError):
    code = "compliance_error"; http_status = 403
class InsufficientBalanceError(RealEstateError):
    code = "insufficient_balance"; http_status = 409
