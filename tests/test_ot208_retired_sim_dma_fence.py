"""Fully cleaned SIM139 metadata and unchanged native discard regression.

Accepted status callbacks below are isolated, explicitly constructed events
using the two genuine pre-read captures. Installed prospective replay is a
separate Machine integration gate; no paused archive is repaired here.
"""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.opaque_idle_emi_fence import ADDRESS, READ_PC, CLOBBER_PC
from ot208.retired_sim_dma_fence import NativeRetiredSIMDMAStatusReceipt, OpaqueRetiredSIMDMAEMIFence
from ot208.retired_sim_dma_quiescence import retired_engine_source, valid_source, digest
from ot208.variant import load_unlocked
from phoneemu.errors import Trap

REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    root = os.environ.get('OT208_RETIRED_SIM_DMA_RUN')
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not root or not firmware:
        pytest.skip('external genuine SIM139 pre-read captures and unlocked image required')
    root = Path(root)
    for name, expected in (
        ('pre-status.ppst','2bb52c1ce39c814c84182e4e94c7857c8507062d40447c6835ccbf574a773131'),
        ('pre-fence.ppst','d684d8a9cb14729ae0d92460050bb3446120a4f76ae337cc6ae6decd7c4ec442')):
        assert sha256((root/name).read_bytes()).hexdigest() == expected
    before = json.loads((root/'pre-status-diagnostic.json').read_text())
    fence = json.loads((root/'pre-fence-diagnostic.json').read_text())
    proof = json.loads((root/'proof.json').read_text())
    assert proof['source_changes'] == [] and proof['error'] is None
    return root, before, fence, load_unlocked(firmware)[0].data


@pytest.fixture
def f(evidence):
    root, before, after, image = evidence
    f = SimpleNamespace(image=image, before=before, after=after,
        sources=deepcopy(dict(dma=before['dma_idle'],sim=before['sim_dma'],card=before['virtual_sim_card'])),
        regs=after['registers']['registers'][:],cpu=206885714,tick=334992146,
        low=bytearray((root/'low-ram.bin').read_bytes()),sram=bytearray((root/'sram.bin').read_bytes()),
        flash=deepcopy(before['flash']))
    def read(a,n):
        for base,data in ((0,f.low),(0x08000000,f.image),(0x40000000,f.sram)):
            if base <= a < a+n <= base+len(data): return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted nonordinary memory read')
    f.read=read
    f.callbacks=dict(memory_read=lambda a,n:f.read(a,n),registers=lambda i:f.regs[i],
        dma_snapshot=lambda:deepcopy(f.sources['dma']),sim_dma_snapshot=lambda:deepcopy(f.sources['sim']),
        card_snapshot=lambda:deepcopy(f.sources['card']),instruction_clock=lambda:f.cpu,device_clock=lambda:f.tick)
    f.status=NativeRetiredSIMDMAStatusReceipt(image,**f.callbacks,enabled=True)
    f.bus=lambda:dict(coherent_memory=True,pending_flash_restores=0,dma=deepcopy(f.sources['dma']),flash=deepcopy(f.flash))
    f.fence=OpaqueRetiredSIMDMAEMIFence(image,**f.callbacks,bus_snapshot=f.bus,
        status_snapshot=f.status.snapshot,enabled=True)
    return f


def seal(f,*,incoming=None):
    # Synthetic accepted-read callback, exact real read-time metadata. Production
    # must observe this after the established SIMDMA owner accepts native E9A.
    old=f.regs[:],f.cpu,f.tick
    f.regs[:]=f.before['registers']['registers']
    if incoming is not None:f.regs[1],f.regs[2]=incoming
    f.cpu,f.tick=206885687,334992119
    result=f.status.observe_native_read(0x80030000,4,0,pc=0x40000E9A,sp=f.regs[13])
    f.regs[:],f.cpu,f.tick=old
    return result


def start(f,width=2):
    return f.fence.read_override(ADDRESS,width,pc=READ_PC,sp=f.regs[13],r2=f.regs[2])


def source(f):
    return retired_engine_source(dma=f.sources['dma'],sim_dma=f.sources['sim'],
        card=f.sources['card'],device_tick=f.tick)


def test_genuine139_cleanup_source_is_fresh_detached_and_keeps_reset_uncertainty(f):
    before=deepcopy(f.sources)
    row=source(f)
    assert valid_source(row) and row['retained_start_word']==0
    assert row['native_cleaned_transfers']==row['completed_payload_transfers']==139
    assert f.sources==before
    assert f.sources['dma']['known_quiet'] is False and f.sources['dma']['global_status'] is None
    assert f.sources['dma']['global_status_reads']==188
    assert all(r['stop_pc']==0x08187C48 and r['ack_pc']==0x08187C4E for r in f.sources['sim']['completed_transfers'])
    row['command_serial']=0
    assert source(f)['command_serial']==139


def test_repeated_status_proof_rechecks_live_history_and_clock(f):
    expected = source(f)
    assert f.status._engine_source(f.tick) == expected
    reused = f.status._engine_source(f.tick + 1)
    assert reused == expected
    reused['command_serial'] = 0
    transfers = f.sources['sim']['completed_transfers']
    with pytest.raises(Trap, match='START/completion/STOP/ACK'):
        f.status._engine_source(transfers[-1]['completion_tick'] - 1)
    stop_pc = transfers[50].pop('stop_pc')
    with pytest.raises(Trap, match='START/completion/STOP/ACK'):
        f.status._engine_source(f.tick + 2)
    transfers[50]['stop_pc'] = stop_pc
    assert f.status._engine_source(f.tick + 3) == expected


@pytest.mark.parametrize('bad',['active','deadline','count','bool-count','lost-row','lost-write',
    'start8000','stop','ack','payload-case','payload-bool','tick','descriptor','setup-hash','request-hash',
    'token-header','token-frame','card-pending','backend-pending','backend-rx','irq','wire','quiet','reset-count',
    'recent-gap','recent-bool','recent-lost','global-read-reset','quiet-extra'])
def test_full_cleaned_source_never_uses_count_only_or_promotes_old_idle_owner(f,bad):
    d,s,c=f.sources['dma'],f.sources['sim'],f.sources['card']
    if bad=='active':s['active_transfer']={}
    elif bad=='deadline':s['next_deadline']=f.tick+1
    elif bad=='count':s['accepted_starts']=138
    elif bad=='bool-count':s['accepted_starts']=True
    elif bad=='lost-row':s['completed_transfers'].pop()
    elif bad=='lost-write':s['captured_writes'].pop()
    elif bad=='start8000':s['registers']['0x80030518']=0x8000
    elif bad=='stop':s['completed_transfers'][50].pop('stop_pc')
    elif bad=='ack':s['completed_transfers'][-1]['ack_pc']=False
    elif bad=='payload-case':s['completed_transfers'][-1]['payload']=s['completed_transfers'][-1]['payload'].upper()
    elif bad=='payload-bool':s['completed_transfers'][-1]['payload']=True
    elif bad=='tick':s['completed_transfers'][-1]['completion_tick']=f.tick+1
    elif bad=='descriptor':s['captured_writes'][17]['value']+=1
    elif bad=='setup-hash':s['completed_transfers'][90]['next_command_setup']['previous_transfer_sha256']='0'*64
    elif bad=='request-hash':s['completed_transfers'][-1]['card_request_sha256']='0'*64
    elif bad=='token-header':c['dma_request']['later_requests'][-1]['header']='a0b20504af'
    elif bad=='token-frame':c['dma_request']['later_requests'][-1]['frame_sp']+=4
    elif bad=='card-pending':c['pending_kind']='t0'
    elif bad=='backend-pending':c['card']['pending_data']=1
    elif bad=='backend-rx':c['card']['rx']=[0]
    elif bad=='irq':c['irq_asserted']=True
    elif bad=='wire':c['wire_remaining']=1
    elif bad=='quiet':d['known_quiet']=True;d['global_status']=0
    elif bad=='reset-count':d['accepted_dma_starts']=0
    elif bad=='recent-gap':d['recent'][-2]['command_serial']-=1
    elif bad=='recent-bool':d['recent'][-1]['native_configuration_writes']=True
    elif bad=='recent-lost':d['recent'].pop(0)
    elif bad=='global-read-reset':d['global_status_reads']=0
    elif bad=='quiet-extra':d['quiet_stop_writes']=d['quiet_ack_writes']=5
    before=deepcopy(f.sources)
    with pytest.raises(Trap): source(f)
    assert f.sources==before


def test_default_disabled_and_other_categories_delegate_without_credit(f):
    f.status.enabled=False;f.fence.enabled=False
    assert not seal(f) and start(f) is None
    assert f.status.snapshot()['observed_native_global_reads']==0
    f.fence.enabled=True;f.sources['sim']['accepted_starts']=73
    assert start(f) is None
    f.sources['sim']['accepted_starts']=139;f.sources['card']['pending_kind']='t0'
    assert start(f) is None
    assert f.fence.admitted_reads==0
    f.status.validate_state();f.fence.validate_state()


@pytest.mark.parametrize('bad',['busy','pc','width','bool','clock','source','frame','code'])
def test_unqualified_accepted_read_invalidates_only_passive_proof(f,bad):
    assert seal(f)
    f.regs[:]=f.before['registers']['registers'];f.cpu,f.tick=206885688,334992120
    width,value,pc=4,0,0x40000E9A
    if bad=='busy':value=0x100
    elif bad=='pc':pc=f.regs[15]=0x40000E9C
    elif bad=='width':width=2
    elif bad=='bool':value=False
    elif bad=='clock':f.status._clock=lambda:(_ for _ in ()).throw(ValueError('unavailable'))
    elif bad=='source':f.status._sim=lambda:None
    elif bad=='frame':f.sram[f.regs[13]-0x40000000+0x24]^=1
    elif bad=='code':f.sram[0xE74]^=1
    before=deepcopy(f.sources)
    assert not f.status.observe_native_read(0x80030000,width,value,pc=pc,sp=f.regs[13])
    row=f.status.snapshot()
    assert row['eligible_receipt'] is None and row['observed_native_global_reads']==2 and row['unavailable_reason']
    assert f.sources==before


def test_unrelated_read_is_noop_and_missing_receipt_never_bootstraps_pre_fence(f):
    before=f.status.snapshot()
    assert not f.status.observe_native_read(0x80030518,4,0,pc=0x08187C48)
    assert f.status.snapshot()==before
    with pytest.raises(Trap,match='receipt'):start(f)
    assert f.fence.admitted_reads==0


@pytest.mark.parametrize('bad',['clock26','clock28','tick26','width','sp','caller','saved-return',
    'source','bus','flash-pending','flash-mode','flash-program'])
def test_admission_preserves_exact27_join_and_original_native_bus_guards(f,bad):
    assert seal(f)
    if bad=='clock26':f.cpu-=1
    elif bad=='clock28':f.cpu+=1
    elif bad=='tick26':f.tick-=1
    elif bad=='sp':f.regs[13]-=4
    elif bad=='caller':f.regs[14]+=2
    elif bad=='saved-return':f.sram[f.regs[13]-0x40000000+0x24]^=1
    elif bad=='source':f.sources['card']['card']['read_files']['0x6f3c']+=1
    elif bad=='bus':f.fence._bus=lambda:dict(f.bus(),dma={})
    elif bad=='flash-pending':f.fence._bus=lambda:dict(f.bus(),pending_flash_restores=1)
    elif bad=='flash-mode':f.flash['state']='PROGRAM'
    elif bad=='flash-program':f.flash['programmed_halfwords']-=1
    with pytest.raises(Trap):start(f,4 if bad=='width' else 2)
    assert f.fence.admitted_reads==0


def native_discard(f,*,incoming=None):
    assert seal(f,incoming=incoming)
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,size,data in ((0,0x100000,f.low),(0x08000000,0x400000,f.image),
            (0x40000000,0xA000,f.sram),(ADDRESS,0x1000,b'')):
        u.mem_map(base,size)
        if data:u.mem_write(base,bytes(data))
    f.read=lambda a,n:bytes(u.mem_read(a,n))
    for reg,value in zip(REGS,f.regs):u.reg_write(reg,value)
    u.reg_write(arm.UC_ARM_REG_CPSR,0xF3)
    f.cpu,f.tick=206885713,334992145
    def sync():f.regs[:]=[u.reg_read(r)for r in REGS]
    def code(uc,pc,size,user):
        f.cpu+=1;f.tick+=1;sync()
        if pc!=READ_PC:f.fence.observe_instruction(pc,r0=f.regs[0],r1=f.regs[1],r2=f.regs[2],
            cpsr=u.reg_read(arm.UC_ARM_REG_CPSR),sp=f.regs[13])
        if pc==CLOBBER_PC:uc.emu_stop()
    def read(uc,access,a,n,value,user):
        sync();assert f.fence.read_override(a,n,pc=f.regs[15],sp=f.regs[13])==0
        uc.mem_write(a,bytes(n))
    writes=[]
    def write(uc,access,a,n,value,user):
        sync();writes.append((a,n,value,f.regs[15]));f.fence.observe_guest_write(a,n,value,pc=f.regs[15])
    u.hook_add(UC_HOOK_CODE,code,begin=READ_PC,end=CLOBBER_PC)
    u.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    u.hook_add(UC_HOOK_MEM_WRITE,write,begin=0x40000000,end=0x40009FFF)
    u.emu_start(READ_PC|1,CLOBBER_PC+2,count=8)
    return u,writes


def test_isolated_actual_native_three_instructions_preserve139_histories_and_unknown_bus_scope(f):
    before=deepcopy(f.sources),bytes(f.low),bytes(f.sram)
    u,writes=native_discard(f)
    assert writes==[(0x40006130,4,1,0x40000ED2)]
    assert u.reg_read(arm.UC_ARM_REG_R0)==0 and u.reg_read(arm.UC_ARM_REG_CPSR)==0x400000F3
    assert f.fence.completed_discards==f.fence.admitted_reads==f.fence.native_known_stores==1
    assert f.fence._last_dma_reads==1 and not f.fence.sequence_pending
    assert f.sources==before[0] and bytes(u.mem_read(0,0x100000))==before[1]
    changed=bytearray(before[2]);changed[0x6130:0x6134]=b'\1\0\0\0'
    assert bytes(u.mem_read(0x40000000,0xA000))==bytes(changed)
    f.status.validate_state();f.fence.validate_state()
    detached=f.fence.snapshot();detached['last_bus_proof']['native_status_receipt']['source']['command_serial']=0
    assert f.fence.snapshot()['last_bus_proof']['native_status_receipt']['source']['command_serial']==139
    f.regs[:]=f.after['registers']['registers'];f.cpu,f.tick=206885714,334992146
    with pytest.raises(Trap,match='replayed'):start(f)


@pytest.mark.parametrize('bad',['partial','lost-receipt','receipt-ordinal','receipt-source','fence-count',
    'fence-source','fence-ordinal','fence-store','fence-entry','fence-entry-r0','fence-entry-r1','fence-entry-r2',
    'receipt-code','fence-code','fence-uncredited-count'])
def test_corrupted_or_partial_component_state_rejects(f,bad):
    native_discard(f)
    if bad=='partial':f.fence._next_step=0
    elif bad=='lost-receipt':f.status._receipt=None
    elif bad=='receipt-ordinal':f.status._receipt['ordinal']=True
    elif bad=='receipt-source':f.status._receipt['source'].pop('last_request_sha256')
    elif bad=='fence-count':f.fence.completed_discards+=1
    elif bad=='fence-source':f.fence._bus_proof['retired_sim_dma_source']['command_serial']+=1
    elif bad=='fence-ordinal':f.fence._last_dma_reads=True
    elif bad=='fence-store':f.fence._store_seen=False
    elif bad=='fence-entry':f.fence._entry=None
    elif bad=='receipt-code':f.status._receipt['native_code_sha256'][0]='0'*64
    elif bad=='fence-code':f.fence._bus_proof['native_status_receipt']['native_code_sha256'][0]='0'*64
    elif bad=='fence-uncredited-count':f.fence.admitted_reads=f.fence.completed_discards=f.fence.native_known_stores=2
    else:
        row=list(f.fence._entry);row[int(bad[-1])]=0;f.fence._entry=tuple(row)
    with pytest.raises(ValueError):f.status.validate_state();f.fence.validate_state()


@pytest.mark.parametrize('incoming',[(0,0),(0xFFFFFFFF,0xFFFFFFFF),(0x80000100,0x44C94325)])
def test_unused_incoming_scratch_values_are_retained_without_becoming_postprefix_constraints(f,incoming):
    # Explicit synthetic metadata: the independent raw-code test proves both
    # incoming registers overwritten, and the real second-loop replay is a
    # separate whole-Machine gate. No source value or age is reconstructed.
    before=deepcopy(f.sources)
    assert seal(f,incoming=incoming)
    row=f.status.snapshot()['eligible_receipt']
    assert tuple(row['entry_registers'][1:3])==incoming
    assert start(f)==0 and f.sources==before


@pytest.mark.parametrize('index,value',[(1,False),(2,True),(1,-1),(2,0x100000000)])
def test_unused_scratch_still_requires_actual_unsigned_register_values(f,index,value):
    incoming=[0x44,0x80000300];incoming[index-1]=value
    assert not seal(f,incoming=incoming)
    assert f.status._receipt is None and f.fence.admitted_reads==0
    f.status.validate_state()


def test_postprefix_r2_and_preserved_registers_remain_strict(f):
    assert seal(f,incoming=(0x80000100,0x44C94325))
    f.regs[2]=0x44C94325
    with pytest.raises(Trap):start(f)
    f.regs[2]=0x80000300;f.regs[3]+=1
    with pytest.raises(Trap):start(f)
    assert f.fence.admitted_reads==0


def test_isolated_original_discard_accepts_recorded_dead_scratch_and_keeps_known_post_r2(f):
    native_discard(f,incoming=(0x80000100,0x44C94325))
    assert f.fence._entry[2]==0x80000300
    assert f.fence._bus_proof['native_status_receipt']['entry_registers'][2]==0x44C94325
    f.status.validate_state();f.fence.validate_state()
