"""Write-only native BSI/BPI timing programming creates no radio response."""
import os
import struct

import pytest

from ot208.tdma_clock import BASE, OFFCHIP_POSITION_OFFSETS, PASSIVE_BDL_POSITION_OFFSETS, TDMAClock
from phoneemu.errors import Trap


class Clock:
    now = 0

    def __call__(self):
        return self.now


@pytest.mark.parametrize('timed', [False, True])
@pytest.mark.parametrize('offset', sorted(OFFCHIP_POSITION_OFFSETS))
def test_offchip_ports_retain_raw_halfwords_and_bias_without_readback_or_event(timed, offset):
    clock, events, irq = Clock(), [], []
    tdma = TDMAClock(clock, timed_events=timed,
        on_event=events.append if timed else None,
        on_irq=(lambda *args: irq.append(args)) if timed else None)
    tdma.write(BASE + 0x174, 2, 256)
    tdma.write(BASE + offset, 2, 0xFF1E)
    assert tdma.offchip_event_programming[offset] == dict(
        raw_halfword=0xFF1E, register_bias=256, programmed_position=30)
    tdma.write(BASE + 0x174, 2, 880)
    record = tdma.snapshot()['offchip_event_programming'][BASE + offset]
    assert record == dict(raw_halfword=0xFF1E, register_bias=256, programmed_position=30)
    record['raw_halfword'] = 0
    assert tdma.offchip_event_programming[offset]['raw_halfword'] == 0xFF1E
    for port in OFFCHIP_POSITION_OFFSETS:
        with pytest.raises(Trap, match='readback is UNKNOWN'):
            tdma.read(BASE + port, 2)
    clock.now = 5000 * 32 * 3
    tdma.advance()
    assert not irq
    assert all(event['kind'] == 'event_validation_copy' for event in events)
    assert 'RF results unsupported' in tdma.snapshot()['offchip_event_programming_scope']
    if timed:
        assert tdma.event_counts == dict(ctirq1=0, ctirq2=0, afc0=0, afc1=0)
        assert tdma.dtirq_request_counts == dict(asserted=0, withdrawn=0)
        assert tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)


@pytest.mark.parametrize('offset', sorted(OFFCHIP_POSITION_OFFSETS))
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0, None])
def test_offchip_positions_preserve_exact_halfword_width_before_any_mutation(offset, width):
    clock = Clock()
    tdma = TDMAClock(clock)
    clock.now = 99
    for operation in (lambda: tdma.read(BASE + offset, width),
                      lambda: tdma.write(BASE + offset, width, 0)):
        with pytest.raises(Trap, match='access width'):
            operation()
    assert tdma.last_instruction == 0 and not tdma.offchip_event_programming


@pytest.mark.parametrize('value', [-1, 0x10000, True, None, 0.0, 0x4000, 0xDFFF, 0xFF1E])
def test_offchip_invalid_or_underflowing_input_is_diagnostic_before_mutation(value):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 99
    with pytest.raises(Trap, match='off-chip position programming'):
        tdma.write(BASE + 0xB0, 2, value)
    assert tdma.last_instruction == 0 and not tdma.offchip_event_programming


def test_offchip_overflow_and_copy_collision_are_diagnostic_before_mutation():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0x174, 2, 0x3FFF)
    clock.now = 99
    with pytest.raises(Trap, match='wrapping/underflow'):
        tdma.write(BASE + 0xB0, 2, 1)
    assert tdma.last_instruction == 0 and not tdma.offchip_event_programming
    clock.now = 0
    tdma.write(BASE + 0x174, 2, 256)
    tdma.write(BASE + 0xC, 2, 4939)
    clock.now = 99
    with pytest.raises(Trap, match='validation-copy collision'):
        tdma.write(BASE + 0xB0, 2, 4940 - 256)
    assert tdma.last_instruction == 0 and not tdma.offchip_event_programming


@pytest.mark.parametrize('offset', [0xE0, 0xEC, 0x140, 0x1D8, 0x1EC])
def test_unreached_offchip_positions_stay_diagnostic(offset):
    tdma = TDMAClock(Clock(), timed_events=True)
    with pytest.raises(Trap, match='Unknown essential TDMA'):
        tdma.write(BASE + offset, 2, 0)


@pytest.mark.parametrize('offset', [0x158, 0x15C, 0x160, 0x164, 0x168])
def test_offchip_activation_is_not_silently_accepted_by_position_owner(offset):
    tdma = TDMAClock(Clock(), timed_events=True)
    tdma.write(BASE + 0xB0, 2, 30)
    with pytest.raises(Trap, match='Unknown essential TDMA'):
        tdma.write(BASE + offset, 2, 1)
    assert not tdma.recent_events and tdma.event_enable == 0


@pytest.mark.parametrize('timed', [False, True])
@pytest.mark.parametrize('offset', sorted(PASSIVE_BDL_POSITION_OFFSETS))
def test_passive_receive_positions_do_not_extend_timed_bdl0(timed, offset):
    clock, events, irq = Clock(), [], []
    tdma = TDMAClock(clock, timed_events=timed,
        on_event=events.append if timed else None,
        on_irq=(lambda *args: irq.append(args)) if timed else None)
    tdma.write(BASE + 0x174, 2, 1762)
    tdma.write(BASE + offset, 2, 0xFFD0)
    assert tdma.passive_receive_event_programming[offset] == dict(
        raw_halfword=0xFFD0, register_bias=1762, programmed_position=1714)
    assert not tdma.offchip_event_programming
    if timed:
        assert not tdma.bdl_event_positions and not tdma.active_bdl_positions
        for enable in (0x80, 0x100, 0x200):
            with pytest.raises(Trap, match='other RX'):
                tdma.write(BASE + 0x150, 2, enable)
        assert tdma.event_enable == 0
    with pytest.raises(Trap, match='passive receive position read.*UNKNOWN'):
        tdma.read(BASE + offset, 2)
    row = tdma.snapshot()['passive_receive_event_programming'][BASE + offset]
    row['raw_halfword'] = 0
    assert tdma.passive_receive_event_programming[offset]['raw_halfword'] == 0xFFD0
    clock.now = 5000 * 32 * 3
    tdma.advance()
    assert not irq
    assert all(event['kind'] == 'event_validation_copy' for event in events)
    if timed:
        assert tdma.bdl_event_counts == dict(on=0, off=0, rxwin=0)


@pytest.mark.parametrize('offset', sorted(PASSIVE_BDL_POSITION_OFFSETS))
@pytest.mark.parametrize('width', [1, 4])
def test_passive_receive_wrong_width_rejected_before_mutation(offset, width):
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    clock.now = 99
    with pytest.raises(Trap, match='access width'):
        tdma.write(BASE + offset, width, 0)
    assert tdma.last_instruction == 0 and not tdma.passive_receive_event_programming


def test_offchip_held_upgrade_has_no_defaults_history_replay_or_state_reset():
    clock = Clock()
    tdma = TDMAClock(clock, timed_events=True)
    tdma.write(BASE + 0x174, 2, 256)
    del tdma.offchip_event_programming
    clock.now = 99
    tdma.initialize_offchip_event_programming()
    assert tdma.offchip_event_programming == {}
    assert tdma.last_instruction == 0 and tdma.register_bias == 256
    assert not tdma.recent_events and tdma.validation_count == 0
    assert tdma.passive_receive_event_programming == {}
    clock.now = 0
    tdma.write(BASE + 0xB0, 2, 0xFF1E)
    before = dict(tdma.offchip_event_programming)
    clock.now = 100
    tdma.initialize_offchip_event_programming()
    assert tdma.offchip_event_programming == before and tdma.last_instruction == 0
    clock.now = 0
    tdma.write(BASE + 0x38, 2, 0xFFD0)
    receive_before = dict(tdma.passive_receive_event_programming)
    tdma.initialize_offchip_event_programming()
    assert tdma.passive_receive_event_programming == receive_before


def test_offchip_programming_does_not_change_existing_timed_chronology():
    clock, reference_clock = Clock(), Clock()
    tdma = TDMAClock(clock, instructions_per_qbit=4, timed_events=True)
    reference = TDMAClock(reference_clock, instructions_per_qbit=4, timed_events=True)
    for model in (tdma, reference):
        model.write(BASE + 0xC, 2, 4939)
        model.write(BASE + 0x10, 2, 2)
        model.write(BASE + 0x150, 2, 1)
    for now, raw in ((100, 30), (4941 * 4, 100), (5002 * 4, 200), (10003 * 4, 300)):
        clock.now = reference_clock.now = now
        tdma.write(BASE + 0xB0, 2, raw)
        reference.advance()
        actual, expected = tdma.snapshot(), reference.snapshot()
        actual.pop('offchip_event_programming')
        expected.pop('offchip_event_programming')
        assert actual == expected
        assert tdma.instructions_until_event() == reference.instructions_until_event()


@pytest.mark.parametrize('group', range(4))
def test_external_native_receive_setup_retains_all_ten_stores_without_hardware_reads_or_results(group):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_R3
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    sp = 0x40005BAC
    # Independent MCU stack/register context; payloads and destination tables
    # are loaded by unchanged native instructions from the external image.
    for offset in range(0x3C, 0x60, 4):
        source = 0x0826DD26 + (offset - 0x3C) // 2
        cpu.mem_write(sp + offset, struct.pack('<I', source))
    cpu.reg_write(UC_ARM_REG_SP, sp)
    # The current native row selects slots0..3 and timing indices0,2,4,6.
    row = image[0x26E924:0x26E92E]
    assert row == bytes((0, 1, 2, 3, 0, 2, 4, 6, 9, 99))
    bias = struct.unpack_from('<H', image, 0x26DD16 + 2 * row[group + 4])[0]
    assert bias == (256, 1762, 3012, 4676)[group]
    cpu.reg_write(UC_ARM_REG_R0, bias)
    cpu.reg_write(UC_ARM_REG_R2, 0x0826E988 + 28 * group)
    cpu.reg_write(UC_ARM_REG_R3, 0x0826E9F8 + 12 * group)
    tdma, writes, reads = TDMAClock(Clock(), timed_events=True), [], []
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        tdma.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x080EDF63, 0x080EDFD4, count=100)
    raw = struct.unpack_from('<10H', image, 0x26DD24)
    targets = (*struct.unpack_from('<7I', image, 0x26E988 + 28 * group),
               *struct.unpack_from('<3I', image, 0x26E9F8 + 12 * group))
    expected_offsets = (
        (0xB0, 0x100, 0x104, 0x108, 0xB4, 0x10C, 0x1DC, 0xD0, 0x30, 0x34),
        (0xB8, 0x110, 0x114, 0x118, 0xBC, 0x11C, 0x1E0, 0xD4, 0x38, 0x3C),
        (0xC0, 0x120, 0x124, 0x128, 0xC4, 0x12C, 0x1E4, 0xD8, 0x40, 0x44),
        (0xC8, 0x130, 0x134, 0x138, 0xCC, 0x13C, 0x1E8, 0xDC, 0x48, 0x4C))[group]
    assert targets == tuple(BASE + offset for offset in expected_offsets)
    pcs = (0x080EDF72, 0x080EDF7C, 0x080EDF86, 0x080EDF90, 0x080EDF9A,
           0x080EDFA8, 0x080EDFB2, 0x080EDFBA, 0x080EDFC4, 0x080EDFCE)
    assert writes == [(0x080EDF6C, BASE + 0x174, 2, bias),
                      *[(pc, target, 2, value) for pc, target, value in zip(pcs, targets, raw)],
                      (0x080EDFD2, BASE + 0x174, 2, 0)]
    assert not reads and cpu.reg_read(UC_ARM_REG_PC) == 0x080EDFD4
    assert [tdma.offchip_event_programming[target - BASE]['programmed_position']
            for target in targets[:8]] == [bias + value for value in (-226, -243, -25, 0, 256, 262, 263, -84)]
    if group == 0:
        assert tdma.bdl_event_positions == {0x30: 208, 0x34: 512}
        assert not tdma.passive_receive_event_programming
    else:
        assert not tdma.bdl_event_positions
        assert tdma.passive_receive_event_programming == {
            expected_offsets[8]: dict(raw_halfword=0xFFD0, register_bias=bias, programmed_position=bias - 48),
            expected_offsets[9]: dict(raw_halfword=0x100, register_bias=bias, programmed_position=bias + 256)}
    assert tdma.register_bias == 0 and tdma.event_enable == 0
    assert not tdma.recent_events and not tdma.active_bdl_positions
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
