"""Independent state-machine checks for native OT-208 interrupt registers."""
import os

import pytest

from ot208.interrupts import InterruptController
from phoneemu.errors import Trap


BASE = 0x80020000


def test_masked_request_is_retained_then_claimed_until_matching_ack():
    irq = InterruptController()
    assert irq.read(BASE + 0x1C, 4) == 0xFFFFFFFF
    assert irq.read(BASE + 0x40, 4) == 0x100
    irq.request(5)
    assert irq.pending == 1 << 5 and not irq.can_deliver
    irq.write(BASE + 0x20, 4, 1 << 5)
    assert irq.can_deliver
    assert irq.read(BASE + 0x40, 4) == 5
    assert irq.active == 5 and irq.pending == 0 and not irq.can_deliver
    assert irq.read(BASE + 0x40, 4) == 5
    irq.write(BASE + 0x44, 4, 5)
    assert irq.active is None and not irq.can_deliver
    assert irq.read(BASE + 0x40, 4) == 0x100


def test_set_clear_and_full_mask_restore_use_exact_bit_semantics():
    irq = InterruptController(reset_mask=0)
    irq.request(31)
    saved = irq.read(BASE + 0x1C, 4)
    irq.write(BASE + 0x1C, 4, 0xFFFFFFFF)
    assert not irq.can_deliver
    irq.write(BASE + 0x20, 4, 1 << 31)
    assert irq.mask == 0x7FFFFFFF and irq.can_deliver
    irq.write(BASE + 0x24, 4, 1 << 31)
    assert irq.mask == 0xFFFFFFFF and not irq.can_deliver
    irq.write(BASE + 0x1C, 4, saved)
    assert irq.mask == 0 and irq.can_deliver


def test_bitmap_eoi_releases_only_selected_active_line_and_clears_selected_pulses():
    irq = InterruptController(reset_mask=0)
    irq.request(3)
    assert irq.read(BASE + 0x40, 4) == 3
    irq.request(3)
    irq.request(4)
    assert irq.pending == (1 << 3 | 1 << 4)
    irq.write(BASE + 0x2C, 4, 1 << 4)
    assert irq.active == 3 and irq.pending == 1 << 3
    irq.write(BASE + 0x44, 4, 3)
    assert irq.active is None and irq.pending == 0
    assert not irq.can_deliver and irq.read(BASE + 0x40, 4) == 0x100
    irq.write(BASE + 0x2C, 4, 0xFFFFFFFF)
    assert irq.active is None and irq.read(BASE + 0x40, 4) == 0x100
    assert not irq.can_deliver


def test_virtual_tie_break_order_is_overrideable_and_does_not_reenter_active_handler():
    irq = InterruptController(reset_mask=0, priority_order=reversed(range(32)))
    irq.request(2)
    irq.request(7)
    assert irq.read(BASE + 0x40, 4) == 7
    irq.request(31)
    assert not irq.can_deliver and irq.read(BASE + 0x40, 4) == 7
    irq.write(BASE + 0x44, 4, 7)
    assert irq.can_deliver and irq.read(BASE + 0x40, 4) == 31


def test_native_configuration_and_mode_read_modify_write_latches():
    irq = InterruptController()
    for index, offset in enumerate(irq.CONFIG_OFFSETS):
        with pytest.raises(Trap):
            irq.read(BASE + offset, 4)
        irq.write(BASE + offset, 4, index * 0x10000001)
        assert irq.read(BASE + offset, 4) == index * 0x10000001
    assert irq.read(BASE + 0x30, 4) == 0
    irq.write(BASE + 0x30, 4, irq.read(BASE + 0x30, 4) | 0x20)
    assert irq.read(BASE + 0x30, 4) == 0x20
    irq.write(BASE + 0x30, 4, irq.read(BASE + 0x30, 4) & ~0x20)
    assert irq.read(BASE + 0x30, 4) == 0


def test_level_request_survives_eoi_and_pending_clear_until_device_deasserts():
    irq = InterruptController(reset_mask=0, reset_mode=1 << 9)
    irq.set_level(9, True)
    assert irq.can_deliver and irq.read(BASE + 0x40, 4) == 9
    irq.write(BASE + 0x2C, 4, 1 << 9)
    assert irq.active is None
    assert irq.can_deliver and irq.read(BASE + 0x40, 4) == 9
    irq.set_level(9, False)
    irq.write(BASE + 0x44, 4, 9)
    assert not irq.can_deliver


def test_edge_input_does_not_repeat_while_asserted_and_captures_new_edge():
    irq = InterruptController(reset_mask=0)
    irq.set_level(9, True)
    assert irq.read(BASE + 0x40, 4) == 9
    irq.write(BASE + 0x44, 4, 9)
    assert not irq.can_deliver
    irq.set_level(9, True)
    assert not irq.can_deliver
    irq.set_level(9, False)
    irq.set_level(9, True)
    assert irq.can_deliver


def test_gpt_read_clear_withdraws_device_level_without_losing_other_pulses():
    from ot208.timers import BASE as GPT_BASE, GPTTimers
    now = [0]
    gpt = GPTTimers(lambda: now[0], instructions_per_tick=1)
    irq = InterruptController(reset_mask=0, reset_mode=1 << 9)
    gpt.write(GPT_BASE + 4, 2, 2)
    gpt.write(GPT_BASE, 2, 0xC000)
    now[0] = 2
    gpt.advance()
    irq.set_level(9, gpt.irq_asserted)
    assert irq.read(BASE + 0x40, 4) == 9
    irq.request(7)
    assert gpt.read(GPT_BASE + 0x10, 2) == 1
    irq.set_level(9, gpt.irq_asserted)
    # Original E3898 ->192D88 writes the mapped GPT bit to bitmap EOI.
    irq.write(BASE + 0x2C, 4, 1 << 9)
    assert irq.read(BASE + 0x40, 4) == 7


@pytest.mark.parametrize('offset,width', [(0x1C, 1), (0x1C, 2), (0x1D, 4), (0x40, 8), (0x40, True)])
def test_wrong_width_and_alignment_read_write_trap_without_changing_mask(offset, width):
    irq = InterruptController()
    with pytest.raises(Trap):
        irq.read(BASE + offset, width)
    with pytest.raises(Trap):
        irq.write(BASE + offset, width, 0)
    assert irq.mask == 0xFFFFFFFF and irq.active is None


@pytest.mark.parametrize('offset', [0x18, 0x28, 0x34, 0x38, 0x3C, 0x48])
def test_unestablished_registers_remain_diagnostic(offset):
    irq = InterruptController()
    with pytest.raises(Trap):
        irq.read(BASE + offset, 4)
    with pytest.raises(Trap):
        irq.write(BASE + offset, 4, 0)


def test_write_only_aliases_and_ack_register_do_not_offer_invented_readback():
    irq = InterruptController()
    for offset in (0x20, 0x24, 0x2C, 0x44):
        with pytest.raises(Trap):
            irq.read(BASE + offset, 4)


def test_binary_eoi_is_idempotent_and_does_not_release_an_unrelated_active_line():
    irq = InterruptController(reset_mask=0)
    for _ in range(2):
        irq.write(BASE + 0x44, 4, 0)
    assert irq.active is None and irq.pending == 0
    irq.request(8)
    assert irq.read(BASE + 0x40, 4) == 8
    irq.request(7)
    irq.request(8)
    irq.request(9)
    irq.write(BASE + 0x44, 4, 7)
    assert irq.active == 8 and irq.pending == (1 << 8 | 1 << 9)
    irq.write(BASE + 0x44, 4, 8)
    assert irq.active is None and irq.pending == 1 << 9
    assert irq.can_deliver and irq.read(BASE + 0x40, 4) == 9


@pytest.mark.parametrize('value', [32, 0x100, 0xFFFFFFFF, -1, True, 9.0])
def test_binary_eoi_reserved_or_illtyped_codes_trap_without_changing_service_state(value):
    irq = InterruptController(reset_mask=0)
    irq.request(8)
    assert irq.read(BASE + 0x40, 4) == 8
    irq.request(9)
    with pytest.raises(Trap):
        irq.write(BASE + 0x44, 4, value)
    assert irq.active == 8 and irq.pending == 1 << 9


@pytest.mark.parametrize('width', [1, 2, 8, True, 4.0])
def test_binary_eoi_requires_exact_word_width(width):
    irq = InterruptController(reset_mask=0)
    irq.request(9)
    assert irq.read(BASE + 0x40, 4) == 9
    with pytest.raises(Trap):
        irq.write(BASE + 0x44, width, 9)
    assert irq.active == 9


@pytest.mark.parametrize('line', [0, 9, 31])
def test_native_bitmap_then_binary_eoi_pair_preserves_sustained_device_level(line):
    irq = InterruptController(reset_mask=0, reset_mode=1 << line)
    irq.set_level(line, True)
    assert irq.read(BASE + 0x40, 4) == line
    irq.write(BASE + 0x2C, 4, 1 << line)
    assert irq.active is None
    irq.write(BASE + 0x44, 4, line)
    assert irq.active is None and irq.can_deliver and irq.asserted == 1 << line
    irq.set_level(line, False)
    assert not irq.can_deliver


def test_external_native_binary_eoi_helper_accepts_prior_bitmap_eoi_without_invented_acknowledgment():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(BASE, 0x1000)
    irq = InterruptController(reset_mask=0)
    irq.request(9)
    assert irq.read(BASE + 0x40, 4) == 9
    irq.write(BASE + 0x2C, 4, 1 << 9)
    writes = []
    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        irq.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.reg_write(UC_ARM_REG_R0, 9)
    cpu.emu_start(0x081002C1, 0x081002C4, count=10)
    assert writes == [(0x081002C2, BASE + 0x44, 4, 9)]
    assert irq.active is None and irq.pending == 0 and not irq.can_deliver


@pytest.mark.parametrize('line', [-1, 32, True, '5'])
def test_invalid_request_lines_rejected(line):
    with pytest.raises(ValueError):
        InterruptController().request(line)


@pytest.mark.parametrize('options', [
    {'reset_mask': -1}, {'reset_mask': 0x100000000}, {'reset_mode': True},
    {'base': BASE + 1}, {'priority_order': range(31)},
    {'priority_order': [0] * 32}, {'history_limit': 0},
])
def test_invalid_policy_rejected(options):
    with pytest.raises(ValueError):
        InterruptController(**options)


def test_snapshot_records_explicit_policy_and_independent_bounded_history():
    irq = InterruptController(history_limit=2)
    irq.request(1)
    irq.request(2)
    irq.request(3)
    snapshot = irq.snapshot()
    assert len(snapshot['recent']) == 2
    assert snapshot['physical_timing_and_priority'] == 'UNKNOWN'
    snapshot['recent'][0]['line'] = 9
    assert irq.recent[0]['line'] == 2
