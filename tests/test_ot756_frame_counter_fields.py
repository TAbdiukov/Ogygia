"""General passive fields: controlled clock protocols, no task/packet input.

Reads preserve CPU, time, IRQs, RAM and every counter receipt. Native callers
and their output/retry/archive paths remain covered by retained fixture files.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from ot756 import task_header_fields as fields
from ot756 import task_frame_fields as frame_fields
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed,arm,advance,PERIOD
from test_ot756_task_header_fields import progress

REGISTERS=(fields.H30,fields.H38,fields.H40)


def architecture(m):
    state=export_context(m.cpu.save())
    state['cp15']={k:m.uc.reg_read(UC_ARM_REG_CP_REG,r) for k,r in CP15.items()}
    return state


def protected(m):
    values=lambda obj:deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware')})
    return (architecture(m),*(values(x) for x in (m.board.frame_clock,m.board.queued_timer,
        m.board.deadline_timer,m.board.frame_snapshot,m.board.source0_timer)),
        deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,m.board.timers.epochs,
        m.board.timers.counter,m.read(0x38000,0x1000),m.read(0x033C1300,0x640),
        m.flash.snapshot(),m.device_transaction)


def running(m,frame=1405):
    seed(m);arm(m);progress(m,frame*PERIOD)
    return m


def words(frame):
    f=frame%0x297000
    return f//1326,(f%13)|(((f//13)&1)<<4)|(((f//13)&7)<<8),f%51


def check_reads(m,expected):
    before=protected(m)
    assert tuple(m.board.read(a,2) for a in REGISTERS)==expected
    assert tuple(frame_fields.read(m,a,2) for a in REGISTERS)==expected
    assert protected(m)==before


@pytest.mark.parametrize('mode',(0x10,0x13,0x12,0x33,0x32))
def test_arbitrary_caller_task_stack_and_cpu_mode_share_the_counter(controlled_library,mode):
    m=running(controlled_library)
    # No executable caller, current task or native argument ABI is required.
    for r,v in ((0,0xFFFFFFFF),(5,0),(6,0),(7,0),(10,0xABCDEF00),(13,3),(14,0x12345678)):
        m.cpu.set_reg(r,v)
    m.cpu.branch(0x50000);m.uc.reg_write(UC_ARM_REG_CPSR,mode)
    m.w32(0x2D30,0);m.write(0x2D35,b'\xFF')
    check_reads(m,words(1405))


@pytest.mark.parametrize('enabled',(False,True))
@pytest.mark.parametrize('elapsed',(0,71))
def test_unarmed_clock_is_frozen_zero_without_implicit_arm_or_irq(controlled_library,enabled,elapsed):
    m=seed(controlled_library,completed=False,enabled=enabled)
    if elapsed:advance(m,elapsed)
    assert m.board.frame_clock.phase=='unarmed'
    check_reads(m,(0,0,0))


@pytest.mark.parametrize('frame',(0,1325,1326,0x297000-1,0x297000+17))
def test_field_algebra_and_grid_wrap_are_independent_of_getter_entry(controlled_library,frame):
    m=running(controlled_library,frame);check_reads(m,words(frame))


@pytest.mark.parametrize('receipt',('queued','deadline','snapshot'))
def test_unrelated_real_pending_receipts_are_not_stolen(controlled_library,receipt):
    m=controlled_library
    if receipt=='queued':
        from test_ot756_queued_timer import seed_queued,LOW
        seed_queued(m);m.board.write(LOW,2,0);peer=m.board.queued_timer
    elif receipt=='deadline':
        from test_ot756_deadline_timer import seed_deadline,LOW
        seed_deadline(m);m.board.write(LOW,2,0);peer=m.board.deadline_timer
    else:
        from test_ot756_frame_snapshot import seed_snapshot,high_read
        seed_snapshot(m);high_read(m);peer=m.board.frame_snapshot
    assert peer.pending is not None
    check_reads(m,words(m.board.frame_clock.frames))


@pytest.mark.parametrize('pc',sorted(fields.SOURCE0_FIELD_PCS))
def test_source0_helper_pc_is_ordinary_without_an_active_source0_owner(controlled_library,pc):
    m=running(controlled_library);m.cpu.branch(pc|1)
    assert all(fields.owns_site(m,a) and frame_fields.owns_site(m,a) for a in REGISTERS)
    check_reads(m,words(1405))


@pytest.mark.parametrize('pc',sorted(fields.SOURCE0_FIELD_PCS))
def test_active_source0_retains_all_field_routes_even_with_wrong_width_or_address(controlled_library,pc):
    from test_ot756_source0_timer import seed_due,first_read
    m=seed_due(controlled_library);assert first_read(m)==8;m.cpu.branch(pc|1)
    before=protected(m)
    for a in REGISTERS:
        assert not fields.owns_site(m,a) and not frame_fields.owns_site(m,a)
        with pytest.raises(Trap):fields.read(m,a,2)
        with pytest.raises(Trap):m.board.read(a,4)
    # These require different exact fields; never borrow the passive service.
    wrong=fields.H38 if pc in (0x16C48,0x03B7248C,0x16DE2) else fields.H30
    with pytest.raises(Trap):m.board.read(wrong,2)
    assert protected(m)==before


def test_ordinary_pc_during_source0_service_reads_without_changing_its_receipt(controlled_library):
    from test_ot756_source0_timer import seed_due,first_read
    m=seed_due(controlled_library);assert first_read(m)==8;m.cpu.branch(0x50001)
    check_reads(m,words(m.board.frame_clock.frames))


def test_native_source0_body_still_advances_its_receipt(controlled_library):
    from test_ot756_source0_timer import seed_due,protocol_inputs
    m=seed_due(controlled_library);protocol_inputs(m,before_last=True)
    s=m.board.source0_timer
    assert s.inputs['first30'] and s.inputs['header']==3 and not s.inputs['last30']
    assert m.board.read(fields.H30,2)==s.handler['frame_number']//1326
    assert s.inputs['last30']


@pytest.mark.parametrize('changed',('width','bool-width','address','lease','image','frames','ticks','clock-owner'))
def test_invalid_register_or_domain_is_rejected_before_effects(controlled_library,changed):
    m=running(controlled_library);address,width=fields.H38,2
    if changed=='width':width=4
    elif changed=='bool-width':width=True
    elif changed=='address':address+=1
    elif changed=='lease':m.device_transaction=(m.board,address,address+2)
    elif changed=='image':m.firmware=SimpleNamespace(data=b'',file_data=b'',sha256='bad')
    elif changed=='frames':m.board.frame_clock.frames=True
    elif changed=='ticks':m.board.frame_clock.last_ticks+=1
    else:m.board.frame_clock.machine=None
    before=protected(m)
    with pytest.raises(Trap):fields.read(m,address,width)
    assert protected(m)==before


@pytest.mark.parametrize('armed',(False,True))
def test_ordinary_save_load_keeps_the_same_counter_without_new_state_fields(controlled_library,tmp_path,armed):
    m=running(controlled_library) if armed else seed(controlled_library,enabled=False)
    # Keep constructor CPU/ordinary fixture context; no replacement task input.
    before=protected(m);path=tmp_path/'CONTROLLED-passive-frame-fields.ppst'
    save_state(m,path);restored=load_state(m,path)
    assert restored is not m and protected(restored)==before
    check_reads(restored,words(1405) if armed else (0,0,0))
    assert protected(m)==before


def test_counter_read_does_not_prefetch_any_caller_stack_packet_or_task_metadata(controlled_library,monkeypatch):
    m=running(controlled_library);before=protected(m);read=m.read
    forbidden=((0x1A3C,0x26BC),(0x2D30,0x2D38),(0x38000,0x39000),
               (0x033C1300,0x033C1940),(0x033C9AF8,0x033C9AF8+42*24))
    def checked(a,n):
        assert not any(a<end and start<a+n for start,end in forbidden)
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',checked)
        assert tuple(m.board.read(a,2) for a in REGISTERS)==words(1405)
    assert protected(m)==before
