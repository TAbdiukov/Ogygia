"""Host replace failures never publish an uncommitted native NOR operation."""
from copy import deepcopy
import os

import pytest

from ot756 import flash as module
from phoneemu.errors import Trap
from test_ot756_flash import synthetic_flash, unlock, program  # noqa:F401


def denied(code):
    error = PermissionError('host destination unavailable')
    error.winerror = code
    return error


@pytest.mark.parametrize('code', (5, 32, 33))
def test_transient_windows_replace_retains_candidate_and_guest_state(
        synthetic_flash, tmp_path, monkeypatch, code):
    path = tmp_path/'phone.nv'
    flash = synthetic_flash(path)
    unlock(flash)
    program(flash)
    replace, candidates, waits = os.replace, [], []
    def retry(source, destination):
        candidates.append((source, destination, source.read_bytes()))
        assert flash.completed_operations == 0 and flash.sectors == {}
        assert flash.pending['remaining'] == 0 and flash.elapsed_ticks == module.PROGRAM_TICKS
        if len(candidates) < 3:
            raise denied(code)
        replace(source, destination)
    monkeypatch.setattr(module.os, 'replace', retry)
    monkeypatch.setattr(module.time, 'sleep', waits.append)
    flash.advance(module.PROGRAM_TICKS)
    assert len(candidates) == 3 and candidates[0] == candidates[1] == candidates[2]
    assert waits == [0.01, 0.025]
    assert flash.completed_operations == 1 and flash.pending is None
    assert flash.elapsed_ticks == module.PROGRAM_TICKS
    cold = synthetic_flash(path)
    assert cold.read(module.BASE, 2) == 0x1234


@pytest.mark.parametrize('code,retries', ((5, 6), (32, 6), (33, 6), (13, 1), (None, 1)))
def test_persistent_or_unrelated_replace_failure_stays_busy_and_preserves_old_disk(
        synthetic_flash, tmp_path, monkeypatch, code, retries):
    path = tmp_path/'phone.nv'
    flash = synthetic_flash(path)
    unlock(flash)
    program(flash)
    flash.advance(module.PROGRAM_TICKS)
    previous_disk = path.read_bytes()
    previous_sectors = dict(flash.sectors)
    previous_cache = dict(flash._compressed_sectors)
    program(flash, address=module.BASE+2, value=0x5678)
    attempts, waits = [], []
    def fail(source, destination):
        attempts.append(source)
        raise denied(code)
    monkeypatch.setattr(module.os, 'replace', fail)
    monkeypatch.setattr(module.time, 'sleep', waits.append)
    with pytest.raises(Trap, match='durable commit failed'):
        flash.advance(module.PROGRAM_TICKS)
    assert len(attempts) == retries and len(waits) == retries-1
    assert len(set(attempts)) == 1
    assert path.read_bytes() == previous_disk
    assert flash.sectors == previous_sectors and flash._compressed_sectors == previous_cache
    assert flash.pending['remaining'] == 0 and flash.completed_operations == 1
    assert flash.status != 0x80
    assert not list(tmp_path.glob('*.tmp'))
    # Once the host obstruction disappears, the same aged request can finish
    # with zero new ticks. No second program command or reconstructed age.
    pending = deepcopy(flash.pending)
    elapsed = flash.elapsed_ticks
    monkeypatch.undo()
    flash.advance(0)
    assert pending['address'] == module.BASE+2
    assert flash.elapsed_ticks == elapsed and flash.completed_operations == 2
    flash.write(module.BASE+2, 2, 0xFF)
    assert flash.read(module.BASE+2, 2) == 0x5678
