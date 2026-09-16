"""A startup frame/key map is insufficient evidence to send the first UI key."""
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def idle(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    from ui_validation_probe import NativeIdleProbe
    words = {0x08131F20: 0, 0x08141A48 + 8 * 21: 0x08001000}
    data = {0x081320E4: b'\x01', 0x08001000: b'\x15\x00', 0x08001002: b'\x8f\x21'}
    hooks, removed = [], []
    machine = SimpleNamespace(code_base=0x00FFFFF8, virtual_ticks=200,
        cpu=SimpleNamespace(reg=lambda index: 1),
        uc=SimpleNamespace(hook_add=lambda *args, **kw: hooks.append((args, kw)) or 7,
                           hook_del=removed.append),
        display=SimpleNamespace(counts={'main':5},
            frames={'main':SimpleNamespace(number=5, digest='welcome')}),
        sim=SimpleNamespace(firmware_ready=True), network=SimpleNamespace(registered=True),
        u32=lambda address: words[address], read=lambda address, size: data[address])
    probe = NativeIdleProbe(machine)
    yield SimpleNamespace(probe=probe, machine=machine, words=words, data=data)
    probe.close()
    probe.close()
    assert removed == [7]
    assert hooks[0][1] == {'begin':0x011342B8, 'end':0x011342B8}


def test_idle_requires_native_home_request_then_later_firmware_flush(idle):
    assert idle.probe.ready() is None  # WELCOME with a committed idle key map.
    idle.probe._on_render(None, 0, 0)
    assert idle.probe.ready() is None  # Request has not reached LCD yet.
    idle.machine.display.frames['main'].number += 1
    idle.machine.display.frames['main'].digest = 'home'
    assert idle.probe.ready() == dict(tick=200, frame_before=5, observed_tick=200,
                                     frame=6, digest='home')
    # A repeat request/identical flush retains cached Frame.number == 6. It
    # must not erase evidence that the first home request reached the display.
    idle.machine.display.counts['main'] = 6
    idle.probe._on_render(None, 0, 0)
    idle.machine.display.counts['main'] = 7
    assert idle.probe.ready()['frame_before'] == 5
    assert idle.probe.ready()['frame'] == 6


@pytest.mark.parametrize('blocked', ['sim', 'network', 'dialog', 'home', 'keys'])
def test_idle_also_requires_original_home_state_and_input_mapping(idle, blocked):
    idle.probe._on_render(None, 0, 0)
    idle.machine.display.frames['main'].number += 1
    if blocked == 'sim': idle.machine.sim.firmware_ready = False
    if blocked == 'network': idle.machine.network.registered = False
    if blocked == 'dialog': idle.words[0x08131F20] = 1
    if blocked == 'home': idle.data[0x081320E4] = b'\x00'
    if blocked == 'keys': idle.data[0x08001002] = b'\x00\x00'
    assert idle.probe.ready() is None
