"""Execute the external native clear/memcmp, without changing NOR geometry."""
from dataclasses import replace

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.resource_probe import FIELDS, ResourceWriteProbe
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def probe_machine(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    machine._remap_low_ram()
    raw = machine.firmware.data
    machine.write(0, raw[0x507188:0x567188])
    machine.write(0x0308431C, b'\1')
    machine.write(0x030844CC, bytes.fromhex('510000005800af035e00af0301000000'))
    machine.resource_write_probe = ResourceWriteProbe(machine)
    yield machine
    machine.flash_bus.close()


def prepare_clear(machine, field):
    pointer, length, caller = FIELDS[field]
    # Enter immediately before the second original memset. These are the
    # already-resolved resource-clear locals; no allocator/kernel stub runs.
    sp, temporary = 0x03010000, 0x03011000
    machine.write(sp, bytes(0x40))
    machine.write(temporary, bytes(length))
    machine.w32(sp + 4, temporary)
    machine.w32(sp + 0xC, length)
    machine.w32(sp + 0x10, pointer)
    machine.w32(sp + 0x24, caller)
    for register, value in ((4, 0), (5, 0x1A), (6, field), (7, 0x10003C00),
                            (13, sp), (14, 0x03C216D1)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03C216D1)
    machine.pending = None


def stop_at(machine, pc, reason):
    def stopped(uc, address, size, data):
        machine.pending = ('stop', reason)
        uc.emu_stop()
    return machine._code_hook(stopped, pc)


@pytest.mark.parametrize('field,writes', [(0x5102, 5), (0x5103, 4)])
def test_original_zero_fill_and_memcmp_keep_zero_resources_in_nor(probe_machine, field, writes):
    machine = probe_machine
    prepare_clear(machine, field)
    baseline = bytes(machine.flash.data)
    ranges = machine.flash.writable_ranges
    hook = stop_at(machine, 0x03C217C6, 'original_memcmp_equal')
    try:
        machine._run_cpu(10000)
    finally:
        machine.flash_bus.restore()
        machine.uc.hook_del(hook)
    assert machine.pending == ('stop', 'original_memcmp_equal')
    assert machine.cpu.reg(0) == 0  # Real memcmp selected its equality branch.
    assert machine.resource_write_probe.ignored_writes == writes
    assert machine.resource_write_probe.ignored_bytes == FIELDS[field][1]
    assert bytes(machine.flash.data) == baseline
    assert machine.read(0x03A00000, len(baseline)) == baseline
    assert machine.flash.writable_ranges == ranges
    assert machine.flash.state == 'ARRAY' and machine.flash.pending is None
    assert machine.flash.completed == machine.flash.failed == 0
    assert not machine.flash.dirty and not machine.flash_bus._pending


def ready_store(machine):
    prepare_clear(machine, 0x5102)
    hook = stop_at(machine, 0x2E15C, 'first_original_store')
    try:
        machine._run_cpu(1000)
    finally:
        machine.uc.hook_del(hook)
    assert machine.pending == ('stop', 'first_original_store')
    machine.pending = None


@pytest.mark.parametrize('fault', ['code', 'copied_code', 'id', 'address', 'width', 'value',
                                  'cpu_mode', 'descriptor', 'length', 'return', 'nonzero_field',
                                  'armed_flash', 'foreign_pc'])
def test_mismatched_probe_context_is_rejected(probe_machine, fault):
    machine = probe_machine
    ready_store(machine)
    address, width, value = 0x03AF006E, 1, 0
    if fault == 'code':
        machine.write(0x03C216D0, b'\x01')
    elif fault == 'copied_code':
        machine.write(0x2E15C, b'\x00')
    elif fault == 'id':
        machine.cpu.set_reg(6, 0x5101)
    elif fault == 'address':
        address += 1
    elif fault == 'width':
        width = 2
    elif fault == 'value':
        value = 1
    elif fault == 'cpu_mode':
        machine.cpu.branch(0x2E15D)
    elif fault == 'descriptor':
        machine.w32(0x030844D0, 0x03AF005C)
    elif fault == 'length':
        machine.w32(machine.cpu.reg(13) + 0x14, 10)
    elif fault == 'return':
        machine.w32(machine.cpu.reg(13) + 4, 0x03C216D1)
    elif fault == 'nonzero_field':
        machine.flash.data[0xF006E] = 1
    elif fault == 'armed_flash':
        machine.flash.state = 'PROGRAM'
    elif fault == 'foreign_pc':
        machine.cpu.branch(0x2E140)
    with pytest.raises(Trap, match='resource write probe'):
        machine.resource_write_probe.ignore_write(address, width, value)
    assert machine.resource_write_probe.ignored_bytes == 0


def test_unrelated_writes_are_not_authorized(probe_machine):
    machine = probe_machine
    ready_store(machine)
    for address in (0x03AF006D, 0x03AF0080, 0x03A00AAA, 0x03A00100):
        assert not machine.resource_write_probe.ignore_write(address, 1, 0)
    assert machine.resource_write_probe.ignored_bytes == 0


@pytest.mark.parametrize('state', ['UNLOCK1', 'PROGRAM'])
def test_flash_bus_does_not_consult_probe_during_a_command(probe_machine, monkeypatch, state):
    machine = probe_machine
    ready_store(machine)
    baseline = bytes(machine.flash.data)
    def unexpected_probe(*args):
        pytest.fail('an armed flash transaction must not consult the probe')
    monkeypatch.setattr(machine.resource_write_probe, 'ignore_write', unexpected_probe)
    machine.flash.state = state
    try:
        machine._run_cpu(1)
    finally:
        machine.flash_bus.restore()
    assert machine.pending[0] == 'trap'
    assert 'store must be aligned halfword' in machine.pending[1]
    assert bytes(machine.flash.data) == baseline
    assert machine.read(0x03A00000, len(baseline)) == baseline


@pytest.mark.parametrize('change', ['reported_hash', 'payload'])
def test_probe_requires_exact_external_image(probe_machine, change):
    machine = probe_machine
    if change == 'reported_hash':
        machine.firmware = replace(machine.firmware, file_data=b'changed')
    else:
        raw = machine.firmware.data
        machine.firmware = replace(machine.firmware, data=bytes([raw[0] ^ 1]) + raw[1:])
    with pytest.raises(Trap, match='exact supported firmware'):
        ResourceWriteProbe(machine)
