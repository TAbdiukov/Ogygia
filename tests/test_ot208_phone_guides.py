"""OT-208 operating guides use shared modal chrome without touching the phone."""
import json
from pathlib import Path
import tomllib

import pytest

from phoneemu import host_actions
from test_ot208_shared_window import make_window, window, button, key, post


def click(ui, rect):
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center)


def menu_key(ui, name):
    for kind in (ui.pg.KEYDOWN, ui.pg.KEYUP):
        post(ui, kind, scancode=getattr(ui.pg, 'KSCAN_' + name),
             key=getattr(ui.pg, 'K_' + name))


@pytest.mark.parametrize('variant', ['alnl1-unlocked', 'original'])
def test_ot208_has_no_sim_instructions_in_the_sim_menu(make_window, variant):
    ui, machine = make_window(variant=variant)
    assert tuple(ui.phone_items) == ('reset', 'language')
    assert tuple(ui.sim_items) == ('sim', 'no_sim')
    assert ui.sim_items['sim'].bottom < ui.sim_items['no_sim'].top
    assert ui.sim_menu_rect.contains(ui.sim_items['no_sim'])
    assert ui.language_steps and ui.no_sim_steps
    assert any('Recommended for performance' in step and 'without a SIM' in step
               for step in ui.no_sim_steps)
    assert machine.edges == [] and ui.take_action() is None
    for device_id in ('lg-w5200', 'alcatel-ot715', 'alcatel-ot756'):
        assert host_actions.no_sim_guide(device_id) is None


@pytest.mark.parametrize('topic', ['no_sim', 'language'])
@pytest.mark.parametrize('method', ['mouse', 'keyboard'])
def test_ot208_guides_block_contacts_and_state_actions_and_close(window, topic, method):
    ui, machine = window
    before = (machine.guest_memory, machine.pending_requests)
    tab, items = ('sim', ui.sim_items) if topic == 'no_sim' else ('phone', ui.phone_items)
    click(ui, ui.menu_tabs[tab])
    if method == 'mouse':
        click(ui, items[topic])
    else:
        for _ in range(tuple(items).index(topic)):
            menu_key(ui, 'DOWN')
        menu_key(ui, 'RETURN')
    ui.present()
    assert ui.phone_help_open
    assert ui.no_sim_help_open is (topic == 'no_sim')
    assert ui.language_help_open is (topic == 'language')
    assert ui.screen.get_rect().contains(ui.language_help_rect)
    assert ui.language_help_rect.contains(ui.language_close_rect)
    for scan in ('1', 'F2', 'F3', 'F4', 'F9'):
        key(ui, scan, True)
        key(ui, scan, False)
    post(ui, ui.pg.TEXTINPUT, text='123')
    # A click over the keypad is consumed by the modal, even where it covers a key.
    click(ui, button(ui, '*'))
    assert not machine.edges
    click(ui, ui.menu_tabs['phone'])  # Outside the dialog dismisses it.
    assert not ui.phone_help_open and not ui.menu_open
    assert not machine.edges and not ui.host_commands and ui.take_action() is None
    assert ui.state_slot == 1 and not machine.held
    assert before == (machine.guest_memory, machine.pending_requests)
    # Reopening starts a fresh modal; both dismissal routes work.
    click(ui, ui.menu_tabs[tab])
    click(ui, items[topic])
    if method == 'mouse':
        click(ui, ui.language_close_rect)
    else:
        menu_key(ui, 'ESCAPE')
    assert not ui.phone_help_open and not ui.menu_open and not machine.edges


def test_ot208_guides_are_packaged_with_existing_evidence():
    root = Path(__file__).resolve().parents[1]
    package_files = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf8'))[
        'tool']['setuptools']['data-files']['share/w5200emu/devices/alcatel-ot208']
    for name in ('language-guide.json', 'no-sim-guide.json'):
        guide_path = 'devices/alcatel-ot208/' + name
        assert guide_path in package_files
        guide = json.loads((root / guide_path).read_text(encoding='utf8'))
        assert (root / guide['evidence']).is_file()
