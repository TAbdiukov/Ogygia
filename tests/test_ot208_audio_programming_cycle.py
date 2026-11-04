"""Genuine fourth-FIR source and isolated CPU-only programming-leaf checks."""
import copy
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from ot208.audio_programming_cycle import (NativeAudioProgrammingCycle, CONFIGURATION, OPERATION,
    AM_BASE, PRODUCER, CONSUMER, QUEUE_FUNCTION, QUEUE_ARGUMENT, ENQUEUE_PCS, ENQUEUE_COMMIT, ENQUEUE_SP,
    VBI_PORT, VBI_PC, VBI_SP, _digest)
from ot208.dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC, FRAME_SP
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.savestates import load_state
from phoneemu import savestates
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


def historical_profile():
    return replace(load_profile(Path(__file__).resolve().parents[1]/'profiles/ot208-unlocked.toml'),
        keytone_cycle_policy='strict')


@pytest.fixture(scope='module')
def actual_boundary():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked firmware and genuine fourth-FIR complete archive are required')
    m = load_state(OT208Machine(firmware, historical_profile()), archive)
    assert m.cpu.reg(15) == STORE_PC and m.instruction_clock() == 199056400
    assert m.device_clock() == 365880052
    return m


@pytest.fixture
def fixture(actual_boundary):
    return build_fixture(actual_boundary)


def build_fixture(m):
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)], cpsr=m.cpu.cpsr, clock=m.device_clock(),
        backing=copy.deepcopy(m.board.afe.backing), sherif=copy.deepcopy(m.board.sherif.snapshot()),
        words=copy.deepcopy(m.board.sherif.known_words), wt=copy.deepcopy(m.virtual_third_wt_stop_service.snapshot()),
        off=copy.deepcopy(m.opaque_third_audio_off_control.snapshot()),
        shutdown=copy.deepcopy(m.analog_shutdown_output_cycle.snapshot()),
        analog=copy.deepcopy(m.analog_audio_power_request.snapshot()),
        afe=copy.deepcopy(m.afe_pending_audio_start.snapshot()))
    f.previous = {key: [copy.deepcopy(getattr(m, name).snapshot()) for name in names] for key, names in (
        ('fir', ('dsp_upsample_fir_copy', 'dsp_second_upsample_fir_copy', 'dsp_third_upsample_fir_copy')),
        ('med', ('afe_med_configuration_cycle', 'afe_third_med_configuration_cycle')),
        ('operation', ('opaque_afe_audio_operation_reassert', 'opaque_third_afe_audio_operation_reassert')),
        ('vbi', ('vbi_pending_audio_notification', 'vbi_second_audio_notification', 'vbi_third_audio_notification')))}
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+size]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+size])
    def previous():
        # Old owners view this same authoritative R/W latch. Their captured
        # four-access histories remain fixed while its live word changes.
        state = copy.deepcopy(f.previous)
        for med in state['med']: med['shared_configuration_word'] = f.backing[CONFIGURATION]
        return state
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], previous_programming_snapshots=previous,
        third_wt_snapshot=lambda: f.wt, third_audio_off_snapshot=lambda: f.off,
        analog_shutdown_snapshot=lambda: f.shutdown, analog_power_snapshot=lambda: f.analog,
        afe_start_snapshot=lambda: f.afe, sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words,
        sherif_write_count=lambda: f.sherif['counts']['writes'], device_clock=lambda: f.clock)
    f.owner = NativeAudioProgrammingCycle(f.image, f.backing, **f.kwargs)
    return f


def issue_first(f):
    f.owner.enabled = True
    return f.owner.write_override(DESTINATION, 2, int.from_bytes(f.image[SOURCE-0x08000000:SOURCE-0x08000000+2], 'little'),
        pc=STORE_PC, sp=FRAME_SP)


def test_intrinsic_default_and_earlier_cycles_delegate_without_native_proof_reads(fixture):
    f = fixture
    f.owner._read = lambda *args: pytest.fail('strict aggregate read guest data')
    assert not f.owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    f.owner.enabled = True
    f.wt['native_state2_observed'] = False
    assert not f.owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['captured_native_request'] is None


def test_unrelated_mmio_does_not_snapshot_old_histories_but_fir_pc_still_checks_wrong_address(fixture):
    f = fixture
    f.owner.enabled = True
    f.owner._wt = lambda: pytest.fail('unrelated MMIO snapped a seven-event WT history')
    f.owner._shutdown = lambda: pytest.fail('unrelated MMIO snapped analog shutdown history')
    assert f.owner.read_override(0x80320010, 2, pc=0x080E9BB6, sp=0) is None
    assert not f.owner.write_override(0x58000500, 2, 1, pc=0x08180000, sp=0)
    f.owner._wt, f.owner._shutdown = lambda: f.wt, lambda: f.shutdown
    with pytest.raises(Trap): f.owner.write_override(DESTINATION+0x100, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)


def test_first_actual_store_records_fresh_source_and_preserves_all_older_records(fixture):
    f = fixture
    old = copy.deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe))
    before = bytes(f.low), bytes(f.sram), copy.deepcopy(f.backing)
    assert issue_first(f)
    state = f.owner.snapshot()
    assert state['cycle_serial'] == 4 and state['phase'] == 'fir'
    assert state['captured_native_request']['source'] == 'continuously-observed-fourth-first-FIR-store'
    assert state['fir']['captured_halfwords'] == 1 and state['med']['captured_accesses'] == []
    assert not state['completed'] and state['captured_am_enqueue'] is state['captured_am_dequeue'] is None
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe) == old
    assert (bytes(f.low), bytes(f.sram), f.backing) == before


@pytest.mark.parametrize('change', [
    lambda f: f.low.__setitem__(0x45BB4, 5),
    lambda f: f.low.__setitem__(0x45B7C, 4),
    lambda f: f.low.__setitem__(0x1C54C+0x234, 1),
    lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.regs.__setitem__(13, FRAME_SP+4),
    lambda f: f.previous['fir'][0]['captured_writes'][0].update(value=0),
    lambda f: f.previous['med'][1]['captured_accesses'][0].update(value=0),
    lambda f: f.previous['operation'][0]['operation_partial_word'].update(known_mask=0xFFFF),
    lambda f: f.previous['vbi'][2].update(pending_notification=False),
    lambda f: f.off.update(completed=False),
    lambda f: f.shutdown['low2_clear'].update(global_store_observed=False),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.analog['captured_shutdown_cycle_low2'][0].update(cycle_serial=2),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.backing.__setitem__(OPERATION, 0),
])
def test_changed_cycle4_source_or_previous_records_cannot_create_request(fixture, change):
    f = fixture
    change(f)
    with pytest.raises(Trap): issue_first(f)
    assert f.owner.snapshot()['captured_native_request'] is None


def test_native_fourth_fir_and_med_leaf_execute_exact_16_plus4_outputs(fixture):
    f = fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = NativeAudioProgrammingCycle(f.image, f.backing, **(f.kwargs | dict(
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    accesses = []
    def read(cpu, offset, width, base):
        address, pc = base+offset, cpu.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]))
        assert value is not None
        accesses.append(('read', address, width, value, pc))
        return value
    def write(cpu, offset, width, value, base):
        address, pc = base+offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        accesses.append(('write', address, width, value, pc))
    for base in (0x68100000, 0x80400000): cpu.mmio_map(base, 0x10000, read, base, write, base)
    cpu.hook_add(UC_HOOK_CODE, lambda cpu, pc, size, user: cpu.emu_stop() if pc == 0x080D97D2 else None)
    old = copy.deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe))
    cpu.emu_start(STORE_PC|1, 0, count=256)
    state = owner.snapshot()
    assert state['phase'] == 'await-enqueue' and state['fir']['captured_halfwords'] == 16
    assert state['med']['completed'] and len(state['med']['captured_accesses']) == 4
    assert len(accesses) == 20
    assert all(row[2] == 2 for row in accesses)
    assert [row[3] for row in accesses[-4:]] == [0x900, 0x100, 0x100, 0x900]
    assert state['captured_am_enqueue'] is None and state['captured_notification'] is None
    assert f.backing[CONFIGURATION] == 0x900 and f.backing[OPERATION] == 1
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe) == old
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


@pytest.mark.parametrize('port', [OPERATION, 0x80320004])
def test_unvisited_later_operation_and_notification_stay_diagnostic(fixture, port):
    f = fixture
    issue_first(f)
    if port == OPERATION:
        with pytest.raises(Trap): f.owner.read_override(port, 2, pc=0x0818459C, sp=0x40005C14)
    else:
        with pytest.raises(Trap): f.owner.write_override(port, 2, 0x838, pc=0x08184B86, sp=0x40005C14)
    assert f.owner.snapshot()['captured_notification'] is None
    assert f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None


def test_absolute_accepted_store_gap_is_not_reconstructed(fixture):
    f = fixture
    issue_first(f)
    f.sherif['counts']['writes'] += 2
    with pytest.raises(Trap): f.owner.observe_native_request(0x58000500, 2, 1, pc=0x08180000)
    assert f.owner.snapshot()['invalidating_native_observation']['reason'] == 'accepted SHERIF observer gap'


@pytest.mark.parametrize('name', ['memory_read', 'registers', 'previous_programming_snapshots', 'third_wt_snapshot',
    'third_audio_off_snapshot', 'analog_shutdown_snapshot', 'analog_power_snapshot', 'afe_start_snapshot',
    'sherif_snapshot', 'sherif_words', 'sherif_write_count', 'device_clock'])
def test_constructor_requires_all_actual_callbacks(fixture, name):
    with pytest.raises(ValueError): NativeAudioProgrammingCycle(fixture.image, fixture.backing, **(fixture.kwargs | {name: None}))


@pytest.fixture(scope='module')
def actual_enqueue_boundary():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_AM_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine fourth-programming pre-enqueue archive are required')
    m = load_state(OT208Machine(firmware, historical_profile()), archive)
    assert m.cpu.reg(15) == ENQUEUE_PCS[0] and m.instruction_clock() == 199056559
    assert m.native_audio_programming_cycle.snapshot()['phase'] == 'await-enqueue'
    return m


@pytest.fixture
def enqueue_fixture(actual_enqueue_boundary):
    """Isolated clone of complete genuine owner data, never a runtime importer."""
    m = actual_enqueue_boundary
    f = build_fixture(m)
    source = m.native_audio_programming_cycle
    for name in ('_request', '_parents_hash', '_source_analog_hash', '_third_stop_hash',
        '_med_records', '_queue_stores', '_enqueue', '_dequeue_store', '_dequeue',
        '_observed_writes', '_prefix_records', '_notification', '_invalid', '_phase'):
        setattr(f.owner, name, copy.deepcopy(getattr(source, name)))
    f.owner._fir._writes = copy.deepcopy(source._fir._writes)
    f.owner.enabled = True
    return f


@pytest.fixture(scope='module')
def actual_operation_boundary():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_OP_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine consumed-AM7 operation archive are required')
    m = load_state(OT208Machine(firmware, historical_profile()), archive)
    assert m.cpu.reg(15) == 0x0818459C and m.instruction_clock() == 199058605
    assert m.native_audio_programming_cycle.snapshot()['phase'] == 'operation'
    return m


@pytest.fixture
def operation_fixture(actual_operation_boundary):
    """Isolated clone of genuine unissued OP actor and actual AM7 tokens."""
    m = actual_operation_boundary
    f = build_fixture(m)
    source = m.native_audio_programming_cycle
    for name in ('_request', '_parents_hash', '_source_analog_hash', '_third_stop_hash',
        '_med_records', '_queue_stores', '_enqueue', '_dequeue_store', '_dequeue',
        '_observed_writes', '_prefix_records', '_notification', '_invalid', '_phase'):
        setattr(f.owner, name, copy.deepcopy(getattr(source, name)))
    f.owner._fir._writes = copy.deepcopy(source._fir._writes)
    f.owner.enabled = True
    return f


def issue_operation(f):
    return f.owner.read_override(OPERATION, 2, pc=0x0818459C, sp=0x40005C14, r2=f.regs[2])


@pytest.mark.parametrize('kind', ['missing-enqueue', 'missing-dequeue', 'changed-store', 'changed-request',
    'old-queue', 'pending-zero', 'flags', 'frame', 'operation-word', 'configuration-word', 'analog-mask',
    'entry-reg', 'caller-code'])
def test_operation_requires_fresh_real_am7_caller_and_all_old_source_records(operation_fixture, kind):
    f = operation_fixture
    if kind == 'missing-enqueue': f.owner._enqueue = None
    elif kind == 'missing-dequeue': f.owner._dequeue = None
    elif kind == 'changed-store': f.owner._queue_stores[0]['value'] = 0
    elif kind == 'changed-request': f.owner._request['frame_sha256'] = '0'*64
    elif kind == 'old-queue': f.low[PRODUCER] = 5
    elif kind == 'pending-zero': f.low[0x45B7C] = 6
    elif kind == 'flags': f.low[0x45B78] = 1
    elif kind == 'frame': f.sram[0x5C14+0x14] ^= 1
    elif kind == 'operation-word': f.backing[OPERATION] = 0
    elif kind == 'configuration-word': f.backing[CONFIGURATION] = 0x100
    elif kind == 'analog-mask': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif kind == 'entry-reg': f.regs[6] = 0
    else: f.image = f.image[:0x184B36]+bytes([f.image[0x184B36]^1])+f.image[0x184B37:]
    with pytest.raises(Trap): issue_operation(f)
    assert not f.owner.sequence_pending and not f.owner.snapshot()['operation']['issued']


def test_active_opaque_sequence_diagnoses_unrelated_access_before_any_fallback(operation_fixture):
    f = operation_fixture
    assert issue_operation(f) == 1
    assert f.owner.sequence_pending
    with pytest.raises(Trap): f.owner.write_override(0x58000500, 2, 0, pc=0x081845A2, sp=0x40005C14)
    with pytest.raises(Trap): f.owner.read_override(0x80320010, 2, pc=0x081845A4, sp=0x40005C14)


def test_genuine_native_operation_or1_and_configuration_clobber_reuse_exact_leaf(operation_fixture):
    f = operation_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = f.owner
    owner._read = cpu.mem_read
    owner._regs = lambda n: cpu.reg_read(REGS[n])
    owner._fir._read, owner._fir._regs = owner._read, owner._regs
    owner._operation._read, owner._operation._regs = owner._read, owner._regs
    accesses = []
    before = copy.deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing,
        owner._request, owner._enqueue, owner._dequeue))
    def read(cpu, offset, width, user):
        address, pc = 0x80400000+offset, cpu.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
        assert value is not None
        accesses.append(('read', address, width, value, pc))
        return value
    def write(cpu, offset, width, value, user):
        address, pc = 0x80400000+offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        owner.observe_guest_write(address, width, value, pc=pc)
        accesses.append(('write', address, width, value, pc))
    def code(cpu, pc, size, user):
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=cpu.reg_read(REGS[0]), r1=cpu.reg_read(REGS[1]),
                r2=cpu.reg_read(REGS[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(REGS[13]))
        if pc == 0x08184B36: cpu.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(0x0818459C|1, 0, count=32)
    assert accesses == [('read', OPERATION, 2, 1, 0x0818459C), ('write', OPERATION, 2, 1, 0x081845A2),
        ('read', CONFIGURATION, 2, 0x900, 0x081845A4), ('write', CONFIGURATION, 2, 0x900, 0x081845B0)]
    state = owner.snapshot()
    assert state['phase'] == 'prefix' and state['operation']['completed'] and not state['sequence_pending']
    assert state['operation']['known_mask'] == 1 and state['operation']['unknown_mask'] == 0xFFFE
    assert state['prefix_stores'] == [] and state['captured_notification'] is None
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing,
        owner._request, owner._enqueue, owner._dequeue) == before


@pytest.fixture(scope='module')
def actual_notification_boundary():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_VBI_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked image and genuine fourth pre838 archive are required')
    m = load_state(OT208Machine(firmware, historical_profile()), archive)
    assert m.cpu.reg(15) == VBI_PC and m.instruction_clock() == 199058664
    assert m.device_clock() == 366029279
    state = m.native_audio_programming_cycle.snapshot()
    assert state['phase'] == 'prefix' and len(state['prefix_stores']) == 9
    assert state['captured_notification'] is None
    return m


@pytest.fixture
def notification_fixture(actual_notification_boundary):
    """Isolated clone of the complete actual pre838 actor, not a history importer."""
    m = actual_notification_boundary
    f = build_fixture(m)
    source = m.native_audio_programming_cycle
    for name in ('_request', '_parents_hash', '_source_analog_hash', '_third_stop_hash',
        '_med_records', '_queue_stores', '_enqueue', '_dequeue_store', '_dequeue',
        '_observed_writes', '_prefix_records', '_notification', '_invalid', '_phase'):
        setattr(f.owner, name, copy.deepcopy(getattr(source, name)))
    f.owner._fir._writes = copy.deepcopy(source._fir._writes)
    for name in ('_issued', '_completed', '_board_op', '_global_op', '_config_read', '_board_config',
        '_global_config', '_step', '_entry', '_frame', '_parents', '_last_pc', '_pending_ff'):
        setattr(f.owner._operation, name, copy.deepcopy(getattr(source._operation, name)))
    f.owner.enabled = True
    return f


def issue_notification(f, **changes):
    args = dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC, sp=VBI_SP)
    return f.owner.write_override(**(args | changes))


def test_fourth838_publishes_only_actual_native_job_and_prefix(notification_fixture):
    f = notification_fixture
    before = copy.deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe,
        f.backing, f.sherif, f.words, f.owner._request, f.owner._enqueue, f.owner._dequeue))
    assert issue_notification(f)
    state = f.owner.snapshot()
    assert state['phase'] == 'complete' and state['completed'] and not state['sequence_pending']
    request = state['captured_notification']
    assert {k: request[k] for k in ('address', 'width', 'value', 'pc')} == dict(
        address=VBI_PORT, width=2, value=0x838, pc=VBI_PC)
    proof = request['proof']
    for field, source in (('request_sha256', state['captured_native_request']),
        ('enqueue_sha256', state['captured_am_enqueue']), ('dequeue_sha256', state['captured_am_dequeue']),
        ('fir_sha256', state['fir']), ('med_sha256', state['med']), ('operation_sha256', state['operation'])):
        assert proof[field] == _digest(source)
    assert proof['native_prefix_final_write_count'] == state['observed_absolute_writes'] == 55663
    assert proof['retained_mcu_playback_control'] == 3 and proof['cycle_serial'] == 4
    assert len(proof['native_parameter_prefix']) == 9 and proof['sherif_known_word_count'] == 213
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing,
        f.sherif, f.words, f.owner._request, f.owner._enqueue, f.owner._dequeue) == before
    with pytest.raises(Trap): issue_notification(f)
    with pytest.raises(Trap): f.owner.read_override(VBI_PORT, 2, pc=VBI_PC, sp=VBI_SP)
    assert f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None
    f.owner.observe_instruction(0x08184B88)
    assert f.owner.snapshot()['phase'] == 'complete'


@pytest.mark.parametrize('changes', [dict(width=4), dict(width=True), dict(value=0x839),
    dict(pc=VBI_PC+2), dict(sp=VBI_SP+4), dict(address=VBI_PORT+2)])
def test_fourth838_requires_exact_native_h16_store(notification_fixture, changes):
    f = notification_fixture
    with pytest.raises(Trap): issue_notification(f, **changes)
    assert f.owner.snapshot()['captured_notification'] is None


@pytest.mark.parametrize('kind', ['missing-request', 'missing-enqueue', 'missing-dequeue', 'changed-request',
    'changed-enqueue', 'changed-dequeue', 'missing-prefix', 'transposed-prefix', 'prefix-width-bool',
    'prefix-value', 'prefix-time', 'prefix-kernel', 'prefix-cursor', 'observed-cursor', 'author-cursor',
    'missing-recent', 'transposed-recent', 'missing-frame-control-read', 'held-control1',
    'changed-known-map', 'partial-known-value', 'known-count-bool', 'op-not-complete', 'op-global-store',
    'op-clobber', 'op-parent', 'copied-caller', 'source-row', 'native-code', 'frame', 'entry-reg',
    'third-stop', 'old-vbi'])
def test_fourth838_rejects_missing_stale_transposed_or_changed_native_provenance(notification_fixture, kind):
    f, p = notification_fixture, notification_fixture.owner
    if kind == 'missing-request': p._request = None
    elif kind == 'missing-enqueue': p._enqueue = None
    elif kind == 'missing-dequeue': p._dequeue = None
    elif kind == 'changed-request': p._request['frame_sha256'] = '0'*64
    elif kind == 'changed-enqueue': p._enqueue['stores'][0]['value'] = 0
    elif kind == 'changed-dequeue': p._dequeue['store']['value'] = 0
    elif kind == 'missing-prefix': p._prefix_records.pop()
    elif kind == 'transposed-prefix': p._prefix_records[0], p._prefix_records[1] = p._prefix_records[1], p._prefix_records[0]
    elif kind == 'prefix-width-bool': p._prefix_records[0]['width'] = True
    elif kind == 'prefix-value': p._prefix_records[0]['value'] = 0
    elif kind == 'prefix-time': p._prefix_records[0]['device_tick'] = p._dequeue['device_tick']
    elif kind == 'prefix-kernel': p._prefix_records[0]['kernel_clock'] -= 1
    elif kind == 'prefix-cursor': p._prefix_records[0]['sherif_write_count'] -= 1
    elif kind == 'observed-cursor': p._observed_writes -= 1
    elif kind == 'author-cursor': f.sherif['counts']['writes'] -= 1
    elif kind == 'missing-recent': f.sherif['recent'].pop()
    elif kind == 'transposed-recent': f.sherif['recent'][-1], f.sherif['recent'][-2] = f.sherif['recent'][-2], f.sherif['recent'][-1]
    elif kind == 'missing-frame-control-read': f.sherif['recent'][-10]['address'] = 0x5800041C
    elif kind == 'held-control1': f.words[0x5800041C] = 1
    elif kind == 'changed-known-map': f.words[0x580003F8] = 0
    elif kind == 'partial-known-value': f.words[0x580003F8] = True
    elif kind == 'known-count-bool': f.sherif['known_word_count'] = True
    elif kind == 'op-not-complete': p._operation._completed = False
    elif kind == 'op-global-store': p._operation._global_config = False
    elif kind == 'op-clobber': p._operation._last_pc = 0x081845B2
    elif kind == 'op-parent': p._operation._parents = '0'*64
    elif kind == 'copied-caller': f.sram[0x3200] ^= 1
    elif kind == 'source-row': f.image = f.image[:0x2370AA]+bytes([f.image[0x2370AA]^1])+f.image[0x2370AB:]
    elif kind == 'native-code': f.image = f.image[:0x184B86]+bytes([f.image[0x184B86]^1])+f.image[0x184B87:]
    elif kind == 'frame': f.sram[0x5C14] ^= 1
    elif kind == 'entry-reg': f.regs[8] = 0
    elif kind == 'third-stop': f.wt['virtual_inputs'][0]['control'] = 0
    else: f.previous['vbi'][2]['captured_request']['value'] = 0
    if kind == 'missing-request':
        assert not issue_notification(f)
    else:
        with pytest.raises(Trap): issue_notification(f)
    assert p.snapshot()['captured_notification'] is None


def test_original_native_fourth838_instruction_executes_without_memory_or_input_changes(notification_fixture):
    f = notification_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = f.owner
    owner._read = cpu.mem_read
    owner._regs = lambda n: cpu.reg_read(REGS[n])
    owner._fir._read, owner._fir._regs = owner._read, owner._regs
    owner._operation._read, owner._operation._regs = owner._read, owner._regs
    writes = []
    def write(cpu, offset, width, value, unused):
        args = dict(address=0x80320000+offset, width=width, value=value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        assert owner.write_override(**args)
        writes.append(args)
    cpu.mmio_map(0x80320000, 0x1000, lambda *unused: pytest.fail('unexpected read'), None, write, None)
    cpu.emu_start(VBI_PC|1, 0, count=1)
    assert writes == [dict(address=VBI_PORT, width=2, value=0x838, pc=VBI_PC, sp=VBI_SP)]
    assert cpu.reg_read(REGS[15]) == VBI_PC+2 and owner.snapshot()['completed']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)


def test_normal_prefix_archive_retains_actual_tokens_and_does_not_reconstruct_completion(actual_notification_boundary):
    m = actual_notification_boundary
    p = m.native_audio_programming_cycle
    assert p.backing is p._operation.backing is m.board.afe.backing
    assert p._operation._program is p
    state = p.snapshot()
    assert state['phase'] == 'prefix' and state['captured_notification'] is None
    assert state['captured_am_enqueue']['producer_before'] == 6
    assert state['captured_am_dequeue']['consumer_after'] == 7
    assert [r['sherif_write_count'] for r in state['prefix_stores']] == list(range(55655, 55664))
    assert state['observed_absolute_writes'] == 55663


@pytest.fixture(scope='module')
def completed_archive():
    firmware, archive = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_COMPLETE_STATE')
    if not firmware or not archive:
        pytest.skip('external image and genuine completed-programming preE6 archive are required')
    return firmware, archive


def test_genuine_completed_job_roundtrip_preserves_aliases_all_histories_and_no_new_inputs(completed_archive, tmp_path, monkeypatch):
    from tests.ot208_state_comparison import compare
    monkeypatch.setattr(OT208Machine, 'run', lambda *args, **kwargs: pytest.fail('archive roundtrip executed firmware'))
    m = load_state(OT208Machine(completed_archive[0], historical_profile()), completed_archive[1])
    assert m.instruction_clock() == 199060484 and m.device_clock() == 366031099 and m.cpu.reg(15) == 0x081880E6
    state = m.native_audio_programming_cycle.snapshot()
    assert state['completed'] and state['phase'] == 'complete' and len(state['prefix_stores']) == 9
    assert state['captured_notification']['proof']['native_prefix_final_write_count'] == 55663
    assert state['observed_absolute_writes'] == 55698
    original = copy.deepcopy((m.virtual_initial_playback_ack.snapshot(), m.virtual_wt_stop_service.snapshot(),
        m.virtual_keytone_start.snapshot(), m.virtual_second_wt_stop_service.snapshot(),
        m.virtual_second_keytone_start.snapshot(), m.virtual_third_wt_stop_service.snapshot(),
        m.analog_audio_power_request.snapshot()))
    target = tmp_path/'programming-complete.ppst'
    savestates.save_state(m, target)
    restored = load_state(OT208Machine(completed_archive[0], historical_profile()), target)
    assert compare(m, restored)['equal']
    p = restored.native_audio_programming_cycle
    assert p.snapshot() == state
    assert p.backing is p._operation.backing is restored.board.afe.backing
    assert p._operation._program is p
    assert (restored.virtual_initial_playback_ack.snapshot(), restored.virtual_wt_stop_service.snapshot(),
        restored.virtual_keytone_start.snapshot(), restored.virtual_second_wt_stop_service.snapshot(),
        restored.virtual_second_keytone_start.snapshot(), restored.virtual_third_wt_stop_service.snapshot(),
        restored.analog_audio_power_request.snapshot()) == original
    assert restored.virtual_keytone_cycle.enabled is False and restored.virtual_keytone_cycle._request is None


@pytest.mark.parametrize('field', ['_request', '_queue_stores', '_dequeue_store', '_prefix_records', '_notification'])
def test_current_archive_cannot_drop_any_actual_programming_stage(completed_archive, tmp_path, field):
    import json
    import zipfile
    with zipfile.ZipFile(completed_archive[1]) as source:
        files = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(files['manifest.json'])
    node = next(node for node in manifest['graph']['nodes']
        if node.get('cls') == 'ot208.audio_programming_cycle.NativeAudioProgrammingCycle')
    node['attrs'].pop(field)
    files['manifest.json'] = json.dumps(manifest).encode()
    target = tmp_path/'missing-native-history.ppst'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        for name, data in files.items(): output.writestr(name, data)
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        load_state(OT208Machine(completed_archive[0], historical_profile()), target)


def put32(f, address, value):
    import struct
    struct.pack_into('<I', f.low if address < 0x40000000 else f.sram,
        address if address < 0x40000000 else address-0x40000000, value)


def synthetic_enqueue_store(f, index):
    """Explicit component equivalent of the original ordinary store callback."""
    address, value = ((QUEUE_FUNCTION, 0x08184AF9), (QUEUE_ARGUMENT, 0x20040), (PRODUCER, 7))[index]
    f.regs[15] = ENQUEUE_PCS[index]
    f.regs[0] = 7 if index == 2 else AM_BASE+6*8
    assert f.owner.observe_native_store(address, 4, value, pc=f.regs[15], sp=ENQUEUE_SP)
    put32(f, address, value)
    f.clock += 1


def test_real_complete_pre_enqueue_archive_executes_actual_three_stores_and_commit(actual_enqueue_boundary):
    """Normal complete-state clone executes CPU outputs only; no new DSP input."""
    # Loading a separate genuine archive preserves the module fixture for the
    # negative component tests. No owner records are inferred from RAM.
    firmware = os.environ['OT208_UNLOCKED_FIRMWARE']
    path = os.environ['OT208_AUDIO_PROGRAMMING_AM_STATE']
    # This native archive predates later profile selections. Preserve its
    # captured configuration instead of implicitly enabling future policies.
    import json
    from ot208.profile import OT208Profile
    profile = OT208Profile(**json.loads((Path(path).parent/'boundary-diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(firmware, profile), path)
    owner = m.native_audio_programming_cycle
    old = copy.deepcopy((owner.snapshot()['captured_native_request'], owner.snapshot()['fir'], owner.snapshot()['med']))
    assert m.run(1, quantum=6) == 'budget_exhausted'
    state = owner.snapshot()
    assert state['phase'] == 'await-dequeue' and state['captured_am_enqueue']['producer_after'] == 7
    assert [(r['address'], r['width'], r['value'], r['pc']) for r in state['native_am_store_history']] == [
        (QUEUE_FUNCTION, 4, 0x08184AF9, ENQUEUE_PCS[0]),
        (QUEUE_ARGUMENT, 4, 0x20040, ENQUEUE_PCS[1]), (PRODUCER, 4, 7, ENQUEUE_PCS[2])]
    assert state['captured_am_dequeue'] is None and state['captured_notification'] is None
    assert (state['captured_native_request'], state['fir'], state['med']) == old
    assert m.diagnostic_memory_read(PRODUCER, 8) == (7).to_bytes(4, 'little')+(6).to_bytes(4, 'little')


def test_three_actual_store_observations_are_needed_before_queue7_commit(enqueue_fixture):
    f = enqueue_fixture
    before = copy.deepcopy(f.owner._request)
    for index in range(3): synthetic_enqueue_store(f, index)
    f.regs[15] = ENQUEUE_COMMIT
    assert f.owner.observe_native_instruction(ENQUEUE_COMMIT)
    assert f.owner.snapshot()['captured_am_enqueue']['source'] == 'continuously-observed-native-AM6-to7-enqueue'
    assert f.owner._request == before and f.owner._dequeue is None


@pytest.mark.parametrize('kind', ['held7', 'missing-argument', 'missing-producer', 'wrong-width', 'wrong-value',
    'wrong-pc', 'wrong-sp', 'wrong-frame', 'wrong-order', 'replayed-store'])
def test_missing_reordered_held_or_changed_am_queue_cannot_create_token(enqueue_fixture, kind):
    f = enqueue_fixture
    if kind == 'held7':
        put32(f, PRODUCER, 7)
        put32(f, QUEUE_FUNCTION, 0x08184AF9)
        put32(f, QUEUE_ARGUMENT, 0x20040)
        f.regs[15] = ENQUEUE_COMMIT
        with pytest.raises(Trap): f.owner.observe_native_instruction(ENQUEUE_COMMIT)
    elif kind in ('missing-argument', 'missing-producer'):
        synthetic_enqueue_store(f, 0)
        if kind == 'missing-producer': synthetic_enqueue_store(f, 1)
        put32(f, PRODUCER, 7)
        f.regs[15] = ENQUEUE_COMMIT
        with pytest.raises(Trap): f.owner.observe_native_instruction(ENQUEUE_COMMIT)
    else:
        args = dict(address=QUEUE_FUNCTION, width=4, value=0x08184AF9, pc=ENQUEUE_PCS[0], sp=ENQUEUE_SP)
        if kind == 'wrong-frame': f.low[ENQUEUE_SP+36] ^= 1
        elif kind == 'replayed-store': synthetic_enqueue_store(f, 0)
        elif kind == 'wrong-order': args.update(address=QUEUE_ARGUMENT, value=0x20040, pc=ENQUEUE_PCS[1]); f.regs[15] = ENQUEUE_PCS[1]
        elif kind == 'wrong-width': args['width'] = 2
        elif kind == 'wrong-value': args['value'] = 0
        elif kind == 'wrong-pc': args['pc'] += 2
        else: args['sp'] += 4
        with pytest.raises(Trap): f.owner.observe_native_store(**args)
    assert f.owner._enqueue is None and f.owner._dequeue is None
