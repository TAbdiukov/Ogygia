"""Historical validation views require the actual stop13's sealed sources.

Native pre/store/commit fixtures come from the external resource99 boundary.
Detached later-clear/control3 dictionaries below are labelled helper tests,
not live WT events or physical completion.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_WRITE

from ot208.virtual_shutdown_wt_stop import (
    checked_retirement,retained_stop_view,retained_start_view,
)
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE,CONTROL,_digest
from ot208.virtual_shutdown_wt_stop import FRAME_SP
from phoneemu.errors import Trap
from tests.test_ot208_shutdown_wt_stop_policy import actual,f,producer,REGS


CLEAR=dict(address=STOP_BYTE,width=1,value=0,pc=0x0813D390)
STOP=dict(address=STOP_BYTE,width=1,value=1,pc=STOP_PC)
CONTROL3=dict(address=CONTROL,width=2,value=3,pc=0x080DCCA8)
START1=dict(address=CONTROL,width=2,value=1,pc=0x08188108)


def before_store(f):
    def observe(cpu,pc,size,user):
        assert f.owner.observe_native_instruction(pc)
        cpu.emu_stop()
    hook=f.cpu.hook_add(UC_HOOK_CODE,observe,begin=STOP_PC,end=STOP_PC)
    try:f.cpu.emu_start(0x080E90C5,0,count=4)
    finally:f.cpu.hook_del(hook)
    assert f.cpu.reg_read(REGS[15])==STOP_PC and f.owner._pre is not None
    assert f.owner._request is None and not f.owner._saw_store


def before_commit(f):
    before_store(f)
    def store(cpu,kind,address,size,value,user):
        assert f.owner.observe_native_store(address,size,value,pc=cpu.reg_read(REGS[15]),
            sp=cpu.reg_read(REGS[13]))
    hook=f.cpu.hook_add(UC_HOOK_MEM_WRITE,store,begin=STOP_BYTE,end=STOP_BYTE)
    try:f.cpu.emu_start(STOP_PC|1,0,count=1)
    finally:f.cpu.hook_del(hook)
    assert f.cpu.reg_read(REGS[15])==STOP_COMMIT_PC and f.owner._saw_store
    assert f.owner._request is None and bytes(f.cpu.mem_read(STOP_BYTE,1))==b'\1'


def seals(f):return f.owner._source_start_request_hash,f.owner._source_programming_request_hash


def mutate_source(f,kind):
    # Explicit detached callback-data mutation, never a firmware RAM patch.
    if kind=='start':
        f.starts[-1]['request']['regression_replaced_source']=True
        # Even a self-consistent replacement FF source cannot rewrite the
        # identity actually observed by the older stop producer.
        f.ff['captured_request']['proof']['start_request_sha256']=_digest(f.starts[-1]['request'])
    else:f.program['captured_native_request']['regression_replaced_source']=True


def test_real_native_claim_seals_both_sources_and_receipt_is_detached(f):
    expected=_digest(f.starts[-1]['request']),_digest(f.program['captured_native_request'])
    old=deepcopy((f.stops,f.starts,f.program,f.ff))
    assert seals(f)==(None,None)
    assert producer(f)==[(STOP_BYTE,1,1,STOP_PC)]
    assert seals(f)==expected
    receipt=f.owner.retirement_receipt()
    assert (receipt['source_start_request_sha256'],receipt['source_programming_request_sha256'])==expected
    assert checked_retirement(receipt)==receipt
    receipt['request']['parents']['completed_starts']='0'*64
    assert f.owner.retirement_receipt()['request']['parents']['completed_starts']!='0'*64
    assert (f.stops,f.starts,f.program,f.ff)==old
    assert f.owner._event==f.owner._completed==0 and f.pulses==[]


@pytest.mark.parametrize('kind',['start','program'])
@pytest.mark.parametrize('stage',['pre','store','commit'])
def test_source_mutation_cannot_rebase_pre_store_or_committed_receipt(f,kind,stage):
    if stage=='pre':before_store(f)
    elif stage=='store':before_commit(f)
    else:producer(f)
    original=seals(f);mutate_source(f,kind)
    assert f.owner._source_hashes()!=original
    if stage=='pre':
        with pytest.raises(Trap):f.owner.observe_native_store(STOP_BYTE,1,1,pc=STOP_PC,sp=FRAME_SP)
        assert not f.owner._saw_store and f.owner._request is None
    elif stage=='store':
        f.clock+=1
        with pytest.raises(Trap):f.owner.observe_native_instruction(STOP_COMMIT_PC)
        assert f.owner._request is None
    else:
        with pytest.raises(ValueError,match='sealed'):f.owner.validate_state()
        with pytest.raises(ValueError,match='sealed'):f.owner.retirement_receipt()
    assert seals(f)==original and f.owner._event==f.owner._completed==0 and f.pulses==[]


@pytest.mark.parametrize('kind',['start','program'])
def test_repeated_pre_instruction_never_replaces_a_sealed_source(f,kind):
    before_store(f);original=seals(f);mutate_source(f,kind)
    try:accepted=f.owner.observe_native_instruction(STOP_PC)
    except Trap:accepted=False
    # The base owner may decline a duplicate pre rather than diagnose it.
    # Either rejection must preserve the real first pre and its sealed hashes.
    assert accepted is False
    assert seals(f)==original and f.owner._request is None and f.pulses==[]


@pytest.fixture
def receipt(f):
    producer(f)
    return f.owner.retirement_receipt()


@pytest.mark.parametrize('field,value',[
    ('source_start_request_sha256',None),('source_start_request_sha256',True),
    ('source_start_request_sha256','0'*63),('source_programming_request_sha256','G'*64),
    ('source_programming_request_sha256',0),('source_programming_request_sha256',{}),
])
def test_helper_rejects_missing_or_untyped_source_identity(receipt,field,value):
    receipt[field]=value
    with pytest.raises(Trap):checked_retirement(receipt)


@pytest.mark.parametrize('field,value',[
    ('native_stop_clear',dict(CLEAR,value=False)),('native_stop_clear',dict(CLEAR,width=True)),
    ('native_stop_clear',dict(CLEAR,pc=float(CLEAR['pc']))),('native_control3',dict(CONTROL3,value=3.0)),
    ('native_control3',1),('request',dict(STOP,source='continuously-observed-native-stop-cycle',
        cycle_serial=True,frame_sp=FRAME_SP)),
])
def test_helper_does_not_accept_numeric_aliases_or_unrecorded_native_payloads(receipt,field,value):
    receipt[field]=value
    with pytest.raises(Trap):checked_retirement(receipt)


def test_stop_validation_view_changes_only_the_actual_later_invalidation(f,receipt):
    historical=deepcopy(f.stops[-1]);current=deepcopy(historical)
    opened = dict(address=historical['request']['address'], width=1, value=0, pc=0x080E8F50)
    assert historical['invalidating_stop_write'] == opened
    current['invalidating_stop_write']=dict(STOP)
    before=deepcopy(current);source_receipt=deepcopy(receipt)
    assert retained_stop_view(current,receipt)==historical
    assert current==before and receipt==source_receipt
    assert current['issued_notifications']==historical['issued_notifications']==7
    assert current['virtual_inputs']==historical['virtual_inputs']


def test_clear_validation_view_requires_its_additional_actual_receipt(f,receipt):
    historical=deepcopy(f.stops[-1]);current=deepcopy(historical)
    current['invalidating_stop_write']=dict(CLEAR)
    with pytest.raises(Trap):retained_stop_view(current,receipt)
    # Constructed helper payload, not claimed native seven-event execution.
    with_clear=deepcopy(receipt);with_clear['native_stop_clear']=dict(CLEAR)
    assert retained_stop_view(current,with_clear)==historical
    assert receipt['native_stop_clear']is None


@pytest.mark.parametrize('change',[dict(value=True),dict(value=1.0),dict(width=True),
    dict(value=2),dict(pc=STOP_PC+2),dict(address=STOP_BYTE+1)])
def test_unknown_or_untyped_stop_invalidation_is_never_hidden(f,receipt,change):
    current=deepcopy(f.stops[-1]);current['invalidating_stop_write']=dict(STOP,**change)
    before=deepcopy(current)
    with pytest.raises(Trap):retained_stop_view(current,receipt)
    assert current==before


def test_start_control3_view_requires_actual_receipt_and_keeps_spent_inputs(f,receipt):
    historical=deepcopy(f.starts[0]);assert historical['invalidating_native_write']==START1
    current=deepcopy(historical);current['invalidating_native_write']=dict(CONTROL3)
    before=deepcopy(current)
    with pytest.raises(Trap):retained_start_view(current,receipt)
    # Constructed helper payload, not a new live control/completion.
    with_control=deepcopy(receipt);with_control['native_control3']=dict(CONTROL3)
    assert retained_start_view(current,with_control)==historical
    assert current==before and current['issued_test_inputs']==historical['issued_test_inputs']==2


@pytest.mark.parametrize('change',[dict(value=3.0),dict(width=True),dict(pc=CONTROL3['pc']+2)])
def test_untyped_or_other_start_write_remains_unnormalized(f,receipt,change):
    current=deepcopy(f.starts[0]);current['invalidating_native_write']=dict(CONTROL3,**change)
    before=deepcopy(current);with_control=deepcopy(receipt);with_control['native_control3']=dict(CONTROL3)
    assert retained_start_view(current,with_control)==before and current==before


def test_without_receipt_neither_helper_can_hide_a_later_write(f):
    stop=deepcopy(f.stops[-1]);stop['invalidating_stop_write']=dict(STOP)
    start=deepcopy(f.starts[0]);start['invalidating_native_write']=dict(CONTROL3)
    assert retained_stop_view(stop,None)==stop and retained_start_view(start,None)==start
