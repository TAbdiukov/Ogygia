"""Original 131D u8 flag consumers retain their real conditional branches."""
import pytest

from ot715.factory_resources import (
    ALLOWED_FIELDS, RESOURCE_131D_CACHE, RESOURCE_131D_CONSUMER,
)
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def run_to(machine, entry, *boundaries):
    observed = []

    def reached(uc, address, size, data):
        observed.append(address)
        machine.pending = ('stop', 'native_flags_boundary')
        uc.emu_stop()

    hooks = [machine._code_hook(reached, address) for address in boundaries]
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=1000) == 'native_flags_boundary'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    return observed


@pytest.fixture
def flags(abi):
    # The original 2186E convenience getter reads global tag13 handle zero.
    assert open_tag(abi, 0x13) == 0
    return abi


def initialize_native_cache(machine):
    machine.write(RESOURCE_131D_CACHE, b'\xff')
    assert run_to(machine, 0x03C345AE, 0x03C345BA) == [0x03C345BA]
    assert machine.read(RESOURCE_131D_CACHE, 1) == b'\0'
    assert machine.cpu.reg(0) == 0


def test_external_native_flag_getter_length_and_cache_store(flags):
    assert ALLOWED_FIELDS[0x13][0x1D] == b'\0'
    assert flags.call(0x03C215BC, 0, 0x131D, 0x00100084) == 0
    pointer = flags.u32(0x00100084)
    assert flags.read(pointer, 1) == b'\0'
    assert flags.call(0x03C21620, 0, 0x131D, 0x00100088) == 0
    assert flags.u32(0x00100088) == 1
    initialize_native_cache(flags)
    assert flags.factory_fallback.read_ids['0x131d'] == 2
    assert flags.read(0x03A00000, len(flags.firmware.data)) == flags.firmware.data


def test_external_zero_cached_flag_takes_native_return_before_optional_message(flags):
    initialize_native_cache(flags)
    # Make the other native enable condition true. An invalid source ensures
    # a mistaken entry to the compression loop cannot silently pass this test.
    flags.write(0x03000E3C, b'\1')
    flags.w32(0x00100FF0, 8)
    assert flags.call(RESOURCE_131D_CONSUMER, 0x41, 0x42, 0xDEAD0000, 8) == 0
    assert flags.read(RESOURCE_131D_CACHE, 1) == b'\0'
    assert flags.read(0x03A00000, len(flags.firmware.data)) == flags.firmware.data


def test_external_zero_bit_one_retains_original_subsequent_condition(flags):
    # Observe before the real condition helper executes; supply no result for
    # it. Bit1=0 must reach BL1C2EA at254BA instead of skipping to254CA.
    assert run_to(flags, 0x03C254AE, 0x03C254BA, 0x03C254CA) == [0x03C254BA]
    assert flags.factory_fallback.read_ids['0x131d'] == 1
    assert flags.read(0x03A00000, len(flags.firmware.data)) == flags.firmware.data


@pytest.mark.parametrize('value', [1, 2, 255])
def test_external_changed_cached_flags_stop_before_optional_consumer(flags, value):
    initialize_native_cache(flags)
    flags.write(RESOURCE_131D_CACHE, bytes((value,)))
    with pytest.raises(Trap, match='cached flags changed'):
        flags.call(RESOURCE_131D_CONSUMER, 0, 0, 0xDEAD0000, 8)


@pytest.mark.parametrize('address', [0x03C345AE, 0x03C34690, 0x03C34694,
                                    0x03C32610, 0x03C32790, 0x03C254B8,
                                    0x03C256B0])
def test_external_changed_native_consumer_or_literal_stops_at_lookup(flags, address):
    flags.write(address, bytes((flags.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='0x131d native-code guard'):
        flags.call(0x03C215BC, 0, 0x131D, 0x00100084)


@pytest.mark.parametrize('length', [False, True])
def test_external_changed_synthetic_flag_payload_stops_native_lookup(flags, length):
    assert flags.call(0x03C215BC, 0, 0x131D, 0x00100084) == 0
    flags.write(flags.u32(0x00100084), b'\1')
    with pytest.raises(Trap, match='0x131d record differs'):
        flags.call(0x03C21620 if length else 0x03C215BC, 0, 0x131D, 0x00100088)


def test_external_changed_code_after_native_cache_initialization_stops_consumer(flags):
    initialize_native_cache(flags)
    flags.write(0x03C32610, b'\0\0')
    with pytest.raises(Trap, match='0x131d native-code guard'):
        flags.call(RESOURCE_131D_CONSUMER, 0, 0, 0xDEAD0000, 8)


def test_external_neighboring_serial_resource_rejects_wrong_caller(flags):
    with pytest.raises(Trap, match='exact native serial caller'):
        flags.call(0x03C215BC, 0, 0x131E, 0x00100084)
