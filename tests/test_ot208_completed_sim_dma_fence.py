"""Standalone observers with constructed metadata and unchanged native discard.

No test bootstraps the production paused archive. Installed fresh-read replay
and full-Machine archive acceptance are separate integration gates.
"""
from copy import deepcopy
import json
import os
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.completed_sim_dma_fence import NativeSIMDMAStatusReceipt, OpaqueCompletedSIMDMAEMIFence
from ot208.opaque_idle_emi_fence import ADDRESS, READ_PC, CLOBBER_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from tests.test_ot208_sim_dma_quiescence import evidence


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked image required')
    return load_unlocked(path)[0].data


@pytest.fixture
def f(evidence, image):
    root, sources = evidence
    d = json.loads((root / 'diagnostic.json').read_text())
    f = SimpleNamespace(image=image, sources=deepcopy(sources), regs=d['registers']['registers'][:],
        cpu=102033963, tick=113559045, low=bytearray((root/'low-ram.bin').read_bytes()),
        sram=bytearray((root/'sram.bin').read_bytes()), flash=deepcopy(d['flash']))
    def read(a, n):
        for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if base <= a < a+n <= base+len(data): return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted nonordinary memory read')
    f.read = read
    f.callbacks = dict(dma_snapshot=lambda:deepcopy(f.sources['dma']),
        sim_dma_snapshot=lambda:deepcopy(f.sources['sim_dma']),
        card_snapshot=lambda:deepcopy(f.sources['card']), registers=lambda n:f.regs[n],
        instruction_clock=lambda:f.cpu, device_clock=lambda:f.tick)
    f.status = NativeSIMDMAStatusReceipt(f.image, **f.callbacks, enabled=True)
    f.bus = lambda:dict(coherent_memory=True,pending_flash_restores=0,
        dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash))
    f.fence = OpaqueCompletedSIMDMAEMIFence(f.image, **f.callbacks,
        memory_read=lambda a,n:f.read(a,n), bus_snapshot=f.bus,
        status_snapshot=f.status.snapshot, enabled=True)
    return f


def seal(f):
    # Constructed accepted-read metadata; the actual trace independently fixes
    # these clocks. Core integration must observe the real prospective read.
    old = f.regs[:], f.cpu, f.tick
    f.regs[0],f.regs[15],f.cpu,f.tick=0x80030000,0x40000E9A,102033936,113559018
    result=f.status.observe_native_read(0x80030000,4,0,pc=0x40000E9A,sp=f.regs[13])
    f.regs[:],f.cpu,f.tick=old
    return result


def start(f):
    return f.fence.read_override(ADDRESS,2,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def test_intrinsic_disabled_and_boot_only_delegate_without_new_receipt_or_counter(f):
    f.status.enabled=False
    assert seal(f) is False and f.status.snapshot()['observed_native_global_reads']==0
    f.fence.enabled=False
    assert start(f) is None
    f.fence.enabled=True;f.sources['sim_dma']['accepted_starts']=0
    assert start(f) is None and f.fence.admitted_reads==0
    f.status.validate_state();f.fence.validate_state()


def test_status_observer_uses_only_metadata_and_preserves_all_source_owners(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    assert seal(f) is True
    state=f.status.snapshot()
    assert state['observed_native_global_reads']==1 and state['eligible_receipt']['ordinal']==1
    assert state['eligible_receipt']['source']['retained_start_word']==0x8000
    f.status.validate_state()
    state['eligible_receipt']['source']['command_serial']=0
    assert f.status.snapshot()['eligible_receipt']['source']['command_serial']==73
    assert (f.sources,bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('bad',['busy','other-pc','width','bool-value','clock-error','source-error','missing-source'])
def test_new_unqualified_read_invalidates_old_receipt_without_trapping_accepted_dma_read(f,bad):
    assert seal(f)
    f.regs[0],f.regs[15]=0x80030000,0x40000E9A
    f.cpu,f.tick=102033937,113559019
    args=dict(pc=0x40000E9A);width,value=4,0
    if bad=='busy':value=0x100
    elif bad=='other-pc':args['pc']=f.regs[15]=0x40000E9C
    elif bad=='width':width=2
    elif bad=='bool-value':value=False
    elif bad=='clock-error':f.status._clock=lambda:(_ for _ in ()).throw(ValueError('unavailable clock'))
    elif bad=='source-error':f.status._sim=lambda:(_ for _ in ()).throw(Trap('strict source unavailable'))
    elif bad=='missing-source':f.status._sim=lambda:None
    before=deepcopy(f.sources)
    assert f.status.observe_native_read(0x80030000,width,value,**args) is False
    state=f.status.snapshot()
    assert state['eligible_receipt'] is None and state['observed_native_global_reads']==2
    assert state['unavailable_reason'] and f.sources==before


def test_unrelated_read_does_not_consume_or_replace_status_observation(f):
    assert seal(f);before=f.status.snapshot()
    assert f.status.observe_native_read(0x80030518,4,0x8000,pc=0x080DC5E2) is False
    assert f.status.snapshot()==before


def test_no_paused_state_bootstrap_or_clock_reconstruction(f):
    with pytest.raises(Trap,match='receipt'):start(f)
    assert f.fence.admitted_reads==0
    assert seal(f)
    f.cpu-=1;f.tick-=1
    with pytest.raises(Trap,match='exact uninterrupted'):start(f)
    assert f.fence.admitted_reads==0


@pytest.mark.parametrize('bad',['flash-pending','flash-mode','flash-program','flash-erase','bus-alias',
    'source-change','wrong-width','wrong-frame','code','saved-return'])
def test_exact_existing_ordinary_bus_native_context_and_read_width_guards_remain(f,bad):
    assert seal(f)
    if bad=='flash-pending':f.fence._bus=lambda:dict(f.bus(),pending_flash_restores=1)
    elif bad=='flash-mode':f.flash['state']='PROGRAM'
    elif bad=='flash-program':f.flash['programmed_halfwords']-=1
    elif bad=='flash-erase':f.flash['erased_sectors']-=1
    elif bad=='bus-alias':f.fence._bus=lambda:dict(f.bus(),dma={})
    elif bad=='source-change':f.sources['card']['next_deadline']+=1
    elif bad=='wrong-frame':f.regs[14]+=2
    elif bad=='code':f.sram[0xE74]^=1
    elif bad=='saved-return':f.sram[f.regs[13]-0x40000000+0x24]^=1
    with pytest.raises(Trap):
        if bad=='wrong-width':f.fence.read_override(ADDRESS,4,pc=READ_PC,sp=f.regs[13])
        else:start(f)
    assert f.fence.admitted_reads==0


def native_discard(f):
    assert seal(f)
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in ((0,0x100000,f.low),(0x08000000,0x400000,f.image),
            (0x40000000,0xA000,f.sram),(ADDRESS,0x1000,b'')):
        u.mem_map(base,size)
        if data:u.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(u.mem_read(a,n))
    for reg,value in zip(REGS,f.regs):u.reg_write(reg,value)
    u.reg_write(arm.UC_ARM_REG_CPSR,0xF3)
    f.cpu,f.tick=102033962,113559044
    def sync():f.regs[:]=[u.reg_read(r) for r in REGS]
    def code(uc,pc,size,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:
            f.fence.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],
                cpsr=u.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:uc.emu_stop()
    def read(uc,access,a,n,value,user):
        sync();assert f.fence.read_override(a,n,pc=f.regs[15],sp=f.regs[13])==0
        uc.mem_write(a,b'\0'*n)
    writes=[]
    def write(uc,access,a,n,value,user):
        sync();writes.append((a,n,value,f.regs[15]))
        f.fence.observe_guest_write(a,n,value,pc=f.regs[15])
    u.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    u.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    u.hook_add(UC_HOOK_MEM_WRITE,write,begin=0x40000000,end=0x40009FFF)
    u.emu_start(READ_PC|1,CLOBBER_PC+2,count=8)
    return u,writes


def test_constructed_status_receipt_then_original_native_discard_tail_preserves_unknown_bus_scope(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    u,writes=native_discard(f)
    assert writes==[(0x40006130,4,1,0x40000ED2)]
    assert u.reg_read(arm.UC_ARM_REG_R0)==0 and u.reg_read(arm.UC_ARM_REG_CPSR)==0x400000F3
    assert f.fence.completed_discards==f.fence.admitted_reads==f.fence.native_known_stores==1
    assert f.fence._last_dma_reads==1 and f.fence.sequence_pending is False
    assert f.sources==before[0] and bytes(u.mem_read(0,0x100000))==before[1]
    changed=bytearray(before[2]);changed[0x6130:0x6134]=b'\1\0\0\0'
    assert bytes(u.mem_read(0x40000000,0xA000))==bytes(changed)
    f.status.validate_state();f.fence.validate_state()
    view=f.fence.snapshot();view['last_bus_proof']['native_status_receipt']['source']['command_serial']=0
    assert f.fence.snapshot()['last_bus_proof']['native_status_receipt']['source']['command_serial']==73
    f.cpu,f.tick=102033963,113559045;f.regs[15]=READ_PC;f.regs[0]=ADDRESS
    with pytest.raises(Trap,match='fresh status receipt'):start(f)


def test_source_change_during_native_tail_does_not_complete_or_consume_the_receipt(f):
    assert seal(f) and start(f)==0
    f.regs[0]=0;f.regs[15]=0x40000ED2
    f.fence.observe_instruction(0x40000ED2,r0=0,r1=f.regs[1],r2=f.regs[2],
        cpsr=0xF3,sp=f.regs[13])
    f.fence.observe_guest_write(0x40006130,4,1,pc=0x40000ED2)
    f.sram[0x6130:0x6134]=b'\1\0\0\0'  # Negative fixture's modeled native known store.
    f.regs[15]=0x40000ED4
    f.fence.observe_instruction(0x40000ED4,r0=0,r1=f.regs[1],r2=f.regs[2],
        cpsr=0xF3,sp=f.regs[13])
    f.sources['card']['next_deadline']+=1
    f.regs[15]=CLOBBER_PC;f.cpu+=3;f.tick+=3
    with pytest.raises(Trap,match='source changed'):
        f.fence.observe_instruction(CLOBBER_PC,r0=0,r1=f.regs[1],r2=f.regs[2],
            cpsr=0x400000F3,sp=f.regs[13])
    assert f.fence.sequence_pending and f.fence.completed_discards==0
    assert f.fence._last_dma_reads==0 and f.status._observed==1


@pytest.mark.parametrize('bad',['partial','lost-receipt','receipt-ordinal','receipt-source',
    'fence-count','fence-source','fence-ordinal','fence-store','fence-entry'])
def test_partial_or_corrupt_standalone_saved_metadata_rejected(f,bad):
    native_discard(f)
    if bad=='partial':f.fence._next_step=0
    elif bad=='lost-receipt':f.status._receipt=None
    elif bad=='receipt-ordinal':f.status._receipt['ordinal']=True
    elif bad=='receipt-source':f.status._receipt['source'].pop('last_request_sha256')
    elif bad=='fence-count':f.fence.completed_discards+=1
    elif bad=='fence-source':f.fence._bus_proof['completed_sim_dma_source']['command_serial']+=1
    elif bad=='fence-ordinal':f.fence._last_dma_reads=True
    elif bad=='fence-store':f.fence._store_seen=False
    elif bad=='fence-entry':f.fence._entry=None
    with pytest.raises(ValueError):f.status.validate_state();f.fence.validate_state()
