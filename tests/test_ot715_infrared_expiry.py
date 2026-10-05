"""Test-only native Infrared timeout shortening preserves other delta timers."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import struct

import pytest

from test_ot715_factory_resources import firmware  # noqa: F401


spec = importlib.util.spec_from_file_location('ot715_infrared_expiry',
    Path(__file__).resolve().parents[1] / 'scripts' / 'ot715_infrared_expiry.py')
expiry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expiry)


class TimerFixture:
    def __init__(self, firmware):
        self.firmware = SimpleNamespace(data=Path(firmware).read_bytes())
        self.ram, self.code_overrides = bytearray(0x100000), {}
        self.time = 10000
        self.device_transaction = None
        self.irq_boundary = SimpleNamespace(running=False, replaying=False)

    def read(self, address, size):
        if address in self.code_overrides:
            return self.code_overrides[address]
        if 0x03000000 <= address < 0x03100000:
            return bytes(self.ram[address - 0x03000000:address - 0x03000000 + size])
        offset = address - 0x03A00000 if address >= 0x03A00000 else 0x507188 + address
        return self.firmware.data[offset:offset + size]

    def write(self, address, value):
        if not 0x03000000 <= address <= 0x03100000 - len(value):
            raise RuntimeError('Fixture allows timer/RAM writes only')
        self.ram[address - 0x03000000:address - 0x03000000 + len(value)] = value


@pytest.fixture
def timers(firmware):
    machine = TimerFixture(firmware)
    nodes = [expiry.TABLE + index * expiry.STRIDE for index in range(1, 5)]
    period = 255 * 650 // 3 + 1
    packet = 0x0300B000
    for index, (address, delta) in enumerate(zip(nodes, (50, 100, 200, 300))):
        following = nodes[index + 1] if index + 1 < len(nodes) else 0
        row = struct.pack('<5I', period if index == 1 else 1000,
                          delta, following, packet if index == 1 else 0, 0)
        row += struct.pack('<H', 0x100 + index + 1) + bytes(10)
        machine.write(address, row)
    payload = bytearray(24)
    payload[5] = 0x80
    struct.pack_into('<HHIH', payload, 8, 0xFFFE, 0x56, 0x6000, 0x102)
    payload[21] = 0x3E
    machine.write(packet, payload)
    machine.write(expiry.MANAGER + 4, struct.pack('<I', nodes[0]))
    machine.write(expiry.MANAGER + 0x14, struct.pack('<I', 45))
    machine.write(expiry.HANDLE_GLOBAL, struct.pack('<H', 0x102))
    machine.write(expiry.IR_FLAGS, b'\1\1\0\0')
    machine.nodes, machine.packet = nodes, packet
    return machine


def test_shortening_moves_only_armed_ir_timer_and_preserves_other_deadlines(timers):
    # Native B0CE and B7D4 permit unrelated delta timers paired with an
    # absolute timer. The Infrared target itself remains unpaired.
    timers.write(timers.nodes[2] + 0x1B, b'\1')
    before = bytes(timers.ram)
    result = expiry.shorten_infrared_expiry(timers, native_delay=255)
    assert result['original_remaining'] == 145
    assert result['original_period'] == 55251
    assert result['shortened_remaining'] == 1
    assert result['unrelated_deadlines_preserved'] is True
    assert [row['handle'] for row in result['after']] == [0x102, 0x101, 0x103, 0x104]
    assert [row['deadline'] for row in result['after']] == [1, 45, 345, 645]
    assert timers.read(timers.packet, 24) == before[0xB000:0xB018]
    assert timers.read(expiry.MANAGER + 2, 1) == b'\1'
    changed = {index + 0x03000000 for index, values in enumerate(zip(before, timers.ram))
               if values[0] != values[1]}
    allowed = {expiry.MANAGER + 2}
    for address in (expiry.MANAGER + 4, timers.nodes[0] + 4, timers.nodes[0] + 8,
                    timers.nodes[1] + 4, timers.nodes[1] + 8, timers.nodes[2] + 4):
        allowed.update(range(address, address + 4))
    assert changed <= allowed
    assert timers.time == 10000


@pytest.mark.parametrize('mutation', ['handle', 'packet-type', 'packet-event', 'task',
                                     'timer-period', 'repeat', 'callback', 'cycle',
                                     'manager-busy', 'irq-running', 'code', 'delay'])
def test_shortening_rejects_other_operations_without_any_ram_mutation(timers, mutation):
    delay = 255
    if mutation == 'handle':
        timers.write(expiry.HANDLE_GLOBAL, b'\x02\x02')
    elif mutation in ('packet-type', 'packet-event', 'task'):
        address = timers.packet + {'packet-type': 12, 'packet-event': 21, 'task': 10}[mutation]
        timers.write(address, b'\x7f')
    elif mutation in ('timer-period', 'repeat', 'callback', 'cycle'):
        address = timers.nodes[1] + {'timer-period': 0, 'repeat': 25, 'callback': 16,
                                    'cycle': 8}[mutation]
        value = struct.pack('<I', timers.nodes[0]) if mutation == 'cycle' else b'\x01'
        timers.write(address, value)
    elif mutation == 'manager-busy':
        timers.write(expiry.MANAGER + 2, b'\1')
    elif mutation == 'irq-running':
        timers.irq_boundary.running = True
    elif mutation == 'code':
        address, end = expiry.CODE_RANGES[0]
        value = timers.read(address, end - address)
        timers.code_overrides[address] = bytes((value[0] ^ 1,)) + value[1:]
    else:
        delay = 254
    before = bytes(timers.ram)
    with pytest.raises(ValueError):
        expiry.shorten_infrared_expiry(timers, native_delay=delay)
    assert bytes(timers.ram) == before


def test_shortening_can_preserve_a_nonadjacent_predecessor_and_terminal_target(timers):
    # Move the IR message onto the fourth timer; retain preceding unrelated timers.
    old, target = timers.nodes[1], timers.nodes[3]
    row = bytearray(timers.read(target, 32))
    struct.pack_into('<I', row, 0, 55251)
    struct.pack_into('<I', row, 12, timers.packet)
    timers.write(target, row)
    timers.write(old + 12, bytes(4))
    timers.write(expiry.HANDLE_GLOBAL, struct.pack('<H', 0x104))
    timers.write(timers.packet + 16, struct.pack('<H', 0x104))
    result = expiry.shorten_infrared_expiry(timers, native_delay=255, delay_ticks=4)
    assert [row['handle'] for row in result['after']] == [0x104, 0x101, 0x102, 0x103]
    assert [row['deadline'] for row in result['after']] == [4, 45, 145, 345]
