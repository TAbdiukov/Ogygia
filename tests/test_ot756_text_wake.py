"""Declared host lifecycle units; native timer/editor execution is separate.

The shared fixture contains no firmware CPU execution. Return declarations
below verify restoration and refusal, never a native wake/IRQ/UI claim.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

import ot756.text_input as module
from phoneemu.errors import Trap
from test_ot756_text_input import host


@pytest.fixture
def sleeping_gui(host):
    h = host
    # Original suspended GUI chain, relative to its native saved-SP field.
    saved = h.sp - 0x50
    words = [h.tcb, 0xFFFFFFFF, h.tcb, h.sp+32, 0, 0, 0x34CF8, 0,
             0x03B6A0A9, 0x03B80F27, h.sp+32, 0x03B81297,
             h.channel+0x0C, 0x03B8126D, h.sp+32, 0x03B7FCEB,
             h.channel, 0xFF, 0x032A69DC, 0x0001B94B]
    for index, value in enumerate(words):
        h.put(saved + index*4, value)
    h.put(h.tcb+0x14, saved)
    h.put(h.tcb+0x20, h.channel+0x0C)
    h.put(h.tcb+0x29, 4, 1)
    h.put(h.channel+0x0C, 0x00010001)
    h.put(h.channel+0x10, h.tcb)
    h.put(0x032A69E4, 23, 2)
    for address in module.GUI_TIMER_RECEIPTS:
        h.put(address, 0xFFFF, 2)
    worker, base, size, sp, channel = 0x1EBC, 0x0314B0D4, 0x2BC, 0x0314B330, 0x031496A8
    for address, value in ((worker+0x18, base), (worker+0x1C, size),
                           (base, 0x03B8074D), (module.TCB_CURRENT, worker)):
        h.put(address, value)
    frame = [sp+32, 0x100, channel+0x0C, 0, 0, 0, 0, 0x03B80781]
    for index, value in enumerate(frame):
        h.put(sp+4*index, value)
    h.put(sp+32, b'\x01'+bytes(11))
    h.put(sp-8, b'WAKE-OLD')
    h.m.cpu.set_reg(4, channel)
    h.m.cpu.set_reg(7, sp+32)
    h.m.cpu.set_reg(13, sp)
    h.a.guard_hook = h.a.wake_pending = None
    h.worker, h.worker_sp, h.gui_saved = worker, sp, saved
    return h


def returned_wake(h, timer_id=0x31):
    h.m.cpu.set_reg(15, module.BOUNDARY)
    h.m.cpu.set_reg(0, timer_id)
    h.a._returned(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.a._return_token)
    h.m.pending = None
    assert h.a.after_run(h.a._return_token) == 'budget_exhausted'


@pytest.fixture
def url_nor_return(sleeping_gui):
    h = sleeping_gui
    base = module.NOR_STACK
    sp = base + 0x2F0
    h.put(h.worker + 0x18, base)
    h.put(h.worker + 0x1C, module.NOR_STACK_SIZE)
    h.put(base, module.NOR_TASK_ENTRY)
    h.put(sp, b'\0' * 4)
    h.put(sp + 4, module.URL_NOR_CALLER)
    h.put(sp - 8, b'WAKE-OLD')
    h.m.cpu.set_reg(13, sp)
    h.m.cpu.set_reg(14, module.URL_NOR_RETURN | 1)
    h.m.cpu.set_reg(15, module.URL_NOR_RETURN)
    h.m.flash = SimpleNamespace(mode='array', pending=None, phase=None)
    address, offset, size = module.URL_NOR_WRAPPER
    code = bytes(range(size))
    h.put(address, code)
    start, end = module.URL_NOR_CALLSITE
    caller_offset = start - 0x03000000
    caller = bytes(range(end - start))
    h.put(start, caller)
    image = bytearray(offset + size)
    image[offset:] = code
    image[caller_offset:caller_offset + len(caller)] = caller
    h.a.image = bytes(image)
    h.target.update(kind='native_editor', view=346, encoding_is_numeric=False)
    h.worker_sp = sp
    return h


@pytest.mark.parametrize('inline_browser', (False, True))
def test_nor_return_can_wake_idle_editor_with_original_timer(url_nor_return, inline_browser):
    h = url_nor_return
    if inline_browser:
        h.target.update(kind='native_browser', view=1, read_only=False, lock_depth=0, owned_extents=[])
        h.a.wake_browser_from_nor = True
    assert h.a.queue_text('d')['accepted'] == [ord('d')]
    origin = h.m.cpu.save()
    frame = h.m.read(h.worker_sp - 8, 16)
    h.a._boundary(h.m.uc, module.URL_NOR_RETURN, 2, None)
    assert h.m.pending == ('stop', h.a._begin_token)
    h.m.pending = None
    assert h.a.after_run(h.a._begin_token) == 'budget_exhausted'
    assert len(h.a.pending) == 1 and h.m.cpu.reg(15) == module.GUI_TIMER
    returned_wake(h)
    assert h.m.cpu.save() == origin
    assert h.m.read(h.worker_sp - 8, 16) == frame
    assert len(h.a.pending) == 1 and h.a.wake_pending == 0x31
    assert h.a.recent[-1]['nor_read_frame_preserved']
    assert h.a.counts['completed'] == 0


@pytest.mark.parametrize('change', ('other-view', 'browser-without-opt-in', 'wrapper', 'caller-code', 'caller-frame',
                                    'unreturned-call', 'busy-flash', 'gui-running', 'shallow-stack'))
def test_url_nor_return_requires_native_read_and_sleeping_url_owner(url_nor_return, change):
    h = url_nor_return
    if change == 'other-view':
        h.target['view'] = 93
    elif change == 'browser-without-opt-in':
        h.target.update(kind='native_browser', view=1)
    elif change == 'wrapper':
        h.put(module.URL_NOR_RETURN, b'\xff')
    elif change == 'caller-code':
        h.put(module.URL_NOR_CALLSITE[0], b'\xff')
    elif change == 'caller-frame':
        h.put(h.worker_sp + 4, module.URL_NOR_CALLER + 2)
    elif change == 'unreturned-call':
        h.m.cpu.set_reg(14, module.URL_NOR_RETURN - 2 | 1)
    elif change == 'busy-flash':
        h.m.flash.pending = object()
    elif change == 'gui-running':
        h.put(h.tcb + 0x29, 0, 1)
    elif change == 'shallow-stack':
        h.m.cpu.set_reg(13, module.NOR_STACK + 0x100)
    assert h.a.queue_text('d')['accepted']
    original = h.m.cpu.save()
    assert not h.a.begin()
    assert h.m.cpu.save() == original and not h.writes
    assert h.a.active is None and len(h.a.pending) == 1


def test_small_worker_borrows_only_original_timer_without_consuming_character(sleeping_gui):
    h = sleeping_gui
    h.a.queue_text('2')
    gui_chain = h.m.read(h.gui_saved, 0x7C)
    clocks = deepcopy(vars(h.m.board.timers))
    assert h.a.begin()
    assert h.a.active['kind'] == 'gui_wake' and len(h.a.pending) == 1
    assert h.m.cpu.reg(15) == module.GUI_TIMER
    assert tuple(h.m.cpu.reg(i) for i in range(4)) == (1, 3, 0, 1)
    assert h.m.read(h.worker_sp-8, 4) == (3).to_bytes(4, 'little')
    assert h.m.read(h.gui_saved, 0x7C) == gui_chain
    assert vars(h.m.board.timers) == clocks
    assert all(address == h.worker_sp-8 for address, _ in h.writes)


def test_real_return_declaration_restores_worker_before_later_gui_input(sleeping_gui):
    h = sleeping_gui
    h.a.queue_text('2')
    origin = h.m.cpu.save()
    frame_and_output = h.m.read(h.worker_sp, 44)
    assert h.a.begin()
    h.m.quanta += 1
    h.m.irq_entries += 1
    h.m.board.timers.elapsed_ticks += 32
    returned_wake(h)
    assert vars(h.m.cpu) == origin
    assert h.m.read(h.worker_sp, 44) == frame_and_output
    assert h.m.read(h.worker_sp-8, 8) == b'WAKE-OLD'
    assert h.a.active is None and h.m not in module._borrowed
    assert len(h.a.pending) == 1 and h.a.wake_pending == 0x31
    row = h.a.recent[-1]
    assert row['kind'] == 'gui_wake' and row['native_timer_id'] == 0x31
    assert row['full_cpu_restored'] and row['receive_frame_preserved'] and row['receive_output_preserved']
    assert row['native_irq_entries'] == 1 and h.a.counts['completed'] == 0
    assert h.a.begin() is False  # Never arm a duplicate timer while awaiting GUI.
    # Declare a later original GUI completed receive, not a host task switch.
    h.put(module.TCB_CURRENT, h.tcb)
    h.m.cpu.set_reg(4, h.channel)
    h.m.cpu.set_reg(7, h.sp+32)
    h.m.cpu.set_reg(13, h.sp)
    assert h.a.begin() and h.a.active['kind'] == 'editor'
    assert h.m.cpu.reg(15) == module.COMMIT and not h.a.pending


@pytest.mark.parametrize('change', ('status', 'wait-object', 'wait-backlink', 'switch-lr',
    'wait-lr', 'receive-lr', 'receive-output', 'gui-channel', 'receipt', 'headroom'))
def test_unproven_gui_wait_or_wake_stack_never_mutates_state(sleeping_gui, change):
    h = sleeping_gui
    h.a.queue_text('2')
    if change == 'status': h.put(h.tcb+0x29, 0, 1)
    elif change == 'wait-object': h.put(h.tcb+0x20, h.channel+0x10)
    elif change == 'wait-backlink': h.put(h.channel+0x10, h.tcb+0x40)
    elif change == 'switch-lr': h.put(h.gui_saved+0x24, 0x03B80F29)
    elif change == 'wait-lr': h.put(h.gui_saved+0x4C, 0x0001B94D)
    elif change == 'receive-lr': h.put(h.gui_saved+0x6C, 0x03E3D6A5)
    elif change == 'receive-output': h.put(h.gui_saved+0x50, h.sp+36)
    elif change == 'gui-channel': h.put(0x032A69E4, 22, 2)
    elif change == 'receipt': h.put(module.GUI_TIMER_RECEIPTS[0], 0x31, 2)
    elif change == 'headroom': h.put(h.worker+0x18, h.worker_sp-0x100)
    before = (deepcopy(vars(h.m.cpu)), dict(h.memory), h.m.pending)
    assert h.a.begin() is False
    assert before == (vars(h.m.cpu), h.memory, h.m.pending)
    assert not h.writes and len(h.a.pending) == 1


@pytest.mark.parametrize('change', ('gui-scheduled', 'stack-underflow'))
def test_active_wake_guard_stops_before_unsafe_next_instruction(sleeping_gui, change):
    h = sleeping_gui
    h.a.queue_text('2')
    assert h.a.begin()
    if change == 'gui-scheduled': h.put(module.TCB_CURRENT, h.tcb)
    else: h.m.cpu.set_reg(13, h.worker_sp-h.a.WAKE_STACK_RESERVE-4)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    with pytest.raises(Trap, match='reboot required'):
        h.a._wake_guard(h.m.uc, 0x12340, 2, None)
    assert before == (h.memory, vars(h.m.cpu)) and h.m.halted
    with pytest.raises(ValueError, match='interrupted'):
        module.before_save(h.m)


def test_cancel_after_restored_timer_drops_only_host_queue(sleeping_gui):
    h = sleeping_gui
    h.a.queue_text('2')
    assert h.a.begin()
    returned_wake(h)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)), deepcopy(vars(h.m.board.timers)))
    module.before_save(h.m)
    assert not h.a.pending and h.a.wake_pending is None
    assert before == (h.memory, vars(h.m.cpu), vars(h.m.board.timers))


@pytest.mark.parametrize('change', ('invalid-timer', 'gui-chain', 'receipt'))
def test_invalid_wake_return_is_terminal_without_guessing_restore(sleeping_gui, change):
    h = sleeping_gui
    h.a.queue_text('2')
    assert h.a.begin()
    if change == 'gui-chain': h.put(h.gui_saved+0x24, 0x03B80F29)
    elif change == 'receipt': h.put(module.GUI_TIMER_RECEIPTS[1], 0x31, 2)
    h.m.cpu.set_reg(15, module.BOUNDARY)
    h.m.cpu.set_reg(0, 0xFFFF if change == 'invalid-timer' else 0x31)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    with pytest.raises(Trap, match='reboot required'):
        h.a.on_return()
    assert before == (h.memory, vars(h.m.cpu))
    assert h.a.active is not None and h.m.halted and not h.hooks
    with pytest.raises(ValueError, match='interrupted'):
        module.before_save(h.m)


def test_disable_during_native_wake_finishes_only_owned_call(sleeping_gui):
    h = sleeping_gui
    h.a.queue_text('2')
    origin = h.m.cpu.save()
    assert h.a.begin()
    h.a.set_enabled(False)
    assert not h.a.pending and h.a.active is not None
    returned_wake(h)
    assert vars(h.m.cpu) == origin and not h.a.busy
    assert h.a.wake_pending is None and not h.a.pending
    assert h.a.counts['wake_completed'] == 1 and h.a.counts['completed'] == 0
    # A later deliberate new input is eligible to create its own timer.
    h.a.set_enabled(True)
    h.a.queue_text('3')
    assert h.a._safe_boundary()['kind'] == 'gui_wake'


def test_gui_render_requires_larger_proved_task_headroom(host):
    h = host
    h.a.queue_text('2')
    base = h.sp-0x800
    h.put(h.tcb+0x18, base)
    h.put(base, module.GUI_ENTRY)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    assert h.a.begin() is False
    assert before == (h.memory, vars(h.m.cpu)) and not h.writes


def native_timer_packet(h, timer_id=0x31, address=0x03002000):
    """Declared original receive packet, not a host-produced guest message."""
    packet = bytearray(24)
    packet[12:16] = (0x6000).to_bytes(4, 'little')
    packet[16:18] = timer_id.to_bytes(2, 'little')
    packet[20:22] = b'\x01\x03'
    h.put(address, bytes(packet))
    h.put(h.sp+36, address)
    return address


@pytest.mark.parametrize('cancel_history', (False, True))
def test_actual_receipt_alias_is_protected_without_host_wake_history(host, cancel_history):
    h = host
    native_timer_packet(h)
    if cancel_history:
        h.a.wake_pending = 0x31
        h.a.set_enabled(False)
        h.a.set_enabled(True)
    else:
        h.a.wake_pending = None  # Equivalent fresh host adapter after save/load.
    h.a.queue_text('2')
    assert h.a.begin() and h.a.active['wake_timer_id'] == 0x31
    for _ in range(3):
        h.m.cpu.set_reg(15, module.BOUNDARY)
        h.m.cpu.set_reg(0, 0)
        h.a.on_return()
    assert h.a.active['phase'] == 3
    h.put(module.GUI_TIMER_RECEIPTS[0], 0x31, 2)
    h.m.cpu.set_reg(15, module.BOUNDARY)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    with pytest.raises(Trap, match='collided'):
        h.a.on_return()
    assert before == (h.memory, vars(h.m.cpu))
    assert h.a.active is not None and h.m.halted
    with pytest.raises(ValueError, match='interrupted'):
        module.before_save(h.m)


def test_matched_legitimate_animation_receipt_keeps_original_handler(host):
    h = host
    native_timer_packet(h)
    h.put(module.GUI_TIMER_RECEIPTS[0], 0x31, 2)
    h.a.wake_pending = 0x31
    h.a.queue_text('2')
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    h.a._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending is None and h.a.begin() is False
    assert before == (h.memory, vars(h.m.cpu)) and not h.writes
    assert h.a.wake_pending is None and len(h.a.pending) == 1


def test_actual_receipt_packet_cannot_change_while_native_apis_borrow_it(host):
    h = host
    packet = native_timer_packet(h)
    h.a.queue_text('2')
    assert h.a.begin()
    h.put(packet+21, 2, 1)
    h.m.cpu.set_reg(15, module.BOUNDARY)
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    with pytest.raises(Trap, match='receipt packet changed'):
        h.a.on_return()
    assert before == (h.memory, vars(h.m.cpu)) and h.m.halted
    with pytest.raises(ValueError, match='interrupted'):
        module.before_save(h.m)


def test_native_timer_packet_cannot_overlap_borrowed_stack_workspace(host):
    h = host
    native_timer_packet(h, address=h.sp-0x100)
    h.a.queue_text('2')
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    assert h.a.begin() is False and len(h.a.pending) == 1
    assert before == (h.memory, vars(h.m.cpu)) and not h.writes


def test_other_native_messages_only_read_common_header(host, monkeypatch):
    h = host
    packet = 0x03002000
    h.put(packet, bytes(16))
    h.put(h.sp+36, packet)
    read = h.m.read
    def header_only(address, size):
        assert address != packet or size <= 16, 'Read beyond unrelated native message header'
        return read(address, size)
    monkeypatch.setattr(h.m, 'read', header_only)
    h.a.queue_text('2')
    assert h.a.begin() and h.a.active['kind'] == 'editor'
    assert h.a.active['owner']['timer_packet'] is None


@pytest.mark.parametrize('cpsr', (0x60000013, 0x60000033))
def test_gated_arm_or_thumb_svc_stack_is_still_checked(sleeping_gui, cpsr):
    h = sleeping_gui
    h.a.queue_text('2')
    assert h.a.begin()
    h.put(0x2D34, 1, 1)
    h.m.cpu.cpsr = cpsr
    h.m.cpu.set_reg(13, h.worker_sp-h.a.WAKE_STACK_RESERVE-4)
    with pytest.raises(Trap, match='owned stack workspace'):
        h.a._wake_guard(h.m.uc, 0x03B7D950, 2 if cpsr & 0x20 else 4, None)


@pytest.mark.parametrize('pc,cpsr', ((0x03B80F14, 0x60000033), (0x03B69FC4, 0x60000013)))
def test_native_incoming_tcb_before_sp_switch_is_not_false_underflow(sleeping_gui, pc, cpsr):
    h = sleeping_gui
    h.a.queue_text('2')
    assert h.a.begin()
    h.put(0x2D34, 1, 1)
    h.m.cpu.cpsr = cpsr
    h.m.cpu.set_reg(13, 0x0314C840)  # Outgoing other task's real-style extent.
    before = (dict(h.memory), deepcopy(vars(h.m.cpu)))
    h.a._wake_guard(h.m.uc, pc, 2 if cpsr & 0x20 else 4, None)
    assert before == (h.memory, vars(h.m.cpu)) and h.m.halted is None
