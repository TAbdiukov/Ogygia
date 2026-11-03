"""CPU-only receipts from the genuine persisted-boot cancel4/0 boundary."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.native_receive_job_cancellation import (
    NativeReceiveJobCancellation, validated_cancellation, ENTRY, UNLINK, TARGET_STORE, COMMIT, JOB, REGISTRY, TARGET,
)
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_savestates import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_RECEIVE_CANCEL_STATE')
    if not firmware or not path:pytest.skip('external image and genuine pre-cancel complete archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='95014aebb289d57cb21c4028f48da4fa220691af6d7f26453d174d84b2e9676c'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51370068,100473077,ENTRY)
    assert m.dsp_runtime_request.snapshot()['request_count']==160
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==453
    assert int.from_bytes(m.diagnostic_memory_read(TARGET,4),'little')==2740
    return m


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr,clock=m.device_clock(),requests=deepcopy(m.dsp_runtime_request.snapshot()),
        initial=deepcopy(m.virtual_receive_underflow.snapshot()),deferred=deepcopy(m.virtual_deferred_receive_underflow.snapshot()),
        receive=deepcopy(m.virtual_receive_job_underflow.snapshot()),bpi=deepcopy(m.bpi.snapshot()))
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('the CPU-only observer inspected MMIO or an unbounded source')
    f.kwargs=dict(memory_read=read,registers=lambda n:f.regs[n],request_snapshot=lambda:f.requests,
        initial_snapshot=lambda:f.initial,deferred_snapshot=lambda:f.deferred,receive_snapshot=lambda:f.receive,
        bpi_snapshot=lambda:f.bpi,device_clock=lambda:f.clock)
    f.owner=NativeReceiveJobCancellation(f.image,**f.kwargs,enabled=True)
    return f


def native_cancel(f,*,omit=None,change=None):
    """Isolated native CPU fixture, seeded only from the genuine complete archive."""
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
    from unicorn import arm_const as arm
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    owner=NativeReceiveJobCancellation(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(ids[n]))),enabled=True)
    stores=[]
    def code(cpu,pc,width,user):
        f.clock+=1
        if pc in owner.hook_pcs and pc!=omit:owner.observe_instruction(pc)
        if pc==COMMIT:cpu.emu_stop()
    def write(cpu,access,address,width,value,user):
        if address not in(TARGET,REGISTRY):return
        pc,sp=cpu.reg_read(ids[15]),cpu.reg_read(ids[13]);stores.append((address,width,value,pc))
        if pc!=omit:
            args=dict(address=address,width=width,value=value,pc=pc,sp=sp)
            if change is not None:change(args)
            owner.observe_native_store(**args)
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_WRITE,write)
    cpu.emu_start(ENTRY|1,0,count=100)
    return owner,cpu,ids,stores


def test_default_is_passive_and_other_cold_context_cannot_acquire_a_receipt(source):
    f=source;owner=NativeReceiveJobCancellation(f.image,**f.kwargs)
    assert owner.observe_instruction(ENTRY) is False
    assert owner.snapshot()['phase']=='unissued' and owner.snapshot()['effective_target'] is None
    f.initial.pop('native_cold_receive_context')
    assert f.owner.observe_instruction(ENTRY) is False
    assert f.owner.snapshot()['completed'] is False


def test_original_native_unlink_target_and_commit_create_no_inputs_or_counter_changes(source):
    f=source;before=deepcopy((f.requests,f.initial,f.deferred,f.receive,f.bpi))
    owner,cpu,ids,stores=native_cancel(f)
    state=owner.snapshot();proof=validated_cancellation(state,f.requests['requests'])
    assert stores==[(REGISTRY,4,0,UNLINK),(TARGET,4,164,TARGET_STORE)]
    assert state['completed'] is True and proof['source_request_count']==160
    assert (proof['effective_target'],proof['first_drain_logical_serial'],proof['source_input_words'])==(164,156,453)
    assert struct.unpack('<11I',cpu.mem_read(JOB,44))==tuple(proof['native_job_words'][:4]+[164]+proof['native_job_words'][5:])
    assert bytes(cpu.mem_read(REGISTRY,4))==bytes(4)
    assert (f.requests,f.initial,f.deferred,f.receive,f.bpi)==before
    assert cpu.reg_read(ids[15])==COMMIT
    state['native_entry']['effective_target']=2740
    assert owner.snapshot()['native_entry']['effective_target']==164
    assert owner.observe_instruction(ENTRY) is False  # This completed receipt retires; it cannot rearm.


@pytest.mark.parametrize('omit',[ENTRY,UNLINK,TARGET_STORE,COMMIT])
def test_missing_actual_entry_store_or_commit_cannot_be_reconstructed(source,omit):
    if omit in(UNLINK,TARGET_STORE):
        with pytest.raises(Trap):native_cancel(source,omit=omit)
    else:
        owner,cpu,ids,stores=native_cancel(source,omit=omit)
        assert not owner.snapshot()['completed']
        if omit==ENTRY:assert validated_cancellation(owner.snapshot(),source.requests['requests']) is None
        else:
            with pytest.raises(Trap):validated_cancellation(owner.snapshot(),source.requests['requests'])


@pytest.mark.parametrize('kind',['caller','argument','target','issued','consumed','registry','timer','credit-period',
    'pending-ring','result-consumer','bpi-data','bpi-output','request-prefix','input-prefix','deferred-prefix','between-words','code','frame'])
def test_changed_actual_source_or_native_cancel_context_is_diagnostic(source,kind):
    f=source
    if kind=='caller':f.regs[14]^=2
    elif kind=='argument':f.regs[1]=1
    elif kind=='target':f.low[TARGET]^=1
    elif kind=='issued':f.low[JOB+0x14]^=4
    elif kind=='consumed':f.low[JOB+0x18]^=1
    elif kind=='registry':f.low[REGISTRY]^=4
    elif kind=='timer':f.low[0x6AE5C]^=4
    elif kind=='credit-period':f.low[0x6AE60]^=1
    elif kind=='pending-ring':f.low[0x45850+28+(155%16)*4]^=4
    elif kind=='result-consumer':f.low[0x458B0]^=1
    elif kind=='bpi-data':f.bpi['data_writes']+=1
    elif kind=='bpi-output':f.bpi['immediate_output']=None
    elif kind=='request-prefix':f.requests['requests'][0]['bpi_prefix_proof']['data_writes']+=1
    elif kind=='input-prefix':f.initial['pending_request_digest']='0'*64
    elif kind=='deferred-prefix':f.deferred['pending_request_digest']='0'*64
    elif kind=='between-words':f.receive['next_word_index']=1
    elif kind=='code':f.image=f.image[:ENTRY-0x08000000]+bytes(2)+f.image[ENTRY-0x08000000+2:]
    elif kind=='frame':f.regs[13]=0x40009FFC
    with pytest.raises(Trap):f.owner.observe_instruction(ENTRY)
    assert not f.owner.snapshot()['completed']


@pytest.mark.parametrize('key,value',[('width',2),('value',1),('pc',UNLINK+2),('sp',0)])
def test_native_store_width_value_caller_and_frame_are_exact(source,key,value):
    def change(args):
        if args['address']==REGISTRY:args[key]=value
    with pytest.raises(Trap):native_cancel(source,change=change)


@pytest.mark.parametrize('kind',['request-prefix','entry','unlink','target','commit','tick','kernel','effective-target','partial'])
def test_consumer_join_requires_every_receipt_and_immutable_original_request_prefix(source,kind):
    owner,*_=native_cancel(source);state=owner.snapshot();records=deepcopy(source.requests['requests'])
    if kind=='request-prefix':records[159]['command']=7
    elif kind=='entry':state['native_entry']['source_input_words']+=3
    elif kind=='unlink':state['native_registry_store']['pc']+=2
    elif kind=='target':state['native_target_store']['value']=2740
    elif kind=='commit':state['native_commit']['target_store_sha256']='0'*64
    elif kind=='tick':state['native_commit']['device_tick']=state['native_entry']['device_tick']-1
    elif kind=='kernel':state['native_commit']['kernel_clock']+=1
    elif kind=='effective-target':state['effective_target']=2740
    elif kind=='partial':state['completed']=False
    with pytest.raises(Trap):validated_cancellation(state,records)


def run_actual_cancel(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_underflow.snapshot(),
        m.virtual_deferred_receive_underflow.snapshot(),m.virtual_receive_job_underflow.snapshot(),m.bpi.snapshot()))
    assert m.native_receive_job_cancellation.snapshot()['native_entry'] is None
    for _ in range(32):
        assert m.run(1,quantum=1)=='budget_exhausted'
        if m.native_receive_job_cancellation.snapshot()['completed']:break
    else:pytest.fail('original native cancel sequence did not reach its commit')
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_underflow.snapshot(),
        m.virtual_deferred_receive_underflow.snapshot(),m.virtual_receive_job_underflow.snapshot(),m.bpi.snapshot())==before
    assert int.from_bytes(m.diagnostic_memory_read(TARGET,4),'little')==164
    return m


def test_normal_genuine_archive_observes_original_cancel_then_roundtrips_all_receipts(evidence,tmp_path):
    m=run_actual_cancel(evidence)
    target=tmp_path/'actual-cancel-committed.ppst';manifest=savestates.save_state(m,target)
    from ot208.state import configuration
    assert configuration(m)['state_policy'].endswith('-v31')
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    assert restored.native_receive_job_cancellation.snapshot()==m.native_receive_job_cancellation.snapshot()
    assert restored.dsp_runtime_request._cancellation()==restored.native_receive_job_cancellation.snapshot()
    assert restored.virtual_receive_job_underflow._cancellation()==restored.native_receive_job_cancellation.snapshot()
    for _ in range(256):
        assert m.run(1,quantum=1)==restored.run(1,quantum=1)=='budget_exhausted'
    assert compare(m,restored)['equal']


@pytest.mark.parametrize('kind',['missing-root','missing-entry','missing-target','changed-target','changed-link'])
def test_current_archive_requires_the_complete_observed_cancellation_history(evidence,tmp_path,kind):
    m=run_actual_cancel(evidence);source=tmp_path/'good.ppst';bad=tmp_path/'bad.ppst'
    savestates.save_state(m,source)
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]
        if kind=='missing-root':root['attrs'].pop('native_receive_job_cancellation');return
        node=next(n for n in nodes if n.get('cls')=='ot208.native_receive_job_cancellation.NativeReceiveJobCancellation')
        if kind=='missing-entry':node['attrs'].pop('_pre')
        elif kind=='missing-target':node['attrs']['_target_store']=None
        else:
            name='_pre' if kind=='changed-target' else '_commit'
            record=nodes[node['attrs'][name]['ref']]
            key='effective_target' if kind=='changed-target' else 'target_store_sha256'
            record['items']=[(k,2740 if kind=='changed-target' else '0'*64) if k==key else (k,v) for k,v in record['items']]
    rewrite(source,bad,change)
    with pytest.raises(ValueError,match='Incomplete|cancellation'):savestates.load_state(OT208Machine(evidence[0],evidence[2]),bad)
