"""CPU and functional-memory integration of the independent opaque-byte guard."""
import hashlib
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208 import opaque_dsp_word as opaque
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


CODE = 0x08001000


@pytest.fixture
def make_machine(tmp_path, monkeypatch):
    count = 0
    def make(code=b'\x00\x00\xA0\xE1', *, thumb=False, image=None, entry=CODE):
        nonlocal count
        data = bytearray(0x2000) if image is None else bytearray(image)
        if image is None:
            data[0x1000:0x1000 + len(code)] = code
        path = tmp_path / f'independent-opaque-{count}.img'
        count += 1
        path.write_bytes(data)
        profile = OT208Profile(entry=entry, reset_cpsr=0xD3 | (0x20 if thumb else 0), remap=False,
            nor_identification=False, assert_bootstrap=False, timers=False, interrupts=False,
            boot_power=False, keypad_irq=False)
        machine = OT208Machine(path, profile)
        machine.map_region(0xBB000, 0x1000, 'independent opaque-slot RAM')
        machine.map_region(0x40000000, 0xA000, 'independent test stack')
        machine.write(opaque.UNKNOWN_START, b'\x34\x12')
        guard_image = bytes(data).ljust(0x400000, b'\x00')
        monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(guard_image).hexdigest())
        guard = opaque.OpaqueDSPBootWord(guard_image, memory_read=machine.diagnostic_memory_read,
                                        peer_snapshot=lambda: {}, enabled=True)
        # This fixture tests integration of an already issued unknown word.
        # Exact image/native-call admission is covered by the component tests.
        guard._issued = True
        guard._unknown_mask = 3
        machine.install_opaque_dsp_guard(guard)
        return machine, guard
    return make


@pytest.mark.parametrize('thumb,opcode,address', [
    (False, 0xE5D01000, 0xBB428),   # LDRB r1,[r0]
    (False, 0xE1D010B0, 0xBB428),   # LDRH r1,[r0]
    (False, 0xE5901000, 0xBB428),   # LDR r1,[r0]
    (False, 0xE5901000, 0xBB426),   # Unaligned word starts before the slot.
    (True, 0x7801, 0xBB429),       # Thumb LDRB r1,[r0]
    (True, 0x8801, 0xBB428),       # Thumb LDRH r1,[r0]
    (True, 0x6801, 0xBB426),       # Thumb word overlap.
])
def test_actual_cpu_reads_stop_before_unknown_bytes_enter_destination(make_machine, thumb, opcode, address):
    machine, guard = make_machine(struct.pack('<H' if thumb else '<I', opcode), thumb=thumb)
    machine.cpu.set_reg(0, address)
    machine.cpu.set_reg(1, 0xDEADBEEF)
    with pytest.raises(Trap, match='guest RAM read would consume'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(1) == 0xDEADBEEF and guard.unknown_byte_mask == 3


def test_real_multiple_register_load_cannot_consume_unknown_last_word(make_machine):
    # ARM LDMIA r0,{r0-r15}:64-byte architectural extent, without writeback.
    machine, guard = make_machine(struct.pack('<I', 0xE890FFFF))
    start = opaque.UNKNOWN_START - 60
    machine.write(start, bytes(range(64)))
    machine.cpu.set_reg(0, start)
    with pytest.raises(Trap, match='guest RAM read would consume'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(15) == CODE and guard.unknown_byte_mask == 3


@pytest.mark.parametrize('thumb,entry,code', [
    (False, 0xBB428, struct.pack('<I', 0xE3A01001)),
    (True, 0xBB428, struct.pack('<H', 0x2101)),
    # Thumb BL is four bytes and begins before the unknown second halfword.
    (True, 0xBB426, struct.pack('<2H', 0xF000, 0xF800)),
])
def test_cpu_fetch_overlap_stops_before_the_unknown_instruction_executes(make_machine, thumb, entry, code):
    machine, guard = make_machine()
    machine.write(entry, code)
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3 | (0x20 if thumb else 0))
    machine.cpu.set_reg(15, entry | int(thumb))
    machine.cpu.set_reg(1, 0xDEADBEEF)
    machine.cpu.set_reg(14, 0x12345678)
    with pytest.raises(Trap, match='instruction fetch would consume'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(1) == 0xDEADBEEF and guard.unknown_byte_mask == 3
    assert machine.cpu.reg(14) == 0x12345678 and machine.cpu.reg(15) == entry


def test_cpu_byte_stores_release_only_the_written_lane_and_then_allow_known_reads(make_machine):
    # STRB r1,[r0]; LDRB r2,[r0].
    machine, guard = make_machine(struct.pack('<2I', 0xE5C01000, 0xE5D02000))
    machine.cpu.set_reg(0, opaque.UNKNOWN_START)
    machine.cpu.set_reg(1, 0xA5)
    assert machine.run(1, quantum=2) == 'budget_exhausted'
    assert guard.unknown_byte_mask == 2 and machine.cpu.reg(2) == 0xA5
    assert machine.read(opaque.UNKNOWN_START, 1) == b'\xA5'
    with pytest.raises(Trap):
        machine.read(opaque.UNKNOWN_START, 2)
    machine.cpu.set_reg(15, CODE)
    machine.cpu.set_reg(0, opaque.UNKNOWN_START + 1)
    machine.cpu.set_reg(1, 0x5A)
    assert machine.run(1, quantum=2) == 'budget_exhausted'
    assert guard.unknown_byte_mask == 0 and machine.cpu.reg(2) == 0x5A
    assert machine.read(opaque.UNKNOWN_START, 2) == b'\xA5\x5A'


def test_real_word_store_beginning_before_slot_replaces_both_unknown_bytes(make_machine):
    machine, guard = make_machine(struct.pack('<I', 0xE5801000))  # STR r1,[r0]
    machine.cpu.set_reg(0, opaque.UNKNOWN_START - 2)
    machine.cpu.set_reg(1, 0x12345678)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert guard.unknown_byte_mask == 0
    assert machine.read(opaque.UNKNOWN_START, 2) == b'\x34\x12'


def test_host_functional_reads_stop_and_named_diagnostics_can_inspect(make_machine):
    machine, guard = make_machine()
    with pytest.raises(Trap, match='functional device/model read'):
        machine.read(opaque.UNKNOWN_START - 1, 4)
    assert machine.diagnostic_memory_read(opaque.UNKNOWN_START, 2) == b'\x34\x12'
    assert guard.unknown_byte_mask == 3
    assert machine.read(opaque.UNKNOWN_START, 0) == b''
    with pytest.raises(ValueError, match='already installed'):
        machine.install_opaque_dsp_guard(guard)


def make_tail(make_machine):
    image = bytearray(0x400000)
    # Independently authored Thumb fixture: store, stack adjustment, return,
    # two immediate clobbers and harmless MOV r8,r8 instructions.
    struct.pack_into('<3H', image, 0x1976A8, 0x8020, 0xB005, 0xBDF0)
    struct.pack_into('<4H', image, 0x19800E, 0x2101, 0x2001, 0x46C0, 0x46C0)
    machine, guard = make_machine(image=image, entry=opaque.STORE_PC, thumb=True)
    machine.write(0x40001014, struct.pack('<5I', 1, 2, 3, 4, 0x0819800F))
    machine.cpu.set_reg(0, 0)
    machine.cpu.set_reg(4, opaque.UNKNOWN_START)
    machine.cpu.set_reg(13, 0x40001000)
    guard._next_step = 0
    machine.arm_opaque_sequence()
    return machine, guard


def test_initial_store_is_observed_once_without_clearing_unknown_mask_and_gate_disarms(make_machine):
    machine, guard = make_tail(make_machine)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert guard.sequence_pending and guard._stored and guard.unknown_byte_mask == 3
    assert machine.run(1, quantum=5) == 'budget_exhausted'
    assert not guard.sequence_pending and guard.unknown_byte_mask == 3
    assert machine._opaque_sequence_write_hook is None
    assert machine.cpu.reg(0) == machine.cpu.reg(1) == 1
    with pytest.raises(Trap):
        machine.read(opaque.UNKNOWN_START, 2)


def test_pending_sequence_catches_irq_vector_divergence_before_register_clobber(make_machine):
    machine, guard = make_tail(make_machine)
    machine.run(1, quantum=1)
    machine.cpu.set_reg(15, 0x18)
    with pytest.raises(Trap, match='tail diverged'):
        machine.run(1, quantum=1)
    assert guard.sequence_pending and guard.unknown_byte_mask == 3


def test_temporary_global_store_guard_rejects_an_initial_store_to_unrelated_ram(make_machine):
    machine, guard = make_tail(make_machine)
    machine.cpu.set_reg(4, 0x40002000)
    with pytest.raises(Trap, match='unexpected write before'):
        machine.run(1, quantum=1)
    assert not guard._stored and guard.unknown_byte_mask == 3
