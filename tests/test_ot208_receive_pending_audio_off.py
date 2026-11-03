"""Real cold first-WT pending OFF joined to unchanged job2 receive guards."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_pipeline import _View
from ot208.receive_pending_audio_off import (capture_pending_off, validate_pending_off,
    source_snapshot, WINDOWS)
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PENDING_WT_OFF_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine cold WT/RF pre-read archive required')
    directory = Path(directory); path = directory / 'pre-receive.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'fea3c67cf3141b9bcf57395e5b6c0da8d15ac2da4c52aaa60061cf4577832266'
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['source_changes'] == [] and proof['result'] == 'cold_wt_rf_overlap' and proof['error'] is None
    m = savestates.load_state(OT208Machine(firmware, OT208Profile(**proof['profile'])), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (85631296, 146988594, 0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words == 3357 and m.dsp_runtime_request_epoch._input_serial == 1120
    return m


@pytest.fixture
def fixture(actual):
    m = actual
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        tick=m.device_clock(), source=deepcopy(m.receive_audio_stop_snapshot()))
    def read(address, size):
        for begin, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if begin <= address < address + size <= begin + len(data):
                return bytes(data[address - begin:address - begin + size])
        pytest.fail('proof inspected MMIO or an unbounded source')
    # Read-only actual metadata copies; this fixture does not execute inputs.
    f.owner = SimpleNamespace(job_serial=2, _image=f.image, _read=read, _regs=lambda n: f.regs[n],
        _input_words=3357, _input_serial=1120, _input_stage=0,
        _input_triplet=deepcopy(m.dsp_runtime_request_epoch._input_triplet), _clock=lambda: f.tick,
        _audio_stop=lambda: f.source)
    f.view = _View(f.owner)
    return f


def test_source_factory_reads_only_real_owner_metadata_and_preserves_the_guest(actual):
    m = actual; before = m.virtual_wt_stop_service.snapshot(), m.instruction_clock(), m.device_clock()
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    source = source_snapshot(m.virtual_wt_stop_service)
    assert source['authored_control'] == [3, 0xFFFF] and source['pre']['registers'][4] == 0x12700
    assert before == (m.virtual_wt_stop_service.snapshot(), m.instruction_clock(), m.device_clock())
    assert m.diagnostic_memory_read(0, 0x100000) == low and m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    assert source_snapshot(None) is None


def test_actual_queued_off_proof_is_pure_and_detached(fixture):
    f = fixture; before = bytes(f.low), bytes(f.sram), deepcopy(f.source), f.tick, f.owner._input_words
    proof = capture_pending_off(f.view, f.source)
    assert proof['logical_serial'] == 1120 and proof['object_address'] == 0x12700
    assert proof['captured_device_tick'] == 146988594
    validate_pending_off(f.view, proof)
    assert (bytes(f.low), bytes(f.sram), f.source, f.tick, f.owner._input_words) == before
    proof['source']['pre']['registers'][4] = 0
    assert f.source['pre']['registers'][4] == 0x12700


@pytest.mark.parametrize('kind', ['job', 'serial', 'words', 'stage', 'flags', 'am-state', 'producer', 'consumer',
    'old-start', 'old-arg', 'off-callback', 'off-arg', 'mcu-audio-flag', 'dequeued-off-flag',
    'registry', 'object-state', 'object-stop', 'callback', 'asset', 'asset-length', 'frame',
    'wt-budget', 'wt-stage', 'wt-inputs', 'wt-control3', 'wt-clear', 'wt-state2', 'wt-vbi839', 'wt-invalid',
    'control-word', 'control-mask', 'pre', 'pre-registers', 'pre-object', 'request-address', 'request-source',
    'request-age', 'initial-parents', 'code-queue', 'code-or2', 'code-copy'])
def test_changed_native_phase_or_spent_source_rejects_without_mutating_credit(fixture, kind):
    f = fixture
    addresses = {'flags': 0xBB544, 'am-state': 0x45BAC, 'producer': 0x45BB4, 'consumer': 0x45BB8,
        'old-start': 0x45BBC, 'old-arg': 0x45BC0, 'off-callback': 0x45BC4, 'off-arg': 0x45BC8,
        'mcu-audio-flag': 0xBB4C0, 'dequeued-off-flag': 0x45B78, 'registry': 0x6B624,
        'object-state': 0x12700, 'object-stop': 0x12701, 'callback': 0x12718,
        'asset': 0x1C9EC, 'asset-length': 0x1C9F0}
    state = f.source['service']
    if kind in addresses: f.low[addresses[kind]] ^= 1
    elif kind == 'job': f.owner.job_serial = 3
    elif kind == 'serial': f.owner._input_serial -= 1
    elif kind == 'words': f.owner._input_words -= 1
    elif kind == 'stage': f.owner._input_stage = True
    elif kind == 'frame': f.regs[13] -= 4
    elif kind == 'wt-budget': state['issued_notifications'] = 6
    elif kind == 'wt-stage': state['event_stage'] = 6
    elif kind == 'wt-inputs': state['virtual_inputs'].pop()
    elif kind == 'wt-control3': state['captured_native_control3']['value'] = 1
    elif kind == 'wt-clear': state['captured_native_stop_clear']['address'] = 0x12749
    elif kind == 'wt-state2': state['native_state2_observed'] = True
    elif kind == 'wt-vbi839': state['captured_pending_vbi839'] = {'value': 0x839}
    elif kind == 'wt-invalid': state['invalidating_stop_write'] = {'pc': 0x080E8F50}
    elif kind == 'control-word': f.source['authored_control'][0] = 1
    elif kind == 'control-mask': f.source['authored_control'][1] = 1
    elif kind == 'pre': f.source['pre'] = None
    elif kind == 'pre-registers': f.source['pre']['registers'].pop()
    elif kind == 'pre-object': f.source['pre']['registers'][4] = 0x12748
    elif kind == 'request-address': state['request']['address'] = 0x12749
    elif kind == 'request-source': state['request']['source'] = 'held-stop-bootstrap'
    elif kind == 'request-age': state['request']['commit_device_tick'] = f.tick + 1
    elif kind == 'initial-parents': f.source['pre']['parents'] = state['request']['parents'] = {}
    elif kind in ('code-queue', 'code-or2'):
        data = bytearray(f.image); data[0xD9F48 if kind == 'code-queue' else 0xEAA64] ^= 1
        original = f.owner._read
        f.owner._read = lambda a, n: bytes(data[a-0x08000000:a-0x08000000+n]) if 0x08000000 <= a < 0x08400000 else original(a, n)
    elif kind == 'code-copy': f.sram[0x1820] ^= 1
    else: raise AssertionError(kind)
    before = bytes(f.low), bytes(f.sram), deepcopy(f.source), f.owner._input_words, f.tick
    with pytest.raises(Trap): capture_pending_off(f.view, f.source)
    assert (bytes(f.low), bytes(f.sram), f.source, f.owner._input_words, f.tick) == before


def test_later_words_keep_the_actual_first_word_source_and_clock(fixture):
    f = fixture; proof = capture_pending_off(f.view, f.source)
    f.owner._input_triplet = {'first_sp': 0x40005C38, 'pending_audio_off_proof': proof}
    for stage in (1, 2):
        f.owner._input_stage = stage; f.owner._input_words = 3357 + stage
        f.regs[13] = 0x40005C24; f.tick += 1
        assert capture_pending_off(f.view, f.source) == proof
    f.owner._input_triplet.pop('pending_audio_off_proof')
    with pytest.raises(Trap): capture_pending_off(f.view, f.source)


def test_retained_proof_allows_only_later_native_append_without_current_pointer_rebase(fixture):
    f = fixture; proof = capture_pending_off(f.view, f.source)
    f.source['service']['captured_pending_vbi839'] = dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    f.source['service']['native_state2_observed'] = True
    f.source['service']['invalidating_stop_write'] = dict(address=0x12701, width=1, value=0, pc=0x080E8F50)
    f.source['authored_control'] = [1, 0xFFFF]
    f.low[0x6B624:0x6B628] = (0x12748).to_bytes(4, 'little')  # Synthetic later registry evolution.
    f.tick += 100
    validate_pending_off(f.view, proof)
    assert proof['source']['service']['native_state2_observed'] is False
    assert proof['source']['authored_control'] == [3, 0xFFFF]
    f.source['pre']['registers'][4] = 0x12748
    with pytest.raises(Trap): validate_pending_off(f.view, proof)


@pytest.mark.parametrize('kind', ['missing', 'source', 'hash', 'prefix', 'code', 'clock', 'serial', 'bool', 'replayed-wt'])
def test_recorded_receipt_cannot_drop_or_replace_its_actual_history(fixture, kind):
    f = fixture; proof = capture_pending_off(f.view, f.source)
    if kind == 'missing': proof.pop('source')
    elif kind == 'source': proof['source']['service']['virtual_inputs'][0]['control'] = 0
    elif kind == 'hash': proof['source_sha256'] = '0' * 64
    elif kind == 'prefix': proof['source_prefix_sha256'] = '0' * 64
    elif kind == 'code': proof['native_code_sha256'][0] = '0' * 64
    elif kind == 'clock': proof['captured_device_tick'] = f.tick + 1
    elif kind == 'serial': proof['logical_serial'] = 1121
    elif kind == 'bool': proof['job_serial'] = True
    elif kind == 'replayed-wt': f.source['service']['virtual_inputs'][0]['device_tick'] += 1
    with pytest.raises(Trap): validate_pending_off(f.view, proof)


def test_optional_host_callback_is_excluded_and_rebound_through_normal_archive(actual, tmp_path):
    from tests.ot208_state_comparison import compare
    m = actual
    callback = m.dsp_runtime_request_epoch._audio_stop
    assert callback.__self__ is m and callback.__func__ is type(m).receive_audio_stop_snapshot
    path = tmp_path / 'pending-off-before-input.ppst'
    manifest = savestates.save_state(m, path)
    node = next(n for n in manifest['graph']['nodes']
        if n.get('cls') == 'ot208.dsp_runtime_request_epoch.DSPRuntimeRequestEpoch')
    assert '_audio_stop' not in node['attrs']
    firmware = os.environ['OT208_UNLOCKED_FIRMWARE']
    clone = savestates.load_state(OT208Machine(firmware, m.profile), path)
    assert compare(m, clone)['equal']
    assert clone.dsp_runtime_request_epoch._audio_stop.__self__ is clone
    assert clone.receive_audio_stop_snapshot() == m.receive_audio_stop_snapshot()
    clone.dsp_runtime_request_epoch._audio_stop = None
    with pytest.raises(ValueError, match='actual Machine binding'):
        savestates.save_state(clone, tmp_path / 'detached-source.ppst')


@pytest.mark.parametrize('kind', ['afe', 'vbi'])
def test_new_queued_off_context_retains_existing_live_pending_output_guards(actual, fixture, monkeypatch, kind):
    f = fixture; f.owner._original_receive = actual.virtual_receive_job_underflow.snapshot
    if kind == 'afe':
        snapshot = deepcopy(actual.afe_pending_audio_start.snapshot()); snapshot['shared_operation_bus_word'] = 0
        monkeypatch.setattr(type(f.view), '_afe_start', property(lambda self: lambda: snapshot))
    else:
        snapshot = deepcopy(actual.vbi_pending_audio_notification.snapshot()); snapshot['pending_notification'] = False
        monkeypatch.setattr(type(f.view), '_vbi_notification', property(lambda self: lambda: snapshot))
    with pytest.raises(Trap): f.view._audio_active_proof()
    assert f.owner._input_words == 3357


def test_installed_three_native_reads_publish_existing_test_result_and_restore_complete_state(actual, tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    directory = Path(os.environ['OT208_PENDING_WT_OFF_RUN'])
    m = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], actual.profile),
        directory / 'pre-receive.ppst')
    before = deepcopy((m.virtual_wt_stop_service.snapshot(), m.dsp_runtime_request.snapshot(),
        m.virtual_receive_job_underflow.snapshot(), m.virtual_initial_playback_ack.snapshot(), m.keypad.snapshot()))
    epoch = m.dsp_runtime_request_epoch
    original_requests = deepcopy((epoch._requests, epoch._pre_stores, epoch._commits))
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'pending_off_receive_return'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x400018D0, end=0x400018D0)
    try: assert m.run(1, quantum=10000) == 'pending_off_receive_return'
    finally: m.uc.hook_del(hook)
    assert (epoch._input_words, epoch._input_serial, epoch._input_stage) == (3360, 1121, 0)
    assert (epoch._requests, epoch._pre_stores, epoch._commits) == original_requests
    assert (m.virtual_wt_stop_service.snapshot(), m.dsp_runtime_request.snapshot(),
        m.virtual_receive_job_underflow.snapshot(), m.virtual_initial_playback_ack.snapshot(), m.keypad.snapshot()) == before
    proof = epoch._input_triplet['pending_audio_off_proof']
    assert proof == epoch._input_last_job['pending_audio_off_proof']
    assert proof['logical_serial'] == 1120 and proof['source']['authored_control'] == [3, 0xFFFF]
    assert epoch._input_latest['coexisting_pending_native_audio_off'] is True
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC, 4), 'little') == 164 + 1120
    assert m.virtual_wt_stop_service._native_state2 is False and m.native_key_event_count == 0
    output = tmp_path / 'pending-wt-off-native-three.ppst'; savestates.save_state(m, output)
    clone = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], m.profile), output)
    assert compare(m, clone)['equal']
    assert clone.dsp_runtime_request_epoch._audio_stop.__self__ is clone


@pytest.fixture(scope='module')
def actual_main():
    firmware, directory = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PENDING_WT_OFF_MAIN_RUN')
    if not firmware or not directory:
        pytest.skip('external image and genuine first following main pre-read archive required')
    directory = Path(directory); path = directory / 'pre-main.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '9a3ac84e0fc43c9dcc44d0d7d18e061e9a8196f758ae756f516eacc8eb22042c'
    proof = json.loads((directory / 'proof.json').read_text())
    assert proof['source_changes'] == [] and proof['error'] is None
    m = savestates.load_state(OT208Machine(firmware, OT208Profile(**proof['profile'])), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (85631574, 146988872, 0x081835CE)
    assert m.dsp_runtime_request_epoch._input_words == 3360
    return m


def test_genuine_first_main_source_requires_its_previously_published_deferred_origin(actual_main):
    m = actual_main; view = _View(m.dsp_runtime_request_epoch)
    proof = capture_pending_off(view, m.receive_audio_stop_snapshot())
    assert proof['logical_serial'] == 1121 and proof['first_sp'] == 0x40005C1C
    assert proof['deferred_origin'] == m.dsp_runtime_request_epoch._input_triplet['pending_audio_off_proof']
    assert proof['deferred_origin']['logical_serial'] == 1120
    validate_pending_off(view, proof)
    bad = deepcopy(proof); bad['deferred_origin']['logical_serial'] = 1116
    with pytest.raises(Trap): validate_pending_off(view, bad)


def test_installed_next_main_nine_reads_keep_origin_pending_commands_and_full_state(actual_main, tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    directory = Path(os.environ['OT208_PENDING_WT_OFF_MAIN_RUN'])
    m = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], actual_main.profile),
        directory / 'pre-main.ppst')
    epoch = m.dsp_runtime_request_epoch
    before = deepcopy((epoch._requests, epoch._pre_stores, epoch._commits,
        m.virtual_wt_stop_service.snapshot(), m.dsp_runtime_request.snapshot(), m.keypad.snapshot()))
    origin = deepcopy(epoch._input_triplet['pending_audio_off_proof'])
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'pending_off_main_return'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x400018D0, end=0x400018D0)
    try: assert m.run(1, quantum=20000) == 'pending_off_main_return'
    finally: m.uc.hook_del(hook)
    assert (epoch._input_words, epoch._input_serial, epoch._input_stage) == (3369, 1124, 0)
    assert (epoch._requests, epoch._pre_stores, epoch._commits,
        m.virtual_wt_stop_service.snapshot(), m.dsp_runtime_request.snapshot(), m.keypad.snapshot()) == before
    assert epoch._input_triplet['pending_audio_off_proof']['logical_serial'] == 1123
    assert epoch._input_triplet['pending_audio_off_proof']['deferred_origin'] == origin
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC, 4), 'little') == 164 + 1123
    assert m.virtual_wt_stop_service._native_state2 is False and m.native_key_event_count == 0
    path = tmp_path / 'pending-first-off-main-native-nine.ppst'; savestates.save_state(m, path)
    clone = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], m.profile), path)
    assert compare(m, clone)['equal']
