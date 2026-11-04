"""Observed VAC_CON0 routing output, without ADC/gain/engine replies."""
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

ADDRESS,STORE_PC=0x80500104,0x081B34AC


def test_ordinary_authored_headset_config_is_a_halfword_latch():
    backing={ADDRESS:0x40};owner=AFEConfiguration(backing)
    old={k:v for k,v in backing.items()if k!=ADDRESS}
    assert owner.write_override(ADDRESS,2,0x8C0)is True
    assert owner.read_override(ADDRESS,2)==0x8C0 and backing[ADDRESS]==0x8C0
    assert {k:v for k,v in backing.items()if k!=ADDRESS}==old
    assert not owner.iir_request_count and not owner.iir_request_clears


@pytest.mark.parametrize('width,value',[(1,0x8C0),(4,0x8C0),(True,0x8C0),(2,True),(2,0x880),(2,0x900),(2,0xFFFF)])
def test_changed_width_or_unobserved_config_stays_diagnostic(width,value):
    backing={ADDRESS:0x40};owner=AFEConfiguration(backing);old=deepcopy(backing)
    with pytest.raises(Trap):owner.write_override(ADDRESS,width,value)
    assert backing==old


@pytest.mark.parametrize('value',[0x880,0x900,True])
def test_unestablished_retained_words_do_not_gain_read_authority(value):
    owner=AFEConfiguration({ADDRESS:value})
    with pytest.raises(Trap):owner.read_override(ADDRESS,2)


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STANDALONE_MIC_CONFIG_RUN')
    if not fw or not run:pytest.skip('external image and genuine standalone VAC_CON0 pre-store state required')
    run=Path(run);path=run/'pre-standalone-gain8c0.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='97cd6d3f67c53ed8c6087c73cc69c6b87bf08b4f75b248062b45d20affa94a84'
    p=json.loads((run/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'diagnostic.json').read_text())['settings'])
    return fw,profile,path


def test_actual_one_instruction_changes_only_authored_config_then_restores_every_node(actual,tmp_path):
    fw,profile,path=actual;m=load_state(OT208Machine(fw,profile),path)
    old=deepcopy((m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        m.voice_afe_requests.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot()))
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    clocks=m.instruction_clock(),m.device_clock()
    assert m.cpu.reg(15)==STORE_PC and m.cpu.reg(0)==0x8C0 and m.board.config[ADDRESS]==0x40
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==STORE_PC+2
    assert (m.instruction_clock(),m.device_clock())==(clocks[0]+1,clocks[1]+1)
    assert m.board.config[ADDRESS]==0x8C0 and m.board.config[0x80500108]==0x84
    assert old==(m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        m.voice_afe_requests.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot())
    assert ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    target=tmp_path/'actual-mic8c0.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
    # Three following original instructions read84, OR40, then branch to the
    # next STRH. This test stops before that separate native output.
    assert m.run(1,quantum=3)=='budget_exhausted'and m.cpu.reg(15)==0x081B34BC and m.cpu.reg(0)==0xC4
    assert m.board.config[0x80500108]==0x84
