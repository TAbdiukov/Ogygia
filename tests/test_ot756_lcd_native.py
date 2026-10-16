"""Optional original-instruction calibration fixtures, never Home/boot passes.

Original reset supplies native driver/resource initialization. After a passive
post-display-on stop, tests manually enter original cursor/blit routines with
synthetic pixel buffers, an isolated stack and a return sentinel. No graphics
routine is replaced. Physical panel wiring/orientation remain UNKNOWN.
"""
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot756.lcd import DATA_BASE, SELECTOR_BASE
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.memory import MemoryRegion

SENTINEL, STACK, SOURCE = 0x00100000, 0x0003A000, 0x03110000


@pytest.fixture(scope='module')
def calibrated_native_driver(tmp_path_factory):
    configured = os.environ.get('OT756_FIRMWARE')
    if not configured:
        pytest.skip('OT756_FIRMWARE unset; original LCD instruction calibration requires external image')
    firmware = Path(configured)
    assert firmware.is_file(), f'Configured OT756_FIRMWARE does not exist: {firmware}'
    output = tmp_path_factory.mktemp('ot756-lcd-native-fixture')
    capturing, transactions = False, []
    baseline_selected, baseline_samples = None, []
    def trace(category, event, **fields):
        nonlocal baseline_selected
        if category == 'mmio' and event == 'transaction':
            address = fields.get('address', 0)
            if address == SELECTOR_BASE or DATA_BASE <= address < DATA_BASE+0x14000:
                if capturing:
                    assert len(transactions) < 12000, 'native fixture transaction budget exhausted'
                    transactions.append(fields)
                elif fields['operation'] == 'write':
                    if address == SELECTOR_BASE:
                        baseline_selected = fields['value']
                    elif baseline_selected == 0x22:
                        assert len(baseline_samples) < 20480
                        baseline_samples.append(fields['value'] & 0xFFFF)
                        if fields['width'] == 4:
                            baseline_samples.append(fields['value'] >> 16)
                        else:
                            assert fields['width'] == 2
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32),
        output=output, fresh=True, read_only=True, trace=trace)
    observed = []
    def initialized(uc, address, width, data):
        offset = address-0x03000000
        assert machine.read(address, 2) == machine.firmware.data[offset:offset+2]
        # This epilogue also occurs before initial clear. Observe the original
        # post-clear display-on occurrence without modifying native state.
        if (machine.board.lcd.registers.get(7) != 0x37
                or machine.board.lcd.summary()['wire_samples'] != 20480):
            return
        observed.append(machine.context())
        machine.pending = ('stop', 'CONTROLLED_LCD_CALIBRATION_BASELINE')
        uc.emu_stop()
    observer = machine.uc.hook_add(UC_HOOK_CODE, initialized,
                                   begin=0x03B4B532, end=0x03B4B532)
    assert machine.run(10000) == 'CONTROLLED_LCD_CALIBRATION_BASELINE'
    assert len(observed) == 1
    machine.uc.hook_del(observer)
    assert machine.u32(0x55B0) == 0x03BBBC4C
    assert machine.u32(0x0315F670) == 0x02FFDD80
    # The original startup frame is nonuniform; a summary ring containing only
    # its final white pixels cannot stand in for the complete wire stream.
    assert len(baseline_samples) == 20480
    assert machine.board.lcd.gram_pixels == baseline_samples
    assert 0xFFFF in baseline_samples and any(sample != 0xFFFF for sample in baseline_samples)
    assert machine.board.lcd.projection()['available'] is True
    machine.memory.map(MemoryRegion(SENTINEL, 0x1000,
        'isolated native LCD calibration return sentinel', 'rwx', 0))
    returned = []
    def sentinel(uc, address, width, data):
        returned.append(True)
        uc.emu_stop()  # The sentinel executes no guest instruction.
    machine.uc.hook_add(UC_HOOK_CODE, sentinel, begin=SENTINEL, end=SENTINEL)
    def call(entry, *arguments):
        returned.clear()
        machine.pending = None
        machine.cpu.set_reg(13, STACK)
        machine.cpu.set_reg(14, SENTINEL | 1)
        for index, value in enumerate(arguments[:4]):
            machine.cpu.set_reg(index, value)
        for index, value in enumerate(arguments[4:]):
            machine.write(STACK+4*index, struct.pack('<I', value))
        machine.cpu.branch(entry | 1)
        machine.cpu.run(100000)
        assert returned == [True], (hex(entry), machine.context(), machine.pending)
        assert machine.cpu.reg(13) == STACK
        assert machine.cpu.reg(0) == 0
    def begin_capture():
        nonlocal capturing
        transactions.clear()
        capturing = True
    return machine, call, begin_capture, transactions


@pytest.mark.parametrize('x,y,width,height,stride,unaligned,format_flag,words,halves', (
    (0, 0, 128, 160, 128, False, 0, 10240, 0),
    (4, 7, 36, 3, 40, False, 0, 48, 12),
    (4, 13, 36, 2, 40, True, 0, 32, 8),
    (4, 17, 35, 2, 36, False, 0, 32, 6),
    (4, 20, 36, 3, 40, False, 1, 108, 0),
    (4, 25, 35, 2, 36, False, 1, 64, 12),
))
def test_original_blit_fixture_emits_native_source_order_stride_and_virtual_projection(
        calibrated_native_driver, x, y, width, height, stride, unaligned, format_flag, words, halves):
    machine, call, begin_capture, transactions = calibrated_native_driver
    source = SOURCE+(2 if unaligned else 0)
    pixels = []
    for row in range(height):
        for col in range(stride):
            if format_flag:
                pixels.append((((col+row*3) & 63) << 26 | ((row*3+col) & 63) << 20
                               | ((col*7+row) & 63) << 14) if col < width else 0xDEADBEEF)
            else:
                pixels.append((((col+row*3) & 31) << 11 | ((row*3+col) & 63) << 5
                               | ((col*7+row) & 31)) if col < width else 0xDEAD)
    pixels[0], pixels[width-1] = (63 << 26, 63 << 20) if format_flag else (0xF800, 0x07E0)
    pixels[(height-1)*stride], pixels[(height-1)*stride+width-1] = (
        (63 << 14, 0xFFFFC000) if format_flag else (0x001F, 0xFFFF))
    machine.write(source, struct.pack('<'+('I' if format_flag else 'H')*len(pixels), *pixels))
    begin_capture()
    call(0x03B4B536, x, y)
    call(0x03B4B60A, source, width, height, stride, format_flag)
    selected, samples, controls, pixel_transactions = None, [], [], []
    for transaction in transactions:
        assert transaction['operation'] == 'write'
        if transaction['address'] == SELECTOR_BASE:
            selected = transaction['value']
        elif selected == 0x22:
            samples.append(transaction['value'] & 0xFFFF)
            if transaction['width'] == 4:
                samples.append(transaction['value'] >> 16)
            else:
                assert transaction['width'] == 2
            pixel_transactions.append(transaction)
        else:
            controls.append((selected, transaction['value']))
    expected = [pixels[row*stride+col] for row in range(height) for col in range(width)]
    expected_wire = ([sample for value in expected for sample in
                      ((value >> 16) & 0xFF80, (value >> 7) & 0xFF80)] if format_flag else expected)
    assert samples == expected_wire
    entry = 0x1030 | (0x200 if x & 3 == 0 and (x+width-1) & 3 == 3 and width-1 >= 32 else 0)
    if format_flag:
        entry |= 0x8000
    assert controls == [(0x16, (x+width-1) << 8 | x),
                        (0x17, (y+height-1) << 8 | y), (0x21, y << 8 | x), (5, entry)]
    assert sum(transaction['width'] == 4 for transaction in pixel_transactions) == words
    assert sum(transaction['width'] == 2 for transaction in pixel_transactions) == halves
    assert machine.board.lcd.gram_cursor == (x, y)
    for row in range(height):
        begin = (y+row)*128+x
        row_source = pixels[row*stride:row*stride+width]
        projected = [((value >> 26) & 63) << 12 | ((value >> 20) & 63) << 6
                     | ((value >> 14) & 63) for value in row_source] if format_flag else row_source
        assert machine.board.lcd.gram_pixels[begin:begin+width] == projected
        assert machine.board.lcd.gram_formats[begin:begin+width] == [18 if format_flag else 16]*width
    projection = machine.board.lcd.projection()
    assert projection['available'] is True
    assert projection['physical_panel_orientation_and_channel_wiring'] == 'UNKNOWN'
    assert 'virtual policy' in projection['kind']
    assert machine.board.lcd.pending_sample is machine.board.lcd.pending_entry is None
    assert machine.board.configuration[0x06008058] == 3
    machine.board.lcd.validate_state()
