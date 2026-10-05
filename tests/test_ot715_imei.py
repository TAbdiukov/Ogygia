"""Unchanged handset identity conversion from the virtual NOR query source."""

import pytest

from ot715.flash_identity import PACKED_IMEI, VIRTUAL_IMEI
from test_ot715_flash_identity import (  # noqa: F401
    OUTPUT, RETURN, STACK, assert_original_query_transaction, identity_machine,
)
from test_ot715_factory_resources import firmware  # noqa: F401


GETTER = 0x03D0C3BC
CHECK_DIGIT = 0x03D0C368
CONVERTER = 0x03D0E704
MEMCPY = 0x03C3D2DC
DECODER = 0x03C8D4DC


def run_original(machine, entry, *, r0, r1, r2=0, r3=0, observed=()):
    """Observe real entries and return; no result or instruction is replaced."""
    visits = []
    hooks = []

    def visited(uc, address, size, data):
        visits.append(address)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original equipment identity returned')
        uc.emu_stop()

    for pc in observed:
        hooks.append(machine._code_hook(visited, pc))
    hooks.append(machine._code_hook(returned, RETURN))
    machine.cpu.set_reg(0, r0)
    machine.cpu.set_reg(1, r1)
    machine.cpu.set_reg(2, r2)
    machine.cpu.set_reg(3, r3)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, RETURN | 1)
    machine.cpu.branch(entry | 1)
    try:
        assert machine.run(8, quantum=1000) == 'original equipment identity returned'
    finally:
        machine.flash_bus.restore()
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert machine.cpu.reg(13) == STACK
    assert machine.cpu.cpsr & 0x3F == 0x33
    return visits


@pytest.mark.parametrize('inserted', [False, True])
@pytest.mark.parametrize('scratch', [0x00, 0xA5, 0x5A])
def test_external_original_imei_getter_ignores_scratch_and_sim_state(
        identity_machine, inserted, scratch):
    machine = identity_machine
    machine.aux_serial.set_inserted(inserted)
    assert machine.sim_card.inserted is inserted
    raw = machine.firmware.data
    # These instructions read NOR, calculate a check digit, convert low-first
    # packed nibbles and copy fifteen characters into a length-prefixed result.
    for attempt in range(2):
        machine.write(STACK - 0x100, bytes([scratch ^ attempt]) * 0x100)
        machine.write(OUTPUT, b'\xcc' * 32)
        machine.identity_test_events.clear()
        visits = run_original(machine, GETTER, r0=0, r1=OUTPUT,
                              observed=(CHECK_DIGIT, CONVERTER, MEMCPY))
        assert machine.read(OUTPUT, 32) == (
            b'\x0f' + VIRTUAL_IMEI.encode('ascii') + b'\xcc' * 16)
        assert VIRTUAL_IMEI == '990715000000013'
        assert visits.count(CHECK_DIGIT) == visits.count(CONVERTER) == 1
        # One copy consumes the queried eight bytes; the other copies the
        # original formatter's result. The code and native success return run.
        assert visits.count(MEMCPY) == 2
        assert_original_query_transaction(machine)
        assert machine.sim_card.inserted is inserted
        assert machine.aux_serial.tx_bytes == machine.aux_serial.rx_bytes == 0
        assert machine.read(GETTER, 0x4A) == raw[0x30C3BC:0x30C406]
        assert machine.read(CHECK_DIGIT, 0x54) == raw[0x30C368:0x30C3BC]
        assert machine.read(CONVERTER, 0xB2) == raw[0x30E704:0x30E7B6]


@pytest.mark.parametrize('stored_last_digit', [0, 3, 9])
def test_external_original_imei_checksum_uses_fourteen_body_digits(
        identity_machine, stored_last_digit):
    machine = identity_machine
    packed = bytearray(PACKED_IMEI)
    packed[-1] = (stored_last_digit << 4) | (packed[-1] & 0x0F)
    machine.write(OUTPUT, b'\x08' + packed)
    machine.identity_test_events.clear()
    run_original(machine, CHECK_DIGIT, r0=0, r1=OUTPUT)
    # D0C368 doubles alternate body digits, folds decimal carries, and returns
    # the check digit as ASCII. It excludes the first header and last nibble.
    assert machine.cpu.reg(0) == ord('3')
    assert machine.read(OUTPUT, 9) == b'\x08' + packed
    assert not machine.identity_test_events


@pytest.mark.parametrize('form', ['valid', 'wrong-type', 'nondecimal-digit'])
def test_external_original_mobile_identity_decoder_validates_virtual_imei(
        identity_machine, form):
    machine = identity_machine
    packed = bytearray(PACKED_IMEI)
    if form == 'wrong-type':
        # IMEISV type3 requires sixteen digits; an eight-byte payload with
        # even metadata declares fourteen and is rejected by C8D56E.
        packed[0] = (packed[0] & 0xF0) | 3
    elif form == 'nondecimal-digit':
        packed[1] = (packed[1] & 0xF0) | 0xA
    descriptor, source = OUTPUT + 0x40, OUTPUT + 0x50
    capacity, parsed = OUTPUT + 0x60, OUTPUT + 0x70
    machine.write(descriptor, b'\x00\x00\x03')
    machine.write(source, b'\x08' + packed)
    machine.write(capacity, b'\x00\x09')
    machine.write(parsed, b'\xcc' * 12)
    machine.identity_test_events.clear()
    run_original(machine, DECODER, r0=descriptor, r1=source,
                 r2=capacity, r3=parsed)
    assert machine.cpu.reg(0) == (0 if form == 'valid' else 1)
    assert machine.read(capacity, 2) == b'\x12\x09'
    assert int.from_bytes(machine.read(parsed + 4, 4), 'little') == source + 1
    assert machine.read(parsed + 8, 1) == b'\x08'
    assert machine.read(source, 9) == b'\x08' + packed
    assert not machine.identity_test_events
    raw = machine.firmware.data
    assert machine.read(DECODER, 0x12C) == raw[0x28D4DC:0x28D608]
