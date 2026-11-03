"""Fresh programming-epoch descriptor and strict source-cold guards."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.native_audio_programming_epoch import NativeAudioProgrammingEpoch
from ot208.dsp_upsample_fir_copy import DESTINATION, STORE_PC, FRAME_SP
from ot208.variant import load_unlocked
from ot208.audio_programming_cycle import CONFIGURATION, OPERATION, _digest
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


def epoch_profile():
    return replace(load_profile(Path(__file__).resolve().parents[1]/'profiles/ot208-unlocked.toml'),
        audio_cycle_policy='virtual-request-cycles')


def load_actual(variable):
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(variable)
    if not firmware or not archive:
        pytest.skip('external exact image and genuine '+variable+' complete archive are required')
    expected, manifest = {
        'OT208_AUDIO_PROGRAMMING_EPOCH_STATE': ('130490f0acfe0fa8e1ba4006ed940678f5e4910eeb2a632eb8aea3daab8a06ba', 'source-manifest.json'),
        'OT208_AUDIO_PROGRAMMING_EPOCH_COMPLETE_STATE': ('1902fa05447d635075590e9d191756e4c26617061ea6580d917ed766b5ea2094', 'execution-source-manifest.json'),
    }[variable]
    path = Path(archive)
    assert sha256(path.read_bytes()).hexdigest() == expected
    proof = json.loads((path.parent/manifest).read_text())
    assert proof['changes' if manifest == 'source-manifest.json' else 'source_changes'] == []
    return savestates.load_state(OT208Machine(firmware, epoch_profile()), archive)


@pytest.fixture(scope='module')
def actual_fir():
    m = load_actual('OT208_AUDIO_PROGRAMMING_EPOCH_STATE')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200772672, 436280052, STORE_PC)
    assert m.native_audio_programming_epoch.snapshot()['phase'] == 'unissued'
    return m


@pytest.fixture(scope='module')
def actual_complete():
    m = load_actual('OT208_AUDIO_PROGRAMMING_EPOCH_COMPLETE_STATE')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200776756, 436431099, 0x081880E6)
    assert m.native_audio_programming_epoch.snapshot()['phase'] == 'complete'
    return m


@pytest.fixture
def native_fixture(actual_fir):
    """Explicit isolated clone of the actual pre-store source, never an importer."""
    m, source = actual_fir, actual_fir.native_audio_programming_epoch
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr, backing=deepcopy(m.board.afe.backing), previous=deepcopy(source._previous()),
        wt=deepcopy(source._wt()), off=deepcopy(source._off()), shutdown=deepcopy(source._shutdown()),
        analog=deepcopy(source._analog()), afe=deepcopy(source._afe()), sherif=deepcopy(m.board.sherif.snapshot()),
        words=deepcopy(m.board.sherif.known_words), clock=m.device_clock())
    def read(address, width):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+width]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+width])
    def previous():
        result = deepcopy(f.previous)
        for row in result['med']: row['shared_configuration_word'] = f.backing[CONFIGURATION]
        for row in result['vbi']:
            if 'med' in row: row['med']['shared_configuration_word'] = f.backing[CONFIGURATION]
        return result
    f.kwargs = dict(cycle_serial=5, memory_read=read, registers=lambda n: f.regs[n],
        previous_programming_snapshots=previous, third_wt_snapshot=lambda: f.wt,
        third_audio_off_snapshot=lambda: f.off, analog_shutdown_snapshot=lambda: f.shutdown,
        analog_power_snapshot=lambda: f.analog, afe_start_snapshot=lambda: f.afe,
        sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words,
        sherif_write_count=lambda: f.sherif['counts']['writes'], device_clock=lambda: f.clock, enabled=True)
    f.owner = NativeAudioProgrammingEpoch(f.image, f.backing, **f.kwargs)
    return f


def issue_first(f):
    return f.owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)


@pytest.fixture(scope='module')
def image():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware: pytest.skip('external exact unlocked image is required')
    return load_unlocked(firmware)[0].data


@pytest.fixture
def callbacks():
    return dict(memory_read=lambda *a: pytest.fail('source-cold epoch inspected native memory'),
        registers=lambda n: pytest.fail('source-cold epoch inspected native registers'),
        previous_programming_snapshots=lambda: {}, third_wt_snapshot=lambda: {},
        third_audio_off_snapshot=lambda: {}, analog_shutdown_snapshot=lambda: {},
        analog_power_snapshot=lambda: {}, afe_start_snapshot=lambda: {}, sherif_snapshot=lambda: {},
        sherif_words=lambda: {}, sherif_write_count=lambda: 1, device_clock=lambda: 0)


def test_new_descriptor_keeps_all_future_fields_fresh_and_intrinsically_strict(image, callbacks):
    owner = NativeAudioProgrammingEpoch(image, {}, cycle_serial=5, **callbacks)
    state = owner.snapshot()
    assert state['enabled'] is False and state['cycle_serial'] == 5 and state['phase'] == 'unissued'
    assert state['native_queue_baseline'] is state['captured_native_request'] is state['captured_notification'] is None
    assert state['captured_am_enqueue'] is state['captured_am_dequeue'] is None
    assert state['native_am_store_history'] == state['prefix_stores'] == []
    assert not owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    owner.enabled = True
    assert not owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    assert owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None


@pytest.mark.parametrize('serial', [True, 0, 3, 4, 5.0, None])
def test_descriptor_requires_a_new_integer_epoch(image, callbacks, serial):
    with pytest.raises(ValueError): NativeAudioProgrammingEpoch(image, {}, cycle_serial=serial, **callbacks)


@pytest.mark.parametrize('name', ['memory_read', 'registers', 'previous_programming_snapshots', 'third_wt_snapshot',
    'third_audio_off_snapshot', 'analog_shutdown_snapshot', 'analog_power_snapshot', 'afe_start_snapshot',
    'sherif_snapshot', 'sherif_words', 'sherif_write_count', 'device_clock'])
def test_new_epoch_requires_complete_real_source_callbacks(image, callbacks, name):
    with pytest.raises(ValueError): NativeAudioProgrammingEpoch(image, {}, cycle_serial=5, **(callbacks | {name: None}))


def test_actual_wrapped_baseline_is_captured_only_by_the_fresh_native_first_store(native_fixture):
    f = native_fixture
    before = deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing))
    assert issue_first(f)
    state = f.owner.snapshot()
    assert state['captured_native_request']['source'] == 'continuously-observed-native-programming-store'
    assert state['captured_native_request']['cycle_serial'] == 5
    baseline = state['native_queue_baseline']
    assert baseline['am_cursor'] == 8 and baseline['queue_function'] == 0x45BBC
    assert baseline['am_words'][2:4] == [8, 8]
    assert baseline['register_queue_words'][:2] == [7, 6]
    assert state['fir']['captured_halfwords'] == 1 and state['captured_am_enqueue'] is None
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing) == before


@pytest.mark.parametrize('kind', ['fir', 'med', 'op', 'vbi', 'stop', 'off-request', 'shutdown-request',
    'shutdown-store', 'analog-mask', 'analog-ledger', 'producer', 'consumer', 'queue-zero', 'asset', 'frame', 'code'])
def test_actual_source_changes_cannot_create_a_new_epoch(native_fixture, kind):
    f = native_fixture
    if kind == 'fir': f.previous['fir'][3]['captured_writes'][0]['value'] ^= 1
    elif kind == 'med': f.previous['med'][2]['captured_accesses'][1]['value'] ^= 1
    elif kind == 'op': f.previous['operation'][2]['operation_partial_word']['known_mask'] = 0xFFFF
    elif kind == 'vbi': f.previous['vbi'][3]['captured_notification']['proof']['dequeue_sha256'] = '0'*64
    elif kind == 'stop': f.wt['virtual_inputs'][6]['control'] = 2
    elif kind == 'off-request': f.off['stop_request_sha256'] = '0'*64
    elif kind == 'shutdown-request': f.shutdown['stop_request_sha256'] = '0'*64
    elif kind == 'shutdown-store': f.shutdown['low2_clear']['global_store_observed'] = False
    elif kind == 'analog-mask': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif kind == 'analog-ledger': f.analog['captured_shutdown_cycle_low2'][-1]['cycle_serial'] = 3
    elif kind == 'producer': f.low[0x45BB4] = 7
    elif kind == 'consumer': f.low[0x45BB8] = 7
    elif kind == 'queue-zero': f.low[0x45B94] = 0xFF
    elif kind == 'asset': f.low[0x127E0] ^= 1
    elif kind == 'frame': f.regs[13] += 4
    else: f.image = f.image[:0xD97C4]+bytes([f.image[0xD97C4]^1])+f.image[0xD97C5:]; f.owner._image = f.image
    with pytest.raises(Trap): issue_first(f)
    assert f.owner.snapshot()['captured_native_request'] is None


def test_original_fifth_fir_and_med_execute_exact_native_16_plus4_accesses(native_fixture):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn import arm_const as arm
    f = native_fixture
    regs = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for register, value in zip(regs, f.regs): cpu.reg_write(register, value)
    owner = NativeAudioProgrammingEpoch(f.image, f.backing, **(f.kwargs | dict(
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(regs[n]))))
    accesses = []
    def read(cpu, offset, width, base):
        address, pc = base+offset, cpu.reg_read(regs[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(regs[13]))
        assert value is not None
        accesses.append(('read', address, width, value, pc)); return value
    def write(cpu, offset, width, value, base):
        address, pc = base+offset, cpu.reg_read(regs[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(regs[13]))
        accesses.append(('write', address, width, value, pc))
    for base in (0x68100000, 0x80400000): cpu.mmio_map(base, 0x10000, read, base, write, base)
    cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, size, user: cpu.emu_stop() if pc == 0x080D97D2 else None)
    old = deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe))
    cpu.emu_start(STORE_PC|1, 0, count=256)
    state = owner.snapshot()
    assert state['phase'] == 'await-enqueue' and state['fir']['captured_halfwords'] == 16
    assert state['med']['completed'] and len(accesses) == 20
    assert all(row[2] == 2 for row in accesses)
    assert [row[3] for row in accesses[-4:]] == [0x900, 0x100, 0x100, 0x900]
    assert state['captured_am_enqueue'] is state['captured_notification'] is None
    assert f.backing[CONFIGURATION] == 0x900 and f.backing[OPERATION] == 1
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe) == old
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


def test_actual_complete_native_job_has_fresh_wrapped_tokens_and_full_proof(actual_complete):
    m, state = actual_complete, actual_complete.native_audio_programming_epoch.snapshot()
    assert state['cycle_serial'] == 5 and state['completed'] and state['phase'] == 'complete'
    assert state['fir']['captured_halfwords'] == 16 and len(state['med']['captured_accesses']) == 4
    assert state['operation']['completed'] and state['operation']['unknown_mask'] == 0xFFFE
    enqueue, dequeue = state['captured_am_enqueue'], state['captured_am_dequeue']
    assert (enqueue['producer_before'], enqueue['producer_after'], enqueue['queue_function']) == (8, 9, 0x45BBC)
    assert (dequeue['consumer_before'], dequeue['consumer_after']) == (8, 9)
    assert dequeue['enqueue_sha256'] == _digest(enqueue)
    assert len(state['native_am_store_history']) == 3 and len(state['prefix_stores']) == 9
    proof = state['captured_notification']['proof']
    for key, source in (('request_sha256', 'captured_native_request'), ('enqueue_sha256', 'captured_am_enqueue'),
        ('dequeue_sha256', 'captured_am_dequeue'), ('fir_sha256', 'fir'), ('med_sha256', 'med'), ('operation_sha256', 'operation')):
        assert proof[key] == _digest(state[source])
    assert proof['cycle_serial'] == 5 and proof['native_prefix_final_write_count'] == 65415
    assert proof['device_tick'] == 436429280 and state['observed_absolute_writes'] == 65450
    assert m.virtual_keytone_epoch.snapshot()['issued_test_inputs'] == 0
    assert m.board.sherif.known_words[0x5800041C] == 3


def test_normal_machine_runs_original_fifth_job_to_the_exact_unexecuted_idle_boundary(actual_complete, tmp_path):
    m = load_actual('OT208_AUDIO_PROGRAMMING_EPOCH_STATE')
    old = deepcopy((m.virtual_wt_stop_service.snapshot()['virtual_inputs'],
        m.virtual_second_wt_stop_service.snapshot()['virtual_inputs'],
        m.virtual_third_wt_stop_service.snapshot()['virtual_inputs'], m.virtual_wt_stop_cycle.snapshot()['virtual_inputs']))
    target = actual_complete.instruction_clock()
    while m.instruction_clock() < target:
        assert m.run(1, quantum=target-m.instruction_clock()) == 'budget_exhausted'
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200776756, 436431099, 0x081880E6)
    assert m.native_audio_programming_epoch.snapshot() == actual_complete.native_audio_programming_epoch.snapshot()
    assert m.virtual_keytone_epoch.snapshot()['issued_test_inputs'] == 0
    assert (m.virtual_wt_stop_service.snapshot()['virtual_inputs'], m.virtual_second_wt_stop_service.snapshot()['virtual_inputs'],
        m.virtual_third_wt_stop_service.snapshot()['virtual_inputs'], m.virtual_wt_stop_cycle.snapshot()['virtual_inputs']) == old
    saved = tmp_path/'native-program5.ppst'
    savestates.save_state(m, saved)
    restored = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], epoch_profile()), saved)
    assert compare(m, restored)['equal']
    p = restored.native_audio_programming_epoch
    assert p.backing is p._operation.backing is restored.board.afe.backing
    assert p._operation._program is p


@pytest.mark.parametrize('field', ['_native_am_before', '_native_register_queue_before', '_native_am_cursor',
    '_native_am_slot', '_request', '_queue_stores', '_dequeue_store', '_prefix_records', '_notification'])
def test_current_state_rejects_dropped_actual_epoch_history(actual_complete, tmp_path, field):
    import zipfile
    path = os.environ['OT208_AUDIO_PROGRAMMING_EPOCH_COMPLETE_STATE']
    with zipfile.ZipFile(path) as source: files = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(files['manifest.json'])
    node = next(row for row in manifest['graph']['nodes']
        if row.get('cls') == 'ot208.native_audio_programming_epoch.NativeAudioProgrammingEpoch')
    node['attrs'].pop(field)
    files['manifest.json'] = json.dumps(manifest).encode()
    target = tmp_path/'incomplete-epoch.ppst'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        for name, data in files.items(): output.writestr(name, data)
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], epoch_profile()), target)
