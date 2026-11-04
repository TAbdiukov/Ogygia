"""Actual second-loop incoming registers and raw native overwrite proof.

The isolated CPU grid is arithmetic evidence, not a newly accepted card/DMA
reply. Production prospective observer acceptance is a separate test gate.
"""
from hashlib import sha256
import json
import os
from pathlib import Path

from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def evidence():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE');supplied=os.environ.get('OT208_RETIRED_SIM_STATUS2_RUN')
    if not firmware or not supplied:pytest.skip('external image and genuine second-status pre-read capture required')
    root=Path(supplied)
    assert sha256((root/'pre-status.ppst').read_bytes()).hexdigest()=='34dd1be92aca501143773e9ab9ec1c6057309db415d723425b2ea677b0976188'
    assert sha256((root/'pre-fence.ppst').read_bytes()).hexdigest()=='55a2a245882158b53c4501e04a1d0fa766efd36a48878f29a2634caf434be5f0'
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    before=json.loads((root/'pre-status-diagnostic.json').read_text())
    after=json.loads((root/'pre-fence-diagnostic.json').read_text())
    return load_unlocked(firmware)[0].data,(root/'sram.bin').read_bytes(),before,after


def test_actual_second_native_status_context_retains_fresh_unavailable_history(evidence):
    _,_,before,after=evidence
    b,a=before['registers']['registers'],after['registers']['registers']
    assert(b[1],b[2],b[15])==(0x80000100,0x44C94325,0x40000E9A)
    assert(a[1],a[2],a[15])==(0x303,0x80000300,0x40000ED0)
    assert b[3:15]==a[3:15]
    assert after['instruction_admissions']-before['instruction_admissions']==27
    assert before['retired_sim_dma_status_receipt']['observed_native_global_reads']==1
    assert after['retired_sim_dma_status_receipt']['observed_native_global_reads']==2
    assert after['retired_sim_dma_status_receipt']['eligible_receipt'] is None
    assert before['virtual_sim_card']==after['virtual_sim_card']
    assert before['sim_dma']==after['sim_dma'] and before['dma_idle']==after['dma_idle']


def test_original_copied_prefix_does_not_read_incoming_r1_or_r2_before_overwriting(evidence):
    image,sram,_,_=evidence
    code=sram[0xE9A:0xEA4]
    assert code==image[0x27D42A:0x27D434]
    decoder=Cs(CS_ARCH_ARM,CS_MODE_THUMB);decoder.detail=True
    ops=list(decoder.disasm(code,0x40000E9A))
    assert [(o.mnemonic,o.op_str)for o in ops]==[
        ('ldr','r0, [r0]'),('ldr','r1, [pc, #0x94]'),('ands','r0, r1'),
        ('bne','#0x40000f14'),('ldr','r2, [pc, #0x94]')]
    # Capstone and Unicorn use different enum domains. Compare register names.
    unwritten={'r1','r2'}
    for op in ops:
        reads,writes=op.regs_access()
        assert not unwritten.intersection(op.reg_name(r)for r in reads)
        unwritten.difference_update(op.reg_name(r)for r in writes)
    assert not unwritten


def test_original_native_five_instructions_converge_for81_incoming_register_pairs(evidence):
    image,sram,before,_=evidence
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    uc.mem_map(0x08000000,0x400000);uc.mem_write(0x08000000,image)
    uc.mem_map(0x40000000,0xA000);uc.mem_write(0x40000000,sram)
    uc.mem_map(0x80030000,0x1000)
    # Labelled isolated model value: the already established inactive-SIMDMA
    # read route accepts W32 zero. This grid tests only CPU liveness of R1/R2.
    uc.mem_write(0x80030000,bytes(4))
    writes=[]
    uc.hook_add(UC_HOOK_MEM_WRITE,lambda u,k,a,n,v,d:writes.append((a,n,v)))
    values=(0,1,0x44,0x80000100,0x80000300,0x44C94325,0x7FFFFFFF,0x80000000,0xFFFFFFFF)
    reference=None
    for r1 in values:
        for r2 in values:
            regs=before['registers']['registers'][:];regs[1],regs[2]=r1,r2
            uc.reg_write(arm.UC_ARM_REG_CPSR,0xF3)
            for reg,value in zip(REGS,regs):uc.reg_write(reg,value)
            uc.emu_start(0x40000E9B,0x40000EA4,count=5)
            result=tuple(uc.reg_read(r)for r in REGS)+(uc.reg_read(arm.UC_ARM_REG_CPSR),)
            assert result[0:3]==(0,0x55555,0x80000300) and result[15]==0x40000EA4
            assert result[3:15]==tuple(regs[3:15]) and not writes
            if reference is None:reference=result
            assert result==reference
    assert bytes(uc.mem_read(0x40000000,0xA000))==sram


def test_real_second_native_read_and_discard_preserve_prevalues_and_complete_state(evidence,tmp_path):
    from copy import deepcopy
    from unicorn import UC_HOOK_CODE
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state,save_state
    from tests.ot208_state_comparison import compare
    root=Path(os.environ['OT208_RETIRED_SIM_STATUS2_RUN'])
    profile=OT208Profile(**evidence[2]['settings']);firmware=os.environ['OT208_UNLOCKED_FIRMWARE']
    m=load_state(OT208Machine(firmware,profile),root/'pre-status.ppst')
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206886156,335128558,0x40000E9A)
    def retained():
        return deepcopy(dict(dma=m.board.dma.snapshot(),engine=m.sim_dma.snapshot(),card=m.virtual_sim_card.snapshot(),
            boot=m.opaque_idle_emi_fence.snapshot(),irq50=m.opaque_retired_sim_dma_irq_fence.snapshot(),
            receive=m.virtual_receive_job_underflow.snapshot(),requests=m.dsp_runtime_request.snapshot(),
            ack=m.virtual_initial_playback_ack.snapshot(),stop=m.virtual_wt_stop_service.snapshot(),
            keys=m.native_key_event_count))
    old=retained()
    assert m.run(1,quantum=1)=='budget_exhausted'
    row=m.retired_sim_dma_status_receipt._receipt
    assert row['ordinal']==2 and row['instruction_clock']==206886157 and row['device_tick']==335128559
    assert row['entry_registers'][1:3]==[0x80000100,0x44C94325]
    assert retained()==old
    accepted=tmp_path/'accepted-native-status2.ppst';save_state(m,accepted)
    r=load_state(OT208Machine(firmware,profile),accepted)
    comparison=compare(m,r);assert comparison['equal'],comparison['differences']
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(uc,pc,width,user):
        if m.pending is None and m.opaque_retired_sim_dma_fence.completed_discards==2:
            m.pending=('stop','native_status2_clobber');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x40000ED6,end=0x40000ED6)
    try:assert m.run(1,quantum=100)=='native_status2_clobber'
    finally:m.uc.hook_del(hook)
    assert(m.instruction_clock(),m.device_clock())==(206886186,335128588)
    assert m.opaque_retired_sim_dma_fence._entry[2]==0x80000300
    assert m.opaque_retired_sim_dma_fence._bus_proof['native_status_receipt']['entry_registers'][2]==0x44C94325
    assert m.cpu.reg(0)==0 and m.cpu.cpsr==0x400000F3 and retained()==old
    assert m.diagnostic_memory_read(0,0x100000)==low
    changed=bytearray(sram);changed[0x6130:0x6134]=b'\1\0\0\0'
    assert m.diagnostic_memory_read(0x40000000,0xA000)==bytes(changed)
    complete=tmp_path/'complete-native-status2.ppst';save_state(m,complete)
    r=load_state(OT208Machine(firmware,profile),complete)
    comparison=compare(m,r);assert comparison['equal'],comparison['differences']


def test_old_pre_fence2_archive_never_reconstructs_its_missing_eligibility(evidence):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.errors import Trap
    from phoneemu.savestates import load_state
    root=Path(os.environ['OT208_RETIRED_SIM_STATUS2_RUN'])
    m=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],OT208Profile(**evidence[2]['settings'])),
        root/'pre-fence.ppst')
    assert m.retired_sim_dma_status_receipt._observed==2 and m.retired_sim_dma_status_receipt._receipt is None
    assert m.opaque_retired_sim_dma_fence.completed_discards==1
    with pytest.raises(Trap,match='receipt'):m.board.read_value(0x24000000,2)
    assert m.retired_sim_dma_status_receipt._observed==2 and m.retired_sim_dma_status_receipt._receipt is None
    assert m.opaque_retired_sim_dma_fence.completed_discards==1
