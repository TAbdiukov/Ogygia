"""Actual Feeling_Off known0 OR1, and an exhaustive native opaque-lane proof."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_AUDIO_STATE')
    if not firmware or not filename:
        pytest.skip('external firmware and actual shutdown AM25 pre-operation archive required')
    path = Path(filename)
    profile = OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    assert m.cpu.reg(15) == 0x0818459C and m.instruction_clock() == 210597966
    return firmware,path,profile,m


def test_real_native_known0_echo_publishes_only_known_bit0_after_both_observers_and_clobber(actual,tmp_path):
    firmware,path,profile,_=actual
    m=load_state(OT208Machine(firmware,profile),path)
    p=m.shutdown_audio_programming
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    clear=deepcopy(m.opaque_afe_shutdown_clear.snapshot());analog=deepcopy(m.analog_audio_power_request.snapshot())
    start=deepcopy(m.afe_pending_audio_start.snapshot())
    inputs=[deepcopy(row.stop.snapshot()['virtual_inputs'])for row in m.audio_runtime_epochs.epochs]
    assert m.board.afe.backing[0x80400020]==0 and p._operation._issued is False
    assert m.run(13,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==0x08184B38
    state=p.snapshot()['operation']
    assert state['completed'] is True and state['source_known_bit0']==0
    assert state['operation_board_store_validated'] and state['operation_global_store_observed']
    assert state['configuration_read_verified'] and state['configuration_board_store_validated']
    assert state['configuration_global_store_observed']
    assert state['operation_partial_word']==dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
    assert m.board.afe.backing[0x80400020]==1 and m.board.afe.backing[0x80500208]==0
    assert m.opaque_afe_shutdown_clear.snapshot()==clear and m.analog_audio_power_request.snapshot()==analog
    start['shared_operation_bus_word']=1
    assert m.afe_pending_audio_start.snapshot()==start
    assert [row.stop.snapshot()['virtual_inputs']for row in m.audio_runtime_epochs.epochs]==inputs
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs']==1
    assert m.audio_runtime_epochs.active.tone.snapshot()['issued_test_inputs']==0
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert p.snapshot()['phase']=='prefix' and p.snapshot()['prefix_stores']==[]
    p.validate_state();m.opaque_afe_shutdown_clear.validate_state()
    authority=p.operation_authority()
    assert authority['value']==1 and authority['known_mask']==1 and authority['unknown_mask']==0xFFFE
    saved=tmp_path/'native-known0-or1.ppst';save_state(m,saved)
    restored=load_state(OT208Machine(firmware,profile),saved)
    result=compare(m,restored)
    assert result['equal'],result['differences']
    assert restored.opaque_afe_shutdown_clear._successor_snapshot.__self__ is restored.shutdown_audio_programming
    with pytest.raises(Trap):m.board.read(0x80400020,2)


@pytest.mark.parametrize('bad',['callback','mask','read-source','enqueue','store','gate'])
def test_old_partial_clear_cannot_accept_a_generic_later_one(actual,bad):
    m=load_state(OT208Machine(actual[0],actual[2]),actual[1])
    assert m.run(13,quantum=1)=='budget_exhausted'
    p=m.shutdown_audio_programming
    if bad=='callback':m.opaque_afe_shutdown_clear._successor_snapshot=None
    elif bad=='store':p._operation._global_op=False
    elif bad=='gate':p._operation._completed=False
    else:
        receipt=p.operation_authority()
        if bad=='mask':receipt['known_mask']=0xFFFF
        elif bad=='read-source':receipt['source_clear_sha256']='0'*64
        else:receipt['enqueue_sha256']='invalid'
        m.opaque_afe_shutdown_clear._successor_snapshot=lambda:receipt
    with pytest.raises((Trap,ValueError)):m.opaque_afe_shutdown_clear.validate_state()


def test_all32768_even_halfwords_follow_original_or1_echo_then_known_clobber(actual):
    """Isolated original instructions, not physical status or live inputs."""
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
    from unicorn import arm_const as arm
    m=actual[3]
    registers=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(
        arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)
    entry=[m.cpu.reg(n)for n in range(16)]
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    for base,data in ((0,low),(0x08000000,m.firmware.data),(0x40000000,sram)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,data)
    supplied=0;writes=[]
    def read(cpu,offset,width,user):
        assert width==2 and offset in (0x20,0x24)
        return supplied if offset==0x20 else 0x900
    def write(cpu,offset,width,value,user):
        assert width==2 and offset in (0x20,0x24)
        writes.append((offset,value))
    cpu.mmio_map(0x80400000,0x10000,read,None,write,None)
    cpu.hook_add(UC_HOOK_CODE,lambda cpu,pc,size,user:cpu.emu_stop() if pc==0x08184B36 else None)
    expected=None
    for upper in range(32768):
        supplied=upper<<1;writes.clear()
        cpu.reg_write(arm.UC_ARM_REG_CPSR,m.cpu.cpsr)
        for register,value in zip(registers,entry):cpu.reg_write(register,value)
        cpu.emu_start(0x0818459D,0,count=32)
        assert writes==[(0x20,supplied|1),(0x24,0x900)]
        context=tuple(cpu.reg_read(register)for register in registers)+(cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if expected is None:expected=context
        assert context==expected
    assert expected[15]==0x08184B36 and expected[0]==expected[2]==0x900
    assert bytes(cpu.mem_read(0,len(low)))==low and bytes(cpu.mem_read(0x40000000,len(sram)))==sram


def test_actual_nine_store_prefix_and_passive_notification_preserve_current_native_registers(tmp_path):
    firmware,filename=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_VBI_STATE')
    if not firmware or not filename:pytest.skip('genuine Feeling_Off pre838 archive required')
    path=Path(filename);profile=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(firmware,profile),path)
    assert (m.instruction_clock(),m.cpu.reg(15))==(210598025,0x08184B86)
    p=m.shutdown_audio_programming
    assert p.snapshot()['phase']=='prefix' and len(p.snapshot()['prefix_stores'])==9
    entry=p._operation._entry
    assert (m.cpu.reg(8),m.cpu.reg(9),m.cpu.reg(11))==(entry[8],entry[9],entry[11])
    assert (entry[8],entry[9],entry[11])==(0,0x69D38,0x21F24)
    old=deepcopy((m.analog_audio_power_request.snapshot(),m.opaque_afe_shutdown_clear.snapshot(),
        m.virtual_commanded_off.snapshot(),[row.stop.snapshot()['virtual_inputs']for row in m.audio_runtime_epochs.epochs]))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted'
    state=p.snapshot();proof=state['captured_notification']['proof']
    assert state['phase']=='complete' and proof['cycle_serial']==13
    assert proof['native_prefix_final_write_count']==77321 and len(proof['native_parameter_prefix'])==9
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs']==1
    assert m.audio_runtime_epochs.active.tone.snapshot()['issued_test_inputs']==0
    assert m.board.sherif.known_words[0x5800041C]==3
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert (m.analog_audio_power_request.snapshot(),m.opaque_afe_shutdown_clear.snapshot(),
        m.virtual_commanded_off.snapshot(),[row.stop.snapshot()['virtual_inputs']for row in m.audio_runtime_epochs.epochs])==old
    saved=tmp_path/'native-feeling-off838.ppst';save_state(m,saved)
    restored=load_state(OT208Machine(firmware,profile),saved)
    result=compare(m,restored)
    assert result['equal'],result['differences']
