"""Actual A preE6 metadata; isolated native prefix, no fabricated wait return."""
from copy import deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
import pytest
from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.virtual_second_keytone_start import INITIAL_PHASE
from tests import test_ot208_second_keytone_start as old


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_THIRD_TONE_VBI_RUN')
    if not fw or not value:pytest.skip('external image and genuine initial-order second-keytone preE6 state required')
    root=Path(value);path=root/'pre_second_tone.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='176a992067b379e9c1eed52eebd2bc29c0e9e4fe49f83c4740d3cf3088625dab'
    p=json.loads((root/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]
    d=json.loads((root/'diagnostic.json').read_text());assert d['registers']['registers'][15]==old.IDLE_PC
    # The actual last nine-prefix receipt retained MCU3; all subsequent13 setup
    # stores exclude CONTROL41C, and its authoritative map digest is unchanged.
    assert d['vbi_third_audio_notification']['captured_request']['proof']['retained_mcu_playback_control']==3
    assert d['known_mcu_sherif']['full_known_words_sha256']==d['vbi_third_audio_notification']['captured_request']['proof']['sherif_known_words_sha256']
    return dict(image=load_unlocked(fw)[0].data,regs=d['registers']['registers'],cpsr=d['registers']['cpsr'],
        low=(root/'low-ram.bin').read_bytes(),sram=(root/'sram.bin').read_bytes(),clock=d['device_clock_ticks'],
        sherif=d['known_mcu_sherif'],word=(3,0xFFFF),**{name:d[attr]for name,attr in old.NAMES.items()})


@pytest.fixture
def f(evidence):return old.fixture.__wrapped__(evidence)


def test_actual_idle0_keeps_authority3_memory_and_all_prior_budgets(f):
    before=deepcopy((f.word,f.initial,f.first,f.second,f.keytone)),bytes(f.low),bytes(f.sram)
    assert old.idle(f)==0
    assert f.owner.snapshot()['phase']==INITIAL_PHASE and f.owner.snapshot()['issued_test_inputs']==1
    assert f.owner.snapshot()['initial_followup_request']==f.fir['initial_followup_request']
    assert(deepcopy((f.word,f.initial,f.first,f.second,f.keytone)),bytes(f.low),bytes(f.sram))==before
    assert f.owner.snapshot()['request']is None and f.owner.snapshot()['native_request_pre']is None


def test_original_native_idle_pre_store_commit_authored_poll_reaches_first_sleep_only(f):
    old.test_native_actual_prefix_executes_pre_store_commit_poll_and_stops_before_sleep(f)


def test_caller_retains_owned_descriptor_after_packet_is_reused(f):
    f.low[0x12820:0x12844]=bytes(36)
    assert old.idle(f)==0
    assert f.owner.snapshot()['initial_followup_request']['request_words']==f.fir['initial_followup_request']['request_words']


def test_observed_store_and_commit_are_required_even_with_retained_mcu1(f):
    assert old.idle(f)==0;f.word[0]=1;f.regs[0]=0x58000400;f.regs[4]=0x2BD;f.regs[15]=old.POLL_PC
    with pytest.raises(Trap):f.owner.read_override(old.ADDRESS,2,pc=old.POLL_PC,sp=old.FRAME_SP)
    assert f.owner.snapshot()['recorded_native_requests']==0 and f.owner.snapshot()['issued_test_inputs']==1


@pytest.mark.parametrize('bad',['fir-desc','med-desc','operation-desc','vbi-desc','nested-desc','low2','old-zero',
    'old-first-budget','old-second-budget','old-first-keytone','old-initial','queue','saved-handle','saved-request',
    'saved-ilm','player','full-copy','prefix','control-retirement','width'])
def test_actual_a_context_and_all_spent_histories_remain_mandatory(f,bad):
    if bad=='fir-desc':f.fir['initial_followup_request']['handle_address']=True
    elif bad=='med-desc':f.med['initial_followup_request']['native_open_write']['value']=False
    elif bad=='operation-desc':f.op.pop('initial_followup_request')
    elif bad=='vbi-desc':f.vbi.pop('initial_followup_request')
    elif bad=='nested-desc':f.vbi['captured_request']['proof'].pop('initial_followup_request')
    elif bad=='low2':f.low2['unknown_mask']=0
    elif bad=='old-zero':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='old-first-budget':f.first['issued_notifications']=6
    elif bad=='old-second-budget':f.second['issued_notifications']=6
    elif bad=='old-first-keytone':f.keytone['issued_test_inputs']=1
    elif bad=='old-initial':f.initial['issued_test_inputs']=0
    elif bad=='queue':f.low[0x45B7C]=3
    elif bad=='saved-handle':f.low[old.FRAME_SP+0x14]^=4
    elif bad=='saved-request':f.low[old.FRAME_SP+0x94]^=4
    elif bad=='saved-ilm':f.low[old.FRAME_SP+0x9C]^=4
    elif bad=='player':f.low[0x127D8]=2
    elif bad=='full-copy':f.fir['captured_halfwords']=15
    elif bad=='prefix':f.vbi['captured_request']['proof']['native_parameter_prefix'][0]['value']=0
    elif bad=='control-retirement':f.keytone['invalidating_native_write']['value']=1
    f.owner.enabled=True;before=f.owner.snapshot(),deepcopy((f.word,f.initial,f.first,f.second,f.keytone)),bytes(f.low),bytes(f.sram)
    if bad=='vbi-desc':assert old.idle(f)is None
    else:
        with pytest.raises(Trap):
            if bad=='width':f.owner.read_override(old.ADDRESS,4,pc=old.IDLE_PC,sp=old.FRAME_SP)
            else:old.idle(f)
    assert(f.owner.snapshot(),(f.word,f.initial,f.first,f.second,f.keytone),bytes(f.low),bytes(f.sram))==before


def test_no_start_reply_before_genuine_first_wait_and_separate_actual_outputs(f):
    old.poll(f)
    f.regs[0]=2;f.regs[15]=old.SLEEP_CALL;f.owner.observe_native_instruction(old.SLEEP_CALL)
    assert f.owner.snapshot()['native_sleep_call']and not f.owner.snapshot()['native_sleep_return']
    f.regs[0]=0x58000400;f.regs[5]=1;f.regs[15]=old.POLL_PC
    with pytest.raises(Trap):f.owner.read_override(old.ADDRESS,2,pc=old.POLL_PC,sp=old.FRAME_SP)
    assert f.owner.snapshot()['issued_test_inputs']==1 and f.owner.snapshot()['issued_start_replies']==0
