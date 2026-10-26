"""Unsupported FT17 modes never pay or enter the full eligibility proof."""
import pytest
from ot756 import nor_poll_yield as poll
from phoneemu.cpu import UnicornCPU
from test_ot756_nor_poll_yield import busy
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.mark.parametrize('mode',[3,4,0xFFFFFFFF])
def test_unsupported_mode_never_enters_expensive_proof(controlled_library,monkeypatch,mode):
    m=busy(controlled_library,mode=2);m.cpu.set_reg(6,mode)
    def forbidden(*args):pytest.fail('unsupported mode entered the full proof')
    monkeypatch.setattr(poll,'_classes_stock',forbidden)
    monkeypatch.setattr(poll,'_stock',forbidden)
    before=m.cpu.snapshot(),m.flash.snapshot(),m.board.timers.service_writes
    m._frame_poll_run=(16000,m.instruction_entries)
    try:assert not m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
    finally:m._frame_poll_run=None
    assert (m.cpu.snapshot(),m.flash.snapshot(),m.board.timers.service_writes)==before


@pytest.mark.parametrize('owner,name', [('instance','reg'),('instance','_read_register'),
                                      ('class','reg'),('class','_read_register')])
def test_foreign_register_access_is_not_called(controlled_library,monkeypatch,owner,name):
    m=busy(controlled_library,mode=2);calls=[]
    def foreign(*args):calls.append(args);return 2
    monkeypatch.setattr(m.cpu if owner=='instance'else UnicornCPU,name,foreign)
    m._frame_poll_run=(16000,m.instruction_entries)
    try:assert not m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
    finally:m._frame_poll_run=None
    assert calls==[]


@pytest.mark.parametrize('name',['uc','_register_pointer','_register_value'])
def test_register_storage_descriptor_is_not_called(controlled_library,monkeypatch,name):
    m=busy(controlled_library,mode=2);calls=[]
    def foreign(self):calls.append(name);raise AssertionError('foreign reader storage accessor')
    monkeypatch.setattr(UnicornCPU,name,property(foreign),raising=False)
    m._frame_poll_run=(16000,m.instruction_entries)
    try:assert not m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
    finally:m._frame_poll_run=None
    assert calls==[]
