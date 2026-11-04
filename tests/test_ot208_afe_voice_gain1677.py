"""Observed post-cancel VAG_CON command; no measured gain or speech result."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.afe_config import AFEConfiguration
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare

ADDRESS,STORE_PC=0x80500100,0x08183EA0


def test_observed_gain_control_is_an_ordinary_halfword_latch():
    owner=AFEConfiguration({ADDRESS:0x777});old=dict(owner.backing)
    assert owner.write_override(ADDRESS,2,0x1677)is True and owner.read_override(ADDRESS,2)==0x1677
    assert {k:v for k,v in owner.backing.items()if k!=ADDRESS}=={k:v for k,v in old.items()if k!=ADDRESS}
    assert owner.iir_request_count==owner.iir_request_clears==0


@pytest.mark.parametrize('width,value',[(1,0x1677),(4,0x1677),(True,0x1677),(2,True),(2,0x1676),(2,0xFFFF)])
def test_unobserved_gain_or_access_width_stays_diagnostic(width,value):
    owner=AFEConfiguration({ADDRESS:0x777});old=dict(owner.backing)
    with pytest.raises(Trap):owner.write_override(ADDRESS,width,value)
    assert owner.backing==old


@pytest.mark.parametrize('value',[0x1676,True,0xFFFF])
def test_unknown_retained_gain_word_cannot_be_read(value):
    owner=AFEConfiguration({ADDRESS:value})
    with pytest.raises(Trap):owner.read_override(ADDRESS,2)


def test_actual_post_cancel_native_strh_and_full_state_preserve_old_histories(tmp_path):
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_VOICE_GAIN1677_RUN')
    if not fw or not run:pytest.skip('external firmware and genuine post-cancel VAG_CON pre-store archive required')
    run=Path(run);path=run/'pre-gain1677.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='03d7ce88fe4693de47e267a006b90624cc56d204925ae1f1b079c9e592dfa6ab'
    p=json.loads((run/'pre-gain.json').read_text());assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'pre-gain-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    old=deepcopy((m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        [row.stop.snapshot()for row in m.audio_runtime_epochs.epochs],m.keypad.snapshot(),m.interrupts.snapshot()))
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    clocks=m.instruction_clock(),m.device_clock()
    assert m.cpu.reg(15)==STORE_PC and m.cpu.reg(2)==0x1677 and m.cpu.reg(5)==ADDRESS and m.board.config[ADDRESS]==0x777
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==STORE_PC+2
    assert (m.instruction_clock(),m.device_clock())==(clocks[0]+1,clocks[1]+1)
    assert m.board.config[ADDRESS]==0x1677
    assert old==(m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        [row.stop.snapshot()for row in m.audio_runtime_epochs.epochs],m.keypad.snapshot(),m.interrupts.snapshot())
    assert ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    target=tmp_path/'actual-gain1677.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
