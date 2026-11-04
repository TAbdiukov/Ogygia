"""Private read-only request lookup; no new request/input or ownership credit."""
import json
import os
from pathlib import Path
from types import MethodType

import pytest

from ot208.dsp_runtime_request_epoch import DSPRuntimeRequestEpoch
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_pipeline import _request_guard_query, request
from ot208.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


@pytest.fixture(scope='module')
def phone():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    supplied = os.environ.get('OT208_BORROW_REQUEST_STATE')
    if not firmware or not supplied:
        pytest.skip('external firmware and genuine completed-first-tone archive required')
    path = Path(supplied)
    profile = OT208Profile(**json.loads((path.parent / 'proof.json').read_text())['profile'])
    machine = load_state(OT208Machine(firmware, profile), path)
    yield machine
    dispose(machine)


def test_private_canonical_query_borrows_without_mutating_or_storing(phone):
    owner = phone.dsp_runtime_request_epoch
    before = (owner._input_words, len(owner._requests), len(owner._commits), owner._pending_commit)
    serial = owner.global_output_base + len(owner._requests)
    query = _request_guard_query(owner, serial)
    assert query['request'] is owner._requests[-1]
    assert query['native_pre_store'] is owner._pre_stores[-1]
    assert query['native_commit'] is owner._commits[-1]
    record, code = request(owner, len(owner._requests), for_input=False)
    assert record is owner._requests[-1] and type(code) is int
    assert before == (owner._input_words, len(owner._requests), len(owner._commits), owner._pending_commit)


def test_public_snapshot_remains_deeply_detached(phone):
    owner = phone.dsp_runtime_request_epoch
    serial = owner.global_output_base + len(owner._requests)
    query = owner.request_snapshot_for(serial)
    old_issued = owner._requests[-1]['native_job']['issued']
    old_hash = owner._commits[-1]['request_sha256']
    query['request']['native_job']['issued'] = -1
    query['native_commit']['request_sha256'] = 'modified host snapshot'
    assert owner._requests[-1]['native_job']['issued'] == old_issued
    assert owner._commits[-1]['request_sha256'] == old_hash


def test_live_record_mutation_after_first_lookup_is_not_cached(phone):
    owner = phone.dsp_runtime_request_epoch
    serial = len(owner._requests)
    request(owner, serial, for_input=False)
    record = owner._requests[-1]
    old = record['command']
    try:
        record['command'] = 4  # Isolated malformed-history negative; no CPU run.
        with pytest.raises(Trap, match='accepted native command'):
            request(owner, serial, for_input=False)
    finally:
        record['command'] = old
    request(owner, serial, for_input=False)


def test_custom_query_keeps_detached_callback_and_its_errors(phone, monkeypatch):
    owner = phone.dsp_runtime_request_epoch
    original = owner.request_snapshot_for
    seen = []
    def custom(self, serial):
        seen.append(serial)
        query = original(serial)
        query['request']['command'] = 4
        return query
    monkeypatch.setattr(owner, 'request_snapshot_for', MethodType(custom, owner))
    with pytest.raises(Trap, match='accepted native command'):
        request(owner, len(owner._requests), for_input=False)
    assert seen == [owner.global_output_base + len(owner._requests)]
    assert owner._requests[-1]['command'] == 3


def test_subclass_uses_its_existing_query_without_constructor_or_native_credit():
    # Synthetic host-dispatch fixture only; no reconstructed phone/guest state.
    seen = []
    result = {'synthetic_callback': True}
    class Derived(DSPRuntimeRequestEpoch):
        def request_snapshot_for(self, serial):
            seen.append(serial)
            return result
    owner = object.__new__(Derived)
    assert _request_guard_query(owner, 7) is result and seen == [7]


@pytest.mark.parametrize('serial', [0, -1, True, 1.0])
def test_canonical_invalid_serial_has_the_original_error(phone, serial):
    owner = phone.dsp_runtime_request_epoch
    with pytest.raises(ValueError, match='positive'):
        _request_guard_query(owner, serial)
    with pytest.raises(ValueError, match='positive'):
        owner.request_snapshot_for(serial)


def test_canonical_missing_record_stays_missing(phone):
    owner = phone.dsp_runtime_request_epoch
    for serial in (1, owner.global_output_base + len(owner._requests) + 1):
        query = _request_guard_query(owner, serial)
        assert query['request'] is query['native_pre_store'] is query['native_commit'] is None
        assert query['request_count'] == len(owner._requests)


def test_transparent_callable_proxy_retains_its_interception(phone, monkeypatch):
    owner = phone.dsp_runtime_request_epoch
    original = owner.request_snapshot_for
    seen = []
    class TransparentProxy:
        def __getattr__(self, name):
            return getattr(original, name)
        def __call__(self, serial):
            seen.append(serial)
            raise RuntimeError('custom proxy interception')
    proxy = TransparentProxy()
    assert proxy.__self__ is owner and proxy.__func__ is original.__func__
    monkeypatch.setattr(owner, 'request_snapshot_for', proxy)
    serial = owner.global_output_base + len(owner._requests)
    with pytest.raises(RuntimeError, match='custom proxy interception'):
        _request_guard_query(owner, serial)
    assert seen == [serial]


def test_preimport_class_replacement_keeps_custom_callback():
    # Fresh host import-order fixture; no guest execution or native input.
    import subprocess
    import sys
    script = r"""
import sys
from pathlib import Path
source = Path(sys.argv[1])
sys.path[:0] = [str(source / 'src'), str(source)]
from ot208.dsp_runtime_request_epoch import DSPRuntimeRequestEpoch
seen = []
sentinel = {'preimport_callback': True}
def custom(self, serial):
    seen.append(serial)
    return sentinel
DSPRuntimeRequestEpoch.request_snapshot_for = custom
from ot208.receive_job_epoch_pipeline import _request_guard_query
owner = object.__new__(DSPRuntimeRequestEpoch)
assert _request_guard_query(owner, 165) is sentinel
assert seen == [165]
"""
    source = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, '-c', script, str(source)],
        capture_output=True, text=True, cwd=source)
    assert result.returncode == 0, result.stdout + result.stderr
