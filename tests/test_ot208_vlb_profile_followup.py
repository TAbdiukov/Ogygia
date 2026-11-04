"""A fresh complete coefficient token owns exactly one later OR8 proof."""
from copy import deepcopy
from hashlib import sha256
import struct

import pytest

from ot208 import vlb_profile_followup as follow
from ot208 import opaque_vlb_set as opaque
from ot208.dsp_audio_profile_copy import _row
from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap
from tests.test_ot208_opaque_vlb_set import fixture,read,step
from tests.test_ot208_vlb_profile_set import ready as first_ready,finish,legacy


def copy_token(f,ordinal):
    frame=bytes(f['ram'][f['sp']:f['sp']+0x50]);buffers=[bytearray(),bytearray()];rows=[]
    for stage,source in enumerate(opaque.SOURCES):
        for n in range(45):
            value=0x3000+stage*0x100+n+ordinal
            buffers[stage].extend(value.to_bytes(2,'little'));rows.append(_row(stage,n,value,f['sp'],0))
        f['ram'][source:source+90]=buffers[stage]
    return dict(classification='explicit synthetic complete copy metadata',ordinal=ordinal,
        predecessor_sha256='1'*64,receipt_sha256=f'{ordinal:064x}',native_selection=0,source_indices=[0,0],
        sources=list(opaque.SOURCES),destinations=list(opaque.DESTINATIONS),frame_sp=f['sp'],
        native_frame_sha256=sha256(frame).hexdigest(),captured_sha256_le16=[sha256(b).hexdigest()for b in buffers],
        writes=90,expected_writes=90,complete=True,accepted_stores=rows)


@pytest.fixture
def ready(first_ready):
    f=first_ready;finish(f);f['regs'][15]=opaque.READ_PC
    struct.pack_into('<3I',f['ram'],f['sp'],0,0,0)
    token=copy_token(f,3);f['current_copy']=deepcopy(f['copy'])
    f['current_copy'].update(subsequent_profile_copies=[token],current_profile_copy=deepcopy(token),current_total_writes=270)
    f['model']._current_copies=lambda:f['current_copy'];f['followup_updates']=[]
    def publish(**values):
        n=len(f['followup_updates'])
        assert values==dict(value=8,pc=opaque.STORE_PC,prior_requests=3+n,prior_sets=2+n)
        f['followup_updates'].append(values);f['afe']['iir_request'].update(requests=4+n,opaque_masked_sets=3+n)
    f['model']._record_followup=publish
    return f


@pytest.mark.parametrize('global_first',[False,True])
def test_fresh_copy_has_one_or8_and_preserves_original_fields_masks_and_source(ready,global_first):
    f=ready;m=f['model'];old=legacy(f),deepcopy(m._profile_set);memory=bytes(f['ram']),bytes(f['sram'])
    finish(f,global_first);m.validate_profile_sets()
    assert (legacy(f),m._profile_set)==old and (bytes(f['ram']),bytes(f['sram']))==memory
    assert len(m._profile_sets)==1 and m._profile_sets[0]['copy_ordinal']==3
    assert f['afe']['iir_request']['requests']==4 and f['afe']['iir_request']['opaque_masked_sets']==3
    assert f['afe']['iir_request']['known_mask']==0xFFF7 and f['afe']['iir_request']['unknown_mask']==8
    with pytest.raises(Trap,match='same, skipped'):read(f)
    assert len(f['followup_updates'])==1


def test_another_complete_fresh_copy_appends_without_replacing_prior_set(ready):
    f=ready;m=f['model'];finish(f);old=deepcopy(m._profile_sets[0]);container=m._profile_sets
    token=copy_token(f,4);f['current_copy']['subsequent_profile_copies'].append(token)
    f['current_copy'].update(current_profile_copy=deepcopy(token),current_total_writes=360)
    finish(f);m.validate_profile_sets()
    assert m._profile_sets is container and m._profile_sets[0]==old
    assert [p['copy_ordinal']for p in m._profile_sets]==[3,4] and len(f['followup_updates'])==2


@pytest.mark.parametrize('bad',['publisher','width','pc','sp','r2','registers','frame','task','code',
    'mask','requests','sets','word','partial','ordinal','copy-digest','copy-source','copy-row','copy-sha','copy-frame','counter'])
def test_admission_cannot_mint_token_or_representative_from_changed_source(ready,bad):
    f=ready;m=f['model'];args={};p=f['current_copy']['subsequent_profile_copies'][0]
    if bad=='publisher':m._record_followup=None
    elif bad=='width':args['width']=4
    elif bad=='pc':args['pc']=opaque.READ_PC+2
    elif bad=='sp':args['sp']=f['sp']+4
    elif bad=='r2':args['r2']=0
    elif bad=='registers':f['regs'][15]=0
    elif bad=='frame':f['ram'][f['sp']+0x4C]^=1
    elif bad=='task':f['ram'][f['tcb']+0xC]^=1
    elif bad=='code':f['image'][0x18552C]^=1
    elif bad=='mask':f['afe']['iir_request']['known_mask']=0xFFFF
    elif bad=='requests':f['afe']['iir_request']['requests']=4
    elif bad=='sets':f['afe']['iir_request']['opaque_masked_sets']=3
    elif bad=='word':f['afe']['registers']['80400018']=0
    elif bad=='partial':p['writes']=89;p['complete']=False;p['accepted_stores'].pop();f['current_copy']['current_total_writes']=269
    elif bad=='ordinal':p['ordinal']=4
    elif bad=='copy-digest':p['receipt_sha256']='invalid'
    elif bad=='copy-source':p['sources'][0]+=90
    elif bad=='copy-row':p['accepted_stores'][0]['r0']+=2
    elif bad=='copy-sha':p['captured_sha256_le16'][0]='0'*64
    elif bad=='copy-frame':p['native_frame_sha256']='0'*64
    else:f['current_copy']['current_total_writes']=360
    if bad.startswith('copy')or bad in('partial','ordinal'):
        f['current_copy']['current_profile_copy']=deepcopy(p)
    before=legacy(f),deepcopy(m._profile_set),deepcopy(f['afe'])
    if bad=='mask':assert read(f)is None
    else:
        with pytest.raises(Trap):read(f,**args)
    assert m._profile_sets is None and (legacy(f),m._profile_set,f['afe'])==before


@pytest.mark.parametrize('missing',['current','fresh'])
def test_absent_current_source_keeps_old_spent_read_strict(ready,missing):
    f=ready
    if missing=='current':f['model']._current_copies=None
    else:f['current_copy']=deepcopy(f['copy'])
    assert read(f)is None and f['model']._profile_sets is None


@pytest.mark.parametrize('missing',['board','global'])
def test_followup_requires_independent_both_store_observers(ready,missing):
    f=ready;assert read(f)==0
    for pc in opaque.FOLLOWING_PCS[:3]:step(f,pc)
    if missing!='board':assert f['model'].write_override(opaque.ADDRESS,2,8,pc=opaque.STORE_PC,sp=f['sp'])
    if missing!='global':f['model'].observe_guest_write(opaque.ADDRESS,2,8,pc=opaque.STORE_PC)
    with pytest.raises(Trap):step(f,opaque.FOLLOWING_PCS[-1])


@pytest.mark.parametrize('bad',['empty','predecessor','ordinal','token','copy','frame','task','code',
    'instruction','flags','store','publisher','first','extra','drop'])
def test_retained_followup_is_closed_and_cannot_lose_its_copy_or_native_stores(ready,bad):
    f=ready;m=f['model'];finish(f);p=m._profile_sets[0]
    if bad=='empty':m._profile_sets=[]
    elif bad=='predecessor':p['predecessor_sha256']='0'*64
    elif bad=='ordinal':p['copy_ordinal']=4
    elif bad=='token':p['copy_receipt_sha256']='0'*64
    elif bad=='copy':p['copy']['accepted_stores'].clear()
    elif bad=='frame':p['frame']=bytes(80)
    elif bad=='task':p['native_task']['entry']=0
    elif bad=='code':p['native_code_sha256'][0]='0'*64
    elif bad=='instruction':p['instructions'].pop()
    elif bad=='flags':p['instructions'][-1]['cpsr']=0
    elif bad=='store':p['global_store']=False
    elif bad=='publisher':p['afe_after']['iir_request']['opaque_masked_sets']=2
    elif bad=='first':m._profile_set['native_store']['value']=0
    elif bad=='extra':p['physical_DSP_complete']=True
    else:m._profile_sets=None
    with pytest.raises(ValueError):m.validate_profile_sets()


def test_retained_validation_uses_copy_prefix_after_stack_reuse_and_later_partial_copy(ready):
    f=ready;m=f['model'];finish(f);before=m.snapshot();record=deepcopy(m._profile_sets)
    later=copy_token(f,4);later.update(writes=1,complete=False,accepted_stores=later['accepted_stores'][:1])
    f['current_copy']['subsequent_profile_copies'].append(later)
    f['current_copy'].update(current_profile_copy=deepcopy(later),current_total_writes=271)
    f['ram'][f['sp']:f['sp']+80]=bytes(80);m.validate_profile_sets()
    assert m._profile_sets==record
    view=m.snapshot();view['profile_sets'][0]['native_instructions'].clear();assert m.snapshot()==before


def test_distinct_followup_publisher_counts_only_native8_without_learning_bit3():
    a=AFEConfiguration({},retain_iir_request=True);a.write_override(opaque.ADDRESS,2,8)
    a.record_vlb_masked_clear();a.record_vlb_masked_set();a.record_vlb_profile_set()
    old=a.snapshot();a.record_vlb_followup_set(prior_requests=3,prior_sets=2)
    assert(a.iir_request_count,a.vlb_masked_sets,a.word_known_mask(opaque.ADDRESS))==(4,3,0xFFF7)
    assert a.backing[opaque.ADDRESS]==8 and old['iir_request']['unknown_mask']==8
    before=a.snapshot()
    with pytest.raises(Trap):a.record_vlb_followup_set(prior_requests=3,prior_sets=2)
    assert a.snapshot()==before
