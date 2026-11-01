"""NOR command cycles use synthetic array bytes and never mutate firmware."""
import pytest

from ot208.flash import NorFlash
from phoneemu.errors import Trap


AMD_QUERY = ((0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0x90))
INTEL_QUERY = ((0, 0x50), (0, 0x90))


def commands(flash, sequence):
    for offset, value in sequence:
        flash.command(offset, 2, value)


@pytest.mark.parametrize('sequence,exit_command,query_state', [
    (AMD_QUERY, 0xF0, 'AMD_AUTOSELECT'),
    (INTEL_QUERY, 0xFF, 'INTEL_READ_ID'),
])
def test_identification_queries_repeat_and_leave_synthetic_array_unchanged(
        sequence, exit_command, query_state):
    flash = NorFlash()
    baseline = bytearray((index * 13 + 7) & 0xFF for index in range(0x1000))
    before = bytes(baseline)

    def bus_read(offset, width):
        result = flash.read_override(offset, width)
        return int.from_bytes(baseline[offset:offset + width], 'little') if result is None else result

    flash.command(0, 2, 0xF0)
    for _ in range(2):
        assert bus_read(0, 4) == int.from_bytes(before[:4], 'little')
        commands(flash, sequence)
        assert flash.state == query_state
        assert bus_read(0, 2) == 0x01
        assert bus_read(2, 2) == 0x227E
        assert bus_read(0, 2) == 0x01
        flash.command(0, 2, exit_command)
        assert flash.state == 'ARRAY'
        assert bytes(baseline) == before
        assert bus_read(2, 2) == int.from_bytes(before[2:4], 'little')
    assert len(flash.snapshot()['recent_commands']) == 1 + 2 * (len(sequence) + 1)


def test_identity_is_explicit_policy_and_configurable():
    flash = NorFlash(0x20, 0x1234)
    commands(flash, AMD_QUERY)
    assert flash.read_override(0, 2) == 0x20
    assert flash.read_override(2, 2) == 0x1234
    snapshot = flash.snapshot()
    assert snapshot['physical_chip'] == 'UNKNOWN'
    assert snapshot['policy'] == 'configured-identification-only'


@pytest.mark.parametrize('prefix,offset,width,value', [
    ((), 0, 1, 0xF0), ((), 0, 4, 0xF0), ((), 1, 2, 0xF0),
    ((), 2, 2, 0xF0), ((), 0, 2, 0xFF), ((), 0, 2, 0x90),
    ((), 0xAAA, 2, 0x80), ((), 0xAAA, 2, 0xA0),
    (AMD_QUERY[:1], 0x555, 2, 0x55),
    (AMD_QUERY[:1], 0xAAA, 2, 0x90),
    (AMD_QUERY[:2], 0xAAA, 2, 0xA0),
    (AMD_QUERY, 0, 2, 0xFF),
    (INTEL_QUERY[:1], 0xAAA, 2, 0x90),
    (INTEL_QUERY, 0, 2, 0xF0),
    ((), 0, True, 0xF0), ((), False, 2, 0xF0),
    ((), 0, 2, -1), ((), 0, 2, 0x10000),
])
def test_unknown_width_address_command_or_protocol_traps_without_state_change(
        prefix, offset, width, value):
    flash = NorFlash()
    commands(flash, prefix)
    before = flash.state
    with pytest.raises(Trap, match='Unsupported OT208 NOR access'):
        flash.command(offset, width, value)
    assert flash.state == before
    assert flash.recent_commands[-1] == dict(offset=offset, width=width, value=value, state=before)


@pytest.mark.parametrize('offset,width', [(0, 1), (0, 4), (1, 2), (4, 2), (0x1C, 2)])
@pytest.mark.parametrize('sequence', [AMD_QUERY, INTEL_QUERY])
def test_unknown_identification_offsets_and_widths_do_not_return_array_or_zero(offset, width, sequence):
    flash = NorFlash()
    commands(flash, sequence)
    with pytest.raises(Trap, match='Unsupported OT208 NOR access'):
        flash.read_override(offset, width)


def test_bounded_command_history_snapshot_is_independent():
    flash = NorFlash(history_limit=2)
    for _ in range(3):
        flash.command(0, 2, 0xF0)
    snapshot = flash.snapshot()
    assert len(snapshot['recent_commands']) == 2
    snapshot['recent_commands'][0]['value'] = 0
    assert flash.recent_commands[0]['value'] == 0xF0


def test_bounded_amd_program_uses_sector_relative_unlock_and_returns_array_operation():
    flash = NorFlash(writable_regions=((0x3A0000, 0x3F8000),))
    commands(flash, ((0x3A0AAA, 0xAA), (0x3A0554, 0x55), (0x3A0AAA, 0xA0)))
    assert flash.state == 'AMD_PROGRAM'
    assert flash.command(0x3A0000, 2, 1) == ('program', 0x3A0000, 1)
    assert flash.state == 'ARRAY' and flash.command_base == 0
    # Protocol receipt alone is not an array commit; the bus owns that count.
    assert flash.program_requests == 1 and flash.programmed_halfwords == 0


def test_program_data_is_not_interpreted_as_command_and_target_is_bounded():
    flash = NorFlash(writable_regions=((0x3000, 0x4000),))
    commands(flash, ((0x3AAA, 0xAA), (0x3554, 0x55), (0x3AAA, 0xA0)))
    for offset, width in ((0x2FFE, 2), (0x4000, 2), (0x3001, 2), (0x3000, 4)):
        with pytest.raises(Trap):
            flash.command(offset, width, 0xF0)
        assert flash.state == 'AMD_PROGRAM'
    assert flash.command(0x3000, 2, 0xF0) == ('program', 0x3000, 0xF0)


def test_relative_unlock_cannot_switch_command_base_mid_sequence():
    flash = NorFlash(writable_regions=((0x3000, 0x6000),))
    flash.command(0x3AAA, 2, 0xAA)
    with pytest.raises(Trap):
        flash.command(0x4554, 2, 0x55)
    assert flash.state == 'AMD_UNLOCK_1'


@pytest.mark.parametrize('regions', [((1, 4),), ((4, 4),), ((4, 2),),
                                     ((0, 0x100000002),), ((False, 4),)])
def test_invalid_writable_geometry_rejected(regions):
    with pytest.raises(ValueError):
        NorFlash(writable_regions=regions)


@pytest.mark.parametrize('options', [
    {'manufacturer_id': -1}, {'device_id': 0x10000},
    {'manufacturer_id': True}, {'device_id': '1'},
    {'history_limit': 0}, {'history_limit': False},
])
def test_invalid_configuration_rejected(options):
    with pytest.raises(ValueError):
        NorFlash(**options)
