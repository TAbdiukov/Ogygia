"""Real cold12700 follow-up outputs, separate from any new tone test input."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_second_upsample_fir_copy import DSPSecondUpsampleFIRCopy
from ot208.dsp_upsample_fir_copy import DESTINATION,STORE_PC,FRAME_SP,SOURCE
from ot208.wt_stop_object import followup_object
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_COLD_FIRST_TONE_FIR_RUN')
    if not image or not root:pytest.skip('external unlocked image and genuine cold next-FIR state required')
    root=Path(root);path=root/'pre-second-fir.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='49a83aababb26cbc94be723525d1325b7dfa988cc489f170703d659925852bba'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None
    m=savestates.load_state(OT208Machine(image,OT208Profile(**proof['profile'])),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85656486,147164525,STORE_PC)
    assert m.virtual_keytone_start.snapshot()['issued_start_replies']==0
    return m


@pytest.fixture
def fixture(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n)for n in range(16)],
        first=deepcopy(m.dsp_upsample_fir_copy.snapshot()),analog=deepcopy(m.analog_audio_power_request.snapshot()),
        low2=deepcopy(m.opaque_analog_audio_power_low2_clear.snapshot()),
        wt=deepcopy(m.virtual_wt_stop_service.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()))
    def read(address,size):
        for start,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if start<=address<address+size<=start+len(data):return bytes(data[address-start:address-start+size])
        pytest.fail('ordinary guard escaped into MMIO')
    f.owner=DSPSecondUpsampleFIRCopy(f.image,memory_read=read,registers=lambda n:f.regs[n],
        first_copy_snapshot=lambda:f.first,analog_power_snapshot=lambda:f.analog,
        low2_clear_snapshot=lambda:f.low2,wt_stop_snapshot=lambda:f.wt,afe_start_snapshot=lambda:f.afe,enabled=True)
    return f


def issue(f):
    return f.owner.write_override(DESTINATION,2,int.from_bytes(f.image[SOURCE-0x08000000:SOURCE-0x08000000+2],'little'),pc=STORE_PC,sp=FRAME_SP)


def test_followup_identity_is_derived_from_sealed_request_and_never_current_registry(fixture):
    f=fixture
    assert followup_object(f.wt)==0x12700
    f.low[0x6B624:0x6B628]=(0x12748).to_bytes(4,'little')  # Explicit unrelated-registry metadata negative.
    assert followup_object(f.wt)==0x12700
    assert issue(f)
    assert f.owner.snapshot()['captured_halfwords']==1
    assert f.first['captured_halfwords']==16


@pytest.mark.parametrize('kind',['request','request-address','request-source','request-width','request-pc',
    'request-frame','request-value','clear-address','open-address','open-pc','old-budget','state2',
    'frame-handle','live-handle','callbacks','asset','med-pointer','primitive-header','primitive-config',
    'ilm','ilm-frame','caller-return','old-copy','analog','low2','code'])
def test_cold_followup_does_not_accept_rebased_or_unproved_programming_source(fixture,kind):
    f=fixture
    if kind=='request':f.wt['request']=None
    elif kind.startswith('request-'):
        key=kind[8:];key='frame_sp'if key=='frame'else key
        f.wt['request'][key]='other'if key=='source'else f.wt['request'][key]+1
    elif kind=='clear-address':f.wt['captured_native_stop_clear']['address']=0x12749
    elif kind=='open-address':f.wt['invalidating_stop_write']['address']=0x12749
    elif kind=='open-pc':f.wt['invalidating_stop_write']['pc']+=2
    elif kind=='old-budget':f.wt['issued_notifications']=6
    elif kind=='state2':f.wt['native_state2_observed']=False
    elif kind=='frame-handle':f.low[FRAME_SP+0x24]^=1
    elif kind=='live-handle':f.low[0x12700]^=1
    elif kind=='callbacks':f.low[0x12714]^=1
    elif kind=='asset':f.low[0x12828]^=1
    elif kind=='med-pointer':f.low[FRAME_SP+0xA4]^=4
    elif kind=='primitive-header':f.low[0x12820]^=1
    elif kind=='primitive-config':f.low[0x1283C]^=1
    elif kind=='ilm':f.low[0x28080]^=4
    elif kind=='ilm-frame':f.low[FRAME_SP+0xAC]^=4
    elif kind=='caller-return':f.low[FRAME_SP+0xB4]^=2
    elif kind=='old-copy':f.first['captured_writes'].pop()
    elif kind=='analog':f.analog['authored_configuration_word']=0xFF
    elif kind=='low2':f.low2['known_mask']=0xFFFF
    elif kind=='code':
        data=bytearray(f.image);data[0xE8F38]^=1;f.image=data
    else:raise AssertionError(kind)
    before=deepcopy((f.first,f.analog,f.low2,f.wt,f.afe)),bytes(f.low),bytes(f.sram),f.owner.snapshot()
    if kind=='state2':assert issue(f) is False  # Earlier owner still retains delegation.
    else:
        with pytest.raises(Trap):issue(f)
    assert (deepcopy((f.first,f.analog,f.low2,f.wt,f.afe)),bytes(f.low),bytes(f.sram),f.owner.snapshot())==before


def test_installed_native_followup_fir_and_med_preserve_histories_without_tone_inputs(actual,tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    root=Path(os.environ['OT208_COLD_FIRST_TONE_FIR_RUN'])
    m=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],actual.profile),root/'pre-second-fir.ppst')
    before=deepcopy((m.virtual_wt_stop_service.snapshot(),m.dsp_upsample_fir_copy.snapshot(),
        m.analog_audio_power_request.snapshot(),m.afe_pending_audio_start.snapshot(),
        m.virtual_initial_playback_ack.snapshot(),m.dsp_runtime_request_epoch.snapshot(),m.keypad.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','cold_tone_med_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080D8FF2,end=0x080D8FF2)
    try:
        result=None
        for _ in range(20):
            result=m.run(1,quantum=100000)
            if result!='budget_exhausted':break
        assert result=='cold_tone_med_return'
    finally:m.uc.hook_del(hook)
    assert m.dsp_second_upsample_fir_copy.snapshot()['captured_halfwords']==16
    cycle=m.afe_med_configuration_cycle.snapshot()
    assert cycle['mcu_configuration_reads']==cycle['mcu_configuration_writes']==2 and cycle['completed'] is True
    proof=m.dsp_second_upsample_fir_copy.snapshot()['cold_first_tone_request']
    assert proof['handle_address']==0x12700 and proof['med_request_address']==0x12820
    assert proof['ilm_address']==0x28078 and proof['ilm_words'][2]==0x12820
    assert cycle['cold_first_tone_request']==proof
    assert m.opaque_afe_audio_operation_reassert.snapshot()['issued'] is False
    assert m.vbi_second_audio_notification.snapshot()['mcu_notification_requests']==0
    assert m.virtual_keytone_start.snapshot()['issued_idle_inputs']==0
    assert m.virtual_keytone_start.snapshot()['issued_start_replies']==0
    assert (m.virtual_wt_stop_service.snapshot(),m.dsp_upsample_fir_copy.snapshot(),
        m.analog_audio_power_request.snapshot(),m.afe_pending_audio_start.snapshot(),
        m.virtual_initial_playback_ack.snapshot(),m.dsp_runtime_request_epoch.snapshot(),m.keypad.snapshot())==before
    path=tmp_path/'cold-next-tone-pre-idle.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
