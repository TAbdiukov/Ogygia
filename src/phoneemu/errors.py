"""Shared diagnostic errors, independent of a phone model or trace sink."""


class Trap(RuntimeError):
    """Execution stopped at an unsupported or invalid emulation boundary."""
