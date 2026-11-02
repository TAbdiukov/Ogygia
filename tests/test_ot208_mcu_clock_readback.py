"""MCUCLK_CON reads actual prior MCU configuration, never the IDLE comparison."""
import os
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board
from ot208.profile import OT208Profile
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


ADDRESS = 0x80000118


def board(*, clock_setup=True, variant='alnl1-unlocked', registers=None):
    settings = OT208Profile(variant=variant, ram_size=0xA000 if variant == 'alnl1-unlocked' else 0x4000,
        mode='ui-first', clock_setup=clock_setup, startup_config=False, timers=False,
        security_engine=False, interrupts=False, boot_power=False, boot_inputs=False, downloads=False)
    machine = SimpleNamespace(profile=settings, cpu=SimpleNamespace(reg=registers or (lambda n: 0)),
                              trace=lambda *args, **kwargs: None)
    return OT208Board(machine)


def test_no_prior_native_write_is_still_diagnostic_not_the_firmware_expected_word():
    device = board()
    assert ADDRESS not in device.config
    with pytest.raises(Trap, match=r'0x80000118.*width=2'):
        device.read(ADDRESS, 2)
    assert ADDRESS not in device.config


@pytest.mark.parametrize('value', [0, 0x0101, 0x0303, 0x0703])
def test_prior_native_clock_selector_words_read_back_exactly_without_a_speed_or_lock_response(value):
    device = board()
    device.write(ADDRESS, 2, value)
    before = dict(device.config)
    assert device.read(ADDRESS, 2) == value
    assert device.config == before
    assert device.accesses[-1]['width'] == 2 and device.accesses[-1]['value'] == value


@pytest.mark.parametrize('width', [1, 4, 8, True, None])
def test_native_readback_does_not_supply_other_access_widths(width):
    device = board()
    device.write(ADDRESS, 2, 0x0303)
    with pytest.raises(Trap):
        device.read(ADDRESS, width)
    assert device.config[ADDRESS] == 0x0303


@pytest.mark.parametrize('value', [False, None, -1, 0x10000, '0303'])
def test_invalid_retained_metadata_is_not_returned_as_clock_configuration(value):
    device = board()
    device.config[ADDRESS] = value
    with pytest.raises(Trap, match='retained native configuration is invalid'):
        device.read(ADDRESS, 2)
    assert device.config[ADDRESS] == value


@pytest.mark.parametrize('options', [dict(clock_setup=False), dict(variant='original')])
def test_exception_requires_the_unlocked_clock_policy_and_does_not_expand_other_profiles(options):
    device = board(**options)
    device.config[ADDRESS] = 0x0303
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        device.read(ADDRESS, 2)


@pytest.mark.parametrize('value,expected_pc', [(0x0303, 0x40000EC2), (0x0101, 0x40000F14)])
def test_external_native_idle_comparison_consumes_the_written_word_and_keeps_its_branch(value, expected_pc):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x40000000, 0xA000), (0x80000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x40000E74, image[0x27D404:0x27D4E4])
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    device = board(registers=lambda n: cpu.reg_read(ids[n]))
    device.write(ADDRESS, 2, value)
    reads, writes = [], []
    def code(cpu, pc, width, user):
        if pc in (0x40000EC2, 0x40000F14):
            cpu.emu_stop()
    def read(cpu, access, address, width, old, user):
        if address == ADDRESS:
            result = device.read(address, width)
            reads.append((cpu.reg_read(arm.UC_ARM_REG_PC), address, width, result))
            cpu.mem_write(address, struct.pack('<H', result))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, width, data, user: writes.append((address, width, data)))
    cpu.emu_start(0x40000EB9, 0x40000F16, count=10)
    assert reads == [(0x40000EBA, ADDRESS, 2, value)] and not writes
    assert cpu.reg_read(arm.UC_ARM_REG_R0) == value
    assert cpu.reg_read(arm.UC_ARM_REG_R1) == 0x0303
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == expected_pc
