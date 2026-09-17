"""Original NOR transactions through OT machine permissions, aliases and restart."""
import json

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


BASE, END = 0x03A00000, 0x03AF0000
TARGET, OFFSET = 0x03A101FE, 0x101FE


def test_external_default_real_boot_metadata_program_survives_restart(firmware, tmp_path):
    path = tmp_path / 'phone.nv'
    flash_events = []

    def trace(category, event, **fields):
        if category == 'flash' and event in ('begin', 'poll', 'complete'):
            flash_events.append((event, fields))

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'first',
                          nvram=path, trace=trace)
    raw = machine.firmware.data
    assert raw[OFFSET:OFFSET + 2] == b'\xff\xff'
    assert machine.flash.writable_ranges == ((BASE, END),)
    assert machine.flash.sector_regions == ((BASE, END, 0x10000),)
    arguments = []

    def native_program_call(uc, address, size, data):
        # Observe the actual filesystem call, without replacing any instruction.
        arguments.append(tuple(machine.cpu.reg(n) for n in range(4)))

    def native_program_return(uc, address, size, data):
        machine.pending = ('stop', 'native_metadata_program_returned')
        uc.emu_stop()

    machine._code_hook(native_program_call, 0x03C12F9C)
    machine._code_hook(native_program_return, 0x03C12FA0)
    assert machine.run(6000, quantum=1000) == 'native_metadata_program_returned'
    assert arguments == [(TARGET, 0, 0x0307041A, 1)]
    assert machine.cpu.reg(0) == 0
    assert machine.read(0x0307041A, 2) == b'\x7f\x0e'
    assert machine.flash.completed == 1 and machine.flash.failed == 0
    assert machine.flash.pending is None and machine.flash.state == 'ARRAY'
    begins = [fields for event, fields in flash_events if event == 'begin']
    assert len(begins) == 1
    assert begins[0]['operation'] == 'program' and begins[0]['address'] == TARGET
    assert begins[0]['size'] == 2 and begins[0]['error'] is None
    assert any(event == 'poll' for event, _ in flash_events)
    expected = raw[:OFFSET] + b'\x7f' + raw[OFFSET + 1:]
    assert bytes(machine.flash.data) == expected
    assert machine.read(BASE, len(raw)) == expected
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    assert machine.flash.save()
    state = json.loads(path.read_text())
    assert state['changes'] == [{'offset': OFFSET, 'data': '7f'}]
    assert state['sector_regions'] == [[BASE, END, 0x10000]]
    assert firmware.read_bytes() == raw

    restarted = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path / 'restart',
                             nvram=path)
    assert bytes(restarted.flash.data) == expected
    assert restarted.read(BASE, len(raw)) == expected
    assert restarted.read(0x03200000, 0x400000) == raw[0x200000:]
    # Physical storage is distinct from initialized RAM, even at matching offsets.
    assert restarted.read(0x030101FE, 2) == raw[OFFSET:OFFSET + 2]
    assert restarted.read(0x03FFE000, 0x2000) == raw[0x5FE000:]
    assert not restarted.flash.dirty and not restarted.flash.save()


def _call_original_programmer(machine):
    """Run the original aligned programmer without requiring unrelated boot HLE."""
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/source/return', 'rwx', 0))
    machine.write(0x00100200, b'\x7f\xff')
    machine.w32(0x03000018, TARGET)
    machine.w32(0x0300001C, 0x00100200)
    # Retained interrupt-clock configuration is the only isolated caller setup.
    # Native commands, device status and return values execute unchanged.
    machine.devices.write(0x06002018, 2, 0x108)
    machine.devices.write(0x0600201C, 2, 0x108)
    machine.cpu.set_reg(0, 1)
    machine.cpu.set_reg(13, 0x00100F00)
    machine.cpu.set_reg(14, 0x00100001)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original_programmer_returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)
    machine.cpu.branch(0x035FD0AF)
    assert machine.run(2, quantum=1000) == 'original_programmer_returned'
    return machine.cpu.reg(0)


@pytest.mark.parametrize('policy', ['explicit-empty', 'strict-default', 'read-only'])
def test_external_machine_protection_reaches_native_failure_without_mutation(firmware, tmp_path, policy):
    profile = {'explicit-empty': OT715Profile(flash_writable_ranges=()),
               'strict-default': OT715Profile(factory_resource_fallback=False),
               'read-only': OT715Profile()}[policy]
    path = tmp_path / 'protected.nv'
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=profile, nvram=path, read_only_nvram=policy == 'read-only')
    if policy == 'strict-default':
        assert machine.flash.sector_sizes is None and machine.flash.sector_regions is None
    if policy != 'read-only':
        assert machine.flash.writable_ranges == ()
    assert _call_original_programmer(machine) == 0x81
    assert machine.flash.completed == 0 and machine.flash.failed == 1
    assert machine.flash.pending is None and machine.flash.state == 'ARRAY'
    assert bytes(machine.flash.data) == machine.firmware.data
    assert machine.read(BASE, len(machine.firmware.data)) == machine.firmware.data
    if policy == 'read-only':
        assert not machine.flash.save() and not path.exists()
    else:
        assert machine.flash.save()
        assert json.loads(path.read_text())['changes'] == []
