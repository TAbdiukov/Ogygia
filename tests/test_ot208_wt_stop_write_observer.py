"""Actual allocated SIM-startup stop stores remain observable after restore."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


def test_strict_state_without_first_stop_service_restores_without_a_host_watch(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external unlocked image required')
    m = OT208Machine(firmware, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000))
    assert m.virtual_wt_stop_service is None and not hasattr(m, '_wt_stop_write_hook')
    path = tmp_path / 'strict-no-first-stop.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(firmware, m.profile), path)
    assert clone.virtual_wt_stop_service is None and not hasattr(clone, '_wt_stop_write_hook')
    assert compare(m, clone)['equal']


@pytest.fixture(scope='module')
def evidence():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SIM_WT_PRESTORE_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine SIM first-WT pre-store capture required')
    directory = Path(directory)
    assert sha256((directory / 'pre-stop.ppst').read_bytes()).hexdigest() == '9ecfd825ecce689e4766ca53a65a4a9cf54d6957a49e2dd634486fc1055308cf'
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['result'] == 'sim_first_stop_pre' and proof['error'] is None
    assert proof['source_changes'] == proof['archive_refusals'] == []
    assert proof['desktop_automation'] is proof['guest_patches'] is proof['history_reconstruction'] is False
    settings = json.loads((directory / 'pre-stop-diagnostic.json').read_text())['settings']
    return firmware, directory, OT208Profile(**settings)


def fresh(evidence):
    m = load_state(OT208Machine(evidence[0], evidence[2]), evidence[1] / 'pre-stop.ppst')
    owner = m.virtual_wt_stop_service
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (206873783, 334979512, 0x080E90CE)
    assert owner._pre['registers'][4] == owner._object_address() == 0x127D8
    assert owner._request is None and owner._saw_store is False
    assert owner.snapshot()['issued_notifications'] == 0
    assert m._wt_stop_write_hook is not None and not m.keypad.pressed
    return m


def execute_store_and_commit(m):
    before = m.diagnostic_memory_read(0, 0x100000)
    sram = m.diagnostic_memory_read(0x40000000, 0xA000)
    for _ in range(2):
        assert m.run(1, quantum=1) == 'budget_exhausted'
    owner = m.virtual_wt_stop_service
    assert owner._saw_store is True
    assert owner._request['address'] == 0x127D9 and owner._request['width'] == 1
    assert owner._request['pc'] == 0x080E90CE and owner._request['value'] == 1
    expected = bytearray(before); expected[0x127D9] = 1
    assert m.diagnostic_memory_read(0, 0x100000) == expected
    assert m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    assert (m.instruction_clock(), m.device_clock()) == (206873785, 334979514)


def test_actual_sim_pre_store_roundtrips_then_observes_the_exact_native_byte(evidence, tmp_path):
    m = fresh(evidence)
    source = deepcopy(m.virtual_wt_stop_service._pre)
    path = tmp_path / 'sim-first-stop-pre.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(evidence[0], m.profile), path)
    assert compare(m, clone)['equal']
    for current in (m, clone):
        execute_store_and_commit(current)
        assert current.virtual_wt_stop_service._pre == source
    assert compare(m, clone)['equal']


def test_restored_request_keeps_the_real_first_native_stop_clear_observable(evidence, tmp_path):
    m = fresh(evidence); execute_store_and_commit(m)
    # Retire the real scheduling transition before archiving; never disarm it.
    for _ in range(16):
        if not m.deadline_gate.active:
            break
        assert m.run(1, quantum=1) == 'budget_exhausted'
    else:
        pytest.fail('native scheduling did not retire its pending transition')
    path = tmp_path / 'sim-first-stop-committed.ppst'; save_state(m, path)
    clone = load_state(OT208Machine(evidence[0], m.profile), path)
    assert compare(m, clone)['equal']
    old = deepcopy((m.dsp_runtime_request.snapshot(), m.virtual_receive_job_underflow.snapshot(), m.keypad.snapshot()))
    for current in (m, clone):
        def stop(uc, pc, width, user):
            if current.pending is None and current.virtual_wt_stop_service._native_clear is not None:
                current.pending = ('stop', 'sim_first_wt_native_clear'); uc.emu_stop()
        hook = current.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0813D392, end=0x0813D392)
        try:
            assert current.run(1, quantum=100000) == 'sim_first_wt_native_clear'
        finally:
            current.uc.hook_del(hook)
        owner = current.virtual_wt_stop_service
        assert owner._native_clear == dict(address=0x127D9, width=1, value=0, pc=0x0813D390)
        assert current.read(0x127D8, 2) == b'\x03\0'
        assert owner._event == 1 and owner._stage == 7
        assert (current.dsp_runtime_request.snapshot(), current.virtual_receive_job_underflow.snapshot(), current.keypad.snapshot()) == old
    assert compare(m, clone)['equal']
