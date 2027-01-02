"""Actual cold frame plus isolated native liveness/authority tests.

The exhaustive words are explicit arithmetic test inputs, not physical DSP
outputs or a live firmware input policy. Native Machine acceptance is separate.
"""
from copy import copy,deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_READ,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import opaque_dsp_bit0_clear as clear
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


IDS=[getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13)]+[
    arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC]


@pytest.fixture(scope='module')
def actual():
    fw,state=(os.environ.get(k)for k in ('OT208_UNLOCKED_FIRMWARE','OT208_DSP_BIT0_CLEAR_STATE'))
    if not fw or not state:pytest.skip('external image and genuine mode2 pre-read archive required')
    path=Path(state);d=json.loads((path.parent/'diagnostic.json').read_text())
    m=load_state(OT208Machine(fw,OT208Profile(**d['settings'])),path)
    assert m.cpu.reg(15)==clear.READ_PC and m.instruction_clock()==92745838
    assert m.board.sherif.word_known_mask(clear.ADDRESS)==0 and not m.opaque_dsp_bit0_control._issued
    return m


@pytest.fixture
def f(actual):
    # Detached actual metadata. Only the known read-only handoff callbacks keep
    # their original bindings; all authoritative maps/counters are independent.
    authority=copy(actual.board.sherif)
    for key,value in vars(authority).copy().items():
        if key not in('_state_callbacks','_word_callbacks'):setattr(authority,key,deepcopy(value))
    f=SimpleNamespace(image=actual.firmware.data,low=bytearray(actual.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000,0xA000)),authority=authority,
        regs=[actual.cpu.reg(n)for n in range(16)])
    def read(a,n):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('proof attempted device/unbounded read')
    f.read=read
    f.args=dict(memory_read=read,registers=lambda n:f.regs[n],sherif_snapshot=authority.snapshot,
        word_known_mask=authority.word_known_mask,record_partial=authority.record_bit0_control_clear)
    f.owner=clear.OpaqueDSPBit0Clear(f.image,enabled=True,**f.args)
    return f


def issue(f,**args):
    return f.owner.read_override(**(dict(address=clear.ADDRESS,width=2,pc=clear.READ_PC,
        sp=clear.FRAME_SP,r2=f.regs[2])|args))


def test_default_off_and_legacy_or_reader_delegate_without_querying_any_source(f):
    def forbidden(*a,**k):pytest.fail('inactive/delegated clear queried runtime')
    owner=clear.OpaqueDSPBit0Clear(f.image,**{k:forbidden for k in f.args})
    assert owner.read_override(clear.ADDRESS,2,pc=clear.READ_PC,sp=clear.FRAME_SP)is None
    assert not owner.write_override(clear.ADDRESS,2,0,pc=clear.STORE_PC)
    owner.validate_state()
    owner.enabled=True
    assert owner.read_override(clear.ADDRESS,2,pc=clear.OR_READ_PC,sp=clear.FRAME_SP)is None
    assert owner.read_override(clear.ADDRESS+2,2,pc=clear.READ_PC,sp=clear.FRAME_SP)is None
    assert not owner.snapshot()['issued']


@pytest.mark.parametrize('bad',['width','pc','sp','register','mode','frame','task','stack','entry',
    'saved-task-sp','callback','code','known','typed-mask','handoff','hash'])
def test_actual_initial_context_cannot_be_inferred_or_broadened(f,bad):
    args={}
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=clear.READ_PC+2
    elif bad=='sp':args['sp']=clear.FRAME_SP-4
    elif bad=='register':f.regs[1]=1
    elif bad=='mode':f.low[clear.MODE_ADDRESS]=1
    elif bad=='frame':f.sram[0x5C58]^=1
    elif bad in('task','stack','entry','saved-task-sp'):
        f.low[clear.TASK+{'task':0x10,'stack':0x24,'entry':0x5C,'saved-task-sp':0x28}[bad]]^=1
    elif bad=='callback':f.low[0xFB94]=0
    elif bad=='code':f.image=f.image[:0xED038]+bytes([f.image[0xED038]^1])+f.image[0xED039:]
    elif bad=='known':f.authority.write_override(clear.ADDRESS,2,0,pc=0x08000000)
    elif bad=='typed-mask':f.owner._mask=lambda a:False
    elif bad=='handoff':f.authority.active=False
    else:f.owner._sherif=lambda:dict(f.authority.snapshot(),full_known_words_sha256='invalid')
    before=f.owner.snapshot()
    with pytest.raises(Trap):issue(f,**args)
    assert f.owner.snapshot()==before


def test_clear_publication_is_partial_zero_and_does_not_promote_generic_readback(f):
    a=f.authority;full=a.snapshot()['full_known_words_sha256'];before=a.known_words
    assert a.record_bit0_control_clear(value=0,pc=clear.STORE_PC)
    assert a.word_known_mask(clear.ADDRESS)==1 and a.known_words==before
    assert a.snapshot()['full_known_words_sha256']==full
    assert a.snapshot()['partial_words'][clear.ADDRESS]==dict(representative=0,known_mask=1,unknown_mask=0xFFFE)
    with pytest.raises(Trap):a.read_override(clear.ADDRESS,2)
    with pytest.raises(Trap):a.record_bit0_control_clear()
    with pytest.raises(Trap):a.record_bit0_control_update()


@pytest.mark.parametrize('observer',['board','global'])
def test_a_same_pc_store_without_original_instruction_progress_cannot_publish(f,observer):
    assert issue(f)==0
    before=f.authority.snapshot()['partial_words']
    with pytest.raises(Trap):
        if observer=='board':f.owner.write_override(clear.ADDRESS,2,0,pc=clear.STORE_PC,sp=clear.FRAME_SP)
        else:f.owner.observe_guest_write(clear.ADDRESS,2,0,pc=clear.STORE_PC)
    assert f.authority.word_known_mask(clear.ADDRESS)==0
    assert f.authority.snapshot()['partial_words']==before


@pytest.mark.parametrize('field,value',[('_step',0),('_completed',True),('_board_store',True),('_source',{})])
def test_unissued_archive_cannot_contain_late_echo_or_clobber_history(f,field,value):
    setattr(f.owner,field,value)
    with pytest.raises(ValueError):f.owner.validate_state()


@pytest.mark.parametrize('bad',['value','bool','pc','inactive','disabled','full-known','partial-known'])
def test_separate_authority_helper_cannot_publish_without_exact_uninitialized_source(f,bad):
    a=f.authority;args={}
    if bad=='value':args['value']=1
    elif bad=='bool':args['value']=False
    elif bad=='pc':args['pc']=clear.STORE_PC+2
    elif bad=='inactive':a.active=False
    elif bad=='disabled':a.enabled=False
    elif bad=='full-known':a.write_override(clear.ADDRESS,2,0,pc=0x08000000)
    else:a.record_bit0_control_update()
    before=deepcopy(a._words),deepcopy(a._known_masks)
    with pytest.raises(Trap):a.record_bit0_control_clear(**args)
    assert (a._words,a._known_masks)==before


def native(f):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x58000000,bytes(0x1000))):
        uc.mem_map(base,len(data));uc.mem_write(base,bytes(data))
    uc.reg_write(arm.UC_ARM_REG_CPSR,0x60000033)
    for reg,value in zip(IDS,f.regs):uc.reg_write(reg,value)
    return uc


@pytest.mark.parametrize('global_first',[False,True])
@pytest.mark.parametrize('persisted_startup', [False, True])
def test_actual_original_clear_echo_and_clobber_require_both_store_observers(f,global_first,persisted_startup):
    if persisted_startup:
        f.regs[2:4] = [0x2710, clear.FRAME_SP+8]
    uc=native(f);owner=f.owner;owner._read=uc.mem_read;owner._regs=lambda n:uc.reg_read(IDS[n]);writes=[]
    before=bytes(f.low),bytes(f.sram),f.authority.known_words
    def read(uc,kind,a,n,v,user):
        result=owner.read_override(a,n,pc=uc.reg_read(IDS[15]),sp=uc.reg_read(IDS[13]),r2=uc.reg_read(IDS[2]))
        assert result==0;uc.mem_write(a,result.to_bytes(n,'little'))
    def step(uc,pc,size,user):
        if pc==clear.READ_PC:return
        owner.observe_instruction(pc,r0=uc.reg_read(IDS[0]),r1=uc.reg_read(IDS[1]),
            r2=uc.reg_read(IDS[2]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(IDS[13]))
        if pc==clear.GATE_PC:uc.emu_stop()
    def write(uc,kind,a,n,v,user):
        pc=uc.reg_read(IDS[15]);kw=dict(pc=pc,sp=uc.reg_read(IDS[13]))
        if global_first:owner.observe_guest_write(a,n,v,pc=pc)
        assert owner.write_override(a,n,v,**kw)
        if not global_first:owner.observe_guest_write(a,n,v,pc=pc)
        writes.append((a,n,v,pc))
    uc.hook_add(UC_HOOK_MEM_READ,read,begin=clear.ADDRESS,end=clear.ADDRESS+1)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    uc.hook_add(UC_HOOK_CODE,step)
    uc.emu_start(clear.READ_PC|1,0,count=32)
    assert writes==[(clear.ADDRESS,2,0,clear.STORE_PC)]
    assert owner._completed and not owner.sequence_pending and uc.reg_read(IDS[1])==clear.CLOBBER_VALUE
    assert uc.reg_read(arm.UC_ARM_REG_CPSR)==0x80000033
    assert (bytes(uc.mem_read(0,0x100000)),bytes(uc.mem_read(0x40000000,0xA000)),f.authority.known_words)==before
    owner.validate_state()
    with pytest.raises(Trap):f.authority.read_override(clear.ADDRESS,2)
    assert owner.read_override(clear.ADDRESS,2,pc=clear.READ_PC,sp=clear.FRAME_SP)is None
    assert not owner.write_override(clear.ADDRESS,2,0,pc=clear.STORE_PC)


@pytest.mark.parametrize('bad',['pc','flags','r1','preserved','mode','frame','metadata','disabled'])
def test_pending_unknown_register_or_flags_cannot_escape(f,bad):
    assert issue(f)==0;f.regs[15]=clear.PATH[0];f.regs[1]=0
    args=dict(pc=f.regs[15],r0=f.regs[0],r1=0,r2=f.regs[2],cpsr=0x60000033,sp=clear.FRAME_SP)
    if bad=='pc':args['pc']+=2
    elif bad=='flags':args['cpsr']^=1
    elif bad=='r1':args['r1']=1
    elif bad=='preserved':f.regs[8]^=1
    elif bad=='mode':f.low[clear.MODE_ADDRESS]=1
    elif bad=='frame':f.sram[0x5C54]^=1
    elif bad=='metadata':f.owner._known_hash='0'*64
    else:f.owner.enabled=False
    with pytest.raises(Trap):f.owner.observe_instruction(**args)
    assert f.authority.word_known_mask(clear.ADDRESS)==0 and f.owner.sequence_pending


def test_every_even_and_odd_halfword_has_only_the_same_port_masked_echo_before_convergence(f):
    """Exhaustive isolated native arithmetic, not 65,536 virtual DSP replies."""
    uc=native(f);context=uc.context_save();expected_word=[0];stores=[]
    def stop(uc,pc,size,user):uc.emu_stop()
    def write(uc,kind,a,n,v,user):
        assert (a,n,v)==(clear.ADDRESS,2,expected_word[0]&0xFFFE)
        stores.append(v)
    uc.hook_add(UC_HOOK_CODE,stop,begin=clear.GATE_PC,end=clear.GATE_PC)
    uc.hook_add(UC_HOOK_MEM_WRITE,write)
    baseline=None
    for word in range(65536):
        expected_word[0]=word;uc.context_restore(context);uc.mem_write(clear.ADDRESS,word.to_bytes(2,'little'))
        uc.emu_start(clear.READ_PC|1,0,count=32)
        result=tuple(uc.reg_read(reg)for reg in IDS)+(uc.reg_read(arm.UC_ARM_REG_CPSR),)
        if baseline is None:baseline=result
        assert result==baseline
    assert len(stores)==65536 and stores[::2]==stores[1::2]==list(range(0,65536,2))
    assert bytes(uc.mem_read(0,0x100000))==bytes(f.low)
    assert bytes(uc.mem_read(0x40000000,0xA000))==bytes(f.sram)
