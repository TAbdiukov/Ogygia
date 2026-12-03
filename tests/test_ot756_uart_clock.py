"""UART source-clock policy over hardware queues; no guest RAM/CPU fixtures."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile, load_profile
from ot756.uart import BASES, CHAR_SCALE, PHASE_SCALE, clock_multiplier
from phoneemu.savestates import _identity, _json, _matches_identity
from test_ot756_clock_control import clock_board  # noqa:F401


@pytest.mark.parametrize('factor', (1, 2, 16, 64))
def test_uart_clock_profile_roundtrips_and_default_preserves_snapshot(factor, tmp_path):
    import json
    profile = OT756Profile(virtual_uart_clock_multiplier=factor)
    snapshot = profile.snapshot()
    assert snapshot.get('virtual_uart_clock_multiplier', 1) == factor
    assert ('virtual_uart_clock_multiplier' in snapshot) is (factor != 1)
    path = tmp_path / 'uart-clock.json'
    path.write_text(json.dumps(snapshot), encoding='utf-8')
    assert load_profile(path) == profile
    assert OT756Profile().snapshot() == OT756Profile(virtual_uart_clock_multiplier=1).snapshot()


@pytest.mark.parametrize('factor', (None, False, True, 0, -1, 65, 1.0, '16', [], {}))
def test_uart_clock_requires_bounded_exact_integer(factor):
    with pytest.raises(ValueError, match='virtual_uart_clock_multiplier'):
        OT756Profile(virtual_uart_clock_multiplier=factor)


def configured(board, factor=1, index=0, line=0x70, divisor=0x29):
    """Declare hardware configuration only; all guest access is forbidden."""
    machine = board.machine
    machine.profile = OT756Profile(virtual_uart_clock_multiplier=factor)
    machine.pending = machine.device_transaction = None
    machine.read = lambda *_: pytest.fail('UART wire clock inspected guest memory')
    board.configuration.update({BASES[index]+o: v for o, v in zip((8, 12, 16, 20),
        (line, divisor >> 8, divisor & 255, 0x79))})
    board.requested_clock_mask |= 1 << (2+index)
    uart = board.uart
    uart._activate(index)
    port = uart.ports[index]
    port['line'], port['divisor'] = line, divisor
    uart._sync(index)
    uart.validate_state()
    return uart, port


def queue(uart, port, index=0, tx=b'', rx=b''):
    # These are host-model FIFO/wire inputs, never a native ring or RAM write.
    port['tx'].extend(tx)
    port['tx_enqueued'] += len(tx)
    port['wire'].extend(rx)
    port['rx_accepted'] += len(rx)
    uart._start(index)
    uart._sync(index)
    uart.validate_state()


def advance(board, ticks):
    # Advance only the explicitly declared board origin and this UART observer.
    board.timers.elapsed_ticks += ticks
    board.timers.epochs += 1
    board.uart.advance(board.timers.elapsed_ticks, board.timers.epochs)
    board.uart.validate_state()


@pytest.mark.parametrize('factor', (1, 2, 16, 64))
@pytest.mark.parametrize('index', (0, 1))
def test_multiplier_changes_only_local_wire_phase_and_completed_input_bytes(clock_board, factor, index):
    board = clock_board
    uart, port = configured(board, factor, index=index)
    queue(uart, port, index=index, tx=b'ABC', rx=b'xyz')
    before = deepcopy(board.configuration), board.requested_clock_mask
    advance(board, 1)
    assert port['clock_units'] == PHASE_SCALE*factor
    count = min(3, factor//32)
    assert bytes(port['output']) == b'ABC'[:count]
    assert bytes(port['rx']) == b'xyz'[:count]
    assert port['tx_completed'] == port['rx_arrived'] == count
    assert (board.configuration, board.requested_clock_mask) == before
    assert board.timers.elapsed_ticks == board.timers.epochs == 1
    assert uart.ports[1-index]['clock_units'] == 0
    assert uart.summary().get('clock_multiplier', 1) == factor


def test_default_phase_and_summary_equal_an_older_profile_without_option(clock_board):
    board = clock_board
    uart, port = configured(board)
    queue(uart, port, tx=b'Q', rx=b'R')
    advance(board, 7)
    before = deepcopy(port), uart.summary()
    board.machine.profile = SimpleNamespace(virtual_sound=True)
    uart.validate_state()
    assert clock_multiplier(board.machine.profile) == 1
    assert (port, uart.summary()) == before
    advance(board, 25)
    assert uart.drain_tx(0, 10) == b'Q' and bytes(port['rx']) == b'R'
    assert 'clock_multiplier' not in uart.summary()


@pytest.mark.parametrize('disabled', ('enable', 'clock'))
def test_clock_and_enable_pause_scaled_phase_without_catchup(clock_board, disabled):
    board = clock_board
    uart, port = configured(board, 16)
    queue(uart, port, tx=b'Q', rx=b'R')
    advance(board, 1)
    before = deepcopy(port)
    if disabled == 'enable':
        board.configuration[BASES[0]+20] &= ~1
    else:
        board.requested_clock_mask &= ~4
    advance(board, 1000)
    assert port == before
    if disabled == 'enable':
        board.configuration[BASES[0]+20] |= 1
    else:
        board.requested_clock_mask |= 4
    advance(board, 1)
    assert uart.drain_tx(0, 10) == b'Q' and bytes(port['rx']) == b'R'
    assert port['clock_units'] == 32*PHASE_SCALE


@pytest.mark.parametrize('line,divisor', ((0x10, 20), (0x70, 41), (0x7A, 83), (0x30, 255)))
def test_native_frame_and_divisor_still_define_fractional_completion(clock_board, line, divisor):
    board = clock_board
    uart, port = configured(board, 16, line=line, divisor=divisor)
    queue(uart, port, tx=b'Q')
    bits = 1+5+((line >> 5)&3)+bool(line & 2)+1+bool(line & 8)
    duration = CHAR_SCALE*(divisor+1)*bits
    tick_units = 16*PHASE_SCALE
    ticks = (duration+tick_units-1)//tick_units
    if ticks > 1:
        advance(board, ticks-1)
    assert port['tx_completed'] == 0 and port['tx_due'] == duration
    assert port['clock_units'] == (ticks-1)*tick_units
    advance(board, 1)
    assert uart.drain_tx(0, 10) == b'Q'


def test_scaled_receive_timeout_and_fifo_overrun_remain_real_hardware_events(clock_board):
    board = clock_board
    uart, port = configured(board, 16)
    queue(uart, port, rx=b'Q')
    advance(board, 2)
    assert bytes(port['rx']) == b'Q' and not port['timed_out']
    assert port['timeout_due'] == 32*PHASE_SCALE + CHAR_SCALE*42*32
    advance(board, 6)
    assert not port['timed_out']
    advance(board, 1)
    assert port['timed_out'] and port['timeout_due'] is None
    queue(uart, port, rx=bytes(range(16)))
    advance(board, 32)
    assert len(port['rx']) == 16 and port['rx_overruns'] == 1 and port['errors'] & 4
    assert bytes(port['rx']) == b'Q'+bytes(range(15))


def test_clock16_at_115200_is_six_characters_per_four_tick_epoch(clock_board):
    board = clock_board
    uart, port = configured(board, 16, divisor=0x0D)
    queue(uart, port, rx=bytes(range(18)))
    advance(board, 4)
    assert bytes(port['rx']) == bytes(range(6)) and port['rx_overruns'] == 0
    advance(board, 4)
    assert bytes(port['rx']) == bytes(range(12)) and port['rx_overruns'] == 0
    # With no native ISR in this model-only check, the unchanged FIFO fills.
    advance(board, 4)
    assert bytes(port['rx']) == bytes(range(16)) and port['rx_overruns'] == 2


def test_clock_policy_binds_current_state_and_rejects_absent_or_other_factor():
    profile = OT756Profile(virtual_uart_clock_multiplier=16)
    machine = SimpleNamespace(profile=profile, firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    config = state.configuration(machine)
    previous, = state.configuration_variants(machine)
    assert previous == state._before_baseline_jpeg_configuration(config)
    assert previous['profile'] == config['profile']
    for compatible in (config, previous):
        for other in (1, 2, 64):
            changed = deepcopy(compatible)
            changed['profile'] = replace(profile, virtual_uart_clock_multiplier=other).snapshot()
            identity = dict(_identity(machine, state), configuration_sha256=sha256(_json(changed)).hexdigest())
            assert not _matches_identity(machine, state, identity)


def test_scaled_clock_upper_bound_and_mistyped_live_policy_are_rejected(clock_board):
    board = clock_board
    uart, port = configured(board, 16)
    advance(board, 1)
    port['clock_units'] += 1
    with pytest.raises(ValueError, match='port shape/scalars'):
        uart.validate_state()
    port['clock_units'] -= 1
    board.machine.profile = SimpleNamespace(virtual_uart_clock_multiplier=True)
    with pytest.raises(ValueError, match='clock multiplier'):
        uart.validate_state()
