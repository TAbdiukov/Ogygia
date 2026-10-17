"""Controlled original producer and native IRQ, separately from full boot.

The natural prefix executes original reset to the LCD boundary. The test then
changes only producer argument registers, CPSR.F/I and
PC for an explicitly controlled original-routine entry. It preserves native
SP/LR and does not inject a vector, handler, queue record or exception return.
The original producer's POP may return to the *already present* native LR; the
test stops before executing that unrelated instruction. This is not M3/Home.
"""
from collections import deque
from copy import deepcopy
import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.firmware import IMAGE_SHA256
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


SOURCE = 19
SOURCE_BIT = 1 << SOURCE
PRODUCER, REQUEST, PRODUCER_POP = 0x03B76B1C, 0x03B76B46, 0x03B76B48
CALLBACK, COOKIE = 0x03B5D59F, 0x4A51793C
QUEUE_POINTER, QUEUE_A, QUEUE_B = 0x03166AD0, 0x031667C8, 0x0316694C

# runtime, raw file offset, length; half-open extents, separately established.
# ROM rule is used only for these individually bounded upper-image intervals.
IDENTITIES = ((0, 0xC00000, 0x4F4),
              (0x13924, 0xFD2E80, 0xB4),
              (0x11AE4, 0xFD1040, 0x10),
              (0x03B6AD82, 0xB6AD82, 6),
              (PRODUCER, 0xB76B1C, 0x38),
              (0x03B76B54, 0xB76B54, 0x34),
              (CALLBACK & ~1, 0xB5D59E, 2))


def architecture(machine):
    """Export a private backend context without switching live CPU banks."""
    return export_context(machine.cpu.save(), machine.cpu)


def assert_original_identities(machine):
    assert machine.firmware.sha256 == IMAGE_SHA256
    for address, raw, size in IDENTITIES:
        assert machine.read(address, size) == machine.firmware.data[raw:raw+size]


@pytest.mark.parametrize('fiq_masked', (False, True), ids=('fiq-unmasked', 'fiq-masked'))
def test_original_source19_producer_vectors_and_returns_with_native_banked_frames(firmware, tmp_path, fiq_masked):
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32),
        output=tmp_path/'source19', fresh=True, stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    assert_original_identities(machine)
    irq = machine.board.interrupts
    # These must come from original startup; never repair an insufficient seed.
    assert machine.u32(0x3C354) == 0x13925
    assert irq.configuration[SOURCE] == 1 and irq.owners[SOURCE] == 'deferred-work'
    assert not irq.mask & SOURCE_BIT and irq.causes == 0 and irq.depth == 0
    queue = machine.u32(QUEUE_POINTER)
    assert queue in (QUEUE_A, QUEUE_B) and machine.read(queue, 1) == b'\0'
    other = QUEUE_B if queue == QUEUE_A else QUEUE_A
    assert machine.read(other, 1) == b'\0'
    seed = architecture(machine)
    assert seed['cpsr'] & 0x3F == 0x33
    assert seed['banks'][str(0x12)]['registers'][5] == 0x3C2FC
    native_sp, native_lr = machine.cpu.reg(13), machine.cpu.reg(14)
    assert native_lr & 1
    return_boundary = native_lr & ~1
    assert 0x03800000 <= return_boundary < 0x04000000
    before_mask, before_entries = irq.mask, machine.irq_entries
    before_nor = machine.flash.snapshot()

    # Explicit controlled original producer entry: no stack, queue or LR writes.
    machine.uc.reg_write(UC_ARM_REG_CPSR,
        (machine.cpu.cpsr & ~0xC0) | (0x40 if fiq_masked else 0))
    machine.cpu.set_reg(0, CALLBACK)
    machine.cpu.set_reg(1, COOKIE)
    machine.cpu.branch(PRODUCER | 1)
    capture = {}
    events = []
    phase = {'resumed': False, 'returned': False}
    # Reference the backend's actual pre-instruction state across the complete
    # original IRQ entry/dispatcher/exception-return path, independently of
    # the model's width-aware history label. Existing bank/frame assertions
    # below remain the architectural oracle.
    history_reference = deque(machine.recent_instructions, maxlen=32)

    def observe(uc, address, width, data):
        if machine.pending is None:
            cpsr = uc.reg_read(UC_ARM_REG_CPSR)
            history_reference.append(dict(address=address, width=width,
                state='Thumb' if cpsr & 32 else 'ARM'))
            assert list(machine.recent_instructions) == list(history_reference)
            assert width != 2 or cpsr & 32
        if address == REQUEST:
            assert width == 2 and machine.cpu.reg(0) == 2
            assert irq.causes == 0 and irq.depth == 0
            capture['before_request'] = architecture(machine)
            capture['queue_record'] = machine.read(queue, 16)
            assert capture['queue_record'][0] == 1
            assert capture['queue_record'][4] == 0
            assert machine.u32(queue+8) == CALLBACK
            assert machine.u32(queue+12) == COOKIE
        if address in (0x18, 0x40, 0x5C, 0x60, 0x210, 0x13924, 0x1392A,
                       0x13988, 0x13992, CALLBACK & ~1, 0x214, 0x218, 0x2B4, 0x2B8):
            events.append((address, machine.context()))
        if address == 0x18:
            capture['entry'] = architecture(machine)
            capture['exception'] = deepcopy(machine.cpu.last_exception)
            assert irq.causes == SOURCE_BIT
        if address == 0x5C:
            # Original 0x40..0x58 uses banked IRQ LR as scratch before MSR
            # switches to SVC. Its final value is not the initial link PC+4.
            capture['irq_before_svc_switch'] = architecture(machine)
        if address == 0x13924:
            assert machine.context()['state'] == 'Thumb'
            assert machine.cpu.cpsr & 31 == 0x13
        if address == 0x1392A:
            assert irq.causes == SOURCE_BIT  # Before original STRH deasserts it.
        if address == (CALLBACK & ~1):
            assert machine.cpu.reg(0) == COOKIE
            assert not irq.causes & SOURCE_BIT
        # Production IRQ arbitration can stop at the first pre-POP hook before
        # user hooks run. Use the completed original LDM^ observation to identify
        # the *resumed* occurrence without relying on hook ordering after stop.
        if (address == PRODUCER_POP and not phase['resumed']
                and machine.irq_entries == before_entries+1
                and any(pc == 0x2B8 for pc, context in events)):
            capture['resumed'] = architecture(machine)
            phase['resumed'] = True
            machine.pending = ('stop', 'SOURCE19_ORIGINAL_IRQ_RETURN')
            uc.emu_stop()
        elif address == return_boundary and phase['resumed'] and not phase['returned']:
            capture['producer_return'] = architecture(machine)
            phase['returned'] = True
            machine.pending = ('stop', 'SOURCE19_ORIGINAL_PRODUCER_RETURN')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        assert machine.run(1000, quantum=64) == 'SOURCE19_ORIGINAL_IRQ_RETURN'
        before, entry, resumed = (capture[key] for key in ('before_request', 'entry', 'resumed'))
        exception = capture['exception']
        assert exception == dict(kind='irq', pc=PRODUCER_POP, saved_cpsr=before['cpsr'],
            cpsr=(before['cpsr'] & ~0x3F) | 0x12 | 0x80,
            lr=PRODUCER_POP+4, vector=0x18)
        assert entry['pc'] == 0x18 and entry['cpsr'] == exception['cpsr']
        assert entry['shared'] == before['shared']
        assert bool(before['cpsr'] & 0x40) is fiq_masked

        # Full architectural comparison accounts only for actual IRQ entry,
        # native IRQ-LR scratch use and SVC MSR SPSR before LDM^ return.
        expected = deepcopy(before)
        expected['pc'] = PRODUCER_POP  # STRH itself has no register/flag writeback.
        irq_scratch_lr = (exception['cpsr'] & ~0x1F) | 0x13
        assert capture['irq_before_svc_switch']['banks'][str(0x12)]['registers'][6] == irq_scratch_lr
        expected['banks'][str(0x12)]['registers'][6] = irq_scratch_lr
        expected['banks'][str(0x12)]['spsr'] = before['cpsr']
        expected['banks'][str(0x13)]['spsr'] = before['cpsr']
        assert resumed == expected
        assert resumed['banks'][str(0x11)] == before['banks'][str(0x11)]
        assert irq.causes == 0 and irq.mask == before_mask and irq.depth == 0
        assert machine.u32(QUEUE_POINTER) == other
        assert machine.read(queue, 1) == machine.read(other, 1) == b'\0'
        assert machine.irq_entries == before_entries+1
        assert [pc for pc, context in events].count(0x18) == 1
        assert [pc for pc, context in events].count(CALLBACK & ~1) == 1
        ordered = [0x18, 0x40, 0x5C, 0x60, 0x210, 0x13924, 0x1392A,
                   0x13988, 0x13992, CALLBACK & ~1, 0x214, 0x218, 0x2B4, 0x2B8]
        assert [pc for pc, context in events] == ordered

        path = tmp_path/'native-irq-return.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        assert architecture(clone) == resumed
        assert clone.board.interrupts.snapshot() == irq.snapshot()
        assert clone.read(queue, 16) == machine.read(queue, 16)
        assert clone.read(other, 16) == machine.read(other, 16)
        # Resume the original POP; its real pushed LR was retained, not supplied
        # by a host sentinel or a manufactured exception-return instruction.
        assert machine.run(100, quantum=64) == 'SOURCE19_ORIGINAL_PRODUCER_RETURN'
        result = capture['producer_return']
        assert result['pc'] == return_boundary
        assert result['cpsr'] == before['cpsr']
        assert machine.cpu.reg(13) == native_sp
        assert result['banks'][str(0x13)]['registers'][:4] == seed['banks'][str(0x13)]['registers'][:4]
        assert result['banks'][str(0x11)] == seed['banks'][str(0x11)]
        assert [machine.cpu.reg(number) for number in (4, 5, 6, 7)] == [
            seed['shared'][number] for number in (4, 5, 6, 7)]
        assert machine.irq_entries == before_entries+1 and irq.causes == 0
        # The restored machine resumes the same original POP independently.
        # One guest instruction stops before the unrelated retained return PC.
        assert clone.run(1, quantum=1) == 'budget_exhausted'
        assert architecture(clone) == result
        assert clone.irq_entries == machine.irq_entries
        assert clone.board.interrupts.snapshot() == irq.snapshot()
        assert_original_identities(machine)
        assert_original_identities(clone)
        after_nor = machine.flash.snapshot()
        assert after_nor['elapsed_ticks'] > before_nor['elapsed_ticks']
        assert {key: value for key, value in after_nor.items() if key != 'elapsed_ticks'} == {
            key: value for key, value in before_nor.items() if key != 'elapsed_ticks'}
    finally:
        machine.uc.hook_del(hook)
