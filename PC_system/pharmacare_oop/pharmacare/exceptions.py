"""Custom exception hierarchy (inheritance) used across the application."""


class PharmaCareError(Exception):
    """Base class for every error the application raises on purpose."""


class ValidationError(PharmaCareError):
    """A value entered by the user is not acceptable."""


class BusinessRuleError(PharmaCareError):
    """An operation breaks a pharmacy rule (expired stock, not enough stock...)."""


class DatabaseError(PharmaCareError):
    """PostgreSQL could not complete the request."""


class AuthenticationError(PharmaCareError):
    """Login failed: wrong credentials, disabled or temporarily locked account."""
