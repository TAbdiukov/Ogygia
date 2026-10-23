"""Native default-vector fill and startup release under declared prerequisites.

The original kernel fill tail executes all28slot stores. Earlier kernel calls
and the startup function's earlier checks are excluded. The original startup
STRH/POP and keypad installer tail execute; this is not a full-reset assertion.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine, COPY_RANGES
from ot756.profile import OT756Profile
from ot756.keypad import SOURCE, OWNER, SLOT, HANDLER, STATUS, DEFAULT_HANDLER
from ot756.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_keypad_irq2 import protected, install_wiring_original_tail, native_status


STACK, RETURN = 0x50000, 0x50000


def timer_state(m):
    return deepcopy({k:v for k,v in vars(m.board.timers).items() if k not in ('trace', '_machine')})


@pytest.fixture
def preinstall(firmware, tmp_path):
    # Constructor owns the held startup contact and its existing release phase.
    m = OT756Machine(firmware, OT756Profile(hold_startup_contact=True,
        virtual_full_battery=False), output=tmp_path, fresh=True, read_only=True)
    m.remap()
    for destination, source, size in COPY_RANGES:
        m.memory.write_code(destination, m.firmware.data[source:source+size])
    q = m.board.interrupts
    q.initialization_control = 0
    q.configuration[SOURCE] = 0x0D
    q.mask |= 1 << SOURCE
    # Declare the kernel initializer's already-pushed {r7,lr} frame. Its fill
    # loop, literals, distinct following slot and native POP all execute.
    m.w32(STACK, 0x12345678)
    m.w32(STACK+4, RETURN | 1)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    m.cpu.set_reg(13, STACK)
    m.cpu.branch(0x03BB929D)
    clock = timer_state(m)
    def boundary(uc, pc, width, data):
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, boundary, begin=RETURN, end=RETURN)
    try:
        m.cpu.run(300)
        assert m.cpu.reg(15) == RETURN and m.pending is None
    finally:
        m.uc.hook_del(hook)
    assert m.read(0x3C308, 28*4) == DEFAULT_HANDLER.to_bytes(4, 'little')*28
    assert m.u32(0x3C378) == 0x03C0052F
    assert timer_state(m) == clock
    assert m.board.keypad.contacts == [22] and m.startup_contact_phase == 'held'
    yield m
    dispose(m)


def release_original_startup_tail(m):
    """Declare computed accepted value and prior PUSH; execute STRH then POP."""
    saved = (0x11111111, 0x22222222, 0x33333333, 0x44444444, 0x55555555, RETURN | 1)
    m.write(STACK, b''.join(value.to_bytes(4, 'little') for value in saved))
    m.cpu.set_reg(0, 1)
    m.cpu.set_reg(5, 0x031680BC)
    m.cpu.set_reg(13, STACK)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    m.cpu.branch(0x03B48F5B)
    before = m.board.interrupts.snapshot(), timer_state(m)
    m.cpu.run(2)
    assert m.cpu.reg(15) == RETURN and m.cpu.reg(13) == STACK+24
    assert tuple(m.cpu.reg(r) for r in (2, 3, 4, 5, 6)) == saved[:5]
    assert int.from_bytes(m.read(0x031680BE, 2), 'little') == 1  # Written by the original STRH, not this helper.
    assert (m.board.interrupts.snapshot(), timer_state(m)) == before
    assert m.startup_contact_phase == 'released-native-admission'
    assert m.board.keypad.contacts == []


def test_original_startup_release_accepts_only_unowned_default_without_latching(preinstall):
    m = preinstall
    release_original_startup_tail(m)
    k = m.board.keypad
    assert k.irq_armed is False and k.irq_latch == 0
    assert SOURCE not in m.board.interrupts.owners
    assert m.milestones.get('STARTUP_ADMISSION') is True
    assert k.read(STATUS, 2) == 0x8000


def test_original_installer_then_new_contact_is_the_first_irq_permission(preinstall):
    m = preinstall
    release_original_startup_tail(m)
    install_wiring_original_tail(m)
    k, q = m.board.keypad, m.board.interrupts
    before = protected(m)
    k.validate_state()
    assert protected(m) == before and k.irq_armed is False
    assert k.read(STATUS, 2) == 0x8000 and SOURCE not in q.owners
    k.set_contact(0, 0, True)
    assert k.irq_armed is True and k.irq_latch == 2 and q.owners[SOURCE] == OWNER
    assert native_status(m) == 2
    k.set_contact(0, 0, False)
    assert k.irq_latch == 1 and k.read(STATUS, 2) == 1


@pytest.mark.parametrize('release', (False, True))
def test_current_default_wiring_archives_preserve_contacts_without_retroactive_edge(
        preinstall, tmp_path, release):
    m = preinstall
    if release:
        release_original_startup_tail(m)
    before = protected(m)
    path = tmp_path/('released.ppst' if release else 'held.ppst')
    save_state(m, path)
    r = load_state(m, path)
    try:
        assert protected(r) == before == protected(m)
        assert r.board.keypad.irq_armed is False and r.board.keypad.irq_latch == 0
        assert SOURCE not in r.board.interrupts.owners
        assert r.board.keypad.read(STATUS, 2) == 0x8000
        if not release:
            release_original_startup_tail(r)
        install_wiring_original_tail(r)
        r.board.keypad.set_contact(0, 0, True)
        assert r.board.keypad.irq_latch == 2
        assert protected(m) == before
    finally:
        dispose(r)


@pytest.mark.parametrize('changed', ('foreign-slot', 'unmasked', 'owner', 'cause',
    'armed', 'latch', 'configuration', 'control', 'fiq', 'remap',
    'initializer-code', 'default-code', 'prefix-code', 'lease'))
def test_unsafe_default_claim_fails_before_releasing_contact(preinstall, changed):
    m = preinstall
    k, q = m.board.keypad, m.board.interrupts
    if changed == 'foreign-slot': m.w32(SLOT, DEFAULT_HANDLER+2)
    elif changed == 'unmasked': q.mask &= ~(1 << SOURCE)
    elif changed == 'owner': q.owners[SOURCE] = 'foreign'
    elif changed == 'cause': q.causes |= 1 << SOURCE
    elif changed == 'armed': k.irq_armed = True
    elif changed == 'latch': k.irq_latch = 1
    elif changed == 'configuration': q.configuration[SOURCE] = None
    elif changed == 'control': q.initialization_control = 6
    elif changed == 'fiq': q.fiq_selection = 1
    elif changed == 'remap': m.remapped = False
    elif changed == 'initializer-code': m.memory.write_code(0x03BB929C, b'\0\0')
    elif changed == 'default-code': m.memory.write_code(DEFAULT_HANDLER & ~1, b'\0\0')
    elif changed == 'prefix-code': m.memory.write_code(0x100, b'\0\0\0\0')
    else: m.device_transaction = (m.board, STATUS, STATUS+2)
    before = protected(m)
    with pytest.raises(Trap):
        k.set_contact(4, 2, False)
    assert protected(m) == before and k.contacts == [22]


def test_owned_handler_replaced_by_default_keeps_real_pending_cause(preinstall):
    m = preinstall
    release_original_startup_tail(m)
    install_wiring_original_tail(m)
    k, q = m.board.keypad, m.board.interrupts
    k.set_contact(0, 0, True)
    q.mask |= 1 << SOURCE
    m.w32(SLOT, DEFAULT_HANDLER)
    before = protected(m)
    with pytest.raises(Trap):
        k.read(STATUS, 2)
    assert protected(m) == before and k.irq_latch == 2 and q.causes & (1 << SOURCE)
