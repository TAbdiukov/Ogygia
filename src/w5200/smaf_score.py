"""Compatibility import for the shared, handset-independent SMAF score codec."""
import sys
from phoneemu.audio import smaf_score as _implementation

# Preserve the old module identity for instrumentation that replaces a renderer.
sys.modules[__name__] = _implementation
