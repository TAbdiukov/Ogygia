"""Rapid-click validation must use whole host clicks and native event evidence."""
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return import_module('validate_ot715_fast_keypad')


def test_fast_sequence_posts_every_press_release_before_any_guest_run(tool):
    events = []
    pg = SimpleNamespace(MOUSEBUTTONDOWN=1, MOUSEBUTTONUP=2,
        event=SimpleNamespace(post=events.append,
            Event=lambda kind, **fields: SimpleNamespace(type=kind, **fields)))
    positions = {'*': (10, 10), '#': (20, 10), '0': (30, 10), '6': (40, 10)}
    window = SimpleNamespace(pg=pg, buttons=[(SimpleNamespace(center=point), key, '')
                                             for key, point in positions.items()])
    for key in tool.SEQUENCE:
        tool.post_click(window, key)
    assert len(events) == 10
    assert [(event.type, event.button, event.pos) for event in events] == [
        (kind, 1, positions[key]) for key in '*#06#' for kind in (1, 2)]


def test_delivery_requires_original_ui_event_kind_and_flags(tool):
    rows = [dict(name='ui_key', logical=10, event_id=0x1680, flags=8),
            dict(name='ui_key', logical=11, event_id=0x1682, flags=8),
            dict(name='ui_key', logical=6, event_id=0x1680, flags=0),
            dict(name='different', logical=0, event_id=0x1680, flags=8)]
    assert tool.delivered_logicals(rows, 0x1680) == [10]
    assert tool.delivered_logicals(rows, 0x1682) == [11]


def test_visible_identity_rejects_getter_without_rendered_native_lcd(tool):
    run = SimpleNamespace(machine=SimpleNamespace())
    assert not tool.visible_identity(run, SimpleNamespace(completed=[]))
    assert not tool.visible_identity(run, SimpleNamespace(completed=[{'ascii': 'invalid'}]))
