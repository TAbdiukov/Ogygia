"""Boot original external OT-715 bytes; no firmware or reference C is bundled."""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot715.hardware import CODE_ALIAS, IMAGE_BASE, VECTOR_OFFSET, VECTOR_TARGETS
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT-715 raw image')
    return Path(filename)


@pytest.fixture
def machine(firmware):
    return OT715Machine(firmware, native_hooks='python',
                        profile=OT715Profile(factory_resource_fallback=False),
                        stop_at='MILESTONE_THUMB_BOOTSTRAP')


def boot(machine):
    assert machine.run(500, quantum=1000) == 'MILESTONE_THUMB_BOOTSTRAP'
    return machine


def test_external_reset_executes_vector_then_original_arm_handler(machine):
    assert machine.cpu.reg(15) == 0 and machine.cpu.cpsr & 0xFF == 0xD3
    assert machine.serial.endpoint.adc_samples is None
    expected = machine.firmware.data[VECTOR_OFFSET:VECTOR_OFFSET + 64]
    assert machine.read(0, 64) == expected
    assert struct.unpack('<8I', machine.read(0x20, 32)) == VECTOR_TARGETS
    # Strict mode has no compatibility clock; its quantum remains one native
    # instruction even when the normal phone profile uses a half work rate.
    machine.run(1, quantum=1)
    assert machine.cpu.reg(15) == 0x03C005B0
    assert machine.milestones['MILESTONE_RESET_VECTOR']
    assert machine.cpu.cpsr & 0x20 == 0
    machine.run(1, quantum=1)
    assert machine.milestones['MILESTONE_RESET_HANDLER']
    assert machine.cpu.reg(15) == 0x03C005B4


def test_external_initial_aliases_reference_the_original_image_bytes(machine):
    raw = machine.firmware.data
    code = raw[VECTOR_OFFSET:]
    assert machine.read(IMAGE_BASE, VECTOR_OFFSET) == raw[:VECTOR_OFFSET]
    assert machine.read(IMAGE_BASE + VECTOR_OFFSET, len(code)) == code
    assert machine.read(CODE_ALIAS, len(code)) == code
    assert machine.read(0, 0x1000) == code[:0x1000]
    assert machine.low_boot_alias and machine.remaps == 0


def test_external_boot_establishes_own_thumb_state_svc_stack_and_fill(machine):
    boot(machine)
    assert machine.cpu.reg(15) == 0x03C008A4
    assert machine.cpu.cpsr & 0x3F == 0x33
    assert machine.cpu.reg(13) == 0x41520
    assert machine.read(0x414E0, 0x544) == b'\xaa' * 0x544
    assert all(machine.milestones[name] for name in (
        'MILESTONE_RESET_VECTOR', 'MILESTONE_RESET_HANDLER',
        'OT715_BOOT_SVC_STACK', 'OT715_BOOT_FILL', 'MILESTONE_THUMB_BOOTSTRAP'))


def test_external_native_scatterload_retries_first_protected_store_without_register_changes(machine):
    first_stores = []
    def first_scatter_store(uc, address, size, data):
        if len(first_stores) < 2:
            first_stores.append(machine.cpu.snapshot())
    handle = machine.uc.hook_add(UC_HOOK_CODE, first_scatter_store,
                                begin=0x03C40C94, end=0x03C40C94)
    try:
        boot(machine)
    finally:
        machine.uc.hook_del(handle)
    assert len(first_stores) == 2
    assert first_stores[0] == first_stores[1]
    assert first_stores[0]['registers'][2] == 0
    assert first_stores[0]['registers'][15] == 0x03C40C94
    assert machine.remaps == 1 and not machine.low_boot_alias
    raw = machine.firmware.data
    assert machine.read(0, 0x4F4) == raw[VECTOR_OFFSET:VECTOR_OFFSET + 0x4F4]
    assert machine.read(IMAGE_BASE + VECTOR_OFFSET, len(raw) - VECTOR_OFFSET) == raw[VECTOR_OFFSET:]
    assert machine.read(CODE_ALIAS, len(raw) - VECTOR_OFFSET) == raw[VECTOR_OFFSET:]
    # Runtime vectors are now ordinary writable memory, independent of ROM.
    machine.write(0, b'RAM!')
    assert machine.read(CODE_ALIAS, 4) == raw[VECTOR_OFFSET:VECTOR_OFFSET + 4]


def test_external_scatter_table_controls_low_ram_copy(machine):
    # Decode the actual triple rather than embedding any firmware payload.
    # The raw table establishes the low 0x5000 code/data scatter copy.
    table = machine.firmware.data[0x240C08:0x240C38]
    copies = list(struct.iter_unpack('<III', table))
    size, destination, source = next(row for row in copies if row[1] == 0x5000)
    assert size == 0x30A60
    expected = machine.read(source, size)
    boot(machine)
    assert machine.read(destination, size) == expected


def test_external_cold_copy_direction_is_from_low_ram_to_initialized_image_ram(machine):
    # Contrary to the handoff's prose, raw 03c40d20 loads source=0x5000 and
    # destination=0x03000000. Observe the actual first transfer operands.
    transfers = []
    def cold_load(uc, address, size, data):
        if not transfers:
            transfers.append((machine.cpu.reg(0), machine.cpu.reg(1), machine.cpu.reg(2)))
    handle = machine.uc.hook_add(UC_HOOK_CODE, cold_load,
                                begin=0x03C40D44, end=0x03C40D44)
    try:
        boot(machine)
    finally:
        machine.uc.hook_del(handle)
    assert transfers == [(0x03000000, 0x5000, 0x03007DB8)]
    assert machine.read(IMAGE_BASE, 0x7DB8) == bytes(0x7DB8)


@pytest.mark.parametrize('payload', [b'not firmware', bytes(VECTOR_OFFSET + 0x1000)],
                         ids=['truncated', 'missing-vectors'])
def test_incompatible_raw_image_fails_before_mapping_or_execution(tmp_path, payload):
    path = tmp_path / 'invalid.raw'
    path.write_bytes(payload)
    with pytest.raises(ValueError, match='OT715'):
        OT715Machine(path, native_hooks='python')
