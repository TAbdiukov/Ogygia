"""Declared native file returns exercise progress and installer orchestration.

These host fixtures do not execute a phone installer or establish persistence.
The passive observer's original-code and frame tests live separately.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756 import file_transfer as module, java_install_status
from phoneemu.errors import Trap
from test_ot756_file_transfer import host, start, returned, drain_idle  # noqa:F401
from test_ot756_java_package import package

FID = 0x80000677


class DeclaredObserver:
    def __init__(self):
        self.result = None
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def java_host(host, monkeypatch):
    h = host
    h.m.rom_library = SimpleNamespace(_original=lambda *args: None)
    for address, value in ((0x033BE1AC, 0x03B1BA0C), (0x033BE2F0, 0x03B1B9FC),
        (0x033BE2F4, 0x033BE1B8), (0x033BE2F8, 0x033BE33C),
        (0x033BE2FC, 0x033BE1BC), (0x033BE300, 0x033BE2A4),
        (0x033BE304, 0x033BE3D8), (0x033BBBD8, 0x5002)):
        h.put(address, value)
    h.put(0x033BE1AC+576, 0, 1)
    h.put(0x033BBBD4, 1, 1)
    h.put(0x033BBBDC, 90, 2)
    h.observers, h.observer_calls = [], []
    def observe(machine, file_id, channel):
        assert machine is h.m and file_id == FID and channel == 90
        assert h.s.active['storage_verified'] is True
        # The observer is armed at the actual previous API return, before the
        # producer PC is installed by the bridge's subsequent call.
        assert machine.cpu.reg(15) == module.BOUNDARY
        value = DeclaredObserver()
        h.observers.append(value)
        h.observer_calls.append((file_id, channel))
        return value
    monkeypatch.setattr(java_install_status, 'create', observe)
    return h


def stage_jar(h):
    payload = package(extra=(('asset', bytes(range(256))*3),))
    h.payload = payload
    start(h, payload, 'LocalGame.jar')
    returned(h, handle=3, identity=FID)
    for offset in range(0, len(payload), 512):
        returned(h, count=len(payload[offset:offset+512]))
    returned(h)
    drain_idle(h)
    returned(h, handle=4)
    for offset in range(0, len(payload), 512):
        chunk = payload[offset:offset+512]
        returned(h, count=len(chunk), data=chunk)
    returned(h, count=0)
    assert h.s.progress['stage'] == 'finalizing'
    returned(h)
    assert h.s.progress['stage'] == 'finalizing'
    assert {'sending', 'cleanup', 'verifying'} <= set(h.s.progress['completed'])
    assert 'storage_percent' not in h.s.progress
    assert not h.s.progress['durable']
    drain_idle(h)
    assert h.s.active['phase'] == 'java_install'
    assert h.observer_calls == [(FID, 90)]
    return h.observers[0]


def producer_return(h):
    h.m.cpu.set_reg(1, 0x5318)
    returned(h, result=0x005A005A)


def native_terminal(observer, *, status='native-installer-succeeded', reason=None):
    observer.result = dict(status=status, event=0x87 if reason is not None else 0x86,
        app_id=2 if status == 'native-installer-succeeded' else None, reason=reason,
        file_id=FID, producer_return_confirmed=False, persistence_confirmed=False)


def begin_post_verification(h):
    h.s.after_run('budget_exhausted')
    assert h.s.requested['verify_only'] and h.s.requested['post_install']
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.s._begin_token)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    assert h.s.active['phase'] == 'flush_query'
    assert h.s.progress['stage'] == 'installing'
    assert h.s.progress['verified'] == len(h.payload)


def read_post_verification(h):
    drain_idle(h)
    assert h.m.cpu.reg(15) == module.LOOKUP
    returned(h, identity=FID)
    assert h.m.cpu.reg(15) == module.OPEN and h.m.cpu.reg(2) == 1
    returned(h, handle=5)
    for offset in range(0, len(h.payload), 512):
        chunk = h.payload[offset:offset+512]
        returned(h, count=len(chunk), data=chunk)
    returned(h, count=0)
    assert h.s.active['phase'] == 'verify_close'
    returned(h)
    assert h.s.active['phase'] == 'flush_query'


def test_progress_reports_accepted_bytes_cleanup_and_eof_without_guest_reads(host, monkeypatch):
    h = host
    start(h, bytes(1100))
    assert h.s.progress['stage'] == 'waiting' and h.s.progress['accepted'] == 0
    returned(h, handle=3, identity=FID)
    assert h.s.progress['stage'] == 'sending' and h.s.progress['accepted'] == 0
    returned(h, count=512)
    assert h.s.progress['accepted'] == 512 and h.s.progress['verified'] == 0
    returned(h, count=512)
    returned(h, count=76)
    returned(h)
    returned(h, count=3)
    progress = h.s.progress
    assert progress['stage'] == 'cleanup' and progress['accepted'] == 1100
    assert progress['verified'] == 0 and not progress['verification_complete']
    assert 'reclaiming' in progress['detail'] and 'queued' in progress['detail']
    h.m.flash.completed_operations = 1299
    progress = h.s.progress
    assert progress['storage_commits'] == 1280
    assert (progress['storage_phase'], progress['storage_percent']) == ('Reclaiming', 59)
    assert not progress['durable'] and progress['verified'] == 0
    # Drawing progress must not read guest RAM, poll native status, or change
    # the existing call/CPU/device histories.
    before = deepcopy(vars(h.m.cpu)), dict(h.memory), deepcopy(h.s.active)
    monkeypatch.setattr(h.m, 'read', lambda *args: pytest.fail('Progress reread guest memory'))
    assert h.s.progress == progress
    assert before == (vars(h.m.cpu), h.memory, h.s.active)


def test_storage_estimate_uses_the_two_operation_per_byte_budget_without_claiming_completion(host):
    h = host
    start(h, bytes(100))
    returned(h, handle=3, identity=FID)
    h.m.flash.completed_operations = 20  # Sending work is outside the storage estimate.
    returned(h, count=100)
    h.m.flash.completed_operations += 40
    assert (h.s.progress['storage_phase'], h.s.progress['storage_percent']) == ('Saving', 20)
    returned(h)
    returned(h, count=1)
    assert (h.s.progress['storage_phase'], h.s.progress['storage_percent']) == ('Reclaiming', 50)
    returned(h)
    returned(h, count=2)
    assert (h.s.progress['storage_phase'], h.s.progress['storage_percent']) == ('Saving', 50)
    h.m.flash.completed_operations += 200
    assert h.s.progress['storage_percent'] == 99 and not h.s.progress['durable']


def test_early_terminal_waits_for_producer_return_then_fresh_readonly_drains(java_host):
    h = java_host
    original_cpu = deepcopy(vars(h.m.cpu))
    observer = stage_jar(h)
    native_terminal(observer)
    h.s.after_run('budget_exhausted')
    assert h.s.active['phase'] == 'java_install' and h.s.last_result is None
    assert module.borrowed(h.m) and not observer.closed
    assert h.s.progress['installed'] is False
    producer_return(h)
    first = h.s.last_result
    assert h.s.busy and not module.borrowed(h.m)
    assert first['java_install_requested'] and not first.get('installed', False)
    assert vars(h.m.cpu) == original_cpu
    # A host source edit after selection cannot change the post-install check.
    (h.root/'LocalGame.jar').write_bytes(b'replaced after selection')
    begin_post_verification(h)
    assert observer.closed
    assert h.s.active['request']['payload'] == h.payload
    assert h.s.progress['installed'] is False
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)
    read_post_verification(h)
    assert h.s.last_result is first and not h.s.progress['installed']
    drain_idle(h)
    final = h.s.last_result
    assert final is not first and final['status'] == 'PASS'
    assert final['installed'] and final['persistence_confirmed'] and final['durable']
    assert final['native_installer']['producer_return_confirmed'] is True
    assert final['native_installer']['persistence_confirmed'] is False
    assert final['post_install_verification']['operation'] == 'verify-existing'
    assert final['post_install_verification']['file_id'] == FID
    assert final['post_install_verification']['verification_complete'] is True
    assert len(final['post_install_verification']['native_flush_history']) == 2
    assert h.observer_calls == [(FID, 90)] and len(h.observers) == 1
    assert not h.s.busy and not module.borrowed(h.m) and vars(h.m.cpu) == original_cpu
    assert h.s.progress['stage'] == 'done' and h.s.progress['installed'] is True
    assert h.s.progress['detail'] == "Open JBlend's All view to run the installed app."
    module.before_save(h.m)


def test_early_terminal_cannot_override_a_failed_producer_return(java_host):
    h = java_host
    observer = stage_jar(h)
    native_terminal(observer)
    h.m.cpu.set_reg(1, 0x5319)
    with pytest.raises(Trap, match='unexpected message envelope'):
        returned(h, result=0x005A005A)
    assert h.s.last_result is None and h.s._java_workflow is None
    assert h.s.active['phase'] == 'java_install' and module.borrowed(h.m)
    assert h.s.progress['installed'] is False and h.s.progress['stage'] == 'error'
    assert not observer.closed  # Native ownership remains unresolved until reset/close.


@pytest.mark.parametrize('status,reason,rejected', (
    ('native-installer-rejected', 0, True), ('native-installer-rejected', 255, True),
    ('unknown', None, False)))
def test_rejection_and_unknown_status_never_schedule_another_native_borrow(java_host, status, reason, rejected):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    before_cpu, before_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    native_terminal(observer, status=status, reason=reason)
    h.s.after_run('budget_exhausted')
    row = h.s.last_result
    assert row['status'] == 'FAIL' and row['rejected'] is rejected
    assert row['installed'] is False and row['persistence_confirmed'] is False
    assert not h.s.busy and not module.borrowed(h.m) and observer.closed
    assert h.s.requested is None and h.s.active is None
    assert vars(h.m.cpu) == before_cpu and h.memory == before_memory
    if rejected:
        assert hex(reason) in row['error']
    assert h.s.progress['detail'] == row['error']


def test_post_install_lookup_must_identify_the_same_registered_file(java_host):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    native_terminal(observer)
    begin_post_verification(h)
    drain_idle(h)
    returned(h, identity=FID+1)
    row = h.s.last_result
    assert row['status'] == 'FAIL' and not row['installed'] and not row['persistence_confirmed']
    assert 'identity changed' in row['error']
    nested = row['post_install_verification']
    assert nested['file_id'] == FID+1
    assert nested['native_error'] == dict(operation='verify_lookup', expected_file_id=FID, file_id=FID+1)
    assert not h.s.busy and not module.borrowed(h.m)
    assert h.s.active is None and h.m.cpu.reg(15) == module.BOUNDARY


def test_post_install_read_mismatch_closes_and_drains_without_install_claim(java_host):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    native_terminal(observer)
    begin_post_verification(h)
    drain_idle(h)
    returned(h, identity=FID)
    returned(h, handle=5)
    returned(h, count=512, data=b'X'*512)
    assert h.s.active['phase'] == 'error_close'
    returned(h)
    assert h.s.active['phase'] == 'flush_query'
    drain_idle(h)
    assert h.s.last_result['status'] == 'FAIL' and h.s.last_result['installed'] is False
    assert h.s.last_result['persistence_confirmed'] is False and not h.s.busy
    assert 'readback differs' in h.s.last_result['error']


def test_post_install_close_error_retains_real_handle_ownership(java_host):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    native_terminal(observer)
    begin_post_verification(h)
    drain_idle(h)
    returned(h, identity=FID)
    returned(h, handle=5)
    for offset in range(0, len(h.payload), 512):
        chunk = h.payload[offset:offset+512]
        returned(h, count=len(chunk), data=chunk)
    returned(h, count=0)
    with pytest.raises(Trap, match='ownership is unresolved'):
        returned(h, result=0x10003464)
    assert module.borrowed(h.m) and h.s.active['handle'] == 5 and not h.s.progress['installed']
    assert h.s.progress['stage'] == 'error'
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)


def test_plain_creator_failure_progress_does_not_claim_saved_or_verified(host):
    start(host)
    returned(host, result=5)
    row = host.s.progress
    assert row['stage'] == 'error' and row['rejected'] is True
    assert row['accepted'] == row['verified'] == 0
    assert not row['durable'] and not row['verification_complete']
    assert row['detail'] == row['error'] == host.s.last_result['error']
    assert host.s.last_result['native_error'] == dict(operation='create', result=5)


def test_short_write_reports_accepted_bytes_and_cleanup_before_terminal_rejection(host):
    h = host
    start(h, bytes(1100))
    returned(h, handle=3, identity=FID)
    returned(h, count=512)
    returned(h, count=19)
    row = h.s.progress
    assert h.s.active['phase'] == 'error_close'
    assert row['active'] and row['accepted'] == 531 and row['verified'] == 0
    assert row['rejected'] and 'accepted 19 of 512' in row['detail'] and 'cleanup' in row['detail']
    returned(h)
    drain_idle(h)
    assert h.s.progress['stage'] == 'error' and not h.s.progress['active']
    assert h.s.progress['accepted'] == 531 and not h.s.progress['durable']


def test_waiting_java_workflow_is_busy_but_close_drops_only_host_presentation(java_host):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    assert h.s.busy and not module.borrowed(h.m)
    assert not h.s.progress['can_cancel'] and not h.s.cancel()
    with pytest.raises(ValueError, match='Wait for the current'):
        h.s.request(h.root/'LocalGame.jar')
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)
    before_cpu, before_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    h.s.close()
    assert observer.closed and not h.s.busy and not module.borrowed(h.m)
    assert h.m.halted is None and vars(h.m.cpu) == before_cpu and h.memory == before_memory
    replacement = module.NativeFileTransfer(h.m)
    replacement.close()


def test_post_install_safe_boundary_timeout_is_failure_without_guest_mutation(java_host):
    h = java_host
    observer = stage_jar(h)
    producer_return(h)
    native_terminal(observer)
    h.s.after_run('budget_exhausted')
    before_cpu, before_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    h.m.quanta = h.s.requested['queued']+h.s.MAX_WAIT
    h.s.after_run('budget_exhausted')
    assert not h.s.busy and h.s.last_result['status'] == 'FAIL'
    assert h.s.last_result['installed'] is False and not module.borrowed(h.m)
    assert 'verification could not start' in h.s.last_result['error']
    assert vars(h.m.cpu) == before_cpu and h.memory == before_memory
