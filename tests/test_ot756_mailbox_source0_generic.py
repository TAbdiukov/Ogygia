"""Generic TX demands with native IRQ inputs and final LDRH acknowledgments.

Installer/task/dispatcher and empty software-ring prerequisites are controlled.
The original source0 wrapper runs its whole empty TX-ready body and final
POLL LDRH. Native status1/empty counters skip the kernel notification branch;
no notification return, body result or final timing input is staged.
No packet publication, DSP execution or application completion is inferred.
"""
from dataclasses import replace

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed as seed_clock,arm
from test_ot756_source0_timer import setup_data,original_entry
from test_ot756_mailbox_demand import architecture,fields
from test_ot756_flash_execute import until


GATE,STATUS,FIRST,POLL=0x06004008,0x0600400C,0x16BD8,0x16BEE
BODY,S,SHADOW,BUSY=0x3C2C8,0x3C2E8,0x03166B1C,0x03166ADC


def advance(m):
    m.board.timers.advance(1)
    for component in (m.board.free_counter_alarm,m.board.frame_clock,
            m.board.queued_timer,m.board.deadline_timer,m.board.dsp_mailbox,
            m.board.sound,m.board.source0_timer,m.board.source0_sample):
        component.observe_epoch()
    m.board.card_channel_transport.advance(
        m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.board.uart.advance(m.board.timers.elapsed_ticks,m.board.timers.epochs)


def native_to(m,pc):
    # Use the normal loop so original ROM-copy imports dispatch normally.
    until(m,pc,budget=20,quantum=1000)


def seed(m):
    # Explicit test time policy keeps35 short native bodies within one1024-tick
    # frame. This is neither a physical clock rate nor a CPU-work ratio.
    m.profile=replace(m.profile,virtual_dsp_mailbox=True,counter_ticks_per_opportunity=1)
    seed_clock(m);arm(m)
    m.board.queued_timer.observe_epoch();m.board.deadline_timer.observe_epoch()
    m.board.dsp_mailbox.observe_epoch();m.board.source0_timer.observe_epoch()
    setup_data(m);m.write(0x03167ACD,b'\0')
    m.write(0x38E80,bytes(0x34));m.w32(0x38E80,0x33)
    m.w32(0x38EB0,0x16394);m.w32(0x3C3F8,0x38E80)
    m.write(0x2D35,b'\1')
    m.board.interrupts.mask|=1|(1<<19)
    return m


def request(m):
    before=m.board.dsp_mailbox.ready_serviced
    m.board.write(GATE,2,0)
    assert m.board.dsp_mailbox.ready_event is None
    advance(m)
    assert m.board.source0_timer.kind=='mailbox-tx'
    assert m.board.source0_timer.phase=='due'
    assert m.board.dsp_mailbox.ready_generation==before+1
    assert m.board.dsp_mailbox.ready_serviced==before
    assert m.board.interrupts.causes&1
    assert not m.board.interrupts.eligible_irq(m.cpu.cpsr)


def enter(m,boundary=POLL):
    # Controlled dispatcher entry; native PUSH and all input reads execute.
    original_entry(m);native_to(m,boundary)


def finish(m):
    irq=m.board.source0_timer;box=m.board.dsp_mailbox
    generation=box.ready_generation
    assert irq.inputs['header']==3
    assert box.ready_serviced==generation-1
    advance(m)  # Genuine positive epoch; it cannot retire the service alone.
    assert irq.phase=='ack-ready' and box.ready_serviced==generation-1
    assert m.cpu.reg(15)==POLL and irq.inputs['last30']
    assert m.read(BUSY,1)==b'\0'  # Actual native16DEE store, not a staged result.
    m.pending=None;m.cpu.run(1)
    assert m.cpu.reg(15)==POLL+2 and m.cpu.reg(0)==0x8000
    assert irq.phase=='idle' and box.ready_event is None
    assert box.ready_serviced==irq.mailbox_serviced==generation
    assert box.published==0 and box.rx_generation==box.rx_serviced==0
    assert not m.board.interrupts.causes&1
    irq.validate_state();box.validate_state()


def test_thirty_five_real_demands_acknowledge_without_publication_and_age_bounded_histories(controlled_library):
    m=seed(controlled_library)
    for generation in range(1,36):
        request(m);enter(m);finish(m)
        assert m.board.dsp_mailbox.ready_serviced==generation
        assert len(m.board.source0_timer.history)==min(generation,32)
        assert len(m.board.dsp_mailbox.ready_history)==min(generation,32)
    assert [r['generation'] for r in m.board.source0_timer.history]==list(range(4,36))
    assert [r['generation'] for r in m.board.dsp_mailbox.ready_history]==list(range(4,36))


@pytest.mark.parametrize('boundary',(FIRST,FIRST+2,POLL))
def test_real_first_status_and_body_boundaries_restore_returned_replacement(controlled_library,tmp_path,boundary):
    m=seed(controlled_library);request(m);enter(m,boundary)
    before=(architecture(m),fields(m.board.source0_timer),fields(m.board.dsp_mailbox))
    path=tmp_path/'generic-source0-demand.ppst'
    save_state(m,path);replacement=load_state(m,path)
    assert replacement is not m
    assert (architecture(replacement),fields(replacement.board.source0_timer),fields(replacement.board.dsp_mailbox))==before
    if boundary!=POLL:native_to(replacement,POLL)
    finish(replacement)
    assert (architecture(m),fields(m.board.source0_timer),fields(m.board.dsp_mailbox))==before


def test_positive_epoch_does_not_replace_the_native_final_poll(controlled_library):
    m=seed(controlled_library);request(m);enter(m)
    advance(m)
    before=(architecture(m),fields(m.board.source0_timer),fields(m.board.dsp_mailbox),m.board.interrupts.snapshot())
    # A malformed status access cannot acknowledge the selected IRQ.
    with pytest.raises(Trap):m.board.source0_timer.read(STATUS,4)
    assert (architecture(m),fields(m.board.source0_timer),fields(m.board.dsp_mailbox),m.board.interrupts.snapshot())==before
    assert m.board.dsp_mailbox.ready_serviced==0
    finish(m)


@pytest.mark.parametrize('callback_lr',(0x03CD1FA5,0,0xFFFFFFFF))
def test_native_tail_inputs_ignore_opaque_callback_return_residue(controlled_library,callback_lr):
    m=seed(controlled_library);request(m)
    enter(m,0x16DE2)
    # Explicit controlled callback residue, matching actual083's non-deferred
    # return for the first case. H30, POP-to-wrapper and final POLL all execute.
    m.cpu.set_reg(14,callback_lr)
    native_to(m,POLL)
    assert m.board.source0_timer.receipt['lr']==callback_lr
    finish(m)
    assert m.board.source0_timer.receipt['lr']==callback_lr
