"""Synthetic analog data consumed by unchanged external calibration routines."""
import struct

import pytest

from ot715.factory_resources import (
    ANALOG_ANCHORS, ANALOG_BATTERY_SAMPLE, ANALOG_CACHE_BASE, ANALOG_CACHE_LAYOUT,
    ANALOG_FIELDS, ANALOG_ID_SAMPLE, ANALOG_INIT_PC, ANALOG_INVERSE_PC,
    ANALOG_TYPE_GLOBAL, ANALOG_TYPE_PCS,
)
from ot715.detection_resources import DETECTION_FIELDS
from phoneemu.errors import Trap

from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def analog(abi):
    assert open_tag(abi, 0x11) == 0
    assert abi.read(0x0308464E, 2) == b'\0\0'
    return abi


def initialize_analog(machine):
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(ANALOG_INIT_PC | 1)
    assert machine.run(10, quantum=10000) == 'returned'
    assert machine.cpu.reg(13) == 0x00100FF0
    assert machine.cpu.reg(0) == 4
    assert machine.factory_fallback.analog_ready


def test_external_analog_resource_widths_match_native_compiled_indices(analog):
    for index, expected in ANALOG_FIELDS.items():
        if index in DETECTION_FIELDS or index == 0x17:
            # Context-bound thresholds and1117 are covered by original caller
            # and width checks in detection_resources/analog_delay tests.
            # Their unrestricted ABI getters are deliberately rejected.
            continue
        assert analog.call(0x03C215BC, 0, 0x1100 + index, 0x00100084) == 0
        pointer = analog.u32(0x00100084)
        assert analog.call(0x03C21620, 0, 0x1100 + index, 0x00100088) == 0
        assert analog.u32(0x00100088) == len(expected)
        assert analog.read(pointer, len(expected)) == expected
        if index in ANALOG_CACHE_LAYOUT or index in (0, 1):
            assert pointer % 2 == 0
    assert analog.read(0x03A00000, len(analog.firmware.data)) == analog.firmware.data


def test_external_original_analog_initialization_converts_all_four_rows(analog):
    analog.write(ANALOG_CACHE_BASE - 2, b'BE')
    analog.write(ANALOG_CACHE_BASE + 168, b'AF')
    unaligned = analog.cpu.unaligned_loads
    initialize_analog(analog)
    assert analog.cpu.unaligned_loads == unaligned
    assert analog.read(ANALOG_CACHE_BASE - 2, 2) == b'BE'
    assert analog.read(ANALOG_CACHE_BASE + 168, 2) == b'AF'
    anchor, other = ANALOG_ANCHORS
    for index, offset in ANALOG_CACHE_LAYOUT.items():
        values = struct.unpack('<' + str(len(ANALOG_FIELDS[index]) // 2) + 'H', ANALOG_FIELDS[index])
        actual = struct.unpack('<' + str(len(values)) + 'H', analog.read(
            ANALOG_CACHE_BASE + offset, len(values) * 2))
        expected = tuple(((anchor - other) * (value - 1364) + 358 * anchor) // 358
                         for value in values)
        assert actual == expected
        assert all(0 < value < 1023 for value in actual)
        if index == 0x5F:
            for row in range(4):
                points = actual[row * 7:(row + 1) * 7]
                assert all(a < b for a, b in zip(points, points[1:]))
    assert analog.factory_fallback.snapshot()['analog']['initializations'] == 1
    assert analog.read(0x03A00000, len(analog.firmware.data)) == analog.firmware.data


@pytest.mark.parametrize('normalized,expected', [(0, 37), (1006, 600), (1364, 800), (1835, 1023)])
def test_external_forward_calibration_executes_original_signed_math_and_clamp(analog, normalized, expected):
    anchor, other = ANALOG_ANCHORS
    assert analog.call(0x03C077C4, anchor - other, 358, 358 * anchor, normalized) == expected


@pytest.mark.parametrize('sample,expected', [(0, 0), (600, 1006), (763, 1298), (800, 1364), (1023, 1763)])
def test_external_inverse_calibration_uses_distinct_native_resource_anchors(analog, sample, expected):
    assert analog.call(ANALOG_INVERSE_PC, sample) == expected
    assert analog.factory_fallback.analog_conversions == 1


@pytest.mark.parametrize('battery_type', range(4))
def test_external_native_gauge_interpolates_bounded_rows_without_hle_return(analog, battery_type):
    initialize_analog(analog)
    analog.write(ANALOG_TYPE_GLOBAL, bytes((battery_type,)))
    for sample, percent in ((0, 0), (ANALOG_BATTERY_SAMPLE, 71), (800, 100)):
        assert analog.call(0x03C07FB2, sample) == percent
    assert analog.factory_fallback.analog_type_lookups >= 3


@pytest.mark.parametrize('pc', [ANALOG_TYPE_PCS[0], 0x03C07FBE, 0x03C080BC, ANALOG_TYPE_PCS[-1]])
def test_external_analog_cached_type_index_cannot_cross_four_row_bounds(analog, pc):
    initialize_analog(analog)
    analog.write(ANALOG_TYPE_GLOBAL, b'\x04')
    with pytest.raises(Trap, match='battery type 4 is outside the four supplied rows'):
        analog.call(pc)


@pytest.mark.parametrize('mutation', ['anchor', 'curve', 'code', 'converted-cache'])
def test_external_analog_consumers_reject_changed_data_or_code(analog, mutation):
    initialize_analog(analog)
    if mutation in ('anchor', 'curve'):
        index = 0 if mutation == 'anchor' else 0x5F
        pointer, _ = analog.factory_fallback.analog_fields[index]
        original = analog.read(pointer, 1)[0]
        analog.write(pointer, bytes((original ^ 1,)))
        message = 'synthetic analog field'
    elif mutation == 'code':
        original = analog.read(ANALOG_INVERSE_PC, 1)[0]
        analog.write(ANALOG_INVERSE_PC, bytes((original ^ 1,)))
        message = 'analog runtime native-code guard failed'
    else:
        analog.write(ANALOG_CACHE_BASE, b'\0\0')
        message = 'converted thresholds changed'
    with pytest.raises(Trap, match=message):
        analog.call(0x03C07FB2, ANALOG_BATTERY_SAMPLE)


@pytest.mark.parametrize('sample,provisional', [(32, 1), (ANALOG_ID_SAMPLE, 2), (256, 0), (64, 5)])
def test_external_id_classifier_preserves_original_final_type_one_override(analog, sample, provisional):
    observed = []

    def before_native_override(uc, address, size, data):
        observed.append(analog.read(0x001000A0, 1)[0])

    hook = analog._code_hook(before_native_override, 0x03C09E58)
    try:
        analog.write(0x001000A0, b'\xff')
        analog.call(0x03C09DFC, sample, 0x001000A0)
    finally:
        analog.uc.hook_del(hook)
    assert observed == [provisional]
    assert analog.read(0x001000A0, 1) == b'\x01'
    assert analog.read(0x03A00000, len(analog.firmware.data)) == analog.firmware.data
