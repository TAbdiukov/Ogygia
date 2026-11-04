"""Genuine A pre838 source; passive output capture, no IRQ or input credit."""
from copy import deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
import pytest
from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from tests import test_ot208_third_vbi_audio_notification as old


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_THIRD_TONE_OPERATION_RUN')
    if not fw or not value:pytest.skip('external image and genuine initial-order third operation complete source required')
    root=Path(value);path=root/'pre_vbi.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='ddd35a2877a08b6444bdc40565eb9844756b3518c2467ec9d473ec0e3daad1a9'
    p=json.loads((root/'proof.json').read_text());assert p['source_changes']==[]and p['error']is None
    d=json.loads((root/'diagnostic.json').read_text());encoded=(root/'sherif-authored-words.json').read_bytes()
    assert sha256(encoded).hexdigest()=='c6b97cdc77b340d76598eb416ff580fae5f8fb32a6130de37c7bd1a01dc5c91e'
    words={int(a,16):v for a,v in json.loads(encoded).items()}
    export=json.loads((root/'sherif-export-proof.json').read_text());assert export['before']==export['after']and export['no_native_execution']is True
    assert old.word_digest(words)==d['known_mcu_sherif']['full_known_words_sha256']
    return load_unlocked(fw)[0].data,d,(root/'low-ram.bin').read_bytes(),(root/'sram.bin').read_bytes(),words


@pytest.fixture
def f(evidence):
    f=old.third_vbi_fixture.__wrapped__(evidence);f.owner.enabled=True;return f


def test_actual_third_output_has_real9suffix_and_new_absolute_cursor_without_input(f):
    before=old.parents(f),dict(f.words),deepcopy(f.sherif),bytes(f.low),bytes(f.sram)
    assert old.issue(f)
    state=f.owner.snapshot();p=state['captured_request']['proof']
    assert p['native_prefix_final_write_count']==53023 and p['previous_prefix_final_write_count']==51301
    assert p['retained_mcu_playback_control']==3 and p['sherif_known_word_count']==213
    assert p['initial_followup_request']==f.third['initial_followup_request']==state['initial_followup_request']
    assert(old.parents(f),f.words,f.sherif,bytes(f.low),bytes(f.sram))==before
    with pytest.raises(Trap):old.issue(f)
    with pytest.raises(Trap):f.owner.read_override(old.PORT,2)


def test_original_single_native_strh_does_not_deliver_irq_or_advance_am(f):
    old.test_actual_single_native_strh_stops_before_am_or10_and_preserves_all_prior_state(f)


def test_packet_lifetime_ends_before_this_callback_and_owned_seal_remains(f):
    f.low[0x12820:0x12844]=bytes(36)
    assert old.issue(f)
    assert f.owner.snapshot()['initial_followup_request']['request_words']==f.third['initial_followup_request']['request_words']


@pytest.mark.parametrize('bad',['operation-desc','med-desc','copyword','operation-mask','operation-incomplete',
    'med-record','old-prefix','old-control','old-pending','first-afe','original-binding','nativeopen','oldzero',
    'queue','frame','prefix','cursor','map-count','map-digest','width','pc'])
def test_actual_a_source_prefix_and_exact_output_are_required_atomically(f,bad):
    changes={}
    if bad=='operation-desc':f.operation['initial_followup_request']['handle_address']=True
    elif bad=='med-desc':f.med['initial_followup_request']['med_request_address']=True
    elif bad=='copyword':f.third['captured_writes'][0]['value']=0
    elif bad=='operation-mask':f.operation['unknown_mask']=0
    elif bad=='operation-incomplete':f.operation['completed']=False
    elif bad=='med-record':f.med['captured_accesses'][0]['value']=0
    elif bad=='old-prefix':f.previous['captured_request']['proof']['native_prefix_final_write_count']=True
    elif bad=='old-control':f.previous['captured_request']['proof']['retained_mcu_playback_control']=2
    elif bad=='old-pending':f.previous['pending_analog_ff_before_cleanup']={}
    elif bad=='first-afe':f.first['captured_request']['proof']['afe_start_pending']=False
    elif bad=='original-binding':f.wt['request']['parents']['vbi']='0'*64
    elif bad=='nativeopen':f.wt['invalidating_stop_write']['value']=1
    elif bad=='oldzero':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='queue':f.low[0x45B7C]=3
    elif bad=='frame':f.sram[old.FRAME_SP-0x40000000+0x44]^=1
    elif bad=='prefix':f.sherif['recent'][-1]['pc']+=2
    elif bad=='cursor':f.sherif['counts']['writes']=f.previous['captured_request']['proof']['native_prefix_final_write_count']
    elif bad=='map-count':f.sherif['known_word_count']+=1
    elif bad=='map-digest':f.sherif['full_known_words_sha256']='0'*64
    elif bad=='width':changes['width']=4
    else:changes['pc']=old.STORE_PC+2
    before=f.owner.snapshot(),old.parents(f),dict(f.words),deepcopy(f.sherif),bytes(f.low),bytes(f.sram)
    if bad=='operation-incomplete':assert old.issue(f,**changes)is False
    else:
        with pytest.raises(Trap):old.issue(f,**changes)
    assert(f.owner.snapshot(),old.parents(f),f.words,f.sherif,bytes(f.low),bytes(f.sram))==before
