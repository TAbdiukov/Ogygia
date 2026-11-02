"""Strict OT-208 intake and observed bootstrap regressions."""
import json
import hashlib
import os
from pathlib import Path
import struct

import pytest

from phoneemu.errors import Trap
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile, load_profile


def test_unknown_access_stops_with_exact_width(tmp_path):
    # Independent ARM test program: literal load, word load from unknown device.
    image = tmp_path / 'test.img'
    image.write_bytes(struct.pack('<4I', 0xE59F0004, 0xE5901000,
                                  0xEAFFFFFE, 0x80010040))
    machine = OT208Machine(image, OT208Profile(remap=False))
    with pytest.raises(Trap, match=r'0x80010040, width=4'):
        machine.run(1, quantum=10)
    diagnostic = machine.diagnostic('diagnostic_stop')
    assert diagnostic['recent_mmio'][-1] == dict(address=0x80010040,
        width=4, direction='read', value=None, pc=4, task='bootstrap')
    assert machine.cpu.reg(15) == 4


def test_profile_rejects_unknown_and_invalid_settings(tmp_path):
    config = tmp_path / 'profile.json'
    config.write_text(json.dumps({'unknown': 1}))
    with pytest.raises(ValueError, match='Unknown OT-208'):
        load_profile(config)
    for override in ('quantum=0', 'remap=1', 'mode=permissive', 'entry=1'):
        with pytest.raises(ValueError):
            load_profile(overrides=[override])
    assert load_profile(overrides=['entry=0x08000000']).entry == 0x08000000


@pytest.mark.parametrize('change', [dict(variant='original'), dict(mode='strict'),
                                  dict(startup_config=False), dict(dsp_policy='automatic'),
                                  dict(dsp_policy=None)])
def test_dsp_boot_peer_policy_requires_explicit_supported_configuration(change):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first', dsp_policy='boot-peer')
    options.update(change)
    with pytest.raises(ValueError, match='DSP boot-peer|dsp_policy'):
        OT208Profile(**options)


def test_dsp_boot_peer_policy_default_is_strict_and_override_is_explicit():
    assert OT208Profile().dsp_policy == 'strict'
    assert OT208Profile(mode='ui-first').dsp_policy == 'strict'
    profile = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000',
                                     'mode=ui-first', 'dsp_policy=boot-peer'])
    assert profile.dsp_policy == 'boot-peer'


@pytest.mark.parametrize('change', [dict(variant='original'), dict(mode='strict'),
    dict(startup_config=False), dict(analog_revision=-1), dict(analog_revision=0x10000),
    dict(analog_revision=True), dict(analog_revision='0')])
def test_analog_revision_has_no_implicit_value_or_unsupported_profile(change):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first', analog_revision=0x1234)
    options.update(change)
    with pytest.raises(ValueError, match='analog_revision'):
        OT208Profile(**options)


def test_analog_revision_default_is_unknown_and_runtime_override_is_explicit():
    assert OT208Profile().analog_revision is None
    assert load_profile('profiles/ot208-unlocked.toml').analog_revision == 0
    profile = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000',
                                     'mode=ui-first', 'analog_revision=0x1234'])
    assert profile.analog_revision == 0x1234


@pytest.mark.parametrize('change', [dict(variant='original'), dict(mode='strict'),
    dict(dsp_policy='strict'), dict(calibration_policy='automatic'), dict(calibration_policy=True)])
def test_virtual_calibration_failure_requires_explicit_supported_profile(change):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                   dsp_policy='boot-peer', calibration_policy='virtual-failure')
    options.update(change)
    with pytest.raises(ValueError, match='calibration_policy|DSP boot-peer'):
        OT208Profile(**options)


def test_virtual_calibration_failure_is_strict_by_default_and_explicit_in_active_profile():
    assert OT208Profile().calibration_policy == 'strict'
    assert OT208Profile(mode='ui-first').calibration_policy == 'strict'
    assert load_profile('profiles/ot208-unlocked.toml').calibration_policy == 'virtual-failure'
    selected = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000',
        'mode=ui-first', 'dsp_policy=boot-peer', 'calibration_policy=virtual-failure'])
    assert selected.calibration_policy == 'virtual-failure'


@pytest.mark.parametrize('change', [dict(calibration_policy='strict'),
    dict(frame_control_policy='automatic'), dict(frame_control_policy=True)])
def test_virtual_frame_input_requires_explicit_failure_profile(change):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy='virtual-input')
    options.update(change)
    with pytest.raises(ValueError, match='frame_control_policy'):
        OT208Profile(**options)


def test_virtual_frame_input_default_is_strict_and_active_selection_is_explicit():
    assert OT208Profile().frame_control_policy == 'strict'
    assert load_profile('profiles/ot208-unlocked.toml').frame_control_policy == 'virtual-input'
    selected = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000',
        'mode=ui-first', 'dsp_policy=boot-peer', 'calibration_policy=virtual-failure',
        'frame_control_policy=virtual-input'])
    assert selected.frame_control_policy == 'virtual-input'


@pytest.mark.parametrize('change', [dict(adc_policy='automatic'), dict(timers=False),
    dict(frame_control_policy='strict'), dict(adc_voltage_raw=None), dict(adc_temperature_raw=None),
    dict(adc_voltage_raw=-1), dict(adc_temperature_raw=1024), dict(adc_voltage_raw=True)])
def test_virtual_battery_adc_requires_explicit_supported_inputs_and_timing(change):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy='virtual-input',
        adc_policy='virtual-battery', adc_voltage_raw=684, adc_temperature_raw=294)
    options.update(change)
    with pytest.raises(ValueError, match='adc_policy|adc_voltage_raw|adc_temperature_raw'):
        OT208Profile(**options)


def test_virtual_battery_adc_defaults_are_unknown_and_active_inputs_are_explicit():
    strict = OT208Profile()
    assert strict.adc_policy == 'strict' and strict.adc_voltage_raw is None and strict.adc_temperature_raw is None
    active = load_profile('profiles/ot208-unlocked.toml')
    assert (active.adc_policy, active.adc_voltage_raw, active.adc_temperature_raw) == ('virtual-battery', 684, 294)
    disabled = load_profile('profiles/ot208-unlocked.toml', overrides=['adc_policy=strict'])
    assert disabled.adc_policy == 'strict'


def test_real_image_first_strict_blocker():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(Path(value), OT208Profile(remap=False))
    with pytest.raises(Trap, match=r'0x80010040, width=4'):
        machine.run(1, quantum=1000)
    assert machine.cpu.reg(15) == 0xCC
    assert machine.cpu.cpsr & 0xDF == 0xD3


def test_real_image_copies_reset_window_then_hits_next_mmio():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(Path(value), OT208Profile(boot_registers=False))
    with pytest.raises(Trap, match=r'0x80040008.*width=4'):
        machine.run(1, quantum=10000)
    assert machine.cpu.reg(15) == 0x0800017C
    assert machine.board.remap_state == 3
    assert machine.milestones['native_reset_window_copy']
    assert machine.read(0, 0x174) == machine.firmware.data[:0x174]
    assert machine.read(0x08000000, 0x1000) == machine.firmware.data[:0x1000]
    # Firmware has not performed these later initialization writes yet.
    assert machine.read(0x478C, 16) == bytes([0xA5])*16


def test_real_image_native_flash_probe_before_main_scatterload():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(nor_identification=False))
    with pytest.raises(Trap, match=r'0x08000000.*width=2.*value=0xf0'):
        machine.run(1, quantum=100000)
    assert machine.cpu.reg(15) == 0x4000840C
    assert machine.read(0x400083F0, 0x48) == machine.firmware.data[0x282564:0x2825AC]
    assert machine.cpu.cpsr & 0x20  # Copied Thumb code, created by firmware.
    assert machine.security.control == 0xC00
    assert machine.read(0x478C, 16) == bytes([0xA5])*16


def test_real_image_nor_query_does_not_modify_image():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(memory_controller=False))
    with pytest.raises(Trap, match=r'0x80010078, width=4'):
        machine.run(1, quantum=100000)
    assert machine.cpu.reg(15) == 0x081CA446
    assert machine.flash.state == 'ARRAY'
    assert [(r['offset'], r['value']) for r in machine.flash.recent_commands] == [
        (0, 0xF0), (0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0x90), (0, 0xF0)]
    assert machine.read(machine.profile.image_base, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('command,rejected,enabled', [(0xF0, False, True),
    (0xA0, True, True), (0xF0, True, False)])
def test_nor_store_restored_at_stop_boundary(tmp_path, command, rejected, enabled):
    image = bytearray(0x2000)
    struct.pack_into('<5I', image, 0x1000, 0xE59F0008, 0xE3A01000 | command,
                     0xE1C010B0, 0xEAFFFFFE, 0x08000000)
    path = tmp_path / 'independent.img'
    path.write_bytes(image)
    machine = OT208Machine(path, OT208Profile(entry=0x08001000, remap=False))
    machine.flash_bus.enabled = enabled  # Independent bus-state fixture.
    if rejected:
        with pytest.raises(Trap, match='Unsupported OT208 NOR|before the evidenced remap'):
            machine.run(1, quantum=3)
    else:
        assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert machine.read(0x08000000, len(image)) == bytes(image)


def test_real_image_native_memory_and_clock_configuration():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(seed_completion=False))
    with pytest.raises(Trap, match=r'0x80000328, width=2'):
        machine.run(1, quantum=100000)
    assert machine.cpu.reg(15) == 0x08192AC2
    expected = {0x80010000: 0x44C94325, 0x80010008: 0x44C04324,
        0x80010044: 0xEEEEFB80, 0x80010050: 0x03030107,
        0x80000100: 0xC030, 0x80000110: 3, 0x80000118: 0x303,
        0x80000320: 0xB800, 0x80000700: 1}
    assert {a: machine.board.config[a] for a in expected} == expected


def test_real_image_performs_main_bootstrap_and_reaches_board_init():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(board_init=False))
    with pytest.raises(Trap, match=r'0x80500818.*width=2.*value=0x51'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x080DA478
    assert machine.board.seed_state == 'ready'
    assert machine.milestones['native_scatterload_complete']
    assert len([k for k in machine.milestones if k.startswith(('copy_', 'clear_'))]) == 9
    # The size-zero clear at BE4 must not be silently converted to a 0x634 clear.
    assert machine.read(0xBE4, 8) == bytes([0xA5])*8


def test_seed_trigger_order_unknown_widths_and_stall_diagnostic(tmp_path):
    image = tmp_path / 'seed.img'
    image.write_bytes(bytes(0x1000))
    machine = OT208Machine(image, OT208Profile(poll_limit=3))
    board = machine.board
    with pytest.raises(Trap, match='Unknown essential MMIO write'):
        board.write(0x80200218, 2, 1)
    board.write(0x80000328, 2, 1)
    board.write(0x80200220, 2, 0)
    board.write(0x80200218, 2, 1)
    board.write(0x80200218, 2, 1)  # Native later callsite retriggers the same channel.
    assert board.conversions == 2
    assert board.read(0x8020021C, 2) == 2
    assert board.read(0x80200228, 2) == machine.profile.seed_low
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        board.read(0x80200228, 4)
    for _ in range(3):
        assert board.read(0x8020021C, 2) == 2
    with pytest.raises(Trap, match='Poll stalled'):
        board.read(0x8020021C, 2)


def test_real_image_initializes_irq_mapping_and_controller():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(startup_config=False))
    with pytest.raises(Trap, match=r'0x8020022c, width=2'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x0819CFDC
    inverse = bytearray(32)
    for index, logical in enumerate(machine.firmware.data[0x22DBD8:0x22DBF8]):
        inverse[logical] = index
    assert machine.read(0xE5D8, 32) == inverse
    assert inverse[8] == 7 and inverse[10] == 9
    assert machine.interrupts.mask == 0xFFFFFFDF
    assert machine.interrupts.mode == 0x20
    assert machine.interrupts.read(0x80020040, 4) == 0x100


def test_real_image_native_downloads_and_gpio_reach_lcd():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(lcd=False))
    with pytest.raises(Trap, match=r'0x90000050.*width=4'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x082253D4
    for first, source in ((0x6000F000, 0x233770), (0x6800F000, 0x234770)):
        expected = struct.unpack_from('<1023I', machine.firmware.data, source + 4)
        assert tuple(machine.downloads.words[first]) == expected
    assert machine.gpio.read(0x80120150, 2) == 0x5555
    assert machine.gpio.read(0x80120210, 2) == 4


def test_real_image_lcd_controller_setup_and_native_strap_selection():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(advanced_startup=False))
    with pytest.raises(Trap, match=r'0x8016000c.*width=2'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x0818496E
    assert machine.lcd.registers[0x90000014] == 0x8000
    assert machine.lcd.registers[0x90000020] == 1
    assert machine.lcd.transfer_count == 0
    assert machine.instruction_clock() > 100000


def test_real_image_timer_and_watchdog_reach_power_cause_check():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(boot_inputs=False))
    with pytest.raises(Trap, match=r'0x8021005c, width=2'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x080FA1F6
    assert machine.timers.enabled
    assert machine.timers.registers[0x24] == 4
    assert machine.timers.registers[0x14] == 4
    assert machine.board.config[0x80040018] == 0xFFA
    assert machine.board.read(0x80040018, 2) == 0xFFA
    assert machine.board.config[0x80500818] == 0x43
    assert 651 <= machine.profile.seed_low + ((machine.profile.seed_high & 1023) << 16) < 950


def test_real_image_native_power_contact_and_uart_initialization():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(i2c_setup=False))
    with pytest.raises(Trap, match=r'0x80070010.*width=2'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x081264CA
    assert machine.boot_power_contact == 6
    assert machine.keypad.read(0x80110004, 2) == 0xFFBF
    assert machine.keypad.config == 0x200
    assert machine.milestones['native_power_key_map']
    assert machine.external_interrupts.last_mask_command == 0x80
    assert machine.board.conversions == 2
    for channel in machine.uarts.channels:
        assert channel.lcr == 3 and channel.ier == 13
        assert channel.divisor_low == 7
        assert channel.tx_bytes == b''


def test_real_image_i2c_setup_reaches_native_rtc_initialization():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(rtc_calendar=False))
    with pytest.raises(Trap, match=r'0x80210014, width=2'):
        machine.run(100)
    assert machine.cpu.reg(15) == 0x081A71C6
    assert machine.board.config[0x80070010] == 0x20
    assert machine.board.config[0x80070048] == 2


def test_real_image_native_rtc_and_first_logo_transfer_boundary():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(capture_frames=False))
    with pytest.raises(Trap, match='framebuffer transfer handler is not configured'):
        machine.run(1000)
    assert machine.cpu.reg(15) == 0x081A300E
    rtc = machine.rtc.registers
    assert (rtc[0x80210014], rtc[0x80210018], rtc[0x8021001C]) == (0, 0, 0)
    assert (rtc[0x80210020], rtc[0x80210028], rtc[0x8021002C]) == (1, 1, 9)
    assert (rtc[0x80210050], rtc[0x80210054]) == (0xA357, 0x67D2)
    assert machine.lcd.registers[0x90000078] == 0x59CE0
    assert hashlib.sha256(machine.read(0x59CE0, 128*128*2)).hexdigest() == \
        '00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885'


def test_real_image_captures_first_frame_and_stops_after_store():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, stop_at='first_native_frame')
    assert machine.run(1000) == 'first_native_frame'
    assert machine.cpu.reg(15) == 0x081A3010
    assert machine.device_transaction is None
    assert machine.lcd.completed_transfers == 1
    frame = machine.first_frame
    assert (frame.width, frame.height) == (128, 128)
    assert frame.metadata['canvas_sha256'] == \
        '00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885'
    assert machine.drain_frames() == [frame]
    assert not machine.keypad.pressed


def test_real_image_continues_to_diagnostic_security_engine():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(security_engine=False, feature_flags=0))
    with pytest.raises(Trap, match=r'0x801700c8, width=4.*0xfedcba98'):
        machine.run(1000)
    assert machine.display.frame_count == 1
    assert machine.cpu.reg(15) == 0x080D6A14
    assert machine.board.config[0x80150010] == 0x13C
    assert machine.board.config[0x80150014] == 0x7E


def test_real_image_cli_exports_original_frame(tmp_path):
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    from ot208.cli import main
    from PIL import Image
    assert main([value, '--headless', '--stop-at', 'first-frame', '--output', str(tmp_path)]) == 0
    diagnostic = json.loads((tmp_path / 'diagnostic.json').read_text())
    assert diagnostic['result'] == 'first_native_frame'
    frames = Path(diagnostic['frames_directory'])
    assert Image.open(frames / 'first-frame.png').size == (128, 128)
    assert hashlib.sha256((frames / 'first-frame.rgb565').read_bytes()).hexdigest() == \
        '00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885'


def test_real_image_security_state_stops_at_enabled_output():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value)
    with pytest.raises(Trap, match='essential enabled cipher output; algorithm UNKNOWN'):
        machine.run(1000)
    assert machine.cpu.reg(15) == 0x080D6A4C
    assert machine.security.control == 0xC02
    assert machine.security.seed == 0xDBF74290
    assert machine.security.source_writes == 1
    assert machine.security.output_reads == 0
    assert machine.display.frame_count == 1


def test_real_image_explicit_external_security_replay_is_bounded():
    value = os.environ.get('OT208_FIRMWARE')
    replay = os.environ.get('OT208_SE_REPLAY')
    if not value or not replay:
        pytest.skip('OT208_FIRMWARE and explicit OT208_SE_REPLAY are required')
    machine = OT208Machine(value, OT208Profile(mode='ui-first', security_replay=replay, feature_flags=0))
    # The UART zero W1S command is now modeled. This historical feature=0
    # experiment still hits its already-established native feature assertion.
    with pytest.raises(Trap, match=r'Native firmware assertion at 0x081d4108'):
        machine.run(1000)
    assert machine.security.completed_replays == 1
    assert machine.security.replayed_words == 514
    assert machine.security.passthrough_words == 0
    assert hashlib.sha256(machine.read(0x1E5A8, 0x808)).hexdigest() == machine.security.replay.output_sha256
    assert machine.security.snapshot()['compatibility_not_authenticity'] is True


def test_real_prepared_vector_receives_queued_contact_irq_when_cpu_unmasked():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    from unicorn.arm_const import UC_ARM_REG_CPSR
    machine = OT208Machine(value, stop_at='first_native_frame')
    assert machine.run(1000) == 'first_native_frame'
    machine.set_contact(18, True)
    # Controlled exception-entry capability check. Full boot has not unmasked
    # IRQs itself yet; this does not establish native key-task/UI acceptance.
    unmasked = machine.cpu.cpsr & ~0x80
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, unmasked)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.cpu.last_exception['kind'] == 'irq'
    assert machine.cpu.last_exception['saved_cpsr'] == unmasked
    assert machine.cpu.reg(15) == 0x40000D78
    assert machine.interrupts.pending & (1 << 7)
    assert machine.native_key_event_count == 0


def test_native_function_disproves_clear_security_feature_flag():
    value = os.environ.get('OT208_FIRMWARE')
    if not value:
        pytest.skip('OT208_FIRMWARE is not configured')
    machine = OT208Machine(value, OT208Profile(feature_flags=0), stop_at='first_native_frame')
    assert machine.run(1000) == 'first_native_frame'
    # Controlled execution of the original later bootstrap check. No branch,
    # assertion or function return is patched to make this policy pass.
    machine.cpu.branch(0x080D3949)
    with pytest.raises(Trap, match='Native firmware assertion'):
        machine.run(10)
