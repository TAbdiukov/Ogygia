"""Architectural register observations are local to one complete MMIO dispatch.

Full dispatch preserves every owner in order, including opaque retirement guards.
The delegates below reject unrelated ports and expose order/operands; real TDMA
counter and existing Board polling/retained EMI behavior supply the endpoints.
"""
from collections import Counter
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board, OT208Machine
from ot208.profile import OT208Profile
from ot208.tdma_clock import TDMAClock
from ot208_board_helpers import board_machine
from phoneemu.errors import Trap


EARLY_READ = (
    'virtual_keytone_start', 'virtual_wt_stop_service', 'virtual_initial_playback_ack',
    'analog_pending_ff_restart_request',
    'analog_third_queued_ff_request', 'analog_queued_zero_request',
    'opaque_analog_audio_power_low2_clear', 'opaque_analog_audio_power_read',
    'analog_audio_power_request', 'vbi_pending_audio_notification',
    'opaque_afe_audio_operation_reassert', 'afe_med_configuration_cycle',
    'afe_pending_audio_start', 'virtual_receive_job_underflow',
    'virtual_deferred_receive_underflow', 'virtual_receive_underflow', 'dsp_runtime_request')
CONTROLS = (
    'opaque_debug_control', 'opaque_audio_control', 'opaque_afe_coefficients',
    'opaque_afe_vlb', 'opaque_afe_vlb_set', 'opaque_bfe_backup', 'opaque_bfe_setup',
    'opaque_dsp_debug_cache', 'opaque_dsp_debug_discard', 'opaque_dsp_masked_echo',
    'opaque_dsp_bit0_control', 'opaque_audio_off_control', 'opaque_idle_emi_recovery',
    'opaque_idle_emi_fence', 'opaque_sim_status', 'opaque_sim_status_second',
    'opaque_sim_retry_status', 'opaque_sim_control', 'virtual_sim_initial_retries',
    'virtual_fm_id_no_ack', 'virtual_fm_no_ack', 'opaque_sim_diagnostics',
    'opaque_sim_deactivation_probe', 'virtual_sim_deactivation', 'virtual_sim_no_atr',
    'dsp_calibration', 'opaque_frame_marker')
LATE_BOARD = ('slow_clock', 'sherif', 'dsp_runtime_audio_copy', 'dsp_bridge',
    'analog_revision', 'dsp_configuration', 'dsp_audio_configuration', 'dsp_peer',
    'power_gates', 'patch', 'afe', 'bfe', 'dma', 'sim_startup', 'auxadc', 'startup')


class CountingCPU:
    def __init__(self):
        self.values = {n: 0x1000 + n for n in range(16)}
        self.values[15] = 0x40001B66
        self.values[13] = 0x40005C14
        self.calls = Counter()

    def reg(self, index):
        self.calls[index] += 1
        return self.values[index]


class Delegate:
    sequence_pending = False

    def __init__(self, name, log):
        self.name, self.log = name, log
        self.read_result = None
        self.write_result = False
        self.failure = None

    def _call(self, operation, args, context):
        self.log.append((self.name, operation, args, context))
        if self.failure is not None:
            raise Trap(self.failure)

    def read_override(self, *args, **context):
        self._call('read', args, context)
        return self.read_result

    def write_override(self, *args, **context):
        self._call('write', args, context)
        return self.write_result

    def preflight_native_request(self, *args, **context):
        self._call('preflight', args, context)
        return False

    def observe_native_request(self, *args, **context):
        self._call('observe', args, context)
        return False

    def snapshot(self):
        return {}


def populated_board():
    settings = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
        mode='strict', analog_revision=None, poll_limit=2)
    log, traces, clock = [], [], [0]
    cpu = CountingCPU()
    machine = board_machine(settings)
    machine.cpu = cpu
    machine.trace = lambda *args, **kwargs: traces.append((args, kwargs))
    machine.downloads = SimpleNamespace(handles=lambda address: False)
    for name in dict.fromkeys((*EARLY_READ, *CONTROLS, 'opaque_dsp_word',
                              'vbi_second_audio_notification', 'dsp_second_upsample_fir_copy',
                              'dsp_upsample_fir_copy', 'virtual_frame_marker')):
        setattr(machine, name, Delegate(name, log))
    machine.tdma_clock = TDMAClock(lambda: clock[0])
    clock[0] = 3200
    board = OT208Board(machine)
    for name in LATE_BOARD:
        setattr(board, name, Delegate(name, log))
    board.remap_state = 3
    board.config[0x80010050] = 0x30000
    return SimpleNamespace(board=board, machine=machine, cpu=cpu, log=log,
        traces=traces, clock=clock)


@pytest.fixture
def dispatch():
    return populated_board()


@pytest.mark.parametrize('address,width,expected', [
    (0x80200000, 2, 100), (0x80010050, 4, 0x30000)])
def test_long_read_keeps_every_owner_but_reads_each_dispatch_register_once(dispatch, address, width, expected):
    f = dispatch
    assert f.board.read_value(address, width) == expected
    assert f.cpu.calls == Counter({15: 1, 13: 1, 2: 1, 4: 1})
    reads = [name for name, operation, _, _ in f.log if operation == 'read']
    assert reads[:len(EARLY_READ)] == list(EARLY_READ)
    assert reads[len(EARLY_READ):len(EARLY_READ) + len(CONTROLS)] == list(CONTROLS)
    for _, _, _, context in f.log:
        for name, index in (('pc', 15), ('sp', 13), ('r2', 2), ('r4', 4)):
            if name in context:
                assert context[name] == f.cpu.values[index]
    assert f.clock == [3200]


def test_long_emi_write_keeps_original_access_trace_and_exact_retained_word(dispatch):
    f = dispatch
    f.board.last_poll, f.board.poll_count = ('old',), 9
    f.board.write(0x80010050, 4, 0x12345678)
    # The established access logger observes PC independently; owner dispatch
    # reads it only once more, and each other required register only once.
    assert f.cpu.calls == Counter({15: 2, 13: 1, 0: 1, 1: 1, 2: 1, 3: 1})
    assert f.board.config[0x80010050] == 0x12345678
    assert f.board.last_poll is None and f.board.poll_count == 0
    assert f.board.accesses[-1] == dict(address=0x80010050, width=4,
        direction='write', value=0x12345678, pc=f.cpu.values[15], task='bootstrap')
    for _, _, _, context in f.log:
        for name, index in (('pc', 15), ('sp', 13), ('r0', 0), ('r1', 1), ('r2', 2), ('r3', 3)):
            if name in context:
                assert context[name] == f.cpu.values[index]


def test_register_cache_does_not_survive_a_second_mmio_transaction(dispatch):
    f = dispatch
    assert f.board.read_value(0x80200000, 2) == 100
    f.cpu.values[15] += 2
    f.cpu.values[13] -= 16
    f.clock[0] += 32
    f.log.clear()
    assert f.board.read_value(0x80200000, 2) == 101
    assert f.cpu.calls == Counter({15: 2, 13: 2, 2: 2, 4: 2})
    assert all(context.get('pc', f.cpu.values[15]) == f.cpu.values[15] for _, _, _, context in f.log)
    assert all(context.get('sp', f.cpu.values[13]) == f.cpu.values[13] for _, _, _, context in f.log)


def test_strict_ownerless_read_does_not_eagerly_fetch_unused_registers(dispatch):
    f = dispatch
    for name in (*EARLY_READ, *CONTROLS, 'opaque_dsp_word'):
        setattr(f.machine, name, None)
    for name in LATE_BOARD:
        setattr(f.board, name, None)
    assert f.board.read_value(0x80010050, 4) == 0x30000
    assert not f.cpu.calls and not f.log


def test_early_read_uses_only_requested_registers_and_retains_value_and_trace(dispatch):
    f = dispatch
    f.machine.virtual_keytone_start.read_result = 2
    assert f.board.read_value(0x5800041C, 2) == 2
    assert f.cpu.calls == Counter({15: 1, 13: 1})
    assert len(f.log) == 1 and f.log[0][:2] == ('virtual_keytone_start', 'read')
    assert f.traces[-1][0] == ('boot', 'keytone_start_control_read')


def test_late_opaque_read_rejection_cannot_reach_the_counter_owner(dispatch):
    f = dispatch
    f.machine.opaque_debug_control.failure = 'pending opaque sequence rejects this read'
    before = f.machine.tdma_clock.snapshot()
    with pytest.raises(Trap, match='pending opaque sequence'):
        f.board.read_value(0x80200000, 2)
    assert f.machine.tdma_clock.snapshot() == before and f.clock == [3200]
    assert f.log[-1][:2] == ('opaque_debug_control', 'read')
    assert f.cpu.calls == Counter({15: 1, 13: 1, 2: 1})


def test_pending_write_preflight_still_precedes_all_other_owners_and_state_mutation(dispatch):
    f = dispatch
    pending = f.machine.opaque_sim_diagnostics
    pending.sequence_pending = True
    pending.failure = 'pending opaque write preflight'
    f.machine._active_opaque_control = pending
    before = dict(f.board.config)
    with pytest.raises(Trap, match='pending opaque write preflight'):
        f.board.write(0x80010050, 4, 0)
    assert f.board.config == before
    assert len(f.log) == 1 and f.log[0][:2] == ('opaque_sim_diagnostics', 'write')
    assert len(f.board.accesses) == 1


@pytest.mark.parametrize('width', [1, 4])
def test_original_exact_width_counter_guard_remains_diagnostic(dispatch, width):
    f = dispatch
    with pytest.raises(Trap):
        f.board.read_value(0x80200000, width)
    assert f.clock == [3200]
    assert f.cpu.calls == Counter({15: 1, 13: 1, 2: 1, 4: 1})


def test_existing_poll_accounting_still_stops_the_third_identical_native_read(dispatch):
    f = dispatch
    assert f.board.read(0x80200000, 2) == 100
    assert f.board.read(0x80200000, 2) == 100
    with pytest.raises(Trap, match='Poll stalled'):
        f.board.read(0x80200000, 2)
    assert f.board.poll_count == 3 and len(f.board.accesses) == 3
    assert all(row['pc'] == f.cpu.values[15] and row['value'] == 100 for row in f.board.accesses)
    assert f.clock == [3200]


def test_authoritative_sherif_and_all_continuous_observers_keep_their_original_order(dispatch):
    f = dispatch
    f.board.sherif.write_result = True
    f.board.write(0x5800041C, 2, 1)
    observed = [(name, operation) for name, operation, _, _ in f.log]
    index = observed.index(('sherif', 'write'))
    assert observed[index:] == [('sherif', 'write'),
        ('virtual_initial_playback_ack', 'observe'), ('virtual_keytone_start', 'observe'),
        ('virtual_frame_marker', 'observe')]
    assert f.cpu.calls[15] == 2 and f.cpu.calls[13] == 1
    assert f.board.config[0x80010050] == 0x30000


@pytest.fixture
def runtime_dispatch(dispatch):
    f = dispatch
    machine = OT208Machine.__new__(OT208Machine)
    vars(machine).update(vars(f.machine))
    f.machine = f.board.machine = machine
    f.board.sherif.active = True
    machine.pending = machine.virtual_sim_card = machine.sim_dma = None
    machine.native_audio_programming_cycle = machine.native_audio_programming_epoch = None
    machine.shutdown_audio_programming = None
    return f


def test_runtime_watchdog_write_preserves_the_owner_and_access_log(runtime_dispatch):
    f = runtime_dispatch
    f.cpu.values[15] = 0x400004E4
    f.board.last_poll, f.board.poll_count = ('previous',), 2
    f.board.write(0x80040008, 2, 0x1971)
    assert f.board.config[0x80040008] == 0x1971
    assert not any(name in CONTROLS for name, _, _, _ in f.log)
    assert f.board.last_poll is None and f.board.poll_count == 0
    assert f.board.accesses[-1] == dict(address=0x80040008, width=2,
        direction='write', value=0x1971, pc=0x400004E4, task='bootstrap')


def test_runtime_sherif_frame_table_write_preserves_post_store_observers(runtime_dispatch):
    f = runtime_dispatch
    f.cpu.values[15] = 0x080EA982
    f.board.sherif.write_result = True
    f.board.write(0x50000210, 2, 1)
    assert [(name, operation) for name, operation, _, _ in f.log] == [
        ('sherif', 'write'), ('virtual_initial_playback_ack', 'observe'),
        ('virtual_keytone_start', 'observe'), ('virtual_frame_marker', 'observe')]


@pytest.mark.parametrize('pc,width,blocker', [
    (0x400004E6, 2, None),
    (0x400004E4, 4, None),
    (0x400004E4, 2, 'virtual_sim_card'),
    (0x400004E4, 2, 'pending'),
    (0x400004E4, 2, 'opaque_bfe_backup'),
    (0x400004E4, 2, '_active_opaque_control'),
])
def test_runtime_write_falls_back_for_other_sites_and_live_guards(runtime_dispatch, pc, width, blocker):
    f = runtime_dispatch
    f.cpu.values[15] = pc
    if blocker:
        setattr(f.machine, blocker, SimpleNamespace(sequence_pending=True))
    f.machine.opaque_debug_control.failure = 'full write dispatch reached'
    with pytest.raises(Trap, match='full write dispatch reached'):
        f.board.write(0x80040008, width, 0x1971)
    assert 0x80040008 not in f.board.config
    assert len(f.board.accesses) == 1
