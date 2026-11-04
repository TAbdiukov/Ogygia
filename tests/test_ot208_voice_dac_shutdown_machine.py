"""Installed native zero/clobber, retained13 authority and complete archives."""
from copy import deepcopy
import os

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.opaque_voice_dac_shutdown import ADDRESS,READ_PC,GATE_PC,KEY
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_voice_dac_shutdown import actual


def old_histories(m):
    return deepcopy(dict(voice=m.voice_dac_route_requests.snapshot(),limiter=m.opaque_voice_limiter_bit0.snapshot(),
        old_read=m.opaque_voice_analog_nonzero_read.snapshot(),
        stops=[o.snapshot()for o in(m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service,
            *(row.stop for row in m.audio_runtime_epochs.epochs))],contacts=m.keypad.snapshot(),
        keys=m.native_key_event_count,irq=m.interrupts.snapshot()))


@pytest.fixture(scope='module')
def closed(actual,tmp_path_factory):
    m=actual;owner=m.opaque_voice_dac_shutdown
    old=old_histories(m);analog=m.analog_audio_power_request.snapshot();clocks=m.instruction_clock(),m.device_clock()
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    def gate(uc,pc,width,user):
        if m.pending is None and owner._completed and m._active_opaque_control is None:
            m.pending=('stop','native_voice_zero_closed');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,gate,begin=GATE_PC,end=GATE_PC)
    try:assert m.run(1,quantum=64)=='native_voice_zero_closed'
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==GATE_PC and m.cpu.reg(0)==0x14 and m.cpu.reg(2)==0 and m.cpu.cpsr==0x20000033
    assert (m.instruction_clock(),m.device_clock())==(clocks[0]+11,clocks[1]+11)
    assert owner._read_tick==clocks[1]+1 and owner._receipt['proof']['device_tick']==clocks[1]+9
    assert owner._receipt==m.analog_audio_power_request._voice_dac_shutdown
    assert old_histories(m)==old and ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    now=m.analog_audio_power_request.snapshot()
    for k,v in analog.items():
        if k not in('authored_configuration_word','partial_control_word'):assert now[k]==v
    assert now[KEY]==owner._receipt and now['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=65504)
    path=tmp_path_factory.mktemp('voice-zero-machine')/'closed.ppst';save_state(m,path)
    return m,path


def test_actual_native_zero_gate_then_every_node_and_callback_restores(closed):
    m,path=closed;clone=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
    owner=clone.opaque_voice_dac_shutdown
    assert owner._regs.__self__ is clone.cpu and owner._record.__self__ is clone.analog_audio_power_request
    assert owner._source['analog']['authored_configuration_word']==0x13 and clone.board.config[ADDRESS]==0
    assert clone.analog_audio_power_request._voice_dac_route==owner._source['analog']['captured_voice_dac_route_request']


def test_zero_does_not_grant_a_full_physical_read_or_reset_an_old_budget(closed):
    m,path=closed;clone=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    old=old_histories(clone),clone.opaque_voice_dac_shutdown.snapshot(),clone.analog_audio_power_request.snapshot()
    with pytest.raises(Trap):clone.board.read_value(ADDRESS,2)
    assert (old_histories(clone),clone.opaque_voice_dac_shutdown.snapshot(),clone.analog_audio_power_request.snapshot())==old


@pytest.mark.parametrize('kind',['root','receipt','source','frame','dual','authority','word-type'])
def test_creator_rejects_missing_or_changed_real_zero_history(closed,tmp_path,kind):
    m,_=closed;owner=m.opaque_voice_dac_shutdown;analog=m.analog_audio_power_request
    original=deepcopy(owner._receipt),deepcopy(owner._source),owner._frame,owner._global_store,deepcopy(analog._voice_dac_shutdown),m.board.config[ADDRESS]
    try:
        if kind=='root':m.opaque_voice_dac_shutdown=None
        elif kind=='receipt':owner._receipt=None
        elif kind=='source':owner._source['analog']['captured_voice_dac_route_request']['value']=0
        elif kind=='frame':owner._frame=bytes(80)
        elif kind=='dual':owner._global_store=False
        elif kind=='authority':analog._voice_dac_shutdown=None
        else:m.board.config[ADDRESS]=False
        with pytest.raises(ValueError):save_state(m,tmp_path/(kind+'.ppst'))
    finally:
        owner._receipt,owner._source,owner._frame,owner._global_store,analog._voice_dac_shutdown,m.board.config[ADDRESS]=original
        m.opaque_voice_dac_shutdown=owner
    owner.validate_state()
