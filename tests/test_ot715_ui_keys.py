"""Read-only milestones after the external firmware's actual key translation."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.machine import OT715Machine
from ot715.ui_keys import UIKeyObserver
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


class UIConsumerFixture(CoreMachine):
    _code_hook = OT715Machine._code_hook


@pytest.fixture(params=['python', 'auto'])
def consumer(firmware, request):
    machine = UIConsumerFixture(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                                native_hooks=request.param)
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0, 0x6000, 'native task metadata fixture', 'rw', 0))
    machine.memory.map(MemoryRegion(0x03000000, 0x200000, 'UI RAM fixture', 'rw', 0))
    task = dict(tcb=0x16E0, handle=7, entry=UIKeyObserver.UI_ENTRY,
                stack_base=0x03073AA4, stack_size=8000)
    machine.tasks = [task]
    machine.w32(UIKeyObserver.CURRENT_TASK, task['tcb'])
    machine.w32(task['tcb'] + 0x18, task['stack_base'])
    machine.w32(task['tcb'] + 0x1C, task['stack_size'])
    machine.w32(task['stack_base'], task['entry'])
    hooks, observers = [], []

    def attach():
        observer = UIKeyObserver(machine)
        observers.append(observer)
        return observer

    def run(logical, event=0x1680):
        # Caller-owned packet and task metadata isolate the real consumer.
        # No replacement key translation, callback or instruction bytes.
        packet = bytearray(20)
        packet[6:8] = (20).to_bytes(2, 'little')
        packet[12:16] = event.to_bytes(4, 'little')
        packet[16:18] = bytes((logical, 8))
        machine.write(0x0300B000, packet)
        machine.cpu.set_reg(0, 0x0300B000)
        machine.cpu.set_reg(13, task['stack_base'] + task['stack_size'] - 0x40)
        machine.cpu.set_reg(14, UIKeyObserver.CALLER_RETURN)
        machine.cpu.branch(0x03DF0DFF)

        def stop(uc, address, size, data):
            machine.pending = ('stop', 'native_ui_translation_completed')
            uc.emu_stop()

        hooks.append(machine._code_hook(stop, UIKeyObserver.PC))
        assert machine.run(1, quantum=500) == 'native_ui_translation_completed'
        machine.uc.hook_del(hooks.pop())

    yield machine, attach, run
    for observer in observers:
        observer.close()
    for hook in hooks:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('logical,key,translated', [(18, 'select', 13), (13, 'down', 17)])
def test_external_native_consumer_commits_real_translation_before_milestone(consumer, logical, key, translated):
    machine, attach, run = consumer
    observer = attach()
    before_image = machine.read(0x03A00000, len(machine.firmware.data))
    run(logical)
    assert machine.cpu.reg(0) == translated
    assert machine.read(UIKeyObserver.KEY_CACHE, 1) == bytes((translated,))
    assert machine.cpu.reg(4) == 1 and machine.cpu.reg(6) == UIKeyObserver.KEY_CACHE
    assert machine.cpu.reg(15) == UIKeyObserver.PC
    assert machine.milestones == {UIKeyObserver.MILESTONE: True}
    assert observer.snapshot()['consumed_presses'] == 1
    assert observer.snapshot()['by_key'][key] == 1
    assert observer.snapshot()['last']['packet'] == 0x0300B000
    assert machine.read(0x03A00000, len(machine.firmware.data)) == before_image


@pytest.mark.parametrize('logical,event', [(0, 0x1680), (12, 0x1680), (18, 0x1681), (13, 0x1682)])
def test_other_legal_keys_and_event_kinds_continue_without_claim_or_trap(consumer, logical, event):
    machine, attach, run = consumer
    observer = attach()
    run(logical, event)
    assert not machine.milestones and observer.consumed_presses == 0
    assert machine.pending == ('stop', 'native_ui_translation_completed')


@pytest.mark.parametrize('fault', [
    'arm', 'user_mode', 'wrong_pc', 'task', 'handle', 'entry', 'tcb_stack',
    'tcb_size', 'stack_entry', 'caller', 'sp_bounds', 'packet_address',
    'packet_length', 'packet_type', 'translation', 'cache', 'cache_register',
    'event_kind', 'consumer_code', 'translation_code', 'translation_table', 'receiver_code',
])
def test_negative_contexts_are_passive_and_never_mark(consumer, fault):
    machine, attach, run = consumer
    run(18)  # Real original consumer, before an observer has been installed.
    observer = attach()
    sp = machine.cpu.reg(13)
    task = machine.tasks[0]
    if fault == 'arm':
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif fault == 'user_mode':
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x30)
    elif fault == 'wrong_pc':
        machine.cpu.set_reg(15, UIKeyObserver.PC + 2)
    elif fault == 'task':
        machine.w32(UIKeyObserver.CURRENT_TASK, 0x1720)
    elif fault == 'handle':
        task['handle'] = 8
    elif fault == 'entry':
        task['entry'] += 2
    elif fault == 'tcb_stack':
        machine.w32(task['tcb'] + 0x18, task['stack_base'] + 4)
    elif fault == 'tcb_size':
        machine.w32(task['tcb'] + 0x1C, task['stack_size'] - 4)
    elif fault == 'stack_entry':
        machine.w32(task['stack_base'], 0)
    elif fault == 'caller':
        machine.w32(sp + 0x1C, 0x03DC396B)
    elif fault == 'sp_bounds':
        machine.cpu.set_reg(13, 0x03010000)
    elif fault == 'packet_address':
        machine.w32(sp + 8, 0x06000820)  # Observer must not read a device.
    elif fault == 'packet_length':
        machine.write(0x0300B006, b'\x18\0')
    elif fault == 'packet_type':
        machine.write(0x0300B011, b'\0')
    elif fault == 'translation':
        machine.cpu.set_reg(0, 17)
    elif fault == 'cache':
        machine.write(UIKeyObserver.KEY_CACHE, b'\0')
    elif fault == 'cache_register':
        machine.cpu.set_reg(6, UIKeyObserver.KEY_CACHE + 1)
    elif fault == 'event_kind':
        machine.cpu.set_reg(4, 2)
    else:
        address = {'consumer_code': 0x03DF0E84, 'translation_code': 0x03DF0D70,
                   'translation_table': 0x03E00068, 'receiver_code': 0x03DC391C}[fault]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.pending
    observer._observe(machine.uc, UIKeyObserver.PC, 2, None)
    assert not machine.milestones and observer.consumed_presses == 0
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.pending) == before
    assert sum(observer.snapshot()['unmatched'].values()) == 1


def test_valid_observer_does_not_change_guest_state_or_pending_result(consumer):
    machine, attach, run = consumer
    run(13)
    observer = attach()
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.pending
    observer._observe(machine.uc, UIKeyObserver.PC, 2, None)
    assert machine.milestones == {UIKeyObserver.MILESTONE: True}
    assert (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000), machine.pending) == before


def test_owned_hook_is_removed_and_close_is_idempotent(consumer):
    machine, attach, run = consumer
    observer = attach()
    assert observer.hook is not None
    observer.close()
    observer.close()
    run(18)
    assert not machine.milestones and observer.hook is None
    assert not observer.snapshot()['active']


def test_unknown_image_has_no_hook_or_milestone():
    machine = SimpleNamespace(firmware=SimpleNamespace(data=b'', sha256='unknown'))
    observer = UIKeyObserver(machine)
    assert not observer.supported_image and observer.hook is None
    observer.close()


def test_changed_payload_cannot_reuse_the_reported_supported_hash(consumer):
    machine, attach, run = consumer
    data = machine.firmware.data
    machine.firmware = replace(machine.firmware, data=bytes((data[0] ^ 1,)) + data[1:])
    observer = attach()
    assert not observer.supported_image and observer.hook is None
