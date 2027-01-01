"""Original LCD STRBs retain port history, partial words, GRAM and CPU state."""
import os
from pathlib import Path
from contextlib import contextmanager

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715 import state
from ot715.display import LCD_COMMAND_PORT, LCD_DATA_PORT, LCD_PANEL_DESCRIPTOR
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.savestates import StateGraph, save_state, load_state
from phoneemu.errors import Trap


class Trace:
    deferred_events = True

    def __init__(self):
        self.categories = {'lcd', 'lcd_bytes', 'framebuffer', 'assertion', 'timer'}
        self.events = []

    def __call__(self, category, event, **fields):
        if category in self.categories:
            self.events.append((category, event, fields))


@pytest.fixture
def phones(tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the original external OT715 image')
    instances = []

    def create(enabled=True):
        instance = OT715Machine(Path(filename), native_hooks='native', trace=Trace(),
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path/str(len(instances)), audio_config={'enabled': False})
        instances.append(instance)
        if not instance.lcd_writes.supported:
            pytest.skip('optional passive native LCD transport is unavailable')
        instance.lcd_writes.supported = enabled
        return instance
    yield create
    for instance in reversed(instances):
        state.dispose(instance)


def command(instance, number, value=None):
    bus = instance.lcd_bus
    for byte in (number >> 8, number & 255):
        bus.write(LCD_COMMAND_PORT, 1, byte)
    if value is not None:
        for byte in (value >> 8, value & 255):
            bus.write(LCD_DATA_PORT, 1, byte)


def setup(instance, *, cursor=99*32+17, mask=0):
    instance.w32(0x030005B0, LCD_PANEL_DESCRIPTOR)
    command(instance, 5, 4)
    command(instance, 0x11, 99*32+17)
    command(instance, 0x10, 0)
    command(instance, 0x12)
    instance.lcd_bus.write(LCD_DATA_PORT, 2, 0)
    assert instance.milestones['MILESTONE_FIRST_FRAMEBUFFER_WRITE']
    reset_cursor(instance, cursor=cursor, mask=mask)
    instance.time = 53


def reset_cursor(instance, *, cursor=99*32+17, mask=0):
    command(instance, 0x11, cursor)
    command(instance, 0x10, mask)
    command(instance, 0x12)


def copy(instance, words, *, address=LCD_DATA_PORT):
    instance.memory.write(0x51000, b''.join(word.to_bytes(2, 'little') for word in words))
    for register, value in ((0, address), (1, 0x51000), (2, len(words)),
                            (13, 0x500F0), (14, 0x50001)):
        instance.cpu.set_reg(register, value)
    instance.cpu.branch(0x03CF1269)
    instance._run_cpu(9*len(words)+5)
    assert instance.pending is None
    assert instance.cpu.reg(15) == 0x50000
    assert instance.cpu.reg(13) == 0x500F0
    assert instance.device_transaction is None


def store(instance, value, *, pc=0x03CF1272, address=LCD_DATA_PORT):
    instance.cpu.set_reg(3, address)
    instance.cpu.set_reg(4, value)
    instance.cpu.branch(pc | 1)
    instance._run_cpu(1)


def observable(instance):
    display, bus = instance.display, instance.lcd_bus
    return (instance.cpu.snapshot(), bus.snapshot(), dict(bus.gram), dict(bus._partial),
        bytes(display.lcd_raw), display.lcd_writes, set(display.lcd_written_pixels),
        display.source, display.screen(), display.dirty, set(display.dirty_rows),
        instance.irq.snapshot(), instance.dsp.snapshot(), instance.timers.snapshot(),
        instance.frame_timer.snapshot(), instance.time, instance.pending,
        dict(instance.milestones), instance.trace.events)


def warm(instance):
    for _ in range(2):
        reset_cursor(instance)
        copy(instance, (0x1234,)*8)


def test_original_payload_loop_keeps_cpu_gram_partial_digest_trace_and_clock(phones):
    slow, fast = phones(False), phones(True)
    words = (0x1234, 0xABCD, 0x8001, 0x00FF, 0xFF00, 0xFFFF, 0)*4
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        for mask in (0, 0xFCFF, 0xAAAA, 0xFFFF):
            reset_cursor(instance, mask=mask)
            copy(instance, words)
        assert instance.time == 53
    assert observable(fast) == observable(slow)
    assert fast.lcd_writes.fast_writes > 50
    assert slow.lcd_writes.fast_writes == 0


def test_native_commands_and_payloads_keep_cross_port_order_and_read_trap(phones):
    slow, fast = phones(False), phones(True)
    if fast.lcd_writes.commands is None:
        pytest.skip('optional ordered LCD command transport is unavailable')
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        for number, value in ((0x11, 99*32+17), (0x10, 0xAAAA), (0x12, None)):
            copy(instance, (number,), address=LCD_COMMAND_PORT)
            if value is not None:
                copy(instance, (value,))
        copy(instance, (0x1234, 0xABCD, 0xFF00))
        with pytest.raises(Trap, match='Unimplemented OT715 LCD read'):
            instance.lcd_bus.read(LCD_COMMAND_PORT, 1)
    assert observable(fast) == observable(slow)
    assert fast.lcd_writes.command_writes > 0
    assert slow.lcd_writes.command_writes == 0


def test_native_command_high_byte_survives_slice_and_later_observer(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        for _ in range(2):
            copy(instance, (0x12,), address=LCD_COMMAND_PORT)
        store(instance, 0, address=LCD_COMMAND_PORT)
        assert instance.lcd_bus._partial == {'command': 0}
        seen = []
        instance.uc.hook_add(UC_HOOK_MEM_WRITE,
            lambda *args: seen.append(dict(instance.lcd_bus._partial)),
            begin=LCD_COMMAND_PORT, end=LCD_COMMAND_PORT)
        store(instance, 0x11, pc=0x03CF127A, address=LCD_COMMAND_PORT)
        assert seen == [{}] and instance.lcd_bus.command == 0x11
    assert observable(fast) == observable(slow)


def test_high_only_transfer_and_next_slice_low_byte_preserve_partial_word(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        store(instance, 0x12)
        assert instance.lcd_bus._partial == {'data': 0x12}
        store(instance, 0xAB34, pc=0x03CF127A)
        assert instance.lcd_bus._partial == {}
        assert instance.lcd_bus.gram[99*32+17] == 0x1234
    assert observable(fast) == observable(slow)


def test_final_valid_word_then_high_byte_succeeds_and_next_low_byte_traps(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance, cursor=17)
        copy(instance, (0x1234,))
        store(instance, 0xAB)
        assert instance.pending is None
        assert instance.lcd_bus._partial == {'data': 0xAB}
        store(instance, 0xCD, pc=0x03CF127A)
        assert instance.pending[0] == 'trap'
        assert 'outside evidenced geometry' in instance.pending[1]
    assert observable(fast) == observable(slow)


def test_command_interrupts_partial_data_at_original_error_boundary(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        store(instance, 0x12)
        store(instance, 0, address=LCD_COMMAND_PORT)
        assert instance.pending[0] == 'trap'
        assert 'incomplete high/low' in instance.pending[1]
    assert observable(fast) == observable(slow)


@pytest.mark.parametrize('field', ['selected_panel', 'context', 'trace', 'write',
                                  '_observe_transfer', 'observe_lcd_word', 'display',
                                  'command', 'mode', 'mask', 'cursor', 'panel',
                                  'u32', 'memory_read', 'handles'])
def test_changed_callback_or_unproved_controller_state_uses_original_path(phones, field):
    instance = phones()
    setup(instance)
    warm(instance)
    reset_cursor(instance)
    before = instance.lcd_writes.fast_writes
    bus = instance.lcd_bus
    if field in ('selected_panel', 'context', 'write', '_observe_transfer', 'handles'):
        previous = getattr(bus, field)
        setattr(bus, field, lambda *args, **kwargs: previous(*args, **kwargs))
    elif field == 'trace':
        bus.trace = lambda *args, **kwargs: None
    elif field == 'observe_lcd_word':
        previous = instance.display.observe_lcd_word
        instance.display.observe_lcd_word = lambda *args, **kwargs: previous(*args, **kwargs)
    elif field == 'display':
        bus.display = None
    elif field == 'command':
        bus.command = None
    elif field == 'mode':
        bus.registers[5] = 3
    elif field == 'mask':
        del bus.registers[0x10]
    elif field == 'cursor':
        bus.cursor = -1
    elif field == 'u32':
        previous = instance.u32
        instance.u32 = lambda *args: previous(*args)
    elif field == 'memory_read':
        previous = instance.memory.read
        instance.memory.read = lambda *args: previous(*args)
    else:
        instance.w32(0x030005B0, LCD_PANEL_DESCRIPTOR-0x68)
    store(instance, 0x12)
    assert instance.lcd_writes.fast_writes == before


def test_custom_existing_gram_value_keeps_original_immediate_mask_operation(phones):
    slow, fast = phones(False), phones(True)
    calls = []
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance, mask=0xFCFF)
        observed = []
        class OldWord(int):
            def __and__(self, other):
                observed.append(other)
                return int(self) & other
        instance.lcd_bus.gram[99*32+17] = OldWord(0xFFFF)
        before = instance.lcd_writes.fast_writes
        store(instance, 0x12)
        store(instance, 0x34, pc=0x03CF127A)
        assert observed == [0xFCFF]
        assert instance.lcd_writes.fast_writes == before
        calls.append(observed)
    assert calls[0] == calls[1]
    assert observable(fast) == observable(slow)


def test_original_instruction_and_full_current_context_remain_required(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        instance.memory.write_code(0x03CF1272, bytes.fromhex('1d70'))  # STRB r5,[r3].
        instance.cpu.set_reg(5, 0xA5)
        before = instance.lcd_writes.fast_writes
        store(instance, 0x12)
        assert instance.lcd_bus._partial == {'data': 0xA5}
        assert instance.lcd_writes.fast_writes == before
    assert observable(fast) == observable(slow)


def test_halfword_at_original_pc_retains_width_and_value(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        instance.memory.write_code(0x03CF1272, bytes.fromhex('1c80'))  # STRH r4,[r3].
        before = instance.lcd_writes.fast_writes
        store(instance, 0xABCD)
        assert instance.lcd_bus.gram[99*32+17] == 0xABCD
        assert instance.lcd_bus.recent[-1]['width'] == 2
        assert instance.lcd_writes.fast_writes == before
    assert observable(fast) == observable(slow)


def test_original_strb_in_other_privileged_mode_uses_original_callback(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        before = instance.lcd_writes.fast_writes
        instance.uc.reg_write(UC_ARM_REG_CPSR, (instance.cpu.cpsr & ~0x3f) | 0x32)
        store(instance, 0x12)
        assert instance.pending is None
        assert instance.lcd_bus._partial == {'data': 0x12}
        assert instance.lcd_bus.recent[-1]['mode'] == 0x12
        assert instance.lcd_writes.fast_writes == before
    assert observable(fast) == observable(slow)


def test_strb_padding_lane_preserves_original_unsupported_write(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        before = instance.lcd_writes.fast_writes
        store(instance, 0x12, address=LCD_DATA_PORT+1)
        assert instance.pending[0] == 'trap'
        assert 'Unsupported OT715 LCD write' in instance.pending[1]
        assert instance.lcd_writes.fast_writes == before
        instance.device_transaction = None
    assert observable(fast) == observable(slow)


def test_full_original_row_keeps_history_without_loss_or_reordering(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        before = instance.lcd_bus.data_writes
        copy(instance, (0x1234,)*100)
        assert instance.lcd_bus.data_writes == before+200
        assert instance.lcd_bus.cursor == 17-32
        assert instance.lcd_bus._partial == {}
    assert observable(fast) == observable(slow)


def test_compiled_controller_observer_matches_python_replay_and_original_writer(phones):
    slow, python, compiled = phones(False), phones(True), phones(True)
    if compiled.lcd_writes._observer is None:
        pytest.skip('optional compiled LCD controller observer is unavailable')
    python.lcd_writes._observer = None
    words = tuple((0xABCD*i) & 0xFFFF for i in range(100))
    for instance in (slow, python, compiled):
        setup(instance)
        warm(instance)
        for row, mask in ((0, 0), (18, 0xAAAA), (17, 0xFCFF), (1, 0xFFFF)):
            reset_cursor(instance, cursor=99*32+row, mask=mask)
            copy(instance, words)
        reset_cursor(instance)
        store(instance, 0x12)
        store(instance, 0xAB34, pc=0x03CF127A)
    assert observable(compiled) == observable(python) == observable(slow)
    assert compiled.lcd_writes.bulk_writes > 500
    assert python.lcd_writes.bulk_writes == 0


@pytest.mark.parametrize('field', ['mask', 'gram', 'counter'])
def test_unbounded_host_values_keep_python_arithmetic(phones, field):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        if field == 'mask':
            instance.lcd_bus.registers[0x10] = (1 << 80) | 0xAAAA
        elif field == 'gram':
            instance.lcd_bus.gram.update((cursor, 1 << 80)
                for cursor in range(instance.lcd_bus.cursor, -1, -32))
        else:
            instance.lcd_bus.writes = 1 << 80
        before = instance.lcd_writes.bulk_writes
        copy(instance, (0x1234, 0xABCD))
        assert instance.lcd_writes.bulk_writes == before
    assert observable(fast) == observable(slow)


@contextmanager
def cpu_interval(instance):
    instance.irq_boundary.running = True
    instance.irq_gate_reads.begin_slice()
    instance.dsp_read_cache.begin_slice()
    instance.mailbox_reads.before_cpu()
    instance.poll_reads.before_cpu()
    instance.snapshot_latch.before_cpu()
    instance.lcd_writes.before_cpu()
    try:
        yield
    finally:
        instance.lcd_writes.finish_cpu()
        instance.snapshot_latch.finish_cpu()
        instance.mailbox_reads.finish_cpu()
        instance.poll_reads.finish_cpu()
        instance.dsp_read_cache.end_slice()
        instance.irq_gate_reads.end_slice()
        instance.irq_boundary.running = False


def test_live_panel_guard_revokes_each_store_and_old_bytes_keep_accepted_panel(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        # Also learn the standalone STRB's current flags, independent of the
        # callback loop's ASRS and SUBS flags.
        reset_cursor(instance)
        store(instance, 0x12)
        store(instance, 0x34, pc=0x03CF127A)
        reset_cursor(instance)
        instance.cpu.set_reg(3, LCD_DATA_PORT)
        instance.cpu.set_reg(4, 0x12)
        instance.cpu.branch(0x03CF1273)
        with cpu_interval(instance):
            instance.cpu.run(1)
            if instance is fast:
                assert instance.lcd_writes.journal.pending == 1
            instance.w32(0x030005B0, LCD_PANEL_DESCRIPTOR-0x68)
            instance.cpu.branch(0x03CF1273)
            instance.cpu.run(1)
        assert instance.lcd_bus._panel == LCD_PANEL_DESCRIPTOR-0x68
        assert instance.lcd_bus._partial == {}
        assert instance.pending is None
    assert observable(fast) == observable(slow)


def test_existing_foreign_architectural_transaction_keeps_original_fragment_trap(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        before = instance.lcd_bus.writes
        instance.device_transaction = (instance.devices, LCD_DATA_PORT, LCD_DATA_PORT+1)
        store(instance, 0x12)
        assert instance.pending == ('trap', 'Unicorn MMIO write fragments do not match the architectural store')
        assert instance.lcd_bus.writes == before
        instance.device_transaction = None
    assert observable(fast) == observable(slow)


def test_interleaved_main_bus_and_lcd_journals_keep_original_event_order(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        store(instance, 0x12)
        store(instance, 0x34, pc=0x03CF127A)
        reset_cursor(instance)
        instance.cpu.set_reg(0, 0xA814)
        instance.cpu.set_reg(1, 0x0600D000)
        instance.cpu.branch(0x03C28195)
        instance._run_cpu(1)
        instance.trace.events.clear()
        with cpu_interval(instance):
            # An earlier main-bus record must publish before LCD can enter
            # its separate journal. A later main-bus operation must publish
            # the accepted LCD prefix before it resumes its own device call.
            instance.cpu.branch(0x03C28195)
            instance.cpu.run(1)
            for pc, byte in ((0x03CF1272, 0x12), (0x03CF127A, 0x34)):
                instance.cpu.set_reg(3, LCD_DATA_PORT)
                instance.cpu.set_reg(4, byte)
                instance.cpu.branch(pc | 1)
                instance.cpu.run(1)
            if instance is fast:
                assert instance.lcd_writes.journal.pending == 1
            instance.cpu.branch(0x03C28195)
            instance.cpu.run(1)
        categories = [category for category, event, fields in instance.trace.events]
        assert categories == ['timer', 'lcd_bytes', 'lcd_bytes', 'timer']
        assert instance.device_transaction is None
        assert instance.time == 53
    assert observable(fast) == observable(slow)


def test_later_architectural_observer_sees_published_byte_then_can_duplicate_fragment(phones):
    slow, fast = phones(False), phones(True)
    observations = []
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        seen = []
        def observe(uc, access, address, width, value, data):
            transaction = instance.device_transaction
            seen.append((transaction[0] is instance.lcd_bus, transaction[1:],
                         instance.lcd_bus.writes, dict(instance.lcd_bus._partial)))
            instance.device_transaction = None
        hook = instance.uc.hook_add(UC_HOOK_MEM_WRITE, observe,
                                   begin=LCD_DATA_PORT, end=LCD_DATA_PORT)
        try:
            before = instance.lcd_bus.writes
            store(instance, 0x12)
        finally:
            instance.uc.hook_del(hook)
        assert seen == [(True, (LCD_DATA_PORT, LCD_DATA_PORT+1), before+1, {'data': 0x12})]
        assert instance.lcd_bus.writes == before+2
        assert instance.lcd_bus.gram[99*32+17] == 0x1212
        observations.append(seen)
    assert observations[0] == observations[1]
    assert observable(fast) == observable(slow)


def test_foreign_transaction_replacement_retains_fragment_mismatch(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        def change(uc, access, address, width, value, data):
            instance.device_transaction = (instance.devices, LCD_DATA_PORT, LCD_DATA_PORT+1)
        hook = instance.uc.hook_add(UC_HOOK_MEM_WRITE, change,
                                   begin=LCD_DATA_PORT, end=LCD_DATA_PORT)
        try:
            store(instance, 0x12)
        finally:
            instance.uc.hook_del(hook)
        assert instance.pending == ('trap', 'Unicorn MMIO write fragments do not match the architectural store')
        instance.device_transaction = None
    assert observable(fast) == observable(slow)


def test_opaque_observer_flushes_prior_bytes_and_revokes_remaining_interval(phones):
    instance = phones()
    setup(instance)
    warm(instance)
    reset_cursor(instance)
    seen = []
    def observe(uc, address, size, data):
        seen.append((instance.lcd_bus.writes, dict(instance.lcd_bus._partial)))
        instance.lcd_bus.registers[0x10] = 0xFFFF
    hook = instance.uc.hook_add(UC_HOOK_CODE, observe, begin=0x03CF1274, end=0x03CF1274)
    try:
        before = instance.lcd_bus.writes
        before_fast = instance.lcd_writes.fast_writes
        copy(instance, (0x1234,)*4)
    finally:
        instance.uc.hook_del(hook)
    assert [row[0] for row in seen] == [before+1, before+3, before+5, before+7]
    assert all(partial == {'data': 0x12} for _, partial in seen)
    assert instance.lcd_writes.fast_writes <= before_fast+1


def test_trusted_board_callback_changed_mask_rechecks_before_next_byte(phones):
    slow, fast = phones(False), phones(True)
    observations = []
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        seen = []
        def change_mask(uc, address, size, data):
            seen.append((instance.lcd_bus.writes, dict(instance.lcd_bus._partial)))
            del instance.lcd_bus.registers[0x10]
        # Existing board callbacks promise to preserve CPU/device clocks and
        # routing. LCD observation policy still needs a fresh proof after one.
        change_mask._phoneemu_callback_kind = 'board'
        hook = instance.uc.hook_add(UC_HOOK_CODE, change_mask,
                                   begin=0x03CF1274, end=0x03CF1274)
        try:
            before = instance.lcd_bus.writes
            before_fast = instance.lcd_writes.fast_writes
            instance.memory.write(0x51000, bytes.fromhex('3412')*4)
            for register, value in ((0, LCD_DATA_PORT), (1, 0x51000), (2, 4),
                                    (13, 0x500F0), (14, 0x50001)):
                instance.cpu.set_reg(register, value)
            instance.cpu.branch(0x03CF1269)
            instance._run_cpu(41)
        finally:
            instance.uc.hook_del(hook)
        assert seen == [(before+1, {'data': 0x12})]
        assert instance.pending[0] == 'trap'
        assert 'original address and mask setup' in instance.pending[1]
        assert instance.cpu.reg(15) == 0x03CF127A
        assert instance.lcd_writes.fast_writes <= before_fast+1
        instance.device_transaction = None
        observations.append(seen)
    assert observations[0] == observations[1]
    assert observable(fast) == observable(slow)


def test_unrecorded_first_pixel_milestone_keeps_original_stop_boundary(phones):
    slow, fast = phones(False), phones(True)
    for instance in (slow, fast):
        setup(instance)
        warm(instance)
        reset_cursor(instance)
        instance.milestones.pop('MILESTONE_FIRST_FRAMEBUFFER_WRITE')
        instance.stop_at = 'MILESTONE_FIRST_FRAMEBUFFER_WRITE'
        before = instance.lcd_writes.fast_writes
        store(instance, 0x12)
        store(instance, 0x34, pc=0x03CF127A)
        assert instance.pending == ('stop', 'MILESTONE_FIRST_FRAMEBUFFER_WRITE')
        assert instance.lcd_writes.fast_writes == before
        instance.device_transaction = None
    assert observable(fast) == observable(slow)


def test_save_restore_reconstructs_runtime_only_lcd_journal(phones, tmp_path):
    instance = phones()
    setup(instance)
    warm(instance)
    reset_cursor(instance)
    store(instance, 0x12)
    assert StateGraph(state.state_adapter()).omitted(instance, 'lcd_writes', instance.lcd_writes)
    filename = tmp_path/'lcd-passive.ppst'
    save_state(instance, filename)
    restored = load_state(instance, filename)
    try:
        assert restored.lcd_writes is not instance.lcd_writes
        store(restored, 0x34, pc=0x03CF127A)
        assert restored.lcd_bus.gram[99*32+17] == 0x1234
        assert restored.lcd_bus._partial == {}
        assert restored.time == 53
    finally:
        state.dispose(restored)
