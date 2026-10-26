"""Unsupported FT17 modes/stacks never enter the full eligibility proof."""
import pytest
from ot756 import nor_poll_yield as poll
from phoneemu.cpu import UnicornCPU
from phoneemu.errors import Trap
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


@pytest.mark.parametrize('mode',[0,1,2])
def test_other_stack_declines_before_shape_and_snapshot(controlled_library,monkeypatch,mode):
    m=busy(controlled_library,mode=mode);m.cpu.set_reg(10,poll.STACK_BASE+4)
    before=m.cpu.snapshot(),m.flash.snapshot(),m.board.timers.service_writes
    def forbidden(*args):pytest.fail('different stack entered expensive proof')
    with monkeypatch.context()as patch:
        patch.setattr(poll,'_classes_stock',forbidden);patch.setattr(poll,'_stock',forbidden)
        patch.setattr(m.cpu,'snapshot',forbidden)
        m._frame_poll_run=(16000,m.instruction_entries)
        try:assert not m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
        finally:m._frame_poll_run=None
    assert (m.cpu.snapshot(),m.flash.snapshot(),m.board.timers.service_writes)==before
    assert not m.flash_execute._poll_witness.active and not m.flash_execute._poll_witness.samples


@pytest.mark.parametrize('run',[(0,0),(16000,-1),(16000,),[16000,0],(True,0),('16000',0),(16000,1)])
def test_wrong_stack_preserves_invalid_run_diagnostic(controlled_library,monkeypatch,run):
    m=busy(controlled_library,mode=2);m.cpu.set_reg(10,poll.STACK_BASE+4)
    def forbidden(*args):pytest.fail('invalid run entered expensive proof')
    monkeypatch.setattr(poll,'_classes_stock',forbidden)
    m._frame_poll_run=run
    try:
        with pytest.raises(Trap,match='invalid run-local native work witness'):
            m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
    finally:m._frame_poll_run=None


@pytest.mark.parametrize('owner,name',[('instance','reg'),('instance','_read_register'),
                                     ('class','reg'),('class','_read_register')])
def test_wrong_stack_keeps_foreign_register_reader_uncalled(controlled_library,monkeypatch,owner,name):
    m=busy(controlled_library,mode=2);m.cpu.set_reg(10,poll.STACK_BASE+4);calls=[]
    def foreign(*args):calls.append(args);return poll.STACK_BASE+4
    monkeypatch.setattr(m.cpu if owner=='instance'else UnicornCPU,name,foreign)
    m._frame_poll_run=(16000,m.instruction_entries)
    try:assert not m.flash_execute._poll_witness.observe(m.flash_execute,poll.FIRST,2)
    finally:m._frame_poll_run=None
    assert calls==[]
