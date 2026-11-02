"""DMA_GLBSTA is only a documented stopped/no-IRQ state, never a completion."""
import os
import struct
from collections import deque
from types import MethodType

import pytest

from ot208.dma_idle import DMAIdleStatus, BASE, GLOBAL_STATUS, QUIET_STOP, QUIET_ACK
from ot208.startup_config import DMA_LIMITERS, StartupConfiguration
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


def test_exact_global_word_reads_documented_idle_without_a_mutable_mmio_ram_backing():
    model = DMAIdleStatus()
    assert model.read_override(GLOBAL_STATUS, 4) == 0
    assert model.read_override(GLOBAL_STATUS, 4) == 0
    state = model.snapshot()
    assert state['global_status_reads'] == 2 and state['accepted_dma_starts'] == 0
    assert 'not implemented' in state['transfers_channel_status_completions_and_interrupts']
    assert 'EMULATOR POLICY' in state['reserved_read_bits']
    assert not hasattr(model, 'backing')
    state['recent'].clear()
    assert model.snapshot()['recent']


@pytest.mark.parametrize('width', [1, 2, 8, True, None])
def test_global_status_preserves_the_actual_word_access_width(width):
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='exact word'):
        model.read_override(GLOBAL_STATUS, width)
    assert model.snapshot()['global_status_reads'] == 0


@pytest.mark.parametrize('address', [BASE + 1, BASE + 2, BASE + 0x28, BASE + 0x100,
    BASE + 0x118, BASE + 0x11C, BASE + 0x418, BASE + 0x81C, BASE + 0xC18,
    BASE + 0xC20, BASE + 0xD18, BASE + 0xE18, BASE + 0xE3C, BASE + 0xFFC])
def test_unknown_channel_configuration_and_status_are_never_blanket_zero(address):
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='other DMA status/configuration'):
        model.read_override(address, 4)
    assert model.snapshot()['global_status_reads'] == 0


@pytest.mark.parametrize('address', [BASE + 0x28, BASE + 0x100, BASE + 0x118,
    BASE + 0x418, BASE + 0x618, BASE + 0x718, BASE + 0x818,
    BASE + 0xC18, BASE + 0xD18, BASE + 0xE18])
@pytest.mark.parametrize('value', [0, 1])
def test_every_start_and_unmodeled_configuration_write_is_strict_even_when_zero(address, value):
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='transfer contract'):
        model.write_override(address, 4, value)
    assert model.snapshot()['accepted_dma_starts'] == 0
    assert model.read_override(GLOBAL_STATUS, 4) == 0  # The failed start never changed device state.


@pytest.mark.parametrize('value', [0, 1, 0xFFFFFFFF])
def test_global_status_writes_are_read_only_not_acknowledgements(value):
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='read-only'):
        model.write_override(GLOBAL_STATUS, 4, value)


def test_only_existing_passive_limiters_delegate_to_their_authoritative_owner():
    backing = {address: 0x32 for address in DMA_LIMITERS}
    before = dict(backing)
    idle, configuration = DMAIdleStatus(), StartupConfiguration(backing)
    for address in DMA_LIMITERS:
        assert idle.read_override(address, 4) is None
        assert not idle.write_override(address, 4, 0x28)
        assert configuration.read_override(address, 4) == 0x32
        assert configuration.write_override(address, 4, 0x28)
        with pytest.raises(Trap):
            configuration.read_override(address, 2)
    assert all(backing[address] == 0x28 for address in before)
    assert idle.snapshot()['global_status_reads'] == 0
    # A start cannot pass through this owner into another Board fallback.
    with pytest.raises(Trap, match='transfer contract'):
        idle.write_override(BASE + 0x118, 4, 1)


def test_other_peripheral_pages_delegate_without_mutation():
    model = DMAIdleStatus()
    assert model.read_override(0x80031000, 4) is None
    assert not model.write_override(0x80031000, 4, 1)
    assert model.snapshot()['recent'] == []


def test_external_native_idle_read_and_run_mask_leave_the_reset_idle_branch_untaken():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    # Live SRAM40000E74..F53 independently matches this external ROM range.
    cpu.mem_write(0x40000E74, image[0x27D404:0x27D4E4])
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    model, reads, writes = DMAIdleStatus(), [], []
    def read(cpu, access, address, width, value, user):
        if model.owns(address):
            result = model.read_override(address, width)
            reads.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, result))
            cpu.mem_write(address, struct.pack('<I', result))
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, width, value, user: writes.append((address, width, value)))
    cpu.emu_start(0x40000E99, 0x40000EA2, count=10)
    assert reads == [(0x40000E9A, GLOBAL_STATUS, 4, 0)] and not writes
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_R1) == 0x55555
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x40000EA2
    assert model.snapshot()['global_status_reads'] == 1


def test_observed_quiet_channel5_stop_ack_pair_does_not_start_complete_or_signal_a_transfer():
    model = DMAIdleStatus()
    assert model.read_override(GLOBAL_STATUS, 4) == 0
    before = model.snapshot()
    for _ in range(2):
        assert model.write_override(QUIET_STOP, 4, 0)
        assert model.snapshot()['quiet_stop_pending']
        assert model.read_override(GLOBAL_STATUS, 4) == 0
        assert model.write_override(QUIET_ACK, 4, 0x8000)
        assert not model.snapshot()['quiet_stop_pending']
    state = model.snapshot()
    assert state['quiet_stop_writes'] == state['quiet_ack_writes'] == 2
    assert state['accepted_dma_starts'] == 0 and state['known_quiet'] is True
    assert state['global_status'] == before['global_status'] == 0
    assert state['global_status_reads'] == 3
    assert state['transfers_channel_status_completions_and_interrupts'] == 'not implemented'
    assert [item['operation'] for item in state['recent']].count('quiet_channel5_ack') == 2


@pytest.mark.parametrize('address,value', [(QUIET_STOP, 0x8000), (QUIET_STOP, 1),
    (QUIET_STOP, False), (QUIET_STOP, None), (QUIET_ACK, 0), (QUIET_ACK, 1),
    (QUIET_ACK, 0x8001), (QUIET_ACK, 0x100008000), (QUIET_ACK, True)])
def test_quiet_channel_controls_preserve_exact_bus_payload_and_never_accept_a_start(address, value):
    model = DMAIdleStatus()
    if address == QUIET_ACK:
        model.write_override(QUIET_STOP, 4, 0)
    before = model.snapshot()
    with pytest.raises(Trap, match='exact word values'):
        model.write_override(address, 4, value)
    after = model.snapshot()
    assert after['quiet_stop_writes'] == before['quiet_stop_writes']
    assert after['quiet_ack_writes'] == before['quiet_ack_writes']
    assert after['quiet_stop_pending'] == before['quiet_stop_pending']
    assert after['accepted_dma_starts'] == 0 and after['global_status'] == 0


@pytest.mark.parametrize('width', [1, 2, 8, True, None])
@pytest.mark.parametrize('address,value', [(QUIET_STOP, 0), (QUIET_ACK, 0x8000)])
def test_quiet_control_word_width_is_not_narrowed_or_inferred(address, value, width):
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='exact word values'):
        model.write_override(address, width, value)
    assert model.snapshot()['quiet_stop_writes'] == model.snapshot()['quiet_ack_writes'] == 0


@pytest.mark.parametrize('address', [QUIET_STOP, QUIET_ACK])
def test_quiet_control_reads_stay_unsupported_even_after_real_stop_ack(address):
    model = DMAIdleStatus()
    model.write_override(QUIET_STOP, 4, 0)
    model.write_override(QUIET_ACK, 4, 0x8000)
    with pytest.raises(Trap, match='other DMA status/configuration'):
        model.read_override(address, 4)


def test_only_observed_stop_then_ack_order_is_supported():
    model = DMAIdleStatus()
    with pytest.raises(Trap, match='preceding stop'):
        model.write_override(QUIET_ACK, 4, 0x8000)
    assert model.write_override(QUIET_STOP, 4, 0)
    with pytest.raises(Trap, match='repeats'):
        model.write_override(QUIET_STOP, 4, 0)
    assert model.write_override(QUIET_ACK, 4, 0x8000)
    with pytest.raises(Trap, match='preceding stop'):
        model.write_override(QUIET_ACK, 4, 0x8000)
    assert model.snapshot()['quiet_stop_writes'] == model.snapshot()['quiet_ack_writes'] == 1


@pytest.mark.parametrize('attribute,value', [('known_quiet', False), ('known_quiet', 1),
    ('accepted_dma_starts', 1), ('accepted_dma_starts', False)])
def test_reset_idle_and_quiet_writes_require_the_same_no_start_invariant(attribute, value):
    model = DMAIdleStatus()
    setattr(model, attribute, value)
    for address, word in ((QUIET_STOP, 0), (QUIET_ACK, 0x8000)):
        with pytest.raises(Trap, match='known quiet'):
            model.write_override(address, 4, word)
    with pytest.raises(Trap, match='known quiet'):
        model.read_override(GLOBAL_STATUS, 4)
    assert model.snapshot()['quiet_stop_writes'] == model.snapshot()['quiet_ack_writes'] == 0
    assert model.snapshot()['global_status'] is None


def test_held_old_object_can_bind_only_new_write_and_snapshot_without_losing_old_proof():
    class OldIdle:
        owns = staticmethod(DMAIdleStatus.owns)
        _reject = DMAIdleStatus._reject
    held = OldIdle()
    held.reads, held.rejected = 7, 2
    record = dict(operation='global_idle_read', address=GLOBAL_STATUS, width=4, value=0)
    held.recent = deque([record], maxlen=32)
    held.write_override = MethodType(DMAIdleStatus.write_override, held)
    assert held.write_override(QUIET_STOP, 4, 0)
    assert held.write_override(QUIET_ACK, 4, 0x8000)
    state = DMAIdleStatus.snapshot(held)
    assert state['global_status_reads'] == 7 and state['rejected_accesses'] == 2
    assert state['recent'][0] == record
    assert state['quiet_stop_writes'] == state['quiet_ack_writes'] == 1
    assert state['accepted_dma_starts'] == 0
    DMAIdleStatus.initialize_quiet_channel_controls(held)
    assert DMAIdleStatus.snapshot(held) == state


def test_held_upgrade_preserves_existing_nonquiet_metadata_instead_of_resetting_it():
    model = object.__new__(DMAIdleStatus)
    model.reads, model.rejected, model.recent = 9, 0, deque(maxlen=32)
    model.accepted_dma_starts, model.known_quiet = 1, False
    with pytest.raises(Trap, match='known quiet'):
        model.write_override(QUIET_STOP, 4, 0)
    assert model.accepted_dma_starts == 1 and model.known_quiet is False
    assert model.reads == 9


def test_external_native_sim_dma_stop_ack_uses_channel5_two_exact_word_stores():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image)
    cpu.mem_map(BASE, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_R0, 5)
    cpu.reg_write(arm.UC_ARM_REG_LR, 0x080F6EBD)
    model, reads, writes = DMAIdleStatus(), [], []
    def write(cpu, access, address, width, value, user):
        assert model.write_override(address, width, value)
        writes.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, value))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda c, a, address, width, value, user:
        reads.append((address, width)) if model.owns(address) else None)
    cpu.emu_start(0x08187C41, 0x08187C50, count=8)
    assert writes == [(0x08187C48, QUIET_STOP, 4, 0), (0x08187C4E, QUIET_ACK, 4, 0x8000)]
    assert not reads
    assert model.snapshot()['quiet_stop_writes'] == model.snapshot()['quiet_ack_writes'] == 1
    assert model.snapshot()['accepted_dma_starts'] == 0
    assert model.read_override(GLOBAL_STATUS, 4) == 0
