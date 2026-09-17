"""Typing waits for the original editor, its render, and committed input."""
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def editor(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    from validate_text_input import NativeSmsEditorProbe
    words = {0x08139958: 0x08001000, 0x08001000: 0x01207211,
             0x08001004: 58, 0x08001010: 0x08002000,
             0x08003000: 0x08004000, 0x08141A40: 0}
    data = {(0x08004000, 2): b'\x0b\x23', (0x08141962, 1): b'\x00'}
    removed = []
    machine = SimpleNamespace(code_base=0x00FFFFF8,
        config={'memory': {'ram_base': 0x08000000, 'ram_size': 0x200000}},
        cpu=SimpleNamespace(reg=lambda number: 0x08003000),
        uc=SimpleNamespace(hook_add=lambda *args, **kwargs: 7, hook_del=removed.append),
        display=SimpleNamespace(counts={'main': 5}),
        u32=lambda address: words[address], read=lambda address, size: data[(address, size)])
    probe = NativeSmsEditorProbe(machine)
    yield SimpleNamespace(probe=probe, machine=machine, words=words, data=data)
    probe.close()
    probe.close()
    assert removed == [7]


def test_editor_requires_original_render_followed_by_a_later_lcd_flush(editor):
    assert editor.probe.ready_after(0) is None
    editor.probe._on_handler(None, 0, 0)
    assert editor.probe.ready_after(0) is None
    editor.machine.display.counts['main'] += 1
    assert editor.probe.ready_after(0) == dict(handle=58, state=0x08002000,
        serial=1, frame_before=5, flushed_frame=6)
    assert editor.probe.ready_after(1) is None


@pytest.mark.parametrize('blocked', ['menu', 'unrelated-event', 'held-key', 'deferred-layout', 'replaced-editor'])
def test_transient_state_cannot_authorize_typing(editor, blocked):
    if blocked == 'menu':
        editor.words[0x08001000] = 0x011DE337
    if blocked == 'unrelated-event':
        editor.data[(0x08004000, 2)] = b'\x09\x23'
    editor.probe._on_handler(None, 0, 0)
    editor.machine.display.counts['main'] += 1
    if blocked == 'held-key':
        editor.data[(0x08141962, 1)] = b'\x01'
    if blocked == 'deferred-layout':
        editor.words[0x08141A40] = 0x06B7
    if blocked == 'replaced-editor':
        editor.words[0x08001004] = 59
    assert editor.probe.ready_after(0) is None
