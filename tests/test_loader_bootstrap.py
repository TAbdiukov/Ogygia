"""Loader behavior and opt-in original-firmware bootstrap regression."""
import os
import struct
from pathlib import Path
import pytest
from unicorn import UC_HOOK_CODE
from w5200.loader import Firmware
from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace, Trap

BASE = 0x01000000

@pytest.mark.parametrize('extension', ['.bif', '.bin', '.arbitrary'])
def test_raw_image_keeps_every_byte_and_extension_is_opaque(tmp_path, extension):
    data = struct.pack('<I', BASE) + bytes(range(128))
    path = tmp_path / ('image' + extension)
    path.write_bytes(data)
    firmware = Firmware(path)
    assert firmware.base == BASE
    assert firmware.payload_offset == 0
    assert firmware.file_data == data
    assert firmware.data == data

@pytest.mark.parametrize('extension', ['.bif', '.bin', '.arbitrary'])
def test_auto_header_maps_payload_and_explicit_raw_keeps_header(tmp_path, extension):
    payload = bytes(range(256))
    data = struct.pack('<II', BASE, BASE + len(payload)) + payload
    path = tmp_path / ('image' + extension)
    path.write_bytes(data)
    auto = Firmware(path)
    assert auto.base == BASE
    assert auto.payload_offset == 8
    assert auto.file_data == data
    assert auto.data == payload
    assert auto.word(4) == BASE + len(payload)
    raw = Firmware(path, format='raw')
    assert raw.payload_offset == 0
    assert raw.data == data


def test_explicit_bif_rejects_inconsistent_range_header(tmp_path):
    path = tmp_path / 'bad-header.bif'
    path.write_bytes(struct.pack('<II', BASE, BASE + 100) + bytes(99))
    with pytest.raises(ValueError, match='header'):
        Firmware(path, format='bif')


@pytest.mark.skipif(not os.environ.get('W5200_FIRMWARE'), reason='Pass runtime image through W5200_FIRMWARE')
def test_original_firmware_bootstrap_resolves_header_then_reports_next_mmio(tmp_path):
    firmware_path = Path(os.environ['W5200_FIRMWARE'])
    data = firmware_path.read_bytes()
    base, end = struct.unpack_from('<II', data)
    assert end - base == len(data) - 8
    config = load_config()
    config['boot']['format'] = 'auto'
    # Deliberately withdraw the first newly observed register page. This
    # reproduces the discovered boundary even after the live profile models it.
    config['mmio']['pages'] = [page for page in config['mmio']['pages'] if page != 0x8047f000]
    config['scheduler']['quantum'] = 100000
    trace = Trace(tmp_path / 'bootstrap-trace')
    try:
        machine = Machine(firmware_path, config, trace)
        assert machine.firmware.payload_offset == 8
        assert machine.cpu.reg(15) == base + 0x4000
        assert machine.cpu.initial_cpsr != 0xd3
        assert machine.read(0xfe0000, 0x16c) == bytes([config['memory']['poison']]) * 0x16c
        executed = set()
        for target in (0xfec2ac, 0xfec1dc):
            machine.uc.hook_add(UC_HOOK_CODE, lambda cpu,pc,size,user: executed.add(pc), begin=target, end=target)
        with pytest.raises(Trap, match='0x8047fffc'):
            machine.run(max_quanta=50)
        assert executed == {0xfec2ac, 0xfec1dc}
        for milestone in ('firmware_cpsr_write_reached', 'firmware_cpsr', 'svc_stack', 'fiq_stack',
                          'copy_00fe0000', 'copy_00fe4e00', 'copy_08000000', 'copy_08004000',
                          'copy_08007640', 'clear_0801d5a0', 'vectors', 'reset_vector',
                          'scatterload', 'continuation'):
            assert machine.milestones[milestone], milestone
        assert machine.u32(0xfe0000) == 0xea008ffe
        assert machine.u32(0xfe0168) == 0x01057d55
        assert machine.continuation == 0xfe0121
        assert machine.cpu.reg(15) == 0x01280e5a
        assert not any(event['category'] == 'hle' for event in trace.recent)
    finally:
        trace.close()