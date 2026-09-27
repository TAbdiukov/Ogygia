"""Startup sequence follows bounded native allocations when SIM changes heap order."""
import struct

import pytest

from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_dsp_stream_data_guard import data_request
from test_ot715_dsp_stream_data import FIRST, SECOND
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_sound_endpoint import prepare_eof, stream_packets


SIM_ALLOCATION = (0x0300A8B8, 0x0300A8CC, 0x030132B4)
OTHER_ALLOCATION = (0x03010000, 0x03010020, 0x03010200)


def relocate(machine, endpoint, allocation, *, eof=False):
    control, ring, buffer = allocation
    descriptor = struct.pack('<4HI', 504, 0 if eof else 86, 112 if eof else 14,
                             112 if eof else 100, buffer)
    machine.w32(0x03098718, control)
    machine.w32(control + 12, ring)
    machine.write(ring, descriptor)
    machine.write(buffer, endpoint.expected)


@pytest.mark.parametrize('allocation', [SIM_ALLOCATION, OTHER_ALLOCATION])
def test_first_original_data_publication_pins_dynamic_allocation_after_all_validation(guarded, allocation):
    machine, guard = guarded
    data_request(machine, guard)
    relocate(machine, guard.sound_endpoint, allocation)
    before = machine.cpu.snapshot(), machine.read(0x03000000, 0x200000)
    assert guard(FIRST)
    assert guard.sound_endpoint.allocation is None
    guard.staged(FIRST)
    assert guard.sound_endpoint.allocation == allocation
    assert guard.stream_data_inflight == FIRST and guard.stream_data_read_cursor == 14
    assert before == (machine.cpu.snapshot(), machine.read(0x03000000, 0x200000))
    # Publication retains its proof while native state can advance during delay.
    machine.w32(0x03098718, 0)
    assert guard(FIRST)
    guard.completed(FIRST)


def test_later_stream_packets_cannot_switch_to_another_valid_allocation(guarded):
    machine, guard = guarded
    data_request(machine, guard)
    relocate(machine, guard.sound_endpoint, SIM_ALLOCATION)
    guard.staged(FIRST)
    guard.completed(FIRST)
    data_request(machine, guard, SECOND)
    relocate(machine, guard.sound_endpoint, OTHER_ALLOCATION)
    with pytest.raises(Trap, match='allocation changed'):
        guard.staged(SECOND)
    assert guard.stream_data_consumed == 1


@pytest.mark.parametrize('mutation', ['control-low', 'control-end', 'unaligned-control',
                                     'ring-low', 'ring-end', 'unaligned-ring',
                                     'buffer-low', 'buffer-end', 'control-ring-overlap',
                                     'buffer-ring-overlap', 'original-source'])
def test_unbounded_or_overlapping_allocations_and_wrong_original_source_are_rejected(guarded, mutation):
    machine, guard = guarded
    data_request(machine, guard)
    control, ring, buffer = SIM_ALLOCATION
    relocate(machine, guard.sound_endpoint, SIM_ALLOCATION)
    if mutation.startswith('control-') and mutation != 'control-ring-overlap':
        machine.w32(0x03098718, 0x02FFFFFF if mutation == 'control-low' else 0x031FFFF4)
    elif mutation == 'unaligned-control': machine.w32(0x03098718, control + 1)
    elif mutation == 'ring-low': machine.w32(control + 12, 0x02FFFFFC)
    elif mutation == 'ring-end': machine.w32(control + 12, 0x031FFFF8)
    elif mutation == 'unaligned-ring': machine.w32(control + 12, ring + 1)
    elif mutation == 'buffer-low': machine.w32(ring + 8, 0x02FFFFFF)
    elif mutation == 'buffer-end': machine.w32(ring + 8, 0x03200000 - 500)
    elif mutation == 'control-ring-overlap':
        machine.w32(control + 12, control)
        machine.w32(control + 8, buffer)
    elif mutation == 'buffer-ring-overlap': machine.w32(ring + 8, ring)
    else: machine.write(guard.sound_endpoint.STAGING, b'X')
    with pytest.raises(Trap, match='allocation|original exhausted'):
        guard.staged(FIRST)
    assert guard.sound_endpoint.allocation is None
    assert guard.stream_data_consumed == 0 and guard.stream_data_inflight is None


def test_terminal_completion_uses_the_retained_dynamic_ring_and_source_eof(guarded):
    machine, guard = guarded
    endpoint = guard.sound_endpoint
    prepare_eof(machine, endpoint)
    relocate(machine, endpoint, SIM_ALLOCATION, eof=True)
    endpoint.start(endpoint.BOOT_STREAM_BATCH)
    for packet in stream_packets(endpoint)[:-1]:
        assert endpoint.receive(packet) is None
    assert endpoint.allocation == SIM_ALLOCATION
    assert endpoint.receive(stream_packets(endpoint)[-1]) == (0x02B7, 0)
    endpoint.ack(stream_packets(endpoint)[-1])
    assert endpoint.completions == endpoint.acknowledgements == 1
