"""Controlled source1 command80 contracts; these fixtures do not prove boot.

Source1 installation, task/handler ownership and init14 are explicit synthetic
prerequisites. Native fragments execute the real BL/bridge/PUSH/flag clear/gate/
STRH/delay/release/POP; they do not claim a radio/power completion or task wake.
"""
from collections import deque
from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import frame_power as power_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_deadline_timer import seed_source
from test_ot756_frame_clock import STACK, retire
from test_ot756_flash_execute import until

BASE, WRITE, POST, S, LR, FLAG = 0x06000800, 0x03B429EE, 0x03B429F0, 0x3C2D8, 0x16EEB, 0x03163E05
FRAME = (0x06004000, LR, 0x06002800, 0x16E57)


def component(machine):
    return machine.board.frame_power


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def fields(obj):
    return deepcopy({key:value for key,value in vars(obj).items() if key not in ('machine','firmware')})


def nor(machine):
    return {key:value for key,value in machine.flash.snapshot().items() if key != 'elapsed_ticks'}


def at(machine, pc=WRITE):
    """Synthetic native-shaped pre/post store ABI; does not execute a STRH."""
    for register,value in ((0,0x80),(1,BASE),(2,0x10),(3,0xA1B2C3D4),
            (4,0x060028C0),(5,0x03166B1E),(6,0x55667788),(7,0x06002800),
            (8,0x3C2FC),(10,STACK),(13,S),(14,LR)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(pc|1)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    machine.board.interrupts.depth=1


def seed_command(machine):
    seed_source(machine)
    machine.board.configuration[BASE]=0x14  # Explicit original-init storage prerequisite.
    for index,value in enumerate(FRAME): machine.w32(S+4*index,value)
    machine.write(FLAG,b'\x02')  # Synthetic state after the native bit10 clear.
    at(machine)
    return machine


@pytest.fixture
def command(controlled_library):
    return seed_command(controlled_library)


def protected(machine):
    return (architecture(machine),fields(component(machine)),fields(machine.board.frame_clock),
        machine.board.interrupts.snapshot(),machine.read(S,16),machine.read(FLAG,1),
        deepcopy(machine.board.configuration),fields(machine.board.power),nor(machine),
        machine.board.timers.elapsed_ticks,machine.board.timers.epochs,machine.device_transaction)


def enter_original(machine, flag=0x12):
    """Native16EE6 BL creates the inner8B frame; its parent is synthetic."""
    machine.write(S,b'\xA5'*8)
    machine.w32(S+8,0x06002800); machine.w32(S+12,0x16E57)
    machine.write(FLAG,bytes([flag]))
    for register,value in ((4,0x06004000),(5,0x03166B1E),(7,0x06002800),
            (8,0x3C2FC),(10,STACK),(13,0x3C2E0),(14,0x16EE7)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0
    machine.cpu.branch(0x16EE7)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x33)


@pytest.mark.parametrize('owned_lease',(False,True))
def test_observation_only_write_preserves_architecture_ram_time_nor_and_cold_power(command,owned_lease):
    machine=command; c=component(machine)
    lease=(machine.board,BASE,BASE+2) if owned_lease else None
    machine.device_transaction=lease
    before=protected(machine)
    c.write(BASE,2,0x80)
    after=protected(machine)
    assert before[:1]+before[2:] == after[:1]+after[2:]
    assert machine.device_transaction is lease
    assert c.calls==1 and c.receipt==c.history[-1]
    assert c.receipt['flag_after']==2 and c.receipt['value']==0x80
    assert machine.board.configuration[BASE]==0x14
    json.dumps(c.summary())


@pytest.mark.parametrize('address,width,value',((float(BASE),2,0x80),(True,2,0x80),
    (BASE,2.0,0x80),(BASE,True,0x80),(BASE,1,0x80),(BASE,4,0x80),(BASE+4,2,0x80),(BASE,2,0x81)))
def test_only_exact_integer_halfword_command_is_owned(command,address,width,value):
    before=protected(command)
    with pytest.raises(Trap): component(command).write(address,width,value)
    assert protected(command)==before


@pytest.mark.parametrize('changed',('caller','stack','frame','shadow','flag','gate',
    'in-service-mask','current-tcb','bridge','image','cold-owner','aux-step','sample-owner','profile'))
def test_original_source1_frame_flag_code_and_shared_ownership_required(command,changed):
    machine=command
    if changed=='caller': machine.cpu.set_reg(14,LR+2)
    elif changed=='stack': machine.cpu.set_reg(13,S+4)
    elif changed=='frame': machine.w32(S+4,LR+2)
    elif changed=='shadow': machine.write(0x03166B1E,b'\0\0')
    elif changed=='flag': machine.write(FLAG,b'\x12')
    elif changed=='gate': machine.board.interrupts.depth=0
    elif changed=='in-service-mask': machine.board.interrupts.mask &= ~2
    elif changed=='current-tcb': machine.w32(0x2D30,0x1B3C)
    elif changed=='bridge': machine.memory.write_code(0x120E0,b'\0\0')
    elif changed=='image':
        raw=bytearray(machine.firmware.file_data); raw[-1]^=1
        machine.firmware=SimpleNamespace(data=bytes(raw),file_data=bytes(raw),sha256=machine.firmware.sha256)
    elif changed=='cold-owner': machine.board.power.phase='preparing'
    elif changed=='aux-step': machine.board.aux_serial_config.step=1
    elif changed=='sample-owner': machine.board.startup_sample.phase='command-pending'
    elif changed=='profile': machine.profile=replace(machine.profile,virtual_periodic_clock=False)
    before=protected(machine)
    with pytest.raises(Trap): component(machine).write(BASE,2,0x80)
    assert protected(machine)==before


@pytest.mark.parametrize('lease',('foreign','wide','float','list'))
def test_foreign_or_malformed_bus_lease_is_preserved(command,lease):
    machine=command
    marker={'foreign':(machine.board.timers,BASE,BASE+2),'wide':(machine.board,BASE,BASE+4),
        'float':(machine.board,float(BASE),BASE+2),'list':[machine.board,BASE,BASE+2]}[lease]
    machine.device_transaction=marker; before=protected(machine)
    with pytest.raises(Trap): component(machine).write(BASE,2,0x80)
    assert protected(machine)==before and machine.device_transaction is marker


def test_unretired_host_store_cannot_be_replayed_after_archive(command,tmp_path):
    machine=command; component(machine).write(BASE,2,0x80)
    with pytest.raises(ValueError,match='not retired'): component(machine).validate_state()
    path=tmp_path/'unretired-command.state'; save_state(machine,path)
    with pytest.raises(ValueError): load_state(machine,path)
    before=protected(machine)
    with pytest.raises(Trap,match='already accepted'): component(machine).write(BASE,2,0x80)
    assert protected(machine)==before


@pytest.mark.parametrize('stop',(POST,0x16EEA))
def test_original_bl_flag_gate_store_delay_release_pop_and_archive(command,tmp_path,stop):
    machine=command; before_nor=nor(machine); old_power=fields(machine.board.power)
    enter_original(machine)
    until(machine,stop,budget=200)
    c=component(machine)
    assert c.calls==1 and machine.read(FLAG,1)==b'\x02'
    assert c.history[-1]['flag_after']==2 and c.history[-1]['generation']==1
    assert machine.board.configuration[BASE]==0x14 and nor(machine)==before_nor
    assert machine.board.power.phase=='idle' and machine.board.power.owner is None
    assert machine.board.power.pending is None and not machine.board.power.ready_observed
    assert old_power['started_ticks']==machine.board.power.started_ticks is None
    if stop==POST:
        assert machine.read(S,16)==b''.join(value.to_bytes(4,'little') for value in FRAME)
        assert machine.board.interrupts.depth==1
        assert (machine.cpu.reg(0),machine.cpu.reg(1),machine.cpu.reg(2))==(0x80,BASE,0x10)
    else:
        assert machine.cpu.reg(13)==0x3C2E0 and machine.cpu.reg(4)==0x06004000
        assert machine.board.interrupts.depth==0
    path=tmp_path/f'native-command-{stop:x}.state'; save_state(machine,path)
    old_before=protected(machine)
    restored=load_state(machine,path)
    assert restored is not machine and restored.cpu.reg(15)==stop
    assert architecture(restored)==architecture(machine)
    assert fields(component(restored))==fields(component(machine))
    assert component(restored).machine is restored and component(restored).calls==1
    if stop==POST:
        until(restored,0x16EEA,budget=200)
        assert restored.cpu.reg(13)==0x3C2E0 and restored.board.interrupts.depth==0
        assert component(restored).calls==1 and restored.read(FLAG,1)==b'\x02'
    assert protected(machine)==old_before


def test_no_flag_branch_executes_original_return_without_command(command):
    machine=command; enter_original(machine,flag=2)
    until(machine,0x16EEA,budget=100)
    assert component(machine).calls==0 and machine.board.interrupts.depth==0
    assert machine.read(FLAG,1)==b'\x02'


@pytest.mark.parametrize('address',(BASE,BASE+4))
def test_no_status_or_readback_is_invented(command,address):
    before=protected(command)
    with pytest.raises(Trap): component(command).read(address,2)
    assert protected(command)==before


@pytest.mark.parametrize('changed',('float','future','pre-generation','receipt'))
def test_typed_scalar_receipt_and_time_join_reject_before_adoption(command,changed):
    machine=command; c=component(machine); c.write(BASE,2,0x80)
    at(machine,POST)
    if changed=='float': c.history[-1]['value']=128.0; c.receipt=deepcopy(c.history[-1])
    elif changed=='future':
        c.history[-1]['ticks']=machine.board.timers.elapsed_ticks+1; c.receipt=deepcopy(c.history[-1])
    elif changed=='pre-generation':
        c.history[-1]['ticks']=machine.board.frame_clock.arm['ticks']; c.receipt=deepcopy(c.history[-1])
    elif changed=='receipt': c.receipt['flag_after']=3
    with pytest.raises(ValueError): c.validate_state()


def test_aged_journal_cannot_claim_more_commands_than_generations(command):
    """Isolated typed grammar check, not an adopted or executed history."""
    c=component(command); c.write(BASE,2,0x80); prototype=deepcopy(c.history[-1])
    c.calls=100
    c.history=deque((dict(prototype,sequence=69+i,generation=1+i,ticks=10000+i,epoch=100+i)
                     for i in range(32)),maxlen=32)
    c.receipt=deepcopy(c.history[-1])
    with pytest.raises(Trap,match='retired command record'): c._structure()


def test_completed_history_ignores_expired_frame_flag_and_tcb(command,monkeypatch):
    machine=command; c=component(machine); c.write(BASE,2,0x80)
    at(machine,POST); c.validate_state()
    retire(machine)
    machine.write(S,b'\xCC'*16); machine.write(FLAG,b'\xFF')
    machine.write(0x1B7C,b'\xCC'*0x40)
    original_read=machine.read
    def forbidden(address,size):
        for begin,end in ((S,S+16),(FLAG,FLAG+1),(0x1B7C,0x1BBC)):
            assert address+size<=begin or end<=address
        return original_read(address,size)
    monkeypatch.setattr(machine,'read',forbidden)
    c.validate_state(); json.dumps(c.summary())


def test_default_context_and_reset_do_not_invent_commands(controlled_library):
    machine=controlled_library; c=component(machine)
    assert c.calls==0 and c.receipt is None and list(c.history)==[]
    before=protected(machine)
    with pytest.raises(Trap): c.write(BASE,2,0x80)
    assert protected(machine)==before
    seed_command(machine); c.write(BASE,2,0x80)
    old_before=protected(machine)
    reset=machine.reset()
    assert reset is not machine and component(reset).calls==0 and component(reset).receipt is None
    assert list(component(reset).history)==[] and component(machine).calls==1
    assert protected(machine)==old_before


def test_old_policy_rejects_before_construct(command,tmp_path,monkeypatch):
    path=tmp_path/'old-frame-power.state'; current=power_module.POLICY
    monkeypatch.setattr(power_module,'POLICY','obsolete-frame-power-policy')
    save_state(command,path)
    monkeypatch.setattr(power_module,'POLICY',current)
    def forbidden(*args,**kwargs): raise AssertionError('configuration rejection happened after construction')
    monkeypatch.setattr(state_module,'construct',forbidden)
    with pytest.raises(ValueError): load_state(command,path)
