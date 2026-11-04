"""Actual SIM packet padding and synthetic ABI-corruption unit negatives."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.cold_first_tone_request import (COLD_WORDS, FRAME, KEYS, TAG,
    capture, request_matches, validate)
from ot208.machine import OT208Machine
from ot208.native_receive_job_cancellation import digest
from ot208.profile import OT208Profile
from phoneemu import savestates
from phoneemu.errors import Trap


PADDING=(1,5,6,7,0x11,0x12,0x13,0x1D,0x23)
ACTUAL_WORDS=[0x240001,0xBD00,0x082929AC,0x84,0x11,0,0,0x2FF02,0xFF2C0401]


@pytest.fixture(scope='module')
def actual():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SIM_FIRST_TONE_FIR_RUN')
    if not image or not root:
        pytest.skip('external unlocked image and genuine SIM pre-FIR archive required')
    root=Path(root);path=root/'pre-fir.ppst'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None
    assert all(proof[key] is False for key in ('new_contacts','guest_patches',
        'new_policy_selection','history_reconstruction'))
    assert sha256(path.read_bytes()).hexdigest()=='0eb4d946d3986d12206a12a2ba14003251f44f8ab1acb646e5e9e8be59adcb69'
    settings=json.loads((root/'diagnostic.json').read_text())['settings']
    m=savestates.load_state(OT208Machine(image,OT208Profile(**settings)),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206898120,335160052,0x080D97C4)
    assert list(struct.unpack('<9I',m.diagnostic_memory_read(0x12820,36)))==ACTUAL_WORDS
    return image,root,m


@pytest.fixture
def detached(actual):
    """Read-only actual capture copied for explicitly synthetic mutation tests."""
    m=actual[2]
    data=bytearray(m.diagnostic_memory_read(0,0x100000))
    regs=[m.cpu.reg(n)for n in range(16)]
    def ordinary(address,size):
        if 0<=address<address+size<=len(data):return bytes(data[address:address+size])
        if 0x08000000<=address<address+size<=0x08400000:
            return m.firmware.data[address-0x08000000:address-0x08000000+size]
        pytest.fail('descriptor proof escaped bounded ordinary memory')
    owner=SimpleNamespace(_copy=SimpleNamespace(_image=m.firmware.data,_writes=[]),
        _parents=None,_ordinary=ordinary,_regs=lambda n:regs[n])
    return owner,data,regs,deepcopy(m.virtual_wt_stop_service.snapshot())


def test_actual_sim_packet_seals_all_bytes_without_padding_normalization(detached):
    owner,data,_,wt=detached
    before=bytes(data),deepcopy(wt)
    proof=capture(owner,wt)
    assert set(proof)==KEYS and proof['tag']==TAG
    assert proof['handle_address']==0x127D8 and proof['med_request_address']==0x12820
    assert proof['request_words']==ACTUAL_WORDS
    assert struct.pack('<9I',*proof['request_words'])==bytes(data[0x12820:0x12844])
    assert proof['evidence_sha256']==digest({k:v for k,v in proof.items()if k!='evidence_sha256'})
    assert validate(owner,proof,wt)==0x12820
    assert request_matches(owner,0x12820,proof)
    assert (bytes(data),wt)==before


@pytest.mark.parametrize('offset',PADDING)
def test_synthetic_padding_values_are_sealed_and_later_changes_reject(detached,offset):
    owner,data,_,wt=detached
    data[0x12820+offset]^=0xA5
    proof=capture(owner,wt)
    assert struct.pack('<9I',*proof['request_words'])==bytes(data[0x12820:0x12844])
    assert request_matches(owner,0x12820,proof)
    data[0x12820+offset]^=1
    assert not request_matches(owner,0x12820,proof)
    # Padding is retained evidence too; an unredigested receipt cannot change.
    proof['request_words'][offset//4]^=1<<(8*(offset%4))
    with pytest.raises(Trap,match='digest'):validate(owner,proof,wt)


@pytest.mark.parametrize('offset',[n for n in range(36)if n not in PADDING])
def test_synthetic_meaningful_byte_changes_reject_before_sealing(detached,offset):
    owner,data,_,wt=detached
    data[0x12820+offset]^=1
    before=bytes(data),deepcopy(wt)
    with pytest.raises(Trap):capture(owner,wt)
    assert (bytes(data),wt)==before and owner._copy._writes==[]


@pytest.mark.parametrize('value',[False,-1,0x100000000,0.0,'0'])
def test_synthetic_word_types_and_bounds_reject_even_with_new_digest(detached,value):
    owner,_,_,wt=detached
    proof=capture(owner,wt);proof['request_words'][1]=value
    proof['evidence_sha256']=digest({k:v for k,v in proof.items()if k!='evidence_sha256'})
    with pytest.raises(Trap):validate(owner,proof,wt)


def test_zero_padded_v1_receipt_shape_and_legacy24_contract_are_unchanged(detached):
    owner,data,_,wt=detached
    data[0x12820:0x12844]=struct.pack('<9I',*COLD_WORDS)
    proof=capture(owner,wt)
    assert proof['request_words']==list(COLD_WORDS) and set(proof)==KEYS and proof['tag']==TAG
    assert request_matches(owner,0x12820,None)
    data[0x12820+0x23]=0xFF  # Legacy matcher intentionally retains its old24-byte contract.
    assert request_matches(owner,0x12820,None)
    assert not request_matches(owner,0x12820,proof)
    data[0x12820+5]=0xBD
    assert not request_matches(owner,0x12820,None)


def test_actual_native_fir_med_cycle_preserves_packet_and_all_input_histories(actual,tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    image,root,source=actual
    m=savestates.load_state(OT208Machine(image,source.profile),root/'pre-fir.ppst')
    names=('virtual_wt_stop_service','dsp_upsample_fir_copy','analog_audio_power_request',
        'afe_pending_audio_start','virtual_initial_playback_ack','virtual_keytone_start',
        'dsp_runtime_request_epoch','virtual_sim_card','keypad')
    before={name:getattr(m,name).snapshot()for name in names}
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','sim_first_med_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080D8FF2,end=0x080D8FF2)
    try:
        result=m.run(10000,quantum=100000)
        assert result=='sim_first_med_return',m.diagnostic(result)['error']
    finally:m.uc.hook_del(hook)
    fir=m.dsp_second_upsample_fir_copy.snapshot();med=m.afe_med_configuration_cycle.snapshot()
    assert fir['captured_halfwords']==16 and med['completed'] is True
    assert fir['cold_first_tone_request']['request_words']==ACTUAL_WORDS
    assert med['cold_first_tone_request']==fir['cold_first_tone_request']
    assert bytes(m.diagnostic_memory_read(0x12820,36))==struct.pack('<9I',*ACTUAL_WORDS)
    assert {name:getattr(m,name).snapshot()for name in names}==before
    path=tmp_path/'sim-first-med-padding.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(image,m.profile),path)
    assert compare(m,clone)['equal']


def test_actual_continuation_capture_stops_at_sim_guard_without_claiming_later_audio():
    root=os.environ.get('OT208_SIM_FIRST_TONE_PADDING_RUN')
    if not root:pytest.skip('external actual SIM padding continuation capture required')
    root=Path(root);proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['native_keys']==0 and proof['frames']==51
    assert proof['cpu']==206899343 and proof['device']==335308231 and proof['pc']=='0x40000f7e'
    assert proof['error']=='Trap: Unsupported OT208 fully retired SIM IRQ EMI recovery: native TDMA pulse timing metadata is absent'
    assert all(proof[key] is False for key in ('new_contacts','guest_patches',
        'new_policy_selection','history_reconstruction'))
    assert [row['name']for row in proof['reached']]==['fir16','med4']
    expected={'fir16':'b2b71d7c661400dcfb18ef463b8a2f013813ebf81d2bf199fa34692144d73461',
        'med4':'afb8a992bcb5fd653d5fb36ffaed9944cb86b38e3b9b37e7d223dd1986f2deee'}
    assert {row['name']:row['sha256']for row in proof['archives']}==expected
    for name,value in expected.items():assert sha256((root/(name+'.ppst')).read_bytes()).hexdigest()==value
    d=json.loads((root/'med4-diagnostic.json').read_text())
    fir=d['dsp_second_upsample_fir_copy'];med=d['afe_med_configuration_cycle']
    assert fir['captured_halfwords']==16 and med['completed'] is True
    assert fir['cold_first_tone_request']['request_words']==ACTUAL_WORDS
    assert med['cold_first_tone_request']==fir['cold_first_tone_request']
    assert [row['value']for row in med['captured_accesses']]==[0x900,0x100,0x100,0x900]
    assert d['opaque_afe_audio_operation_reassert']['issued'] is False
    assert d['vbi_second_audio_notification']['mcu_notification_requests']==0
    assert d['virtual_keytone_start']['issued_idle_inputs']==0
    assert d['virtual_keytone_start']['issued_start_replies']==0
