"""The native main task's second command2 path sleeps and resumes in place."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.machine import OT715Machine
from ot715.power_idle import PowerIdle
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def main_idle(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False, cpu_work_scale='1'))
    machine.cpu.set_reg(4, 0x060028C0)
    machine.cpu.set_reg(5, 0x30)
    machine.cpu.set_reg(6, 3)
    machine.cpu.set_reg(7, 1)
    machine.cpu.set_reg(13, 0x03070F00)
    machine.write(0x03080152, b'\x30')
    try:
        yield machine
    finally:
        machine.power_idle.close()
        machine.factory_fallback.close()


@pytest.mark.parametrize('fiq', [False, True])
def test_external_main_idle_executes_original_store_delay_gate_release_and_successor(main_idle, fiq):
    machine = main_idle
    machine.cpu.branch(0x03C0B209)  # Original gate read, literal, MOVS2, STRH.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    idle = machine.power_idle
    assert idle.sleeping and idle.requests == 1 and idle.resume_pc == 0x03C0B210
    saved = machine.cpu.snapshot()
    assert saved['registers'][15] == PowerIdle.LOOP_RESUME_PC
    assert machine.irq.gate_depth == 1
    machine.irq.write(0x060028B8, 2, 2)
    if fiq:
        machine.irq.write(0x0600284C, 2, 0x20)
    assert machine.run(3, quantum=100) == 'budget_exhausted'
    assert machine.cpu.snapshot() == saved and idle.wakes == 0
    machine.irq.write(0x06002894, 2, 1 << 3)
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.cpu.snapshot() == saved and idle.wakes == 1 and not idle.sleeping
    observed = []

    def first_successor(uc, address, size, data):
        observed.append((machine.cpu.reg(0), machine.cpu.reg(1)))

    def released(uc, address, size, data):
        machine.pending = ('stop', 'native_main_idle_resumed')
        uc.emu_stop()

    machine._code_hook(first_successor, 0x03C0B212)
    machine._code_hook(released, 0x03C0B21A)
    start_counter = machine.timers.counter
    assert machine.run(50, quantum=100) == 'native_main_idle_resumed'
    assert observed == [(2, 0)]
    # The original MOVS r0, #64 calls 03CF107E, which rounds to two
    # free-counter counts. 03CF1048 returns strictly beyond that target.
    # The rational counter now advances several counts per board phase.
    assert machine.timers.counter - start_counter > 2
    assert machine.irq.gate_depth == 0 and machine.irq.pending == 1 << 19
    assert machine.dsp.power_control == 2
    assert machine.read(0x03080152, 1) == b'\x30'
    assert_virtual_nor_views(machine)


def test_external_main_idle_store_at_quantum_end_pauses_only_at_its_successor(main_idle):
    machine = main_idle
    machine.cpu.branch(0x03C0B209)
    assert machine.run(4, quantum=1) == 'budget_exhausted'
    assert machine.power_idle.requested and not machine.power_idle.sleeping
    assert machine.cpu.reg(15) == PowerIdle.LOOP_RESUME_PC
    state = machine.cpu.snapshot()
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.power_idle.sleeping and machine.power_idle.requests == 1
    assert machine.cpu.snapshot() == state


@pytest.mark.parametrize('fault', ['r4', 'r5', 'r6', 'r7', 'cache', 'code', 'literal', 'mode', 'gate'])
def test_external_main_idle_requires_original_path_operands_and_live_code(main_idle, fault):
    machine = main_idle
    machine.cpu.branch(PowerIdle.LOOP_COMMAND_PC | 1)
    machine.cpu.set_reg(0, 2)
    machine.cpu.set_reg(1, 0x06000800)
    machine.irq.gate_depth = 1
    if fault.startswith('r') and len(fault) == 2:
        machine.cpu.set_reg(int(fault[1]), 0)
    elif fault == 'cache':
        machine.write(0x03080152, b'\x20')
    elif fault in ('code', 'literal'):
        address = 0x03C0B1FA if fault == 'code' else 0x03C0B310
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    elif fault == 'mode':
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF0)
    else:
        machine.irq.gate_depth = 0
    before = machine.cpu.snapshot(), machine.power_idle.snapshot(), machine.dsp.snapshot()
    with pytest.raises(Trap, match='power-idle'):
        machine.dsp.write(0x06000800, 2, 2)
    assert (machine.cpu.snapshot(), machine.power_idle.snapshot(), machine.dsp.snapshot()) == before


def test_external_main_idle_hooks_are_removed_on_close(main_idle):
    idle = main_idle.power_idle
    assert idle.hook is not None and idle.loop_hook is not None
    idle.close()
    idle.close()
    assert idle.hook is idle.loop_hook is None
