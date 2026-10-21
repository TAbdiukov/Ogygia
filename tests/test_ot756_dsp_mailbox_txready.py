"""Controlled native TXready fragments; no reset, DSP reply or UI claim.

The original012B RMW runs before arming the live clock. A real accepted405â†’407
deadline and original045D packet/tail establish publication1 and its ACK. The
source1 status timing is synthetic protocol, including explicit post-LDRH
register staging; no source1 vector is claimed. Selector outer task/queue and
the entries between original fragments are controlled prerequisites. No active,
due, publication or service journal is fabricated for the transport tests.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_control import seed as initial012b
from test_ot756_frame_clock import arm,first_status,retire
from test_ot756_deadline_timer import enter_original as enter_updater
from test_ot756_deadline18_active import (advance_all,finish_source1,CONTROL,NODE,CONFIG)
from test_ot756_source0_timer import setup_data
from test_ot756_dsp_mailbox_tail import native_tail
from test_ot756_flash_execute import until

STACK,SIZE,ENTRY,TCB,S=0x0314FA78,0x3E8,0x03CC6E75,0x1AFC,0x0314FDB8
RING,META,FLAG=0x03166B30,0x03166E28,0x03166B22
WINDOW,HEADER,CONTROL0=0x06003804,0x06003800,0x06004000
WORDS=(0x012B,0x027C,0xFF06)
WIRE=b'\x2B\x01\x7C\x02\x06\xFF'


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def protected(m):
    def fields(obj):return deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware','trace')})
    return (architecture(m),tuple(fields(obj) for obj in (m.board.dsp_mailbox,m.board.source0_timer,
        m.board.queued_timer,m.board.deadline_timer,m.board.frame_clock)),m.board.interrupts.snapshot(),
        deepcopy(m.board.interrupt_setup.summary()),m.device_transaction,
        (m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.timers.counter),
        m.read(RING,6),m.read(META,0x12),m.read(FLAG,1),m.read(0x03166AEC,1),m.read(0x03167ACD,1))


def accepted_prefix(m,*,pre_flag20=True):
    """Retire original012B,405 program,407 cause and045D publication in order."""
    initial012b(m)
    # Explicit dormant software-flag input; no native write/result repaired.
    # The old fixture deliberately retained20; actual028 retains no such bit.
    m.write(FLAG,bytes((0x20 if pre_flag20 else 0,)))
    until(m,0x03B726D0,quantum=1000)  # Real LDRH/mask/STRH, clock still disabled.
    assert m.board.frame_clock.arm is None
    assert m.board.interrupt_setup.mailbox_phase=='idle'
    assert m.board.dsp_mailbox.demand_word==0
    pair=deepcopy(m.board.interrupt_setup.summary())
    m.profile=replace(m.profile,virtual_periodic_clock=True,virtual_dsp_mailbox=True)
    # Declare the established controlled source1 task without reseeding the
    # already-retired setup pair or resetting any component/clock/history.
    m.board.interrupts.depth=0  # Separate controlled entry; old012B release is not claimed.
    m.w32(0x2D30,0x1B7C);m.w32(0x2D34,1)
    m.write(0x1B7C,bytes(0x40));m.w32(0x1B7C+0x18,0x38000);m.w32(0x1B7C+0x1C,0x1000)
    m.write(0x3C2E8,bytes(16));m.write(0x38E80,bytes(0x34));m.write(0x03166B1E,b'\xA5\x5A')
    arm(m);advance_all(m,405*1024)
    first_status(m);m.write(0x03166B1E,b'\1\0');m.board.interrupts.mask|=3
    enter_updater(m)
    m.write(CONTROL+4,b'\x08\1');m.write(CONTROL+8,b'\2\0');m.w32(CONTROL+12,404)
    m.write(NODE,b'\1\xFF\0\xA5');m.w32(NODE+4,407);m.w32(NODE+8,3)
    m.board.configuration[CONFIG]=0x270
    until(m,0x16EE2,budget=100,quantum=8)
    assert m.board.deadline_timer.active['due_frame']==407
    finish_source1(m)
    advance_all(m,m.board.deadline_timer.active['due_ticks']-m.board.timers.elapsed_ticks)
    first_status(m);retire(m);m.cpu.set_reg(0,0x8000);m.cpu.branch(0x16E5D)
    m.board.queued_timer.observe_epoch();m.board.deadline_timer.observe_epoch();m.board.source0_timer.observe_epoch()
    setup_data(m);m.w32(0x03168854+8,0)
    assert m.board.deadline_timer.due is not None and m.board.source0_timer.kind=='deadline18'
    # Companion fixture's prepared=True skips only its old due()/seed call.
    # Its original packet producer, allocator, bus stores and entire native
    # deferred callback/H30/final-POLL tail still execute unchanged.
    native_tail(m,prepared=True);until(m,0x214,budget=30,quantum=1000)
    assert m.board.dsp_mailbox.published==1 and m.board.deadline_timer.due is None
    assert m.board.source0_timer.phase=='idle'
    assert m.board.source0_timer.history[-1]['kind']=='deadline18'
    assert m.board.interrupt_setup.summary()==pair
    # The next fragment has ordinary task2001 ancestry and an already-copied
    # selector allocation. Native B725DC performs the count merge/gate RMW;
    # the preexisting012B word and all component journals are preserved.
    m.w32(0x2D30,TCB);m.write(0x2D35,b'\0');m.write(TCB,bytes(0x40))
    m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE);m.write(STACK,b'\xA5'*SIZE);m.w32(STACK,ENTRY)
    for o,v in {4:S+0x20,8:2,0x1C:0x03B4D259,0x34:0x03B4D0B5,
                0x4C:0x03B4D13F,0x5C:0x03CB1C03,0x64:0x1C5B3}.items():m.w32(S+o,v)
    assert m.read(RING,2)==WIRE[:2]
    m.write(S+0x20,WIRE[2:]);m.write(RING+2,WIRE[2:]);m.write(META+16,b'\1\1')
    for o,v in ((0,RING+6),(4,RING),(8,RING+6),(12,META)):m.w32(META+o,v)
    for r,v in ((4,RING+2),(5,META+8),(6,RING+0x2C0),(7,RING),(10,STACK),(13,S),(14,0x50001)):
        m.cpu.set_reg(r,v)
    m.board.interrupts.depth=0;m.cpu.branch(0x03B725DD);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,0x03B725F6,budget=20,quantum=1000)
    assert m.read(FLAG,1)==bytes((0x20 if pre_flag20 else 0,)) and m.read(META+16,2)==b'\2\0'
    assert m.board.dsp_mailbox.ready_trigger is m.board.dsp_mailbox.ready_event is None
    return m


def irq_entry(m):
    """Separate controlled dispatcher entry; no native scheduler claim."""
    interrupted=STACK+SIZE-0x80
    m.write(interrupted,bytes(0x34));m.w32(interrupted,0x33);m.w32(interrupted+0x30,0x16394)
    m.w32(0x3C3F8,interrupted);m.write(0x2D35,b'\1');m.write(0x3C2E8,b'\xA5'*16)
    for r,v in ((4,0x11111111),(5,0x22222222),(7,0x06002800),(8,0x3C2FC),
                (10,STACK),(13,0x3C2F8),(14,0x214)):m.cpu.set_reg(r,v)
    m.cpu.branch(0x16BD5);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)


def service(m,boundary=0x16BF0):
    flag_before=m.read(FLAG,1)[0]
    assert flag_before in (0,0x20)  # Two controlled prerequisites, not device status.
    # Mask0/19 is an explicit fixture prerequisite, not a device cause write.
    m.board.interrupts.mask|=1|(1<<19)
    until(m,0x03B725F8,budget=20,quantum=1000)
    assert m.board.interrupts.depth==1 and m.read(FLAG,1)==bytes((flag_before,))
    assert m.board.dsp_mailbox.ready_event is not None and m.board.interrupts.causes&1
    assert not m.board.interrupts.eligible_irq(m.cpu.cpsr)
    if boundary==0x03B725F8:return m
    until(m,0x03B4D258,budget=20,quantum=1000)
    assert m.board.interrupts.depth==0 and m.read(FLAG,1)==bytes((flag_before|4,))
    irq_entry(m);until(m,boundary,budget=30,quantum=1000)
    return m


@pytest.mark.parametrize('pre_flag20',(True,False))
@pytest.mark.parametrize('boundary',(0x03B725F8,0x03B5D200,0x03B720C8,0x03B720D6,0x16DC4,0x16DE2,0x16BEE,0x16BF0))
def test_native_selector_trigger_drain_publish_ack_archives(controlled_library,tmp_path,boundary,pre_flag20):
    m=service(accepted_prefix(controlled_library,pre_flag20=pre_flag20),boundary)
    before=architecture(m),deepcopy(m.board.dsp_mailbox.summary()),deepcopy(m.board.source0_timer.summary())
    path=tmp_path/'CONTROLLED-native-selector-txready.ppst';save_state(m,path);restored=load_state(m,path)
    assert restored is not m and architecture(restored)==before[0]
    assert restored.board.dsp_mailbox.summary()==before[1] and restored.board.source0_timer.summary()==before[2]
    if boundary==0x03B725F8:
        until(restored,0x03B4D258,budget=20,quantum=1000);irq_entry(restored)
    until(restored,0x214,budget=30,quantum=1000)
    box=restored.board.dsp_mailbox;s0=restored.board.source0_timer
    assert (box.published,box.sequence,box.header,box.control)==(2,2,0x301,0x102)
    assert tuple(box.staged[i] for i in range(3))==WORDS
    assert box.history[-1]['kind']=='mailbox-tx' and box.history[-1]['packet']==WORDS
    assert (box.ready_generation,box.ready_serviced,s0.mailbox_serviced,s0.mailbox_acknowledged_generation)==(1,1,1,1)
    assert box.ready_event is box.ready_trigger is None
    assert s0.history[-1]['kind']=='mailbox-tx' and s0.history[-1]['generation']==1
    assert box.rx_generation==1 and box.rx_serviced==box.rx_cursor==0
    assert box.rx_owner is box.rx_receipt is None
    if s0.phase=='due':
        # Additional archive/return epochs may expose the independent known
        # A8 response. TX ACK must preserve it without reading or ACKing RX.
        assert s0.kind=='mailbox-rx' and s0.rx_generation==1
        assert box.rx_phase=='due' and s0.event==box.rx_event
        assert s0.handler is None and restored.board.interrupts.causes&1
    else:
        assert s0.phase=='idle' and s0.kind is None
        assert box.rx_phase=='armed' and box.rx_event is None
    assert s0.history[-1]['status_first']==1 and s0.history[-1]['status_final']==0x8000
    assert restored.board.interrupts.causes&(1<<19) and restored.board.interrupts.mask&(1<<19)
    assert restored.read(FLAG,1)==bytes((0x20 if pre_flag20 else 0,)) and restored.read(META+16,2)==b'\0\0'
    assert box.summary()['completed']==box.summary()['replies']==0
    assert (architecture(m),m.board.dsp_mailbox.summary(),m.board.source0_timer.summary())==before


def test_accepted_demand_is_archivable_and_requires_a_later_epoch(controlled_library,tmp_path):
    m=accepted_prefix(controlled_library);box=m.board.dsp_mailbox
    cpu=architecture(m);ram=m.read(S,0x68),m.read(META,0x12),m.read(FLAG,1)
    m.board.write(0x06004008,2,0)
    assert architecture(m)==cpu and (m.read(S,0x68),m.read(META,0x12),m.read(FLAG,1))==ram
    assert box.ready_generation==1 and box.ready_event is None and not m.board.interrupts.causes&1
    box.validate_state();box.observe_epoch()
    assert box.ready_event is None and not m.board.interrupts.causes&1
    path=tmp_path/'generic-demand-before-next-epoch.ppst'
    save_state(m,path);replacement=load_state(m,path)
    assert replacement is not m and replacement.board.dsp_mailbox.summary()==box.summary()
    # The ordinary epoch pipeline, not instruction/caller permissions, supplies
    # causality. Native final-POLL retirement is covered by the archive cases.
    from test_ot756_frame_clock import advance
    advance(replacement,1)
    replacement.board.deadline_timer.observe_epoch();replacement.board.queued_timer.observe_epoch()
    replacement.board.dsp_mailbox.observe_epoch();replacement.board.source0_timer.observe_epoch()
    assert replacement.board.dsp_mailbox.ready_event is not None
    assert replacement.board.interrupts.causes&1
    assert box.ready_event is None and not m.board.interrupts.causes&1


def test_disabled_profile_preserves_native_backing_without_ready_event(controlled_library):
    m=accepted_prefix(controlled_library);m.profile=replace(m.profile,virtual_dsp_mailbox=False)
    before=deepcopy(m.board.dsp_mailbox.summary()),deepcopy(m.board.source0_timer.history)
    until(m,0x03B4D258,budget=20,quantum=1000)
    assert m.read(FLAG,1)==b'\x24' and m.board.interrupt_setup.configuration[0x06004008]==1
    assert m.board.dsp_mailbox.demand_word==0
    assert m.board.dsp_mailbox.summary()==before[0] and m.board.source0_timer.history==before[1]
    assert m.board.dsp_mailbox.ready_generation==0 and not m.board.interrupts.causes&1


@pytest.mark.parametrize('changed',('pc','word','task','prefix','replay'))
def test_demand_does_not_read_caller_payload_task_or_retired_prefix(controlled_library,changed):
    m=accepted_prefix(controlled_library)
    if changed=='pc':m.cpu.branch(0x03B725F9)
    elif changed=='word':m.write(RING+4,b'\x07\xFF')
    elif changed=='task':m.w32(TCB+0x18,STACK+4)
    elif changed=='prefix':m.write(RING,b'\xFF\xFF')
    else:m.board.write(0x06004008,2,0)  # Repeated level demand coalesces before IRQ selection.
    before=protected(m)
    m.board.write(0x06004008,2,0)
    after=protected(m)
    assert (after[0],after[1][1:],*after[2:])==(before[0],before[1][1:],*before[2:])
    allowed={'ready_generation','ready_trigger','demand_word'}
    assert {k:v for k,v in after[1][0].items() if k not in allowed}=={k:v for k,v in before[1][0].items() if k not in allowed}
    assert m.board.dsp_mailbox.ready_generation==1 and m.board.dsp_mailbox.ready_event is None
    assert m.board.dsp_mailbox.demand_word==0 and not m.board.interrupts.causes&1


@pytest.mark.parametrize('changed',('queue','code','chronology','flag','handler_code'))
def test_first_status_preserves_native_owner_but_does_not_inspect_future_queue_work(controlled_library,changed):
    m=service(accepted_prefix(controlled_library),0x03B725F8)
    until(m,0x03B4D258,budget=20,quantum=1000);irq_entry(m)
    until(m,0x16BD8,budget=20,quantum=1000)
    assert m.board.source0_timer.handler is None
    if changed=='queue':m.write(RING+4,b'\x07\xFF')
    elif changed=='code':m.memory.write_code(0x03B72134,b'\0\0')
    elif changed=='flag':m.write(FLAG,b'\x20')  # Native consumer bit4 is absent.
    elif changed=='handler_code':m.memory.write_code(0x16BD4,b'\0\0')
    else:m.board.dsp_mailbox.ready_trigger['ticks']=m.board.dsp_mailbox.ready_event['observed_ticks']
    before=protected(m)
    if changed in ('chronology','handler_code'):
        with pytest.raises((Trap,ValueError)):m.board.read(0x0600400C,2)
        assert protected(m)==before
    else:
        assert m.board.read(0x0600400C,2)==1
        after=protected(m)
        assert (after[0],after[1][0],after[1][2:],*after[2:])==(before[0],before[1][0],before[1][2:],*before[2:])
        assert m.board.source0_timer.handler is not None and m.board.source0_timer.phase=='ack-pending'


@pytest.mark.parametrize('changed',('width','payload','stack','value'))
def test_bank_words_are_not_guarded_by_source_payload_or_stack(controlled_library,changed):
    m=service(accepted_prefix(controlled_library),0x03B5D1FE);width=2
    if changed=='width':width=1
    elif changed=='payload':m.write(RING,b'\x2C\1')
    elif changed=='stack':m.cpu.set_reg(13,m.cpu.reg(13)+4)
    value=0x10000 if changed=='value' else WORDS[0]
    before=protected(m)
    if changed in ('width','value'):
        with pytest.raises((Trap,ValueError)):m.board.write(WINDOW,width,value)
        assert protected(m)==before
    else:
        m.board.write(WINDOW,width,value)
        after=protected(m)
        assert (after[0],after[1][1:],*after[2:])==(before[0],before[1][1:],*before[2:])
        assert m.board.dsp_mailbox.bank[0]==value
