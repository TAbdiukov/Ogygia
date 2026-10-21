"""Native zero-poll transport stops only after the original load commits."""
import struct

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R1, UC_ARM_REG_R3

from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


PC, BASE, ADDRESS = 0x1000, 0x2000, 0x2020
CODE = bytes.fromhex('1989cd0bfcd0')  # LDRH r1,[r3,#8]; LSRS r5,r1,#15; BEQ.


class Poll:
    def __init__(self, *, earlier=None):
        self.core = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                                sparse_code_hooks=True)
        self.helper, self.uc = self.core.cpu.native_hooks, self.core.uc
        if not self.helper.committed_poll_available:
            pytest.skip('optional native committed-poll extension is unavailable')
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, CODE)
        self.uc.reg_write(UC_ARM_REG_R3, ADDRESS-8)
        self.uc.reg_write(UC_ARM_REG_R1, 0x1234)
        self.core.cpu.branch(PC|1)
        self.rows, self.fallbacks, self.slow_reads = [], [], []
        self.repeat, self.value, self.opaque = 0, 0, True
        self.fallback_stop = True
        self.fallback_error = None
        self.cache = self.core.map_device(BASE, 0x1000, self,
                                          mapper=self.helper.map_repeated_counter_mmio)
        self.cache.before_slow = self.flush
        self.cache.begin_counter()
        self.earlier = (self.helper.pending_code_hook(self.uc,
            lambda uc, pc, size, data: earlier(self, uc, pc, size)) if earlier else None)
        self.fallback = self.helper.pending_code_hook(self.uc, self.boundary)
        self.native = self.helper.committed_zero_poll(self.cache, self.fallback)
        assert self.native is not None

    def flush(self):
        self.rows.extend(self.cache.drain_transactions())

    def read(self, address, width):
        self.slow_reads.append((address, width))
        self.repeat += 1
        if self.repeat >= 65536:
            raise ValueError('ordinary diagnostic limit')
        if (self.value == 0 and self.core.cpu.reg(15) == PC
                and bytes(self.uc.mem_read(PC, len(CODE))) == CODE):
            self.fallback.arm()
        return self.value

    def write(self, address, width, value):
        self.flush()
        self.native.disarm()  # Same pre-write proof flush as the board adapter.
        self.cache.clear_counter_polls()
        self.repeat = 0
        if value == 1:
            self.arm()  # Board predicate established by this successful write.

    def boundary(self, uc, pc, size, data):
        self.fallback.disarm()
        if self.fallback_error is not None:
            raise self.fallback_error
        self.fallbacks.append((pc, self.native.read_proof, self.opaque))
        if self.fallback_stop and self.opaque:
            uc.emu_stop()

    def arm(self, *, repeat=0):
        return self.native.arm(offset=ADDRESS-BASE, pc=PC, code=CODE,
            address_register=UC_ARM_REG_R3, address_addend=8,
            result_register=UC_ARM_REG_R1, repeat=repeat)


def test_native_load_and_exact_committed_boundary_keep_full_cpu_and_journal():
    poll = Poll()
    before = poll.core.cpu.snapshot()
    epoch = poll.arm()
    poll.core.cpu.run(100)
    after = poll.core.cpu.snapshot()
    expected = before['registers'][:]
    expected[1], expected[15] = 0, PC+2
    assert after == dict(registers=expected, cpsr=before['cpsr'])
    assert poll.native.consume() == dict(epoch=epoch, cpsr=before['cpsr'], pc=PC,
        successor=PC+2, committed=True, fallback_used=False, error=0)
    poll.flush()
    assert poll.rows == [(ADDRESS-BASE, PC, before['cpsr'], 0, 1, 'poll')]
    assert poll.slow_reads == poll.fallbacks == []


def test_native_stop_precedes_later_pending_and_sparse_observers_and_reconciles_meter():
    poll = Poll()
    seen = []
    later = poll.helper.pending_code_hook(poll.uc, lambda *args: seen.append('later'))
    later.arm()
    poll.uc.hook_add(UC_HOOK_CODE, lambda *args: seen.append('sparse'), begin=PC+2, end=PC+2)
    poll.helper.sparse_code.reset_meter()
    poll.arm()
    poll.core.cpu.run(100)
    assert seen == ['later']  # Load boundary only; no successor observers.
    meter = poll.helper.sparse_code.meter_snapshot()
    assert meter['entries'] == 1 and meter['last_seen_address'] == PC+2
    assert not meter['last_seen_admitted']


def test_earlier_python_member_forces_full_board_fallback_for_opaque_mutation():
    def earlier(poll, uc, pc, size):
        if pc == PC+2:
            poll.opaque = False
    poll = Poll(earlier=earlier)
    poll.earlier.arm()
    poll.arm()
    poll.core.cpu.run(2)
    result = poll.native.consume()
    assert not result['committed'] and result['fallback_used']
    assert poll.fallbacks[0][0] == PC+2 and not poll.fallbacks[0][2]
    assert poll.core.cpu.reg(15) == PC+4  # Old validation rejects; LSRS executes.


def test_earlier_member_stop_does_not_fabricate_native_scheduler_wait():
    def earlier(poll, uc, pc, size):
        if pc == PC+2:
            uc.emu_stop()
    poll = Poll(earlier=earlier)
    poll.earlier.arm()
    poll.arm()
    poll.core.cpu.run(100)
    result = poll.native.consume()
    assert not result['committed'] and not result['fallback_used']
    assert poll.core.cpu.reg(15) == PC+2 and not poll.fallbacks


@pytest.mark.parametrize('change', ['result', 'cpsr', 'base', 'code'])
def test_changed_commit_proof_invokes_original_guarded_python_member(change):
    poll = Poll()
    poll.arm()
    poll.core.cpu.run(1)
    assert poll.native.read_proof is not None
    if change == 'result':
        poll.uc.reg_write(UC_ARM_REG_R1, 9)
    elif change == 'cpsr':
        poll.uc.reg_write(UC_ARM_REG_CPSR, poll.core.cpu.cpsr ^ 0x80)
    elif change == 'base':
        poll.uc.reg_write(UC_ARM_REG_R3, ADDRESS-6)
    else:
        poll.uc.mem_write(PC+2, b'\0\x25')
        poll.uc.ctl_remove_cache(PC, PC+len(CODE))
    poll.core.cpu.run(1)
    result = poll.native.consume()
    assert not result['committed'] and result['fallback_used']
    assert len(poll.fallbacks) == 1 and poll.core.cpu.reg(15) == PC+2


def test_fallback_exception_keeps_binding_exception_and_stop_semantics():
    def earlier(poll, uc, pc, size):
        pass
    poll = Poll(earlier=earlier)
    poll.earlier.arm()
    poll.fallback_error = ValueError('original pending validation failed')
    poll.arm()
    with pytest.raises(ValueError, match='original pending validation failed'):
        poll.core.cpu.run(100)
    assert poll.native.consume()['fallback_used']


def test_budget_end_at_load_does_not_count_as_observed_commit_boundary():
    poll = Poll()
    poll.arm()
    poll.core.cpu.run(1)
    result = poll.native.consume()
    assert not result['committed'] and not result['fallback_used']
    poll.native.disarm()
    poll.core.cpu.run(1)
    assert poll.core.cpu.reg(15) == PC+4


def test_prepared_guard_refresh_keeps_live_instruction_checks_and_fresh_epoch():
    poll = Poll()
    first = poll.arm()
    poll.core.cpu.run(100)
    poll.flush()
    assert poll.native.consume()['committed']
    poll.core.cpu.branch(PC|1)
    epoch = poll.native.rearm_prepared(repeat=17)
    assert epoch == first+1
    poll.core.cpu.run(100)
    poll.flush()
    assert poll.native.consume()['epoch'] == epoch
    assert poll.rows[-1][4:] == (18, 'poll')
    assert poll.slow_reads == []


def test_prepared_refresh_still_falls_back_when_original_code_changed():
    poll = Poll()
    poll.arm()
    poll.native.disarm()
    poll.uc.mem_write(PC+2, b'\0\x25')
    poll.uc.ctl_remove_cache(PC, PC+len(CODE))
    poll.native.rearm_prepared()
    poll.core.cpu.run(1)
    assert poll.slow_reads == [(ADDRESS, 2)]
    assert poll.native.consume() is None


def test_prepared_refresh_cannot_discard_a_pending_committed_boundary():
    poll = Poll()
    with pytest.raises(RuntimeError, match='absent or pending'):
        poll.native.rearm_prepared()
    poll.arm()
    poll.core.cpu.run(1)
    with pytest.raises(RuntimeError, match='absent or pending'):
        poll.native.rearm_prepared()
    assert poll.native.read_proof is not None
    poll.core.cpu.run(1)
    assert poll.native.consume()['committed']


def test_prepared_inactive_epoch_needs_fresh_read_authorization():
    poll = Poll()
    epoch = poll.native.arm(offset=ADDRESS-BASE, pc=PC, code=CODE,
        address_register=UC_ARM_REG_R3, address_addend=8,
        result_register=UC_ARM_REG_R1, authorize=False)
    assert not poll.cache.poll.active
    poll.native.authorize_read()
    poll.core.cpu.run(100)
    assert poll.native.consume()['epoch'] == epoch


def test_required_fallback_also_revokes_a_future_zero_response():
    poll = Poll()
    poll.arm()
    poll.native.require_fallback()
    poll.value = 0x8000
    poll.core.cpu.run(1)
    assert poll.core.cpu.reg(1) == 0x8000
    assert poll.slow_reads == [(ADDRESS, 2)] and poll.native.read_proof is None
    assert not poll.fallback.active and not poll.native.gate.active


@pytest.mark.parametrize('repeat', [4095, 65535])
def test_warning_and_trap_read_boundaries_use_complete_original_callback(repeat):
    poll = Poll()
    poll.repeat = repeat
    poll.arm(repeat=repeat)
    if repeat == 65535:
        with pytest.raises(ValueError, match='ordinary diagnostic limit'):
            poll.core.cpu.run(100)
    else:
        poll.core.cpu.run(100)
        assert poll.fallbacks and poll.core.cpu.reg(15) == PC+2
    assert poll.slow_reads == [(ADDRESS, 2)]
    assert poll.native.consume() is None


def test_priming_from_architectural_request_write_survives_its_mapped_fragment():
    poll = Poll()
    # STRH r1,[r3,#8] to the same test device precedes its original busy read.
    poll.uc.mem_map(0, 0x1000)
    poll.uc.mem_write(PC-2, struct.pack('<H', 0x8119))
    poll.uc.reg_write(UC_ARM_REG_R1, 1)
    poll.core.cpu.branch((PC-2)|1)
    poll.core.cpu.run(100)
    result = poll.native.consume()
    assert result['committed'] and not result['fallback_used']
    assert poll.slow_reads == [] and poll.core.device_transaction is None


def test_ending_cpu_interval_clears_unconsumed_architectural_write_span():
    poll = Poll()
    poll.cache.poll.write_pending = 1
    poll.native.disarm()
    assert poll.cache.poll.write_pending == 1
    poll.cache.end_counter()
    assert poll.cache.poll.write_pending == 0


def test_cancelled_load_never_reports_an_observed_commit_boundary():
    poll = Poll()
    poll.uc.hook_add(UC_HOOK_MEM_READ, lambda uc, *args: uc.emu_stop(),
                     begin=ADDRESS, end=ADDRESS+1)
    poll.arm()
    poll.core.cpu.run(100)
    result = poll.native.consume()
    assert result is None or not result['committed']
    assert poll.core.cpu.reg(15) == PC and poll.core.cpu.reg(1) == 0x1234


def test_nonadjacent_fallback_slot_and_second_owner_are_rejected():
    poll = Poll()
    assert poll.helper.committed_zero_poll(poll.cache, poll.fallback) is None


@pytest.mark.parametrize('changed', [dict(offset=1), dict(code=b'\0\0'),
    dict(result_register=UC_ARM_REG_R3), dict(address_addend=6),
    dict(cpsr_mask=0), dict(repeat=65536)])
def test_unproved_load_forms_cannot_arm_native_zero_response(changed):
    poll = Poll()
    kwargs = dict(offset=ADDRESS-BASE, pc=PC, code=CODE,
                  address_register=UC_ARM_REG_R3, address_addend=8,
                  result_register=UC_ARM_REG_R1)
    with pytest.raises(ValueError):
        poll.native.arm(**(kwargs | changed))
