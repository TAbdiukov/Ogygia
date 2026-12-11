"""Native0129 queue copy, counter fallback and committed terminal command."""
import json
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.dsp import DspControl
from ot715.dsp_mailbox import DspMailbox
from ot715.shutdown import NativeShutdown
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware  # noqa: F401


class ShutdownGuard:
    def __init__(self, m):
        self.transmitted_words = {}
        self.shutdown = NativeShutdown(m, self)
    def __call__(self, packet):
        return self.shutdown.validate(packet, self.transmitted_words)
    def staged(self, packet):
        self.shutdown.submitted(packet, self.transmitted_words)
    def completed(self, packet):
        self.shutdown.finish(packet)
        self.transmitted_words.clear()
    def word_staged(self, address, value):
        self.transmitted_words[(address-DspMailbox.WINDOW)//4] = (m_source(self.shutdown.machine), value)


def m_source(m):
    return m.cpu.reg(1)-2


@pytest.fixture
def shutdown(abi):
    m = abi
    m.memory.map(MemoryRegion(0, 0x60000, 'isolated original kernel copy', 'rwx', 0))
    m.memory.map(MemoryRegion(0x06000000, 0x10000, 'fixture queue control storage', 'rw', 0))
    m.write(0, m.firmware.data[0x507188:0x567188])
    m.frame_timer = SimpleNamespace(service_snapshot_open=True)
    m.dsp = DspControl(offline=True)
    guard = ShutdownGuard(m)
    box = DspMailbox(offline=True, guard=guard)
    m.dsp_mailbox = box
    m.dsp.shutdown_request = guard.shutdown.request_power_cut
    # Only the isolated fixture's critical section lacks a live RTOS. The
    # original queue bounds, copy, counters, status and return execute intact.
    def critical(uc, address, size, data):
        m.cpu.return_call(0)
    m._code_hook(critical, 0x2EC88)
    m._code_hook(critical, 0x2EC98)
    yield m, guard, guard.shutdown, box
    guard.shutdown.close()
    guard.shutdown.close()


def produce(m, model):
    sp = 0x03070900
    m.cpu.set_reg(13, sp)
    m.cpu.set_reg(0, sp+12)
    m.cpu.set_reg(1, 1)
    m.write(sp+12, b'\x29\x01')
    m.w32(sp+28, 0x03C1C42F)
    m.write(model.REASON, b'\x46\0')
    for address in (model.RING+0x300, model.RING+0x2FC, model.RING+0x2F8):
        m.w32(address, model.RING)
    m.cpu.branch(model.PRODUCER+1)
    stopped = []
    def returned(uc, address, size, data):
        stopped.append(True)
        uc.emu_stop()
    hook = m._code_hook(returned, 0x03C38D94)
    m.pending = None
    try:
        m.cpu.run(2000)
    except Exception as error:
        raise AssertionError(m.cpu.snapshot()) from error
    m.uc.hook_del(hook)
    assert stopped and m.pending is None
    assert model.sent == 1 and model.owner == (sp, sp+12, 70, model.RING)
    assert m.cpu.reg(0) == 0 and m.cpu.reg(13) == sp
    assert m.u32(model.RING+0x300) == model.RING+2
    return sp


def publish(m, guard, model, box):
    source = model.owner[3]
    m.cpu.branch(0x03C39137)
    m.cpu.set_reg(1, source+2)
    box.write(box.WINDOW, 2, 0x0129)
    m.cpu.branch(0x6023)
    m.cpu.set_reg(13, 0x000418D4)
    m.cpu.set_reg(5, 1)
    m.cpu.set_reg(6, 2)
    m.w32(m.cpu.reg(13)+20, 0x63B5)
    box.write(box.HEADER, 2, 0x100 | box.sequence)
    m.cpu.branch(0x63C3)
    box.write(box.CONTROL, 2, 0x0101)


def wait_context(m, model, counter=100):
    m.cpu.set_reg(13, model.owner[0])
    m.cpu.set_reg(5, model.COUNTER)
    m.cpu.set_reg(0, counter)
    m.w32(model.COUNTER, counter)
    m.cpu.branch(model.WAIT+1)
    model.observe_wait(m.uc, model.WAIT, 2, None)


def preserve_shutdown_ram(m):
    """Execute the original terminal copier, which retires low queue code."""
    preserved = m.read(0x03000000, 0x7DB8)
    reached = []
    def returned(uc, address, size, data):
        reached.append(True)
        uc.emu_stop()
    hook = m._code_hook(returned, 0x03C252E0)
    try:
        m.cpu.branch(0x03C252CD)
        m.pending = None
        m.cpu.run(200000)
    finally:
        m.uc.hook_del(hook)
    assert reached and m.pending is None
    assert m.read(0x5000, 0x7DB8) == preserved
    assert m.cpu.reg(0) == 0x03007DB8 and m.cpu.reg(1) == 0xCDB8


def test_original_one_word_queue_copy_and_tx_do_not_invent_a0_or_time(shutdown):
    m, guard, model, box = shutdown
    produce(m, model)
    wait_context(m, model)
    publish(m, guard, model, box)
    before = m.cpu.snapshot(), m.read(0x03000000, 0x100000)
    model.validate_state()
    json.dumps(box.snapshot())
    box.advance(1)
    assert model.completed == 0 and box.reply is None
    # A committed reservation survives normal source-slot reuse.
    m.write(model.owner[3], b'\0\0')
    model.validate_state()
    box.advance(1)
    assert model.completed == box.completed == 1
    assert box.reply is None and box.replies == box.acknowledgements == 0
    assert box.active is None and box.control == 0
    assert m.cpu.snapshot() == before[0]
    assert m.u32(model.COUNTER) == 100
    model.validate_state()


@pytest.mark.parametrize('counter', [0, 100, 0x296FFC, 0x296FFF])
def test_native_counter_deadline_keeps_original_wrap_arithmetic(shutdown, counter):
    m, guard, model, box = shutdown
    produce(m, model)
    publish(m, guard, model, box)
    box.advance(2)
    m.cpu.set_reg(13, model.owner[0])
    m.cpu.set_reg(5, model.COUNTER)
    m.w32(model.COUNTER, counter)
    receives=[]
    def receiver(uc, address, size, data):
        # Isolated consumer fixture supplies an empty native receive and a
        # counter increment. Production receives/time are never replaced.
        receives.append(True)
        m.w32(m.cpu.reg(0),0)
        m.w32(m.cpu.reg(1),0)
        m.w32(model.COUNTER,(m.u32(model.COUNTER)+1)%model.COUNTER_PERIOD)
        m.cpu.return_call(0)
    receive_hook=m._code_hook(receiver,0x03C41660)
    def exited(uc,address,size,data):
        uc.emu_stop()
    stop_hook=m._code_hook(exited,model.EXIT)
    m.cpu.branch(0x03C38D95)
    m.cpu.run(512)
    m.uc.hook_del(receive_hook)
    m.uc.hook_del(stop_hook)
    assert model.wait_deadline == (counter+4) % model.COUNTER_PERIOD
    assert len(receives)==(4 if counter<0x296FFC else 0)
    assert model.exit_kind == 'native_counter4'
    model.validate_state()


def test_native_counter_wait_cannot_exit_early_without_a0(shutdown):
    m, guard, model, box = shutdown
    produce(m, model)
    wait_context(m, model, 100)
    publish(m, guard, model, box)
    box.advance(2)
    m.cpu.set_reg(13, model.owner[0])
    m.cpu.set_reg(5, model.COUNTER)
    m.cpu.set_reg(4, 104)
    m.w32(model.owner[0]+8, 0)
    with pytest.raises(Trap, match='before A0'):
        model.observe_exit(m.uc, model.EXIT, 2, None)
    assert model.exit_kind is None


def test_original_consumer_accepts_a0_low_byte_without_host_synthesizing_reply(shutdown):
    m,guard,model,box=shutdown
    produce(m,model)
    publish(m,guard,model,box)
    box.advance(2)
    m.cpu.set_reg(13,model.owner[0])
    m.cpu.set_reg(5,model.COUNTER)
    m.w32(model.COUNTER,100)
    receives=[]
    def receiver(uc,address,size,data):
        # An isolated supplied receive, not an emulator-produced DSP result.
        receives.append(True)
        m.w32(m.cpu.reg(0),0x03070A00)
        m.w32(m.cpu.reg(1),1)
        m.write(0x03070A00,b'\xa0\x01')
        m.cpu.return_call(0)
    receive_hook=m._code_hook(receiver,0x03C41660)
    stop_hook=m._code_hook(lambda uc,*args:uc.emu_stop(),model.EXIT)
    m.cpu.branch(0x03C38D95)
    m.cpu.run(512)
    m.uc.hook_del(receive_hook)
    m.uc.hook_del(stop_hook)
    assert len(receives)==1 and model.exit_kind=='native_a0' and model.exit_counter==100
    assert box.reply is None and box.replies==0
    model.validate_state()


@pytest.mark.parametrize('mutation', ['producer', 'source', 'count', 'caller', 'code'])
def test_unverified_shutdown_producer_never_owns_a_command(shutdown, mutation):
    m, guard, model, box = shutdown
    sp = 0x03070900
    m.cpu.set_reg(13, sp)
    m.cpu.set_reg(0, sp+12)
    m.cpu.set_reg(1, 1)
    m.cpu.branch(model.PRODUCER+1)
    m.write(sp+12, b'\x29\x01')
    m.w32(sp+28, 0x03C1C42F)
    if mutation == 'producer': m.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif mutation == 'source': m.cpu.set_reg(0, sp+14)
    elif mutation == 'count': m.cpu.set_reg(1, 2)
    elif mutation == 'caller': m.w32(sp+28, 0x03C1C431)
    else: m.write(0x03C38D84, b'\0\0')
    with pytest.raises(Trap, match='native shutdown'):
        model.observe_producer(m.uc, model.PRODUCER, 4, None)
    assert model.owner is None and box.reply is None


@pytest.mark.parametrize('mutation', ['source', 'word', 'caller', 'count', 'delay', 'boolword', 'due',
                                    'jointdelay','boolkey','header','sequence','control','lostowner'])
def test_pending_shutdown_saved_state_and_publication_reject_mutation(shutdown, mutation):
    m, guard, model, box = shutdown
    produce(m, model)
    publish(m, guard, model, box)
    model.validate_state()
    if mutation == 'source': guard.transmitted_words[0] = (model.owner[3]+2, 0x129)
    elif mutation == 'word': box.staged[0] = 0x128
    elif mutation == 'caller': model.owner = (*model.owner[:2], True, model.owner[3])
    elif mutation == 'count': model.sent = True
    elif mutation == 'delay': box.reply_ticks = True
    elif mutation == 'boolword': box.active = (True,)
    elif mutation == 'due': box.due = box.ticks+3
    elif mutation=='jointdelay': box.reply_ticks, box.due = 10000, box.ticks+10000
    elif mutation=='boolkey': guard.transmitted_words={False:(model.owner[3],0x129)}
    elif mutation=='header': box.header=0x200
    elif mutation=='sequence': box.sequence=(box.sequence+1)&255
    elif mutation=='control': box.control=0x102
    else: model.owner=None; model.sent=model.reserved=model.completed=0
    before = m.cpu.snapshot(), m.read(0x03000000, 0x100000)
    with pytest.raises(Trap, match='native shutdown'):
        model.validate_state()
    assert before == (m.cpu.snapshot(), m.read(0x03000000, 0x100000))


def test_unowned_or_repeated_final_packet_stays_observable(shutdown):
    m, guard, model, box = shutdown
    with pytest.raises(Trap, match='producer/copy owner'):
        model.validate(model.PACKET, {0: (model.RING, 0x129)})
    produce(m, model)
    publish(m, guard, model, box)
    box.advance(2)
    with pytest.raises(Trap, match='cannot be replayed'):
        model.validate(model.PACKET, {0: (model.RING, 0x129)})


def test_power_cut_stops_only_after_committed_original_terminal_instruction(shutdown):
    m, guard, model, box = shutdown
    produce(m, model)
    wait_context(m, model)
    publish(m, guard, model, box)
    box.advance(2)
    m.cpu.set_reg(13, model.owner[0])
    m.cpu.set_reg(4, 104)
    m.cpu.set_reg(5, model.COUNTER)
    m.w32(model.COUNTER, 104)
    m.w32(model.owner[0]+8, 0)
    model.observe_exit(m.uc, model.EXIT, 2, None)
    m.cpu.set_reg(13, 0x03070E00)
    m.w32(m.cpu.reg(13)+12, 0x03C25243)
    m.cpu.set_reg(4, 0x060028C0)
    m.cpu.set_reg(5, 0x06000800)
    m.cpu.set_reg(0, 1)
    m.cpu.branch(model.POWER+1)
    before = m.cpu.snapshot()
    def power_write(uc, access, address, width, value, data):
        m.dsp.write(address, width, value)
    hook = m.uc.hook_add(UC_HOOK_MEM_WRITE, power_write,
                        begin=m.dsp.POWER_CONTROL, end=m.dsp.POWER_CONTROL+1)
    m.cpu.run(1)  # The unmodified original STRH commits its actual halfword.
    assert model.requested and not model.powered_off and m.dsp.power_control == 1
    assert m.cpu.reg(15) == model.TERMINAL and m.read(m.dsp.POWER_CONTROL,2) == b'\1\0'
    model.validate_state()
    m.cpu.run(1)
    m.uc.hook_del(hook)
    assert model.powered_off and m.pending == ('stop', 'powered_off')
    assert m.cpu.snapshot()['registers'][:15] == before['registers'][:15]
    model.validate_state()


def test_direct_terminal_command_without_shutdown_owner_stays_strict(shutdown):
    m, guard, model, box = shutdown
    with pytest.raises(Trap, match='producer/copy owner'):
        m.dsp.write(m.dsp.POWER_CONTROL, 2, 1)
    assert m.dsp.power_control is None and not model.powered_off


@pytest.mark.parametrize('mutation', ['running','running_type','target_on','target_missing',
                                    'delay','joint_delay','due_now','due_late','due_type',
                                    'ticks_type','command'])
def test_pending_auxiliary_off_requires_known_native_target_and_bounded_timing(shutdown,mutation):
    m,guard,model,box=shutdown
    produce(m,model)
    wait_context(m,model)
    publish(m,guard,model,box)
    box.advance(2)
    m.cpu.set_reg(13,model.owner[0])
    m.cpu.set_reg(4,104)
    m.cpu.set_reg(5,model.COUNTER)
    m.w32(model.COUNTER,104)
    m.w32(model.owner[0]+8,0)
    model.observe_exit(m.uc,model.EXIT,2,None)
    m.cpu.set_reg(13,0x03070E00)
    m.w32(m.cpu.reg(13)+12,0x03C25243)
    m.cpu.set_reg(4,0x060028C0)
    m.cpu.set_reg(5,0x06000800)
    m.cpu.set_reg(0,1)
    m.cpu.branch(model.POWER+1)
    m.dsp.write(m.dsp.POWER_CONTROL,2,0x10)
    if mutation=='running': m.dsp.aux_power_running=True
    elif mutation=='running_type': m.dsp.aux_power_running=0
    elif mutation=='target_on': m.dsp.aux_power_target=True
    elif mutation=='target_missing': m.dsp.aux_power_target=None
    elif mutation=='delay': m.dsp.aux_power_ticks=True
    elif mutation=='joint_delay': m.dsp.aux_power_ticks=100; m.dsp.aux_power_due=100
    elif mutation=='due_now': m.dsp.aux_power_due=m.dsp.ticks
    elif mutation=='due_late': m.dsp.aux_power_due=m.dsp.ticks+3
    elif mutation=='due_type': m.dsp.aux_power_due=True
    elif mutation=='ticks_type': m.dsp.ticks=False
    else: m.dsp.power_control=0x20
    before=m.cpu.snapshot(),m.dsp.snapshot(),box.snapshot()
    with pytest.raises(Trap,match='exact completed native shutdown route'):
        m.dsp.write(m.dsp.POWER_CONTROL,2,1)
    assert before==(m.cpu.snapshot(),m.dsp.snapshot(),box.snapshot())
    assert not model.requested and not model.powered_off


def test_cold_preboot_snapshot_requires_no_copied_kernel(shutdown):
    m, guard, model, box = shutdown
    m.write(0x5754, bytes(8))
    model.validate_state()
    assert model.owner is None and not model.powered_off


@pytest.fixture(params=('store', 'original_poll', 'realtime_pending_frame'))
def terminal_phone(firmware,tmp_path,request):
    """Full graph fixture for completed boundary, not a physical-input claim."""
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from ot715 import state
    m=OT715Machine(firmware,native_hooks='python',output_dir=tmp_path/'phone',
                  profile=OT715Profile(auto_power_on=False))
    model=m.dsp_mailbox.guard.shutdown
    for start,end,delta in model.COPIED_RANGES:
        m.write(start,m.firmware.data[start+delta:end+delta])
    model.owner=(0x03070900,0x0307090C,70,model.RING)
    model.sent=model.reserved=model.completed=1
    model.wait_counter,model.wait_deadline=100,104
    model.exit_kind,model.exit_counter='native_counter4',104
    m.write(model.REASON,b'\x46\0')
    preserve_shutdown_ram(m)
    assert m.read(0x5754, 8) != m.firmware.data[0x50C8DC:0x50C8E4]
    model.validate_state()
    if request.param != 'store':
        # Execute B274's original0010, fixed delay, bit1 poll and final0001.
        # An already-off domain must not invent a busy bit while OFF is due.
        reads, before_cut = [], []
        def observe_read(uc,access,address,width,value,data):
            reads.append((m.cpu.reg(15),m.dsp.read(address,width)))
        def observe_cut(uc,address,size,data):
            before_cut.append(m.dsp.snapshot())
        read_hook=m.uc.hook_add(UC_HOOK_MEM_READ,observe_read,
                               begin=m.dsp.POWER_STATUS,end=m.dsp.POWER_STATUS+1)
        cut_hook=m._code_hook(observe_cut,model.POWER)
        m.cpu.set_reg(13,0x03070E10)
        m.cpu.set_reg(14,0x03C25243)
        m.cpu.branch(0x03C0B275)
        realtime = request.param == 'realtime_pending_frame'
        if realtime:
            from ot715.pacing import PHASE_HZ
            from phoneemu.timing import HostTickClock
            # One phase before a second frame edge, with the first cause
            # still pending. B278 holds the native gate across its delay.
            frame = m.frame_timer
            frame.write(frame.CONTROL, 2, 1)
            frame.write(frame.FRAME_CONFIG, 2, 0x60)
            m.time = 33719
            frame.advance(m.time)
            m.timers.advance(m.time, compare_ticks=0)
            m.configure_host({'timing_mode': 'realtime'})
            now = [0]
            m.host_clock = HostTickClock(PHASE_HZ, clock_ns=lambda: now[0])
            m.host_clock.advance(True)
            now[0] = 1_000_000_000
            assert frame.frame_pending and m.timers.counter & 0xFFFF == 0xBA04
            before_work = m.timers.compare_ticks
        try:
            assert m.run(32, quantum=100_000 if realtime else 100) == 'powered_off'
        finally:
            m.uc.hook_del(read_hook)
            m.uc.hook_del(cut_hook)
        assert reads and all(pc==0x03C0B28A and value & 2==0 for pc,value in reads)
        assert len(before_cut)==1 and before_cut[0]['power_control']==0x10
        assert before_cut[0]['aux_power_running'] is False
        assert before_cut[0]['aux_power_target'] is False
        assert before_cut[0]['ticks'] < before_cut[0]['aux_power_due'] <= before_cut[0]['ticks']+2
        assert m.dsp.aux_power_transitions==0
        if realtime:
            assert m.time == frame.ticks == 33720 and frame.frame_pending
            assert m.timers.compare_ticks == before_work
    else:
        m.cpu.set_reg(13,0x03070E00)
        m.w32(m.cpu.reg(13)+12,0x03C25243)
        m.cpu.set_reg(4,0x060028C0)
        m.cpu.set_reg(5,0x06000800)
        m.cpu.set_reg(0,1)
        m.cpu.branch(model.POWER+1)
        # Execute the real board MMIO/store and its architectural successor.
        m.pending=None
        m._run_cpu(2)
    assert m.pending==('stop','powered_off') and model.powered_off
    assert m.dsp.aux_power_due is None and m.dsp.aux_power_target is None
    yield m
    state.dispose(m)


def test_real_state_graph_restores_powered_off_without_guest_or_audio_advance(terminal_phone,tmp_path):
    from ot715 import state
    from phoneemu.savestates import save_state,load_state
    m=terminal_phone
    assert m.host_audio.closed
    path=tmp_path/'powered-off.ppst'
    save_state(m,path)
    restored=load_state(m,path)
    try:
        assert restored.dsp_mailbox.guard.shutdown.powered_off
        assert restored.dsp.shutdown_request.__self__ is restored.dsp_mailbox.guard.shutdown
        before=(restored.cpu.snapshot(),restored.time,restored.quanta,
                restored.read(0x03000000,0x200000),restored.dsp_mailbox.snapshot())
        audio=restored.host_audio.snapshot()
        assert restored.run(100)=='powered_off'
        assert before==(restored.cpu.snapshot(),restored.time,restored.quanta,
                        restored.read(0x03000000,0x200000),restored.dsp_mailbox.snapshot())
        assert restored.host_audio.closed
        after=restored.host_audio.snapshot()
        assert after['frames_written']==audio['frames_written'] and after['counts']==audio['counts']
        assert restored.run(1)=='powered_off' and restored.host_audio.snapshot()==after
    finally:
        state.dispose(restored)


def test_real_reset_retires_terminal_observers_and_creates_powered_phone(terminal_phone):
    from ot715 import state
    from ot715.session import restart_phone
    m=terminal_phone
    old=m.dsp_mailbox.guard.shutdown
    replacement=restart_phone(m)
    try:
        assert old.hooks==[]
        current=replacement.dsp_mailbox.guard.shutdown
        assert current.hooks and not current.powered_off and current.owner is None
        assert replacement.dsp.shutdown_request.__self__ is current
        assert not replacement.host_audio.closed and replacement.host_audio is not m.host_audio
        assert replacement.run(1)=='budget_exhausted'
        assert replacement.quanta==1
    finally:
        state.dispose(replacement)


def test_committed_power_removal_closes_host_sink_once_without_native_reply(shutdown):
    m,guard,model,box=shutdown
    produce(m,model)
    wait_context(m,model)
    publish(m,guard,model,box)
    box.advance(2)
    m.cpu.set_reg(13,model.owner[0])
    m.cpu.set_reg(4,104)
    m.cpu.set_reg(5,model.COUNTER)
    m.w32(model.COUNTER,104)
    m.w32(model.owner[0]+8,0)
    model.observe_exit(m.uc,model.EXIT,2,None)
    m.cpu.set_reg(13,0x03070E00)
    m.w32(m.cpu.reg(13)+12,0x03C25243)
    m.cpu.set_reg(4,0x060028C0)
    m.cpu.set_reg(5,0x06000800)
    m.cpu.set_reg(0,1)
    m.cpu.branch(model.POWER+1)
    closed=[]
    m.host_audio=SimpleNamespace(close=lambda:closed.append(True))
    m.dsp.write(m.dsp.POWER_CONTROL,2,1)
    assert closed==[]  # Requested MMIO is not yet the committed successor.
    m.cpu.branch(model.TERMINAL+1)
    model.observe_terminal(m.uc,model.TERMINAL,2,None)
    model.observe_terminal(m.uc,model.TERMINAL,2,None)
    assert closed==[True] and model.powered_off
    assert box.reply is None and box.replies==0 and box.completed==1


@pytest.mark.parametrize('phase', ['queued', 'active', 'waiting'])
def test_low_code_retirement_before_native_wait_exit_stays_strict(shutdown, phase):
    m,guard,model,box=shutdown
    produce(m,model)
    wait_context(m,model)
    if phase != 'queued':
        publish(m,guard,model,box)
    if phase == 'waiting':
        box.advance(2)
    preserve_shutdown_ram(m)
    with pytest.raises(Trap,match='original code changed at 0x00005754'):
        model.validate_state()
    assert model.exit_kind is None and not model.requested and not model.powered_off


def test_retired_queue_code_does_not_authorize_changed_terminal_rom(terminal_phone):
    m=terminal_phone
    address=0x03C252D4
    original=m.read(address,2)
    m.write(address,b'\0\0')
    try:
        with pytest.raises(Trap,match='original code changed at 0x03c25176'):
            m.dsp_mailbox.guard.shutdown.validate_state()
    finally:
        m.write(address,original)


def test_saved_off_graph_cannot_resurrect_retired_auxiliary_transition(terminal_phone):
    m=terminal_phone
    before=m.cpu.snapshot(),m.time,m.quanta,m.dsp_mailbox.snapshot()
    m.dsp.aux_power_target=False
    m.dsp.aux_power_due=m.dsp.ticks+1
    with pytest.raises(Trap,match='retained an auxiliary transition'):
        m.dsp_mailbox.guard.shutdown.validate_state()
    assert before==(m.cpu.snapshot(),m.time,m.quanta,m.dsp_mailbox.snapshot())
    m.dsp.aux_power_target=m.dsp.aux_power_due=None


def test_only_validated_committed_terminal_owns_code_retirement(terminal_phone):
    model=terminal_phone.dsp_mailbox.guard.shutdown
    assert model.retired_code_ranges()==((0x5000,0xCDB8),)
    model.powered_off=True
    original=model.owner
    model.owner=None
    try:
        with pytest.raises(Trap,match='invented shutdown'):
            model.retired_code_ranges()
    finally:
        model.owner=original


def test_nonterminal_or_untyped_flag_never_authorizes_retired_code(shutdown):
    m,guard,model,box=shutdown
    assert model.retired_code_ranges()==()
    model.powered_off=1
    with pytest.raises(Trap,match='power flags'):
        model.retired_code_ranges()
