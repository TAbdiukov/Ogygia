"""Same native OR8 proof for the actually observed speaker profile2."""
from copy import deepcopy
from hashlib import sha256
import struct

import pytest

from ot208 import dsp_audio_profile_copy as copy
from ot208 import opaque_vlb_set as opaque
from phoneemu.errors import Trap
from tests.test_ot208_opaque_vlb_set import fixture, read
from tests.test_ot208_vlb_profile_set import ready as initial_ready, finish, legacy


@pytest.fixture
def ready(initial_ready):
    f=initial_ready;frame=bytearray(f['ram'][f['sp']:f['sp']+0x50])
    struct.pack_into('<3I',frame,0,2,2,2);f['ram'][f['sp']:f['sp']+0x50]=frame
    p=f['copy']['profile_copy'];p.update(source_indices=[2,2],native_selection=2,
        sources=list(copy._sources(2)),native_frame_sha256=sha256(frame).hexdigest())
    p['accepted_stores']=[copy._row(row['stage'],row['index'],row['value'],f['sp'],2)
                          for row in p['accepted_stores']]
    return f


@pytest.mark.parametrize('global_first',[False,True])
def test_speaker_profile_or8_owns_same_native_store_without_learning_bit(ready,global_first):
    f=ready;old=legacy(f);finish(f,global_first);m=f['model']
    assert legacy(f)==old and f['afe']['iir_request']['unknown_mask']==8
    assert f['afe']['iir_request']['known_mask']==0xFFF7
    assert m._profile_set['copy']['profile_copy']['native_selection']==2
    assert len(m._profile_set['instructions'])==4 and len(f['profile_updates'])==1
    m.validate_profile_set();assert read(f) is None
    captured=deepcopy(m._profile_set);f['ram'][f['sp']:f['sp']+0x50]=bytes(0x50)
    m.validate_profile_set();assert m._profile_set==captured


@pytest.mark.parametrize('bad',['selection','indices','sources','row','frame1','mixed-frame','future','bool'])
def test_speaker_copy_and_raw_frame_cannot_be_mixed_with_other_selection(ready,bad):
    f=ready;p=f['copy']['profile_copy']
    if bad=='selection':p['native_selection']=1
    elif bad=='indices':p['source_indices']=[1,1]
    elif bad=='sources':p['sources']=list(copy.PROFILE_SOURCES)
    elif bad=='row':
        row=p['accepted_stores'][0];p['accepted_stores'][0]=copy._row(0,0,row['value'],f['sp'])
    elif bad=='frame1':
        struct.pack_into('<3I',f['ram'],f['sp'],1,1,1)
        p['native_frame_sha256']=sha256(f['ram'][f['sp']:f['sp']+0x50]).hexdigest()
    elif bad=='mixed-frame':struct.pack_into('<I',f['ram'],f['sp']+4,1)
    elif bad=='future':p['native_selection']=3
    else:p['native_selection']=True
    before=legacy(f),deepcopy(f['afe'])
    with pytest.raises(Trap):read(f)
    assert f['model']._profile_set is None and (legacy(f),f['afe'])==before


def test_speaker_retained_receipt_cannot_be_relabelled_or_replaced(ready):
    f=ready;finish(f);m=f['model'];old=deepcopy(m._profile_set)
    public=m.snapshot();public['profile_set']['native_store']['value']=0
    assert m._profile_set==old
    m._profile_set['copy']['profile_copy']['native_selection']=1
    with pytest.raises(ValueError):m.validate_profile_set()
