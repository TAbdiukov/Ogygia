"""Host QUIT saves the real guest session without treating missing milestones as errors."""
import json
import os
import wave
import pytest
from phoneemu import crash_report
from w5200 import cli


@pytest.mark.parametrize('close_at', [0, 400])
def test_window_quit_before_and_after_boot_is_successful(tmp_path, monkeypatch, capsys, close_at):
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    reports = tmp_path / 'crashreports'
    monkeypatch.setattr(crash_report, 'report_directory', lambda: reports)
    real_session, real_ui = cli.RuntimeSession, cli.PygameUI
    observed = {}

    def session_factory(*args, **kwargs):
        observed['session'] = real_session(*args, **kwargs)
        return observed['session']

    def ui_factory(*args, **kwargs):
        ui = real_ui(*args, **kwargs)
        observed['ui'] = ui
        poll = ui.poll
        def poll_with_quit():
            if observed['session'].machine.quanta >= close_at:
                ui.pg.event.post(ui.pg.event.Event(ui.pg.QUIT))
                observed['quit_posted'] = True
            return poll()
        ui.poll = poll_with_quit
        return ui

    monkeypatch.setattr(cli, 'RuntimeSession', session_factory)
    monkeypatch.setattr(cli, 'PygameUI', ui_factory)
    output, nvram = tmp_path/'runtime', tmp_path/'w5200.nv'
    status = cli.main([firmware, '--deterministic', '--max-quanta', '450',
                       '--set', 'audio.playback=false',
                       '--fresh-nvram', '--nvram', str(nvram), '--output', str(output)])
    console = capsys.readouterr().out
    runtime, ui = observed['session'], observed['ui']
    summary = json.loads((output/'summary.json').read_text(encoding='utf-8'))
    snapshot = json.loads((output/'snapshot.json').read_text(encoding='utf-8'))
    assert status == 0 and observed['quit_posted']
    assert not reports.exists()
    assert summary['result'] == snapshot['reason'] == 'window_closed'
    assert summary['quanta'] == close_at
    assert console.endswith('[Ogygia] Ogygia closed. Session files: '+str(output.resolve())+'\n')
    assert '"milestone_status"' not in console and '[cpu] trap' not in console
    assert runtime.closed and runtime.trace.file.closed and ui.closed
    assert not ui.pg.display.get_init()
    assert summary['audio']['closed'] and not summary['audio']['errors']
    assert nvram.read_bytes() == bytes(runtime.machine.flash.data) == (output/'nvram.bin').read_bytes()
    if summary['audio']['frames_written']:
        with wave.open(str(output/'audio.wav'), 'rb') as recording:
            assert recording.getsampwidth() == 2
            assert recording.getnframes() == summary['audio']['frames_written']
    else:
        assert not (output/'audio.wav').exists()  # Capture opens lazily on first PCM.
    if close_at:
        assert all(summary['milestones'].get(name) for name in
                   ('scatterload', 'vectors', 'gui_entry', 'first_frame', 'nonblank_frame'))
    else:
        assert all(value == 'NOT_REACHED' for value in summary['milestone_status'].values())
