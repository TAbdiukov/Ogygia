"""Dynamic clock code preserves actual authored EMI words, not reset guesses."""
import os
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board
from ot208.profile import OT208Profile
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


PORTS = (0x80010000, 0x80010008)


def board(*, memory_controller=True, variant='alnl1-unlocked', remap_state=3, registers=None):
    settings = OT208Profile(variant=variant, ram_size=0xA000 if variant == 'alnl1-unlocked' else 0x4000,
        mode='ui-first', memory_controller=memory_controller, clock_setup=True, startup_config=False,
        timers=False, security_engine=False, interrupts=False, boot_power=False, boot_inputs=False, downloads=False)
    machine = SimpleNamespace(profile=settings, cpu=SimpleNamespace(reg=registers or (lambda n: 0)),
                              trace=lambda *args, **kwargs: None)
    result = OT208Board(machine)
    result.remap_state = remap_state
    return result


@pytest.mark.parametrize('address', PORTS)
def test_missing_prior_emi_write_has_no_reset_or_clock_comparison_fallback(address):
    device = board()
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        device.read(address, 4)
    assert address not in device.config


def test_exact_authored_words_are_preserved_independently_without_a_clock_acknowledgement():
    device = board()
    values = (0x44C93F25, 0x44C90025)
    for address, value in zip(PORTS, values):
        device.write(address, 4, value)
    before = dict(device.config)
    assert tuple(device.read(address, 4) for address in PORTS) == values
    assert device.config == before


@pytest.mark.parametrize('width', [1, 2, 8, True, None])
@pytest.mark.parametrize('address', PORTS)
def test_readback_requires_the_actual_word_width(address, width):
    device = board()
    device.write(address, 4, 0x44C93F25)
    with pytest.raises(Trap):
        device.read(address, width)


@pytest.mark.parametrize('value', [False, None, -1, 0x100000000, '44c93f25'])
def test_invalid_retained_configuration_does_not_escape_as_an_emi_word(value):
    device = board()
    device.config[PORTS[0]] = value
    with pytest.raises(Trap, match='retained native configuration is invalid'):
        device.read(PORTS[0], 4)


@pytest.mark.parametrize('options', [dict(memory_controller=False), dict(variant='original'),
                                   dict(remap_state=0), dict(remap_state=1), dict(remap_state=2)])
def test_native_readback_requires_the_explicit_unlocked_postremap_controller(options):
    device = board(**options)
    device.config[PORTS[0]] = 0x44C93F25
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        device.read(PORTS[0], 4)


def test_external_native_mode0_saves_real_emi_words_then_authors_slow_configuration():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x40000000, 0xA000), (0x80000000, 0x1000), (0x80010000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x40001438, image[0x27D9C8:0x27DA64])
    cpu.reg_write(arm.UC_ARM_REG_R0, 0)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(arm.UC_ARM_REG_LR, 0x40002001)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    device = board(registers=lambda n: cpu.reg_read(ids[n]))
    for address, value in zip(PORTS, (0x44C93F25, 0x44C90025)):
        device.write(address, 4, value)
    reads, writes = [], []
    def read(cpu, access, address, width, old, user):
        if address in PORTS:
            value = device.read(address, width)
            reads.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, value))
            cpu.mem_write(address, struct.pack('<I', value))
    def write(cpu, access, address, width, value, user):
        if address in (*PORTS, 0x80000118):
            writes.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, value))
            device.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x40001439, 0x40002000, count=150)
    assert reads == [(0x40001494, PORTS[0], 4, 0x44C93F25), (0x40001498, PORTS[1], 4, 0x44C90025)]
    assert cpu.mem_read(0x40008300, 8) == struct.pack('<2I', 0x44C93F25, 0x44C90025)
    assert writes == [(0x4000149E, 0x80000118, 2, 0),
                      (0x400014A8, PORTS[0], 4, 0x44004203), (0x400014AA, PORTS[1], 4, 0x44004203)]
    assert device.config[0x80000118] == 0
    assert all(device.config[address] == 0x44004203 for address in PORTS)
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == 0
