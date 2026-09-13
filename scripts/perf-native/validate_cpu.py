"""Run existing CPU/MMIO tests with the optional prototype filter installed."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"src"))
from benchmark_alignment import replace_alignment
from w5200.cpu import UnicornCPU
import pytest
original=UnicornCPU.__init__
def init(self,*args,**kwargs):
    kwargs["native_hooks"] = "python"
    original(self,*args,**kwargs)
    if self.alignment_hook is not None:
        replace_alignment(self)
UnicornCPU.__init__=init
raise SystemExit(pytest.main(["-q","-p","no:faulthandler","tests/test_cpu.py",*sys.argv[1:]]))
