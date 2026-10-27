"""Original conditional pre-body helper; no firmware return/input is supplied."""
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import source0_timer as source
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_timer import seed_due,original_entry,protected
from test_ot756_flash_execute import until


@pytest.mark.parametrize('flag',(0,1,2,0xFFFF))
def test_all256_bytes_match_original_high_nibble_branch_and_optional_timestamp(controlled_library,flag):
    m=controlled_library;choices=[]
    # Stop at the original timestamp BL, or its original no-timestamp POP.
    # Nothing returns from the optional call and no counter word is fabricated.
    hooks=[m.uc.hook_add(UC_HOOK_CODE,lambda uc,*args:uc.emu_stop(),begin=pc,end=pc)
           for pc in(0x03B7851E,0x03B4276A)]
    try:
        for value in range(256):
            m.write(source.NATIVE_POWER_FLAG,bytes((value,)))
            m.write(source.POWER_FLAG,bytes((value^0xFF,)))  # Deliberately unrelated legacy byte.
            m.write(source.FLAG,flag.to_bytes(2,'little'))
            m.cpu.set_reg(13,0x3C2E8);m.cpu.set_reg(14,0x16BE3)
            m.cpu.branch(0x03B42753);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
            m.cpu.run(100)
            assert m.pending is None
            pc=m.cpu.reg(15);assert pc in(0x03B7851E,0x03B4276A)
            actual=pc==0x03B7851E
            owner=SimpleNamespace(handler=dict(power_before=value^0xFF,power_native_before=value,flag_before=flag))
            choices.append((actual,source.Source0TimerIRQ._power_required(owner)))
            # The shift/store is native and occurs for every nonzero high nibble.
            assert m.read(source.NATIVE_POWER_FLAG,1)==bytes((value>>4 if value>>4 else value,))
        expected=[bool(value>>4>=2 and flag!=1)for value in range(256)]
        assert [a for a,b in choices]==expected
        assert [b for a,b in choices]==expected
    finally:
        for hook in hooks:m.uc.hook_del(hook)


@pytest.mark.parametrize('flag',(0,1,2,0xFFFF))
def test_absent_native_byte_preserves_the_exact_legacy_predicate(flag):
    for value in range(256):
        owner=SimpleNamespace(handler=dict(power_before=value,flag_before=flag))
        assert source.handler_fields(owner.handler)==source.HANDLER_FIELDS
        assert source.Source0TimerIRQ._power_required(owner)==bool(value&15 and value>>4!=1 and flag!=1)


@pytest.mark.parametrize('native,legacy',((0x0E,0xB7),(0,0xFF),(0x10,0),(0x20,0x10),(0xB7,0),(0xFF,1)))
def test_original_first_status_captures_native_and_legacy_bytes_separately(controlled_library,native,legacy):
    m=seed_due(controlled_library)
    m.write(source.NATIVE_POWER_FLAG,bytes((native,)));m.write(source.POWER_FLAG,bytes((legacy,)))
    original_entry(m);until(m,source.FIRST+2,quantum=1000)
    h=m.board.source0_timer.handler
    assert h['power_before']==legacy and h['power_native_before']==native
    assert set(h)==source.NATIVE_HANDLER_FIELDS


def at_first_body(m):
    seed_due(m);m.write(source.NATIVE_POWER_FLAG,b'\x0E');m.write(source.POWER_FLAG,b'\xB7')
    original_entry(m);until(m,0x16C48,quantum=1000)
    assert m.read(source.NATIVE_POWER_FLAG,1)==b'\x0E'
    assert m.board.source0_timer.inputs['power_done']is False
    return m


def test_actual_low_nibble_only_path_retires_first_h30_without_invented_stamp(controlled_library):
    m=at_first_body(controlled_library);s=m.board.source0_timer
    assert s.handler['power_before']==0xB7 and s.handler['power_native_before']==0x0E
    assert not s._power_required()
    before=m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.interrupts.snapshot()
    m.cpu.run(1)  # Actual original LDRH16C48, not a host-supplied return.
    assert m.pending is None and m.cpu.reg(15)==0x16C4A
    assert s.inputs['first30']is True and s.inputs['power_done']is False
    assert m.cpu.reg(0)==s.handler['frame_number']//1326
    assert(m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.interrupts.snapshot())==before


@pytest.mark.parametrize('native',(0x20,0xB7,0xF0))
def test_original_optional_timestamp_uses_its_native_byte_and_real_high_low_reads(controlled_library,native):
    m=seed_due(controlled_library)
    m.write(source.NATIVE_POWER_FLAG,bytes((native,)));m.write(source.POWER_FLAG,b'\x0E')
    original_entry(m);until(m,source.LOW_PC,quantum=1000)
    s=m.board.source0_timer
    assert s.inputs['stamp']['origin']=='power' and s.inputs['power_done']is False
    assert m.read(source.NATIVE_POWER_FLAG,1)==bytes((native>>4,))
    assert m.read(source.POWER_FLAG,1)==b'\x0E' and s.owns_timestamp_low()
    before=m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.interrupts.snapshot()
    m.cpu.run(1)  # Original LDRH low word completes the real power timestamp.
    assert m.pending is None and s.inputs['power_done']is True and s.inputs['stamp']is None
    assert(m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.interrupts.snapshot())==before
    until(m,0x16C48,quantum=1000)
    assert s.inputs['first30']is False


def test_power_timestamp_rejects_changed_native_shifted_byte(controlled_library):
    m=seed_due(controlled_library)
    m.write(source.NATIVE_POWER_FLAG,b'\x20');m.write(source.POWER_FLAG,b'\x0E')
    original_entry(m);until(m,source.HIGH_PC,quantum=1000)
    m.write(source.NATIVE_POWER_FLAG,b'\x03');before=protected(m)
    with pytest.raises(Trap,match='conditional native pre-body timestamp'):
        m.board.read(source.HIGH,2)
    assert protected(m)==before


def test_retained_active_legacy_shape_keeps_its_original_guard(controlled_library):
    m=at_first_body(controlled_library);s=m.board.source0_timer
    del s.handler['power_native_before']  # Explicit declared v9 active-owner fixture.
    assert set(s.handler)==source.HANDLER_FIELDS and s._power_required()
    before=protected(m)
    with pytest.raises(Trap,match='first native body timing'):m.board.read(source.H30,2)
    assert protected(m)==before


@pytest.mark.parametrize('value',(None,True,-1,256,'14'))
def test_new_native_byte_is_an_exact_bounded_integer(controlled_library,value):
    m=at_first_body(controlled_library);s=m.board.source0_timer
    s.handler['power_native_before']=value;before=protected(m)
    with pytest.raises(Trap):s._handler(m.board.frame_clock)
    assert protected(m)==before


@pytest.mark.parametrize('literal',(0x03B42810,0x03B42814))
def test_actual_literal_and_retained_adjacent_word_stay_pinned(controlled_library,literal):
    m=seed_due(controlled_library);m.memory.write_code(literal,b'\0'*4)
    before=protected(m)
    with pytest.raises(Trap,match='original dispatcher/helper/literal'):m.board.source0_timer._code()
    assert protected(m)==before
