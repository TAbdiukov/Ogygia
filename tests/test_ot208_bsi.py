"""BSI boot context and immediate TX never supply a made-up RF response."""
import os

import pytest

from ot208.bsi import BASE, CONTROL_OFFSETS, EVENT_ENABLE_MASKS, BSIRegisters
from phoneemu.errors import Trap


def test_configured_virtual_cold_boot_inputs_are_exact_retained_words():
    bsi = BSIRegisters(boot_data=0x12345678, boot_aux=0x87654321)
    assert bsi.read(BASE + 8, 4) == 0x12345678
    assert bsi.read(BASE + 0x10, 4) == 0x87654321
    assert bsi.snapshot()['physical_reset_contents'] == 'UNKNOWN'
    assert 'virtual cold-boot inputs' in bsi.snapshot()['policy']


def test_default_zero_is_labelled_as_policy_and_reads_do_not_change_data():
    bsi = BSIRegisters()
    before = bsi.snapshot()
    for _ in range(10):
        assert bsi.read(BASE + 8, 4) == 0
        assert bsi.read(BASE + 0x10, 4) == 0
    assert bsi.snapshot() == before
    assert before['configured_boot_data'] == before['configured_boot_aux'] == 0
    assert before['rf_responses'] == 'unsupported'
    assert 'active transfers unsupported' in before['controls_and_transfers']


def test_native_marker_selects_second_retained_word_without_special_device_behavior():
    bsi = BSIRegisters(boot_data=0xABCD, boot_aux=0x1357)
    native_context = bsi.read(BASE + 8, 4) & 0xFFFF
    if native_context == 0xABCD:
        native_context = bsi.read(BASE + 0x10, 4) & 0xFFFF
    assert native_context == 0x1357
    assert bsi.registers == {8: 0xABCD, 0x10: 0x1357}


@pytest.mark.parametrize('offset', [8, 0x10])
@pytest.mark.parametrize('value', [0, 1, 0xABCD, 0x80000000, 0xFFFFFFFF])
def test_word_store_changes_only_its_selected_latch(offset, value):
    bsi = BSIRegisters(3, 5)
    other = 0x10 if offset == 8 else 8
    previous = bsi.read(BASE + other, 4)
    bsi.write(BASE + offset, 4, value)
    assert bsi.read(BASE + offset, 4) == value
    assert bsi.read(BASE + other, 4) == previous
    assert bsi.snapshot()['configured_boot_data'] == 3
    assert bsi.snapshot()['configured_boot_aux'] == 5


@pytest.mark.parametrize('offset', [8, 0x10])
@pytest.mark.parametrize('width', [1, 2, 8, 0, True, 4.0])
def test_data_registers_preserve_exact_word_accesses(offset, width):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='width'):
        bsi.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + offset, width, 0)


@pytest.mark.parametrize('value', [-1, 0x100000000, True, 0.5, None])
def test_invalid_word_write_cannot_modify_retained_context(value):
    bsi = BSIRegisters(7, 9)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='word'):
        bsi.write(BASE + 8, 4, value)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset,value', [(0x1A0, 0), (0x198, 0), (0x19C, 0),
                                       (0x18, 0), (0x180, 0), (9, 0)])
def test_controls_immediate_transfers_and_unobserved_registers_remain_diagnostic(offset, value):
    bsi = BSIRegisters()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.write(BASE + offset, 4, value)
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.read(BASE + offset, 4)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('argument', ['boot_data', 'boot_aux'])
@pytest.mark.parametrize('value', [-1, 0x100000000, True, None])
def test_boot_context_configuration_requires_unsigned_words(argument, value):
    with pytest.raises(ValueError, match='unsigned word'):
        BSIRegisters(**{argument: value})


def test_relocated_instance_keeps_exact_address_bounds():
    bsi = BSIRegisters(11, 13, base=0x12340000)
    assert bsi.read(0x12340008, 4) == 11
    assert bsi.read(0x12340010, 4) == 13
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.read(BASE + 8, 4)


def test_native_control_reset_and_complete_inactive_initialization_path():
    bsi = BSIRegisters(0xABCD, 0x1357)
    assert bsi.read(BASE, 2) == 0
    native_control = bsi.read(BASE, 2) & 0xFEFF
    bsi.write(BASE, 2, native_control)
    assert len(CONTROL_OFFSETS) == 44
    for offset in sorted(CONTROL_OFFSETS):
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, native_control | 0x100)
    for offset in sorted(CONTROL_OFFSETS):
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, 0xA7)
    bsi.write(BASE + 0x1A4, 2, 44)
    assert bsi.read(BASE, 2) == 0xA7
    assert bsi.read(BASE + 0x1A4, 2) == 44
    assert bsi.registers == {8: 0xABCD, 0x10: 0x1357}
    snapshot = bsi.snapshot()
    expected = {BASE + offset: 20 for offset in CONTROL_OFFSETS}
    assert snapshot['inactive_write_controls'] == snapshot['inactive_active_controls'] == expected
    assert snapshot['rf_responses'] == 'unsupported'


def test_active_buffer_control_selection_never_fills_an_unprogrammed_bank():
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 4, 2)
    bsi.write(BASE + 4, 2, 20)
    assert bsi.read(BASE + 4, 2) == 20
    bsi.write(BASE, 2, 0x100)
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 4, 2)
    bsi.write(BASE + 4, 2, 20)
    assert bsi.read(BASE + 4, 2) == 20
    with pytest.raises(Trap, match='active-buffer data read'):
        bsi.read(BASE + 8, 4)
    with pytest.raises(Trap, match='active-buffer data write'):
        bsi.write(BASE + 8, 4, 1)


@pytest.mark.parametrize('value', [8, 0xAF, 0x1FF, 0x200, -1, True, None])
def test_immediate_transfer_and_unsupported_control_fields_never_succeed(value):
    bsi = BSIRegisters()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='(immediate transfer|reserved)'):
        bsi.write(BASE, 2, value)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset', [4, 0x13C, 0x144, 0x174])
@pytest.mark.parametrize('value', [0, 19, 0x1F, 0x3FF, True, None])
def test_only_observed_reserved_event20_slot_configuration_is_passive(offset, value):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='inactive event20'):
        bsi.write(BASE + offset, 2, value)
    assert bsi.write_controls == bsi.active_controls == {}


@pytest.mark.parametrize('offset', [0, 4, 0x13C, 0x144, 0x174, 0x190, 0x194, 0x1A4])
@pytest.mark.parametrize('width', [1, 4, 8, True])
def test_passive_control_path_preserves_exact_halfword_widths(offset, width):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='width'):
        bsi.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + offset, width, 0)


@pytest.mark.parametrize('value', [0, 28, 43, 45, 0xFFFF, True, None])
def test_unprogrammed_pair_count_and_unobserved_pair_requests_are_diagnostic(value):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 0x1A4, 2)
    with pytest.raises(Trap, match='only native44-slot'):
        bsi.write(BASE + 0x1A4, 2, value)
    assert bsi.pair_count is None


def initialized_bsi(**options):
    bsi = BSIRegisters(**options)
    for control in (0, 0x100):
        bsi.write(BASE, 2, control)
        for offset in CONTROL_OFFSETS:
            bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, 0xA7)
    bsi.write(BASE + 0x1A4, 2, 44)
    return bsi


def stage(bsi, value=0xAB123456):
    bsi.write(BASE, 2, 0x1A7)
    bsi.write(BASE + 4, 2, 0x177F)
    bsi.write(BASE + 8, 4, value)


def test_documented_native_immediate_sequence_captures_exact_digital_bits_without_rf_reply():
    observed = []
    bsi = initialized_bsi(boot_data=0x1357, on_transmit=observed.append)
    stage(bsi)
    assert bsi.snapshot()['transmission_count'] == 0
    bsi.write(BASE, 2, 0xAF)
    assert bsi.read(BASE, 2) == 0xA7  # R/W fields only; IMOD is not a status bit.
    assert bsi.read(BASE + 8, 4) == 0x1357  # Write-buffer boot context is separate.
    assert len(observed) == bsi.transmission_count == 1
    record = bsi.snapshot()['recent_transmissions'][0]
    assert record['sequence'] == 1 and record['slot'] == record['device'] == 0
    assert record['data_word'] == 0xAB123456 and record['wire_value'] == 0x123456
    assert record['bit_length'] == 24 and record['event_id'] == 31
    assert record['bits_msb_first'] == [int(bit) for bit in '000100100011010001010110']
    assert 'STRONG INFERENCE' in record['wire_projection_classification']
    assert record['slot_control_word'] == 0x177F and record['command_word'] == 0xAF
    assert record['clock_divider'] == 8 and record['clock_inverted']
    assert record['chip_select_inverted'] and not record['chip_select_short_pulse']
    assert bsi.snapshot()['rf_responses'] == 'unsupported'
    assert 'atomic digital' in bsi.snapshot()['transmit_timing']
    observed[0]['data_word'] = 0
    record['bits_msb_first'][0] = 1
    assert bsi.snapshot()['recent_transmissions'][0]['data_word'] == 0xAB123456
    assert bsi.snapshot()['recent_transmissions'][0]['bits_msb_first'][0] == 0


def test_retrigger_and_stale_active_data_do_not_authorize_a_transmission():
    bsi = initialized_bsi()
    stage(bsi, 0)
    bsi.write(BASE, 2, 0xAF)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='fresh D0'):
        bsi.write(BASE, 2, 0xAF)
    assert bsi.snapshot() == before
    bsi.write(BASE, 2, 0x1A7)
    bsi.write(BASE + 4, 2, 0x177F)
    with pytest.raises(Trap, match='fresh D0'):
        bsi.write(BASE, 2, 0xAF)
    bsi.write(BASE + 8, 4, 1)
    bsi.write(BASE, 2, 0xAF)
    assert bsi.transmission_count == 2
    assert [record['data_word'] for record in bsi.transmissions] == [0, 1]


@pytest.mark.parametrize('missing', ['pair-count', 'other-active-slot', 'other-immediate-slot', 'data'])
def test_unknown_or_other_active_slots_never_transmit(missing):
    bsi = initialized_bsi()
    stage(bsi)
    if missing == 'pair-count':
        bsi.pair_count = None
    elif missing == 'other-active-slot':
        del bsi.active_controls[0xC]
    elif missing == 'other-immediate-slot':
        bsi.active_controls[0xC] = 0x177F
    else:
        bsi.active_data.clear()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='fresh D0'):
        bsi.write(BASE, 2, 0xAF)
    assert bsi.snapshot() == before


def test_immediate_slot_and_data_require_the_ordered_active_staging_sequence():
    bsi = initialized_bsi()
    with pytest.raises(Trap, match='staging sequence'):
        bsi.write(BASE + 4, 2, 0x177F)
    bsi.write(BASE, 2, 0x1A7)
    with pytest.raises(Trap, match='active-buffer data write'):
        bsi.write(BASE + 8, 4, 0)
    bsi.write(BASE + 4, 2, 0x177F)
    with pytest.raises(Trap, match='active-buffer data write'):
        bsi.write(BASE + 0x10, 4, 0)
    bsi.write(BASE + 8, 4, 0)
    with pytest.raises(Trap, match='active-buffer data read'):
        bsi.read(BASE + 8, 4)
    with pytest.raises(Trap, match='active-buffer data write'):
        bsi.write(BASE + 8, 4, 0)
    bsi.write(BASE, 2, 0xA7)  # Abort rather than transmit.
    with pytest.raises(Trap, match='fresh D0'):
        bsi.write(BASE, 2, 0xAF)
    assert bsi.transmission_count == 0


@pytest.mark.parametrize('value', [0x171F, 0x167F, 0x17FF, 0x977F, 0xFFFF])
def test_other_immediate_formats_or_reserved_patterns_stay_strict(value):
    bsi = initialized_bsi()
    bsi.write(BASE, 2, 0x1A7)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='inactive event20'):
        bsi.write(BASE + 4, 2, value)
    assert bsi.snapshot() == before


def test_receive_ports_never_gain_zero_or_transmit_callback_outputs():
    bsi = initialized_bsi(on_transmit=lambda record: {'fake_reply': 0x1234})
    stage(bsi, 1)
    bsi.write(BASE, 2, 0xAF)
    for offset in (0x198, 0x19C, 0x1A0):
        with pytest.raises(Trap, match='Unknown essential'):
            bsi.read(BASE + offset, 2)
    assert bsi.transmission_count == 1 and bsi.registers == {8: 0, 0x10: 0}


def test_transmission_history_is_bounded_and_observer_sees_every_ordered_word():
    observed = []
    bsi = initialized_bsi(on_transmit=observed.append)
    for value in range(65):
        stage(bsi, value)
        bsi.write(BASE, 2, 0xAF)
    assert len(observed) == bsi.transmission_count == 65
    assert [record['sequence'] for record in observed] == list(range(1, 66))
    assert len(bsi.transmissions) == 64 and bsi.transmissions[0]['sequence'] == 2
    with pytest.raises(ValueError, match='observer'):
        BSIRegisters(on_transmit=1)


def test_external_native_helper_preserves_bus_widths_and_reaches_its_own_delay():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR,
                                   UC_ARM_REG_R0, UC_ARM_REG_R1)
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    bsi, writes = initialized_bsi(), []

    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        bsi.write(address, width, value)

    def stop_at_delay(cpu, address, size, user):
        cpu.emu_stop()

    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_CODE, stop_at_delay, begin=0x081AD7B8, end=0x081AD7B8)
    cpu.reg_write(UC_ARM_REG_SP, 0x40009000)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    cpu.reg_write(UC_ARM_REG_R0, 0x177F)
    cpu.reg_write(UC_ARM_REG_R1, 0x123456)
    cpu.emu_start(0x080E582D, 0x08000000, count=100)
    assert writes == [(0x080E5834, BASE, 2, 0x1A7), (0x080E5838, BASE + 4, 2, 0x177F),
                      (0x080E583C, BASE + 8, 4, 0x123456), (0x080E5840, BASE, 2, 0xAF)]
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x081AD7B8
    assert cpu.reg_read(UC_ARM_REG_R0) == 16
    assert bsi.transmission_count == 1 and bsi.transmissions[0]['wire_value'] == 0x123456


def test_native_post_transmit_enables_retain_fields_without_reset_or_event_results():
    bsi = initialized_bsi()
    for offset in EVENT_ENABLE_MASKS:
        with pytest.raises(Trap, match='no prior native'):
            bsi.read(BASE + offset, 2)
    stage(bsi, 388)
    bsi.write(BASE, 2, 0xAF)
    before = list(bsi.transmissions)
    bsi.write(BASE, 2, 0xA7)
    bsi.write(BASE + 0x190, 2, 0xFFFF)
    bsi.write(BASE + 0x194, 2, 0xF)
    assert bsi.read(BASE + 0x190, 2) == 0xFFFF
    assert bsi.read(BASE + 0x194, 2) == 0xF
    assert bsi.transmission_count == 1 and list(bsi.transmissions) == before
    snapshot = bsi.snapshot()
    assert snapshot['programmed_event_enables'] == {BASE + 0x190: 0xFFFF, BASE + 0x194: 0xF}
    assert 'do not generate events' in snapshot['timed_events']
    # A programmed disable remains disabled: no modeled TDMA validation event
    # silently re-enables it, nor does any enable write trigger an immediate TX.
    bsi.write(BASE + 0x190, 2, 0)
    bsi.write(BASE + 0x194, 2, 0)
    assert bsi.read(BASE + 0x190, 2) == bsi.read(BASE + 0x194, 2) == 0
    assert bsi.transmission_count == 1


@pytest.mark.parametrize(('offset', 'value'), [(0x190, 1), (0x190, 0x8000), (0x190, 0xA55A),
                                              (0x194, 1), (0x194, 8), (0x194, 0xA)])
def test_each_defined_enable_field_is_retained_without_adjacent_register_mutation(offset, value):
    bsi = initialized_bsi()
    bsi.write(BASE + offset, 2, value)
    assert bsi.read(BASE + offset, 2) == value
    assert bsi.event_enables == {offset: value}
    assert bsi.transmission_count == 0


@pytest.mark.parametrize(('offset', 'value'), [(0x194, 0x10), (0x194, 0xFFFF), (0x190, 0x10000),
                                              (0x190, -1), (0x194, None), (0x190, True)])
def test_enable_reserved_or_invalid_values_stop_without_mutation(offset, value):
    bsi = initialized_bsi()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='reserved or invalid'):
        bsi.write(BASE + offset, 2, value)
    assert bsi.snapshot() == before


def test_enable_writes_cannot_turn_unknown_or_timed_slots_into_success():
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='unknown or timed'):
        bsi.write(BASE + 0x190, 2, 0xFFFF)
    bsi = initialized_bsi()
    bsi.active_controls[4] = 0  # An imported/unmodeled synchronous event slot.
    with pytest.raises(Trap, match='unknown or timed'):
        bsi.write(BASE + 0x194, 2, 0xF)
    assert bsi.event_enables == {} and bsi.transmission_count == 0


def test_external_native_post_transmit_enable_stores_reach_the_next_peripheral():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size in ((0x08000000, 0x400000), (BASE, 0x1000), (0x80230000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    bsi, writes = initialized_bsi(), []
    stage(bsi, 388)
    bsi.write(BASE, 2, 0xAF)

    def write(cpu, kind, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        if address == 0x80230000:
            raise Trap('Next native BPI operation is outside this BSI slice')
        bsi.write(address, width, value)

    for address in (BASE, 0x80230000):
        cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=address, end=address + 0xFFF)
    cpu.reg_write(UC_ARM_REG_LR, 0x08000001)
    with pytest.raises(Trap, match='Next native BPI'):
        cpu.emu_start(0x080E57F9, 0x08000000, count=100)
    assert writes == [(0x080E57FC, BASE, 2, 0xA7), (0x080E5802, BASE + 0x190, 2, 0xFFFF),
                      (0x080E5806, BASE + 0x194, 2, 0xF), (0x080E580C, 0x80230000, 2, 0xE)]
    assert bsi.event_enables == {0x190: 0xFFFF, 0x194: 0xF}
    assert bsi.transmission_count == 1
