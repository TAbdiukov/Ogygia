import os

import pytest

from ot208.afc import AFCRegisters, BASE
from phoneemu.errors import Trap


def test_documented_resets_and_native_configuration():
    afc = AFCRegisters()
    assert afc.read(BASE, 2) == 0
    assert afc.read(BASE + 0x14, 2) == 255
    afc.write(BASE, 2, 0)
    afc.write(BASE + 0x14, 2, 8125)
    assert afc.read(BASE, 2) == 0
    assert afc.read(BASE + 0x14, 2) == 8125
    assert afc.snapshot()['power_up_period'] == 8125


@pytest.mark.parametrize('period', [0, 1, 254, 255, 256, 8125, 8191])
def test_power_up_period_retains_full_documented_thirteen_bits(period):
    afc = AFCRegisters()
    afc.write(BASE + 0x14, 2, period)
    assert afc.read(BASE + 0x14, 2) == period
    assert afc.read(BASE, 2) == 0


@pytest.mark.parametrize('offset', [0, 4, 8, 0xC, 0x10, 0x14])
@pytest.mark.parametrize('width', [0, 1, 3, 4, 8, None, True, 2.0])
def test_exact_halfword_access_required_without_mutation(offset, width):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='width'):
        afc.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        afc.write(BASE + offset, width, 0)
    assert afc.snapshot() == before


@pytest.mark.parametrize('value', [1, 2, 4, 8, 16, 32, 0x3F, 0x40, 0xFFFF, -1, None, False, 0.0])
def test_control_modes_and_reserved_bits_are_diagnostic(value):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='control'):
        afc.write(BASE, 2, value)
    assert afc.snapshot() == before


@pytest.mark.parametrize('value', [-1, 8192, 0xFFFF, 0x10000, None, True, 255.0])
def test_period_rejects_out_of_range_and_inexact_values(value):
    afc = AFCRegisters()
    afc.write(BASE + 0x14, 2, 8125)
    before = afc.snapshot()
    with pytest.raises(Trap, match='13-bit'):
        afc.write(BASE + 0x14, 2, value)
    assert afc.snapshot() == before


@pytest.mark.parametrize('offset', [1, 2, 6, 0x16, 0x18, 0x100, 0xFFFF])
def test_data_buffers_and_unknown_registers_are_not_zero_or_latches(offset):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='Unknown essential AFC read'):
        afc.read(BASE + offset, 2)
    with pytest.raises(Trap, match='Unknown essential AFC write'):
        afc.write(BASE + offset, 2, 0)
    assert afc.snapshot() == before


@pytest.mark.parametrize('base', [-4, 1, 2, True, None, 0.0, 0xFFFFFFEC, 0x100000000])
def test_invalid_base_is_rejected(base):
    with pytest.raises(ValueError):
        AFCRegisters(base=base)


def test_relocation_and_snapshot_independence():
    afc = AFCRegisters(base=0x4000)
    afc.write(0x4014, 2, 8125)
    snapshot = afc.snapshot()
    snapshot['power_up_period'] = 1
    assert afc.read(0x4014, 2) == 8125
    with pytest.raises(Trap):
        afc.read(BASE, 2)


@pytest.mark.parametrize('value', [0, 1, 0x1234, 0x1FFF])
def test_passive_dat0_retains_digital_field_without_invented_initial_value(value):
    afc = AFCRegisters()
    assert afc.snapshot()['data0_write_buffer'] is None
    with pytest.raises(Trap, match='no prior native'):
        afc.read(BASE + 4, 2)
    afc.write(BASE + 4, 2, value)
    assert afc.read(BASE + 4, 2) == value
    assert afc.snapshot()['data0_write_buffer'] == value
    assert afc.read(BASE, 2) == 0
    assert afc.snapshot()['last_immediate_code'] is None
    assert 'no voltage' in afc.snapshot()['analog_output']


@pytest.mark.parametrize('value', [-1, 0x2000, 0xFFFF, None, True, 1.0])
def test_dat0_rejects_invalid_and_reserved_fields_without_mutation(value):
    afc = AFCRegisters()
    afc.write(BASE + 4, 2, 0x1234)
    before = afc.snapshot()
    with pytest.raises(Trap, match='DAT0 value'):
        afc.write(BASE + 4, 2, value)
    assert afc.snapshot() == before


def test_immediate_mode_requires_a_prior_data_value_and_is_causal():
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='prior native DAT0'):
        afc.write(BASE, 2, 5)
    assert afc.snapshot() == before
    afc.write(BASE + 4, 2, 0)
    assert afc.immediate_code is None
    afc.write(BASE, 2, 5)
    assert afc.read(BASE, 2) == 5 and afc.read(BASE + 4, 2) == 0
    snapshot = afc.snapshot()
    assert snapshot['last_immediate_code'] == 0
    assert snapshot['immediate_requested'] and snapshot['force_power_requested']
    assert snapshot['immediate_requests'] == 1
    assert 'no voltage' in snapshot['analog_output']
    assert 'unmodeled' in snapshot['analog_power_state']


def test_immediate_data_updates_code_and_return_to_timer_mode_retains_only_last_code():
    afc = AFCRegisters()
    afc.write(BASE + 4, 2, 0x1234)
    afc.write(BASE, 2, 5)
    assert afc.immediate_code == 0x1234
    afc.write(BASE + 4, 2, 0x1FFF)
    assert afc.read(BASE + 4, 2) == afc.immediate_code == 0x1FFF
    afc.write(BASE, 2, 0)
    assert afc.read(BASE, 2) == 0
    afc.write(BASE + 4, 2, 0)
    assert afc.data0_write_buffer == 0 and afc.immediate_code == 0x1FFF
    snapshot = afc.snapshot()
    assert not snapshot['immediate_requested'] and not snapshot['force_power_requested']
    assert snapshot['immediate_requests'] == 1
    # No tick/analog result or active-buffer propagation is synthesized.
    assert afc.snapshot() == snapshot


@pytest.mark.parametrize('control', [1, 2, 4, 8, 0x10, 0x20])
def test_dat0_cannot_be_used_with_unmodeled_active_force_or_hold_controls(control):
    afc = AFCRegisters()
    afc.write(BASE + 4, 2, 0)
    # Retained/imported unsupported control cannot bypass the data-mode guard.
    afc.control = control
    with pytest.raises(Trap, match='outside modeled write-buffer modes'):
        afc.read(BASE + 4, 2)
    with pytest.raises(Trap, match='outside modeled write-buffer modes'):
        afc.write(BASE + 4, 2, 1)
    assert afc.data0_write_buffer == 0


def test_external_native_data_and_immediate_request_reach_next_strict_peripheral():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x45000, 0x1000), (0x80000000, 0x1000),
                          (BASE, 0x1000), (0x80230000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    # Explicit synthetic test context: the native AFC source field and PDN
    # register input are zero. These inputs do not establish physical resets.
    cpu.mem_write(0x45A3A, b'\0\0')
    cpu.mem_write(0x80000308, b'\0\0')
    afc, accesses = AFCRegisters(), []

    def write(cpu, kind, address, width, value, user):
        accesses.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        if address == 0x80230000:
            raise Trap('Next native peripheral: BPI operation remains unsupported')
        afc.write(address, width, value)

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80230000, end=0x80230FFF)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.reg_write(UC_ARM_REG_R0, 7)
    with pytest.raises(Trap, match='BPI operation remains unsupported'):
        cpu.emu_start(0x08192769, 0x08000000, count=100)
    assert accesses == [(0x08192778, BASE + 4, 2, 0), (0x0819277C, BASE, 2, 5),
                        (0x0819278A, 0x80230000, 2, 15)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x0819278A
    assert afc.data0_write_buffer == afc.immediate_code == 0 and afc.control == 5


@pytest.mark.parametrize('index', [1, 2, 3])
@pytest.mark.parametrize('value', [0, 1, 0x1004, 0x1FFF])
def test_remaining_write_buffers_require_native_data_and_never_become_analog_results(index, value):
    afc = AFCRegisters()
    address = BASE + 4 * (index + 1)
    assert afc.snapshot()['data_write_buffers'] == [None] * 4
    with pytest.raises(Trap, match='no prior native'):
        afc.read(address, 2)
    afc.write(address, 2, value)
    assert afc.read(address, 2) == value and afc.snapshot()['data_write_buffers'][index] == value
    assert afc.data0_write_buffer is None and afc.immediate_requests == 0 and afc.immediate_code is None


@pytest.mark.parametrize('index', [1, 2, 3])
@pytest.mark.parametrize('value', [-1, 0x2000, 0xFFFF, None, True, 1.0])
def test_additional_buffer_reserved_or_inexact_data_stays_diagnostic(index, value):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match=f'DAT{index} value'):
        afc.write(BASE + 4 * (index + 1), 2, value)
    assert afc.snapshot() == before


@pytest.mark.parametrize('index', [1, 2, 3])
@pytest.mark.parametrize('control', [1, 2, 4, 8, 0x10, 0x20])
def test_other_buffers_do_not_bypass_active_read_write_or_unknown_control_modes(index, control):
    afc = AFCRegisters()
    afc.control = control
    for operation in (lambda: afc.read(BASE + 4 * (index + 1), 2),
                      lambda: afc.write(BASE + 4 * (index + 1), 2, 0)):
        with pytest.raises(Trap, match='outside modeled write-buffer modes'):
            operation()


def test_only_dat0_updates_the_immediate_request_code():
    afc = AFCRegisters()
    afc.write(BASE + 4, 2, 7)
    afc.write(BASE, 2, 5)
    for index in (1, 2, 3):
        afc.write(BASE + 4 * (index + 1), 2, index)
        assert afc.immediate_code == 7 and afc.immediate_requests == 1
    values = afc.snapshot()['data_write_buffers']
    assert values == [7, 1, 2, 3]
    values[1] = 0
    assert afc.read(BASE + 8, 2) == 1


def test_stopped_model_buffer_upgrade_preserves_dat0_and_other_established_fields():
    afc = AFCRegisters()
    afc.write(BASE + 4, 2, 0x1004)
    afc.write(BASE, 2, 5)
    for index in (1, 2, 3):
        delattr(afc, f'data{index}_write_buffer')
    afc.initialize_data_buffers()
    assert afc.snapshot()['data_write_buffers'] == [0x1004, None, None, None]
    assert afc.control == 5 and afc.immediate_code == 0x1004
    afc.write(BASE + 8, 2, 5)
    afc.initialize_data_buffers()
    assert afc.read(BASE + 8, 2) == 5


def test_external_native_frame_fragment_programs_all_four_write_buffers_without_output_event():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    import struct
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x40000000, 0xA000), (0xBB000, 0x1000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    # Runtime SRAM354E is a byte-for-byte copy of external ROM827FADE.
    # Include the original PC-relative literal pool through3764.
    cpu.mem_write(0x4000354E, image[0x27FADE:0x27FCF8])
    values = (0, 0x1004, 0x1004, 0, 0x1FFF)
    cpu.mem_write(0xBB54E, struct.pack('<5H', *values))
    afc, stores = AFCRegisters(), []
    def write(cpu, kind, address, width, value, user):
        stores.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        afc.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x4000354F, 0x40003566, count=30)
    assert stores == [(pc, BASE + offset, 2, value) for pc, offset, value in
        zip((0x40003554, 0x40003558, 0x4000355C, 0x40003560, 0x40003564), range(0, 0x14, 4), values)]
    assert afc.snapshot()['data_write_buffers'] == list(values[1:])
    assert afc.immediate_requests == 0 and afc.immediate_code is None and afc.control == 0
