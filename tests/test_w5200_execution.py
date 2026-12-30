"""Exercise the LG slice policy and one-shot image-write restoration."""
import struct

import pytest

from w5200.config import load_config
from w5200.machine import Machine
from w5200.timing import HostTickClock
from w5200.trace import Trace


@pytest.fixture
def machine(tmp_path):
    image = bytearray(0x5000)
    struct.pack_into('<I', image, 0, 0x01000000)
    path = tmp_path / 'synthetic.raw'
    path.write_bytes(image)
    config = load_config()
    config['nvram']['path'] = None
    config['audio']['wav_dump'] = False
    trace = Trace(tmp_path / 'trace')
    machine = Machine(path, config, trace)
    try:
        yield machine
    finally:
        machine.audio.close()
        trace.close()


def test_realtime_slice_bound_starts_with_original_timer(machine, monkeypatch):
    slices = []
    clock = HostTickClock(machine.config['timer']['tick_hz'], clock_ns=lambda: 0)
    machine.host_clock = clock
    monkeypatch.setattr(machine.cpu, 'run', slices.append)
    monkeypatch.setattr(machine, '_timer_ready', lambda: False)
    machine.run(1, realtime=True)
    assert not clock.armed
    monkeypatch.setattr(machine, '_timer_ready', lambda: True)
    machine.run(1, realtime=True)
    assert clock.armed
    machine.run(1)
    assert slices == [100_000, 10_000, 100_000]


def test_image_stores_do_not_accumulate_sparse_hooks(machine, monkeypatch):
    sparse = machine.cpu.native_hooks.sparse_code
    if sparse is None:
        pytest.skip('Optional native sparse-code dispatcher is unavailable')
    observers = len(sparse._nodes)
    monkeypatch.setattr(sparse, 'CALLBACK_LIMIT', observers + 1)
    address = machine.firmware.base + 0xAAA
    program = machine.config['memory']['ram_base']
    # STRH r1,[r0] followed by LDRH r2,[r0].
    machine.write(program, bytes.fromhex('b010c0e1 b020d0e1'))
    machine.cpu.set_reg(0, address)
    machine.cpu.set_reg(1, 0xAA)
    for _ in range(3):
        machine.cpu.branch(program)
        machine.cpu.run(2)
        assert machine.cpu.reg(2) == 0
        assert machine.flash.state == 'UNLOCK1'
        assert machine.flash_restore_hook is None
        assert not machine.flash_restores
    assert len(sparse._nodes) == observers
