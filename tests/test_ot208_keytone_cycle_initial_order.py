"""Third-tone context from the actual original-order fourth program."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_keytone_cycle import VirtualKeytoneCycle
from ot208.virtual_keytone_start import ADDRESS,IDLE_PC,FRAME_SP
from ot208.programming_cycle_request import digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_CYCLE_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine original-order fourth-program E6 archive required')
    root=Path(value);archive=root/'before_third_tone.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='26404db4671346ca3ed9467813d42de6e82914135310e0638376261667de3fa6'
    d=json.loads((root/'diagnostic.json').read_text());p=json.loads((root/'proof.json').read_text())
    assert p['error'] is None and p['source_changes']==[]
    m=load_state(OT208Machine(firmware,OT208Profile(**d['settings'])),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210803294,388271099,IDLE_PC)
    return m


@pytest.fixture
def f(actual):
    m=actual
    c=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        word=[3,0xFFFF],clock=m.device_clock(),state=deepcopy(m.board.sherif.snapshot()),
        program=deepcopy(m.native_audio_programming_cycle.snapshot()),shutdown=deepcopy(m.analog_shutdown_output_cycle.snapshot()),
        analog=deepcopy(m.analog_audio_power_request.snapshot()),stop=deepcopy(m.virtual_third_wt_stop_service.snapshot()),
        stops=[deepcopy(o.snapshot()) for o in (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service)],
        starts=[deepcopy(o.snapshot()) for o in (m.virtual_keytone_start,m.virtual_second_keytone_start)],
        initial=deepcopy(m.virtual_initial_playback_ack.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()))
    def read(a,n):
        if 0x08000000<=a<a+n<=0x08400000:return c.image[a-0x08000000:a-0x08000000+n]
        data,offset=(c.sram,a-0x40000000)if a>=0x40000000 else(c.low,a)
        return bytes(data[offset:offset+n])
    c.read=read
    c.owner=VirtualKeytoneCycle(c.image,memory_read=read,registers=lambda n:c.regs[n],
        authored_word=lambda:tuple(c.word),sherif_snapshot=lambda:c.state,
        sherif_write_count=lambda:c.state['counts']['writes'],programming_snapshot=lambda:c.program,
        shutdown_snapshot=lambda:c.shutdown,analog_power_snapshot=lambda:c.analog,stop_snapshot=lambda:c.stop,
        prior_stop_snapshots=(lambda:c.stops[0],lambda:c.stops[1]),
        prior_start_snapshots=(lambda:c.starts[0],lambda:c.starts[1]),initial_ack_snapshot=lambda:c.initial,
        afe_start_snapshot=lambda:c.afe,device_clock=lambda:c.clock,enabled=True)
    return c


def test_genuine_context_uses_current_player_and_owned_history_without_granting_input(f):
    before=deepcopy((f.owner.snapshot(),f.program,f.stop,f.stops,f.starts,f.analog))
    assert f.owner._ready() and f.owner._context(IDLE_PC,FRAME_SP,phase='idle')
    assert f.owner._predecessors() and f.owner._history(3)[0]==58762
    assert f.low[0x127D8]==3 and all(s['native_state2_observed']for s in (*f.stops,f.stop))
    assert (f.owner.snapshot(),f.program,f.stop,f.stops,f.starts,f.analog)==before


def test_freed_med_packet_and_ilm_are_never_functionally_reread(f):
    def protected(a,n):
        assert not any(a<end and start<a+n for start,end in ((0x12820,0x12844),(0x28078,0x28088)))
        return f.read(a,n)
    f.owner._read=protected
    assert f.owner._context(IDLE_PC,FRAME_SP,phase='idle') and f.owner._predecessors()


def test_idle0_is_one_labelled_input_and_keeps_authoritative3_and_old_budgets(f):
    before=deepcopy((f.state,f.word,f.stops,f.starts,f.initial,f.analog))
    assert f.owner.read_override(ADDRESS,2,pc=IDLE_PC,sp=FRAME_SP)==0
    s=f.owner.snapshot()
    assert s['issued_idle_inputs']==s['issued_test_inputs']==1 and s['issued_start_replies']==0
    assert s['request'] is s['native_sleep_call'] is None
    assert (f.state,f.word,f.stops,f.starts,f.initial,f.analog)==before
    with pytest.raises(Trap):f.owner.read_override(ADDRESS,2,pc=IDLE_PC,sp=FRAME_SP)


@pytest.mark.parametrize('bad',['missing','descriptor-hash','descriptor-bool','descriptor-id','source','prior-stop',
    'prior-open','prior-budget','parent-player','parent-request','parent-ilm','active-player','channels',
    'queue','flags','mask','program-output','request-digest'])
def test_exact_owned_program_and_native_retirements_are_required_before_input(f,bad):
    p=f.program['captured_native_request']['initial_followup_request']
    if bad=='missing':del f.program['captured_native_request']['initial_followup_request']
    elif bad=='descriptor-hash':p['evidence_sha256']='0'*64
    elif bad=='descriptor-bool':p['entry_registers'][5]=True
    elif bad=='descriptor-id':p['request_words'][7]^=0x10000;p['evidence_sha256']=digest({k:v for k,v in p.items()if k!='evidence_sha256'})
    elif bad=='source':p['source_history_sha256']='0'*64;p['evidence_sha256']=digest({k:v for k,v in p.items()if k!='evidence_sha256'})
    elif bad=='prior-stop':f.stops[0]['request']['address']=True
    elif bad=='prior-open':f.stops[1]['invalidating_stop_write']['pc']=0x080E90CE
    elif bad=='prior-budget':f.stops[0]['issued_notifications']=6
    elif bad=='parent-player':struct.pack_into('<I',f.low,FRAME_SP+0x14,0x12748)
    elif bad=='parent-request':struct.pack_into('<I',f.low,FRAME_SP+0x94,0x127D8)
    elif bad=='parent-ilm':struct.pack_into('<I',f.low,FRAME_SP+0x9C,0x28074)
    elif bad=='active-player':f.low[0x127D8]=2
    elif bad=='channels':f.low[0x1C54C+0x234]=1
    elif bad=='queue':f.low[0x45B7C]=5
    elif bad=='flags':f.low[0x45B78]=1
    elif bad=='mask':f.analog['partial_control_word']['unknown_mask']=0
    elif bad=='program-output':f.program['captured_notification']['value']=0x839
    elif bad=='request-digest':f.program['captured_notification']['proof']['request_sha256']='0'*64
    with pytest.raises(Trap):f.owner.read_override(ADDRESS,2,pc=IDLE_PC,sp=FRAME_SP)
    assert f.owner._idle is None and f.owner.snapshot()['issued_test_inputs']==0


def test_future_return_requires_actual_separate_cpu_outputs(f):
    with pytest.raises(Trap):f.owner._register_queue('sleep-return')
    assert f.owner.snapshot()['issued_test_inputs']==0
