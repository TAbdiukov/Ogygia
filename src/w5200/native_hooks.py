"""Compatibility import for the shared native observers."""
import sys
from phoneemu import native_hooks as _implementation

# Keep monkeypatches and helper configuration shared across both import paths.
sys.modules[__name__] = _implementation
