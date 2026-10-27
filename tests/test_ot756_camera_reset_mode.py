"""Original reset/mode wire fragments; not native Camera application acceptance."""
from copy import deepcopy

import pytest

from ot756.external_link import SOURCE
from phoneemu.errors import Trap
from ot756_external_reset_state_helpers import reset_boundary
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import architectural_state
from test_ot756_external_link import (link_machine, start, until, advance_epoch,
                                     half, PACKET, RETURN)
from test_ot756_external_link_mode_completion import (consume_mode, request,
                                                      consume_reply)


@pytest.mark.parametrize('stage', ('pending', 'notified', 'irq-acked', 'partial-word',
                                  'payload-read', 'response-pending', 'before-response'))
def test_reset_does_not_make_camera_ready_before_real_final_response(link_machine, stage):
    m = reset_boundary(link_machine, stage)
    link = m.board.external_link
    before = (architectural_state(m), deepcopy(link.camera.summary()),
              deepcopy(m.board.interrupts.snapshot()), m.board.timers.elapsed_ticks)
    link.observe_epoch()
    link.validate_state()
    assert link.camera.mode is None and link.camera.phase == 'closed'
    assert link.camera.opens == 0
    assert (architectural_state(m), link.camera.summary(), m.board.interrupts.snapshot(),
            m.board.timers.elapsed_ticks) == before


def test_native_reset_response_establishes_only_declared_mode_and_no_irq_time_cpu_effect(link_machine):
    m = reset_boundary(link_machine, 'before-response')
    link = m.board.external_link
    before = (architectural_state(m), deepcopy(m.board.interrupts.snapshot()),
              m.board.timers.elapsed_ticks, m.read(0x0315F6B0, 0x80))
    # The original STRH at BBA454 executes. No direct mode API is supplied.
    until(m, 0x03BBA456, budget=10, quantum=10)
    assert (link.camera.mode, link.camera.phase, link.camera.opens) == (1, 'ready', 1)
    assert link.response_code is None
    expected = deepcopy(before[0])
    expected['pc'] += 2
    assert architectural_state(m) == expected
    assert m.board.interrupts.snapshot() == before[1]
    assert m.board.timers.elapsed_ticks == before[2]
    assert m.read(0x0315F6B0, 0x80) == before[3]
    link.validate_state()


def test_original_cached_mode_api_skips_command62_then_sensor_upload_succeeds(link_machine):
    m = reset_boundary(link_machine, 'notified')
    link = m.board.external_link
    consume_mode(m, 1)  # Real native callback stores cached0315F6E6=1.
    assert m.read(0x0315F6E6, 2) == b'\1\0'
    commands = link.commands
    start(m, 0x03B2521E, ((0, 1),))
    until(m, RETURN, budget=10, quantum=100)
    assert m.cpu.reg(0) == 0 and link.commands == commands
    assert not any(r['kind'] == 'command' and r['opcode'] == 0x62 for r in link.history)
    # Exact first actual Camera012 sensor upload: thirteen native sensor words.
    words = [0xD, 0x950, 0x11A1, 0x1308, 0x153F, 0x1638, 0x1703,
             0x1834, 0x1985, 0x4000, 0x440E, 0x4520, 0x4728, 0x4820]
    request(m, 0x21, words)
    assert link.camera.mode == 1 and link.camera.sensor_writes == 13
    assert link.camera.configuration is None and link.camera.frame_kind is None
    link.validate_state()


@pytest.mark.parametrize('mode', (1, 2, 3))
def test_explicit_mode_completion_does_not_open_camera_twice(link_machine, mode):
    m = reset_boundary(link_machine, 'completed')
    link = m.board.external_link
    before = link.camera.opens
    request(m, 0x62, [mode])
    expected = before + int(mode == 1)
    advance_epoch(m)
    start(m, 0x03B24CE6)
    until(m, 0x03B24D16, budget=10, quantum=50)
    consume_reply(m)
    advance_epoch(m)
    consume_mode(m, mode)
    assert link.camera.mode == mode and link.camera.opens == expected
    link.validate_state()


def test_sensor_command_before_reset_response_still_rejects(link_machine):
    m = reset_boundary(link_machine, 'response-pending')
    link = m.board.external_link
    before = (deepcopy(link.camera.summary()), link.commands,
              deepcopy(m.board.interrupts.snapshot()), m.board.timers.elapsed_ticks)
    with pytest.raises(Trap, match='native camera mode'):
        link.camera.request(0x21, [1, 0x1200])
    assert (link.camera.summary(), link.commands, m.board.interrupts.snapshot(),
            m.board.timers.elapsed_ticks) == before
    assert not m.board.interrupts.causes & (1 << SOURCE)


def test_older_response_cannot_complete_a_later_reset(link_machine):
    m = reset_boundary(link_machine, 'response-pending')
    link = m.board.external_link
    start(m, 0x03B2548A)
    until(m, 0x03B25492, budget=10, quantum=10)
    advance_epoch(m, 1000)
    start(m, 0x03B2549C)
    until(m, 0x03B254A0, budget=10, quantum=10)
    assert link.resets == 2 and link.camera.mode is None
    assert any(p['kind'] == 'event' and p['code'] == 0x63 for p in link.pending)
    half(m, PACKET, 0x63)
    half(m, PACKET + 0x40, 0)
    start(m, 0x03BBA418, ((0, PACKET),))
    until(m, RETURN, budget=10, quantum=100)
    assert link.response_code is None and link.camera.mode is None
    assert link.camera.opens == 0
    advance_epoch(m)
    consume_mode(m, 1)
    assert link.camera.mode == 1 and link.camera.opens == 1
    link.validate_state()
