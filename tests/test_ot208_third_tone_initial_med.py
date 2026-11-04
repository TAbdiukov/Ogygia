"""Constructed A MED leaf from actual preFIR, not claimed live MED arrival.

The same original four-access leaf executes; only ordinary register metadata
is arranged for that subsequent raw leaf. No hardware input is supplied.
"""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm
from phoneemu.errors import Trap
from ot208.afe_third_med_configuration_cycle import AFEThirdMEDConfigurationCycle
from ot208.afe_med_configuration_cycle import CONFIGURATION,FRAME_SP,STEPS,RETURN_PC
from tests import test_ot208_third_tone_native_request as request_tests
from tests import test_ot208_third_upsample_fir_copy as fir_tests
from tests import test_ot208_third_med_afe_configuration as old


@pytest.fixture(scope='module')
def evidence():return request_tests.evidence.__wrapped__()


@pytest.fixture
def f(evidence):
    fir=fir_tests.third_fir_fixture.__wrapped__(evidence);fir.owner.enabled=True
    for n in range(16):fir_tests.prepare(fir,n);assert fir_tests.issue(fir,n)
    f=SimpleNamespace(image=evidence.image,diagnostic=evidence.diagnostic,low=fir.low,sram=fir.sram,
        regs=fir.regs,third=fir.owner.snapshot(),previous=deepcopy(evidence.diagnostic['afe_med_configuration_cycle']),
        analog=fir.analog,low2=fir.low2,wt=fir.wt,afe=fir.afe,
        backing={int(a,16):v for a,v in evidence.diagnostic['afe_configuration']['registers'].items()})
    f.read=fir.read
    def previous():return deepcopy(f.previous)|{'shared_configuration_word':f.backing[CONFIGURATION]}
    f.kwargs=dict(memory_read=f.read,registers=lambda n:f.regs[n],third_fir_snapshot=lambda:f.third,
        previous_cycle_snapshot=previous,analog_power_snapshot=lambda:f.analog,second_low2_snapshot=lambda:f.low2,
        second_wt_snapshot=lambda:f.wt,afe_start_snapshot=lambda:f.afe)
    f.owner=AFEThirdMEDConfigurationCycle(f.image,f.backing,**f.kwargs,enabled=True)
    f.regs[3]=0x88;f.regs[14]=RETURN_PC|1
    old.prepare(f,0);return f


def test_constructed_a_four_accesses_keep_sources_and_seal_same_descriptor(f):
    before=deepcopy((f.third,f.previous,f.analog,f.low2,f.wt,f.afe)),bytes(f.low),bytes(f.sram)
    for stage,expected in enumerate((0x900,True,0x100,True)):
        old.prepare(f,stage);assert old.access(f,stage)==expected
    state=f.owner.snapshot();assert state['completed']
    assert state['initial_followup_request']==f.third['initial_followup_request']
    assert(deepcopy((f.third,f.previous,f.analog,f.low2,f.wt,f.afe)),bytes(f.low),bytes(f.sram))==before
    assert f.backing[CONFIGURATION]==0x900 and old.access(f,0)is None


def test_original_native_med_leaf_has_only_four_same_rw_accesses(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in((0,0x100000,f.low),(0x08000000,0x400000,f.image),(0x40000000,0xA000,f.sram)):
        cpu.mem_map(base,size);cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.diagnostic['registers']['cpsr'])
    for reg,value in zip(old.REGS,f.regs):cpu.reg_write(reg,value)
    owner=AFEThirdMEDConfigurationCycle(f.image,f.backing,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(old.REGS[n]),enabled=True)))
    before=deepcopy((f.third,f.previous,f.analog,f.low2,f.wt,f.afe)),dict(f.backing)
    accesses=[];ordinary=[]
    def read(u,offset,width,user):
        pc=u.reg_read(old.REGS[15]);value=owner.read_override(0x80400000+offset,width,pc=pc,sp=u.reg_read(old.REGS[13]))
        assert value is not None;accesses.append(('read',0x80400000+offset,width,value,pc));return value
    def write(u,offset,width,value,user):
        pc=u.reg_read(old.REGS[15]);assert owner.write_override(0x80400000+offset,width,value,pc=pc,sp=u.reg_read(old.REGS[13]))
        accesses.append(('write',0x80400000+offset,width,value,pc))
    def stop(u,pc,n,user):
        if pc==RETURN_PC:u.emu_stop()
    cpu.mmio_map(0x80400000,0x1000,read,None,write,None);cpu.hook_add(UC_HOOK_CODE,stop)
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda u,k,a,n,v,s:ordinary.append((a,n,v))if a<0x50000000 else None)
    cpu.emu_start(STEPS[0][1]|1,0,count=64)
    assert cpu.reg_read(old.REGS[15])==RETURN_PC and not ordinary
    assert accesses==[(d,CONFIGURATION,2,v,pc)for d,pc,v in STEPS]and owner.snapshot()['completed']
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    assert(deepcopy((f.third,f.previous,f.analog,f.low2,f.wt,f.afe)),f.backing)==before
    assert f.low[0x45B7C:0x45B84]==bytes.fromhex('0400000003000000')


@pytest.mark.parametrize('bad',['descriptor-missing','descriptor-bool','descriptor-padding','copy15','copyword',
    'previous-record','previous-count','previous-phase','previous-parent','low2-mask','oldzero','nativeopen',
    'wt-source','queue','frame','packet-byte','wrong-width','wrong-pc','cfg-stale'])
def test_wrong_a_sources_or_native_leaf_context_reject_without_mutation(f,bad):
    changes={}
    if bad=='descriptor-missing':f.third.pop('initial_followup_request')
    elif bad=='descriptor-bool':f.third['initial_followup_request']['handle_address']=True
    elif bad=='descriptor-padding':f.third['initial_followup_request']['request_words'][1]^=0x100
    elif bad=='copy15':f.third['captured_halfwords']=15
    elif bad=='copyword':f.third['captured_writes'][0]['value']=0
    elif bad=='previous-record':f.previous['captured_accesses'][0]['value']=0
    elif bad=='previous-count':f.previous['mcu_configuration_reads']=True
    elif bad=='previous-phase':f.previous['pending_analog_ff_before_cleanup']={}
    elif bad=='previous-parent':f.previous['predecessor_history_sha256']=None
    elif bad=='low2-mask':f.low2['unknown_mask']=0
    elif bad=='oldzero':f.analog['captured_second_queued_zero']['value']=255
    elif bad=='nativeopen':f.wt['invalidating_stop_write']['value']=1
    elif bad=='wt-source':f.wt['request']['parents']['analog']='0'*64
    elif bad=='queue':f.low[0x45B7C]=3
    elif bad=='frame':f.low[FRAME_SP+0xA4]^=4
    elif bad=='packet-byte':f.low[0x12825]^=1
    elif bad=='wrong-width':changes['width']=4
    elif bad=='wrong-pc':changes['pc']=STEPS[0][1]+2
    else:f.backing[CONFIGURATION]=0x100
    before=f.owner.snapshot(),dict(f.backing),bytes(f.low),bytes(f.sram)
    if bad=='copy15':
        # Complete flag cannot credit a truncated typed count.
        with pytest.raises(Trap):old.access(f,0,**changes)
    else:
        with pytest.raises(Trap):old.access(f,0,**changes)
    assert(f.owner.snapshot(),f.backing,bytes(f.low),bytes(f.sram))==before


def test_packet_owned_bytes_and_parent_histories_cannot_change_between_leaf_accesses(f):
    assert old.access(f,0)==0x900;old.prepare(f,1);f.low[0x12825]^=1
    before=f.owner.snapshot(),dict(f.backing)
    with pytest.raises(Trap):old.access(f,1)
    assert(f.owner.snapshot(),f.backing)==before
