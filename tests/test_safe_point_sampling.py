"""Real-CPU checks for bounded sampling of native callback safety gates.

The independent Thumb fixture has a 400-instruction polling period. It raises
and clears the notification depth itself; no firmware or RTOS is substituted.
The ordinary 100,000-instruction quantum repeatedly ends at its unsafe phase.
"""
from collections import deque
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from w5200.callbacks import NativeCallbacks
from w5200.config import load_config
from w5200.cpu import UnicornCPU
from w5200.models.lg_w5200.machine import LGW5200Machine


CODE = 0x01000000
STATE = 0x08000040
STACK = 0x08003000
COUNTER = 0x08002000


@pytest.fixture
def polling_machine():
    machine = LGW5200Machine.__new__(LGW5200Machine)
    machine.config = load_config()
    machine.config['timer']['callback'] = CODE + 0x801
    machine.cpu = UnicornCPU(native_hooks='python')
    machine.uc = machine.cpu.uc
    machine.uc.mem_map(CODE, 0x1000)
    machine.uc.mem_map(0x08000000, 0x180000)
    machine.uc.mem_map(0x70000000, 0x10000)
    machine.read = lambda address, size: bytes(machine.uc.mem_read(address, size))
    machine.u32 = lambda address: int.from_bytes(machine.read(address, 4), 'little')
    machine.firmware = SimpleNamespace(payload_offset=0)
    machine.events = []
    machine.trace = lambda category, event, **fields: machine.events.append(
        dict(category=category, event=event, **fields))
    machine.milestones = {'task64_created': True}
    machine.stop_at = None
    machine.pending = None
    machine.kernel = None
    machine.quanta = machine.virtual_ticks = 0
    machine.host_clock = None
    machine.resume_guest = False
    machine.safe_point_misses = machine.safe_point_probes = machine.safe_point_steps = 0
    machine.callbacks_preferred = False
    machine.flash_restores = []
    info = dict(scheduler_state=STATE, handle=0x08000100,
                tcb=0x08000200, logical_id=4)
    machine.native = SimpleNamespace(
        current=lambda: dict(info),
        tasks={info['handle']: dict(stack_argument=STACK, stack_arguments=[0x1000])},
        _read=machine.read,
    )

    def inactive():
        return SimpleNamespace(active=None, maybe_start=lambda: False)

    machine.audio_worker = inactive()
    machine.text_input = inactive()
    machine.text_input.pending = deque()
    machine.audio = SimpleNamespace(score_device=inactive())
    machine.audio.score_device.pending_completion = False
    machine.sim = inactive()
    machine.sim.card = SimpleNamespace(rx=deque())
    machine.sim.pending_tx = 0
    machine.sim.pending_presence = None
    machine.at = inactive()
    machine.at.has_pending_input = False
    machine.network = inactive()
    machine.network.pending = deque()
    machine._wap_udp = None

    # MOVS r0,#1; STRB r0,[r1,#5]; 60 NOPs; MOVS r0,#0;
    # STRB r0,[r1,#5]; 335 NOPs; B start: exactly 400 instructions.
    program = (bytes.fromhex('01204871') + bytes.fromhex('c046') * 60
               + bytes.fromhex('00204871') + bytes.fromhex('c046') * 335)
    branch = 0xE000 | ((-(len(program) + 4) // 2) & 0x7FF)
    machine.uc.mem_write(CODE, program + branch.to_bytes(2, 'little'))
    # Test-only tick target increments a RAM counter and clobbers caller
    # registers before the production callback's full context restoration.
    machine.uc.mem_write(CODE + 0x800,
                         bytes.fromhex('02490a68801808607047c046')
                         + COUNTER.to_bytes(4, 'little'))
    machine.uc.mem_write(STATE, bytes([1, 0, 0, 0, 0, 1]))
    machine.uc.mem_write(0x080C9994, (0x08001000).to_bytes(4, 'little'))
    machine.uc.mem_write(0x08001013, b'\x53')
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    machine.cpu.set_reg(1, STATE)
    machine.cpu.set_reg(13, STACK + 0x800)
    machine.cpu.branch(CODE + 5)  # Just after the depth-one store.
    machine.callbacks = NativeCallbacks(machine)
    machine.callbacks.queue_tick()
    machine.run_sizes = []
    run = machine.cpu.run

    def counted_run(instructions):
        machine.run_sizes.append(instructions)
        run(instructions)

    machine.cpu.run = counted_run
    return machine


def test_sampling_crosses_real_unsafe_phase_without_accelerating_time(polling_machine):
    machine = polling_machine
    assert machine.callbacks._safe_context() is None
    machine.run(7)
    assert machine.cpu.reg(15) == CODE + 4
    assert machine.callbacks._safe_context() is None
    assert machine.callbacks.ticks == machine.safe_point_probes == 0

    machine.run(1)
    assert machine.safe_point_probes == 1
    assert machine.callbacks._safe_context() is not None
    assert machine.read(STATE + 5, 1) == b'\x00'
    assert 1 < machine.run_sizes.count(1) < 256
    assert machine.quanta == 8 and machine.virtual_ticks == 0
    before = machine.cpu.snapshot()

    machine.run(1)
    assert machine.callbacks.ticks == machine.u32(COUNTER) == 1
    assert machine.callbacks.active is None
    assert machine.cpu.snapshot() == before
    assert machine.quanta == 9 and machine.virtual_ticks == 0


def test_sampling_stops_at_a_pending_cpu_event(polling_machine):
    machine = polling_machine
    machine.run(7)
    target = CODE + 20

    def stop(uc, address, size, data):
        machine.pending = ('stop', 'fixture-stop')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=target, end=target)
    try:
        assert machine.run(1) == 'fixture-stop'
        assert machine.cpu.reg(15) == target
        assert 0 < machine.safe_point_steps < 256
        assert machine.callbacks._safe_context() is None
        assert machine.callbacks.ticks == machine.u32(COUNTER) == 0
        assert machine.quanta == 8 and machine.virtual_ticks == 0
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('blocked', [
    'fiq_masked', 'deferred', 'scheduler_locked', 'not_task_mode',
    'short_stack', 'missing_stack_record', 'task_not_created',
])
def test_exhausted_sampling_window_preserves_every_safety_gate(polling_machine, blocked):
    machine = polling_machine
    if blocked == 'fiq_masked':
        machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr | 0x40)
    elif blocked == 'deferred':
        machine.uc.mem_write(STATE + 1, b'\x80')
    elif blocked == 'scheduler_locked':
        machine.uc.mem_write(STATE + 4, b'\x01')
    elif blocked == 'not_task_mode':
        machine.uc.mem_write(STATE, b'\x00')
    elif blocked == 'short_stack':
        machine.cpu.set_reg(13, STACK + 128)
    elif blocked == 'missing_stack_record':
        machine.native.tasks.clear()
    else:
        machine.milestones.clear()

    machine.run(8)
    assert machine.safe_point_probes == 1
    assert machine.run_sizes.count(1) == 256
    assert machine.safe_point_steps == 0
    assert machine.callbacks._safe_context() is None
    assert machine.callbacks.ticks == machine.u32(COUNTER) == 0
    assert machine.quanta == 8 and machine.virtual_ticks == 0

    machine.run(7)
    assert machine.safe_point_probes == 1  # Ordinary quanta between windows.
    machine.run(1)
    assert machine.safe_point_probes == 2
    assert machine.run_sizes.count(1) == 512
    assert machine.callbacks.ticks == 0
    assert machine.virtual_ticks == 1  # One tick per ten outer quanta only.

def test_window_polls_inside_a_quantum_without_counting_cpu_slices(polling_machine, monkeypatch):
    machine = polling_machine
    machine.callbacks.queue.clear()
    machine.sim.card.inserted = False
    machine.sim.card.operator_name = ''
    monkeypatch.setattr('w5200.models.lg_w5200.machine.WINDOW_POLL_INTERVAL', 0)
    poll_quanta = []

    def poll():
        poll_quanta.append(machine.quanta)
        if machine.quanta == 1:
            ui.closed = True
        return []

    ui = SimpleNamespace(poll=poll, present=lambda: None, closed=False,
                         set_sim_state=lambda *_: None)
    assert machine.run(0, ui=ui) == 'window_closed'
    assert poll_quanta.count(0) > 1
    assert sum(machine.run_sizes) == machine.config['scheduler']['quantum']
    assert machine.quanta == 1
