"""The same unknown-high15 OR1 through the actual persisted cancellation path."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_dsp_bit0_control import OpaqueDSPBit0ControlEcho, ADDRESS, READ_PC, PATH
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_CANCELLED_BIT0_STATE')
    if not firmware or not path:pytest.skip('external image and genuine cancelled-receive pre-OR1 complete archive required')
    path=Path(path)
    assert sha256(path.read_bytes()).hexdigest()=='5454cdad324e16a5f7798ccdde6479afad25468e5042fa65e760f7aa99c007b5'
    manifest=json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['frozen_source_changes']==manifest['source_changes_during_copy']==[]
    return firmware,path,OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))


@pytest.fixture(scope='module')
def actual(evidence):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(51490178,100593187,READ_PC)
    assert m.dsp_runtime_request.snapshot()['request_count']==164
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words']==465
    assert not m.opaque_dsp_bit0_control.snapshot()['issued']
    return m


@pytest.fixture
def source(actual):
    m=actual
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        context=deepcopy(dict(cancellation=m.native_receive_job_cancellation.snapshot(),
            requests=m.dsp_runtime_request.snapshot(),receive=m.virtual_receive_job_underflow.snapshot())),records=[])
    def read(address,size):
        for base,data in((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('the opaque guard inspected MMIO or an unbounded source')
    f.model=OpaqueDSPBit0ControlEcho(f.image,memory_read=read,registers=lambda n:f.regs[n],
        sherif_snapshot=m.board.sherif.snapshot,word_known_mask=m.board.sherif.word_known_mask,
        record_partial=lambda **kw:f.records.append(kw),enabled=True,cancelled_receive_context=lambda:f.context)
    return f


def issue(f):return f.model.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def test_same_word_representative_learns_no_initial_bit_and_mutates_no_parent_or_memory(source):
    f=source;before=deepcopy(f.context),bytes(f.low),bytes(f.sram)
    assert issue(f)==0
    assert f.model.snapshot()['known_mask']==0 and f.model.snapshot()['unknown_mask']==0xFFFF
    assert (f.context,bytes(f.low),bytes(f.sram))==before
    assert f.records==[] and f.model.sequence_pending


@pytest.mark.parametrize('register',[2,3,7,8,9])
def test_unused_inherited_registers_are_sealed_until_the_original_clobber(source,register):
    f=source;f.regs[register]=0x12345678
    assert issue(f)==0
    f.regs[15]=PATH[0];f.regs[1]=0;f.regs[register]^=1
    with pytest.raises(Trap):f.model.observe_instruction(PATH[0],r0=f.regs[0],r1=0,r2=f.regs[2],
        cpsr=0x60000033,sp=f.regs[13])
    assert f.records==[]


@pytest.mark.parametrize('kind',['no-callback','no-receipt','receipt-prefix','receipt-commit','output-count','last-output',
    'receive-words','receive-stage','receive-receipt','result-fifo','old-consumer','callback-table','mode','operand','caller',
    'task','task-magic','task-name','task-frame','frame-chain','code','replacement-issued'])
def test_partial_stale_or_changed_context_keeps_the_unknown_word_diagnostic(source,kind):
    f=source
    if kind=='no-callback':f.model.configure_cancelled_receive_context(None)
    elif kind=='no-receipt':f.context['cancellation']['native_entry']=None
    elif kind=='receipt-prefix':f.context['cancellation']['native_entry']['source_request_prefix_sha256']='0'*64
    elif kind=='receipt-commit':f.context['cancellation']['native_commit']=None
    elif kind=='output-count':f.context['requests']['request_count']=160
    elif kind=='last-output':f.context['requests']['requests'][-1]['native_job']['native_cancellation_sha256']='0'*64
    elif kind=='receive-words':f.context['receive']['issued_test_words']-=3
    elif kind=='receive-stage':f.context['receive']['next_word_index']=1
    elif kind=='receive-receipt':f.context['receive']['native_job_state']['native_cancellation_sha256']='0'*64
    elif kind in('result-fifo','old-consumer','callback-table','mode','task-magic','task-name','task-frame','replacement-issued'):
        address={'result-fifo':0x458AC,'old-consumer':0x45868,'callback-table':0xFB94,'mode':0x44378,
            'task-magic':0x2949C,'task-name':0x294A0,'task-frame':0x294B8,'replacement-issued':0x445A4}[kind]
        f.low[address]^=1
    elif kind=='operand':f.regs[4]^=4
    elif kind=='caller':f.regs[14]^=2
    elif kind=='task':f.sram[0x6594]^=4
    elif kind=='frame-chain':f.sram[f.regs[13]-0x40000000+4]^=1
    elif kind=='code':f.image=f.image[:READ_PC-0x08000000]+bytes(2)+f.image[READ_PC-0x08000000+2:]
    with pytest.raises(Trap):issue(f)
    assert f.records==[] and not f.model.snapshot()['issued']


def test_normal_native_or1_both_store_observers_and_clobber_retain_fifteen_unknown_bits(evidence,tmp_path):
    m=savestates.load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    before=deepcopy((m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot()))
    for _ in range(32):
        assert m.run(1,quantum=1)=='budget_exhausted'
        if m.opaque_dsp_bit0_control.snapshot()['completed']:break
    else:pytest.fail('original OR1/store/clobber did not complete')
    state=m.opaque_dsp_bit0_control.snapshot()
    assert state['board_store_validated'] and state['global_store_observed']
    assert state['known_mask']==1 and state['unknown_mask']==0xFFFE
    assert m.board.sherif.word_known_mask(ADDRESS)==1
    assert ADDRESS not in m.board.sherif.known_words
    assert m.cpu.reg(0)==1 and m.cpu.reg(1)==0x6B244
    with pytest.raises(Trap,match='consume unknown bits'):m.board.sherif.read_override(ADDRESS,2)
    assert (m.dsp_runtime_request.snapshot(),m.virtual_receive_job_underflow.snapshot(),
        m.native_receive_job_cancellation.snapshot(),m.virtual_receive_underflow.snapshot(),m.virtual_deferred_receive_underflow.snapshot())==before
    target=tmp_path/'actual-cancelled-or1.ppst';savestates.save_state(m,target)
    restored=savestates.load_state(OT208Machine(evidence[0],evidence[2]),target)
    assert compare(m,restored)['equal']
    assert restored.board.sherif.word_known_mask(ADDRESS)==1
