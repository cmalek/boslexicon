from __future__ import annotations


class BoslexiconError(Exception):
    """Base exception for all boslexicon errors."""


class ConfigurationError(BoslexiconError):
    """Raised when settings or configuration fails."""


class FileError(BoslexiconError):
    """Raised when file I/O operations fail."""
