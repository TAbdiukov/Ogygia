"""Ordinary AFE_AAC_CON routing, with an actual native H16 store proof."""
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

ADDRESS=0x80500204


@pytest.mark.parametrize('voice,audio',[(0,0),(1,0),(0,1),(1,1)])
def test_documented_routing_is_a_reusable_latch_without_an_operation_completion(voice,audio):
    backing={0x80400000:voice,0x80400020:audio}
    owner=AFEConfiguration(backing)
    for value in(0x1120,0x1240,0x1240,0x1120):
        assert owner.write_override(ADDRESS,2,value)
        assert owner.read_override(ADDRESS,2)==value
    assert backing[0x80400000]==voice and backing[0x80400020]==audio
    # Printed primary310: R/W13,12,10:0; reserved15:14/11 stay clear.
    assert 0x1240&0xC800==0 and (0x1240>>8)&7==2 and (0x1240>>5)&7==2


@pytest.mark.parametrize('width',[1,4,True,2.0])
def test_audio_buffer_route_preserves_halfword_width(width):
    owner=AFEConfiguration({});before=deepcopy(owner.backing)
    with pytest.raises(Trap,match='width'):owner.write_override(ADDRESS,width,0x1240)
    with pytest.raises(Trap,match='width'):owner.read_override(ADDRESS,width)
    assert owner.backing==before


@pytest.mark.parametrize('value',[0x1241,0x1A40,0x3240,0xFFFF,True,4672.0])
def test_unobserved_values_are_not_a_generic_analog_shadow(value):
    owner=AFEConfiguration({});before=deepcopy(owner.backing)
    with pytest.raises(Trap):owner.write_override(ADDRESS,2,value)
    assert owner.backing==before


def test_actual_native_voice_dac_buffer_route_store_and_whole_state_roundtrip(tmp_path):
    from tests.ot208_state_comparison import compare
    from unicorn import UC_HOOK_CODE
    fw,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_AUDIO_BUFFER_RUN')
    if not fw or not root:pytest.skip('external unlocked image and genuine pre-AAC route store archive required')
    root=Path(root);path=root/'pre-buffer-config.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='25f4aeb8ea7173c438da1b0de9b0d69456bf25a0f2845bf2dd0655c2496d4982'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['error']is None and proof['source_changes']==[] and proof['new_contacts']is False
    profile=OT208Profile(**json.loads((root/'pre-buffer-config-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path);row=m.audio_runtime_epochs.active
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206931173,470671457,0x08184166)
    assert m.board.config[ADDRESS]==0x1120 and m.cpu.reg(0)==0x1240 and m.cpu.reg(2)==0x80500200
    before=deepcopy((row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),row.program.snapshot(),
        row.tone.snapshot(),m.analog_audio_power_request.snapshot(),m.board.sherif.snapshot()))
    low,sram=m.diagnostic_memory_read(0,0x100000),m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','native_audio_buffer_voice_route');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x08184168,end=0x08184168)
    try:assert m.run(1,quantum=10)=='native_audio_buffer_voice_route'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock())==(206931174,470671458)
    assert m.board.config[ADDRESS]==0x1240
    assert (row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),row.program.snapshot(),
        row.tone.snapshot(),m.analog_audio_power_request.snapshot(),m.board.sherif.snapshot())==before
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert row.tone.snapshot()['issued_start_replies']==0 and row.tone.snapshot()['native_sleep_return']is None
    assert m.native_key_event_count==20 and not m.keypad.pressed
    target=tmp_path/'native-buffer-route.ppst';save_state(m,target)
    clone=load_state(OT208Machine(fw,profile),target);assert compare(m,clone)['equal']
