"""Continuous raw AT input must not starve the original tick and key helpers."""
import os

import pytest

from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace


def test_native_invalid_at_stream_shares_time_with_phone_input(tmp_path):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')
    config = load_config()
    config['nvram'].update(path=None, fresh=True, read_only=False)
    config['audio'].update(playback=False, wav_dump=False)
    config['display']['dump_frames'] = False
    trace = Trace(tmp_path, 'at,key,timer,assertion')
    machine = Machine(firmware, config, trace)
    try:
        assert not config['input']['allow_any']
        machine.at.receive(b'AT\r')
        response = bytearray()
        for _ in range(500):
            machine.run(1)
            response.extend(machine.at.drain_tx(65536))
            if b'\r\nOK\r\n' in response and not machine.at.active:
                break
        assert b'\r\nOK\r\n' in response
        machine.run(10)
        ticks = machine.callbacks.ticks
        keys = machine.callbacks.completed_keys
        received = machine.key_received_count
        machine.queue_key(6, 1, 'Numpad7')
        machine.queue_key(6, 0, 'Numpad7')
        response.clear()
        # Maintain pressure across many allocator/send/return cycles. This is
        # raw endpoint input: no script serialization or terminal-response guess.
        for _ in range(240):
            if machine.at.snapshot()['host_rx_buffered'] < 1024:
                assert machine.at.receive(b'ATTHISDOESNOTEXIST\r' * 10) == 190
            machine.run(1)
            response.extend(machine.at.drain_tx(65536))
        assert b'\r\nERROR\r\n' in response
        assert machine.callbacks.ticks >= ticks + 5
        assert machine.callbacks.completed_keys == keys + 2
        assert machine.key_received_count == received + 2
        machine.at.clear_host_input()
        for _ in range(200):
            machine.run(1)
            machine.at.drain_tx(65536)
            if not machine.at.active and not machine.callbacks.active and not machine.callbacks.queue:
                break
        assert not machine.at.active and not machine.callbacks.queue
        assert machine.callbacks.active is None
        assert machine.at.receive(b'AT\r') == 3
        response.clear()
        for _ in range(100):
            machine.run(1)
            response.extend(machine.at.drain_tx(65536))
            if b'\r\nOK\r\n' in response and not machine.at.active:
                break
        assert b'\r\nOK\r\n' in response
        assert machine.at.snapshot()['host_rx_buffered'] == 0
        assert not machine.at.snapshot()['host_tx_overflow']
    finally:
        machine.audio.close()
        trace.close()
