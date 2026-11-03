"""Exact saved-hook replay is host idempotence, never another native return."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shutdown_lifecycle import ENTRY_PC,HOOK_PCS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_shutdown_lifecycle import image,f,stages


@pytest.mark.parametrize('index',range(7))
def test_synthetic_exact_pre_instruction_checkpoint_replay_keeps_original_receipts(f,index):
    """Existing metadata doubles; no native NV/FS function is executed."""
    stages(f,through=index)
    row=f.owner.snapshot()['calls'][-1]
    # The old helper also simulates the driver's PUSH after its ENTRY receipt;
    # restore the explicit synthetic pre-instruction operands for this test.
    f.regs[:]=row['registers']
    before=f.owner.snapshot()
    assert f.owner.observe_instruction(HOOK_PCS[index])is False
    assert f.owner.snapshot()==before
    f.owner.validate_state()


@pytest.mark.parametrize('bad',['later-clock','backward-clock','register','frame','task','request','storage','code','earlier-pc','rtc'])
def test_replay_cannot_accept_a_changed_or_later_native_boundary(f,bad):
    stages(f,through=1)
    pc=HOOK_PCS[1]
    if bad=='later-clock':f.tick+=1
    elif bad=='backward-clock':f.tick-=1
    elif bad=='register':f.regs[0]^=1
    elif bad=='frame':f.low[f.regs[13]]^=1
    elif bad=='task':f.low[0x10010]^=1
    elif bad=='request':f.low[0x96A3D]=0
    elif bad=='storage':f.storage['nor_program_requests']+=1
    elif bad=='code':f.image[ENTRY_PC-0x08000000]^=1
    elif bad=='earlier-pc':pc=f.regs[15]=ENTRY_PC
    else:f.owner._rtc_commands=[{'device_tick':f.tick}]
    before=deepcopy(f.owner.snapshot())
    with pytest.raises(Trap):f.owner.observe_instruction(pc)
    assert f.owner.snapshot()==before


def test_genuine_saved_entry_resumes_original_push_once_and_roundtrips_all_receipts(tmp_path):
    firmware,state=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_SHUTDOWN_ENTRY_STATE'))
    if not firmware or not state:
        pytest.skip('external image and genuine native shutdown entry archive required')
    state=Path(state);profile=OT208Profile(**json.loads(state.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),state)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(222102619,546463451,ENTRY_PC)
    before=m.native_shutdown_lifecycle.snapshot()
    assert len(before['calls'])==1 and before['accepted_rtc_commands']==[]
    def stop(cpu,pc,size,user):
        if m.pending is None:m.pending=('stop','native_shutdown_entry_push');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=ENTRY_PC+2,end=ENTRY_PC+2)
    try:assert m.run(1,quantum=100)=='native_shutdown_entry_push'
    finally:m.uc.hook_del(hook)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(222102620,546463452,ENTRY_PC+2)
    assert m.native_shutdown_lifecycle.snapshot()==before
    path=tmp_path/'after-actual-entry-push.ppst';save_state(m,path)
    clone=load_state(OT208Machine(firmware,profile),path)
    proof=compare(m,clone)
    assert proof['equal'],proof['differences']
    assert clone.native_shutdown_lifecycle.snapshot()==before
