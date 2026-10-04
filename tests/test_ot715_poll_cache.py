"""The original low DSP poll retains CPU execution and every diagnostic boundary.

The isolated harness copies six verified instruction bytes into test RAM and
uses an explicitly declared firmware identity to test the compatibility guard.
One separate test checks those bytes against the external authoritative image.
No synthetic bootstrap, scheduler or UI is exercised by this fixture.
"""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R3

from ot715.devices import Devices
from ot715.dsp import DspControl
from ot715.factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from ot715.machine import OT715Machine
from ot715.poll_cache import PollReadCache
from phoneemu import native_hooks as hooks
from phoneemu.cpu import ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.errors import Trap


_DECLARED_IDENTITY_DATA = bytes(EXPECTED_SIZE)


class PollFixture(OT715Machine):

    def __init__(self, backend, *, enabled=True):
        self.events = []
        # Use the production OT read/write/slice methods with only the generic
        # CPU and DSP bus installed; no complete phone bootstrap is replaced.
        CoreMachine.__init__(self, native_hooks=backend, reset_state=ResetState(cpsr=0xD3),
                             trace=lambda category, event, **fields: self.events.append((category, event, fields)))
        self.time, self.irq_boundary = 0, None
        self.firmware = SimpleNamespace(data=_DECLARED_IDENTITY_DATA, sha256=EXPECTED_SHA256)
        self.memory.map(MemoryRegion(0, 0x10000, 'isolated original DSP poll RAM', 'rwx', fill=0))
        self.write(PollReadCache.PC, PollReadCache.CODE)
        self.devices = Devices(self)
        self.dsp = DspControl(offline=True, trace=self.trace, context=self.context)
        for begin, end in self.dsp.MMIO_RANGES:
            self.devices.route(begin, end, self.dsp)
        cache = self.map_device(PollReadCache.BASE, 0x10000, self.devices,
                                mapper=self.cpu.native_hooks.map_mmio)
        self.poll_reads = PollReadCache(self, cache)
        self.poll_reads.enabled = enabled
        self.dsp.write(self.dsp.FRAME_REQUEST, 2, 1)
        self.cpu.set_reg(3, PollReadCache.ADDRESS - 8)
        self.cpu.branch(PollReadCache.PC | 1)
        # Model the established flags on a continuing zero-valued poll.
        self.uc.reg_write(UC_ARM_REG_CPSR, self.cpu.cpsr | 0x40000000)
        self.events.clear()

    def diagnostic_state(self):
        return self.cpu.snapshot(), self.devices.snapshot(), self.devices.polls, self.dsp.snapshot(), self.events

    def seed_repeat(self, count):
        context = self.context()
        row = dict(operation='read', address=PollReadCache.ADDRESS, width=2,
                   value=0, known=True, **context)
        self.devices.reads = count
        self.devices.polls[(PollReadCache.PC, PollReadCache.ADDRESS, 2)] = (0, count)
        for n in range(max(1, count - 63), count + 1):
            self.devices.recent.append(dict(row, repeat=n))


@pytest.fixture(params=['python', 'native'])
def backend(request, monkeypatch):
    if request.param == 'native':
        filename = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
        if filename:
            monkeypatch.setattr(hooks, '_candidate_paths', lambda: iter((Path(filename),)))
        if not hooks.NativeHooks('auto').cached_mmio_available:
            pytest.skip('optional cached-MMIO native extension has not been built')
    return request.param


def test_raw_external_image_confirms_actual_copied_poll_bytes():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original raw image')
    image = Path(filename).read_bytes()
    offset = 0x507188 + PollReadCache.PC
    assert image[offset:offset + len(PollReadCache.CODE)] == PollReadCache.CODE


@pytest.mark.parametrize('seed, instructions', [(0, 1800), (4093, 180), (65530, 300),
                                              (8193, 27000)])
def test_cached_and_uncached_original_loads_preserve_cpu_devices_rings_and_poll_limits(backend, seed, instructions):
    cached, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    armed_limits = []
    arm = cached.poll_reads.cache.arm
    cached.poll_reads.cache.arm = lambda *args, **kwargs: (
        armed_limits.append(args[5]), arm(*args, **kwargs))[1]
    for machine in (cached, reference):
        machine.seed_repeat(seed)
        machine._run_cpu(instructions)
        assert not machine.poll_reads.cache.active
    assert cached.diagnostic_state() == reference.diagnostic_state()
    if seed == 4093:
        warnings = [fields['repeat'] for category, event, fields in cached.events
                    if category == 'poll' and event == 'repeated_read']
        assert warnings == [4096]
    elif seed == 65530:
        assert cached.devices.reads == 65536
        assert cached.pending == reference.pending
        assert cached.pending[0] == 'trap' and 'polling blocker' in cached.pending[1]
    elif seed == 8193:
        # A batch larger than the diagnostic ring must retain its final 64
        # reads and stop before the 16384th read's sampled trace callback.
        assert cached.devices.reads == 17193
        assert [row['repeat'] for row in cached.devices.recent] == list(range(17130, 17194))
        sampled = [fields['repeat'] for category, event, fields in cached.events
                   if category == 'mmio' and event == 'access']
        assert sampled == [16384]
        assert all(1 <= limit <= PollReadCache.MAX_READS for limit in armed_limits)
        if backend == 'native':
            assert 4096 in armed_limits
        else:
            assert armed_limits == []
    else:
        assert cached.devices.reads == 600
        assert [row['repeat'] for row in cached.devices.recent] == list(range(537, 601))


def test_cache_only_authorizes_original_load_on_supported_pending_zero_snapshot(backend):
    machine = PollFixture(backend)
    armed = []
    arm = machine.poll_reads.cache.arm
    machine.poll_reads.cache.arm = lambda *args, **kwargs: (armed.append((args, kwargs)), arm(*args, **kwargs))[1]
    machine._run_cpu(60)
    assert bool(armed) is (backend == 'native')
    for args, kwargs in armed:
        assert args[0:3] == (0x6028, 2, 0)
        assert args[3] == 0x544A and 1 <= args[5] <= PollReadCache.MAX_READS
        assert kwargs['address_addend'] == 8


@pytest.mark.parametrize('change', ['hash', 'size', 'code', 'wrong_pc', 'not_requested',
                                     'already_due', 'no_deadline', 'nonzero'])
def test_uncertain_instruction_image_or_device_states_never_arm(backend, change):
    machine = PollFixture(backend)
    if change == 'hash':
        machine.firmware.sha256 = 'f' * 64
        machine.poll_reads = PollReadCache(machine, machine.poll_reads.cache)
    elif change == 'size':
        machine.firmware.data = b''
        machine.poll_reads = PollReadCache(machine, machine.poll_reads.cache)
    elif change == 'code':
        machine.memory.write_code(PollReadCache.PC + 2, bytes.fromhex('cd0f'))
    elif change == 'wrong_pc':
        machine.write(0x554A, PollReadCache.CODE)
        machine.cpu.branch(0x554B)
    elif change == 'not_requested':
        machine.dsp.frame_requested = False
    elif change == 'already_due':
        machine.dsp.frame_due = machine.dsp.ticks
    elif change == 'no_deadline':
        machine.dsp.frame_due = None
    else:
        machine.dsp.frame_word = 0x8000
    armed = []
    machine.poll_reads.cache.arm = lambda *args, **kwargs: armed.append(args)
    machine._run_cpu(12 if change == 'nonzero' else 60)
    assert not armed


@pytest.mark.parametrize('boundary', ['write', 'advance', 'irq'])
def test_real_cpu_slice_flushes_cache_before_device_or_exception_boundaries(backend, boundary):
    cached, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    for machine in (cached, reference):
        machine._run_cpu(13)
        assert machine.devices.reads == 5 and not machine.poll_reads.cache.active
        if boundary == 'write':
            machine.device_write(machine.devices, machine.dsp.FRAME_REQUEST, 2, 0)
            assert not machine.devices.polls and not machine.dsp.frame_requested
        elif boundary == 'advance':
            machine.time += 1
            machine.dsp.advance(1)
            machine.cpu.branch(PollReadCache.PC | 1)
            machine._run_cpu(3)
            assert machine.cpu.reg(1) == 0x9000 and machine.cpu.reg(5) == 1
        else:
            machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr & ~0x80)
            assert machine.cpu.take_exception('irq')
            assert machine.cpu.reg(15) == 0x18
    assert cached.diagnostic_state() == reference.diagnostic_state()


def test_any_bus_write_accounts_cache_before_clearing_poll_history(backend):
    cached, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    for machine in (cached, reference):
        # Deliberately leave the CPU read filter active to exercise the write
        # callback itself, rather than relying on the normal end-slice flush.
        machine.cpu.run(13)
        machine.device_write(machine.devices, machine.dsp.FRAME_REQUEST, 2, 0)
        assert not machine.poll_reads.cache.active and machine.devices.reads == 5
        assert not machine.devices.polls
    assert cached.diagnostic_state() == reference.diagnostic_state()


def test_architectural_halfword_store_flushes_before_bus_write_and_fragment_callback(backend):
    cached, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    for machine in (cached, reference):
        machine.cpu.run(13)
        machine.write(0x6000, bytes.fromhex('0180'))  # Test STRH r1,[r0].
        machine.cpu.set_reg(0, machine.dsp.FRAME_REQUEST)
        machine.cpu.set_reg(1, 0)
        machine.cpu.branch(0x6001)
        machine._run_cpu(1)
        assert machine.devices.reads == 5 and machine.devices.writes == 1
        assert machine.device_transaction is None and not machine.dsp.frame_requested
        assert not machine.poll_reads.cache.active
    assert cached.diagnostic_state() == reference.diagnostic_state()


def test_accounting_without_disarm_retains_origin_for_later_cached_reads(backend):
    cached, reference = PollFixture(backend), PollFixture(backend, enabled=False)
    for machine in (cached, reference):
        machine.cpu.run(13)
        machine.poll_reads.flush(disarm=False)
        machine._run_cpu(3)
    assert cached.diagnostic_state() == reference.diagnostic_state()


def test_odd_original_base_register_cannot_hit_normalized_halfword_fragment(backend):
    machine = PollFixture(backend)
    machine.cpu.run(13)
    machine.poll_reads.flush()
    machine.cpu.set_reg(3, PollReadCache.ADDRESS - 7)
    # A deliberately primed cached aligned fragment at the known original PC
    # must fail its live original-address guard when R3 is odd.
    machine.cpu.branch(PollReadCache.PC | 1)
    machine.poll_reads.cache.arm(0x6028, 2, 0, PollReadCache.PC, machine.cpu.cpsr, 4,
                               address_register=UC_ARM_REG_R3,
                               address_addend=8)
    with pytest.raises(Trap, match='unaligned halfword'):
        machine.cpu.run(1)
    assert machine.poll_reads.cache.drain() == 0 and not machine.poll_reads.cache.active
