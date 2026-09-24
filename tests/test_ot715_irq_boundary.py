"""Synthetic native-load regressions; no external firmware is required."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.devices import Devices
from ot715.frame_timer import FrameTimer
from ot715.interrupts import InterruptController
from ot715.irq_boundary import IRQBoundary
from ot715.machine import OT715Machine
from ot715.timers import Timers
from phoneemu.cpu import ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


CODE = 0x1000
RELEASE = IRQBoundary.RELEASE


class GateMachine(OT715Machine):
    # Exercise the production OT adapter around a tiny synthetic bus/program.
    def __init__(self, backend, code, thumb, rn=1, rd=2):
        self.events = []
        CoreMachine.__init__(self, native_hooks=backend, reset_state=ResetState(cpsr=0x13),
                             trace=lambda category, event, **fields:
                             self.events.append((category, event, fields)))
        self.time = 0
        self.irq = InterruptController(trace=self.trace)
        self.irq_boundary = IRQBoundary(self)
        self.timers = Timers(irq=self.irq)
        self.frame_timer = FrameTimer(self.irq)
        self.devices = Devices(self)
        self.devices.route(0x06002800, 0x06002900, self.irq)
        self.map_device(0x06002000, 0x1000, self.devices)
        self.map_region(CODE, 0x1000, 'synthetic native gate load')
        self.write(CODE, code)
        self.thumb, self.rn, self.rd = thumb, rn, rd
        self.restart()

    def restart(self):
        self.pending = None
        self.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
        self.cpu.set_reg(self.rd, 0xDEADBEEF)
        self.cpu.set_reg(self.rn, RELEASE)
        self.cpu.set_reg(3, 0x12345678)
        self.cpu.branch(CODE | self.thumb)

    def prepare_irq(self, depth=1):
        self.irq.write(0x06002890, 2, 1 << 3)
        self.irq.raise_irq(3)
        for _ in range(depth):
            self.irq.read(0x060028C8, 2)
        self.events.clear()


@pytest.fixture(params=['python', 'native'])
def backend(request):
    if request.param == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    return request.param


def program(thumb, rn=1, rd=2):
    opcode = 0x8800 | rn << 3 | rd if thumb else 0xE1D000B0 | rn << 16 | rd << 12
    size = 2 if thumb else 4
    # Distinct successor plus a self branch exposes accidental extra execution.
    suffix = bytes.fromhex('6623fee7' if thumb else '6630a0e3feffffea')
    return opcode.to_bytes(size, 'little') + suffix


@pytest.mark.parametrize('thumb,rn,rd', [
    (False, 1, 2), (False, 0, 0), (False, 12, 14),
    (True, 1, 2), (True, 0, 0), (True, 7, 6),
])
@pytest.mark.parametrize('count', [1, 2, 64])
def test_deferred_load_replays_once_and_preserves_successor_in_cached_blocks(backend, thumb, rn, rd, count):
    code = program(thumb, rn, rd)
    machine = GateMachine(backend, code, thumb, rn, rd)
    size = 2 if thumb else 4
    for repetition in range(3):
        # Reuse the same translated code; never rewrite or flush it between runs.
        machine.restart()
        machine.prepare_irq()
        before = machine.cpu.snapshot()
        reads = machine.devices.reads
        machine._run_cpu(count)
        assert machine.pending == ('irq_gate', 'outermost_gate_release')
        assert machine.cpu.snapshot() == before
        assert machine.irq.gate_depth == 1
        assert machine.devices.reads == reads and machine.events == []
        assert machine.irq_boundary.snapshot()['pending_pc'] == CODE

        machine.irq_boundary.finish()
        expected = {'registers': before['registers'][:], 'cpsr': before['cpsr']}
        expected['registers'][rd] = 0
        expected['registers'][15] = CODE + size
        assert machine.cpu.snapshot() == expected
        assert machine.irq.gate_depth == 0 and machine.devices.reads == reads + 1
        assert machine.irq.pending == 1 << 3  # No source acknowledgement or exception.
        assert machine.cpu.last_exception is None
        assert machine.pending is None and machine.irq_boundary.transaction is None
        assert not machine.irq_boundary.running and not machine.irq_boundary.replaying
        assert machine.irq_boundary.completed == repetition + 1
        assert machine.irq_boundary.requested == repetition + 1
        assert machine.time == machine.quanta == machine.timers.ticks == machine.frame_timer.ticks == 0
        assert [(cat, event) for cat, event, _ in machine.events] == [
            ('irq', 'gate_read'), ('mmio', 'access'), ('irq', 'gate_load_committed')]

        machine._run_cpu(1)
        assert machine.cpu.reg(3) == 0x66 and machine.devices.reads == reads + 1
        assert machine.read(CODE, len(code)) == code


@pytest.mark.parametrize('thumb', [False, True])
@pytest.mark.parametrize('mask,expected_kind', [(0, 'fiq'), (0x40, 'irq'), (0x80, 'fiq')])
def test_boundary_respects_cpu_masks_and_fiq_priority_without_duplicate_entry(backend, thumb, mask, expected_kind):
    machine = GateMachine(backend, program(thumb), thumb)
    machine.prepare_irq()
    machine.irq.write(0x06002810, 2, 0x20)  # Source 4 routes to FIQ.
    machine.irq.write(0x06002890, 2, 1 << 4)
    machine.irq.raise_irq(4)
    machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr | mask)
    original_cpsr = machine.cpu.cpsr
    machine._run_cpu(32)
    machine.irq_boundary.finish()
    successor = CODE + (2 if thumb else 4)
    assert machine._deliver_interrupts()
    assert machine.cpu.last_exception['kind'] == expected_kind
    assert machine.cpu.last_exception['pc'] == successor
    assert machine.cpu.last_exception['lr'] == successor + 4
    assert machine.cpu.last_exception['saved_cpsr'] == original_cpsr
    assert machine.irq.pending == (1 << 3) | (1 << 4)
    assert not machine._deliver_interrupts()
    assert machine.devices.reads == 1


@pytest.mark.parametrize('thumb', [False, True])
@pytest.mark.parametrize('reason', ['no_pending', 'controller_mask', 'cpu_irq_mask', 'cpu_fiq_mask', 'both_cpu_masks'])
def test_ineligible_causes_do_not_defer_native_reads(backend, thumb, reason):
    machine = GateMachine(backend, program(thumb), thumb)
    machine.prepare_irq()
    if reason == 'no_pending':
        machine.irq.clear_irq(3)
    elif reason == 'controller_mask':
        machine.irq.write(0x06002898, 2, 1 << 3)
    else:
        mask = 0xC0 if reason == 'both_cpu_masks' else 0x80
        if reason == 'cpu_fiq_mask':
            machine.irq.write(0x0600280C, 2, 0x20)
            mask = 0x40
        machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr | mask)
    machine._run_cpu(1)
    assert machine.pending is None and machine.irq_boundary.requested == 0
    assert machine.devices.reads == 1 and machine.irq.gate_depth == 0
    assert machine.cpu.reg(2) == 0 and machine.cpu.reg(15) == CODE + (2 if thumb else 4)
    assert not machine._deliver_interrupts()


@pytest.mark.parametrize('thumb', [False, True])
def test_nested_gate_defers_only_the_outermost_load(backend, thumb):
    machine = GateMachine(backend, program(thumb), thumb)
    machine.prepare_irq(depth=2)
    machine._run_cpu(1)
    assert machine.irq.gate_depth == 1 and machine.cpu.reg(2) == 1
    assert machine.devices.reads == 1 and machine.irq_boundary.requested == 0
    machine.restart()
    machine._run_cpu(32)
    assert machine.devices.reads == 1 and machine.irq.gate_depth == 1
    machine.irq_boundary.finish()
    assert machine.devices.reads == 2 and machine.irq.gate_depth == 0


@pytest.mark.parametrize('address,depth', [(RELEASE + 4, 1), (RELEASE + 8, 2), (RELEASE, 0)])
def test_other_registers_and_an_already_open_gate_run_normally(backend, address, depth):
    machine = GateMachine(backend, program(True), True)
    machine.prepare_irq(depth=0 if address == RELEASE else 1)
    machine.cpu.set_reg(1, address)
    machine._run_cpu(1)
    assert machine.pending is None and machine.irq_boundary.requested == 0
    assert machine.devices.reads == 1 and machine.irq.gate_depth == depth
    assert machine.cpu.reg(2) == depth


def test_host_reads_never_create_a_guest_replay(backend):
    machine = GateMachine(backend, program(True), True)
    machine.prepare_irq()
    before = machine.cpu.snapshot()
    assert machine.device_read(machine.devices, RELEASE, 2) == 0
    assert machine.cpu.snapshot() == before
    assert machine.devices.reads == 1 and machine.irq.gate_depth == 0
    assert machine.irq_boundary.requested == 0 and machine.pending is None


@pytest.mark.parametrize('thumb,opcode,base', [
    (True, 0x680A, RELEASE),                  # LDR word.
    (True, 0x780A, RELEASE),                  # LDRB.
    (True, 0x884A, RELEASE - 2),              # Immediate offset 2.
    (True, 0x5A0A, RELEASE),                  # Register-offset LDRH, r0=0.
    (False, 0xE5912000, RELEASE),             # LDR word.
    (False, 0xE5D12000, RELEASE),             # LDRB.
    (False, 0xE1D120B2, RELEASE - 2),          # Immediate offset 2.
    (False, 0xE1F120B0, RELEASE),             # Writeback.
    (False, 0x11D120B0, RELEASE),             # NE condition (currently true).
    (False, 0xE1D1F0B0, RELEASE),             # PC destination.
])
def test_unsupported_eligible_load_stops_before_any_device_side_effect(backend, thumb, opcode, base):
    size = 2 if thumb else 4
    machine = GateMachine(backend, opcode.to_bytes(size, 'little'), thumb)
    machine.prepare_irq()
    machine.cpu.set_reg(0, 0)
    machine.cpu.set_reg(1, base)
    before = machine.cpu.snapshot()
    machine._run_cpu(1)
    assert machine.pending[0] == 'trap'
    assert 'unsupported native load' in machine.pending[1]
    assert machine.cpu.snapshot() == before
    assert machine.devices.reads == 0 and machine.irq.gate_depth == 1
    assert machine.irq_boundary.requested == 0 and machine.events == []


@pytest.mark.parametrize('change', ['register', 'code', 'gate'])
def test_replay_rejects_changed_transaction_without_reading_device(backend, change):
    machine = GateMachine(backend, program(True), True)
    machine.prepare_irq()
    machine._run_cpu(1)
    if change == 'register':
        machine.cpu.set_reg(2, 123)
    elif change == 'code':
        machine.write(CODE, b'\x00\x88')
    else:
        machine.irq.read(RELEASE, 2)
    with pytest.raises(Trap, match='changed before native replay'):
        machine.irq_boundary.finish()
    assert machine.devices.reads == 0 and machine.irq_boundary.completed == 0
