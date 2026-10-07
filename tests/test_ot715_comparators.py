"""Disabled comparator status is causal and active matching stays explicit."""
import pytest

from ot715.comparators import ComparatorBank
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


def initialize(bank):
    for address in bank.CONTROLS + bank.SLOTS:
        bank.write(address, 2, 0)


def test_status_requires_all_eighteen_native_configuration_clears():
    bank = ComparatorBank()
    assert len(bank.CONFIGURATION) == 18
    with pytest.raises(Trap, match='before complete disabled initialization'):
        bank.read(bank.STATUS, 2)
    for address in bank.CONTROLS + bank.SLOTS[:-1]:
        bank.write(address, 2, 0)
    with pytest.raises(Trap, match='before complete disabled initialization'):
        bank.read(bank.STATUS, 2)
    bank.write(bank.SLOTS[-1], 2, 0)
    assert bank.initialized
    assert bank.read(bank.STATUS, 2) == bank.read(bank.STATUS, 2) == 0
    assert bank.status_reads == 2


def test_disabled_slots_retain_nonzero_values_without_generating_events():
    bank = ComparatorBank()
    initialize(bank)
    for index, address in enumerate(bank.SLOTS):
        bank.write(address, 2, 0xA000 + index)
    assert [bank.read(address, 2) for address in bank.SLOTS] == list(range(0xA000, 0xA010))
    assert bank.read(bank.STATUS, 2) == 0


@pytest.mark.parametrize('control', ComparatorBank.CONTROLS)
def test_active_configuration_traps_without_mutating_disabled_state(control):
    bank = ComparatorBank()
    initialize(bank)
    before = bank.snapshot()
    with pytest.raises(Trap, match='active control unsupported'):
        bank.write(control, 2, 1)
    assert bank.snapshot() == before


def test_unknown_widths_registers_status_ack_and_unwritten_controls_trap():
    bank = ComparatorBank()
    with pytest.raises(Trap, match='unknown initial configuration'):
        bank.read(bank.SLOTS[0], 2)
    with pytest.raises(Trap, match='acknowledgement semantics are unknown'):
        bank.write(bank.STATUS, 2, 0)
    for address, width in ((bank.STATUS, 4), (bank.STATUS + 1, 1),
                           (bank.SLOTS[0] + 2, 2), (0x0600E214, 2)):
        with pytest.raises(Trap, match='unsupported register/width'):
            bank.read(address, width)
        with pytest.raises(Trap, match='unsupported register/width'):
            bank.write(address, width, 0)
    for value in (-1, 65536, True):
        with pytest.raises(Trap, match='fit a halfword'):
            bank.write(bank.SLOTS[0], 2, value)


@pytest.fixture
def native_bank(abi):
    bank = ComparatorBank()
    abi.map_device(0x0600E000, 0x1000, bank, 'fixture comparator bank')
    abi.comparators = bank
    return abi


def test_external_original_clear_loop_writes_exact_slots_and_reads_empty_status(native_bank):
    assert native_bank.call(0x03CEF51E) == 0
    bank = native_bank.comparators
    assert bank.initialized and bank.writes == 18 and bank.status_reads == 1
    assert set(bank.values) == set(bank.CONFIGURATION)
    assert not any(bank.values.values())
    assert_virtual_nor_views(native_bank)


@pytest.mark.parametrize('slot', range(8))
def test_external_original_slot_helper_retains_both_halves_while_disabled(native_bank, slot):
    assert native_bank.call(0x03CEF51E) == 0
    native_bank.call(0x03CEF4B8, slot, 0xA1B2C3D4)
    bank = native_bank.comparators
    low = (0x0600E278 if slot & 1 else 0x0600E258) + 4 * (slot >> 1)
    assert bank.read(low, 2) == 0xC3D4
    assert bank.read(low + 0x10, 2) == 0xA1B2
    assert bank.read(bank.STATUS, 2) == 0
    assert bank.writes == 20


def test_external_original_irq_handler_copies_status_before_queuing_work(native_bank):
    assert native_bank.call(0x03CEF51E) == 0
    observed = []

    def queued_boundary(uc, address, size, data):
        observed.append(native_bank.read(0x0307EABC, 2))
        native_bank.pending = ('stop', 'native_irq_queue_boundary')
        uc.emu_stop()

    hook = native_bank._code_hook(queued_boundary, 0x03C3D2C0)
    try:
        native_bank.write(0x0307EABC, b'\xff\xff')
        native_bank.cpu.set_reg(13, 0x00100FF0)
        native_bank.cpu.set_reg(14, 0x00100001)
        native_bank.cpu.branch(0x03C017A9)
        assert native_bank.run(1, quantum=10000) == 'native_irq_queue_boundary'
    finally:
        native_bank.uc.hook_del(hook)
    assert observed == [b'\0\0']
    assert native_bank.comparators.status_reads == 2
