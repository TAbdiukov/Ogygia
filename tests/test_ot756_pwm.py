"""Stored uint16 PWM fields; controlled MMIO is not physical signal output."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_CP_REG

from ot756.pwm import BASE,SIGNAL,REGISTERS,READ_SITES,PwmConfig
from phoneemu.errors import Trap
from phoneemu.savestates import CP15,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def other_state(m):
    return (architecture(m),m.read(0x50000,0x200),deepcopy(m.board.configuration),
        deepcopy(m.board.interrupts.snapshot()),m.board.requested_clock_mask,
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.timers.counter,
        deepcopy(m.pending),m.device_transaction)


@pytest.fixture
def machine(controlled_library):
    return controlled_library


@pytest.mark.parametrize('address,pc',tuple((a,p) for a,pcs in READ_SITES.items() for p in pcs))
def test_original_halfword_consumers_read_only_virtual_reset_storage(machine,address,pc):
    machine.cpu.branch(pc|1);before=other_state(machine)
    assert machine.board.read(address,2)==0
    assert machine.board.read(address,2)==0
    assert other_state(machine)==before
    assert machine.board.pwm.read_count==2 and machine.board.pwm.write_count==0


@pytest.mark.parametrize('address',sorted(REGISTERS))
@pytest.mark.parametrize('value',(0x0400,0xFFFF))
def test_every_known_word_retains_full_uint16_without_clock_or_signal_effects(machine,address,value):
    machine.board.requested_clock_mask=0;before=other_state(machine)
    machine.board.write(address,2,value)
    assert machine.board.read(address,2)==value
    assert machine.board.pwm.write_count==machine.board.pwm.read_count==1
    assert other_state(machine)==before
    assert 'no physical waveform' in machine.board.pwm.summary()['coverage']
    machine.board.pwm.validate_state()


@pytest.mark.parametrize('changed',('pc','arm','mode','stack','return','caller-code','clock'))
def test_stored_registers_are_independent_of_callers_modes_stacks_and_clocks(machine,changed):
    if changed=='pc':machine.cpu.branch(0x50001)
    elif changed=='arm':machine.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='mode':machine.uc.reg_write(UC_ARM_REG_CPSR,0x32)
    elif changed=='stack':machine.cpu.set_reg(13,3)
    elif changed=='return':machine.cpu.set_reg(14,0xDEADBEEF)
    elif changed=='caller-code':machine.write(0x03B70774,b'\0'*4)
    else:machine.board.requested_clock_mask=0
    before=other_state(machine)
    machine.board.write(BASE+4,2,0xFFFF)
    assert machine.board.read(BASE+4,2)==0xFFFF and other_state(machine)==before


@pytest.mark.parametrize('changed',('width','bool-width','address','image','lease','pending','owner'))
def test_invalid_access_or_owner_rejects_before_storage_effects(machine,changed):
    address,width=BASE+8,2
    if changed=='width':width=4
    elif changed=='bool-width':width=True
    elif changed=='address':address+=1
    elif changed=='image':machine.firmware=SimpleNamespace(data=b'',file_data=b'',sha256='0'*64)
    elif changed=='lease':machine.device_transaction=(machine.board,BASE,BASE+2)
    elif changed=='pending':machine.pending=('stop','UNRELATED')
    else:machine.board.pwm.machine=SimpleNamespace(context=machine.context)
    before=other_state(machine);stored=deepcopy(machine.board.pwm.summary())
    with pytest.raises(Trap):machine.board.pwm.read(address,width)
    with pytest.raises(Trap):machine.board.pwm.write(address,width,1)
    assert other_state(machine)==before and machine.board.pwm.summary()==stored


@pytest.mark.parametrize('value',(-1,0x10000,True,None))
def test_non_uint16_writes_reject_without_changing_storage(machine,value):
    before=other_state(machine),deepcopy(machine.board.pwm.summary())
    with pytest.raises(Trap):machine.board.write(BASE,2,value)
    assert (other_state(machine),machine.board.pwm.summary())==before


def test_only_the_complete_owned_architectural_write_lease_is_accepted(machine):
    lease=(machine.board,SIGNAL,SIGNAL+2);machine.device_transaction=lease
    machine.board.pwm.write(SIGNAL,2,0xFFFF)
    assert machine.device_transaction is lease and machine.board.pwm.registers[SIGNAL]==0xFFFF
    with pytest.raises(Trap):machine.board.pwm.read(SIGNAL,2)
    machine.device_transaction=(machine.board,SIGNAL+1,SIGNAL+2)
    with pytest.raises(Trap):machine.board.pwm.write(SIGNAL,2,0)
    assert machine.board.pwm.registers[SIGNAL]==0xFFFF


def test_native_store_and_load_use_the_bus_without_a_caller_list(machine):
    # Controlled ordinary RAM STRH r0,[r1]; LDRH r2,[r1], not native boot.
    machine.memory.write_code(0x50000,bytes.fromhex('08800a88'))
    machine.cpu.set_reg(0,0xFFFF);machine.cpu.set_reg(1,BASE+4)
    machine.cpu.branch(0x50001);machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    assert machine.run(1,quantum=2)=='budget_exhausted'
    assert machine.cpu.reg(15)==0x50004 and machine.cpu.reg(2)==0xFFFF
    assert machine.device_transaction is None
    assert machine.board.pwm.read_count==machine.board.pwm.write_count==1


@pytest.mark.parametrize('changed',('missing','extra','float-key','negative','large','bool','negative-count','bool-count'))
def test_saved_state_retains_exact_register_shape_and_integer_bounds(machine,changed):
    pwm=machine.board.pwm
    if changed=='missing':del pwm.registers[BASE]
    elif changed=='extra':pwm.registers[BASE+16]=0
    elif changed=='float-key':pwm.registers[float(BASE)]=pwm.registers.pop(BASE)
    elif changed=='negative':pwm.registers[BASE]=-1
    elif changed=='large':pwm.registers[BASE]=0x10000
    elif changed=='bool':pwm.registers[BASE]=False
    elif changed=='negative-count':pwm.read_count=-1
    else:pwm.write_count=True
    with pytest.raises(ValueError,match='PWM configuration'):pwm.validate_state()


def test_ordinary_archive_preserves_full_words_and_reset_recreates_virtual_zero(machine,tmp_path):
    for i,address in enumerate(sorted(REGISTERS)):machine.board.write(address,2,0xFFFF-i)
    before=other_state(machine),deepcopy(machine.board.pwm.summary())
    path=tmp_path/'CONTROLLED-PWM-STORAGE.ppst';save_state(machine,path)
    restored=load_state(machine,path)
    assert restored is not machine and (other_state(restored),restored.board.pwm.summary())==before
    assert (other_state(machine),machine.board.pwm.summary())==before
    restored.board.pwm=PwmConfig(restored)
    assert set(restored.board.pwm.registers)==REGISTERS and not any(restored.board.pwm.registers.values())
    restored.board.pwm.validate_state()


def test_neighboring_aperture_remains_unsupported(machine):
    with pytest.raises(Trap):machine.board.read(BASE+16,2)
