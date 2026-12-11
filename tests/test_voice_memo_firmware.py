"""Exercise the original W5200 Clear hold with a local SIM and no host window."""
import os
from time import monotonic

import pytest
from unicorn import UC_HOOK_CODE

from w5200.config import load_config
from w5200.input import PhysicalKeyMap, scancode_names
from w5200.session import RuntimeSession
from w5200.trace import Trace


def test_held_clear_opens_native_voice_memo_from_home(tmp_path, monkeypatch):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')

    context_reads = []

    class VoiceMemoTrace(Trace):
        def __call__(self, category, event, **fields):
            if (category, event) == ('cpu', 'voice_memo_context_load'):
                context_reads.append(fields)
            super().__call__(category, event, **fields)

    monkeypatch.setattr('w5200.session.Trace', VoiceMemoTrace)
    config = load_config()
    config['sim']['inserted'] = True
    config['nvram'].update(path=str(tmp_path / 'isolated.nv'), fresh=True)
    config['audio'].update(playback=False, wav_dump=False)
    session = RuntimeSession(firmware, config, tmp_path / 'captures', categories='cpu,key,lcd')
    machine = session.machine
    before_home_frame = None

    def render_home(_uc, _pc, _width, _data):
        nonlocal before_home_frame
        if machine.cpu.reg(0) == 1:
            before_home_frame = machine.display.counts['main']

    home_render_site = machine.code_base + 0x1342C0
    machine.uc.hook_add(UC_HOOK_CODE, render_home, begin=home_render_site, end=home_render_site)
    keys = PhysicalKeyMap(config['input'])
    backspace = scancode_names()['Backspace']

    def run_until(condition, timeout):
        deadline = monotonic() + timeout
        while not condition():
            assert monotonic() < deadline, 'Native firmware did not reach the expected UI state'
            machine.run(1, realtime=True)

    def home_ready():
        return (machine.network.registered and before_home_frame is not None
                and machine.display.counts['main'] > before_home_frame
                and machine.u32(0x08131F20) == 0
                and machine.read(0x081320E4, 1) == b'\x01')

    try:
        run_until(home_ready, 90)
        home = machine.display.frames['main'].digest
        machine.queue_key(*keys.transition(backspace, 1))
        run_until(lambda: context_reads and machine.display.frames['main'].digest != home, 15)
        assert len(context_reads) == 1
        read = context_reads[0]
        assert (read['pc'], read['width'], read['task']) == (0x011F3ECE, 1, 64)
        assert read['address'] == read['context_pointer'] + 0x0E
        assert any(source['code'] == 15 for source in machine.callbacks.matrix_sources)
        assert machine.milestones['frame_after_key']
        machine.queue_key(*keys.transition(backspace, 0))
        run_until(lambda: machine.callbacks.completed_keys == 2, 10)
    finally:
        session.close('voice_memo_hold_test')
