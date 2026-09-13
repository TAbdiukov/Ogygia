"""Local endpoint contracts using synthetic memory and the real CPU context API.

These tests do not execute the original RF or allocator routines. They exercise
interception and callback ownership separately from external-image integration.
"""
import struct
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from w5200.cpu import UnicornCPU
from w5200.local_operator import encode_operator_block
from w5200.network import NativeLocalNetwork
from w5200.trace import Trap


@pytest.fixture
def endpoint():
    cpu = UnicornCPU(arm7_unaligned=False)
    uc = cpu.uc
    uc.mem_map(0x01000000, 0x100000)
    uc.mem_map(0x08000000, 0x180000)
    uc.mem_map(0x70000000, 0x10000)
    uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    cpu.set_reg(13, 0x08031000)
    cpu.set_reg(14, 0x01001501)
    cpu.branch(0x01001001)
    current = dict(tcb=0x08030000, logical_id=61)
    config = dict(network=dict(local_registration=True),
                  sim=dict(operator_name='Kaleidoscope', imsi='001010123456789'),
                  memory=dict(hle_base=0x70000000, hle_size=0x10000))
    m = SimpleNamespace(cpu=cpu, uc=uc, code_base=0x00fffff8, config=config,
                        virtual_ticks=123, pending=None, rows=[], info_valid=True)
    m.read = lambda a, s: bytes(uc.mem_read(a, s))
    m.write = lambda a, d: uc.mem_write(a, bytes(d))
    m.u32 = lambda a: int.from_bytes(m.read(a, 4), 'little')
    m.trace = lambda category, event, **fields: m.rows.append(dict(category=category, event=event, **fields))
    m.callbacks = SimpleNamespace(active=None, _safe_context=lambda: dict(current))
    m.sim = SimpleNamespace(firmware_ready=True,
        card=SimpleNamespace(inserted=True, pin_verified=True, operator_name='Kaleidoscope'))
    m.native = SimpleNamespace(current=lambda: dict(current), current_id=lambda: current['logical_id'],
        queue_table=0x08001000,
        message_info=lambda a: dict(source=m.read(a + 4, 1)[0],
            event=int.from_bytes(m.read(a + 10, 2), 'little'),
            payload_length=int.from_bytes(m.read(a + 8, 2), 'little')) if m.info_valid else None)
    for offset, signature in NativeLocalNetwork.SIGNATURES.items():
        m.write(m.code_base + offset, signature)
    for destination in (21, 23, 24, 26, 29, 61, 64):
        m.write(m.native.queue_table + destination * 4, struct.pack('<I', 0x08060000))
    m.write(0x08030fe0, b'Z' * 32)
    return NativeLocalNetwork(m), m, current


def message(n, m, source=61, destination=19, event=0x505, payload=None, length=None):
    if payload is None:
        payload = bytes(n.REQUESTS.get(event, (4, 0))[0])
    header = bytearray(12)
    header[4:6] = bytes([source, destination])
    header[8:12] = struct.pack('<HH', len(payload) if length is None else length, event)
    m.write(0x08050000, header + payload)
    m.write(0x08060000, struct.pack('<II', 0x0805000a, 0x0805000c))
    m.cpu.set_reg(0, destination)
    m.cpu.set_reg(1, 0x08060000)
    return 0x0805000c


def intercept(n, m):
    n._send_hook(m.uc, m.code_base + n.SEND, 2, None)


def queue_reply(n, kind='register', destination=61):
    n._queue(destination, 0x508, n._registration(), kind)


def finish_allocation(n, m):
    scratch = n.active['scratch']
    descriptor = 0x0807000a
    m.write(descriptor, struct.pack('<H', n.active['event']))
    m.write(scratch, struct.pack('<II', descriptor, descriptor + 2))
    m.cpu.branch(n.sentinel | 1)
    assert not n.on_return()
    return descriptor


@pytest.mark.parametrize('source,destination,event', [(61, 19, 0x9999), (60, 19, 0x505),
    (61, 20, 0x505), (61, 29, 0x505), (20, 19, 0x1802)])
def test_unknown_requests_retain_original_cpu_and_message(endpoint, source, destination, event):
    n, m, _ = endpoint
    pointer = message(n, m, source, destination, event)
    before, data = m.cpu.snapshot(), m.read(pointer - 12, 200)
    intercept(n, m)
    assert m.cpu.snapshot() == before and m.read(pointer - 12, 200) == data
    assert m.pending is None and not n.pending and not n.counts


def test_missing_native_message_metadata_is_passthrough(endpoint):
    n, m, _ = endpoint
    message(n, m)
    m.info_valid = False
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.cpu.snapshot() == before and not n.pending and m.pending is None


@pytest.mark.parametrize('event,length,response,kind', [(0x501, 136, 0x506, 'scan'), (0x505, 148, 0x508, 'register')])
def test_scoped_mobility_request_tail_calls_original_free_with_unchanged_stack_and_lr(endpoint, event, length, response, kind):
    n, m, _ = endpoint
    pointer = message(n, m, event=event)
    before, data = m.cpu.snapshot(), m.read(pointer - 12, length + 12)
    intercept(n, m)
    assert m.pending is None and m.cpu.reg(0) == 0x08060000
    assert m.cpu.reg(15) == m.code_base + n.FREE and m.cpu.cpsr & 32
    assert m.cpu.reg(13) == before['registers'][13] and m.cpu.reg(14) == before['registers'][14]
    assert [m.cpu.reg(i) for i in range(1, 15)] == before['registers'][1:15]
    assert m.read(pointer - 12, length + 12) == data
    work = n.pending[0]
    assert (work['event'], work['destination'], work['kind']) == (response, 61, kind)
    assert len(work['payload']) == 168
    assert work['payload'][:8] == struct.pack('<HHI', 1, 1, 1)
    assert n.counts['request_consumed'] == 1


@pytest.mark.parametrize('change', ['source_task', 'send_signature', 'alloc_signature', 'free_signature', 'arm', 'length'])
def test_rejected_native_contract_has_no_queued_response_or_cpu_mutation(endpoint, change):
    n, m, current = endpoint
    message(n, m, length=147 if change == 'length' else None)
    if change == 'source_task':
        current['logical_id'] = 4
    elif change.endswith('_signature'):
        offset = {'send_signature': n.SEND, 'alloc_signature': n.ALLOC, 'free_signature': n.FREE}[change]
        m.write(m.code_base + offset, b'\0\0')
    elif change == 'arm':
        m.cpu.branch(0x01001000)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending and m.pending[0] == 'trap'
    assert not n.pending and not n.counts
    assert m.cpu.snapshot() == before


@pytest.mark.parametrize('service,source,protocol', [(1, 21, 3), (2, 21, 3), (4, 26, 9), (8, 24, 11), (0, 23, 15)])
def test_outbound_services_receive_native_unavailable_cause_instead_of_success(endpoint, service, source, protocol):
    n, m, current = endpoint
    current['logical_id'] = source
    message(n, m, source=source, event=0x1802, payload=bytes([7, 8, service, 0]))
    intercept(n, m)
    assert m.pending is None and n.pending[0]['event'] == 0x180b
    assert n.pending[0]['destination'] == source
    assert n.pending[0]['payload'] == bytes([protocol, 7, 8, 0, 3, 0x32, 0, 0])
    assert n.pending[0]['kind'] == 'unavailable'
    assert not n.registered


@pytest.mark.parametrize('payload,length', [(b'\x01\x02\x04\0', 4), (b'\x01\x02\x01\0', 3)])
def test_inconsistent_service_class_or_length_is_diagnostic(endpoint, payload, length):
    n, m, current = endpoint
    current['logical_id'] = 21
    message(n, m, source=21, event=0x1802, payload=payload, length=length)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending[0] == 'trap' and not n.pending and m.cpu.snapshot() == before


def test_response_queue_is_bounded_before_consuming_request(endpoint):
    n, m, _ = endpoint
    for _ in range(32):
        queue_reply(n)
    message(n, m)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending[0] == 'trap' and len(n.pending) == 32
    assert m.cpu.snapshot() == before and not n.counts


@pytest.mark.parametrize('blocked', ['not_ready', 'pin', 'no_safe_context', 'same_task', 'queue_absent', 'active_callback'])
def test_replies_wait_without_losing_work_until_native_delivery_is_safe(endpoint, blocked):
    n, m, current = endpoint
    current['logical_id'] = 4
    queue_reply(n)
    if blocked == 'not_ready': m.sim.firmware_ready = False
    elif blocked == 'pin': m.sim.card.pin_verified = False
    elif blocked == 'no_safe_context': m.callbacks._safe_context = lambda: None
    elif blocked == 'same_task': current['logical_id'] = 61
    elif blocked == 'queue_absent': m.write(m.native.queue_table + 61 * 4, bytes(4))
    elif blocked == 'active_callback': m.callbacks.active = {'kind': 'tick'}
    before = m.cpu.snapshot()
    assert not n.maybe_start()
    assert n.active is None and n.saved is None and len(n.pending) == 1
    assert m.cpu.snapshot() == before


def test_removal_drops_stale_registration_and_exposes_unregistered_snapshot(endpoint):
    n, m, current = endpoint
    current['logical_id'] = 4
    queue_reply(n)
    n.registered = True
    m.sim.card.inserted = False
    assert not n.maybe_start()
    assert not n.pending and not n.registered and not n.snapshot()['registered']


def test_reply_uses_original_allocate_and_send_then_restores_real_cpu_context(endpoint):
    n, m, current = endpoint
    current['logical_id'] = 4
    queue_reply(n)
    before, scratch = m.cpu.snapshot(), m.read(0x08030fe0, 32)
    assert n.maybe_start()
    assert m.cpu.reg(15) == m.code_base + n.ALLOC
    assert [m.cpu.reg(i) for i in range(3)] == [0x508, 168, 0x08030fe0]
    assert m.cpu.reg(14) == n.sentinel | 1 and not n.maybe_start()
    descriptor = finish_allocation(n, m)
    assert m.read(descriptor + 2, 168) == n._registration()
    assert m.read(descriptor - 6, 1) == b'\x13'
    assert m.cpu.reg(15) == m.code_base + n.SEND and m.cpu.reg(0) == 61
    m.cpu.branch(n.sentinel | 1)
    assert n.on_return()
    assert m.cpu.snapshot() == before and m.read(0x08030fe0, 32) == scratch
    assert n.active is None and n.saved is None and n.counts['reply_sent'] == 1


@pytest.mark.parametrize('change', ['task', 'stack', 'sentinel', 'missing_saved', 'stage'])
def test_return_contract_rejection_preserves_active_work(endpoint, change):
    n, m, current = endpoint
    current['logical_id'] = 4
    queue_reply(n)
    assert n.maybe_start()
    m.cpu.branch(n.sentinel | 1)
    if change == 'task': current['tcb'] += 4
    elif change == 'stack': m.cpu.set_reg(13, m.cpu.reg(13) + 4)
    elif change == 'sentinel': m.cpu.branch(0x01001001)
    elif change == 'missing_saved': n.saved = None
    elif change == 'stage': n.active['stage'] = 'unexpected'
    before = m.cpu.snapshot()
    with pytest.raises(Trap): n.on_return()
    assert n.active is not None and m.cpu.snapshot() == before
    assert not n.counts


@pytest.mark.parametrize('failure', ['null', 'payload_offset', 'event'])
def test_invalid_original_allocation_does_not_write_reply_or_send(endpoint, failure):
    n, m, current = endpoint
    current['logical_id'] = 4
    queue_reply(n)
    assert n.maybe_start()
    descriptor = 0x0807000a
    m.write(descriptor, struct.pack('<H', 0x507 if failure == 'event' else 0x508))
    m.write(descriptor + 2, b'X' * 168)
    m.write(n.active['scratch'], struct.pack('<II', 0 if failure == 'null' else descriptor,
        descriptor + (4 if failure == 'payload_offset' else 2)))
    m.cpu.branch(n.sentinel | 1)
    with pytest.raises(Trap, match='invalid local network message'): n.on_return()
    assert m.read(descriptor + 2, 168) == b'X' * 168 and n.active['stage'] == 'allocate'


def test_unowned_sentinel_return_is_diagnostic(endpoint):
    n, m, _ = endpoint
    n._returned_hook(m.uc, n.sentinel, 2, None)
    assert m.pending[0] == 'trap'


@pytest.mark.parametrize('destination', [29, 64])
def test_registered_home_status_supplies_full_name_without_changing_status_fields(endpoint, destination):
    n, m, _ = endpoint
    payload = bytearray(b'X' * 124)
    payload[:12] = bytes(8) + struct.pack('<HH', 1, 1)
    pointer = message(n, m, destination=destination, event=0x2f01, payload=payload)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending is None and not n.pending and n.registered
    assert m.cpu.snapshot() == before
    assert m.read(pointer, 12) == payload[:12] and m.read(pointer + 104, 20) == payload[104:]
    assert m.read(pointer + 12, 92) == encode_operator_block('Kaleidoscope')
    intercept(n, m)
    assert n.counts['registered'] == 1


@pytest.mark.parametrize('change', ['other_plmn', 'not_registered', 'not_ready', 'no_card', 'pin', 'wrong_length', 'wrong_source', 'rf_destination'])
def test_unrelated_status_cannot_acquire_local_operator_name(endpoint, change):
    n, m, _ = endpoint
    payload = bytearray(124)
    payload[8:12] = struct.pack('<HH', 1, 2 if change == 'other_plmn' else 1)
    payload[12:104] = b'X' * 92
    if change == 'not_registered': payload[1] = 2
    if change == 'not_ready': m.sim.firmware_ready = False
    elif change == 'no_card': m.sim.card.inserted = False
    elif change == 'pin': m.sim.card.pin_verified = False
    pointer = message(n, m, source=60 if change == 'wrong_source' else 61,
        destination=19 if change == 'rf_destination' else 64, event=0x2f01,
        payload=payload, length=123 if change == 'wrong_length' else None)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.read(pointer, 124) == bytes(payload) and m.cpu.snapshot() == before
    assert not n.registered and not n.pending and not n.counts


@pytest.mark.parametrize('change', ['signature', 'task'])
def test_operator_replacement_rejects_changed_native_producer_contract(endpoint, change):
    n, m, current = endpoint
    payload = bytearray(124)
    payload[8:12] = struct.pack('<HH', 1, 1)
    pointer = message(n, m, destination=64, event=0x2f01, payload=payload)
    if change == 'signature': m.write(m.code_base + n.SEND, b'\0\0')
    else: current['logical_id'] = 4
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending[0] == 'trap' and not n.registered and not n.pending
    assert m.read(pointer, 124) == bytes(payload) and m.cpu.snapshot() == before


def test_disabled_policy_installs_no_native_interceptions(endpoint):
    _, m, _ = endpoint
    m.config['network']['local_registration'] = False
    n = NativeLocalNetwork(m)
    queue_reply(n)
    assert not n.hooks and not n.enabled and not n.maybe_start()


def test_unknown_calls_do_not_require_a_known_image_fingerprint(endpoint):
    n, m, _ = endpoint
    m.write(m.code_base + n.FREE, b'\0\0')
    message(n, m, event=0x9999)
    before = m.cpu.snapshot()
    intercept(n, m)
    assert m.pending is None and not n.pending and m.cpu.snapshot() == before
