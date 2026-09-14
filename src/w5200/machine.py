"""Backward-compatible W5200 machine import; reusable core lives in phoneemu."""
from phoneemu.memory import rounded, permissions
from .models.lg_w5200.machine import LGW5200Machine

Machine = LGW5200Machine
