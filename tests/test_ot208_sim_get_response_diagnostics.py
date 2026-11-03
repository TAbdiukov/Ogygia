"""Fresh second-command discard with first native history/uncertainty retained."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_sim_t0_diagnostics import BASE,STATUS_PC,GATE_PC,FRAME_SP
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_opaque_sim_t0_diagnostics import native


@pytest.fixture(scope='module')
def actual():
    image,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_GET_RESPONSE_DEBUG_STATE')
    if not image or not path:pytest.skip('external image and genuine GET RESPONSE diagnostic state required')
    path=Path(path)
    profile=OT208Profile(**json.loads((path.parent/'diagnostic.json').read_text())['settings'])
    machine=load_state(OT208Machine(image,profile),path)
    assert machine.cpu.reg(15)==STATUS_PC and machine.instruction_clock()==86176770
    assert machine.opaque_sim_t0_diagnostics.snapshot()['unknown_bytes']==[]
    assert machine.opaque_sim_t0_diagnostics.snapshot()['known_overwrite_bytes']==10
    return SimpleNamespace(machine=machine,firmware=image,profile=profile,archive=path)


def test_actual_second_logger_keeps_original_history_and_new_unknowns_through_full_state(actual,tmp_path):
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    owner=m.opaque_sim_t0_diagnostics
    first=deepcopy(dict(entry=owner._entry,frame=owner._frame,card_proof=owner._proof,
        dma_proof=owner._virtual_proof,writes=owner._writes,reads=owner._reads,stores=owner._write_index,
        completed=True,unknown_bytes_at_archive=[],known_overwrite_bytes=10))
    peers=deepcopy((m.virtual_sim_card.snapshot(),m.sim_dma.snapshot()))
    m.run(1,quantum=84)
    assert m.cpu.reg(15)==GATE_PC+2 and owner._completed and owner._epoch_id==1
    assert owner._epoch_records==[first]
    assert peers==(m.virtual_sim_card.snapshot(),m.sim_dma.snapshot())
    state=owner.snapshot()
    assert state['admitted_opaque_reads']==4 and state['stack_writes_observed']==state['expected_stack_writes']==52
    assert len(state['unknown_bytes'])==10 and state['known_overwrite_bytes']==10
    json.dumps(m.diagnostic('second_logger_complete'))
    with pytest.raises(Trap):m.read(FRAME_SP-100,2)
    assert owner.read_override(BASE+0x74,2,pc=0x081A94B0,sp=FRAME_SP) is None
    path=tmp_path/'second-logger.ppst'
    save_state(m,path)
    clone=load_state(OT208Machine(a.firmware,a.profile),path)
    assert compare(m,clone)['equal']
    with pytest.raises(Trap):clone.read(FRAME_SP,2)


@pytest.mark.parametrize('target,field,value',[('dma','captured_configuration_writes',3),
    ('dma','accepted_starts',0),('card','t0_commands',0),('card','data_writes',5),
    ('card','irq_asserted',True)])
def test_actual_new_command_provenance_must_match_without_mutating_first_epoch(actual,target,field,value):
    # Explicit source-snapshot double; no runtime/model state is rewritten.
    a=actual
    m=load_state(OT208Machine(a.firmware,a.profile),a.archive)
    owner=m.opaque_sim_t0_diagnostics
    changed=deepcopy((m.sim_dma if target=='dma' else m.virtual_sim_card).snapshot())
    changed[field]=value
    if target=='dma':owner._virtual=lambda:changed
    else:owner._sim=lambda:changed
    before=owner.snapshot()
    with pytest.raises(Trap):owner.read_override(BASE+0x74,2,pc=STATUS_PC,sp=FRAME_SP)
    assert owner.snapshot()==before and owner._epoch_records==[]


def test_original_second_logger_differentials_leave_only_same_saved_halfwords(actual):
    m=actual.machine
    base=SimpleNamespace(image=m.firmware.data,low=m.diagnostic_memory_read(0,0x100000),
        sram=m.diagnostic_memory_read(0x40000000,0xA000),regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr,card=m.virtual_sim_card.snapshot(),dma=m.sim_dma.snapshot())
    states=[]
    for values in ((0,0),(0xFFFF,0),(0,0xFFFF),(0x1256,0xB69A)):
        f=SimpleNamespace(**vars(base))
        native(f,varying=values) # Deliberate isolated scalar assignments, never live SIM status.
        from tests.test_ot208_opaque_sim_t0_diagnostics import REGS
        from unicorn import arm_const as a
        states.append((f.path,tuple(f.cpu.reg_read(reg) for reg in REGS),f.cpu.reg_read(a.UC_ARM_REG_CPSR),
            bytes(f.cpu.mem_read(0,0x100000))))
    for state in states[1:]:
        assert state[:3]==states[0][:3]
        changed={n for n,(x,y) in enumerate(zip(state[3],states[0][3])) if x!=y}
        assert changed<={FRAME_SP+offset+b for offset in (0,-24,-64,-68,-100) for b in (0,1)}
