"""Real CPU checks for the scoped native deferred-worker scheduling boundary."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from w5200.callbacks import NativeCallbacks
from w5200.config import load_config
from w5200.cpu import UnicornCPU
from w5200.deferred import NativeAudioWorker
from w5200.trace import Trap


@pytest.fixture
def worker_machine():
    cpu = UnicornCPU(arm7_unaligned=False)
    uc = cpu.uc
    uc.mem_map(0x01000000, 0x100000)
    uc.mem_map(0x08000000, 0x180000)
    uc.mem_map(0x70000000, 0x10000)
    config = load_config()
    info = dict(tcb=0x08000100, handle=0x08000200, logical_id=8,
                scheduler_state=0x08000300)
    m = SimpleNamespace(cpu=cpu, uc=uc, code_base=0x01000000, config=config,
                        pending=None, milestones={'task64_created': True}, events=[])
    m.read = lambda address, size: bytes(uc.mem_read(address, size))
    m.u32 = lambda address: int.from_bytes(m.read(address, 4), 'little')
    m.trace = lambda category, event, **fields: m.events.append(dict(category=category, event=event, **fields))
    m.mark = lambda name, **fields: m.milestones.update({name: True})
    m.native = SimpleNamespace(current=lambda: dict(info),
                               tasks={info['handle']: {'stack_argument': 0x08030000,
                                                        'stack_arguments': [0x2000]}})
    uc.mem_write(info['scheduler_state'], bytes([1, 0, 0, 0, 0, 0]))
    uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    for index in range(13):
        cpu.set_reg(index, 0xA0000000 + index)
    cpu.set_reg(13, 0x08031800)
    cpu.set_reg(14, 0x01001235)
    cpu.set_reg(4, 4)
    cpu.set_reg(5, 0x080E4590)
    cpu.set_reg(7, 2)
    cpu.branch((m.code_base + 0x551A0) | 1)
    uc.mem_write(0x080E4596, b'\x02\x00')
    uc.mem_write(0x08007C3E, b'\x40\x00')
    uc.mem_write(0x08007C3C, b'\x08\x00')
    m.callbacks = NativeCallbacks(m)
    worker = NativeAudioWorker(m)
    # A test-only Thumb consumer clobbers caller registers/flags, clears its
    # RAM request, and returns. Production always executes the loaded firmware.
    program = bytes.fromhex('0249002008807047c046c046') + (0x080E4596).to_bytes(4, 'little')
    uc.mem_write(worker.target & ~1, program)
    return m, worker, info


def finish_guest(m, worker):
    m.cpu.run(100)
    assert m.pending == ('audio_return', 4)
    assert m.cpu.reg(15) == worker.sentinel
    return worker.on_return()


def test_guest_worker_side_effects_survive_exact_cpu_restore(worker_machine):
    m, worker, _ = worker_machine
    before = m.cpu.snapshot()
    assert worker.maybe_start()
    assert not worker.maybe_start()
    assert m.cpu.reg(0) == 4 and m.cpu.reg(14) == worker.sentinel | 1
    assert m.read(0x080E4596, 2) == b'\x02\x00'  # Host did not acknowledge it.
    work = finish_guest(m, worker)
    assert m.read(0x080E4596, 2) == b'\x00\x00'
    assert m.cpu.snapshot() == before
    assert work['origin_task'] == 8 and work['mask'] == 2
    assert worker.active is None and worker.completed == 1
    assert m.milestones['native_audio_worker']
    assert worker.snapshot()['completed'] == 1


def test_suspended_outer_callback_context_is_untouched(worker_machine):
    m, worker, _ = worker_machine
    # Represents a tick suspended on a different original task. The deferred
    # worker must neither overwrite nor restore that outer callback context.
    m.callbacks.active = dict(kind='tick', origin_task=4, origin_tcb=0x08000600,
                              origin_sp=0x08026308, delta=1, saved_cpu={'marker': 'outer'})
    m.callbacks._saved_context = m.cpu.save()
    outer = deepcopy(m.callbacks.active)
    outer_context = m.callbacks._saved_context
    before = m.cpu.snapshot()
    assert worker.maybe_start()
    finish_guest(m, worker)
    assert m.callbacks.active == outer
    assert m.callbacks._saved_context is outer_context
    assert m.cpu.snapshot() == before


@pytest.mark.parametrize('case', ['disabled', 'wrong_pc', 'arm_state', 'channel', 'descriptor', 'mask',
                                 'extra_request', 'no_request', 'active_channel', 'missing_channel_flag',
                                 'missing_service_flag', 'fiq_masked', 'nested', 'short_stack'])
def test_unproven_or_unsafe_requests_do_not_start(worker_machine, case):
    m, worker, info = worker_machine
    if case == 'disabled': m.config['mmio']['native_audio_worker'] = False
    elif case == 'wrong_pc': m.cpu.branch((m.code_base + 0x551A4) | 1)
    elif case == 'arm_state': m.uc.reg_write(UC_ARM_REG_CPSR, m.cpu.cpsr & ~0x20)
    elif case == 'channel': m.cpu.set_reg(4, 3)
    elif case == 'descriptor': m.cpu.set_reg(5, 0x080E3BF0)
    elif case == 'mask': m.cpu.set_reg(7, 1)
    elif case == 'extra_request': m.uc.mem_write(0x080E4596, b'\x03\x00')
    elif case == 'no_request': m.uc.mem_write(0x080E4596, b'\x00\x00')
    elif case == 'active_channel': m.uc.mem_write(0x08007C48, b'\x10\x00')
    elif case == 'missing_channel_flag': m.uc.mem_write(0x08007C3E, b'\x00\x00')
    elif case == 'missing_service_flag': m.uc.mem_write(0x08007C3C, b'\x00\x00')
    elif case == 'fiq_masked': m.uc.reg_write(UC_ARM_REG_CPSR, m.cpu.cpsr | 0x40)
    elif case == 'nested': m.uc.mem_write(info['scheduler_state'] + 4, b'\x01')
    elif case == 'short_stack': m.cpu.set_reg(13, 0x08030040)
    before = m.cpu.snapshot()
    assert not worker.maybe_start()
    assert worker.active is None and worker._saved_context is None
    assert m.cpu.snapshot() == before


@pytest.mark.parametrize('failure', ['wrong_pc', 'wrong_task', 'wrong_sp', 'uncleared'])
def test_failed_completion_keeps_interrupted_context(worker_machine, failure):
    m, worker, info = worker_machine
    assert worker.maybe_start()
    saved = worker._saved_context
    m.cpu.run(100)
    if failure == 'wrong_pc': m.cpu.branch(worker.sentinel - 4)
    elif failure == 'wrong_task': info['tcb'] += 4
    elif failure == 'wrong_sp': m.cpu.set_reg(13, m.cpu.reg(13) - 4)
    elif failure == 'uncleared': m.uc.mem_write(0x080E4596, b'\x02\x00')
    with pytest.raises(Trap): worker.on_return()
    assert worker.active is not None and worker._saved_context is saved
    assert worker.completed == 0


def test_unexpected_sentinel_is_a_diagnostic_trap(worker_machine):
    m, worker, _ = worker_machine
    m.cpu.branch(worker.sentinel | 1)
    m.cpu.run(1)
    assert m.pending[0] == 'trap'
    with pytest.raises(Trap, match='without a saved context'):
        worker.on_return()

def test_original_firmware_inactive_stop_worker_reaches_nonblank_screen(tmp_path, monkeypatch):
    """Use an external firmware oracle; never embed bytes or require one hash."""
    import os
    from pathlib import Path
    from unicorn import UC_HOOK_CODE
    from w5200.machine import Machine
    from w5200.trace import Trace
    firmware = os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    assert Path(firmware).is_file()
    config = load_config()
    config['nvram'].update(fresh=True, path=None, read_only=False)
    config['scheduler']['quantum'] = 100000
    config['timer']['quanta_per_tick'] = 1
    # Pause at the actual request first so the regression can prove that guest
    # execution, rather than a host write, supplies its acknowledgement.
    config['mmio']['native_audio_worker'] = False
    trace = Trace(tmp_path, 'assertion,lcd,mmio')
    machine = Machine(firmware, config, trace)
    worker = next((value for value in vars(machine).values()
                   if isinstance(value, NativeAudioWorker)), None) or NativeAudioWorker(machine)
    observed_wait = []

    def stop_at_request(uc, address, size, user):
        if (machine.cpu.reg(4), machine.cpu.reg(5), machine.cpu.reg(7)) != (
                worker.CHANNEL, worker.channel_address, worker.STOP_MASK):
            return
        if int.from_bytes(machine.read(worker.channel_address + 6, 2), 'little') & 0x1FF != 2:
            return
        if machine.callbacks._safe_context() is None:
            return
        observed_wait.append(address)
        machine.pending = ('stop', 'original_audio_request')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop_at_request,
                               begin=min(worker.wait_addresses), end=max(worker.wait_addresses))
    try:
        assert machine.run(400) == 'original_audio_request'
        assert observed_wait
        machine.uc.hook_del(hook)
        hook = None
        before_cpu = machine.cpu.snapshot()
        outer = deepcopy(machine.callbacks.active)
        outer_context = machine.callbacks._saved_context
        before_request = machine.read(worker.channel_address + 6, 2)
        config['mmio']['native_audio_worker'] = True
        assert worker.maybe_start()
        assert machine.read(worker.channel_address + 6, 2) == before_request
        machine.pending = None
        for _ in range(20):
            machine.cpu.run(10000)
            if machine.pending and machine.pending[0] == 'audio_return':
                break
        assert machine.pending == ('audio_return', 4)
        worker.on_return()
        machine.pending = None
        assert not int.from_bytes(machine.read(worker.channel_address + 6, 2), 'little') & 2
        assert machine.cpu.snapshot() == before_cpu
        assert machine.callbacks.active == outer
        assert machine.callbacks._saved_context is outer_context
        assert worker.completed == 1
        machine.run(80)
        assert machine.milestones['scatterload'] and machine.milestones['vectors']
        assert machine.milestones['stateful_rtos'] and machine.milestones['gui_loop']
        assert machine.milestones['nonblank_frame']
        frame = machine.display.frames['main']
        assert frame.image.size == (128, 128)
        assert len(frame.image.getcolors() or []) > 1
        assert machine.callbacks.completed_keys == 0
    finally:
        if hook is not None:
            machine.uc.hook_del(hook)
        trace.close()

@pytest.mark.parametrize('request_mask,active', [(3, False), (2, True), (3, True)])
def test_evidenced_format_two_start_stop_runs_in_guest(worker_machine, request_mask, active):
    m, worker, _ = worker_machine
    m.uc.mem_write(worker.channel_address, b'\x01\x02')
    m.uc.mem_write(worker.channel_address + 604, ((m.code_base + 0x4FEB0) | 1).to_bytes(4, 'little'))
    m.uc.mem_write(worker.channel_address + 6, request_mask.to_bytes(2, 'little'))
    m.uc.mem_write(worker.ACTIVE_CHANNELS, (16 if active else 0).to_bytes(2, 'little'))
    program = bytes.fromhex('034900200880034908807047c046c046') + (worker.channel_address + 6).to_bytes(4, 'little') + worker.ACTIVE_CHANNELS.to_bytes(4, 'little')
    m.uc.mem_write(worker.target & ~1, program)
    before = m.cpu.snapshot()
    assert worker.maybe_start()
    assert m.read(worker.channel_address + 6, 2) == request_mask.to_bytes(2, 'little')
    assert m.read(worker.ACTIVE_CHANNELS, 2) == (16 if active else 0).to_bytes(2, 'little')
    work = finish_guest(m, worker)
    assert m.cpu.snapshot() == before
    assert work['original_request'] == request_mask and work['was_active'] == active
    assert m.read(worker.ACTIVE_CHANNELS, 2) == b'\x00\x00'


@pytest.mark.parametrize('field,value', [('state', 0), ('format', 3), ('callback', 0x01012345)])
def test_combined_request_requires_observed_descriptor(worker_machine, field, value):
    m, worker, _ = worker_machine
    m.uc.mem_write(worker.channel_address, bytes([value if field == 'state' else 1,
                                                value if field == 'format' else 2]))
    pointer = value if field == 'callback' else ((m.code_base + 0x4FEB0) | 1)
    m.uc.mem_write(worker.channel_address + 604, pointer.to_bytes(4, 'little'))
    m.uc.mem_write(worker.channel_address + 6, b'\x03\x00')
    before = m.cpu.snapshot()
    assert not worker.maybe_start()
    assert m.cpu.snapshot() == before
