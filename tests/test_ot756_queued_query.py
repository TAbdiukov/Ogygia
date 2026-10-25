"""Owned native queued queries: synthetic contracts and a separate native path."""
from copy import deepcopy
import json
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_rx_error import BASE, DESCRIPTOR
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_serial_rx_error import e0  # noqa: F401
from test_ot756_serial_f0_error import f0  # noqa: F401
from test_ot756_serial_ea_error import (ea, arrange, at, begin, cleanup, drained,
                                      failed, pending, platform, transmit)  # noqa: F401


RING, HEADER = 0x03168268, 0x03168308
CALLBACK = 0x03B4AC85


def queued_transmit(machine, *, sp=None, control=2):
    """Synthetic native TX endpoint context, including the original restore."""
    serial = machine.board.serial
    sp = (platform(machine)-0xC0 if sp is None else sp)-0x10
    source, data = 0x0315F57B, bytes((0xCE, 0xF0 | control))
    machine.write(sp, bytes(0x30))
    machine.write(source, data)
    machine.w32(sp, source)
    machine.w32(sp+8, 2)
    machine.w32(DESCRIPTOR, sp)
    machine.w32(DESCRIPTOR+0x20, DESCRIPTOR)
    machine.board.requested_clock_mask |= 0x10
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000033)
    for register, value in ((4, DESCRIPTOR), (6, DESCRIPTOR), (7, 0x060028C0), (13, sp)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x16481)
    serial.write(BASE, 2, 0)
    for index, value in enumerate(data):
        machine.w32(sp+0x14, source+index+1)
        machine.cpu.branch(0x1649F)
        serial.write(BASE+8, 2, value)
    machine.cpu.branch(0x164B5)
    serial.write(BASE, 2, 1)
    serial.advance(1)
    machine.w32(DESCRIPTOR, 0)
    machine.cpu.branch(0x16505)
    serial.write(BASE, 2, 0x200)
    # Original B4AC1C restores this command field after the completed TX.
    machine.write(source, bytes((0xCE, 0xE0 | control)))


def arrange_queued(machine, *, tail=7, flag=0x71, sp=None, caller=0x03B3EA9D, control=None):
    """Synthetic common 0x9A frame, optional outer residue, and one ring entry."""
    sp = platform(machine)-0xC0 if sp is None else sp
    control = {0x03B3EA9D: 2, 0x03B4011D: 0}[caller] if control is None else control
    machine.write(sp, bytes(0x110))
    for offset, value in (
            (0xC, 1), (0x10, 1), (0x14, 1), (0x18, sp+0x40), (0x1C, 1), (0x20, 1),
            (0x24, 1), (0x28, sp+0x80), (0x2C, sp+0x98), (0x34, 0x03B4A5B3),
            (0x38, sp+0x50), (0x3C, 0x03B4ABA5), (0x40, 0x03B4ACEA), (0x44, 0x7FF),
            (0x4C, 0x03B4AD7F), (0x50, CALLBACK), (0x54, sp+0x98),
            (0x64, 0x03B415FF), (0x94, caller), (0x98, 0x3FF),
            (0xA4, 0x03B47D4B), (0xA8, 0x12), (0xBC, 0x03B48D33)):
        machine.w32(sp+offset, value)
    machine.write(sp+0x80, bytes([flag]))
    machine.w32(HEADER, (tail+1) % 20)
    machine.w32(HEADER+4, tail)
    machine.write(HEADER+8, b'\0\1')
    machine.w32(RING+8*tail, CALLBACK)
    machine.write(RING+8*tail+4, bytes([control]))
    machine.w32(DESCRIPTOR, sp+4)
    machine.w32(DESCRIPTOR+0x20, DESCRIPTOR)
    machine.w32(DESCRIPTOR+0x24, 0x8000)
    machine.w32(DESCRIPTOR+0x28, 0)
    machine.board.configuration[0x060080AC] = 3
    machine.cpu.set_reg(13, sp)
    at(machine, 0x1632A)
    machine.cpu.set_reg(0, 0)


@pytest.fixture
def queued_query(ea):
    """Actual endpoint history with synthetic original-code/frame ownership."""
    for ordinal in range(12):
        if ordinal == 10:
            transmit(ea, later=True)
        arrange(ea, ordinal)
        cleanup(ea)
    queued_transmit(ea)
    arrange_queued(ea)
    return ea


def protected(machine):
    error = machine.board.serial.receive_error
    sp = (machine.cpu.reg(13) if 0x162D8 <= machine.cpu.reg(15) < 0x16410 else
          error.owner['sp'] if error.owner is not None else
          error.queued_history[-1]['sp'] if error.queued_history else platform(machine)-0xC0)
    return (export_context(machine.cpu.save(), machine.cpu), machine.read(sp, 0x110),
            machine.read(RING, 0xD8), deepcopy(machine.board.serial.summary()),
            machine.flash.snapshot())


@pytest.mark.parametrize('tail,flag', ((0, 0), (7, 0x71), (19, 0xFF)))
def test_queued_error_is_causal_and_preserves_native_ring_and_output_ownership(queued_query, tail, flag):
    machine = queued_query
    arrange_queued(machine, tail=tail, flag=flag)
    sp = machine.cpu.reg(13)
    serial, error = machine.board.serial, machine.board.serial.receive_error
    before = machine.read(sp+0x40, 2), machine.read(sp+0x50, 4), machine.read(sp+0x80, 1), machine.read(sp+0x98, 2), machine.read(RING, 0xAA)
    pending(machine)
    at(machine, 0x16394)
    assert serial.read(BASE+4, 2) == 0
    serial.advance(0)
    assert serial.read(BASE+4, 2) == 0
    serial.advance(1)
    assert serial.read(BASE+4, 2) == 0x801
    assert error.owner['route'] == 'ea-queued-api' and error.owner['job_index'] == 0
    assert error.owner['api_caller'] == 0x03B3EA9D and error.owner['result_pointer'] == sp+0x98
    assert error.owner['flag_before'] == flag
    assert error.owner['queued_ring'] == dict(head=(tail+1) % 20, tail=tail,
        callback=CALLBACK, control=2, full=0, busy=1)
    assert error.owner['tx_proof']['record']['data'] == [0xCE, 0xF2]
    assert machine.read(0x0315F57B, 2) == b'\xCE\xE2'
    at(machine, 0x163BE)
    assert serial.read(BASE+0x14, 1) == 0
    at(machine, 0x163DA)
    assert serial.read(BASE+4, 2) == 0x800
    machine.w32(DESCRIPTOR, 0)
    machine.board.configuration[0x060080AC] = 0x8003
    at(machine, 0x163EE)
    machine.cpu.set_reg(0, 0x200)
    serial.write(BASE, 2, 0x200)
    assert (machine.read(sp+0x40, 2), machine.read(sp+0x50, 4), machine.read(sp+0x80, 1), machine.read(sp+0x98, 2), machine.read(RING, 0xAA)) == before
    assert (error.attempt_count, error.error_count, error.cleanup_count) == (15, 15, 15)
    assert error.owner is error.pending is None and not error.rx_tokens
    assert len(error.history) == 14 and len(error.queued_history) == 1
    assert error.queued_first == error.queued_history[0]
    serial.validate_state()
    arrange_queued(machine, tail=tail, flag=flag)
    before = protected(machine)
    with pytest.raises(Trap, match='TX|ownership'):
        begin(machine)
    assert protected(machine) == before


def test_queued_contract_leaves_unconsumed_padding_and_result_upper_half_unconstrained(queued_query):
    machine = queued_query
    sp = machine.cpu.reg(13)
    machine.write(sp+0x9A, b'\xA5\x5A')
    machine.write(RING+7*8+5, b'XYZ')
    machine.write(HEADER+10, b'\xB6\xC7')
    # Caller-chain residue beyond the common frame is not this API's input.
    for offset in (0xA4, 0xA8, 0xBC, 0xF8):
        machine.w32(sp+offset, 0xCAFEBABE)
    before = machine.read(sp+0x98, 4), machine.read(RING+7*8, 8), machine.read(HEADER, 12)
    cleanup(machine)
    assert (machine.read(sp+0x98, 4), machine.read(RING+7*8, 8), machine.read(HEADER, 12)) == before
    assert all(machine.u32(sp+offset) == 0xCAFEBABE for offset in (0xA4, 0xA8, 0xBC, 0xF8))
    machine.board.serial.validate_state()


@pytest.mark.parametrize('changed', (
    'saved-r5', 'saved-r6', 'caller', 'query-output', 'wrapper', 'counter', 'poll-return',
    'query-word', 'result-pointer', 'outer-return', 'consumer-return', 'result-seed', 'head', 'tail',
    'full', 'busy', 'entry-callback', 'entry-control', 'missing-prefix', 'wrong-prefix-sp',
    'tx-packet', 'live-source', 'tx-stack', 'tx-count', 'tx-unretired', 'extra-tx',
    'mode', 'clock', 'gate', 'descriptor', 'copied-code', 'poll-code', 'enqueue-code',
    'outer-code', 'consumer-code', 'selector-literal'))
def test_queued_admission_rejects_unowned_callers_ring_and_tx_before_guest_changes(queued_query, changed):
    machine = queued_query
    sp = machine.cpu.reg(13)
    serial, error = machine.board.serial, machine.board.serial.receive_error
    offsets = {'saved-r5': (0x28, sp+0x81), 'saved-r6': (0x2C, sp+0x9A),
        'caller': (0x34, 0x03B4A5EB), 'query-output': (0x38, sp+0x54),
        'wrapper': (0x3C, 0x03B4A905), 'counter': (0x44, 0x7FE),
        'poll-return': (0x4C, 0x03B4AD81), 'query-word': (0x50, 0),
        'result-pointer': (0x54, sp+0x9A), 'outer-return': (0x64, 0x03B415FD),
        'consumer-return': (0x94, 0x03B3EA9F)}
    if changed in offsets:
        offset, value = offsets[changed]
        machine.w32(sp+offset, value)
    elif changed == 'result-seed': machine.write(sp+0x98, b'\0\0')
    elif changed == 'head': machine.w32(HEADER, 9)
    elif changed == 'tail': machine.w32(HEADER+4, 20)
    elif changed == 'full': machine.write(HEADER+8, b'\1')
    elif changed == 'busy': machine.write(HEADER+9, b'\0')
    elif changed == 'entry-callback': machine.w32(RING+7*8, CALLBACK+2)
    elif changed == 'entry-control': machine.write(RING+7*8+4, b'\3')
    elif changed == 'missing-prefix':
        error.history.pop()
        error.attempt_count = error.error_count = error.cleanup_count = 13
    elif changed == 'wrong-prefix-sp': error.history[0]['sp'] += 4
    elif changed.startswith('tx-'):
        record = serial.history[-1]
        if changed == 'tx-packet': record['data'][1] = 0xE2
        elif changed == 'tx-stack': record['sp'] += 4
        elif changed == 'tx-count': record['count'] = 2.0
        else: record['cleanup_ticks'] = record['cleanup_epoch'] = None
    elif changed == 'live-source': machine.write(0x0315F57B, b'\xCE\xF2')
    elif changed == 'extra-tx': transmit(machine, later=True); arrange_queued(machine)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'clock': machine.board.requested_clock_mask &= ~0x10
    elif changed == 'gate': machine.board.interrupts.depth = 0
    elif changed == 'descriptor': machine.w32(DESCRIPTOR, sp)
    else:
        address = {'copied-code': 0x1632A, 'poll-code': 0x03B4AD94,
            'enqueue-code': 0x03B4ACC0, 'outer-code': 0x03B415F6,
            'consumer-code': 0x03B3EA98, 'selector-literal': 0x03B86375}[changed]
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    before = protected(machine)
    with pytest.raises(Trap): serial.write(BASE, 2, 0)
    assert protected(machine) == before


@pytest.mark.parametrize('point', ('queue', 'pre-tx', 'pending', 'error', 'drained', 'descriptor-retired', 'cleaned'))
@pytest.mark.parametrize('subsequent', (False, True), ids=('first-job', 'second-job'))
def test_queued_owned_intervals_roundtrip_and_reset_cancels_transport(queued_query, tmp_path, point, subsequent):
    machine = queued_query
    if subsequent:
        sp = machine.cpu.reg(13)-8
        cleanup(machine)
        queued_transmit(machine, sp=sp, control=0)
        arrange_queued(machine, sp=sp, caller=0x03B4011D)
    if point in ('queue', 'pre-tx'): begin(machine)
    elif point == 'pending': pending(machine)
    elif point == 'error': failed(machine)
    elif point in ('drained', 'descriptor-retired'): drained(machine)
    else: cleanup(machine)
    if point == 'pre-tx':
        machine.w32(machine.cpu.reg(13)+0x18, machine.cpu.reg(13)+0x41)
        at(machine, 0x16344)
        machine.cpu.set_reg(3, 0xEA)
    if point == 'descriptor-retired':
        machine.w32(DESCRIPTOR, 0)
        machine.board.configuration[0x060080AC] = 0x8003
    before = protected(machine)
    path = tmp_path/'queued.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    error = restored.board.serial.receive_error
    assert error.cleanup_count == 14+subsequent+(point == 'cleaned')
    if point == 'pending':
        restored.board.serial.advance(1)
        assert error.phase == 'error' and error.rx_tokens == [None]
    reset = restored.reset()
    assert reset.board.serial.receive_error.cleanup_count == 0
    assert reset.board.serial.receive_error.owner is None and not reset.flash.path.exists()


@pytest.mark.parametrize('changed', ('owner-ring', 'owner-flag', 'float-ring', 'float-flag',
    'history-ring', 'history-flag', 'owner-route', 'owner-job', 'pending-time', 'reply',
    'live-ring', 'live-flag', 'live-result'))
def test_queued_malformed_live_state_rejected(queued_query, changed):
    machine = queued_query
    failed(machine)
    error = machine.board.serial.receive_error
    if changed == 'owner-ring': error.owner['queued_ring']['tail'] += 1
    elif changed == 'owner-flag': error.owner['flag_before'] ^= 1
    elif changed == 'float-ring': error.owner['queued_ring']['control'] = 2.0
    elif changed == 'float-flag': error.owner['flag_before'] = 113.0
    elif changed == 'history-ring': error.queued_history[-1]['queued_ring']['callback'] += 2
    elif changed == 'history-flag': error.queued_history[-1]['flag_before'] ^= 1
    elif changed == 'owner-route': error.owner['route'] = 'ea-later-second'
    elif changed == 'owner-job': error.owner['job_index'] = 1
    elif changed == 'pending-time': error.queued_history[-1]['error_epoch'] += 1
    elif changed == 'reply': machine.write(error.owner['buffer']+1, b'\0')
    elif changed == 'live-ring': machine.w32(HEADER+4, 8)
    elif changed == 'live-flag': machine.write(error.owner['sp']+0x80, b'\0')
    else: machine.write(error.owner['sp']+0x98, b'\0\0')
    with pytest.raises(ValueError): machine.board.serial.validate_state()


@pytest.mark.parametrize('changed', ('head', 'busy', 'flag', 'result', 'tx-byte', 'clock'))
def test_pending_queued_event_rechecks_live_ownership_without_writing_guest_data(queued_query, changed):
    machine = queued_query
    pending(machine)
    error = machine.board.serial.receive_error
    sp = error.owner['sp']
    if changed == 'head': machine.w32(HEADER, 9)
    elif changed == 'busy': machine.write(HEADER+9, b'\0')
    elif changed == 'flag': machine.write(sp+0x80, b'\0')
    elif changed == 'result': machine.write(sp+0x98, b'\0\0')
    elif changed == 'tx-byte': error.tx_bytes[0] = 0xE0
    else: machine.board.requested_clock_mask &= ~0x10
    before = machine.read(sp, 0x110), machine.read(RING, 0xD8), deepcopy(error.history)
    with pytest.raises(Trap): machine.board.serial.advance(1)
    assert (machine.read(sp, 0x110), machine.read(RING, 0xD8), error.history) == before
    assert error.phase == 'busy' and error.error_count == error.cleanup_count == 14


@pytest.mark.parametrize('pc,address,width,write,value', (
    (0x1632A, BASE, 1, True, 0), (0x1632A, BASE, 4, True, 0),
    (0x16394, BASE+4, 4, False, 0), (0x163BE, BASE+0x14, 2, False, 0),
    (0x163D0, BASE+0x14, 1, False, 0), (0x16394, BASE+6, 2, False, 0)))
def test_queued_policy_does_not_authorize_payload_reads_or_wider_registers(queued_query, pc, address, width, write, value):
    machine = queued_query
    failed(machine)
    at(machine, pc)
    before = protected(machine)
    with pytest.raises(Trap):
        if write: machine.board.serial.write(address, width, value)
        else: machine.board.serial.read(address, width)
    assert protected(machine) == before


@pytest.mark.parametrize('corruption', ('ring', 'flag', 'float-ring', 'history', 'policy'))
def test_queued_archive_rejects_forged_proof_before_live_adoption(queued_query, tmp_path, corruption):
    machine = queued_query
    pending(machine)
    path = tmp_path/'valid.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    error = next(node for node in nodes if node.get('cls') == 'ot756.serial_rx_error.ReceiveError')
    owner = nodes[error['attrs']['owner']['ref']]
    def item(node, key, value): next(pair for pair in node['items'] if pair[0] == key)[1] = value
    def ref(node, key): return nodes[next(value for name, value in node['items'] if name == key)['ref']]
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    elif corruption == 'flag': item(owner, 'flag_before', True)
    elif corruption in ('ring', 'float-ring'):
        item(ref(owner, 'queued_ring'), 'control', 3 if corruption == 'ring' else 2.0)
    else:
        history = nodes[error['attrs']['history']['ref']]
        record = nodes[history['items'][-1]['ref']]
        item(record, 'ordinal', 12)
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'forged.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_retired_queued_ring_and_frame_can_be_reused_without_reopening_query(queued_query, tmp_path):
    machine = queued_query
    cleanup(machine)
    error = machine.board.serial.receive_error
    captured = deepcopy((list(error.history), list(error.queued_history), error.queued_first))
    sp = platform(machine)-0xC0
    # Explicit synthetic later guest reuse; historical evidence must not freeze RAM.
    machine.write(sp, b'R'*0x110)
    machine.write(RING, b'Q'*0xAA)
    for unused in range(33): transmit(machine, later=True)
    machine.board.serial.validate_state()
    path = tmp_path/'retired.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    error = restored.board.serial.receive_error
    assert (list(error.history), list(error.queued_history), error.queued_first) == captured
    assert restored.board.serial.transfer_count == 36 and len(restored.board.serial.history) == 32
    assert restored.read(RING, 0xAA) == machine.read(RING, 0xAA)
    arrange_queued(restored)
    before = protected(restored)
    with pytest.raises(Trap, match='TX|ownership'): begin(restored)
    assert protected(restored) == before


@pytest.fixture
def second_query(queued_query):
    """Second observed direct caller with new TX and reused native stack."""
    machine = queued_query
    sp = machine.cpu.reg(13)-8
    cleanup(machine)
    queued_transmit(machine, sp=sp, control=0)
    arrange_queued(machine, sp=sp, caller=0x03B4011D, tail=8, flag=0x3E)
    return machine


@pytest.mark.parametrize('caller,sp', ((0x03B4011D, 0x45000), (0x03B3EA9D, 0x47000)))
def test_new_owned_jobs_bind_their_api_frame_and_new_packet_not_previous_platform_delta(queued_query, caller, sp):
    machine = queued_query
    cleanup(machine)
    control = 0 if caller == 0x03B4011D else 2
    queued_transmit(machine, sp=sp, control=control)
    arrange_queued(machine, sp=sp, caller=caller, tail=19, flag=0x80)
    before = machine.read(sp+0x40, 2), machine.read(sp+0x50, 4), machine.read(sp+0x80, 1), machine.read(sp+0x98, 2)
    cleanup(machine)
    error = machine.board.serial.receive_error
    assert error.queued_history[-1]['job_index'] == 1
    assert error.queued_history[-1]['api_caller'] == caller
    assert error.queued_history[-1]['result_pointer'] == sp+0x98
    assert error.queued_history[-1]['queued_ring']['control'] == control
    assert error.queued_history[-1]['tx_proof']['record']['data'] == [0xCE, 0xF0 | control]
    assert machine.read(0x0315F57B, 2) == bytes((0xCE, 0xE0 | control))
    assert (machine.read(sp+0x40, 2), machine.read(sp+0x50, 4), machine.read(sp+0x80, 1), machine.read(sp+0x98, 2)) == before
    assert len(error.history) == 14 and len(error.queued_history) == 2 and error.cleanup_count == 16
    assert error.queued_first == error.queued_history[0] and error.queued_first is not error.queued_history[0]
    machine.board.serial.validate_state()


def test_subsequent_job_consumes_latest_lease_after_unrelated_native_tx(queued_query):
    machine = queued_query
    cleanup(machine)
    transmit(machine, later=True)
    sp = 0x48000
    queued_transmit(machine, sp=sp, control=0)
    arrange_queued(machine, sp=sp, caller=0x03B4011D, tail=3)
    cleanup(machine)
    error = machine.board.serial.receive_error
    assert error.queued_history[-1]['tx_proof']['transfer_count'] == error.queued_first['tx_proof']['transfer_count']+2
    assert error.cleanup_count == 16 and error.queued_history[-1]['job_index'] == 1
    machine.board.serial.validate_state()


@pytest.mark.parametrize('changed', ('caller', 'caller-control', 'result-pointer', 'reused-tx',
    'tx-packet', 'live-restore', 'tx-sp', 'tx-time', 'missing-anchor', 'float-job',
    'frame-template', 'frame-controller'))
def test_subsequent_query_requires_a_new_owned_packet_and_safe_common_frame(second_query, changed):
    machine = second_query
    serial, error, sp = machine.board.serial, machine.board.serial.receive_error, machine.cpu.reg(13)
    if changed == 'caller': machine.w32(sp+0x94, 0x03B4011F)
    elif changed == 'caller-control': machine.w32(sp+0x94, 0x03B3EA9D)
    elif changed == 'result-pointer': machine.w32(sp+0x2C, sp+0x9A)
    elif changed == 'reused-tx':
        serial.history.pop(); serial.transfer_count -= 1; serial.total_bytes -= 2
    elif changed == 'tx-packet': serial.history[-1]['data'][1] = 0xF2
    elif changed == 'live-restore': machine.write(0x0315F57B, b'\xCE\xF0')
    elif changed == 'tx-sp': serial.history[-1]['sp'] += 4
    elif changed == 'tx-time': serial.history[-1]['started_ticks'] = error.queued_first['started_ticks']
    elif changed == 'missing-anchor': error.queued_first = None
    elif changed == 'float-job':
        error.queued_history[0]['job_index'] = 0.0; error.queued_first['job_index'] = 0.0
    else:
        relocated = 0x0315F530 if changed == 'frame-template' else 0x031681F0
        # The otherwise coherent synthetic frame intersects protected ownership
        # RAM; do not fabricate relocated backing/code or repair any overlap.
        arrange_queued(machine, sp=relocated, caller=0x03B4011D, tail=8)
    before = protected(machine)
    with pytest.raises(Trap): begin(machine)
    assert protected(machine) == before


def test_many_queued_jobs_keep_bounded_journals_first_anchor_and_pending_restore(queued_query, tmp_path):
    machine = queued_query
    cleanup(machine)
    error = machine.board.serial.receive_error
    prefix = deepcopy(list(error.history))
    anchor = deepcopy(error.queued_first)
    for index in range(1, 36):
        caller = 0x03B4011D if index & 1 else 0x03B3EA9D
        control, sp = (0 if index & 1 else 2), 0x44000+0x200*(index & 1)
        queued_transmit(machine, sp=sp, control=control)
        arrange_queued(machine, sp=sp, caller=caller, tail=index % 20, flag=index)
        cleanup(machine)
    assert list(error.history) == prefix and error.queued_first == anchor
    assert [record['job_index'] for record in error.queued_history] == list(range(4, 36))
    assert len(machine.board.serial.history) == len(error.queued_history) == 32
    assert (error.attempt_count, error.error_count, error.cleanup_count) == (50, 50, 50)
    assert len(error.summary()['history']) == 46
    machine.write(0x44000, b'R'*0x110)
    machine.write(0x44200, b'Q'*0x110)
    machine.write(RING, b'X'*0xAA)
    machine.board.serial.validate_state()
    # A fresh job remains admissible after both the original TX and queued
    # job journals have evicted early records; the first retired lease anchors it.
    sp = 0x46000
    queued_transmit(machine, sp=sp, control=0)
    arrange_queued(machine, sp=sp, caller=0x03B4011D, tail=16, flag=0xA5)
    pending(machine)
    assert error.owner['job_index'] == 36 and error.queued_first == anchor
    path = tmp_path/'aged-pending-query.ppst'
    before = protected(machine)
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    serial = restored.board.serial
    serial.advance(1)
    at(restored, 0x16394); assert serial.read(BASE+4, 2) == 0x801
    at(restored, 0x163BE); assert serial.read(BASE+0x14, 1) == 0
    restored.w32(DESCRIPTOR, 0); restored.board.configuration[0x060080AC] = 0x8003
    at(restored, 0x163EE); restored.cpu.set_reg(0, 0x200); serial.write(BASE, 2, 0x200)
    error = serial.receive_error
    assert error.cleanup_count == 51 and error.queued_first == anchor
    assert [record['job_index'] for record in error.queued_history] == list(range(5, 37))
    serial.validate_state()
    arrange_queued(restored, sp=sp, caller=0x03B4011D, tail=16)
    before = protected(restored)
    with pytest.raises(Trap, match='TX|ownership'): begin(restored)
    assert protected(restored) == before


@pytest.mark.parametrize('corruption', ('owner-job', 'owner-caller', 'owner-result', 'anchor',
    'anchor-ring', 'journal-job', 'journal-tx', 'float-anchor', 'owner-template'))
def test_repeated_query_archive_rejects_corrupt_owner_journal_and_first_anchor(second_query, tmp_path, corruption):
    machine = second_query
    pending(machine)
    path = tmp_path/'valid-repeat.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json']); nodes = manifest['graph']['nodes']
    error = next(node for node in nodes if node.get('cls') == 'ot756.serial_rx_error.ReceiveError')
    owner = nodes[error['attrs']['owner']['ref']]
    anchor = nodes[error['attrs']['queued_first']['ref']]
    def item(node, key, value): next(pair for pair in node['items'] if pair[0] == key)[1] = value
    def ref(node, key): return nodes[next(value for name, value in node['items'] if name == key)['ref']]
    if corruption == 'owner-job': item(owner, 'job_index', 0)
    elif corruption == 'owner-caller': item(owner, 'api_caller', 0x03B3EA9D)
    elif corruption == 'owner-result': item(owner, 'result_pointer', machine.cpu.reg(13)+0x9A)
    elif corruption == 'owner-template':
        for key, value in (('sp', 0x0315F530), ('buffer', 0x0315F570),
                           ('output', 0x0315F580), ('result_pointer', 0x0315F5C8)):
            item(owner, key, value)
    elif corruption == 'anchor': item(anchor, 'job_index', 1)
    elif corruption == 'anchor-ring': item(ref(anchor, 'queued_ring'), 'control', 0)
    elif corruption == 'float-anchor': item(anchor, 'job_index', 0.0)
    else:
        journal = nodes[error['attrs']['queued_history']['ref']]
        record = nodes[journal['items'][0]['ref']]
        if corruption == 'journal-job': item(record, 'job_index', 1)
        else: item(ref(record, 'tx_proof'), 'transfer_count', 1)
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'forged-repeat.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_original_cf0_queued_queries_execute_both_native_api_returns_and_result_stores(firmware, tmp_path):
    """Natural reset/LCD, manual E0/CF0 entries, then sixteen original queries."""
    # This controlled fallback chain owns the legacy finite serial endpoints.
    machine = OT756Machine(firmware, OT756Profile(virtual_full_battery=False, startup_latch=16, hold_startup_contact=True,
        counter_ticks_per_opportunity=32), output=tmp_path/'native-queued', fresh=True,
        stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    serial = machine.board.serial
    before_tx = serial.transfer_count, serial.total_bytes
    before_nor = machine.flash.snapshot()
    p = 0x3A000
    # All host frame setup occurs before entering the two original caller chains.
    machine.write(p-0xC0, bytes(0x110))
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x40000033)
    for register, value in ((0, p+0x38), (3, 0x44332211), (13, p), (14, 0x03B48D11)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B4A8EF)
    target = [0x03B48D10]
    entries, returns, stores, fallbacks = [], [], [], []
    queued = []
    def observe(uc, address, width, data):
        if address == 0x1632A:
            sp = machine.cpu.reg(13)
            request = machine.read(sp+0x40, 1)[0] if machine.u32(sp+0x34) == 0x03B4A5B3 else 0xF0
            entries.append(dict(sp=sp, request=request, consumer=machine.u32(sp+0x4C),
                                reply=machine.read(sp+(0x39 if request == 0xF0 else 0x41), 1)))
            if machine.u32(sp+0x4C) == 0x03B4AD7F:
                caller = machine.u32(sp+0x94)
                control = 2 if caller == 0x03B3EA9D else 0
                queued.append(dict(sp=sp, flag=machine.read(sp+0x80, 1), reply=machine.read(sp+0x41, 1),
                    head=machine.u32(HEADER), tail=machine.u32(HEADER+4), caller=caller, control=control))
                assert machine.u32(sp+0x50) == CALLBACK
                assert machine.read(sp+0x98, 2) == b'\xFF\3'
                assert machine.read(HEADER+8, 2) == b'\0\1'
                entry = RING+8*queued[-1]['tail']
                assert machine.u32(entry) == CALLBACK and machine.read(entry+4, 1) == bytes([control])
        if address in (0x03B4A5B2, 0x03B4A5EA):
            prior = entries[-1]
            sp = prior['sp']
            assert machine.cpu.reg(0) == 0
            assert machine.read(sp+(0x39 if prior['request'] == 0xF0 else 0x41), 1) == prior['reply']
            assert machine.u32(DESCRIPTOR) == machine.u32(DESCRIPTOR+0x20) == 0
            assert machine.board.configuration[0x060080AC] == 0x8003
            assert not machine.board.requested_clock_mask & 0x10
            if prior['consumer'] == 0x03B39583:
                assert machine.read(sp+0x54, 1) == b'\x60'
            elif prior['consumer'] in (0x03B47D25, 0x03B47D2B):
                assert machine.read(sp+0x50, 1) == b'\x12'
        if address in (0x03B395EE, 0x03B395F0, 0x03B47D18, 0x03B47D42):
            fallbacks.append((address, machine.cpu.reg(1), machine.cpu.reg(2), machine.cpu.reg(4),
                              machine.read(0x031629D5, 1)))
        if address in (0x03B4A5B2, 0x03B4A5EA, 0x03B4ABA4, 0x03B4AD7E,
                       0x03B415FE, 0x03B3EA9C, 0x03B4011C):
            event = (len(queued)-1, address, machine.cpu.reg(0))
            if not returns or returns[-1] != event:
                returns.append(event)
        if address in (0x03B4ADA6, 0x03B4ADC0, 0x03B4ADC2, 0x03B4ADC4, 0x03B4ADCA):
            sp = queued[-1]['sp']
            event = (len(queued)-1, address, machine.read(sp+0x98, 2), machine.read(sp+0x80, 1),
                     machine.u32(HEADER+4), machine.read(HEADER+9, 1))
            # A host stop before an instruction re-observes that same boundary
            # when execution resumes; it is one native store interval.
            if not stores or stores[-1] != event:
                stores.append(event)
        if address == target[0]:
            machine.pending = ('stop', 'CONTROLLED_QUEUED_BOUNDARY')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    assert machine.run(1000, quantum=100) == 'CONTROLLED_QUEUED_BOUNDARY'
    assert machine.read(p+0x38, 1) == b'\0'
    # Enter the common caller once. Both queued API jobs are reached through
    # original CF0 instructions, with no further host frame/output/ring writes.
    for register, value in ((0, 0), (1, 0x12), (13, p), (14, 0x03B48D33)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B47CF1)
    for job, public_return in enumerate((0x03B3EA9C, 0x03B4011C)):
        for pc in (0x03B4ADC0, 0x03B4ADC2, 0x03B4ADC4, 0x03B4ADCA, 0x03B415FE, public_return):
            target[0] = pc
            assert machine.run(10000, quantum=100) == 'CONTROLLED_QUEUED_BOUNDARY'
            assert machine.cpu.reg(15) == pc and len(queued) == job+1
            path = tmp_path/f'native-job{job}-{pc:08x}.ppst'
            before = protected(machine)
            save_state(machine, path)
            restored = load_state(machine, path)
            assert protected(restored) == before and protected(machine) == before
        assert machine.cpu.reg(13) == queued[job]['sp']+0x98
    machine.uc.hook_del(hook)
    assert len(entries) == 16 and [entry['request'] for entry in entries] == [0xE0, 0xF0]+[0xEA]*14
    assert [entry['consumer'] for entry in entries[2:]] == [0x03B39583]*10+[
        0x03B47D25, 0x03B47D2B, 0x03B4AD7F, 0x03B4AD7F]
    assert [query['sp'] for query in queued] == [p-0xC0, p-0xC8]
    assert [query['caller'] for query in queued] == [0x03B3EA9D, 0x03B4011D]
    assert [query['control'] for query in queued] == [2, 0]
    assert all(value == 0 for job, pc, value in returns)
    assert sum(pc == 0x03B4ABA4 for job, pc, value in returns) == 14
    assert sum(pc == 0x03B4AD7E for job, pc, value in returns) == 2
    assert [event[0] for event in fallbacks] == [0x03B395EE, 0x03B395F0, 0x03B47D18, 0x03B47D42]
    assert fallbacks[0][1:3] == (0x031629D5, 1) and fallbacks[1][4] == b'\1'
    assert fallbacks[2][3] == fallbacks[3][3] == 1
    for job, query in enumerate(queued):
        tail = (query['tail']+1) % 20
        assert [event for event in stores if event[0] == job] == [
            (job, 0x03B4ADA6, b'\xFF\3', query['flag'], tail, b'\1'),
            (job, 0x03B4ADC0, b'\xFF\3', query['flag'], tail, b'\1'),
            (job, 0x03B4ADC2, b'\0\0', query['flag'], tail, b'\1'),
            (job, 0x03B4ADC4, b'\0\0', b'\0', tail, b'\1'),
            (job, 0x03B4ADCA, b'\0\0', b'\0', tail, b'\0')]
        assert serial.receive_error.queued_history[job]['flag_before'] == query['flag'][0]
    assert machine.read(queued[-1]['sp']+0x41, 1) == queued[-1]['reply']
    assert machine.u32(HEADER) == queued[-1]['head'] == (queued[-1]['tail']+1) % 20
    assert machine.read(HEADER+8, 2) == b'\0\0'
    assert serial.receive_error.cleanup_count == 16 and serial.receive_error.owner is None
    assert len(serial.receive_error.history) == 14 and len(serial.receive_error.queued_history) == 2
    assert serial.receive_error.queued_first == serial.receive_error.queued_history[0]
    assert machine.u32(DESCRIPTOR) == machine.u32(DESCRIPTOR+0x20) == 0
    assert machine.board.configuration[0x060080AC] == 0x8003
    assert not machine.board.requested_clock_mask & 0x10
    assert (serial.transfer_count, serial.total_bytes) == (before_tx[0]+4, before_tx[1]+8)
    assert [record['data'] for record in list(serial.history)[-4:]] == [[0xC6, 0x1C], [0xCE, 0xE0], [0xCE, 0xF2], [0xCE, 0xF0]]
    assert machine.read(0x0315F57B, 2) == b'\xCE\xE0'
    after_nor = machine.flash.snapshot()
    assert after_nor['elapsed_ticks'] > before_nor['elapsed_ticks']
    assert {key: value for key, value in after_nor.items() if key != 'elapsed_ticks'} == {
        key: value for key, value in before_nor.items() if key != 'elapsed_ticks'}
    serial.validate_state()
