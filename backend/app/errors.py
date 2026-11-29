"""Service-layer errors. Routes map InvalidInputError to 422, TradeError to 400."""


class ServiceError(Exception):
    """Base class; str(e) is a user-facing message."""


class InvalidInputError(ServiceError):
    """Bad ticker format, non-positive quantity or unknown side."""


class TradeError(ServiceError):
    """Business rule failure: insufficient cash or shares, no price."""
