"""Physical host patterns through external, unmodified OT715 Thumb routines."""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.display import OT715Display, OT715Window
from ot715.input import (DRIVE, SENSE, EVENT_STATUS, EVENT_EMPTY, KEY_CONTACTS, KEY_LOGICAL_CODES,
                         JOYSTICK_SCANS, Keypad)
from ot715.interrupts import InterruptController
from ot715.timers import Timers
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


@pytest.mark.parametrize('key', sorted(JOYSTICK_SCANS))
def test_joystick_contacts_are_atomic_and_preserve_shared_held_keys(key):
    observed = []
    keypad = Keypad(irq=lambda source, asserted:
                    observed.append((source, asserted, set(keypad.pressed))))
    assert keypad.press(key)
    assert [row[2] for row in observed] == [set(KEY_CONTACTS[key])]
    assert not keypad.press(key)
    row, mask, _ = JOYSTICK_SCANS[key]
    keypad.write(DRIVE, 2, 0x17)
    assert keypad.read(SENSE, 2) == 0x7F & ~(1 << row)
    keypad.write(DRIVE, 2, 0x1D)
    assert keypad.read(SENSE, 2) == 0x7F & ~mask
    # The center contact is shared by every joystick direction. Releasing
    # either owner cannot release a contact still held by the other owner.
    assert not keypad.press('select')
    assert keypad.release(key)
    assert keypad.pressed == {(1, 4)}
    assert keypad.release('select') and not keypad.pressed
    assert keypad.transitions == 3


def test_manual_contact_owner_and_release_all_do_not_leave_stuck_contacts():
    keypad = Keypad()
    keypad.press('left')
    assert not keypad.set_matrix(1, 4, True)
    keypad.release('left')
    assert keypad.pressed == {(1, 4)}
    keypad.press('up')
    keypad.press('8')
    assert keypad.release_all()
    assert not keypad.held_keys and not keypad.pressed
    assert not keypad.release_all()
    assert not keypad.release('8')
    with pytest.raises(ValueError, match='boolean'):
        keypad.set_key('up', 1)
    for name in ('soft_left', 'soft_right', 'power', 'end', 'send', 'clear'):
        with pytest.raises(ValueError, match='not established'):
            keypad.press(name)


def test_host_arrows_and_duplicate_select_keys_release_on_focus_loss(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    keypad = Keypad()
    window = OT715Window(OT715Display(tmp_path, dump_frames=False), keypad, scale=1)
    try:
        pg = window.pg
        for host, name in ((pg.K_UP, 'up'), (pg.K_DOWN, 'down'),
                           (pg.K_LEFT, 'left'), (pg.K_RIGHT, 'right')):
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=host, unicode=''))
            window.pump()
            assert keypad.pressed == KEY_CONTACTS[name]
            pg.event.post(pg.event.Event(pg.KEYUP, key=host))
            window.pump()
            assert not keypad.pressed
        for host in (pg.K_RETURN, pg.K_KP_ENTER):
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=host, unicode='\r'))
        window.pump()
        pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_RETURN))
        window.pump()
        assert keypad.held_keys == {'select'}
        pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST))
        window.pump()
        assert not window.keymap.pressed and not keypad.held_keys and not keypad.pressed
    finally:
        window.close()


@pytest.fixture
def native_keypad():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT715 raw image')
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.load_image(Path(filename), format='raw', base=0x03A00000)
    core.map_image(permissions='rx')
    core.memory.map(MemoryRegion(0x03000000, 0x100000, 'fixture globals', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/data/return', 'rwx', 0))
    keypad = Keypad(context=core.context)
    timers = Timers()
    core.map_device(0x06000000, 0x1000, keypad, 'keypad scan ports')
    core.map_device(Timers.TIMEBASE, 0x1000, timers, 'original scan delay counter')
    breaks = {0x00100000, 0x03C0A628, 0x03C0A908}

    def observe(uc, address, size, data):
        core.pending = ('stop', address)
        uc.emu_stop()

    for address in breaks:
        core.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)

    def call(entry, *args):
        core.cpu.set_reg(13, 0x00100FF0)
        core.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(args):
            core.cpu.set_reg(register, value)
        core.cpu.branch(entry | 1)
        for _ in range(200):
            result = core.run(1, quantum=100)
            if result != 'budget_exhausted':
                return result
            # Reads do not progress time. The original delay requires two
            # matching reads, then a later counter value to end its wait.
            timers.advance(4)
        pytest.fail(f'Native keypad fixture exceeded budget at {core.cpu.reg(15):#x}')

    core.call = call
    yield core, keypad, timers
    assert core.read(0x03A00000, len(core.firmware.data)) == core.firmware.data


@pytest.mark.parametrize('key', sorted(KEY_CONTACTS))
def test_external_original_scanner_and_table_produce_keycode(native_keypad, key):
    core, keypad, timers = native_keypad
    keypad.press(key)
    # Stop at the actual queue-event constructor before its RTOS allocation;
    # observing its ABI neither injects an event nor changes original code.
    assert core.call(0x03C0A656) == 0x03C0A628
    sense, drive = core.cpu.reg(0), core.cpu.reg(1)
    expected = ((JOYSTICK_SCANS[key][0], 3) if key in JOYSTICK_SCANS else
                tuple(reversed(next(iter(KEY_CONTACTS[key])))))
    assert (sense, drive) == expected
    assert timers.ticks > 0 and keypad.reads > 0 and keypad.writes > 0
    # Execute the original event-to-logical-key table lookup, supplying only
    # its ordinary caller data. No logical key value is written by the host.
    core.write(0x00100110, bytes((sense, drive)))
    core.cpu.set_reg(4, 0x00100100)
    core.cpu.set_reg(2, 0x03C46F7E)
    core.cpu.set_reg(3, 20)
    assert core.call(0x03C0A8FA) == 0x03C0A908
    assert core.cpu.reg(4) == KEY_LOGICAL_CODES[key]
    keypad.release(key)
    assert core.call(0x03C0A656) == 0x00100000
    assert keypad.drive == 0 and keypad.sense == 0x7F


def test_external_incomplete_joystick_contact_is_deferred_not_a_key(native_keypad):
    core, keypad, timers = native_keypad
    keypad.set_matrix(3, 0, True)
    assert core.call(0x03C0A656) == 0x00100000
    assert core.read(0x03080022, 1) == b'\x01'
    assert keypad.drive == 0


@pytest.mark.parametrize('drive,logical,ui_code,game_action', [
    (0, 15, 12, 0), (2, 16, 14, 1), (3, 24, 15, 0),
])
def test_external_special_row_contacts_keep_distinct_native_translations(
        native_keypad, drive, logical, ui_code, game_action):
    core, keypad, _ = native_keypad
    keypad.set_matrix(drive, 4, True)
    assert core.call(0x03C0A656) == 0x03C0A628
    assert (core.cpu.reg(0), core.cpu.reg(1)) == (4, drive)
    core.write(0x00100110, bytes((4, drive)))
    core.cpu.set_reg(4, 0x00100100)
    core.cpu.set_reg(2, 0x03C46F7E)
    core.cpu.set_reg(3, 20)
    assert core.call(0x03C0A8FA) == 0x03C0A908
    assert core.cpu.reg(4) == logical
    assert core.call(0x03DF0D70, logical) == 0x00100000
    assert core.cpu.reg(0) == ui_code
    assert core.call(0x03EE8A9E, logical) == 0x00100000
    assert core.cpu.reg(0) == game_action
    keypad.set_matrix(drive, 4, False)
    assert core.call(0x03C0A656) == 0x00100000
    assert keypad.drive == 0 and keypad.sense == 0x7F


def test_external_startup_contact_is_not_an_ordinary_scanned_key(native_keypad):
    core, keypad, _ = native_keypad
    # This fifth drive line is queried separately during startup. Giving it
    # the same host policy as a normal key would invent runtime power input.
    assert core.read(0x03C46F7E + 4, 1) == bytes((25,))
    keypad.set_matrix(4, 0, True)
    assert core.call(0x03C0A656) == 0x00100000
    assert core.call(0x03DF0D70, 25) == 0x00100000
    assert core.cpu.reg(0) == 12


@pytest.mark.parametrize('key,action,xy', [
    ('up', 2, (20, 18)), ('down', 3, (20, 22)),
    ('left', 4, (18, 20)), ('right', 5, (22, 20)),
])
def test_external_native_portrait_translation_and_game_coordinates(native_keypad, key, action, xy):
    core, keypad, timers = native_keypad
    # Fixture state selects the original portrait translation, not an HLE
    # mapping. A genuine game consumer then establishes direction semantics.
    core.w32(0x030E4DD8, 0x40)
    assert core.call(0x03EE8A9E, KEY_LOGICAL_CODES[key]) == 0x00100000
    assert core.cpu.reg(0) == action
    core.w32(0x030DA230, 0x00100200)
    core.write(0x00100200, b'\x02')
    core.write(0x030DA040, bytes((20, 0, 20, 0)))
    assert core.call(0x03EE519A, action) == 0x00100000
    assert (int.from_bytes(core.read(0x030DA040, 2), 'little'),
            int.from_bytes(core.read(0x030DA042, 2), 'little')) == xy


def test_external_native_select_translation_and_list_confirmation(native_keypad):
    core, keypad, timers = native_keypad
    assert core.call(0x03EE8A9E, KEY_LOGICAL_CODES['select']) == 0x00100000
    assert core.cpu.reg(0) == 7
    # Original 03EE8FE0 consumes action 7 as confirmation. Its caller-owned
    # list has current selection 1; the original return must be 1 + 23.
    core.w32(0x030E4DF0, 0x00100200)
    core.w32(0x030DA234, 0x00100210)
    core.write(0x00100200, bytes((4, 3, 1, 0, 1, 0)))
    assert core.call(0x03EE8FE0, 7) == 0x00100000
    assert core.cpu.reg(0) == 24


@pytest.mark.parametrize('cause,callbacks', [
    ('press', [0x03C0A657]), ('release', [0x03C0A601]),
    ('both', [0x03C0A657, 0x03C0A601]), ('empty', []),
])
@pytest.mark.parametrize('thumb', [False, True], ids=['ARM', 'Thumb'])
@pytest.mark.parametrize('key', ['1', 'back', 'phone'])
def test_external_irq2_handler_consumes_cause_queues_original_callbacks_and_returns(cause, callbacks, thumb, key):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT715 raw image')
    raw = Path(filename).read_bytes()
    core = CoreMachine(reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.load_image(Path(filename), format='raw', base=0x03A00000)
    core.map_image(permissions='rx')
    core.memory.map(MemoryRegion(0, 0x60000, 'fixture original vectors and copied queue helpers', 'rwx', 0))
    core.write(0, raw[0x200000:0x201000])
    for start, end in ((0x6000, 0x7000), (0x2EC00, 0x2EF00)):
        core.write(start, raw[start + 0x507188:end + 0x507188])
    core.memory.map(MemoryRegion(0x03000000, 0x100000, 'fixture native globals and callback queue', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return observer', 'rx', 0))
    irq = InterruptController()
    events = []
    keypad = Keypad(irq=irq.set_line, context=core.context,
                    trace=lambda category, event, **fields: events.append((category, event, fields)))
    timers = Timers()
    core.map_device(0x06000000, 0x1000, keypad, 'keypad matrix')
    core.map_device(0x06004000, 0x1000, keypad, 'keypad event latch')
    core.map_device(0x06002000, 0x1000, irq, 'original IRQ controller')
    core.map_device(Timers.TIMEBASE, 0x1000, timers, 'original ISR delay timebase')
    state, queue, resume = 0x41920, 0x03082000, 0x00100000
    # A730 installs the original A6E5 handler in source2's slot. This isolated
    # fixture supplies the dispatcher/queue state; it does not run RTOS boot.
    core.w32(state, irq.SOURCE_MASK ^ 4)
    core.w32(state + 4, 0)
    core.w32(state + 0x0C + 4 * 2, 0x03C0A6E5)
    core.w32(state + 0x84 + 4 * 2, 4)
    core.w32(0x25D8, 1)  # Exclude unrelated scheduler work on IRQ return.
    core.w32(0x03081468, queue)  # Original copied 66B4 deferred queue pointer.
    irq.write(irq.BASE + 4 * 2, 2, 8)
    irq.write(irq.BASE + 0x90, 2, 4)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD2)
    core.cpu.set_reg(13, state)
    core.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    core.cpu.set_reg(13, 0x40000)
    core.cpu.set_reg(14, resume | 1)
    if cause != 'empty':
        keypad.press(key)
        if cause == 'release':
            assert keypad.read(EVENT_STATUS, 2) == 2
        if cause in ('release', 'both'):
            keypad.release(key)
    expected_status = {'press': 2, 'release': 1, 'both': 3, 'empty': EVENT_EMPTY}[cause]
    events.clear()
    entered = []

    def stop(uc, address, size, data):
        core.pending = ('stop', 'returned')
        uc.emu_stop()

    def handler_entry(uc, address, size, data):
        entered.append((core.cpu.reg(0), core.cpu.cpsr))

    core.uc.hook_add(UC_HOOK_CODE, stop, begin=resume, end=resume)
    core.uc.hook_add(UC_HOOK_CODE, handler_entry, begin=0x03C0A6E4, end=0x03C0A6E4)
    if cause != 'empty':
        assert irq.irq_asserted
        core.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000013 | (0x20 if thumb else 0))
        core.cpu.branch(resume | int(thumb))
        before = core.cpu.snapshot()
        assert core.cpu.take_exception('irq')
    else:
        assert not irq.irq_asserted
        core.cpu.branch(0x03C0A6E5)  # Spurious native handler sees bit15 and returns.
    for _ in range(200):
        result = core.run(1, quantum=100)
        if result == 'returned':
            break
        assert result == 'budget_exhausted'
        timers.advance(4)
    else:
        pytest.fail(f'Original keypad ISR failed to return at {core.cpu.reg(15):#x}')
    assert len(entered) == 1
    if cause != 'empty':
        assert entered[0][0] == 2 and entered[0][1] & 0x3F == 0x33
        assert core.cpu.snapshot() == before
    assert core.read(0x03080028, 2) == struct.pack('<H', expected_status)
    status = [fields for category, event, fields in events if event == 'event_status']
    assert len(status) == 1 and status[0]['pc'] == 0x03C0A6E8
    assert status[0]['value'] == expected_status and keypad.pending_events == 0
    # The unmodified handler's deferred calls execute copied 66B4. Its own
    # software source19 remains pending/masked; consuming IRQ2 does not clear it.
    assert core.read(queue, 1) == bytes((len(callbacks),))
    assert [core.u32(queue + 8 + 12 * i) for i in range(len(callbacks))] == callbacks
    assert irq.pending == ((1 << 19) if callbacks else 0) and not irq.irq_asserted
    assert keypad.read(EVENT_STATUS, 2) == EVENT_EMPTY
    assert irq.pending == ((1 << 19) if callbacks else 0)
    assert core.read(0x03A00000, len(raw)) == raw
