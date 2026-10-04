"""OT elapsed pacing yields only after the original snapshot load commits."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.poll_cache import PollReadCache
from phoneemu.errors import Trap
from test_ot715_poll_cache import PollFixture, backend  # noqa: F401


def test_original_load_commits_before_yield_without_executing_or_replacing_successor(backend):
    machine = PollFixture(backend)
    machine.cpu.set_reg(1, 0xBAD)
    machine.cpu.set_reg(5, 0xCAFE)
    cpsr = machine.cpu.cpsr
    before = [machine.cpu.reg(n) for n in range(16)]
    machine.poll_reads.begin_slice(cooperative=True)
    machine._run_cpu(6000)
    assert machine.pending == ('device_wait', {
        'source': 'dsp_snapshot', 'pc': 0x544C, 'poll_pc': 0x544A,
        'due': 1, 'remaining_ticks': 1,
    })
    assert machine.cpu.reg(1) == 0 and machine.cpu.reg(15) == 0x544C
    assert machine.cpu.cpsr == cpsr
    assert all(machine.cpu.reg(n) == before[n] for n in range(15) if n != 1)
    assert machine.devices.reads == 1 and machine.dsp.ticks == 0
    assert machine.dsp.frame_word == 0 and machine.dsp.frame_due == 1
    assert machine.poll_reads.cooperative_yields == 1
    assert not machine.poll_reads._wait_gate.active and machine.poll_reads._waiting is None
    assert machine.read(PollReadCache.PC, len(PollReadCache.CODE)) == PollReadCache.CODE


def test_resume_runs_real_lsrs_branch_and_ready_read_matching_same_original_instruction_schedule(backend):
    optimized, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    optimized.poll_reads.begin_slice(cooperative=True)
    optimized._run_cpu(6000)
    reference._run_cpu(1)
    assert optimized.cpu.snapshot() == reference.cpu.snapshot()
    optimized.pending = None
    for machine in (optimized, reference):
        # The caller advances the actual causal device, rather than fabricating
        # readiness in a CPU callback. No IRQ or wall-time advancement is hidden.
        machine.dsp.advance(1)
        machine._run_cpu(3)  # LSRS; taken BEQ; original ready LDRH.
        assert machine.cpu.reg(15) == 0x544C and machine.cpu.reg(1) == 0x9000
        assert machine.cpu.reg(5) == 0  # Previous zero value was shifted by LSRS.
        machine._run_cpu(2)  # LSRS; untaken BEQ.
        assert machine.cpu.reg(5) == 1 and machine.cpu.reg(15) == 0x5450
        assert machine.pending is None
    assert optimized.diagnostic_state() == reference.diagnostic_state()
    assert optimized.devices.reads == 2


@pytest.mark.parametrize('enabled,cooperative', [(True, False), (False, True), (False, False)])
def test_deterministic_or_disabled_policy_keeps_full_original_quantum(backend, enabled, cooperative):
    machine = PollFixture(backend, enabled=enabled)
    machine.poll_reads.begin_slice(cooperative=cooperative)
    machine._run_cpu(60)
    assert machine.devices.reads == 20 and machine.pending is None
    assert machine.poll_reads.cooperative_yields == 0


def test_count_boundary_after_load_does_not_leave_stale_wait_gate(backend):
    machine = PollFixture(backend)
    machine.poll_reads.begin_slice(cooperative=True)
    machine._run_cpu(1)
    assert machine.cpu.reg(15) == 0x544C and machine.pending is None
    assert not machine.poll_reads._wait_gate.active and machine.poll_reads._waiting is None
    machine.dsp.advance(1)
    machine.poll_reads.begin_slice(cooperative=True)
    machine._run_cpu(3)
    assert machine.pending is None and machine.cpu.reg(1) == 0x9000
    assert machine.poll_reads.cooperative_yields == 0


@pytest.mark.parametrize('boundary', ['flush', 'next_slice', 'write'])
def test_interrupted_context_is_disarmed_before_a_later_successor_can_stop(backend, boundary):
    machine = PollFixture(backend)
    machine.poll_reads.begin_slice(cooperative=True)
    machine.cpu.run(1)  # Deliberately bypass normal end-slice cleanup.
    assert machine.poll_reads._wait_gate.active
    if boundary == 'flush':
        machine.poll_reads.flush()
    elif boundary == 'next_slice':
        machine.poll_reads.begin_slice(cooperative=False)
    else:
        machine.device_write(machine.devices, machine.dsp.FRAME_REQUEST, 2, 0)
    assert not machine.poll_reads._wait_gate.active
    machine.cpu.run(1)  # The original LSRS can now run normally.
    assert machine.cpu.reg(15) == 0x544E and machine.pending is None
    assert machine.poll_reads.cooperative_yields == 0


@pytest.mark.parametrize('change', [
    'pc', 'cpsr', 'r1', 'r3', 'code', 'deadline', 'ticks', 'ready',
    'released', 'pending_trap', 'disabled', 'policy', 'irq',
])
def test_successor_revalidates_cpu_device_and_policy_proof_before_yield(backend, change):
    machine = PollFixture(backend)
    machine.poll_reads.begin_slice(cooperative=True)
    machine.cpu.run(1)
    assert machine.poll_reads._wait_gate.active
    if change == 'pc':
        machine.cpu.branch(PollReadCache.PC | 1)
    elif change == 'cpsr':
        machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr ^ 0x20000000)
    elif change == 'r1':
        machine.cpu.set_reg(1, 1)
    elif change == 'r3':
        machine.cpu.set_reg(3, PollReadCache.ADDRESS - 7)
    elif change == 'code':
        machine.memory.write_code(PollReadCache.PC, b'\x00\x89')
    elif change == 'deadline':
        machine.dsp.frame_due += 1
    elif change == 'ticks':
        machine.dsp.ticks += 1
    elif change == 'ready':
        machine.dsp.advance(1)
    elif change == 'released':
        machine.dsp.frame_requested = False
    elif change == 'pending_trap':
        machine.pending = ('trap', 'existing sentinel')
    elif change == 'disabled':
        machine.poll_reads.enabled = False
    elif change == 'policy':
        machine.poll_reads.cooperative = False
    else:
        machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr & ~0x80)
        assert machine.cpu.take_exception('irq')
    # Isolate the commit observer to avoid deliberately malformed next loads.
    machine.poll_reads._committed_wait(machine.uc, machine.cpu.reg(15), 2, None)
    assert machine.poll_reads.cooperative_yields == 0
    assert not machine.poll_reads._wait_gate.active and machine.poll_reads._waiting is None
    assert machine.pending == (('trap', 'existing sentinel') if change == 'pending_trap' else None)


@pytest.mark.parametrize('change', ['hash', 'size', 'code', 'address', 'not_requested', 'nonzero', 'due'])
def test_unknown_or_malformed_load_never_arms_elapsed_wait(backend, change):
    machine = PollFixture(backend)
    if change in ('hash', 'size'):
        if change == 'hash':
            machine.firmware.sha256 = 'f' * 64
        else:
            machine.firmware.data = b''
        machine.poll_reads = PollReadCache(machine, machine.poll_reads.cache)
    elif change == 'code':
        machine.memory.write_code(PollReadCache.PC + 2, b'\xcd\x0f')
    elif change == 'address':
        machine.cpu.set_reg(3, PollReadCache.ADDRESS - 7)
    elif change == 'not_requested':
        machine.dsp.frame_requested = False
    elif change == 'nonzero':
        machine.dsp.frame_word = 0x8000
    else:
        machine.dsp.frame_due = machine.dsp.ticks
    machine.poll_reads.begin_slice(cooperative=True)
    if change == 'address':
        with pytest.raises(Trap, match='unaligned halfword'):
            machine._run_cpu(3)
    else:
        machine._run_cpu(3)
    assert machine.pending is None
    assert machine.poll_reads.cooperative_yields == 0
    assert not machine.poll_reads._wait_gate.active and machine.poll_reads._waiting is None


def test_wait_does_not_repeat_or_replace_same_committed_load_when_no_device_time_elapsed(backend):
    machine = PollFixture(backend)
    machine.poll_reads.begin_slice(cooperative=True)
    machine._run_cpu(60)
    machine.pending = None
    machine.poll_reads.begin_slice(cooperative=True)
    machine._run_cpu(60)
    assert machine.pending[0] == 'device_wait' and machine.cpu.reg(15) == 0x544C
    assert machine.devices.reads == 2 and machine.poll_reads.cooperative_yields == 2
    assert machine.dsp.ticks == 0 and machine.dsp.frame_due == 1


def test_bad_cooperative_selection_is_rejected(backend):
    machine = PollFixture(backend)
    with pytest.raises(ValueError, match='must be boolean'):
        machine.poll_reads.begin_slice(cooperative=1)
