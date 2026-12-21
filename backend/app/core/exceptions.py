class GatePoolError(Exception):
    """Base exception for application-specific errors."""


class NotFoundError(GatePoolError):
    """Raised when a requested resource does not exist."""


class ForbiddenError(GatePoolError):
    """Raised when a user is not authorized to perform an action."""


class ValidationError(GatePoolError):
    """Raised when a business rule validation fails."""
