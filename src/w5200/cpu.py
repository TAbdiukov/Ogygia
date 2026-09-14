"""Legacy CPU import with the W5200 instruction-exception policy."""
from phoneemu.cpu import *
from phoneemu.cpu import UnicornCPU as _UnicornCPU
from .cpu_compatibility import W5200InstructionPolicy


class UnicornCPU(_UnicornCPU):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("instruction_policy", W5200InstructionPolicy())
        kwargs.setdefault("arm7_unaligned", True)
        super().__init__(*args, **kwargs)
