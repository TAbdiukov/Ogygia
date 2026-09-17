"""The observed 0810 bit-zero RMW has no invented ready/status semantics."""
import pytest

from ot715.system import SystemControl
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


def guarded_system(value=0, *, pc=SystemControl.MISC_RMW_PC, state='Thumb'):
    signatures = dict(SystemControl.MISC_RMW_SIGNATURES)
    return SystemControl(misc_control_reset=value,
                         context=lambda: dict(pc=pc, state=state),
                         code_reader=lambda address, size: signatures[address][:size])


def test_strict_initial_value_is_unknown_but_real_writes_establish_readback():
    system = SystemControl()
    with pytest.raises(Trap, match='initial value is unknown'):
        system.read(system.MISC_CONTROL, 2)
    for value in (0xA5A4, 0xA5A5, 0xFFFF, 0):
        system.write(system.MISC_CONTROL, 2, value)
        assert system.read(system.MISC_CONTROL, 2) == value
    assert system.snapshot()['misc_written'] is True


def test_virtual_reset_is_confined_to_original_rmw_until_a_guest_write():
    system = guarded_system(0)
    assert system.read(system.MISC_CONTROL, 2) == 0
    assert system.read(system.MISC_CONTROL, 2) == 0
    assert not system.misc_written
    system.context = lambda: dict(pc=0x03C1FBFC, state='Thumb')
    with pytest.raises(Trap, match='original bit-zero RMW'):
        system.read(system.MISC_CONTROL, 2)
    system.write(system.MISC_CONTROL, 2, 1)
    assert system.read(system.MISC_CONTROL, 2) == 1


@pytest.mark.parametrize('pc,state', [(0, 'Thumb'), (0x03C1FBFA, 'ARM'), (0x0321FBFA, 'Thumb')])
def test_other_initial_consumers_cannot_observe_provisional_unknown_bits(pc, state):
    system = guarded_system(pc=pc, state=state)
    with pytest.raises(Trap, match='original bit-zero RMW'):
        system.read(system.MISC_CONTROL, 2)


def test_missing_or_changed_native_code_cannot_authorize_initial_value():
    system = guarded_system()
    system.code_reader = None
    with pytest.raises(Trap, match='original bit-zero RMW'):
        system.read(system.MISC_CONTROL, 2)
    system.code_reader = lambda address, size: bytes(size)
    with pytest.raises(Trap, match='original bit-zero RMW'):
        system.read(system.MISC_CONTROL, 2)


@pytest.mark.parametrize('value', [-1, 0x10000, True, '0'])
def test_misc_reset_and_writes_require_a_halfword(value):
    with pytest.raises(ValueError, match='misc_control_reset'):
        SystemControl(misc_control_reset=value)
    with pytest.raises(Trap, match='must be a halfword'):
        SystemControl().write(SystemControl.MISC_CONTROL, 2, value)


@pytest.mark.parametrize('address,width', [(0x06000810, 1), (0x06000810, 4), (0x06000811, 1)])
def test_misc_control_does_not_expand_to_other_widths(address, width):
    system = guarded_system()
    with pytest.raises(Trap, match='unsupported read'):
        system.read(address, width)
    with pytest.raises(Trap, match='unsupported write'):
        system.write(address, width, 0)


@pytest.mark.parametrize('initial', [0, 1, 0x8000, 0xA5A4, 0xFFFF])
def test_external_original_rmw_sets_only_bit_zero_and_preserves_upper_configuration(firmware, initial):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion

    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3),
                          native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'test stack', 'rw', 0))
    system = SystemControl(misc_control_reset=initial, code_reader=machine.read,
                           context=lambda: dict(pc=machine.cpu.reg(15),
                                                state='Thumb' if machine.cpu.cpsr & 32 else 'ARM'))
    machine.map_device(0x06000000, 0x1000, system, 'miscellaneous board control')

    def observed(uc, address, size, data):
        machine.pending = ('stop', 'original_rmw_completed')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_CODE, observed, begin=0x03C1FC04, end=0x03C1FC04)
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.branch(0x03C1FBF7)
    assert machine.run(1, quantum=20) == 'original_rmw_completed'
    assert system.read(system.MISC_CONTROL, 2) == initial | 1
    assert system.misc_written and machine.cpu.reg(1) == initial | 1
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data
