"""Original SPI poll around a declared task interleaving, not scheduler proof.

The first original16410 queues a real write. A second original zero-count call
retires that shared controller. Restoring the declared first task's saved CPU
then executes its stale STATUS read and original arbitration/return. No FIFO,
descriptor, clock request, callback result or returned count is planted.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot756.serial_fifo import BASE, DESCRIPTOR
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_serial_adc import adc_machine, enter, STACK, OUTPUT, RETURN  # noqa:F401
from test_ot756_external_link import until, advance_epoch, architecture


OLD_TCB, OTHER_TCB, OTHER_SP = 0x1EFC, 0x1F7C, 0x55000


def task(m, tcb, sp):
    # Explicit native task-allocation prerequisites for the two declared
    # contexts. The original RTOS allocator/dispatch is outside this fixture.
    m.w32(tcb+0x18, sp-0x800)
    m.w32(tcb+0x1C, 0x1000)
    m.w32(sp+0x800-12, 0x03B80EF3)
    m.w32(0x2D30, tcb)
    m.write(0x2D34, b'\0\0')


def retired(m, site=0x164DA):
    task(m, OLD_TCB, STACK)
    m.write(OUTPUT, b'\x82\x50\xC4')
    enter(m, 0x16410, ((0, 1), (1, OUTPUT), (2, 3)))
    until(m, site, budget=1000, quantum=20)
    assert m.cpu.reg(13) == STACK-0x30 and m.cpu.reg(1) == 3
    advance_epoch(m)
    assert m.board.serial.adc.phase == 'complete'
    saved = m.cpu.save()
    # A real second zero-count call takes the original16438→164F0 cleanup
    # branch. Actual callback, descriptor clears, controller reset and clock
    # release all execute; only its incoming task/arguments are declared.
    task(m, OTHER_TCB, OTHER_SP)
    enter(m, 0x16410, ((0, 1), (1, OUTPUT+8), (2, 0)))
    m.cpu.set_reg(13, OTHER_SP)
    until(m, RETURN, budget=1000, quantum=20)
    assert m.cpu.reg(0) == 0 and m.cpu.reg(13) == OTHER_SP
    m.cpu.restore(saved)
    m.w32(0x2D30, OLD_TCB)
    t = m.board.serial
    assert not m.board.requested_clock_mask & 0x10
    assert m.u32(DESCRIPTOR) == m.u32(DESCRIPTOR+0x20) == 0
    assert t.phase == t.adc.phase == 'idle' and t.owner is t.pending is None
    assert t.adc.calls == 1 and t.adc.history[-1]['tx'] == (0x82, 0x50, 0xC4)
    assert t.adc.history[-1]['cleanup_ticks'] is not None
    return m


def protected(m):
    return (architecture(m), deepcopy(m.board.serial.summary()),
            m.read(STACK-0x30, 0x50), m.read(DESCRIPTOR, 0x30),
            m.board.requested_clock_mask, m.board.interrupts.snapshot(),
            m.board.timers.elapsed_ticks, m.board.timers.epochs,
            m.instruction_entries, m.pending, m.device_transaction)


def finish(m):
    before = deepcopy(m.board.serial.summary())
    until(m, RETURN, budget=100, quantum=20)
    assert m.cpu.reg(0) == 3 and m.cpu.reg(13) == STACK
    assert m.board.serial.summary() == before
    assert not m.board.requested_clock_mask & 0x10


@pytest.mark.parametrize('site', (0x164D4, 0x164DA))
def test_original_stale_poll_observes_idle_without_owning_or_replaying_transfer(adc_machine, site):
    m = retired(adc_machine, site)
    before = protected(m)
    assert m.board.serial.read(BASE+4, 2) == 0
    assert protected(m) == before
    finish(m)


@pytest.mark.parametrize('site', (0x164D4, 0x164DA))
def test_retired_poll_archive_replacement_resave_and_native_return(adc_machine, tmp_path, site):
    m = retired(adc_machine, site)
    before = protected(m)
    path = tmp_path/'retired-native-poll.ppst'
    save_state(m, path)
    clone = load_state(m, path)
    assert clone is not m and protected(clone) == protected(m) == before
    save_state(clone, tmp_path/'retired-native-poll-resaved.ppst')
    assert protected(clone) == protected(m) == before
    finish(clone)
    assert protected(m) == before


@pytest.mark.parametrize('changed', ('site','width','address','r3','channel','callback','selected',
    'descriptor','other-descriptor','current-task','stack','sentinel','irq','copy','rx','active','lease'))
def test_unowned_poll_requires_exact_original_idle_frame_before_effects(adc_machine, changed):
    m = retired(adc_machine)
    sp = m.cpu.reg(13)
    if changed == 'site': m.cpu.branch(0x16488|1)
    elif changed == 'r3': m.cpu.set_reg(3, BASE+2)
    elif changed == 'channel': m.w32(sp+0x10, 2)
    elif changed == 'callback': m.w32(DESCRIPTOR+4, 0x03B2BC11)
    elif changed == 'selected': m.w32(DESCRIPTOR+0x20, DESCRIPTOR)
    elif changed == 'descriptor': m.w32(DESCRIPTOR, sp)
    elif changed == 'other-descriptor': m.w32(DESCRIPTOR+0x10, sp)
    elif changed == 'current-task': m.w32(0x2D30, OTHER_TCB)
    elif changed == 'stack': m.w32(OLD_TCB+0x18, OTHER_SP-0x800)
    elif changed == 'sentinel': m.w32(STACK+0x800-12, 0)
    elif changed == 'irq': m.write(0x2D35, b'\1')
    elif changed == 'copy': m.memory.write_code(0x164D8, bytes(2))
    elif changed == 'rx': m.board.serial.adc.rx_bytes.append(0)
    elif changed == 'lease': m.device_transaction = (m.board, BASE+4, BASE+6)
    elif changed == 'active':
        saved = m.cpu.save()
        m.write(OUTPUT+16, b'\x82\x50\xC5')
        task(m, OTHER_TCB, OTHER_SP)
        enter(m, 0x16410, ((0, 1), (1, OUTPUT+16), (2, 3)))
        m.cpu.set_reg(13, OTHER_SP)
        until(m, 0x164D4, budget=1000, quantum=20)
        assert m.board.serial.adc.phase == 'busy'
        m.cpu.restore(saved)
        m.w32(0x2D30, OLD_TCB)
    before = protected(m)
    with pytest.raises(Trap):
        m.board.serial.read(float(BASE+4) if changed == 'address' else BASE+4,
                            1 if changed == 'width' else 2)
    assert protected(m) == before
