"""Installed standalone Voice1 echo; old MIDI histories remain untouched."""
from copy import deepcopy
import os

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.opaque_voice_limiter_bit0 import ADDRESS,GATE_PC
from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_voice_limiter_standalone import actual


@pytest.fixture(scope='module')
def completed(actual,tmp_path_factory):
    m=actual;owner=m.opaque_voice_limiter_bit0
    stops=[m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service,
        *(row.stop for row in m.audio_runtime_epochs.epochs)]
    old_stops=[deepcopy(stop.snapshot())for stop in stops]
    voice=deepcopy(m.voice_afe_requests.snapshot());contacts=deepcopy(m.keypad.snapshot())
    irq=deepcopy(m.interrupts.snapshot());clocks=m.instruction_clock(),m.device_clock()
    memory=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    def boundary(uc,pc,width,user):
        if m.pending is None and owner._completed:
            m.pending=('stop','actual_standalone_limiter_gate');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=GATE_PC,end=GATE_PC)
    try:assert m.run(1,quantum=32)=='actual_standalone_limiter_gate'
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==GATE_PC and m.cpu.reg(0)==0x10 and m.cpu.reg(1)==2 and m.cpu.cpsr==0x20000033
    assert (m.instruction_clock(),m.device_clock())==(clocks[0]+9,clocks[1]+9)
    assert [stop.snapshot()for stop in stops]==old_stops and m.voice_afe_requests.snapshot()==voice
    assert m.keypad.snapshot()==contacts and m.interrupts.snapshot()==irq
    assert memory==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.voice_limiter_stop_snapshot() is None
    assert m.board.sherif.word_known_mask(ADDRESS)==1
    path=tmp_path_factory.mktemp('standalone-limiter')/'closed.ppst';save_state(m,path)
    return m,path


def test_actual_standalone_echo_then_normal_complete_state_restore(completed):
    m,path=completed;clone=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
    owner=clone.opaque_voice_limiter_bit0;owner.validate_state()
    assert owner.snapshot()['unknown_mask']==0xFFFE and owner._source['standalone_voice_source']['unissued_stop_source']['request'] is None
    assert clone.audio_runtime_epochs.active.stop._pre is None and clone.audio_runtime_epochs.active.stop._request is None


def test_partial_limiter_word_still_cannot_be_read_as_physical_fullword(completed):
    m,_=completed;owner=m.opaque_voice_limiter_bit0;before=deepcopy(owner.snapshot())
    with pytest.raises(Trap):m.board.read_value(ADDRESS,2)
    assert owner.snapshot()==before and m.board.sherif.word_known_mask(ADDRESS)==1


@pytest.mark.parametrize('kind',['source','authority','root'])
def test_creator_rejects_missing_source_partial_authority_or_root(completed,tmp_path,kind):
    m,_=completed;owner=m.opaque_voice_limiter_bit0
    old=deepcopy(owner._source),m.board.sherif._known_masks[ADDRESS]
    try:
        if kind=='source':owner._source.pop('standalone_voice_source')
        elif kind=='authority':m.board.sherif._known_masks[ADDRESS]=0xFFFF
        else:m.opaque_voice_limiter_bit0=None
        with pytest.raises(ValueError):save_state(m,tmp_path/(kind+'.ppst'))
    finally:
        owner._source=old[0];m.board.sherif._known_masks[ADDRESS]=old[1];m.opaque_voice_limiter_bit0=owner
    owner.validate_state()
