"""Launcher-only locked-image support limit and complete host status text."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import cli
from ot208.profile import FIRMWARE_SHA256
from phoneemu.errors import SaveStateIdentityError, Trap


def stub_machine(monkeypatch, digest):
    """Claim an identity only for policy routing; never execute a fake image."""
    instances = []

    class Machine:
        model_id = 'alcatel-ot208'
        def __init__(self, path, profile, *, trace, stop_at):
            self.profile = profile
            self.firmware_sha256 = digest
            self.constructor_stop_at = stop_at
            self.stop_at = stop_at
            self.board = SimpleNamespace(remap_state=0)
            self.cpu = SimpleNamespace(reg=lambda register: 0x100)
            self.frames = []
            self.display = SimpleNamespace(last_frame=None)
            self.executed = 0
            instances.append(self)

        def set_contact(self, contact, pressed):
            pass

        def run(self, quanta, *, quantum):
            self.executed += 1
            if self.stop_at != 'first_native_frame':
                raise Trap('Independent second-stage test blocker')
            self.frames.append(SimpleNamespace(width=1, height=1, rgb=b'\x12\x34\x56',
                raw=b'\x34\x12', metadata={'frame': 1}))
            return 'first_native_frame'

        def drain_frames(self):
            frames, self.frames = self.frames, []
            return frames

        def diagnostic(self, result, error=None):
            return {'result': result, 'error': error}

        def read(self, address, size):
            return bytes(size)

        diagnostic_memory_read = read

    monkeypatch.setattr(cli, 'OT208Machine', Machine)
    return instances


def arguments(tmp_path, *, variant='original', stop_at=None, window=False):
    result = [str(tmp_path / 'independent.input'),
              '--window' if window else '--headless', '--output', str(tmp_path)]
    if variant != 'original':
        result += ['--set', f'variant={variant}', '--set', 'ram_size=0xa000']
    if stop_at is not None:
        result += ['--stop-at', stop_at]
    return result


@pytest.mark.parametrize(('sequence', 'printed'), [(744, '000744'), (1000000, '1000000')])
def test_native_queue_assertion_prints_label_padded_sequence_and_hash(
        tmp_path, monkeypatch, capsys, sequence, printed):
    stub_machine(monkeypatch, FIRMWARE_SHA256)
    init = cli.OT208Machine.__init__
    event = 'native_two_task_message_exchange'
    fields = dict(passed=True, send_sequence=sequence, receive_sequence=sequence - 1, sha256='a1' * 32,
                  sender={'name': 'L4'}, receiver={'name': 'MMI'})

    def init_with_assertions(self, path, profile, *, trace, stop_at):
        init(self, path, profile, trace=trace, stop_at=stop_at)
        trace('assertion', event, **fields)
        trace('assertion', 'first_native_frame', passed=True)

    monkeypatch.setattr(cli.OT208Machine, '__init__', init_with_assertions)
    assert cli.main(arguments(tmp_path)) == 0
    output = capsys.readouterr().out
    assert f"[OT-208 queue transfer] {printed} {fields['sha256']}" in output.splitlines()
    assert event not in output
    assert '[assertion] first_native_frame {"passed": true}' in output
    rows = [json.loads(line) for line in (tmp_path / 'trace.jsonl').read_text().splitlines()]
    assert dict(category='assertion', event=event, **fields) in rows


def test_key_callback_successes_stay_in_trace_without_console_spam(tmp_path, monkeypatch, capsys):
    stub_machine(monkeypatch, FIRMWARE_SHA256)
    init = cli.OT208Machine.__init__
    event = 'native_key_callback_table'
    callbacks = [
        dict(passed=True, code=20, kind=0, handler=0x08037F21),
        dict(passed=True, code=20, kind=1, handler=0x08037EF9),
        dict(passed=False, code=13, kind=0, handler=0x08068861),
    ]

    def init_with_callbacks(self, path, profile, *, trace, stop_at):
        init(self, path, profile, trace=trace, stop_at=stop_at)
        for callback in callbacks:
            trace('assertion', event, **callback)

    monkeypatch.setattr(cli.OT208Machine, '__init__', init_with_callbacks)
    assert cli.main(arguments(tmp_path)) == 0
    prefix = f'[assertion] {event} '
    console_events = [json.loads(line[len(prefix):]) for line in capsys.readouterr().out.splitlines()
                      if line.startswith(prefix)]
    assert console_events == [dict(callbacks[-1], handler='0x08068861')]
    rows = [json.loads(line) for line in (tmp_path / 'trace.jsonl').read_text().splitlines()]
    assert [row for row in rows if row['event'] == event] == [
        dict(category='assertion', event=event, **callback) for callback in callbacks
    ]


@pytest.mark.parametrize(('options', 'expected'), [
    ([], 'virtual-request-cycles'),
    (['--set', 'audio_cycle_policy=strict'], 'strict'),
])
def test_detected_unlocked_launch_enables_audio_cycles_unless_overridden(
        tmp_path, monkeypatch, options, expected):
    machines = stub_machine(monkeypatch, '2' * 64)
    monkeypatch.setattr(cli, 'is_unlocked', lambda path: True)
    assert cli.main(arguments(tmp_path, stop_at='first-frame') + ['--no-storage', *options]) == 0
    machine, = machines
    assert machine.profile.audio_cycle_policy == expected


@pytest.mark.parametrize(('options', 'expected'), [
    ([], 'virtual-underflow-job2'),
    (['--no-sim'], 'virtual-underflow-job2'),
    (['--sim'], 'strict'),
    (['--config', 'profiles/ot208-unlocked.toml'], 'strict'),
    (['--set', 'receive_job2_policy=strict'], 'strict'),
    (['--set', 'receive_job_policy=strict'], 'strict'),
])
def test_only_automatic_unlocked_no_sim_launch_prefers_the_guarded_receive_policy(
        tmp_path, monkeypatch, options, expected):
    machines = stub_machine(monkeypatch, '2' * 64)
    monkeypatch.setattr(cli, 'is_unlocked', lambda path: True)
    assert cli.main(arguments(tmp_path, stop_at='first-frame') + ['--no-storage', *options]) == 0
    machine, = machines
    assert machine.profile.receive_job2_policy == expected


def test_old_automatic_state_recovers_its_exact_launch_profile(monkeypatch, tmp_path):
    from dataclasses import replace
    from ot208 import state
    from ot208.profile import load_profile

    original = load_profile('profiles/ot208-unlocked.toml')
    previous = replace(original, audio_cycle_policy='virtual-request-cycles')
    preferred, alternatives = cli._select_launch_receive_policy(
        previous, (original, previous), enabled=True)
    firmware = SimpleNamespace(path=tmp_path / 'input', sha256='1' * 64)
    current = SimpleNamespace(profile=preferred, firmware=firmware, trace=None, stop_at=None)
    disposed, attempts = [], []
    archive = tmp_path / 'older.ppst'
    restored = SimpleNamespace(profile=previous)

    def construct(path, profile, *, trace, stop_at):
        assert path == firmware.path
        return SimpleNamespace(profile=profile, firmware=firmware)

    def restore(candidate, path):
        assert path == archive
        attempts.append(candidate.profile)
        if candidate.profile != previous:
            raise SaveStateIdentityError('incompatible archive identity')
        return restored

    monkeypatch.setattr(cli, 'OT208Machine', construct)
    monkeypatch.setattr(cli, 'load_state', restore)
    monkeypatch.setattr(state, 'dispose', disposed.append)
    assert cli._load_state_with_launch_profiles(current, archive, alternatives) is restored
    assert attempts == [preferred, original, previous]
    assert [candidate.profile for candidate in disposed] == [original, previous]


@pytest.mark.parametrize('stop_at', [None, 'first-frame', 'first_native_frame'])
def test_exact_original_cli_caps_at_logo_and_reports_support_limit(tmp_path, monkeypatch, capsys, stop_at):
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    assert cli.main(arguments(tmp_path, stop_at=stop_at)) == 0
    machine, = machines
    assert machine.executed == 1 and machine.stop_at == 'first_native_frame'
    assert machine.constructor_stop_at == ('first_native_frame' if stop_at else None)
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'first_native_frame'
    assert diagnostic['support_limit'] == cli.LOCKED_SUPPORT_LIMIT
    assert diagnostic['automatic_logo_cap'] is (stop_at is None)
    output = capsys.readouterr().out
    assert output.index(cli.LOCKED_FIRMWARE) < output.index('First firmware frame:')
    assert output.index('First firmware frame:') < output.index(cli.LOCKED_SUPPORT_LIMIT)


@pytest.mark.parametrize('variant,digest', [
    ('original', '0' * 64),
    ('alnl1-unlocked', FIRMWARE_SHA256),
    ('alnl1-unlocked', '1' * 64),
])
def test_other_images_and_unlocked_variant_continue_past_logo_policy(tmp_path, monkeypatch, capsys, variant, digest):
    machines = stub_machine(monkeypatch, digest)
    assert cli.main(arguments(tmp_path, variant=variant)) == 1
    assert machines[0].stop_at is None
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'diagnostic_stop'
    assert diagnostic['error'] == 'Independent second-stage test blocker'
    assert diagnostic['support_limit'] is None
    assert diagnostic['automatic_logo_cap'] is False
    output = capsys.readouterr().out
    assert '[trap] pc=0x00000100; Independent second-stage test blocker' in output.splitlines()
    assert cli.LOCKED_SUPPORT_LIMIT not in output


@pytest.mark.parametrize('variant', ['original', 'alnl1-unlocked'])
@pytest.mark.parametrize('stop_at', ['first-frame', 'first_native_frame'])
def test_explicit_frame_stop_still_applies_to_uncapped_images(tmp_path, monkeypatch, variant, stop_at):
    machines = stub_machine(monkeypatch, '2' * 64)
    assert cli.main(arguments(tmp_path, variant=variant, stop_at=stop_at)) == 0
    assert machines[0].stop_at == 'first_native_frame'
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['support_limit'] is None
    assert diagnostic['automatic_logo_cap'] is False


@pytest.mark.parametrize('frame_number', [1, 38])
def test_loaded_state_reports_first_frame_only_when_firmware_draws_frame_one(
        tmp_path, monkeypatch, capsys, frame_number):
    machines = stub_machine(monkeypatch, '2' * 64)
    archive = tmp_path / 'phone.ppst'
    raw = b'\x34\x12'

    def restore(machine, path):
        assert path == archive
        return cli.OT208Machine(path, machine.profile, trace=None, stop_at=machine.stop_at)

    def run(machine, quanta, *, quantum):
        machine.executed += 1
        machine.frames.append(SimpleNamespace(width=1, height=1, rgb=b'\x12\x34\x56',
            raw=raw, metadata={'frame': frame_number}))
        return 'budget_exhausted'

    monkeypatch.setattr(cli, 'load_state', restore)
    monkeypatch.setattr(cli.OT208Machine, 'run', run)
    assert cli.main(arguments(tmp_path) + [
        '--load-state', str(archive), '--max-quanta', '1']) == 2
    assert [machine.executed for machine in machines] == [0, 1]
    output = capsys.readouterr().out
    assert ('First firmware frame:' in output) is (frame_number == 1)
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    captures = Path(diagnostic['frames_directory'])
    assert (captures / 'first-frame.png').is_file() is (frame_number == 1)
    assert (captures / 'first-frame.rgb565').is_file() is (frame_number == 1)
    assert (captures / f'frame-{frame_number:06d}.png').is_file()
    assert (captures / 'last-frame.rgb565').read_bytes() == raw


@pytest.mark.parametrize('explicit_window', [False, True])
def test_locked_window_preserves_limit_message_while_retaining_frame(tmp_path, monkeypatch, explicit_window):
    import ot208.shared_window as window_module
    machines = stub_machine(monkeypatch, FIRMWARE_SHA256)
    windows = []

    class Window:
        def __init__(self, machine, *, scale, host_settings, on_key_event, output_dir):
            self.machine = machine
            self.statuses = []
            self.poll_count = 0
            self.closed = False
            self.has_held_host_contacts = False
            windows.append(self)

        def pump(self):
            self.poll_count += 1
            return self.poll_count == 1

        def set_status(self, text):
            self.statuses.append(text)

        def take_action(self):
            return None

        def set_savestates(self, store):
            self.savestates = store

        def set_at_interfaces(self, manager):
            self.at_interfaces = manager

        def set_keypad_clock(self, clock, *, owner):
            assert owner is self
            self.keypad_clock = clock

        def present(self):
            pass

        def set_input_enabled(self, enabled):
            self.input_enabled = enabled

        def close(self):
            self.closed = True

    monkeypatch.setattr(window_module, 'OT208SharedWindow', Window)
    launch = arguments(tmp_path, window=True)
    if not explicit_window:
        launch.remove('--window')
    assert cli.main(launch) == 0
    window, = windows
    assert window.statuses == [cli.STARTING_WINDOW_STATUS, cli.LOCKED_WINDOW_STATUS]
    assert window.input_enabled is False
    assert window.closed and machines[0].executed == 1
    assert window.machine is machines[0] and window.machine.profile.variant == 'original'
    assert callable(window.keypad_clock)
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert (Path(diagnostic['frames_directory']) / 'last-frame.rgb565').read_bytes() == b'\x34\x12'


def test_long_locked_status_is_fully_visible_outside_native_pixels(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    import ot208.window as window_module
    monkeypatch.setattr(window_module, 'startup_work_area', lambda pg: (0, 0, 700, 800))
    window = window_module.OT208Window(scale=1, on_contact=lambda *args: None)
    try:
        raw = bytes((13, 47, 91)) * (128 * 128)
        window.displayRGBframe(raw, 128, 128)
        window.set_status(cli.LOCKED_SUPPORT_LIMIT)
        lines = window._status_lines(window.status_rect.width)
        assert len(lines) > 1 and ' '.join(lines) == cli.LOCKED_SUPPORT_LIMIT
        assert all(window.font.size(line)[0] <= window.status_rect.width for line in lines)
        assert window.status_rect.height >= len(lines) * window.font.get_linesize()
        assert window.screen.get_rect().contains(window.status_rect)
        assert not window.status_rect.colliderect(window.panel_rect)
        assert window.pg.image.tobytes(window.screen.subsurface(window.panel_rect), 'RGB') == raw
        assert window.frame_bytes == raw and window.frame_count == 1
    finally:
        window.close()


@pytest.mark.parametrize('headless', [False, True])
def test_real_original_normal_cli_stops_cleanly_at_logo_with_sim_options(tmp_path, monkeypatch, capsys, headless):
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE external original image is not configured')
    from PIL import Image
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    storage = tmp_path / 'existing-phone.nv'
    storage.write_bytes(b'keep existing storage')
    flags = ['--headless', '--no-sim'] if headless else ['--sim', '--exit-on-stop']
    assert cli.main([value, '--output', str(tmp_path), *flags, '--operator-name', 'Lab',
                     '--nvram', str(storage), '--read-only-nvram', '--stop-at', 'no-sim-ready']) == 0
    assert storage.read_bytes() == b'keep existing storage'
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['firmware_sha256'] == FIRMWARE_SHA256
    assert diagnostic['settings']['sim_policy'] == 'strict' and 'sim' not in diagnostic['settings']
    assert diagnostic['result'] == 'first_native_frame' and diagnostic['error'] is None
    assert diagnostic['registers']['registers'][15] == 0x081A3010
    assert diagnostic['automatic_logo_cap'] is True
    assert diagnostic['support_limit'] == cli.LOCKED_SUPPORT_LIMIT
    assert diagnostic['security']['source_writes'] == diagnostic['security']['output_reads'] == 0
    frames = Path(diagnostic['frames_directory'])
    assert Image.open(frames / 'first-frame.png').size == (128, 128)
    assert hashlib.sha256((frames / 'first-frame.rgb565').read_bytes()).hexdigest() == \
        '00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885'
    output = capsys.readouterr().out
    warning = next(line for line in output.splitlines() if line.startswith('Ignored for locked OT-208 firmware:'))
    assert all(option in warning for option in ('--no-sim' if headless else '--sim',
               '--operator-name', '--nvram', '--read-only-nvram', '--stop-at no-sim-ready'))
    assert output.index(cli.LOCKED_FIRMWARE) < output.index(warning) < output.index(cli.LOCKED_SUPPORT_LIMIT)
