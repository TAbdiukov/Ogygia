"""Original activation request/release consumes bounded client6/8 mappings."""
import pytest

from ot715.factory_resources import CLOCK_CLIENT_PCS
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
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


@pytest.mark.parametrize('client,index', [(6, 5), (8, 6)])
def test_original_activation_request_and_release_own_their_reference_count(activation, client, index):
    machine = activation
    before = machine.read(0x0307EB64, 14)
    machine.call(0x03CC199C, index)
    assert machine.read(0x03094F9F + index, 1) == b'\1'
    assert machine.read(0x0307EB6C, 1) == b'\1'
    assert machine.read(0x0307EB73, 1) == b'\1'
    assert machine.factory_fallback.clock_client_lookups == 1
    machine.call(0x03CC199C, index)  # Already active: native code does not increment.
    assert machine.factory_fallback.clock_client_lookups == 1
    machine.call(0x03CC193C, index)
    assert machine.read(0x03094F9F + index, 1) == b'\0'
    assert machine.read(0x0307EB64, 14) == before
    assert machine.factory_fallback.clock_client_lookups == 2
    machine.call(0x03CC193C, index)  # Already released: no native decrement/underflow.
    assert machine.factory_fallback.clock_client_lookups == 2
    assert machine.read(0x0307EB64, 14) == before
    assert_virtual_nor_views(machine)


def test_two_native_activation_clients_retain_independent_class_one_holds(activation):
    for index in (6, 5):  # Full reset order: client8, then client6.
        activation.call(0x03CC199C, index)
    assert activation.read(0x03094FA4, 2) == b'\1\1'
    assert activation.read(0x0307EB6C, 1) == b'\2'
    activation.call(0x03CC193C, 6)
    assert activation.read(0x03094FA4, 2) == b'\1\0'
    assert activation.read(0x0307EB6C, 1) == b'\1'
    activation.call(0x03CC193C, 5)
    assert activation.read(0x03094FA4, 2) == b'\0\0'
    assert activation.read(0x0307EB6C, 1) == b'\0'
    assert activation.factory_fallback.clock_client_lookups == 4


def test_existing_client_zero_retains_all_four_native_reference_helpers(activation):
    before = activation.read(0x0307EB64, 14)
    for pc in CLOCK_CLIENT_PCS:
        assert activation.call(pc, 0) == 0
    assert activation.factory_fallback.clock_client_lookups == 4
    assert activation.read(0x0307EB64, 14) == before


@pytest.mark.parametrize('pc', CLOCK_CLIENT_PCS)
@pytest.mark.parametrize('client', [6, 8])
def test_activation_clients_reject_arbitrary_callers_or_other_counter_bank(activation, pc, client):
    before = activation.read(0x0307EB64, 14)
    with pytest.raises(Trap, match='exact native request/release'):
        activation.call(pc, client)
    assert activation.read(0x0307EB64, 14) == before
    assert activation.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('address', [0x03CC19EE, 0x03CDB68E, 0x16CE8, 0x2F998, 0x030E33A2])
@pytest.mark.parametrize('client,index', [(6, 5), (8, 6)])
def test_activation_rechecks_original_wrapper_and_mapping(activation, address, client, index):
    original = activation.read(address, 1)
    activation.write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match=f'activation clock client{client} original contract changed'):
        activation.call(0x03CC199C, index)
    assert activation.read(0x0307EB6C, 1) == b'\0'
    assert activation.factory_fallback.clock_client_lookups == 0


@pytest.mark.parametrize('mutation', ['return', 'outer-return', 'index', 'flags-pointer', 'flag'])
@pytest.mark.parametrize('client,index', [(6, 5), (8, 6)])
def test_activation_rejects_changed_native_request_context(activation, mutation, client, index):
    cpu = activation.cpu
    cpu.branch(0x03C02483)
    cpu.set_reg(0, client)
    cpu.set_reg(5, index)
    cpu.set_reg(6, 0x03094F9F)
    cpu.set_reg(13, 0x00100FC0)
    cpu.set_reg(14, 0x16D01)
    activation.w32(0x00100FC4, 0x03CC19ED)
    activation.write(0x03094F9F + index, b'\1')
    if mutation == 'return':
        cpu.set_reg(14, 0x16D03)
    elif mutation == 'outer-return':
        activation.w32(0x00100FC4, 0x03CC19EF)
    elif mutation == 'index':
        cpu.set_reg(5, 11 - index)  # Other supported activation index is not interchangeable.
    elif mutation == 'flags-pointer':
        cpu.set_reg(6, 0x03094FA0)
    else:
        activation.write(0x03094F9F + index, b'\0')
    with pytest.raises(Trap, match='exact native request/release'):
        activation.factory_fallback._clock_client(None, 0x03C02482, 2, None)
    assert activation.factory_fallback.clock_client_lookups == 0


def test_sparse_client_storage_and_cached_pointer_remain_guarded(activation):
    pointer, length = activation.factory_fallback.clock_fields[2]
    assert length == 9 and activation.read(pointer, length) == b'\1' + bytes(4) + b'\1\1\0\1'
    activation.write(pointer + 8, b'\0')
    with pytest.raises(Trap, match='cached field 0x1902 differs'):
        activation.call(0x03CC199C, 6)
    assert activation.read(0x0307EB6C, 1) == b'\0'


@pytest.mark.parametrize('client', [1, 2, 3, 4, 7, 9])
def test_sparse_clock_client_holes_remain_unsupported(activation, client):
    before = activation.read(0x0307EB64, 14)
    with pytest.raises(Trap, match=f'client index {client} is unsupported'):
        activation.call(0x03C02482, client)
    assert activation.read(0x0307EB64, 14) == before
    assert activation.factory_fallback.clock_client_lookups == 0
