"""Installed first standalone24 and ordinary complete archives, no13 credit."""
from copy import copy,deepcopy
import os
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.voice_dac_route_requests import VAPDN,ROUTE_PC,PORT
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_voice_dac_standalone import actual


def retained(m):
    return deepcopy(dict(analog=m.analog_audio_power_request.snapshot(),bias=m.voice_analog_bias_request.snapshot(),
        voice=m.voice_afe_requests.snapshot(),limiter=m.opaque_voice_limiter_bit0.snapshot(),
        stops=[o.snapshot()for o in(m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,
            m.virtual_third_wt_stop_service,*(row.stop for row in m.audio_runtime_epochs.epochs))],
        tones=[row.tone.snapshot()for row in m.audio_runtime_epochs.epochs],
        contacts=m.keypad.snapshot(),irq=m.interrupts.snapshot(),keys=m.native_key_event_count))


@pytest.fixture(scope='module')
def captured(actual,tmp_path_factory):
    m=actual;owner=m.voice_dac_route_requests
    assert set(m.voice_dac_route_source_snapshot())=={'voice','limiter'}
    old=retained(m);clocks=m.instruction_clock(),m.device_clock()
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==ROUTE_PC+2 and (m.instruction_clock(),m.device_clock())==(clocks[0]+1,clocks[1]+1)
    assert owner._route is not None and owner._analog_request is None and m.board.config[VAPDN]==0x24
    assert m.board.config[PORT]==0xFF and retained(m)==old
    assert ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    owner.validate_state()
    path=tmp_path_factory.mktemp('standalone24-machine')/'first24.ppst';save_state(m,path)
    return m,path


@pytest.mark.parametrize('kind',['missing','wrong','split','too-early','bias-source','bias-count'])
def test_issued_bias_history_cannot_borrow24_without_its_valid_later_owner(captured,kind):
    m,_=captured;bias=copy(m.voice_analog_bias_request);bias._requests=deepcopy(bias._requests)
    foreign=m.voice_dac_route_requests
    if kind=='missing':foreign=None
    elif kind=='wrong':foreign=SimpleNamespace(enabled=True,backing=bias.backing,_route=foreign._route)
    elif kind=='split':foreign=copy(foreign);foreign.backing=dict(foreign.backing)
    elif kind=='too-early':
        foreign=copy(foreign);foreign._route=deepcopy(foreign._route)
        foreign._route['proof']['device_tick']=bias._requests[-1]['device_tick']
    elif kind=='bias-source':bias._requests[-1]['parent_request_sha256']='0'*64
    else:bias._requests.pop()
    with pytest.raises(ValueError):bias.validate_state(shared_control_owner=foreign)


def test_actual_standalone24_then_full_graph_restore_has_no_midi_parent(captured):
    m,path=captured;clone=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
    route=clone.voice_dac_route_requests.snapshot()
    assert route['mcu_vapdn_requests']==1 and route['mcu_analog_requests']==0
    assert 'stop_request_sha256'not in route['captured_route']['proof']
    assert clone.audio_runtime_epochs.active.stop._request is None
    assert len(clone.voice_analog_bias_request._requests)==3
    assert clone.voice_analog_bias_request._requests[-1]['value']==0
    assert clone.board.config[VAPDN]==0x24


def test_standalone24_does_not_supply_physical_readback(captured):
    m,_=captured;old=retained(m),m.voice_dac_route_requests.snapshot()
    with pytest.raises(Trap):m.board.read_value(VAPDN,2)
    assert (retained(m),m.voice_dac_route_requests.snapshot())==old


@pytest.mark.parametrize('kind',['source','limiter','analog','root'])
def test_creator_rejects_detached_standalone_source_or_foreign_latch_owner(captured,tmp_path,kind):
    m,_=captured;owner=m.voice_dac_route_requests
    old=deepcopy(owner._route),m.opaque_voice_limiter_bit0._completed,m.board.config[PORT]
    try:
        if kind=='source':owner._route['proof']['standalone_voice_source']['limiter_source_sha256']='0'*64
        elif kind=='limiter':m.opaque_voice_limiter_bit0._completed=False
        elif kind=='analog':m.board.config[PORT]=0x1C
        else:m.voice_dac_route_requests=None
        with pytest.raises(ValueError):save_state(m,tmp_path/(kind+'.ppst'))
    finally:
        owner._route=old[0];m.opaque_voice_limiter_bit0._completed=old[1]
        m.board.config[PORT]=old[2];m.voice_dac_route_requests=owner
    owner.validate_state()
