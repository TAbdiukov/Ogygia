"""A known post-request MCU word must not arm the opaque-register machinery."""
import struct

from unicorn import UC_HOOK_CODE

from ot208 import dsp_calibration as calibration
from test_ot208_afe_guard_integration import native_machine


def test_native_getter_reads_fresh_mode_through_board_without_an_opaque_gate(native_machine):
    machine, events = native_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independently seeded mode-getter RAM')
    # Request/setup/producer metadata are explicit fixtures. Actual setup and
    # four-store producer execution have their separate native regressions.
    setup = dict(enabled=True, issued=True, phase='complete', sequence_pending=False,
        completed_register_windows=3, unknown_byte_mask=2, unknown_bit_mask=0xE000,
        known_overwrite_bytes=0, read_only_echo_board_validated=True, unknown_range=[0x40001008, 0x4000100A])
    config = dict(firmware_sha256=calibration.UNLOCKED_SHA256, writes=12, expected_writes=12,
        complete=True, parent_writes=18, parent_expected_writes=18, parent_configuration_complete=True,
        runtime_zero_mode_configured=True, runtime_zero_mode_pending_index=0,
        runtime_zero_mode_calls=0, runtime_zero_mode_validated_requests=0)
    words = {calibration.MODE_WORD: 0}
    for offset, value in ((0x38, 0x080EB3FF), (0x80, 0x400018D1), (0xA8, 0x400017B3)):
        machine.write(0x40001000 + offset, struct.pack('<I', value))
    capture = calibration.DSPCalibrationRequestCapture(machine.firmware.data, enabled=True,
        memory_read=machine.diagnostic_memory_read, registers=machine.cpu.reg, setup_snapshot=lambda: setup,
        configuration_snapshot=lambda: config, configuration_words=lambda: dict(words))
    for n, value in {0: 0, 1: calibration.TABLE, 2: 7, 3: 0x50000080, 13: 0x40001000}.items():
        machine.cpu.set_reg(n, value)
    assert capture.write_override(calibration.COMMAND, 2, 7, pc=calibration.REQUEST_PC, sp=0x40001000)
    config.update(runtime_zero_mode_calls=1, runtime_zero_mode_validated_requests=4)
    for destination, source, size in ((calibration.MODE_CALLER, calibration.MODE_CALLER_SOURCE, calibration.MODE_CALLER_SIZE),
                                      (calibration.MODE_VENEER, calibration.MODE_VENEER_SOURCE, 12)):
        offset = source - 0x08000000
        machine.write(destination, machine.firmware.data[offset:offset + size])
    machine.write(0x4000201C, struct.pack('<I', 0x4000182B))
    machine.write(0xB9F6C, b'\x01\0')
    machine.dsp_calibration = capture
    for n, value in {4: 0x5FAA, 6: 0xB9F68, 12: 0x080ED305, 13: 0x40002000}.items():
        machine.cpu.set_reg(n, value)
    machine.cpu.branch(0x080ED3D9)
    def stop(cpu, address, width, user):
        machine.pending = ('stop', 'native_mode_getter_complete')
        cpu.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080ED3F6, end=0x080ED3F6)
    assert machine.run(1, quantum=30) == 'native_mode_getter_complete'
    assert machine.read(0xB9F6C, 2) == b'\0\0'
    assert capture.fresh_mode_reads == 1 and not capture.sequence_pending
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert not [event for _, event, _ in events if event == 'nonessential_opaque_dsp_control']
