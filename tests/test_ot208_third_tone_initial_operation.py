"""Genuine initial-order preOP source and original native opaque-bit echo."""
from copy import deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
from types import SimpleNamespace
import pytest
from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from tests import test_ot208_third_afe_operation_reassert as old


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_THIRD_TONE_PROGRAMMING_RUN')
    if not fw or not value:pytest.skip('external image and genuine initial-order third MED complete source required')
    root=Path(value);path=root/'pre_operation.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='13ec79ed01be9d2b5806ab67b4ba24cc20de596b1e0490b99334b49b60f74e71'
    p=json.loads((root/'proof.json').read_text());assert p['source_changes']==[]and p['error']is None
    d=json.loads((root/'diagnostic.json').read_text());assert d['registers']['registers'][15]==old.READ_PC
    return SimpleNamespace(root=root,firmware=fw,image=load_unlocked(fw)[0].data,diagnostic=d,
        low=(root/'low-ram.bin').read_bytes(),sram=(root/'sram.bin').read_bytes())


@pytest.fixture
def f(evidence):return old.third_operation_fixture.__wrapped__(evidence)


@pytest.mark.parametrize('global_first',[False,True])
def test_actual_original_native_operation_tail_preserves_all_old_histories(f,global_first):
    old.test_actual_native_third_or1_and_configuration_tail_preserve_all_previous_histories(f,global_first)


def test_all32768_unknown_upper_assignments_remain_native_math(f):
    old.test_all32768_upper15_assignments_echo_only_to_sameword_and_converge(f)


def test_captured_packet_is_owned_history_after_med_returns_not_a_live_buffer_dependency(f):
    descriptor=deepcopy(f.third['initial_followup_request']);f.low[0x12820:0x12844]=bytes(36)
    _,owner,_,_,_=old.run_native(f)
    assert owner.snapshot()['initial_followup_request']==descriptor and owner.snapshot()['completed']
    assert owner.snapshot()['operation_partial_word']==dict(representative=1,known_mask=1,unknown_mask=0xFFFE)


@pytest.mark.parametrize('bad',['fir-descriptor','med-descriptor','copy15','copyword','med-record','med-parent',
    'previous-record','previous-pending','old-op-mask','old-op-incomplete','nativeopen','oldzero','partial',
    'queue','player','frame','width','pc'])
def test_actual_a_parents_and_native_context_are_required_atomically(f,bad):
    changes={}
    if bad=='fir-descriptor':f.third['initial_followup_request']['handle_address']=True
    elif bad=='med-descriptor':f.cycle['initial_followup_request']['ilm_address']=True
    elif bad=='copy15':f.third['captured_halfwords']=15
    elif bad=='copyword':f.third['captured_writes'][0]['value']=0
    elif bad=='med-record':f.cycle['captured_accesses'][0]['value']=0
    elif bad=='med-parent':f.cycle['predecessor_history_sha256']='0'*64
    elif bad=='previous-record':f.previous['captured_accesses'][0]['value']=0
    elif bad=='previous-pending':f.previous['pending_analog_ff_before_cleanup']={}
    elif bad=='old-op-mask':f.oldop['unknown_mask']=0
    elif bad=='old-op-incomplete':f.oldop['completed']=False
    elif bad=='nativeopen':f.wt['invalidating_stop_write']['value']=1
    elif bad=='oldzero':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='partial':f.analog['captured_second_shutdown_low2_clear']['known_mask']=True
    elif bad=='queue':f.low[0x45B7C]=3
    elif bad=='player':f.low[0x127D8]=2
    elif bad=='frame':f.sram[old.FRAME_SP-0x40000000+0x44]^=1
    elif bad=='width':changes['width']=4
    else:changes['pc']=old.READ_PC+2
    f.owner.enabled=True;before=f.owner.snapshot(),old.parents(f),dict(f.backing),bytes(f.low),bytes(f.sram)
    with pytest.raises(Trap):old.admit(f,**changes)
    assert(f.owner.snapshot(),old.parents(f),f.backing,bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('which',['operation','configuration'])
def test_both_store_observers_are_still_required(f,which):
    if which=='operation':old.test_operation_echo_requires_both_observers_before_configuration_clobber(f,'global')
    else:old.test_configuration_reassert_requires_both_observers_before_return(f,'Board')
