"""Generic scalar-filter guards; no firmware or handset values are embedded."""
import struct
import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R3
from phoneemu.native_hooks import NativeHooks, CounterMMIORead


BASE, ADDRESS, PC = 0x2000, 0x2020, 0x1000
CODE = struct.pack('<I', 0xE1D010B0)  # LDRH r1,[r0], single unsigned load.


class Counter:
    def __init__(self, mode='native', operation=CounterMMIORead.INCREMENT, helper=None):
        self.helper = helper or NativeHooks(mode)
        if mode == 'native' and not self.helper.counter_mmio_available:
            pytest.skip('optional counter-MMIO native extension is unavailable')
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, CODE)
        self.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
        self.uc.reg_write(UC_ARM_REG_R0, ADDRESS)
        self.operation, self.slow, self.rows = operation, [], []
        self.repeat = 0
        self.last = None
        self.cache = self.helper.map_counter_mmio(self.uc, BASE, 0x1000,
                                                  self.read, self.write)
        self.cache.before_slow = self.flush
        self.cache.begin_counter()

    def flush(self):
        rows = self.cache.drain_counter()
        self.rows.extend(rows)
        if rows:
            self.last, self.repeat = rows[-1][3:]

    def read(self, uc, offset, width, data):
        self.slow.append((offset, width))
        state = self.cache.counter
        if self.operation == self.cache.INCREMENT:
            if state.value == state.maximum:
                raise ValueError('bounded counter overflow')
            state.value += 1
        elif self.operation == self.cache.DECREMENT:
            state.value = max(0, state.value - 1)
        value = state.value
        self.repeat = self.repeat + 1 if self.last == value else 1
        self.last = value
        if width == 2 and offset == ADDRESS - BASE:
            self.cache.learn_counter(offset=offset, pc=PC, cpsr=uc.reg_read(UC_ARM_REG_CPSR),
                code=bytes(uc.mem_read(PC, 4)), address_register=UC_ARM_REG_R0,
                address_addend=0, operation=self.operation, value=value, repeat=self.repeat)
        return value

    def write(self, uc, offset, width, value, data):
        self.last, self.repeat = None, 0

    def run(self):
        self.uc.emu_start(PC, 0, count=1)
        return self.uc.reg_read(UC_ARM_REG_R1)


@pytest.mark.parametrize('mode', ['python', 'native'])
def test_opt_in_counter_executes_load_and_preserves_integer_results(mode):
    counter = Counter(mode)
    assert [counter.run() for _ in range(8)] == list(range(1, 9))
    assert counter.cache.counter.value == 8
    counter.flush()
    assert len(counter.rows) == (7 if mode == 'native' else 0)
    assert len(counter.slow) == (1 if mode == 'native' else 8)
    assert counter.uc.reg_read(UC_ARM_REG_CPSR) == 0xD3


def test_native_ring_drains_before_65th_transaction_and_preserves_order():
    counter = Counter()
    assert [counter.run() for _ in range(130)] == list(range(1, 131))
    counter.flush()
    assert len(counter.slow) == 2
    assert [row[3] for row in counter.rows] == list(range(2, 66)) + list(range(67, 131))


def test_native_decrement_saturates_and_eligible_outer_release_falls_back():
    counter = Counter(operation=CounterMMIORead.DECREMENT)
    counter.cache.counter.value = 4
    assert counter.run() == 3  # Learn through the complete callback.
    assert counter.run() == 2
    counter.cache.counter.release_clear_mask = 0x80
    counter.uc.reg_write(UC_ARM_REG_CPSR, 0x53)  # IRQ permitted; FIQ masked.
    assert counter.run() == 1  # New CPSR requires its own proved context.
    assert len(counter.slow) == 2
    assert counter.run() == 0  # Outer release retained on original route.
    assert len(counter.slow) == 3
    assert counter.run() == 0  # Underflow has established saturating policy.


def test_native_outer_release_does_not_confuse_masked_irq_with_eligible_fiq():
    counter = Counter(operation=CounterMMIORead.DECREMENT)
    counter.cache.counter.value = 2
    assert counter.run() == 1
    counter.cache.counter.release_clear_mask = 0x80
    assert counter.run() == 0  # CPSR.I is set, IRQ is ineligible.
    assert len(counter.slow) == 1
    counter.cache.counter.value = 1
    counter.cache.counter.release_clear_mask = 0x40
    counter.uc.reg_write(UC_ARM_REG_CPSR, 0x93)  # IRQ masked, FIQ permitted.
    assert counter.run() == 0
    assert len(counter.slow) == 2


def test_native_overflow_uses_original_exception_callback_before_mutation():
    counter = Counter()
    assert counter.run() == 1
    counter.cache.counter.value = 0xFFFF
    with pytest.raises(ValueError, match='overflow'):
        counter.run()
    assert counter.cache.counter.value == 0xFFFF
    assert len(counter.slow) == 2


@pytest.mark.parametrize('repeat', [4095, 65535])
def test_native_diagnostic_threshold_is_on_original_callback(repeat):
    counter = Counter(operation=CounterMMIORead.PEEK)
    assert counter.run() == 0
    counter.repeat = repeat
    counter.cache.counter.polls[0].repeat = repeat
    assert counter.run() == 0
    assert len(counter.slow) == 2
    assert counter.repeat == repeat + 1
    assert counter.cache.pending_reads == 0


def test_native_code_and_base_guards_do_not_mutate_scalar_on_miss():
    counter = Counter()
    assert counter.run() == 1
    # Same MMIO address and PC, changed destination register: original callback
    # remains responsible for learning the newly proved instruction.
    counter.uc.mem_write(PC, struct.pack('<I', 0xE1D020B0))
    counter.uc.ctl_remove_cache(PC, PC + 4)
    counter.run()
    assert len(counter.slow) == 2 and counter.cache.counter.value == 2
    counter.cache.end_counter()
    counter.run()
    assert len(counter.slow) == 3 and counter.cache.counter.value == 3


def test_ordinary_mapper_and_direct_python_reads_never_enable_counter():
    counter = Counter()
    assert counter.run() == 1
    counter.cache.end_counter()
    assert counter.run() == 2 and len(counter.slow) == 2
    normal = counter.helper.map_mmio(counter.uc, 0x4000, 0x1000,
                                    lambda *args: 7, lambda *args: None)
    assert not isinstance(normal, CounterMMIORead)


def test_unaligned_effective_address_cannot_consume_aligned_counter_rule():
    counter = Counter()
    assert counter.run() == 1
    slow = []
    counter.cache.read_callback = lambda uc, offset, width, data: slow.append((offset, width)) or 0
    counter.uc.reg_write(UC_ARM_REG_R0, ADDRESS + 1)
    counter.run()
    assert counter.cache.counter.value == 1
    assert counter.cache.pending_reads == 0 and slow


def test_memory_observer_stop_retains_original_bus_side_effect_semantics():
    results = []
    for mode in ('python', 'native'):
        counter = Counter(mode)
        assert counter.run() == 1
        counter.uc.hook_add(UC_HOOK_MEM_READ,
            lambda uc, access, address, width, value, data: uc.emu_stop())
        counter.run()
        counter.flush()
        results.append((counter.cache.counter.value,
                        counter.uc.reg_read(UC_ARM_REG_R1)))
    # Unicorn still performs the MMIO read after this ordinary observer stops;
    # the original callback also consumes the counter. Alignment cancellation
    # instead has a changed effective-address operand and keeps the slow route.
    assert results[0] == results[1]
    assert results[0][0] == 2


def test_pending_static_cache_reads_are_drained_before_counter_read():
    counter = Counter()
    assert counter.run() == 1
    counter.uc.mem_write(PC + 4, struct.pack('<I', 0xE1D320B0))  # LDRH r2,[r3].
    counter.uc.reg_write(UC_ARM_REG_R3, ADDRESS + 4)
    counter.cache.arm(ADDRESS + 4 - BASE, 2, 0, PC + 4, 0xD3, 2,
                      address_register=UC_ARM_REG_R3)
    counter.uc.emu_start(PC + 4, 0, count=1)
    assert counter.cache._state.skipped == 1
    skipped = []
    original_flush = counter.flush
    def flush_both():
        skipped.append(counter.cache.drain())
        original_flush()
    counter.cache.before_slow = flush_both
    assert counter.run() == 2
    assert skipped == [1]
    assert len(counter.slow) == 2 and not counter.cache.pending_reads


def test_pending_counter_records_cannot_be_overtaken_by_static_cache_hit():
    counter = Counter()
    assert counter.run() == 1
    assert counter.run() == 2
    assert counter.cache.pending_reads == 1
    counter.uc.mem_write(PC + 4, struct.pack('<I', 0xE1D320B0))
    counter.uc.reg_write(UC_ARM_REG_R3, ADDRESS + 4)
    counter.cache.arm(ADDRESS + 4 - BASE, 2, 0, PC + 4, 0xD3, 2,
                      address_register=UC_ARM_REG_R3)
    counter.cache.read_callback = lambda *args: 0
    counter.uc.emu_start(PC + 4, 0, count=1)
    assert counter.cache._state.skipped == 0
    assert [row[3] for row in counter.rows] == [2]
    assert counter.cache.pending_reads == 0


@pytest.mark.parametrize('count', [0, 1, 82, 128, 129])
def test_optional_native_poll_invalidation_matches_bounded_python_loop(count):
    native = Counter()
    fallback = Counter('python')
    for counter in (native, fallback):
        state = counter.cache.counter
        state.poll_count = count
        state.value, state.active, state.record_count = 27, 1, 1
        state.records[0].value = 9
        for index, poll in enumerate(state.polls):
            poll.offset, poll.pc, poll.value = index * 2, PC + index * 4, index
            poll.repeat, poll.valid = index + 1, 1
        before = [(poll.offset, poll.pc, poll.value, poll.repeat) for poll in state.polls]
        counter.cache.clear_counter_polls()
        assert [(poll.offset, poll.pc, poll.value, poll.repeat) for poll in state.polls] == before
        assert [poll.valid for poll in state.polls] == [0] * min(count, 128) + [1] * (128 - min(count, 128))
        assert state.value == 27 and state.active == 1 and state.record_count == 1
        assert state.records[0].value == 9
    assert native.cache._native_clear_polls is not None
    assert fallback.cache._native_clear_polls is None


def test_older_counter_helper_missing_invalidation_export_retains_python_loop():
    helper = NativeHooks('native')
    if not helper.counter_mmio_available:
        pytest.skip('optional counter-MMIO extension is unavailable')
    class OlderLibrary:
        def __init__(self, real):
            self.real = real
        def __getattr__(self, name):
            if name == 'phoneemu_counter_mmio_clear_polls':
                raise AttributeError(name)
            return getattr(self.real, name)
    helper.library = OlderLibrary(helper.library)
    counter = Counter(helper=helper)
    assert counter.cache.backend == 'native' and counter.cache._native_clear_polls is None
    assert counter.run() == 1 and counter.run() == 2
    counter.flush()
    assert counter.cache.counter.polls[0].valid == 1
    counter.cache.clear_counter_polls()
    assert counter.cache.counter.polls[0].valid == 0
    assert counter.run() == 3


def test_older_helper_missing_counter_extension_keeps_original_native_cache():
    counter = Counter()
    real = counter.helper.library
    class OlderLibrary:
        def __getattr__(self, name):
            if name.startswith('phoneemu_counter_mmio_'):
                raise AttributeError(name)
            return getattr(real, name)
    counter.helper.library = OlderLibrary()
    reads = []
    cache = counter.helper.map_counter_mmio(counter.uc, 0x4000, 0x1000,
        lambda *args: reads.append(args) or 7, lambda *args: None)
    assert not isinstance(cache, CounterMMIORead)
    assert cache.backend == 'native'
    counter.uc.reg_write(UC_ARM_REG_R0, 0x4020)
    cache.arm(0x20, 2, 7, PC, 0xD3, 2, address_register=UC_ARM_REG_R0)
    counter.uc.emu_start(PC, 0, count=1)
    assert counter.uc.reg_read(UC_ARM_REG_R1) == 7
    assert cache.drain() == 1 and reads == []


@pytest.mark.parametrize('code,register,addend', [
    (struct.pack('<I', 0xE5901000), UC_ARM_REG_R0, 0),  # Word LDR.
    (CODE, UC_ARM_REG_R1, 0),  # Wrong source register.
    (CODE, UC_ARM_REG_R0, 2),  # Offset not present in original instruction.
])
def test_counter_rejects_unproved_instruction_operands(code, register, addend):
    counter = Counter('python')
    with pytest.raises(ValueError, match='instruction'):
        counter.cache.learn_counter(offset=ADDRESS - BASE, pc=PC, cpsr=0xD3,
            code=code, address_register=register, address_addend=addend,
            operation=CounterMMIORead.INCREMENT, value=1, repeat=1)
