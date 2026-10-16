"""Controlled missing-library contracts; manually entered fixtures are not boot evidence."""
from collections import deque
from copy import deepcopy
from dataclasses import replace
import json
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from ot756.machine import COPY_RANGES, MAIN_RAM_END, OT756Machine
from ot756.flash import BASE as NOR_BASE, BANK_SIZE, NorFlash, SECTOR_SIZE
from ot756.profile import OT756Profile
from ot756.rom_library import NOR_SOURCE_READ_WIDTH, POLICY, ZERO_COPY_CALLER
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


# Independent original BL return addresses, verified against the external image.
CALLS = {
    'copy8': (0x10E8E, 0x0400E769, 0x03B296DB, 0x00010E8D),
    'fill8': (0x10E9A, 0x0400EC11, 0x03B42297, 0x00010E99),
    'move16': (0x10EA6, 0x0400ECE1, 0x03B7EB09, 0x00010EA5),
}
DESTINATION, SOURCE, STACK = 0x50000, 0x50100, 0x2A34


@pytest.fixture
def controlled_library(firmware, tmp_path):
    """Install original copy bytes explicitly, without executing reset or an RTOS."""
    machine = OT756Machine(firmware, output=tmp_path, fresh=True, read_only=True)
    machine.remap()
    for destination, source, size in COPY_RANGES:
        machine.memory.write_code(destination, machine.firmware.data[source:source + size])
    machine.write(DESTINATION - 8, b'G' * 0x200)
    machine.write(SOURCE, bytes(range(64)))
    # Distinct non-current banked SP/LR/SPSR values make accidental bank changes visible.
    for mode in (0x11, 0x12, 0x17, 0x1B):
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000020 | mode)
        machine.cpu.set_reg(13, 0x40000 + 0x100 * mode)
        machine.cpu.set_reg(14, 0x03001001 + 0x100 * mode)
        machine.uc.reg_write(UC_ARM_REG_SPSR, 0xA0000013 + mode)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    return machine


def enter(machine, operation='fill8', destination=DESTINATION, source=0xA5, count=7):
    site, target, caller_return, low_pointer = CALLS[operation]
    for register in range(4, 12):
        machine.cpu.set_reg(register, 0x12340000 + register)
    for register, value in enumerate((destination, source, count, target)):
        machine.cpu.set_reg(register, value)
    machine.cpu.set_reg(12, low_pointer)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, caller_return)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    machine.cpu.branch(site | 1)
    return site


def architectural_state(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def assert_success_preserves_call_state(machine, site):
    before = architectural_state(machine)
    counters = machine.rom_library.summary()
    prepared = machine.rom_library.prepare(site, 2)
    assert prepared is not None
    assert architectural_state(machine) == before
    assert machine.rom_library.summary() == counters
    machine.rom_library.apply(prepared)
    expected = deepcopy(before)
    expected['shared'][0] = 0
    expected['pc'] = machine.cpu.reg(14) & ~1
    assert architectural_state(machine) == expected
    assert machine.rom_library.calls == counters['calls'] + 1
    assert machine.rom_library.history[-1]['status'] == 0
    return prepared


@pytest.mark.parametrize('byte', [0, 7, 0x80, 0xFF])
def test_fill8_writes_exact_byte_count_and_returns_native_zero_status(controlled_library, byte):
    machine = controlled_library
    site = enter(machine, source=byte, count=7)
    assert_success_preserves_call_state(machine, site)
    assert machine.read(DESTINATION - 1, 9) == b'G' + bytes([byte]) * 7 + b'G'
    assert machine.rom_library.bytes_written == 7


def test_copy8_preserves_source_and_boundary_bytes(controlled_library):
    machine = controlled_library
    original = machine.read(SOURCE, 13)
    site = enter(machine, 'copy8', source=SOURCE, count=13)
    assert_success_preserves_call_state(machine, site)
    assert machine.read(DESTINATION - 1, 15) == b'G' + original + b'G'
    assert machine.read(SOURCE, 13) == original
    assert machine.rom_library.bytes_written == 13


def test_copy8_can_read_confirmed_original_rom_without_writing_it(controlled_library):
    machine = controlled_library
    original = machine.read(0x03B00000, 11)
    site = enter(machine, 'copy8', source=0x03B00000, count=11)
    assert_success_preserves_call_state(machine, site)
    assert machine.read(DESTINATION, 11) == original
    assert machine.read(0x03B00000, 11) == original


@pytest.mark.parametrize('destination,source', [(DESTINATION + 2, DESTINATION),
                                              (DESTINATION, DESTINATION + 2)])
def test_move16_counts_halfwords_and_preserves_overlapped_original_source(
        controlled_library, destination, source):
    machine = controlled_library
    initial = bytes(range(24))
    machine.write(DESTINATION, initial)
    expected = bytearray(initial)
    offset = source - DESTINATION
    expected[destination - DESTINATION:destination - DESTINATION + 12] = initial[offset:offset + 12]
    site = enter(machine, 'move16', destination=destination, source=source, count=6)
    assert_success_preserves_call_state(machine, site)
    assert machine.read(DESTINATION, len(initial)) == expected
    assert machine.rom_library.bytes_written == 12


def test_completed_host_copy_invalidates_previously_translated_ram(controlled_library):
    machine = controlled_library
    machine.memory.write_code(DESTINATION, bytes.fromhex('0120fee7'))
    machine.memory.write_code(SOURCE, bytes.fromhex('0220fee7'))
    machine.cpu.branch(DESTINATION | 1)
    machine.cpu.run(1)
    assert machine.cpu.reg(0) == 1
    site = enter(machine, 'copy8', source=SOURCE, count=4)
    assert_success_preserves_call_state(machine, site)
    machine.cpu.branch(DESTINATION | 1)
    machine.cpu.run(1)
    assert machine.cpu.reg(0) == 2


def test_machine_applies_prepared_operation_after_cpu_yields_and_clears_pending(controlled_library):
    machine = controlled_library
    enter(machine, source=0x7F, count=5)
    before = architectural_state(machine)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.pending is None and machine.rom_library.calls == 1
    assert machine.read(DESTINATION, 5) == b'\x7F' * 5
    expected = deepcopy(before)
    expected['shared'][0] = 0
    expected['pc'] = 0x03B42296
    assert architectural_state(machine) == expected


@pytest.mark.parametrize('corruption', [
    'width', 'arm-state', 'irq-mode', 'pc', 'target', 'lifetime', 'copied-pool',
    'original-bridge', 'original-caller', 'unrelated-caller', 'even-return',
    'unaligned-stack', 'device-stack', 'padding-stack', 'foreign-image',
    'rom-destination', 'device-destination', 'padding-destination', 'wrapped-destination',
    'copied-code-destination', 'stack-destination', 'wide-fill', 'zero-count',
])
def test_prepare_guard_failures_do_not_mutate_memory_cpu_bus_or_owned_state(
        controlled_library, corruption):
    machine = controlled_library
    site = enter(machine)
    width = 2
    if corruption == 'width': width = 4
    elif corruption == 'arm-state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000013)
    elif corruption == 'irq-mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000032)
    elif corruption == 'pc': machine.cpu.branch((site + 2) | 1)
    elif corruption == 'target': machine.cpu.set_reg(3, 0x0400ECE1)
    elif corruption == 'lifetime': machine.remapped = False
    elif corruption == 'copied-pool': machine.write(0x10EB8, bytes(4))
    elif corruption == 'original-bridge': machine.write(0x03AEEF50, bytes(2))
    elif corruption == 'original-caller': machine.write(0x03B42292, bytes(4))
    elif corruption == 'unrelated-caller': machine.cpu.set_reg(14, 0x03B42291)
    elif corruption == 'even-return': machine.cpu.set_reg(14, 0x03B42296)
    elif corruption == 'unaligned-stack': machine.cpu.set_reg(13, STACK + 1)
    elif corruption == 'device-stack': machine.cpu.set_reg(13, 0x0600D000)
    elif corruption == 'padding-stack': machine.cpu.set_reg(13, MAIN_RAM_END)
    elif corruption == 'foreign-image': machine.firmware = replace(machine.firmware, file_data=b'foreign')
    elif corruption == 'rom-destination': machine.cpu.set_reg(0, 0x03B00000)
    elif corruption == 'device-destination': machine.cpu.set_reg(0, 0x0600D000)
    elif corruption == 'padding-destination': machine.cpu.set_reg(0, MAIN_RAM_END - 3)
    elif corruption == 'wrapped-destination': machine.cpu.set_reg(0, 0xFFFFFFFE)
    elif corruption == 'copied-code-destination': machine.cpu.set_reg(0, 0x10E98)
    elif corruption == 'stack-destination': machine.cpu.set_reg(0, STACK)
    elif corruption == 'wide-fill': machine.cpu.set_reg(1, 256)
    elif corruption == 'zero-count': machine.cpu.set_reg(2, 0)
    before_cpu = architectural_state(machine)
    before_memory = [(r.base, machine.read(r.base, r.size)) for r in machine.memory.descriptors]
    before_library = deepcopy(machine.rom_library.summary())
    before_bus = list(machine.board.transactions)
    with pytest.raises(Trap, match='ROM HLE guard'):
        machine.rom_library.prepare(site, width)
    assert architectural_state(machine) == before_cpu
    assert [(base, machine.read(base, len(data))) for base, data in before_memory] == before_memory
    assert machine.rom_library.summary() == before_library
    assert list(machine.board.transactions) == before_bus


@pytest.mark.parametrize('operation,destination,source,count', [
    ('copy8', DESTINATION + 1, DESTINATION, 8),
    ('copy8', DESTINATION, DESTINATION, 8),
    ('copy8', DESTINATION, 0x0600D000, 8),
    ('copy8', DESTINATION, MAIN_RAM_END - 3, 8),
    ('move16', DESTINATION + 1, SOURCE, 4),
    ('move16', DESTINATION, SOURCE + 1, 4),
    ('move16', DESTINATION, SOURCE, 0x80000000),
])
def test_copy_contract_rejects_unproved_overlap_devices_alignment_and_count_wrap(
        controlled_library, operation, destination, source, count):
    machine = controlled_library
    site = enter(machine, operation, destination, source, count)
    before = architectural_state(machine)
    original = machine.read(DESTINATION - 8, 0x200)
    with pytest.raises(Trap, match='ROM HLE guard'):
        machine.rom_library.prepare(site, 2)
    assert machine.read(DESTINATION - 8, 0x200) == original
    assert architectural_state(machine) == before
    assert machine.rom_library.calls == 0 and not machine.board.transactions


@pytest.mark.parametrize('change', ['cpu', 'copied-code', 'payload', 'disabled'])
def test_apply_revalidates_prepared_transaction_before_any_write(controlled_library, change):
    machine = controlled_library
    site = enter(machine)
    prepared = machine.rom_library.prepare(site, 2)
    if change == 'cpu': machine.cpu.set_reg(2, 3)
    elif change == 'copied-code': machine.write(0x10EB8, bytes(4))
    elif change == 'payload': prepared['destination'] += 16
    else: machine.profile = replace(machine.profile, rom_library_hle=False)
    before = architectural_state(machine)
    original = machine.read(DESTINATION - 8, 0x200)
    with pytest.raises(Trap, match='ROM HLE guard'):
        machine.rom_library.apply(prepared)
    assert machine.read(DESTINATION - 8, 0x200) == original
    assert architectural_state(machine) == before
    assert machine.rom_library.calls == 0


def test_disabled_and_unrelated_entry_never_claim_a_library_transaction(controlled_library):
    machine = controlled_library
    site = enter(machine)
    assert machine.rom_library.prepare(site + 2, 2) is None
    machine.profile = replace(machine.profile, rom_library_hle=False)
    assert machine.rom_library.prepare(site, 2) is None
    assert machine.rom_library.summary()['enabled'] is False
    assert machine.rom_library.calls == 0


@pytest.mark.parametrize('invalid', [0, 1, None, 'true'])
def test_profile_requires_an_explicit_boolean_hle_selection(invalid):
    with pytest.raises(ValueError, match='rom_library_hle'):
        OT756Profile(rom_library_hle=invalid)


def test_bounded_history_and_counters_survive_repeated_completed_contracts(controlled_library):
    machine = controlled_library
    for _ in range(35):
        site = enter(machine, source=7, count=3)
        machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    machine.rom_library.validate_state()
    summary = machine.rom_library.summary()
    assert summary['policy'] == POLICY and summary['enabled'] is True
    assert summary['calls'] == 35 and summary['bytes_written'] == 105
    assert len(summary['history']) == 32
    assert all(row['count'] == row['size'] == 3 and row['status'] == 0 for row in summary['history'])


@pytest.mark.parametrize('field,value', [('calls', -1), ('calls', True),
    ('bytes_written', -1), ('bytes_written', True), ('history', []),
    ('history', deque(maxlen=31)), ('history', deque([{}], maxlen=32))])
def test_malformed_owned_library_state_is_rejected(controlled_library, field, value):
    library = controlled_library.rom_library
    setattr(library, field, value)
    with pytest.raises(ValueError, match='ROM HLE'):
        library.validate_state()


def test_state_roundtrip_retains_helper_ownership_and_rejects_foreign_policy(controlled_library, tmp_path):
    machine = controlled_library
    site = enter(machine, source=0x80, count=9)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    path = tmp_path / 'completed-library.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.rom_library.machine is restored
    assert restored.rom_library.summary() == machine.rom_library.summary()
    assert architectural_state(restored) == architectural_state(machine)
    assert restored.read(DESTINATION, 9) == b'\x80' * 9
    disabled = OT756Machine(machine.firmware.path, replace(machine.profile, rom_library_hle=False),
                            output=tmp_path / 'disabled', fresh=True)
    before = architectural_state(disabled)
    with pytest.raises(ValueError, match='different device'):
        load_state(disabled, path)
    assert architectural_state(disabled) == before and disabled.rom_library.calls == 0
    reset = restored.reset()
    assert reset.rom_library.machine is reset and reset.rom_library.calls == 0
    assert reset.profile.rom_library_hle is True and reset.cpu.reg(15) == 0


def test_inflight_library_transaction_cannot_be_saved(controlled_library, tmp_path):
    machine = controlled_library
    site = enter(machine)
    machine.pending = ('rom_hle', machine.rom_library.prepare(site, 2))
    path = tmp_path / 'unfinished.ppst'
    with pytest.raises(ValueError, match='unfinished'):
        save_state(machine, path)
    assert not path.exists() and machine.rom_library.calls == 0


def test_archive_cannot_rebind_library_ownership_before_replacing_live_session(controlled_library, tmp_path):
    machine = controlled_library
    path = tmp_path / 'valid-library.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    library = next(node for node in nodes if node.get('cls') == 'ot756.rom_library.RomLibrary')
    board_index = next(i for i, node in enumerate(nodes) if node.get('cls') == 'ot756.board.Board')
    library['attrs']['machine'] = {'ref': board_index}
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path / 'foreign-owner.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    before = architectural_state(machine), machine.read(DESTINATION, 32), machine.flash.snapshot()
    with pytest.raises(ValueError, match='ownership'):
        load_state(machine, bad)
    assert (architectural_state(machine), machine.read(DESTINATION, 32), machine.flash.snapshot()) == before


@pytest.mark.parametrize('corruption', ['status', 'operation', 'negative-destination',
    'wide-source', 'count-size', 'zero-size', 'return', 'missing-field', 'boolean-count'])
def test_malformed_record_with_valid_history_length_is_rejected(controlled_library, corruption):
    machine = controlled_library
    site = enter(machine, source=7, count=7)
    library = machine.rom_library
    library.apply(library.prepare(site, 2))
    assert library.calls == 1 and len(library.history) == 1
    record = library.history[0]
    if corruption == 'status': record['status'] = 1
    elif corruption == 'operation': record['operation'] = 'unknown'
    elif corruption == 'negative-destination': record['destination'] = -1
    elif corruption == 'wide-source': record['source'] = 1 << 32
    elif corruption == 'count-size': record['count'] += 1
    elif corruption == 'zero-size': record.update(count=0, size=0)
    elif corruption == 'return': record['return_address'] += 2
    elif corruption == 'missing-field': record.pop('status')
    else: record['count'] = True
    before = deepcopy(library.summary())
    with pytest.raises(ValueError, match='history record'):
        library.validate_state()
    assert library.summary() == before


@pytest.mark.parametrize('total', [6, 8])
def test_byte_accounting_rejects_totals_inconsistent_with_complete_history(controlled_library, total):
    machine = controlled_library
    site = enter(machine, source=7, count=7)
    library = machine.rom_library
    library.apply(library.prepare(site, 2))
    library.bytes_written = total
    with pytest.raises(ValueError, match='byte accounting'):
        library.validate_state()
    assert library.calls == 1 and library.bytes_written == total
    assert library.history[0]['size'] == 7


@pytest.mark.parametrize('operation', ['copy8', 'move16'])
@pytest.mark.parametrize('source', [NOR_BASE, NOR_BASE + 0x1FFF8,
                                  NOR_BASE + SECTOR_SIZE - 4, NOR_BASE + BANK_SIZE - 8])
def test_nor_array_source_uses_only_owned_virtual_byte_reads_without_storage_effects(
        controlled_library, monkeypatch, operation, source):
    """Controlled import fixture, not native execution of the missing helper."""
    machine, size = controlled_library, 8
    nor = machine.flash
    # A completed in-memory delta must be visible instead of raw device backing.
    sector = (source-NOR_BASE) // SECTOR_SIZE
    delta = bytearray(nor._baseline[sector*SECTOR_SIZE:(sector+1)*SECTOR_SIZE])
    offset = (source-NOR_BASE) % SECTOR_SIZE
    delta[offset:offset+min(size, SECTOR_SIZE-offset)] = b'\x6D' * min(size, SECTOR_SIZE-offset)
    nor.sectors[sector] = bytes(delta)
    expected = bytes(nor.read(source+index, 1) for index in range(size))
    before_nor = nor.snapshot()
    reads, original_read, original_machine_read = [], nor.read, machine.read

    def source_read(address, width):
        reads.append((address, width))
        return original_read(address, width)

    def ordinary_read(address, width):
        assert not NOR_BASE <= address < NOR_BASE+BANK_SIZE, 'NOR cannot use raw host MMIO backing'
        return original_machine_read(address, width)

    def forbidden(*args, **kwargs):
        pytest.fail('read-only import attempted a NOR write, completion or persistence')

    monkeypatch.setattr(nor, 'read', source_read)
    for method in ('write', 'advance', '_persist'):
        monkeypatch.setattr(nor, method, forbidden)
    monkeypatch.setattr(machine, 'read', ordinary_read)
    site = enter(machine, operation, source=source, count=size//2 if operation == 'move16' else size)
    prepared = assert_success_preserves_call_state(machine, site)
    assert prepared['source'] == source and prepared['size'] == size
    assert reads == [(source+index, 1) for index in range(size)]
    assert NOR_SOURCE_READ_WIDTH == 1
    assert machine.read(DESTINATION-1, size+2) == b'G' + expected + b'G'
    assert nor.snapshot() == before_nor and not nor.path.exists()
    assert machine.board.transactions == deque(maxlen=64)
    assert machine.rom_library.summary()['nor_source']['native_read_width'] == 'UNKNOWN'


def test_original_copied_nor_header_caller_is_validated_as_its_own_code_range(controlled_library):
    machine = controlled_library
    site = enter(machine, 'copy8', destination=0x29A4, source=0x0281FFF8, count=8)
    machine.cpu.set_reg(13, 0x2934)
    machine.cpu.set_reg(14, 0x13AAF)
    # Original low BL at13AAA derives from rawFD3006 in the verified scatter.
    assert machine.read(0x13AAA, 4) == machine.firmware.data[0xFD3006:0xFD300A]
    prepared = assert_success_preserves_call_state(machine, site)
    assert prepared['caller'] == 0x13AAA
    assert machine.read(0x29A4, 8) == machine.firmware.data[0x1FFF8:0x20000]


@pytest.mark.parametrize('source,count', [(NOR_BASE-1, 8), (NOR_BASE+BANK_SIZE-4, 8)])
def test_nor_source_must_fit_the_exact_array_extent(controlled_library, source, count):
    machine = controlled_library
    site = enter(machine, 'copy8', source=source, count=count)
    before = architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()
    with pytest.raises(Trap, match='ROM HLE guard'):
        machine.rom_library.prepare(site, 2)
    assert (architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()) == before
    assert machine.rom_library.calls == 0


def test_nor_exclusive_end_is_the_separate_ordinary_main_ram_source(controlled_library, monkeypatch):
    machine = controlled_library
    source = NOR_BASE+BANK_SIZE
    machine.write(source, b'RAMafter')

    def forbidden(*args, **kwargs):
        pytest.fail('ordinary RAM at the exclusive NOR end cannot become a NOR read')

    monkeypatch.setattr(machine.flash, 'read', forbidden)
    site = enter(machine, 'copy8', source=source, count=8)
    assert_success_preserves_call_state(machine, site)
    assert machine.read(DESTINATION, 8) == b'RAMafter'


def set_nor_blocker(machine, blocker):
    nor = machine.flash
    nor.read_only = False
    if blocker == 'status':
        nor.write(NOR_BASE, 2, 0x70)
    elif blocker in ('unlock-phase', 'erase-phase', 'program-phase'):
        nor.write(NOR_BASE, 2, {'unlock-phase': 0x60, 'erase-phase': 0x20,
                              'program-phase': 0x40}[blocker])
    elif blocker in ('program-pending', 'erase-pending', 'erase-suspended'):
        for value in (0x60, 0xD0, 0xFF):
            nor.write(NOR_BASE, 2, value)
        if blocker == 'program-pending':
            nor.write(NOR_BASE, 2, 0x40)
            nor.write(NOR_BASE, 2, 0)
        else:
            nor.write(NOR_BASE, 2, 0x20)
            nor.write(NOR_BASE, 2, 0xD0)
            if blocker == 'erase-suspended':
                nor.write(NOR_BASE, 2, 0xB0)
        nor.write(NOR_BASE, 2, 0xFF)
    elif blocker == 'phase-owner':
        nor.phase_address = NOR_BASE
    elif blocker == 'bus-write':
        machine.device_transaction = (nor, NOR_BASE, NOR_BASE+2)
    elif blocker == 'image':
        nor.firmware_sha256 = '0'*64
    elif blocker == 'baseline':
        nor._baseline = bytes([nor._baseline[0] ^ 1]) + nor._baseline[1:]
    elif blocker == 'owner':
        machine.flash = NorFlash(machine.firmware.data, read_only=True)
    else:
        machine.rom_library.nor = machine.board


@pytest.mark.parametrize('blocker', ['status', 'unlock-phase', 'erase-phase', 'program-phase',
    'program-pending', 'erase-pending', 'erase-suspended', 'phase-owner', 'bus-write',
    'image', 'baseline', 'owner', 'foreign-owner'])
def test_nor_source_never_bypasses_status_busy_suspended_or_foreign_ownership(
        controlled_library, blocker):
    machine = controlled_library
    site = enter(machine, 'copy8', source=NOR_BASE, count=8)
    set_nor_blocker(machine, blocker)
    before = architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()
    with pytest.raises(Trap, match='NOR source'):
        machine.rom_library.prepare(site, 2)
    assert (architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()) == before
    assert machine.rom_library.calls == 0
    assert machine.flash.path is None or not machine.flash.path.exists()


@pytest.mark.parametrize('blocker', ['status', 'program-phase', 'program-pending',
                                    'erase-suspended', 'bus-write', 'owner'])
def test_nor_ownership_and_array_phase_are_rechecked_after_cpu_yields(controlled_library, blocker):
    machine = controlled_library
    site = enter(machine, 'copy8', source=NOR_BASE, count=8)
    prepared = machine.rom_library.prepare(site, 2)
    set_nor_blocker(machine, blocker)
    before = architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()
    with pytest.raises(Trap, match='NOR source'):
        machine.rom_library.apply(prepared)
    assert (architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()) == before
    assert machine.rom_library.calls == 0


def test_nor_read_failure_cannot_publish_a_partial_destination_or_success(controlled_library, monkeypatch):
    machine = controlled_library
    site = enter(machine, 'copy8', source=NOR_BASE, count=8)
    prepared = machine.rom_library.prepare(site, 2)
    before = architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()
    original_read = machine.flash.read

    def interrupted_read(address, width):
        if address == NOR_BASE+3:
            raise Trap('controlled NOR source read failure')
        return original_read(address, width)

    monkeypatch.setattr(machine.flash, 'read', interrupted_read)
    with pytest.raises(Trap, match='controlled NOR source read failure'):
        machine.rom_library.apply(prepared)
    assert (architectural_state(machine), machine.read(DESTINATION, 16), machine.flash.snapshot()) == before
    assert machine.rom_library.calls == 0


def test_nor_source_history_and_exact_owner_roundtrip_without_persistence(controlled_library, tmp_path):
    machine = controlled_library
    site = enter(machine, 'copy8', source=NOR_BASE+0x1FFF8, count=8)
    assert_success_preserves_call_state(machine, site)
    path = tmp_path / 'nor-array-import.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.rom_library.nor is restored.flash
    assert restored.rom_library.nor is not machine.flash
    assert restored.rom_library.summary() == machine.rom_library.summary()
    assert restored.flash.snapshot() == machine.flash.snapshot()
    assert not restored.flash.path.exists()
    restored.rom_library.nor = machine.flash
    with pytest.raises(ValueError, match='NOR ownership'):
        restored.rom_library.validate_state()


def enter_zero_sentinel(machine, destination=0x030025D0):
    """Controlled original table-growth ABI; no allocation or boot claim."""
    site = enter(machine, 'copy8', destination=destination, source=0xFFFFFFFF, count=0)
    machine.cpu.set_reg(13, 0x291C)
    machine.cpu.set_reg(14, ZERO_COPY_CALLER+5)
    machine.cpu.set_reg(4, 0x03042E58)
    machine.write(0x03042E58, b'\xFF\xFF\xFF\xFF\x00\x00')
    machine.w32(0x2920, destination)
    return site


def test_original_zero_record_copy_is_a_guarded_noop_without_data_or_cache_access(
        controlled_library, monkeypatch):
    machine = controlled_library
    site = enter_zero_sentinel(machine)
    destination = machine.cpu.reg(0)
    before_cpu, before_flash = architectural_state(machine), machine.flash.snapshot()
    before_ram = [(region.base, machine.read(region.base, region.size))
                  for region in machine.memory.descriptors if 'w' in region.permissions]
    original_read = machine.read

    def guarded_read(address, size):
        assert size > 0, 'zero-length reads are not transactions'
        assert address not in (0xFFFFFFFF, destination), 'no-op cannot access source/destination data'
        return original_read(address, size)

    def forbidden(*args, **kwargs):
        pytest.fail('zero-record import touched destination, NOR or translated-code caches')

    monkeypatch.setattr(machine, 'read', guarded_read)
    monkeypatch.setattr(machine.memory, 'write', forbidden)
    monkeypatch.setattr(machine.memory, 'write_code', forbidden)
    for name in ('read', 'write', 'advance', '_persist'):
        monkeypatch.setattr(machine.flash, name, forbidden)
    prepared = machine.rom_library.prepare(site, 2)
    assert prepared['size'] == prepared['count'] == 0
    machine.rom_library.apply(prepared)
    expected = deepcopy(before_cpu)
    expected['shared'][0] = 0
    expected['pc'] = ZERO_COPY_CALLER+4
    assert architectural_state(machine) == expected
    assert [(base, original_read(base, len(data))) for base, data in before_ram] == before_ram
    assert machine.flash.snapshot() == before_flash and not machine.flash.path.exists()
    assert machine.rom_library.calls == 1 and machine.rom_library.bytes_written == 0
    assert machine.rom_library.history[-1]['size'] == 0
    machine.rom_library.validate_state()


@pytest.mark.parametrize('corruption', ['caller', 'source', 'operation', 'original-routine',
    'record-alignment', 'record-extent', 'record-pointer', 'record-count', 'frame',
    'stack-extent', 'destination-extent', 'destination-code', 'destination-stack'])
def test_zero_sentinel_noop_rejects_every_unowned_caller_record_frame_and_extent(
        controlled_library, corruption):
    machine = controlled_library
    site = enter_zero_sentinel(machine)
    if corruption == 'caller': machine.cpu.set_reg(14, CALLS['copy8'][2])
    elif corruption == 'source': machine.cpu.set_reg(1, SOURCE)
    elif corruption == 'operation':
        site = CALLS['move16'][0]
        machine.cpu.set_reg(3, CALLS['move16'][1])
        machine.cpu.set_reg(14, CALLS['move16'][2])
        machine.cpu.branch(site | 1)
    elif corruption == 'original-routine': machine.write(0x03B72978, bytes(2))
    elif corruption == 'record-alignment': machine.cpu.set_reg(4, 0x03042E59)
    elif corruption == 'record-extent': machine.cpu.set_reg(4, MAIN_RAM_END-4)
    elif corruption == 'record-pointer': machine.w32(0x03042E58, SOURCE)
    elif corruption == 'record-count': machine.write(0x03042E5C, b'\x01\x00')
    elif corruption == 'frame': machine.w32(0x2920, 0x030025D4)
    elif corruption == 'stack-extent': machine.cpu.set_reg(13, MAIN_RAM_END-4)
    else:
        destination = {'destination-extent': MAIN_RAM_END, 'destination-code': 0x10E8C,
                       'destination-stack': 0x291C}[corruption]
        machine.cpu.set_reg(0, destination)
        machine.w32(0x2920, destination)
    before = architectural_state(machine), machine.flash.snapshot(), machine.read(0x030025D0, 8)
    with pytest.raises(Trap, match='ROM HLE guard'):
        machine.rom_library.prepare(site, 2)
    assert (architectural_state(machine), machine.flash.snapshot(), machine.read(0x030025D0, 8)) == before
    assert machine.rom_library.calls == 0


def test_zero_sentinel_frame_is_revalidated_before_returning_success(controlled_library):
    machine = controlled_library
    site = enter_zero_sentinel(machine)
    prepared = machine.rom_library.prepare(site, 2)
    machine.w32(0x2920, 0x030025D4)
    before = architectural_state(machine)
    with pytest.raises(Trap, match='zero-copy native record/frame ownership'):
        machine.rom_library.apply(prepared)
    assert architectural_state(machine) == before and machine.rom_library.calls == 0


@pytest.mark.parametrize('corruption', ['caller', 'source', 'operation', 'size-count'])
def test_zero_history_is_authorized_only_for_the_original_sentinel_context(controlled_library, corruption):
    machine = controlled_library
    site = enter_zero_sentinel(machine)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    row = machine.rom_library.history[-1]
    if corruption == 'caller':
        row['caller'] = 0x03B296D6
        row['return_address'] = row['caller']+4
    elif corruption == 'source': row['source'] = SOURCE
    elif corruption == 'operation': row['operation'] = 'move16'
    else: row['count'] = 1
    with pytest.raises(ValueError, match='history record'):
        machine.rom_library.validate_state()


def test_zero_sentinel_history_survives_save_load_without_owning_future_record_contents(
        controlled_library, tmp_path):
    machine = controlled_library
    site = enter_zero_sentinel(machine)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    # The native caller subsequently publishes the allocation. Historical state
    # must not demand that its old pointer/count remain immutable thereafter.
    machine.w32(0x03042E58, 0x030025D0)
    machine.write(0x03042E5C, b'\x01\x00')
    path = tmp_path/'zero-sentinel.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.rom_library.summary() == machine.rom_library.summary()
    assert restored.rom_library.bytes_written == 0 and restored.rom_library.calls == 1
    assert restored.rom_library.history[-1]['caller'] == ZERO_COPY_CALLER
