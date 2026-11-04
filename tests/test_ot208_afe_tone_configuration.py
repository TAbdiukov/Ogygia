"""Normal tone CON1 configuration is separate from pending engine status."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from phoneemu.errors import Trap
from phoneemu import savestates
from ot208.afe_config import AFEConfiguration
from ot208 import afe_pending_audio_start as pending
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from tests.test_ot208_afe_pending_audio_start import context,prepare,start,config_read,reassert


def complete(context):
    assert start(context)
    prepare(context,pending.CONFIG_READ_PC);assert config_read(context)==0x900
    prepare(context,pending.CONFIG_WRITE_PC);assert reassert(context)


@pytest.mark.parametrize('pc',[0,0x0817CB3E,0x081845A4,0x08000000,None])
def test_completed_start_receipt_delegates_latch_reads_for_all_callers(context,pc):
    complete(context);owner=context['policy'];passive=AFEConfiguration(context['backing'])
    before=owner.snapshot(),deepcopy(context['fir']),bytes(context['low']),bytes(context['sram'])
    assert owner.read_override(pending.CONFIGURATION,2,pc=pc) is None
    assert passive.read_override(pending.CONFIGURATION,2)==0x900
    assert (owner.snapshot(),context['fir'],bytes(context['low']),bytes(context['sram']))==before


@pytest.mark.parametrize('pc',[0,0x0817CB44,0x081845B0,0x08000000,None])
def test_tone_mute_ramp_output_is_retained_without_consuming_a_start_token(context,pc):
    complete(context);owner=context['policy'];passive=AFEConfiguration(context['backing'])
    before=owner.snapshot(),deepcopy(context['fir']),bytes(context['low']),bytes(context['sram'])
    assert owner.write_override(pending.CONFIGURATION,2,0x93C,pc=pc) is False
    assert passive.write_override(pending.CONFIGURATION,2,0x93C)
    assert passive.read_override(pending.CONFIGURATION,2)==0x93C
    assert context['backing'][pending.OPERATION]==1
    assert (owner.snapshot(),context['fir'],bytes(context['low']),bytes(context['sram']))==before
    with pytest.raises(Trap,match='readback'):owner.read_override(pending.OPERATION,2,pc=pc)


@pytest.mark.parametrize('width',[1,4,True,2.0])
def test_delegation_keeps_exact_halfword_width_and_old_pending_history(context,width):
    complete(context);owner=context['policy'];passive=AFEConfiguration(context['backing'])
    before=owner.snapshot(),dict(context['backing'])
    assert owner.read_override(pending.CONFIGURATION,width,pc=0x0817CB3E) is None
    with pytest.raises(Trap,match='width'):passive.read_override(pending.CONFIGURATION,width)
    assert owner.write_override(pending.CONFIGURATION,width,0x93C,pc=0x0817CB44) is False
    with pytest.raises(Trap,match='width'):passive.write_override(pending.CONFIGURATION,width,0x93C)
    assert (owner.snapshot(),context['backing'])==before


@pytest.mark.parametrize('value',[0x93D,0x93B,0xFFFF,True,0x93C+0.0])
def test_unseen_tone_configuration_values_are_not_an_address_wide_shadow(value):
    passive=AFEConfiguration({});before=passive.snapshot()
    with pytest.raises(Trap):passive.write_override(pending.CONFIGURATION,2,value)
    assert passive.snapshot()==before


@pytest.fixture(scope='module')
def native():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_AFE_TONE_RUN')
    if not image or not root:pytest.skip('external unlocked image and genuine SOS tone pre-read archive required')
    root=Path(root);path=root/'pre-configuration.ppst';proof=json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes']==[] and proof['new_contacts'] is False
    assert sha256(path.read_bytes()).hexdigest()=='8b5c8d139c3287a8a2dffb7b551f259eb86dcb89cbf06a26bea9318123e9c772'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return image,profile,path


def test_actual_native_tone_or3c_executes_read900_write93c_without_new_status(native,tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    image,profile,path=native;m=savestates.load_state(OT208Machine(image,profile),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206892785,470146012,0x0817CB3E)
    old=m.afe_pending_audio_start.snapshot(),m.virtual_initial_playback_ack.snapshot(),m.keypad.snapshot()
    programs=[epoch.program.snapshot()for epoch in m.audio_runtime_epochs.epochs]
    stops=[epoch.stop.snapshot()for epoch in m.audio_runtime_epochs.epochs]
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','native_tone_con1_written');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x0817CB46,end=0x0817CB46)
    try:assert m.run(1,quantum=100)=='native_tone_con1_written'
    finally:m.uc.hook_del(hook)
    assert m.board.config[pending.CONFIGURATION]==0x93C and m.board.config[pending.OPERATION]==1
    assert m.cpu.reg(0)==0x93C and m.cpu.reg(1)==0x3C and m.cpu.reg(15)==0x0817CB46
    assert (m.afe_pending_audio_start.snapshot(),m.virtual_initial_playback_ack.snapshot(),m.keypad.snapshot())==old
    for expected in programs:
        # This scalar reports the current shared latch, not a stored receipt.
        expected['med']['shared_configuration_word']=0x93C
    assert [epoch.program.snapshot()for epoch in m.audio_runtime_epochs.epochs]==programs
    assert [epoch.stop.snapshot()for epoch in m.audio_runtime_epochs.epochs]==stops
    assert m.native_key_event_count==20
    rows=[row for row in m.board.accesses if row['address']==pending.CONFIGURATION]
    assert [(row['direction'],row['width'],row['value'],row['pc'])for row in rows[-2:]]==[
        ('read',2,0x900,0x0817CB3E),('write',2,0x93C,0x0817CB44)]
    state=tmp_path/'native-tone-con1.ppst';savestates.save_state(m,state)
    clone=savestates.load_state(OT208Machine(image,profile),state)
    assert compare(m,clone)['equal']
