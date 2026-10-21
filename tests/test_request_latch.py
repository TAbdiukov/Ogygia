"""Native request stores retain immediately visible device state and events."""
import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ_AFTER
from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
from unicorn.unicorn_py3 import unicorn as binding

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine


PC, BASE, REQUEST, STATUS = 0x1000, 0x2000, 0x2048, 0x2028
REQUEST_CODE, RELEASE_CODE = bytes.fromhex('1181'), bytes.fromhex('1381')
POLL_PC, POLL_CODE = PC+4, bytes.fromhex('1989cd0bfcd0')


class Latch:
    def __init__(self):
        self.core = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                                sparse_code_hooks=True)
        self.helper, self.uc = self.core.cpu.native_hooks, self.core.uc
        if not self.helper.request_latch_available:
            pytest.skip('optional native request-latch extension is unavailable')
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, REQUEST_CODE+RELEASE_CODE+POLL_CODE)
        self.cache = self.core.map_device(BASE, 0x1000, self,
                                          mapper=self.helper.map_repeated_counter_mmio)
        self.cache.begin_counter()
        self.cache.before_slow = self.flush
        self.fallbacks = []
        self.fallback = self.helper.pending_code_hook(self.uc, self.boundary)
        self.poll = self.helper.committed_zero_poll(self.cache, self.fallback)
        self.latch = self.helper.request_latch(self.cache,
            request_offset=REQUEST-BASE, status_offset=STATUS-BASE)
        assert self.latch is not None
        self.values = self.latch.values
        self.ticks, self.delay = 11, 3
        self.events, self.rows, self.slow_writes, self.slow_reads = [], [], [], []
        self.barriers = []
        # Learn each successful original store before enabling native writes.
        self.store(1)
        self.store(0)
        self.events.clear()
        self.helper.set_python_callback_barrier(self.before, self.after)
        self.publish()

    def publish(self, allow_wait=False):
        self.latch.publish(ticks=self.ticks, delay=self.delay, allow_wait=allow_wait)

    def before(self, kind):
        self.barriers.append(('before', kind))
        self.flush()
        self.latch.revoke()

    def after(self, kind):
        self.barriers.append(('after', kind))
        if kind == 'mmio' and self.core.pending is None:
            self.publish()

    def flush(self):
        for row in self.cache.drain_transactions():
            self.rows.append(row)
            offset, pc, cpsr, value, repeat, kind = row
            if kind == 'latch_request':
                self.events.append(('request', self.latch.ticks+self.latch.delay, pc, cpsr))
            elif kind in ('latch_release', 'latch_abort'):
                self.events.append(('release', kind == 'latch_abort', pc, cpsr))

    def read(self, address, width):
        self.slow_reads.append((address, width))
        if address != STATUS or width != 2:
            raise Trap('unsupported latch read')
        return self.values.word

    def write(self, address, width, value):
        self.slow_writes.append((address, width, value))
        if address != REQUEST or width != 2 or value not in (0, 1):
            raise Trap('unsupported latch write')
        if value and self.values.requested:
            raise Trap('request before prior release')
        aborted = bool(self.values.due_valid)
        self.values.requested, self.values.word = bool(value), 0
        self.values.due_valid = bool(value)
        if value:
            self.values.due = self.ticks+self.delay
        pc, cpsr = self.core.cpu.execution_position()
        self.events.append(('request' if value else 'release',
                            self.ticks+self.delay if value else aborted, pc, cpsr))
        if pc in (PC, PC+2):
            self.latch.learn_store(value=value, pc=pc, cpsr=cpsr,
                code=REQUEST_CODE if value else RELEASE_CODE,
                address_register=UC_ARM_REG_R2, address_addend=8,
                source_register=UC_ARM_REG_R1 if value else UC_ARM_REG_R3)

    def store(self, value):
        self.uc.reg_write(UC_ARM_REG_R2, REQUEST-8)
        self.uc.reg_write(UC_ARM_REG_R1 if value else UC_ARM_REG_R3, value)
        self.core.cpu.branch((PC if value else PC+2)|1)
        self.core.cpu.run(1)

    def boundary(self, uc, pc, size, data):
        self.fallback.disarm()
        self.fallbacks.append((pc, self.poll.read_proof))
        if self.values.requested and self.values.word == 0 and self.values.due_valid:
            uc.emu_stop()

    def prepare_poll(self):
        return self.poll.arm(offset=STATUS-BASE, pc=POLL_PC, code=POLL_CODE,
            address_register=UC_ARM_REG_R3, address_addend=8,
            result_register=UC_ARM_REG_R1, authorize=False)

    def run_poll(self, count=100):
        self.uc.reg_write(UC_ARM_REG_R3, STATUS-8)
        self.core.cpu.branch(POLL_PC|1)
        self.core.cpu.run(count)


def test_native_request_release_mutate_shared_state_before_event_publication():
    device = Latch()
    device.store(1)
    assert device.values.requested and device.values.word == 0
    assert device.values.due_valid and device.values.due == 14
    assert device.events == []
    assert device.cache.pending_reads == 0 and device.cache.pending_transactions == 1
    device.store(0)
    device.store(0)
    assert not device.values.requested and not device.values.due_valid
    device.flush()
    assert [row[-1] for row in device.rows] == ['latch_request', 'latch_abort', 'latch_release']
    assert [event[:2] for event in device.events] == [('request', 14), ('release', True), ('release', False)]
    assert len(device.slow_writes) == 2 and device.barriers == []
    assert device.core.device_transaction is None


@pytest.mark.parametrize('hook', ['sparse', 'range', 'write'])
def test_actual_python_observer_sees_published_event_and_immediate_state(hook):
    device = Latch()
    seen = []
    def observed(*args):
        seen.append((bool(device.values.requested), list(device.events), device.latch.active))
    if hook == 'write':
        device.uc.hook_add(UC_HOOK_MEM_WRITE, observed, begin=REQUEST, end=REQUEST+1)
    elif hook == 'sparse':
        device.uc.hook_add(UC_HOOK_CODE, observed, begin=PC+2, end=PC+2)
    else:
        device.uc.hook_add(UC_HOOK_CODE, observed, begin=PC+2, end=PC+3)
    device.store(1)
    if hook != 'write':
        device.core.cpu.branch((PC+2)|1)
        device.core.cpu.run(1)
    assert seen and seen[0][0] and seen[0][1][0][:2] == ('request', 14)
    assert not seen[0][2]


def test_duplicate_request_retains_original_callback_trap_after_prior_event():
    device = Latch()
    device.store(1)
    device.store(1)
    assert device.core.pending == ('trap', 'request before prior release')
    assert len(device.slow_writes) == 3
    assert len(device.events) == 1 and device.events[0][:2] == ('request', 14)


def test_unmanaged_mmio_callback_is_a_conservative_published_observer():
    device = Latch()
    seen = []
    def read(*args):
        seen.append((device.latch.active, list(device.events)))
        return 7
    device.uc.mmio_map(0x3000, 0x1000, read, None, None, None)
    device.store(1)
    assert bytes(device.uc.mem_read(0x3000, 2)) == b'\x07\0'
    assert seen and not seen[0][0] and seen[0][1][0][:2] == ('request', 14)


def test_later_write_observer_stop_keeps_original_store_and_fragment():
    device = Latch()
    device.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, *args: uc.emu_stop(),
                       begin=REQUEST, end=REQUEST+1)
    device.store(1)
    assert device.values.requested and device.values.due == 14
    assert device.events[0][:2] == ('request', 14)
    assert not device.cache.latch.staged and device.core.device_transaction is None
    device.latch.end()


def test_full_journal_retains_complete_callback_and_event_order():
    device = Latch()
    for index in range(65):
        device.store(1-(index%2))
    device.flush()
    assert len(device.events) == 65
    assert len(device.slow_writes) == 3  # Learning pair, then full-ring miss.
    assert [event[0] for event in device.events] == ['request', 'release']*32+['request']


def test_request_activates_only_prepared_zero_epoch_without_advancing_time():
    device = Latch()
    epoch = device.prepare_poll()
    assert not device.cache.poll.active
    device.publish(allow_wait=True)
    device.store(1)
    device.run_poll()
    result = device.poll.consume()
    assert result['epoch'] == epoch and result['committed'] and not result['fallback_used']
    assert device.core.cpu.reg(15) == POLL_PC+2 and device.core.cpu.reg(1) == 0
    assert device.values.due == 14 and device.ticks == 11
    device.flush()
    assert [row[-1] for row in device.rows] == ['latch_request', 'poll']
    assert device.slow_reads == []


def test_arm_store_consumers_keep_original_instruction_and_full_context():
    device = Latch()
    request_pc, release_pc = PC+0x100, PC+0x104
    request_code, release_code = bytes.fromhex('b010c2e1'), bytes.fromhex('b030c2e1')
    device.uc.mem_write(request_pc, request_code+release_code)
    def store(value):
        device.core.cpu.set_reg(2, REQUEST)
        device.core.cpu.set_reg(1 if value else 3, value)
        device.core.cpu.branch(request_pc if value else release_pc)
        device.core.cpu.run(1)
    for value, pc, code in ((1, request_pc, request_code), (0, release_pc, release_code)):
        store(value)
        device.latch.learn_store(value=value, pc=pc, cpsr=device.core.cpu.cpsr,
            code=code, address_register=UC_ARM_REG_R2, address_addend=0,
            source_register=UC_ARM_REG_R1 if value else UC_ARM_REG_R3)
    device.events.clear()
    device.rows.clear()
    before = device.core.cpu.snapshot()
    store(1)
    assert device.core.cpu.cpsr == before['cpsr']
    assert device.core.cpu.reg(15) == request_pc+4
    store(0)
    device.flush()
    assert [row[-1] for row in device.rows] == ['latch_request', 'latch_abort']
    assert len(device.slow_writes) == 4


def test_revoking_future_authorization_keeps_an_already_accepted_zero():
    device = Latch()
    device.prepare_poll()
    device.publish(allow_wait=True)
    device.store(1)
    device.run_poll(1)
    assert device.cache.poll.pending and device.poll.read_proof is not None
    device.latch.revoke()
    assert device.cache.poll.pending
    device.core.cpu.run(1)
    result = device.poll.consume()
    assert not result['committed'] and result['fallback_used']
    assert device.core.cpu.reg(15) == POLL_PC+2 and len(device.fallbacks) == 1
    device.latch.end()
    assert not device.fallback.active


def test_read_after_observer_preserves_zero_load_but_rejects_changed_board_wait():
    device = Latch()
    device.prepare_poll()
    device.publish(allow_wait=True)
    device.store(1)
    def changed(uc, *args):
        assert device.poll.read_proof is not None
        device.values.word, device.values.due_valid = 0x8001, 0
    # The Python binding omits READ_AFTER from hook_add's accepted handler
    # table. Register its native documented signature and the same observer
    # barrier used by routed Python hooks, rather than changing the binding.
    @binding.uccallback(device.uc, binding.HOOK_MEM_ACCESS_CFUNC)
    def after_read(uc, access, address, width, value, data):
        device.helper._python_callback('observer', changed, uc)
    device.helper._register(device.uc, UC_HOOK_MEM_READ_AFTER, after_read, None,
        (after_read,), begin=STATUS, end=STATUS+1)
    device.run_poll(2)
    result = device.poll.consume()
    assert not result['committed'] and result['fallback_used']
    assert device.core.cpu.reg(1) == 0 and device.core.cpu.reg(15) == POLL_PC+4
    assert len(device.fallbacks) == 1 and device.slow_reads == []
    device.latch.end()
    assert not device.fallback.active and not device.poll.gate.active
    device.core.cpu.run(1)
    assert len(device.fallbacks) == 1


@pytest.mark.parametrize('change', [dict(value=2), dict(code=b'\0\0'),
    dict(address_addend=6), dict(source_register=UC_ARM_REG_R2)])
def test_unproved_store_operands_are_rejected(change):
    device = Latch()
    kwargs = dict(value=1, pc=PC, cpsr=device.core.cpu.cpsr, code=REQUEST_CODE,
                  address_register=UC_ARM_REG_R2, address_addend=8,
                  source_register=UC_ARM_REG_R1)
    with pytest.raises(ValueError):
        device.latch.learn_store(**(kwargs|change))


def test_older_helper_cannot_opt_in_to_request_latch():
    device = Latch()
    library = device.helper.library
    class Older:
        def __getattr__(self, name):
            if name.startswith('phoneemu_request_latch_'):
                raise AttributeError(name)
            return getattr(library, name)
    device.helper.library = Older()
    assert not device.helper.request_latch_available


def test_missing_optional_exports_keep_the_original_store_mapper():
    reference = Latch()
    core = CoreMachine(native_hooks='native', grouped_pending_hooks=True)
    helper = core.cpu.native_hooks
    library = helper.library
    class Older:
        def __getattr__(self, name):
            if name.startswith('phoneemu_request_latch_'):
                raise AttributeError(name)
            return getattr(library, name)
    helper.library = Older()
    writes = []
    class Device:
        def write(self, address, width, value):
            writes.append((address, width, value))
        def read(self, address, width):
            return 0
    cache = core.map_device(BASE, 0x1000, Device(), mapper=helper.map_repeated_counter_mmio)
    assert not cache.request_latches_available
    assert helper.request_latch(cache, request_offset=REQUEST-BASE, status_offset=STATUS-BASE) is None
    core.uc.mem_map(PC, 0x1000)
    core.uc.mem_write(PC, REQUEST_CODE)
    core.cpu.set_reg(2, REQUEST-8)
    core.cpu.set_reg(1, 1)
    cache.begin_counter()
    core.cpu.branch(PC|1)
    core.cpu.run(1)
    assert writes == [(REQUEST, 2, 1)] and core.device_transaction is None


@pytest.mark.parametrize('values', [dict(ticks=-1, delay=1), dict(ticks=0, delay=0),
    dict(ticks=0xffffffffffffffff, delay=1), dict(ticks=0, delay=1, allow_wait=1)])
def test_interval_publication_rejects_unbounded_or_unproved_values(values):
    device = Latch()
    with pytest.raises(ValueError):
        device.latch.publish(**values)
