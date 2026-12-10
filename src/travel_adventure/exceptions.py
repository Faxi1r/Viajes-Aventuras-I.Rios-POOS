"""App errors. Every error has a safe message the user can read.

Rule: the message never contains SQL, passwords, hashes or stack traces.
"""


class AppError(Exception):
    """Base class: the menu catches this and keeps running."""


class ConfigError(AppError):
    """A setting is missing or wrong. Raised at start-up, before the menu opens."""


class ValidationError(AppError):
    """Input is not valid (empty, too long, wrong format, out of range)."""


class AuthenticationError(AppError):
    """Wrong email or password (same message for both on purpose)."""


class AccountLockedError(AppError):
    """Account locked after too many failed logins."""


class PermissionDeniedError(AppError):
    """The user is not logged in or the role is not allowed."""


class NotFoundError(AppError):
    """The requested record does not exist."""


class BusinessRuleError(AppError):
    """A business rule says no (no slots, duplicate email, ...)."""


class DatabaseError(AppError):
    """Unexpected database problem. Details go to the log only."""


class IntegrityViolation(DatabaseError):
    """A database rule was broken (UNIQUE, FOREIGN KEY, CHECK)."""


class FormCancelled(Exception):
    """Raised by the terminal layer when the user enters :volver in a form."""
