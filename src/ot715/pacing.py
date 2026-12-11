"""OT-only interactive board pacing, distinct from CPU calibration counters.

The firmware converts one time unit into 650/3 frames and reads a 32768-count
free timer for that same unit. Eight DSP phases per frame imply 5200/3 phases
per second as a host policy. Electrical clock sources remain unknown.

Catch-up stops at device deadlines. An unconsumed frame cause prevents crossing
another frame edge: the next slice must execute the real IRQ handler first.
SIM TX/RX deadlines similarly require native consumption between bytes.
"""

PHASE_HZ = '5200/3'


def bounded_board_ticks(machine, debt, *, work_ticks=None):
    """Clip elapsed catch-up at real pending events and optional CPU opportunity.

    ``work_ticks`` is a compatibility allowance, not committed
    instructions or oscillator cycles. A normal CPU batch can fund only that
    many board phases. A proved device wait or native sleep passes None:
    independent devices must still complete while the CPU cannot do work.
    No unused CPU allowance is banked across those waits.
    """
    if type(debt) is not int or debt < 0:
        raise ValueError('OT715 board tick debt must be a nonnegative integer')
    if work_ticks is not None and (type(work_ticks) is not int or work_ticks < 0):
        raise ValueError('OT715 CPU opportunity ticks must be a nonnegative integer or None')
    timer = machine.frame_timer
    distance = timer.frame_ticks - timer.ticks % timer.frame_ticks
    # Acknowledgement, rather than ISR return, releases the next frame edge.
    # Original61F2 drains a fresh coalesced cause while the handler is active.
    # Freezing that edge after acknowledgement deadlocks its C0B488 -> CF1048
    # free-counter delay. IRQ masks/gates still control CPU delivery normally.
    sleeping = bool(getattr(machine, 'power_idle', None) is not None
                    and machine.power_idle.sleeping)
    # The original validated command2 stops CPU work, not peripheral clocks.
    # An unread masked FRAME cause cannot prevent a different eligible source
    # from reaching its wake deadline. Cross at most the next edge/deadline,
    # preserving the one-bit frame latch and all native mask/gate semantics.
    limit = (distance - int(timer.frame_pending and not sleeping)
             if timer.enabled else debt)
    wait = machine.pending if hasattr(machine, 'pending') else None
    if (wait and wait[0] == 'device_wait' and wait[1].get('source') == 'board_poll'
            and timer.enabled and timer.frame_pending and distance == 1
            and wait[1].get('frame_tick') == timer.ticks):
        # A committed counter/serial load proved that the native continuation
        # needs board time. Cross just this edge and let the frame latch
        # coalesce normally. All other deadlines still bound the advance.
        limit = 1
    if (wait and wait[0] == 'device_wait' and wait[1].get('source') == 'dsp_snapshot'
            and machine.dsp.frame_requested and machine.dsp.frame_due is not None
            and wait[1].get('due') == machine.dsp.frame_due
            and machine.dsp.frame_due > machine.dsp.ticks):
        # A native critical section can await a snapshot at edge-1 while an
        # earlier frame IRQ is masked. Its gate cannot release until the DSP
        # completes. Permit only that causal deadline, retaining the real
        # one-bit coalesced frame latch instead of freezing the whole board.
        limit = max(limit, min(distance, machine.dsp.frame_due - machine.dsp.ticks))
    operation = machine.flash.pending
    if (wait and wait[0] == 'device_wait' and wait[1].get('source') == 'nor'
            and machine.flash.busy_reads is None
            and operation is not None and not operation.finished
            and wait[1].get('due') == operation.ready_at
            and operation.ready_at > machine.flash.time):
        # Original NOR polling can hold the native IRQ gate across a frame
        # edge. The unread frame latch cannot stop autonomous flash work.
        # Only the proved pending operation releases this causal deadline;
        # frame causes still coalesce and firmware alone unmasks/acknowledges.
        limit = max(limit, min(distance, operation.ready_at - machine.flash.time))
    # Deadline clocks are device-local; no inference about absolute CPU cycles.
    deadlines = [(machine.dsp, name) for name in ('frame_due', 'power_due', 'aux_power_due')]
    deadlines += [(machine.serial, 'due'), (machine.serial.endpoint, 'adc_due'),
                  (machine.aux_serial, 'tx_due')]
    # An overdue next-byte deadline is not runnable while the previous byte
    # or TX cause awaits native consumption. Freezing all board clocks here
    # deadlocks a DSP wait inside a masked handler that must return first.
    if not machine.aux_serial.pending_events & 2 and not machine.aux_serial.rx:
        deadlines.append((machine.aux_serial, 'rx_due'))
    # UART wire progress belongs to the board clock. Stop elapsed catch-up at
    # character/receive-timeout boundaries so the original ISR can consume its
    # FIFO before another large host batch arrives. Reads do not advance it.
    for name in ('async_serial', 'wired_serial'):
        port = getattr(machine, name, None)
        if port is not None:
            deadlines += [(port, event) for event in ('tx_due', 'rx_due', 'rx_timeout_due')]
    if machine.dsp_mailbox is not None:
        deadlines += [(machine.dsp_mailbox, 'due'), (machine.dsp_mailbox, 'selftest_due')]
        if machine.dsp_mailbox.sound_publishable:
            deadlines.append((machine.dsp_mailbox, 'sound_due'))
    compare_timers = getattr(machine, 'timers', None)
    if compare_timers is not None:
        timer0_due = compare_timers.timer0_deadline()
        if timer0_due is not None:
            limit = min(limit, timer0_due)
    for device, name in deadlines:
        due = getattr(device, name)
        if due is not None:
            limit = min(limit, max(0, due - device.ticks))
    if operation is not None and not operation.finished:
        limit = min(limit, max(0, operation.ready_at - machine.flash.time))
    return min(debt, limit) if work_ticks is None else min(debt, limit, work_ticks)
