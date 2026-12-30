"""Host-menu dispatch uses the asynchronous backend without advancing extra work."""
from types import SimpleNamespace

import pytest

from ot756 import file_transfer, session
from test_ot756_cli_defaults import window_fixture


@pytest.mark.parametrize('outcome', ('PASS', 'FAIL'))
@pytest.mark.parametrize('filename, native_path, java_install_requested, success_notice', (
    ('Photo.jpg', '/UD/PHO/IMA/Photo.JPG', False,
     'Saved Photo.JPG to the phone. Open Album to find it.'),
    ('Actraiser.jar', '/UD/JAVA/Actraiser.JAR', True,
     'Sent Actraiser.JAR. Finish installation on the phone, then open JBlend.'),
))
def test_selected_path_reaches_backend_and_receipt_reaches_notice(
        monkeypatch, tmp_path, outcome, filename, native_path, java_install_requested, success_notice):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', None, None])
    selected = tmp_path/filename
    ui.take_file_path = lambda: selected
    services = []
    class Transfer:
        def __init__(self, owner, *, document_import):
            assert owner is machine
            self.last_result = None
            self.requested, self.polled, self.closed = [], [], False
            services.append(self)
        def request(self, path): self.requested.append(path)
        @property
        def busy(self): return self.last_result is None
        @property
        def progress(self):
            return dict(filename=filename, size=100, stage=('waiting' if not self.polled else
                        'sending' if self.last_result is None else 'done' if outcome == 'PASS' else 'error'),
                        accepted=0 if not self.polled else 100, verified=0 if self.last_result is None else 100,
                        active=self.busy, durable=self.last_result is not None and outcome == 'PASS')
        def after_run(self, result):
            self.polled.append(result)
            if len(self.polled) == 2:
                self.last_result = dict(status=outcome, operation='import', path=native_path,
                                        durable=outcome == 'PASS', java_install_requested=java_install_requested,
                                        error='Phone storage is full')
            return result
        def close(self): self.closed = True
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    transfer, = services
    assert adopted is machine and result == 'window_closed' and status == 0
    assert transfer.requested == [selected] and transfer.closed
    assert calls == [('old', 1)]*3 and transfer.polled == ['budget_exhausted']*3
    message = success_notice if outcome == 'PASS' else 'Phone storage is full'
    assert ui.notices.count(message) == 1
    assert report['file_transfers'] == [transfer.last_result]
    assert report['file_transfers'][0] is transfer.last_result
    assert transfer.last_result == dict(status=outcome, operation='import', path=native_path,
                                        durable=outcome == 'PASS', java_install_requested=java_install_requested,
                                        error='Phone storage is full')
    assert len(ui.transfers) == 4 and ui.transfers[0]['stage'] == 'waiting'
    assert ui.transfers[-1]['stage'] == ('done' if outcome == 'PASS' else 'error')


def test_cancel_action_publishes_a_queued_receipt_and_leaves_the_phone_running(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', 'cancel_file_transfer_requested', None])
    selected = tmp_path/'Photo.jpg'
    ui.take_file_path = lambda: selected
    receipt = dict(status='CANCELLED', path='/UD/PHO/IMA/Photo.JPG', error=None,
                   detail=file_transfer.CANCELLED_BEFORE_OPEN)

    class Transfer:
        last_result = None
        busy = True
        progress = dict(filename=selected.name, stage='waiting', active=True, can_cancel=True)

        def __init__(self, owner, *, document_import): assert owner is machine
        def request(self, path): assert path == selected
        def after_run(self, result): return result
        def close(self): pass

        def cancel(self):
            self.last_result = receipt
            self.busy = False
            self.progress = dict(self.progress, stage='cancelled', active=False, can_cancel=False)
            return True

    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    _, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert result == 'window_closed' and status == 0 and calls == [('old', 1)]*3
    assert ui.notices.count(receipt['detail']) == 1 and report['file_transfers'] == [receipt]
    assert ui.transfers[-1]['stage'] == 'cancelled'


@pytest.mark.parametrize('failed', (False, True))
@pytest.mark.parametrize('action', ('reset_requested', 'load_state_requested'))
def test_transfer_owner_retires_only_after_successful_replacement(monkeypatch, tmp_path, failed, action):
    machine, replacement, ui, _, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', action, None])
    ui.take_file_path = lambda: tmp_path/'Photo.jpg'
    events = []
    class Transfer:
        last_result = None
        busy = True
        progress = dict(filename='Photo.jpg', size=100, stage='waiting', active=True)
        def __init__(self, owner, *, document_import): assert owner is machine
        def request(self, path): events.append('request')
        def after_run(self, result): events.append('poll'); return result
        def close(self): events.append('close')
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    if failed:
        def reset(**kwargs): raise ValueError('Reset failed')
    else:
        reset = lambda **kwargs: events.append('replacement') or replacement
    if action == 'reset_requested':
        machine.reset = reset
    else:
        store = SimpleNamespace(machine=machine, load=reset, slot=1)
        monkeypatch.setattr(session, 'SlotStore', lambda *args, **kwargs: store)
    adopted, _, status, _ = session.run_windowed(machine, settings, max_quanta=0)
    assert status == 0 and adopted is (machine if failed else replacement)
    if failed:
        assert events == ['request', 'poll', 'poll', 'poll', 'close']
        assert all(value is not None for value in ui.transfers)
    else:
        assert events == ['request', 'poll', 'replacement', 'close']
        assert ui.transfers[-1] is None


@pytest.mark.parametrize('heap', ('java', 'openwave'))
def test_heap_reboot_waits_for_active_transfer(monkeypatch, tmp_path, heap):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', f'enable_{heap}_heap_requested'])
    ui.take_file_path = lambda: tmp_path / 'Photo.jpg'
    backend = SimpleNamespace(busy=True, last_result=None, request=lambda path: None,
                              progress=dict(stage='sending', active=True),
                              after_run=lambda result: result, close=lambda: None)
    monkeypatch.setattr(session, 'NativeFileTransfer', lambda *args, **kwargs: backend)

    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=0)

    assert adopted is machine and (result, status, report['resets']) == ('window_closed', 0, 0)
    assert 'Wait for the file transfer to finish before changing a heap setting' in ui.notices
    assert ui.transfers[-1]['active'] and calls == [('old', 1)] * 2


def test_paused_work_budget_refuses_transfer_without_stranding_a_request(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, 'send_file_requested', None])
    paths = []
    ui.take_file_path = lambda: paths.append('consumed') or tmp_path/'Photo.jpg'
    def forbidden(owner, *, document_import):
        pytest.fail('Paused phone created a transfer that cannot execute')
    monkeypatch.setattr(session, 'NativeFileTransfer', forbidden)
    _, result, status, _ = session.run_windowed(machine, settings, max_quanta=1)
    assert result == 'budget_exhausted' and status == 2 and calls == [('old', 1)]
    assert paths == ['consumed'] and any('emulation is stopped' in notice for notice in ui.notices)
    assert ui.transfers[-1]['stage'] == 'error' and ui.transfers[-1]['active'] is False


def test_later_observer_receipts_keep_identity_and_wait_for_install_persistence(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path, ['send_file_requested', None, None])
    ui.take_file_path = lambda: tmp_path/'Actraiser.jar'
    queued = dict(status='PASS', path='/UD/JAVA/Actraiser.JAR', durable=True,
                  java_install_requested=True, installed=False, persistence_confirmed=False)
    accepted = dict(queued, installed=True)
    persisted = dict(accepted, persistence_confirmed=True)
    receipts, services = [queued, accepted, persisted], []
    class Transfer:
        last_result = None
        def __init__(self, owner, *, document_import): services.append(self)
        def request(self, path): pass
        @property
        def busy(self): return self.last_result is None or not self.last_result['persistence_confirmed']
        @property
        def progress(self):
            row = self.last_result or {}
            return dict(filename='Actraiser.JAR', size=97609, stage='installing' if self.busy else 'done',
                        active=self.busy, java=True, accepted=97609, verified=97609,
                        durable=True, java_install_requested=True, installed=row.get('installed', False))
        def after_run(self, result): return result
        def close(self): pass
    original_run = machine.run
    def run(count):
        result = original_run(count)
        services[0].last_result = receipts[len(calls)-1]  # Original observer updates during the native opportunity.
        return result
    machine.run = run
    notices = []
    ui.set_notice = lambda text, **kwargs: notices.append((len(calls), text))
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    _, _, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert status == 0 and calls == [('old', 1)]*3
    assert all(actual is expected for actual, expected in zip(report['file_transfers'], receipts))
    assert len(report['file_transfers']) == 3 and queued['installed'] is False
    assert [(count, text) for count, text in notices if text.startswith('Installed ')] == [
        (3, "Installed Actraiser.JAR. Open JBlend's All view to play.")]
    assert ui.transfers[-1]['stage'] == 'done' and ui.transfers[-1]['installed'] is True


def test_validation_error_card_survives_idle_old_service_progress(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path,
        ['send_file_requested', 'send_file_requested', None])
    good, bad = tmp_path/'Photo.jpg', tmp_path/'Bad.jar'
    bad.write_bytes(b'host-only invalid input fixture')
    paths = iter((good, bad))
    ui.take_file_path = lambda: next(paths)
    class Transfer:
        last_result = None
        busy = False
        def __init__(self, owner, *, document_import): pass
        def request(self, path):
            if path == bad: raise ValueError('Unsupported Java manifest profile')
            self.busy = True
        @property
        def progress(self):
            return dict(filename='Photo.jpg', size=100, stage='sending' if self.busy else 'done', active=self.busy)
        def after_run(self, result):
            if self.busy:
                self.last_result = dict(status='PASS', path='/UD/PHO/IMA/Photo.JPG')
                self.busy = False
            return result
        def close(self): pass
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    _, _, status, report = session.run_windowed(machine, settings, max_quanta=0)
    assert status == 0 and calls == [('old', 1)]*3 and not report['errors']
    assert len(report['file_transfers']) == 1
    assert ui.transfers[-1]['filename'] == 'Bad.jar' and ui.transfers[-1]['size'] == bad.stat().st_size
    assert ui.transfers[-1]['stage'] == 'error' and ui.transfers[-1]['active'] is False
    assert 'Unsupported Java' in ui.transfers[-1]['error']


def test_busy_installation_choice_keeps_original_progress_and_native_work(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path,
        ['send_file_requested', 'send_file_requested', None])
    paths = iter((tmp_path/'Actraiser.jar', tmp_path/'Other.jar'))
    ui.take_file_path = lambda: next(paths)
    class Transfer:
        last_result = None
        busy = False
        progress = dict(filename='Actraiser.JAR', size=97609, stage='installing', active=True)
        def __init__(self, owner, *, document_import): pass
        def request(self, path):
            if self.busy: raise ValueError('Wait for the current file transfer to finish')
            self.busy = True
        def after_run(self, result): return result
        def close(self): pass
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    _, _, status, _ = session.run_windowed(machine, settings, max_quanta=0)
    assert status == 0 and calls == [('old', 1)]*3
    assert all(row['filename'] == 'Actraiser.JAR' and row['stage'] == 'installing' for row in ui.transfers)
    assert any('Wait for the current' in text for text in ui.notices)


@pytest.mark.parametrize('stop', ('budget', 'execution', 'power-off'))
def test_busy_transfer_stop_has_reset_advice_without_extra_native_work(monkeypatch, tmp_path, stop):
    from phoneemu.errors import Trap
    machine, _, ui, calls, settings = window_fixture(monkeypatch, tmp_path,
        ['send_file_requested', None, None])
    ui.take_file_path = lambda: tmp_path/'Photo.jpg'
    class Transfer:
        last_result = None
        busy = True
        progress = dict(filename='Photo.jpg', size=100, stage='cleanup', accepted=100, active=True)
        def __init__(self, owner, *, document_import): pass
        def request(self, path): pass
        def after_run(self, result): return result
        def close(self): pass
    if stop == 'execution':
        def run(count):
            calls.append(('old', count))
            raise Trap('Original native operation stopped')
        machine.run = run
    elif stop == 'power-off':
        machine.run = lambda count: calls.append(('old', count)) or 'POWER_OFF'
    monkeypatch.setattr(session, 'NativeFileTransfer', Transfer)
    session.run_windowed(machine, settings, max_quanta=1 if stop == 'budget' else 0)
    assert calls == [('old', 1)]
    assert ui.transfers[-1]['stage'] == 'error' and ui.transfers[-1]['active'] is False
    assert 'Reboot the phone or load a state' in ui.transfers[-1]['error']
