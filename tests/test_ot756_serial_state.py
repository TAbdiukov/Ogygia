"""Serial transport state/lifecycle fixtures; no native boot or response-byte claim."""
from copy import deepcopy
import json
import struct
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_fifo import BASE, DESCRIPTOR, ROUTINE_RAW, ROUTINE_SIZE, ROUTINE_START
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


STACK, SOURCE, PACKET = 0x29EC, 0x0315F572, b'\x10\x20\x30'


def at(machine, pc):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    machine.cpu.branch(pc | 1)


@pytest.fixture
def pending_transport(firmware, tmp_path):
    """Manually arrange the proven native TX frame, then use real endpoint writes."""
    # This legacy token fixture deliberately excludes the separate ADC endpoint.
    machine = OT756Machine(firmware, OT756Profile(virtual_full_battery=False),
                           output=tmp_path / 'session', fresh=True, read_only=True)
    machine.remap()
    machine.memory.write_code(ROUTINE_START,
        machine.firmware.data[ROUTINE_RAW:ROUTINE_RAW + ROUTINE_SIZE])
    machine.board.requested_clock_mask = 0x10
    machine.cpu.set_reg(4, DESCRIPTOR)
    machine.cpu.set_reg(6, DESCRIPTOR)
    machine.cpu.set_reg(7, 0x060028C0)
    machine.cpu.set_reg(13, STACK)
    machine.write(DESCRIPTOR, struct.pack('<IIIHBB', STACK, 0x03BBA965, 0x03BBA983, 1, 7, 0))
    machine.w32(DESCRIPTOR + 0x20, DESCRIPTOR)
    machine.write(SOURCE, PACKET)
    machine.w32(STACK, SOURCE)
    machine.w32(STACK + 8, len(PACKET))
    serial = machine.board.serial
    at(machine, 0x03B7563C)
    serial.write(BASE, 2, 0x200)
    at(machine, 0x16480)
    serial.write(BASE, 2, 0)
    for index, value in enumerate(PACKET):
        machine.w32(STACK + 0x14, SOURCE + index + 1)
        at(machine, 0x1649E)
        serial.write(BASE + 8, 2, value)
    at(machine, 0x164B4)
    serial.write(BASE, 2, 1)
    serial.validate_state()
    assert serial.phase == 'busy' and serial.transfer_count == 0
    assert serial.pending['data'] == list(PACKET) and serial.rx_tokens == []
    return machine


def live_state(machine):
    return (export_context(machine.cpu.save(), machine.cpu),
            machine.read(SOURCE, len(PACKET)), machine.flash.snapshot(),
            deepcopy(machine.board.serial.summary()))


def test_pending_tx_roundtrip_preserves_causal_completion_without_reply_payload(pending_transport, tmp_path):
    machine = pending_transport
    path = tmp_path / 'pending-serial.ppst'
    before = live_state(machine)
    save_state(machine, path)
    restored = load_state(machine, path)
    serial = restored.board.serial
    assert serial.machine is restored and serial.firmware is restored.firmware
    assert live_state(restored) == before
    serial.advance(0)
    assert live_state(restored) == before
    serial.advance(1)
    assert serial.phase == 'complete' and serial.pending is None
    assert serial.transfer_count == 1 and serial.total_bytes == len(PACKET)
    assert serial.tx_queue == [] and serial.rx_tokens == [None] * len(PACKET)
    assert serial.history[-1]['data'] == list(PACKET)
    serial.validate_state()
    at(restored, 0x164D4)
    assert serial.read(BASE + 4, 2) == len(PACKET)
    at(restored, 0x16486)
    with pytest.raises(Trap, match='RX payload is unknown'):
        serial.read(BASE + 0x14, 1)
    assert serial.rx_tokens == [None] * len(PACKET)
    assert live_state(machine) == before
    assert not restored.flash.path.exists()


@pytest.mark.parametrize('complete', [False, True])
def test_reset_cancels_transport_and_drops_tokens_without_reusing_session_owner(pending_transport, complete):
    original = pending_transport
    if complete:
        original.board.serial.advance(1)
    before = live_state(original)
    reset = original.reset()
    serial = reset.board.serial
    assert serial.machine is reset
    assert serial.phase == 'uninitialized' and not serial.initialized
    assert serial.owner is None and serial.pending is None
    assert serial.tx_queue == serial.rx_tokens == []
    assert (serial.elapsed_ticks, serial.epochs, serial.transfer_count,
            serial.total_bytes, serial.cancelled_transfers) == (0, 0, 0, 0, 0)
    assert reset.board.requested_clock_mask == 0
    serial.advance(1)
    assert serial.transfer_count == 0 and not serial.rx_tokens
    assert live_state(original) == before
    assert not reset.flash.path.exists()


def test_cancelled_tx_state_cannot_complete_after_restore(pending_transport, tmp_path):
    machine = pending_transport
    at(machine, 0x03B7563C)
    machine.board.serial.write(BASE, 2, 0x200)
    assert machine.board.serial.cancelled_transfers == 1
    path = tmp_path / 'cancelled-serial.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    restored.board.serial.advance(1)
    assert restored.board.serial.phase == 'idle'
    assert restored.board.serial.pending is None and restored.board.serial.owner is None
    assert restored.board.serial.transfer_count == 0 and restored.board.serial.total_bytes == 0
    assert restored.board.serial.cancelled_transfers == 1
    assert restored.board.serial.rx_tokens == []


def test_foreign_serial_policy_rejects_before_live_session_or_storage_changes(
        pending_transport, tmp_path, monkeypatch):
    import ot756.serial_fifo as serial_module
    machine = pending_transport
    path = tmp_path / 'old-policy.ppst'
    save_state(machine, path)
    monkeypatch.setattr(serial_module, 'POLICY', serial_module.POLICY + '-incompatible')
    before = live_state(machine)
    with pytest.raises(ValueError, match='different device'):
        load_state(machine, path)
    assert live_state(machine) == before and not machine.flash.path.exists()


def set_item(node, key, value):
    pair = next(pair for pair in node['items'] if pair[0] == key)
    pair[1] = value


@pytest.mark.parametrize('corruption', ['foreign-owner', 'short-owner', 'overdue',
                                      'changed-payload', 'unknown-rx-token', 'clock-off'])
def test_malformed_pending_tx_archive_rejects_before_live_effects(pending_transport, tmp_path, corruption):
    machine = pending_transport
    path = tmp_path / 'valid-serial.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    serial = next(node for node in nodes if node.get('cls') == 'ot756.serial_fifo.SerialFIFO')
    pending = nodes[serial['attrs']['pending']['ref']]
    if corruption == 'foreign-owner':
        board_index = next(i for i, node in enumerate(nodes) if node.get('cls') == 'ot756.board.Board')
        serial['attrs']['machine'] = {'ref': board_index}
    elif corruption == 'short-owner':
        set_item(nodes[serial['attrs']['owner']['ref']], 'count', 1)
        pending_owner = next(value for key, value in pending['items'] if key == 'owner')
        set_item(nodes[pending_owner['ref']], 'count', 1)
    elif corruption == 'overdue':
        serial['attrs']['elapsed_ticks'] = 1
        serial['attrs']['epochs'] = 1
    elif corruption == 'changed-payload':
        data = next(value for key, value in pending['items'] if key == 'data')
        nodes[data['ref']]['items'][-1] = 0x31
    elif corruption == 'unknown-rx-token':
        nodes[serial['attrs']['rx_tokens']['ref']]['items'] = [0x55]
    else:
        board = next(node for node in nodes if node.get('cls') == 'ot756.board.Board')
        board['attrs']['requested_clock_mask'] = 0
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path / 'invalid-serial.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    before = live_state(machine)
    expected = ('Foreign OT756 ADC transport machine' if corruption == 'foreign-owner'
                else 'serial FIFO')
    with pytest.raises(ValueError, match=expected):
        load_state(machine, bad)
    assert live_state(machine) == before and not machine.flash.path.exists()



def test_completed_retired_descriptor_restores_then_finishes_native_cleanup(pending_transport, tmp_path):
    machine = pending_transport
    machine.board.serial.advance(1)
    # Original 164FC clears this word before its 16504 STRH control reset.
    machine.w32(DESCRIPTOR, 0)
    at(machine, 0x16504)
    machine.board.serial.validate_state()
    path = tmp_path / 'retired-serial.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.u32(DESCRIPTOR) == 0
    serial = restored.board.serial
    assert serial.machine is restored and serial.phase == 'complete'
    assert serial.transfer_count == 1 and serial.owner['sp'] == STACK
    serial.write(BASE, 2, 0x200)
    assert serial.phase == 'idle' and serial.owner is None and serial.pending is None
    assert serial.tx_queue == serial.rx_tokens == []
    assert serial.transfer_count == 1 and serial.cancelled_transfers == 0
    serial.validate_state()
    assert machine.board.serial.phase == 'complete'


def test_pending_transfer_cannot_restore_a_retired_descriptor(pending_transport, tmp_path):
    machine = pending_transport
    machine.w32(DESCRIPTOR, 0)
    at(machine, 0x16504)
    with pytest.raises(ValueError, match='serial FIFO'):
        machine.board.serial.validate_state()
    path = tmp_path / 'invalid-retired-pending.ppst'
    save_state(machine, path)
    before = live_state(machine)
    with pytest.raises(ValueError, match='serial FIFO'):
        load_state(machine, path)
    assert live_state(machine) == before
    assert machine.board.serial.phase == 'busy' and machine.board.serial.transfer_count == 0
