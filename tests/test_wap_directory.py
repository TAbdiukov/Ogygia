"""Provider HTML, refresh timing and retention of the last valid directory."""

from dataclasses import replace
import json

import pytest

from phoneemu import wap_compatibility, wap_directory
from phoneemu.gateway_combo import GatewayCombo


TABLE = '''
<h2><span>WAP</span> Gateway</h2>
<table><tr><th>Service</th><th>IP</th><th>Port</th><th>Description</th></tr>
<tr><td>Example Lite<br>WML phones</td><td>8.8.8.8</td><td>9201</td>
<td>Text &amp; links</td></tr></table>
<h2>HTTP Proxy</h2><table><tr><th>Service</th><th>IP</th><th>Port</th><th>Description</th></tr>
<tr><td>Wrong table</td><td>1.1.1.1</td><td>3128</td><td>Proxy</td></tr></table>
'''


def test_static_compatibility_never_resolves_or_probes_gateways(monkeypatch):
    import socket

    def unexpected(*args, **kwargs):
        pytest.fail('Static compatibility must not use the network')

    monkeypatch.setattr(socket, 'socket', unexpected)
    monkeypatch.setattr(socket, 'getaddrinfo', unexpected)
    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, 'blocked.example:9201', False)
    assert wap_compatibility.ot715_compatibility('176.103.221.33') is True
    assert wap_compatibility.ot715_compatibility(' BLOCKED.example.:9201 ') is False
    assert wap_compatibility.ot715_compatibility('unverified.example:9201') is None
    assert wap_compatibility.ot715_compatibility('176.103.221.33:9200') is None
    assert wap_compatibility.ot715_compatibility('not an endpoint') is None


def test_static_field_survives_directory_refresh_and_overrides_stale_cache(tmp_path, immediate_worker,
                                                                         monkeypatch):
    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, '8.8.8.8:9201', False)
    directory = wap_directory.GatewayDirectory(tmp_path / 'gateways.json', download=lambda: TABLE.encode(),
                                               clock=lambda: wap_directory._BUNDLED_AT)
    directory.refresh()
    assert directory.poll()
    assert directory.entries[0].ot715_compatible is False
    cached = json.loads(directory.path.read_text())
    assert cached['gateways'][0]['ot715_compatible'] is False
    # Compatibility is project evidence, not a claim made by an old cache.
    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, '8.8.8.8:9201', True)
    directory.open()
    assert directory.entries[0].ot715_compatible is True
    directory.refresh()
    assert directory.poll() and directory.entries[0].ot715_compatible is True


def test_unverified_endpoints_are_not_marked_incompatible():
    entry, = wap_directory.parse_gateway_table(TABLE)
    assert entry.ot715_compatible is None
    assert all(entry.ot715_compatible is True for entry in wap_directory._BUNDLED)


def test_incompatible_gateway_remains_selectable_for_ot715(tmp_path, monkeypatch):
    pg = pytest.importorskip('pygame')
    monkeypatch.setitem(wap_compatibility.OT715_COMPATIBILITY, '8.8.8.8:9201', False)
    directory = wap_directory.GatewayDirectory(tmp_path / 'gateways.json', clock=lambda: wap_directory._BUNDLED_AT)
    directory.entries = wap_directory.parse_gateway_table(TABLE)
    combo = GatewayCombo(pg, directory=directory, device_id='alcatel-ot715')
    combo.layout(pg.Rect(20, 120, 220, 28), pg.Rect(0, 0, 420, 400))
    applied = []
    combo.key(pg.K_F4, 0, lambda *args: applied.append(args))
    choice = combo.choices['8.8.8.8:9201']
    assert choice.ot715_compatible is False and choice.notes[0] == 'Incompatible with OT-715'
    assert combo.compatibility_note('8.8.8.8') == 'Incompatible with OT-715'
    assert combo.compatibility_note('176.103.221.33') == 'Compatible with OT-715'
    assert combo.compatibility_note('unknown.example') == 'OT-715 compatibility unverified'
    combo.selected = '8.8.8.8:9201'
    combo.key(pg.K_RETURN, 0, lambda *args: applied.append(args))
    assert applied == [('8.8.8.8:9201', True)]
    combo.set_device('alcatel-ot756')
    combo.key(pg.K_F4, 0, lambda *args: applied.append(args))
    assert combo.compatibility_note('8.8.8.8') == ''
    assert combo.choices['8.8.8.8:9201'].notes == ('WML phones', 'Text & links')


def test_extracts_only_the_wap_gateway_table():
    entry, = wap_directory.parse_gateway_table(TABLE)
    assert (entry.address, entry.service, entry.qualifier, entry.description) == (
        '8.8.8.8:9201', 'Example Lite', 'WML phones', 'Text & links')


@pytest.mark.parametrize('old,new', [('WAP</span> Gateway', 'Different</span> Section'),
                                     ('9201', '65536'), ('8.8.8.8', '127.0.0.1'),
                                     ('8.8.8.8', '192.168.0.1'), ('<th>Port</th>', '<th>Speed</th>'),
                                     ('</td></tr></table>', '</td></table>')])
def test_rejects_unusable_tables(old, new):
    with pytest.raises(ValueError):
        wap_directory.parse_gateway_table(TABLE.replace(old, new, 1))


@pytest.fixture
def immediate_worker(monkeypatch):
    class Worker:
        def __init__(self, *, target, daemon):
            assert daemon
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(wap_directory, 'Thread', Worker)


def test_uses_bundled_and_saved_rows_until_the_thirtieth_day(tmp_path, immediate_worker):
    path = tmp_path / 'directory.json'
    now = wap_directory._BUNDLED_AT + wap_directory.REFRESH_INTERVAL - 1
    fetched = []

    def download():
        fetched.append(now)
        return TABLE.encode()

    directory = wap_directory.GatewayDirectory(path, download=download, clock=lambda: now)
    directory.open()
    assert len(directory.entries) == 3 and not fetched
    now += 1
    directory.open()
    assert directory.refreshing and directory.poll()
    assert len(fetched) == 1 and path.exists()
    assert directory.entries[0].service == 'Example Lite'
    assert directory.last_updated == '2027-01-30 03:07 UTC'

    reopened = wap_directory.GatewayDirectory(path, download=download, clock=lambda: now)
    reopened.open()
    assert reopened.entries == directory.entries and len(fetched) == 1
    reopened.refresh()
    assert reopened.poll() and len(fetched) == 2


def test_legacy_cache_separates_descriptions_without_refreshing(tmp_path):
    path = tmp_path / 'directory.json'
    stamp = wap_directory._BUNDLED_AT
    path.write_text(json.dumps(dict(fetched_at=stamp, gateways=[
        dict(host='8.8.8.8', port=9201, service='Example Lite', detail='WML phones · Text & links'),
        dict(host='1.1.1.1', port=9201, service='Example HTML', detail='Classic gateway'),
    ])), encoding='utf-8')
    directory = wap_directory.GatewayDirectory(path, clock=lambda: stamp)
    directory.open()
    assert not directory.refreshing
    assert [(entry.qualifier, entry.description) for entry in directory.entries] == [
        ('WML phones', 'Text & links'), ('', 'Classic gateway')]


@pytest.mark.parametrize('broken,notice', [(b'<h2>Maintenance</h2>', 'Invalid WAP gateway table'),
                                          (OSError('timeout'), 'Could not fetch')])
def test_failed_refresh_preserves_valid_disk_cache(tmp_path, immediate_worker, broken, notice):
    path = tmp_path / 'directory.json'
    now = wap_directory._BUNDLED_AT + wap_directory.REFRESH_INTERVAL
    directory = wap_directory.GatewayDirectory(path, download=lambda: TABLE.encode(), clock=lambda: now)
    directory.refresh()
    assert directory.poll()
    valid = path.read_bytes()
    last_entries = directory.entries
    last_updated = directory.last_updated

    def download():
        if isinstance(broken, OSError):
            raise broken
        return broken

    directory.download = download
    directory.refresh()
    assert directory.poll() and not directory.refreshing
    assert notice in directory.notice and path.read_bytes() == valid and directory.entries == last_entries
    assert directory.last_updated == last_updated


def test_popup_refresh_is_keyboard_accessible_and_keeps_selection_unapplied(tmp_path, immediate_worker):
    pg = pytest.importorskip('pygame')
    directory = wap_directory.GatewayDirectory(tmp_path / 'gateways.json', download=lambda: TABLE.encode(),
                                               clock=lambda: wap_directory._BUNDLED_AT)
    directory.entries = tuple(replace(directory.entries[0], port=9201 + index) for index in range(16))
    combo = GatewayCombo(pg, directory=directory)
    combo.layout(pg.Rect(20, 120, 180, 28), pg.Rect(0, 0, 320, 260))
    selected = []

    def apply(*choice):
        selected.append(choice)

    combo.key(pg.K_F4, 0, apply)
    combo.key(pg.K_END, 0, apply)
    assert combo.offset == combo.max_offset and combo.selected == ''
    combo.key(pg.K_HOME, 0, apply)
    combo.key(pg.K_DOWN, 0, apply)
    assert combo.rows['refresh'].colliderect(combo.viewport)
    combo.key(pg.K_RETURN, 0, apply)
    assert combo.poll() and not selected and combo.selected == 'refresh'
    assert combo.choices['8.8.8.8:9201'].notes == ('WML phones', 'Text & links')
    invite = combo.choices['wap.open.id.au:9201']
    assert 'invite-only' in invite.title and invite.notes == ("Tim Abdiukov's gateway",)
    assert combo.rows['8.8.8.8:9201'].height > combo.rows['wap.open.id.au:9201'].height
    combo.key(pg.K_DOWN, 0, apply)
    combo.key(pg.K_RETURN, 0, apply)
    assert selected == [('8.8.8.8:9201', True)] and combo.selected is None
