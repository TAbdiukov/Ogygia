"""File-menu dispatch uses the asynchronous backend without advancing extra work."""
from types import SimpleNamespace

import pytest

from ot756 import file_transfer, session
from test_ot756_cli_defaults import window_fixture


@pytest.mark.parametrize('outcome', ('PASS', 'FAIL'))
def test_selected_path_reaches_backend_and_receipt_reaches_notice(monkeypatch, tmp_path, outcome):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', None, None])
    selected = tmp_path/'Photo.jpg'
    ui.take_file_path = lambda: selected
    services = []
    class Transfer:
        def __init__(self, owner):
            assert owner is machine
            self.last_result = None
            self.requested, self.polled, self.closed = [], [], False
            services.append(self)
        def request(self, path): self.requested.append(path)
        def after_run(self, result):
            self.polled.append(result)
            if len(self.polled) == 2:
                self.last_result = dict(status=outcome, path='/UD/PHO/IMA/Photo.JPG',
                                        error='Phone storage is full')
            return result
        def close(self): self.closed = True
    monkeypatch.setattr(file_transfer, 'NativeFileTransfer', Transfer)
    adopted, result, status, report = session.run_windowed(machine, settings, max_quanta=0)
    transfer, = services
    assert adopted is machine and result == 'window_closed' and status == 0
    assert transfer.requested == [selected] and transfer.closed
    assert calls == [('old', 1)]*3 and transfer.polled == ['budget_exhausted']*3
    message = 'Saved Photo.JPG to the phone' if outcome == 'PASS' else 'Phone storage is full'
    assert sum(message in notice for notice in ui.notices) == 1
    assert report['file_transfers'] == [transfer.last_result]


@pytest.mark.parametrize('failed', (False, True))
def test_transfer_owner_retires_only_after_successful_reset(monkeypatch, tmp_path, failed):
    machine, replacement, ui, _, settings = window_fixture(
        monkeypatch, tmp_path, ['send_file_requested', 'reset_requested', None])
    ui.take_file_path = lambda: tmp_path/'Photo.jpg'
    events = []
    class Transfer:
        last_result = None
        def __init__(self, owner): assert owner is machine
        def request(self, path): events.append('request')
        def after_run(self, result): events.append('poll'); return result
        def close(self): events.append('close')
    monkeypatch.setattr(file_transfer, 'NativeFileTransfer', Transfer)
    if failed:
        def reset(**kwargs): raise ValueError('Reset failed')
        machine.reset = reset
    else:
        machine.reset = lambda **kwargs: events.append('replacement') or replacement
    adopted, _, status, _ = session.run_windowed(machine, settings, max_quanta=0)
    assert status == 0 and adopted is (machine if failed else replacement)
    if failed:
        assert events == ['request', 'poll', 'poll', 'poll', 'close']
    else:
        assert events == ['request', 'poll', 'replacement', 'close']


def test_paused_work_budget_refuses_transfer_without_stranding_a_request(monkeypatch, tmp_path):
    machine, _, ui, calls, settings = window_fixture(
        monkeypatch, tmp_path, [None, 'send_file_requested', None])
    paths = []
    ui.take_file_path = lambda: paths.append('consumed') or tmp_path/'Photo.jpg'
    def forbidden(owner):
        pytest.fail('Paused phone created a transfer that cannot execute')
    monkeypatch.setattr(file_transfer, 'NativeFileTransfer', forbidden)
    _, result, status, _ = session.run_windowed(machine, settings, max_quanta=1)
    assert result == 'budget_exhausted' and status == 2 and calls == [('old', 1)]
    assert paths == ['consumed'] and any('emulation is stopped' in notice for notice in ui.notices)
