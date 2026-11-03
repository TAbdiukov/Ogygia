"""Actual next GET RESPONSE CPU configuration, not receive-DMA success."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.sim_dma import SIMDMAChannel, RECEIVE_STORES, START
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    image,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_RECEIVE_DMA_STATE')
    if not image or not path:pytest.skip('external image and genuine GET RESPONSE programming archive required')
    path=Path(path)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    machine=load_state(OT208Machine(image,profile),path)
    assert machine.cpu.reg(15)==0x080DC24C and machine.instruction_clock()==86175928
    return SimpleNamespace(machine=machine,firmware=image,profile=profile,archive=path)


@pytest.fixture
def f(actual):
    m=actual.machine
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        card=deepcopy(m.virtual_sim_card.snapshot()),idle=deepcopy(m.board.dma.snapshot()))
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base <= address < address+size <= base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('DMA source attempted a device read')
    f.owner=SIMDMAChannel(f.image,memory_read=read,registers=lambda n:f.regs[n],
        card_snapshot=lambda:f.card,idle_snapshot=lambda:f.idle,enabled=True)
    for field in ('_registers','_records','_completed','_card_proof','_idle_proof'):
        setattr(f.owner,field,deepcopy(getattr(m.sim_dma,field)))
    return f


def write(f,index=0,**changes):
    address,pc=RECEIVE_STORES[index]
    f.regs[15],f.regs[1],f.regs[5],f.regs[0]=pc,0x247A8,0x40018,22
    return f.owner.write_override(**(dict(address=address,width=4,value=(0x247A8,0x40018,22)[index],
        pc=pc,sp=0x2459C)|changes))


def test_actual_receive_programming_preserves_first_transfer_and_never_moves_bytes(f):
    previous=deepcopy(f.owner._completed)
    first=deepcopy(f.owner._records)
    memory=bytes(f.low),bytes(f.sram)
    for index in range(3):assert write(f,index)
    snapshot=f.owner.snapshot()
    assert snapshot['captured_configuration_writes']==6 and snapshot['accepted_starts']==1
    assert f.owner._completed==previous and f.owner._records[:3]==first
    assert memory==(bytes(f.low),bytes(f.sram))
    assert f.owner.next_deadline() is None and f.card['t0_commands']==1
    f.owner.validate_state()


@pytest.mark.parametrize('changes',[dict(width=2),dict(value=True),dict(value=0x2476D),
    dict(pc=0x080DC22A),dict(sp=0x245D4)])
def test_fresh_receive_width_address_direction_and_caller_remain_required(f,changes):
    before=f.owner.snapshot()
    with pytest.raises(Trap):write(f,**changes)
    assert f.owner.snapshot()==before


@pytest.mark.parametrize('field,value',[('tx',[0xA0,0xC0,0,0,21]),('t0_commands',0),
    ('data_writes',9),('pending_kind','t0'),('irq_asserted',True)])
def test_native_completed_select_and_fresh_header_cannot_be_replaced(f,field,value):
    f.card[field]=value
    with pytest.raises(Trap):write(f)
    assert len(f.owner._records)==3


def test_first_group_and_parent_history_must_remain_unchanged_between_stores(f):
    write(f)
    f.card['data_writes']+=1
    with pytest.raises(Trap):write(f,1)
    assert len(f.owner._records)==4


def test_actual_native_receive_configuration_runs_normal_board_and_complete_roundtrip(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    before=deepcopy((m.virtual_sim_card.snapshot(),m.sim_dma._completed,m.sim_dma._records))
    def stop(uc,pc,size,user):m.pending=('stop','native_receive_configured');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080DC3C2,end=0x080DC3C2)
    result=m.run(1,quantum=500)
    m.uc.hook_del(hook)
    assert result=='native_receive_configured'
    assert m.sim_dma.snapshot()['captured_configuration_writes']==6 and m.sim_dma.snapshot()['accepted_starts']==1
    assert before==(m.virtual_sim_card.snapshot(),m.sim_dma._completed,m.sim_dma._records[:3])
    path=tmp_path/'receive-configured.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']
    # No receive DMA contract or second START is implied by its configuration.
    with pytest.raises(Trap):m.sim_dma.write_override(START,4,0x8000,pc=0x080DC5E2,sp=0x245CC)
