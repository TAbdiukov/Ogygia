"""Shared diagnostic errors, independent of a phone model or trace sink."""


class Trap(RuntimeError):
    """Execution stopped at an unsupported or invalid emulation boundary."""


class MissingSaveStateError(FileNotFoundError):
    """The requested save-state archive could not be found."""


class SaveStateIdentityError(ValueError):
    """The archive belongs to a different machine identity or configuration."""
