"""Original activation request/release consumes only its bounded client8 map."""
import pytest

from ot715.factory_resources import CLOCK_CLIENT_PCS
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, clock_abi, firmware, initialize_clock  # noqa: F401


@pytest.fixture
def activation(clock_abi):
    machine = clock_abi
    initialize_clock(machine)
    raw = machine.firmware.data
    machine.memory.map(MemoryRegion(0, 0x30000, 'original gates and activation wrappers', 'rwx', 0))
    machine.write(0, raw[0x200000:0x201000])
    for start, end in ((0x16000, 0x17000), (0x2F000, 0x30000)):
        machine.write(start, raw[start + 0x507188:end + 0x507188])
    # Exact initialized-data bytes, from the supplied image's scatter source.
    machine.write(0x030E334A, raw[0x53DF1A:0x53DF1A + 18])
    machine.write(0x030E33A2, raw[0x53DF72:0x53DF72 + 13])
    # The isolated fixture has no tasks. Its native inhibit flag leaves the
    # original critical-section exit from scheduling nonexistent work.
    machine.w32(0x25D8, 1)
    machine.activation_irq = InterruptController()
    machine.map_device(0x06002000, 0x1000, machine.activation_irq, 'original critical-section gates')
    yield machine
    assert machine.activation_irq.gate_depth == 0


def test_original_activation_request_and_release_own_their_reference_count(activation):
    machine = activation
    before = machine.read(0x0307EB64, 14)
    machine.call(0x03CC199C, 6)
    assert machine.read(0x03094FA5, 1) == b'\1'
    assert machine.read(0x0307EB6C, 1) == b'\1'
    assert machine.read(0x0307EB73, 1) == b'\1'
    assert machine.factory_fallback.clock_client_lookups == 1
    machine.call(0x03CC199C, 6)  # Already active: native code does not increment.
    assert machine.factory_fallback.clock_client_lookups == 1
    machine.call(0x03CC193C, 6)
    assert machine.read(0x03094FA5, 1) == b'\0'
    assert machine.read(0x0307EB64, 14) == before
    assert machine.factory_fallback.clock_client_lookups == 2
    machine.call(0x03CC193C, 6)  # Already released: no native decrement/underflow.
    assert machine.factory_fallback.clock_client_lookups == 2
    assert machine.read(0x0307EB64, 14) == before
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_existing_client_zero_retains_all_four_native_reference_helpers(activation):
    before = activation.read(0x0307EB64, 14)
    for pc in CLOCK_CLIENT_PCS:
        assert activation.call(pc, 0) == 0
    assert activation.factory_fallback.clock_client_lookups == 4
    assert activation.read(0x0307EB64, 14) == before


@pytest.mark.parametrize('pc', CLOCK_CLIENT_PCS)
def test_client_eight_is_not_available_to_arbitrary_callers_or_other_counter_bank(activation, pc):
    before = activation.read(0x0307EB64, 14)
    with pytest.raises(Trap, match='exact native request/release'):
        activation.call(pc, 8)
    assert activation.read(0x0307EB64, 14) == before
    assert activation.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('address', [0x03CC19EE, 0x03CDB68E, 0x16CE8, 0x2F998, 0x030E33A2])
def test_activation_rechecks_original_wrapper_and_mapping(activation, address):
    original = activation.read(address, 1)
    activation.write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match='activation clock client8 original contract changed'):
        activation.call(0x03CC199C, 6)
    assert activation.read(0x0307EB6C, 1) == b'\0'
    assert activation.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('mutation', ['return', 'outer-return', 'index', 'flags-pointer', 'flag'])
def test_activation_rejects_changed_native_request_context(activation, mutation):
    cpu = activation.cpu
    cpu.branch(0x03C02483)
    cpu.set_reg(0, 8)
    cpu.set_reg(5, 6)
    cpu.set_reg(6, 0x03094F9F)
    cpu.set_reg(13, 0x00100FC0)
    cpu.set_reg(14, 0x16D01)
    activation.w32(0x00100FC4, 0x03CC19ED)
    activation.write(0x03094FA5, b'\1')
    if mutation == 'return':
        cpu.set_reg(14, 0x16D03)
    elif mutation == 'outer-return':
        activation.w32(0x00100FC4, 0x03CC19EF)
    elif mutation == 'index':
        cpu.set_reg(5, 5)
    elif mutation == 'flags-pointer':
        cpu.set_reg(6, 0x03094FA0)
    else:
        activation.write(0x03094FA5, b'\0')
    with pytest.raises(Trap, match='exact native request/release'):
        activation.factory_fallback._clock_client(None, 0x03C02482, 2, None)
    assert activation.factory_fallback.clock_client_lookups == 0


def test_sparse_client_storage_and_cached_pointer_remain_guarded(activation):
    pointer, length = activation.factory_fallback.clock_fields[2]
    assert length == 9 and activation.read(pointer, length) == b'\1' + bytes(7) + b'\1'
    activation.write(pointer + 8, b'\0')
    with pytest.raises(Trap, match='cached field 0x1902 differs'):
        activation.call(0x03CC199C, 6)
    assert activation.read(0x0307EB6C, 1) == b'\0'
