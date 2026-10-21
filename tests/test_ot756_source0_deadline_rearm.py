"""Native deadline-list reuse after the original collector counter commit.

Use the retained controlled IRQ fixture and execute original17384 to re-arm
the same cleared node. The broader kernel callback is not substituted or
claimed. Final tail inputs use the existing explicit protocol-only fixture.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline18_active import (due,collect_original,protocol_final_poll,
    advance_all,protected,architecture,NODE,CONTROL,STATUS)
from test_ot756_flash_execute import until


def rearm_original(m):
    assert m.read(NODE,3)==b'\0\xFF\1'
    assert m.board.interrupts.depth==0
    target=(m.u32(0x03167EA8)+3)%0x297000
    # Separate controlled call to the real insertion function, beneath the
    # retained IRQ frames. No expired-node field or callback result is seeded.
    for reg,value in ((0,8),(1,target),(2,0),(13,0x3C200),(14,0x50001)):
        m.cpu.set_reg(reg,value)
    m.cpu.branch(0x17385);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,0x50000,budget=20,quantum=1000)
    assert m.cpu.reg(0)==0 and m.board.interrupts.depth==0
    assert m.read(NODE,3)==b'\1\xFF\0'
    assert m.u32(NODE+4)==target and m.u32(NODE+8)==3
    assert m.read(CONTROL+4,2)==b'\x08\1'


def finish(m):
    protocol_final_poll(m)
    if m.board.source0_timer.phase=='ack-pending':advance_all(m,1)
    assert m.board.read(STATUS,2)==0x8000
    assert m.board.deadline_timer.due is None
    assert m.board.source0_timer.counter_serviced==1


def test_native_rearm_preserves_future_node_and_final_ack_never_reopens_it(controlled_library,monkeypatch):
    m=due(controlled_library);collect_original(m);rearm_original(m)
    future=m.read(NODE,12)
    protocol_final_poll(m)
    if m.board.source0_timer.phase=='ack-pending':advance_all(m,1)
    read=m.read
    def bounded(address,size):
        assert not (address<NODE+12 and NODE<address+size)
        return read(address,size)
    # Restrict only the ACK. Current software list data belongs to its new
    # insertion; the old IRQ must rely on the already committed counter pair.
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        assert m.board.read(STATUS,2)==0x8000
    assert m.read(NODE,12)==future and m.board.deadline_timer.due is None
    assert m.board.source0_timer.counter_serviced==1


@pytest.mark.parametrize('stage',('collected','rearmed'))
def test_collector_and_native_rearm_archives_resume_returned_replacement(controlled_library,tmp_path,stage):
    m=due(controlled_library);collect_original(m)
    if stage=='rearmed':rearm_original(m)
    before=architecture(m),deepcopy(m.board.source0_timer.summary()),deepcopy(m.board.deadline_timer.summary()),m.read(NODE,12)
    path=tmp_path/'native-rearmed-deadline.ppst'
    save_state(m,path);replacement=load_state(m,path)
    assert replacement is not m
    assert (architecture(replacement),replacement.board.source0_timer.summary(),replacement.board.deadline_timer.summary(),replacement.read(NODE,12))==before
    if stage=='collected':rearm_original(replacement)
    future=replacement.read(NODE,12);finish(replacement)
    assert replacement.read(NODE,12)==future
    assert (architecture(m),m.board.source0_timer.summary(),m.board.deadline_timer.summary(),m.read(NODE,12))==before


@pytest.mark.parametrize('changed',('owner','source1','stale'))
def test_final_ack_rejects_a_foreign_or_stale_counter_receipt_before_effects(controlled_library,changed):
    m=due(controlled_library);collect_original(m);rearm_original(m)
    d=m.board.deadline_timer;record=d.history[-1]
    if changed=='owner':record['tcb']+=0x40
    elif changed=='source1':record['sp']=0x3C2C8;record['gate']=1
    else:
        h=m.board.source0_timer.handler
        record['first_ticks']=record['retired_ticks']=h['first_ticks']-1
        record['first_epoch']=record['retired_epoch']=h['first_epoch']-1
    d.completed=deepcopy(record)
    protocol_final_poll(m)
    if m.board.source0_timer.phase=='ack-pending':advance_all(m,1)
    before=protected(m)
    with pytest.raises(Trap):m.board.read(STATUS,2)
    assert protected(m)==before


def test_collector_cannot_commit_before_the_original_node_is_retired(controlled_library):
    m=due(controlled_library)
    from test_ot756_source0_timer import original_entry
    original_entry(m);until(m,0x1762E,budget=20,quantum=1000)
    assert m.read(NODE,3)==b'\0\xFF\1'
    m.write(NODE,b'\1')  # Deliberately corrupt the pre-commit node ownership.
    before=protected(m)
    with pytest.raises(Trap):m.board.write(0x06006014,2,0)
    assert protected(m)==before
