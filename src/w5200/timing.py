"""Backward-compatible host clock module alias."""
import sys
from phoneemu import timing as _implementation
sys.modules[__name__] = _implementation
