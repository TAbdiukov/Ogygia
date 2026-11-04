"""Actual VAC_CON1 bit6 configuration store, no audio/ADC result."""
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

ADDRESS,STORE_PC=0x80500108,0x081B34BC


def test_authored_resistor_config_is_a_halfword_latch():
    backing={ADDRESS:0x84};owner=AFEConfiguration(backing);old={k:v for k,v in backing.items()if k!=ADDRESS}
    assert owner.write_override(ADDRESS,2,0xC4)is True and owner.read_override(ADDRESS,2)==0xC4
    assert {k:v for k,v in backing.items()if k!=ADDRESS}==old
    assert owner.iir_request_count==owner.iir_request_clears==0


@pytest.mark.parametrize('width,value',[(1,0xC4),(4,0xC4),(True,0xC4),(2,True),(2,0x40),(2,0xC5),(2,0xFFFF)])
def test_unknown_config_or_width_cannot_mutate_latch(width,value):
    backing={ADDRESS:0x84};owner=AFEConfiguration(backing);old=deepcopy(backing)
    with pytest.raises(Trap):owner.write_override(ADDRESS,width,value)
    assert backing==old


@pytest.mark.parametrize('value',[0,0x40,0xC5])
def test_unestablished_current_word_remains_diagnostic(value):
    owner=AFEConfiguration({ADDRESS:value})
    with pytest.raises(Trap):owner.read_override(ADDRESS,2)


def test_actual_native_c4_store_preserves_all_old_outputs_and_complete_state(tmp_path):
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STANDALONE_RESISTOR_RUN')
    if not fw or not run:pytest.skip('external firmware and actual VAC_CON1 C4 pre-store archive required')
    run=Path(run);path=run/'pre-vac-con1-c4.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='4de9f0392a381a96ef2f30814622eab26440492394006ea132d51b992308000c'
    p=json.loads((run/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    old=deepcopy((m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        m.voice_analog_bias_request.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot()))
    ram=m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    clock=m.instruction_clock(),m.device_clock()
    assert m.cpu.reg(15)==STORE_PC and m.cpu.reg(0)==0xC4 and m.cpu.reg(2)==ADDRESS and m.board.config[ADDRESS]==0x84
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==STORE_PC+2
    assert (m.instruction_clock(),m.device_clock())==(clock[0]+1,clock[1]+1)
    assert m.board.config[ADDRESS]==0xC4 and m.board.config[0x80500104]==0x8C0
    assert old==(m.voice_dac_route_requests.snapshot(),m.analog_audio_power_request.snapshot(),
        m.voice_analog_bias_request.snapshot(),m.opaque_voice_limiter_bit0.snapshot(),m.keypad.snapshot(),m.interrupts.snapshot())
    assert ram==m.diagnostic_memory_read(0,0x100000)+m.diagnostic_memory_read(0x40000000,0xA000)
    target=tmp_path/'actual-vac1-c4.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
