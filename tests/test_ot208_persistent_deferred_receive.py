"""Actual first deferred triplet linked to the persisted cold initial pass."""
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
from ot208.virtual_deferred_receive_underflow import VirtualDeferredReceiveUnderflowInputs, READS
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PERSISTENT_DEFERRED_STATE')
    if not firmware or not path:pytest.skip('external image and genuine persisted pre-deferred archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='c06583590ae6b223955f9bb14bb1d400af194e39b463d817158ea668ba64f904'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(47487920,94508586,0x0818365E)
    assert m.virtual_receive_underflow.snapshot()['issued_test_words']==9
    assert m.virtual_deferred_receive_underflow.snapshot()['issued_test_words']==0
    return m


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],cpsr=m.cpu.cpsr,
        requests=deepcopy(m.dsp_runtime_request.snapshot()),initial=deepcopy(m.virtual_receive_underflow.snapshot()),
        marker=deepcopy(m.virtual_frame_marker.snapshot()),timing=deepcopy(m.tdma_clock.snapshot()),clock=m.device_clock())
    def read(address,size):
        for begin,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if begin<=address<address+size<=begin+len(data):return bytes(data[address-begin:address-begin+size])
        pytest.fail('guard inspected an MMIO or unbounded source')
    f.kwargs=dict(memory_read=read,registers=lambda n:f.regs[n],request_snapshot=lambda:f.requests,
        initial_policy_snapshot=lambda:f.initial,marker_snapshot=lambda:f.marker,timing_snapshot=lambda:f.timing,
        device_clock=lambda:f.clock)
    f.owner=VirtualDeferredReceiveUnderflowInputs(f.image,**f.kwargs,enabled=True)
    return f


def issue(f):return f.owner.read_override(0x50000110,2,pc=0x0818365E,sp=0x40005C38)


def test_first_deferred_word_uses_the_actual_initial_fifo_and_next_tdma_frame(source):
    f=source;before=deepcopy((f.requests,f.initial,f.marker)),bytes(f.low),bytes(f.sram)
    assert issue(f)==0
    assert f.owner.snapshot()['issued_test_words']==1
    assert f.owner.snapshot()['first_device_tick']==94508586
    assert (f.requests,f.initial,f.marker)==before[0] and (bytes(f.low),bytes(f.sram))==before[1:]


@pytest.mark.parametrize('kind',['missing-initial','initial-fifo','initial-frame','initial-digest','first-request','old-source',
    'fifo-producer','fifo-consumer','deferred-slot','next-batch','marker-slot','delimiter','task','hisr-name','hisr-frame',
    'input-consumer-register','timing-frame','request-pair','marker-count','saved-channel','prior-results'])
def test_missing_or_changed_initial_receipt_native_fifo_and_current_context_reject(source,kind):
    f=source
    if kind=='missing-initial':f.initial.pop('native_cold_receive_context')
    elif kind=='initial-fifo':f.initial['native_cold_receive_context']['fifo_producer']+=1
    elif kind=='initial-frame':f.initial['native_cold_receive_context']['tdma_frame']+=1
    elif kind=='initial-digest':f.initial['pending_request_digest']='0'*64
    elif kind=='first-request':f.requests['requests'][0]['bpi_prefix_proof']['data_writes']+=1
    elif kind=='old-source':f.requests['requests'][0].pop('bpi_prefix_proof')
    elif kind in('fifo-producer','fifo-consumer','deferred-slot','next-batch','marker-slot','delimiter','hisr-name','hisr-frame','saved-channel','prior-results'):
        address={'fifo-producer':0xB9E3C,'fifo-consumer':0xB9E40,'deferred-slot':0xB9EAC,'next-batch':0xB9EB4,
            'marker-slot':0xB9EBC,'delimiter':0xB9E44,'hisr-name':0x1FB58,'hisr-frame':0x1FB70,
            'saved-channel':0xBB61C,'prior-results':0x458B4}[kind]
        f.low[address]^=1
    elif kind=='task':f.sram[0x6594]^=1
    elif kind=='input-consumer-register':f.regs[2]+=1
    elif kind=='timing-frame':f.timing['timed_events']['validation_count']+=1
    elif kind=='request-pair':
        [row for row in f.timing['timed_events']['recent'] if row.get('kind')=='dtirq_timing_request'][-2]['asserted']=False
    elif kind=='marker-count':f.marker['issued_test_inputs']=1
    else:raise AssertionError(kind)
    with pytest.raises(Trap):issue(f)
    assert f.owner.snapshot()['issued_test_words']==0


def test_original_native_deferred_three_reads_compute_their_own_result_and_filter(source):
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE,UC_HOOK_MEM_READ
    from unicorn import arm_const as arm
    f=source;cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram),(0x50000000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    ids=[getattr(arm,f'UC_ARM_REG_R{n}') for n in range(13)]+[arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for register,value in zip(ids,f.regs):cpu.reg_write(register,value)
    f.clock-=1
    def timing():
        f.timing['last_instruction']=f.clock;f.timing['counter']=(f.clock//32)%5000
        f.timing['timed_events']['total_qbits']=f.clock//32;return f.timing
    owner=VirtualDeferredReceiveUnderflowInputs(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(ids[n]),timing_snapshot=timing)),enabled=True)
    reads=[];callbacks=[];before=deepcopy((f.requests,f.initial,f.marker))
    def code(cpu,pc,width,user):
        if pc==0x400018D0:cpu.emu_stop()
        else:f.clock+=1
        if pc==0x080EF274:callbacks.append(tuple(cpu.reg_read(ids[n]) for n in range(4)))
    def read(cpu,access,address,width,value,user):
        pc,sp=cpu.reg_read(ids[15]),cpu.reg_read(ids[13]);value=owner.read_override(address,width,pc=pc,sp=sp)
        assert value==0;reads.append((address,pc,width,sp));cpu.mem_write(address,value.to_bytes(width,'little'))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_READ,read,begin=0x50000000,end=0x50000FFF)
    cpu.emu_start(0x0818365F,0,count=10000)
    assert cpu.reg_read(ids[15])==0x400018D0
    assert reads==[(a,p,2,0x40005C38 if n==0 else 0x40005C24) for n,(a,p,v) in enumerate(READS)]
    assert len(callbacks)==1 and callbacks[0][0]==0 and callbacks[0][1]&0xFFFF==2
    assert callbacks[0][2:]==(0x080EF275,0x40005C24)
    assert bytes(cpu.mem_read(0x458B4,24))==struct.pack('<3H',0,0,2)*4
    assert struct.unpack('<4h',cpu.mem_read(0xBAA2C,8))==(-887,)*4
    assert (f.requests,f.initial,f.marker)==before
    assert owner.snapshot()['issued_test_words']==3


def test_normal_deferred_pass_and_complete_state_preserve_all_earlier_input_receipts(actual,evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    before=deepcopy((m.virtual_receive_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.virtual_frame_marker.snapshot()))
    for _ in range(1000):
        if m.virtual_deferred_receive_underflow.snapshot()['issued_test_words']==3:break
        assert m.run(1,quantum=1)=='budget_exhausted'
    else:pytest.fail('native deferred three-word pass did not complete')
    assert (m.virtual_receive_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.virtual_frame_marker.snapshot())==before
    target=tmp_path/'actual-persistent-deferred.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    with pytest.raises(Trap):m.virtual_deferred_receive_underflow.read_override(0x50000110,2,pc=0x0818365E,sp=0x40005C38)
