"""Original task copies and strict opaque-field boundaries."""
import pytest

from ot715.task_resources import (
    TASK_RESOURCE_FIELDS, TASK_COPY_LAYOUT, TASK_COPY_PC, TASK_RAW_DELTA,
    TASK_OPAQUE_CACHE,
)
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def task_copy(abi):
    abi.task_handle = open_tag(abi, 0x30)
    # External original bytes for the copied wrapper and interworking veneers.
    for base, size in ((0x22000, 0x1000), (0x2D000, 0x3000)):
        abi.memory.map(MemoryRegion(base, size, 'fixture original copied code', 'rx'))
        abi.write(base, abi.firmware.data[base + TASK_RAW_DELTA:base + TASK_RAW_DELTA + size])
    return abi


def setup_copy(machine, identifier=0x3030):
    call, length, destination = TASK_COPY_LAYOUT[identifier]
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.w32(0x00100FF0, destination)
    machine.cpu.set_reg(14, call + 5)
    for register, value in enumerate((identifier, machine.task_handle, length, 0)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(TASK_COPY_PC | 1)


def test_external_original_wrapper_copies_opaque_byte_without_consuming_it(task_copy):
    machine = task_copy
    setup_copy(machine)

    def copied(uc, address, size, data):
        machine.pending = ('stop', 'original_copy_returned')
        uc.emu_stop()

    hook = machine._code_hook(copied, TASK_COPY_LAYOUT[0x3030][0] + 4)
    try:
        assert machine.run(1, quantum=1000) == 'original_copy_returned'
    finally:
        machine.uc.hook_del(hook)
    assert machine.read(TASK_OPAQUE_CACHE, 1) == b'\0'
    assert machine.factory_fallback.task_resources.opaque_guard_active
    assert machine.factory_fallback.read_ids['0x3030'] == 1
    assert machine.cpu.reg(13) == 0x00100FF0


@pytest.mark.parametrize('opcode,address', [
    ('0878', TASK_OPAQUE_CACHE),  # LDRB r0,[r1]
    ('0888', TASK_OPAQUE_CACHE - 1),  # aligned LDRH overlaps opaque byte
    ('0868', TASK_OPAQUE_CACHE - 1),  # aligned LDR overlaps opaque byte
    ('0868', TASK_OPAQUE_CACHE + 1),  # ARM7 aligned word includes earlier opaque byte
    ('0868', TASK_OPAQUE_CACHE + 2),  # ROR24 previously bypassed requested-span guard
])
def test_external_opaque_cache_rejects_genuine_guest_reads_including_overlaps(task_copy, opcode, address):
    setup_copy(task_copy)
    guard = task_copy.factory_fallback.task_resources
    guard.copy(task_copy.uc, TASK_COPY_PC, 2, None)
    task_copy.write(0x00100220, bytes.fromhex('08707047'))  # STRB r0,[r1]; BX lr
    task_copy.call(0x00100220, 0x7f, TASK_OPAQUE_CACHE)
    assert task_copy.read(TASK_OPAQUE_CACHE, 1) == b'\x7f'  # host inspection allowed
    task_copy.write(0x00100200, bytes.fromhex(opcode + '7047'))
    with pytest.raises(Trap, match='opaque resource 0x3030 cached guest read'):
        task_copy.call(0x00100200, 0, address)
    # A later write does not remove the semantic guard.
    assert guard.opaque_guard_active


@pytest.mark.parametrize('opcode,address,expected', [
    ('0878', TASK_OPAQUE_CACHE + 1, 0x33),
    ('0888', TASK_OPAQUE_CACHE + 1, 0x4433),
    ('0868', TASK_OPAQUE_CACHE + 3, 0x88776655),
])
def test_external_opaque_cache_guard_preserves_nonoverlapping_guest_reads(
        task_copy, opcode, address, expected):
    setup_copy(task_copy)
    guard = task_copy.factory_fallback.task_resources
    guard.copy(task_copy.uc, TASK_COPY_PC, 2, None)
    task_copy.write(TASK_OPAQUE_CACHE - 1, bytes.fromhex('1122334455667788'))
    task_copy.write(0x00100200, bytes.fromhex(opcode + '7047'))
    assert task_copy.call(0x00100200, 0, address) == expected


def test_external_opaque_guard_preserves_nonoverlapping_arm7_rotation(task_copy):
    setup_copy(task_copy)
    guard = task_copy.factory_fallback.task_resources
    guard.copy(task_copy.uc, TASK_COPY_PC, 2, None)
    task_copy.write(TASK_OPAQUE_CACHE - 1, bytes.fromhex('1122334455667788'))
    task_copy.write(0x00100200, bytes.fromhex('08687047'))
    task_copy.cpu.set_reg(1, TASK_OPAQUE_CACHE + 4)
    task_copy.cpu.set_reg(13, 0x00100FF0)
    task_copy.cpu.set_reg(14, 0x00100001)
    task_copy.cpu.branch(0x00100201)
    # The corrected LDR ends its quantum; the next quantum executes BX lr.
    assert task_copy.run(2, quantum=100) == 'returned'
    assert task_copy.cpu.reg(0) == 0x55887766
    assert task_copy.cpu.unaligned_loads == 1


def test_external_nonoverlapping_odd_halfword_retains_cpu_strict_policy(task_copy):
    setup_copy(task_copy)
    guard = task_copy.factory_fallback.task_resources
    guard.copy(task_copy.uc, TASK_COPY_PC, 2, None)
    task_copy.write(0x00100200, bytes.fromhex('08887047'))
    with pytest.raises(Trap, match='unaligned halfword is UNPREDICTABLE'):
        task_copy.call(0x00100200, 0, TASK_OPAQUE_CACHE + 2)


def test_external_factory_close_restores_original_cpu_memory_reader(task_copy):
    original_reader = task_copy.factory_fallback.task_resources._previous_memory_read
    task_copy.factory_fallback.close()
    assert task_copy.cpu.memory_read is original_reader
    # Fixture teardown closes again; closing twice must preserve the reader.
    task_copy.factory_fallback.close()
    assert task_copy.cpu.memory_read is original_reader


@pytest.mark.parametrize('mutation', ['length', 'offset', 'destination', 'caller',
                                     'copied-code', 'original-code', 'record'])
def test_external_task_copy_rejects_changed_contract(task_copy, mutation):
    setup_copy(task_copy, 0x3001)
    guard = task_copy.factory_fallback.task_resources
    if mutation == 'length':
        task_copy.cpu.set_reg(2, 2)
    elif mutation == 'offset':
        task_copy.cpu.set_reg(3, 1)
    elif mutation == 'destination':
        task_copy.w32(task_copy.cpu.reg(13), 0x030B42F0)
    elif mutation == 'caller':
        task_copy.cpu.set_reg(14, task_copy.cpu.reg(14) + 2)
    else:
        address = {'copied-code': TASK_COPY_PC, 'original-code': guard.code_address,
                   'record': guard.record['node'] + guard.record['size'] - 1}[mutation]
        task_copy.write(address, bytes((task_copy.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='synthetic task'):
        guard.copy(task_copy.uc, TASK_COPY_PC, 2, None)


@pytest.mark.parametrize('identifier', [0x3000, 0x3023, 0x3033])
def test_external_unknown_task_fields_still_stop(task_copy, identifier):
    with pytest.raises(Trap, match='no typed value'):
        task_copy.call(0x03C215BC, task_copy.task_handle, identifier, 0x00100084)


def test_external_real_reset_copies_all_task_fields_with_original_code(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def completed(uc, address, size, data):
        machine.pending = ('stop', 'original_tag30_copies_completed')
        uc.emu_stop()

    machine._code_hook(completed, 0x22C50)
    assert machine.run(5000, quantum=1000) == 'original_tag30_copies_completed'
    assert machine.factory_fallback.task_resources.copies == len(TASK_COPY_LAYOUT) == 49
    for identifier, (_, length, destination) in TASK_COPY_LAYOUT.items():
        assert machine.read(destination, length) == TASK_RESOURCE_FIELDS[identifier & 255]
        assert machine.factory_fallback.read_ids[f'{identifier:#06x}'] == 1
    assert machine.factory_fallback.task_resources.opaque_guard_active
    assert machine.read(0x03A00000, len(machine.firmware.data)) == bytes(machine.flash.data) == machine.firmware.data
