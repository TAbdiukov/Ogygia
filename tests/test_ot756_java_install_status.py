"""Declared original-call observations test passive ownership, not phone install.

External-image cases separately pin the actual producer/dispatch/caller code.
No declared event below supplies an emulator reply or a native success result.
"""
from copy import deepcopy

import pytest

from ot756 import java_install_status as module
from phoneemu.errors import Trap
from test_ot756_file_transfer import host  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401

FID, CHANNEL, PACKET = 0x80000677, 90, 0x031A0000
PRODUCER_SP, DELIVERY_SP, PARSER_SP = 0x367D8, 0x36A00, 0x369F0
FRAME, EVENT = 0x36410, 0x36458


@pytest.fixture
def observed(host, monkeypatch):
    monkeypatch.setattr(module, '_original', lambda m: None)
    host.put(0x033BE1AC, 0x03B1BA0C)
    host.put(0x033BE1B0, 39, 1)
    for index, value in enumerate((0x03B1B9FC, 0x033BE1B8, 0x033BE33C,
            0x033BE1BC, 0x033BE2A4, 0x033BE3D8)):
        host.put(0x033BE2F0+4*index, value)
    host.observer = module.create(host.m, FID, CHANNEL)
    yield host
    host.observer.close()


def enter(h, pc, registers, *, sp, lr, width=2):
    for index, value in enumerate(registers):
        h.m.cpu.set_reg(index, value)
    h.m.cpu.set_reg(13, sp)
    h.m.cpu.set_reg(14, lr)
    h.m.cpu.set_reg(15, pc)
    # Every handler observation must preserve complete host-declared machine
    # CPU/banks/CP15, all mapped bytes and board state, even on proof failure.
    before = deepcopy(vars(h.m.cpu)), dict(h.memory), deepcopy(vars(h.m.board))
    writes = list(h.writes)
    h.observer._observe(h.m.uc, pc, width, None)
    assert (vars(h.m.cpu), h.memory, vars(h.m.board)) == before
    assert h.writes == writes and h.m.pending is None and h.m.halted is None


def producer(h):
    enter(h, 0x03B025BC, (FID, 28, 36), sp=PRODUCER_SP, lr=0x1B931)


def packet(h, **changes):
    raw = bytearray(b'ALLOC?'+bytes(18))
    raw[6:8] = (24).to_bytes(2, 'little')
    raw[16:20] = FID.to_bytes(4, 'little')
    raw[20:24] = bytes((28, 36, 0xAA, 0x55))
    h.put(PACKET, bytes(raw))
    h.put(PRODUCER_SP-24, 0)
    arguments = dict(pc=0x03CEEFB2, registers=(CHANNEL, CHANNEL, 0x5318, PACKET),
                     sp=PRODUCER_SP-24, lr=0x03B025F1)
    arguments.update(changes)
    enter(h, **arguments)


def delivery(h, **changes):
    h.put(PACKET+8, CHANNEL, 2)
    h.put(PACKET+10, CHANNEL, 2)
    h.put(PACKET+12, 0x5318)
    arguments = dict(pc=0x03B00162, registers=(0x033BE1AC, PACKET),
                     sp=DELIVERY_SP, lr=0x03CF0A0B)
    arguments.update(changes)
    enter(h, **arguments)


def parser(h, **changes):
    h.put(PARSER_SP+4, 0x03B001CB)
    h.put(PARSER_SP+12, 0x03CF0A0B)
    arguments = dict(pc=0x03B012AC, registers=(0x033BE2F0, PACKET, 0, 0),
                     sp=PARSER_SP, lr=0x03B0196B)
    arguments.update(changes)
    enter(h, **arguments)


def ready(h):
    producer(h)
    packet(h)
    delivery(h)
    parser(h)
    assert h.observer.snapshot()['stage'] == 'parsing'


def event(h, event=0x86, value=2, *, change=None):
    for offset, word in ((0, 24), (4, 1), (0x5BC, 0x033BE2F0),
        (0x5C0, PACKET), (0x5C4, 0), (0x5C8, 0), (0x5DC, 0x03B0196B)):
        h.put(FRAME+offset, word)
    raw = bytearray(24)
    raw[19], raw[20] = event, value
    h.put(EVENT, bytes(raw))
    arguments = dict(pc=0x03CEFEE4, registers=(0x033BC05C, 39, 0, EVENT),
                     sp=FRAME, lr=0x03B01925)
    if change:
        change(h, arguments)
    enter(h, **arguments)


@pytest.mark.parametrize('event_code,value,status', ((0x86, 1, 'native-installer-succeeded'),
    (0x86, 100, 'native-installer-succeeded'), (0x87, 0, 'native-installer-rejected'),
    (0x87, 255, 'native-installer-rejected')))
def test_complete_native_request_chain_reports_only_observed_terminal_result(observed, event_code, value, status):
    h = observed
    ready(h)
    assert h.observer.result is None
    event(h, event_code, value)
    result = h.observer.result
    assert result['status'] == status and result['native_value'] == value
    assert result['app_id'] == (value if event_code == 0x86 else None)
    assert result['reason'] == (value if event_code == 0x87 else None)
    assert result['event'] == event_code and bytes.fromhex(result['raw_event'])[19:21] == bytes((event_code, value))
    assert result['packet'] == PACKET and result['tcb'] == h.tcb
    assert result['producer_return_confirmed'] is False and result['persistence_confirmed'] is False
    assert [row['site'] for row in h.observer.snapshot()['history']] == ['producer', 'packet', 'delivery', 'parser', 'terminal']
    assert not h.writes


def test_unrelated_producers_packets_and_terminal_events_are_ignored(observed):
    h = observed
    enter(h, 0x03B025BC, (FID+1, 28, 36), sp=PRODUCER_SP, lr=0x1B931)
    enter(h, 0x03CEEFB2, (90, 90, 0x5002, PACKET), sp=PRODUCER_SP-24, lr=0x03CEF5F1)
    enter(h, 0x03B00162, (0x033BE1AC, PACKET+32), sp=DELIVERY_SP, lr=0x03CF0A0B)
    enter(h, 0x03CEFEE4, (0x033BC05C, 39, 0, EVENT), sp=FRAME, lr=0x03B01925)
    assert h.observer.result is None and h.observer.snapshot()['history'] == []
    ready(h)
    event(h, change=lambda h, args: args.update(lr=0x03B018D5))
    assert h.observer.result is None
    event(h)
    assert h.observer.result['status'] == 'native-installer-succeeded'


@pytest.mark.parametrize('register,value', ((1, 27), (2, 35), (14, 0x1B935)))
def test_foreign_producer_arguments_cannot_seed_observer_history(observed, register, value):
    h = observed
    values = [FID, 28, 36]
    lr = value if register == 14 else 0x1B931
    if register != 14:
        values[register] = value
    enter(h, 0x03B025BC, values, sp=PRODUCER_SP, lr=lr)
    assert h.observer.result['status'] == 'unknown'
    assert h.observer.snapshot()['history'] == []


@pytest.mark.parametrize('change', ('channel', 'message', 'stack', 'category', 'media', 'fid', 'size'))
def test_packet_envelope_failure_stays_unknown_without_a_guest_effect(observed, change):
    h = observed
    producer(h)
    if change == 'channel': packet(h, registers=(91, 90, 0x5318, PACKET))
    elif change == 'message': packet(h, registers=(90, 90, 0x5319, PACKET))
    elif change == 'stack': packet(h, sp=PRODUCER_SP-28)
    else:
        packet(h)
        # Re-observe delivery after changing the originally captured body.
        offsets = {'category': (20, 27, 1), 'media': (21, 35, 1),
                   'fid': (16, FID+1, 4), 'size': (6, 25, 2)}
        offset, value, size = offsets[change]
        h.put(PACKET+offset, value, size)
        delivery(h)
    assert h.observer.result['status'] == 'unknown'


@pytest.mark.parametrize('change', ('context', 'caller', 'frame', 'optional-flags', 'mode', 'tcb', 'packet'))
def test_parser_requires_original_dispatch_context_and_same_live_task(observed, change):
    h = observed
    producer(h)
    packet(h)
    delivery(h)
    changes = {}
    if change == 'context': changes['registers'] = (0x033BE2F4, PACKET, 0, 0)
    elif change == 'caller': changes['lr'] = 0x03B0196F
    elif change == 'frame': changes['sp'] = PARSER_SP-4
    elif change == 'optional-flags': changes['registers'] = (0x033BE2F0, PACKET, 1, 0)
    elif change == 'mode': h.m.cpu.cpsr = 0x60000013
    elif change == 'tcb': h.put(0x2D30, h.tcb+0x40)
    else: h.put(PACKET+22, 0, 1)
    parser(h, **changes)
    assert h.observer.result['status'] == 'unknown'


@pytest.mark.parametrize('change', ('event-pointer', 'owner', 'module', 'stacked-size', 'saved-context',
    'saved-packet', 'saved-flags', 'saved-return', 'caller-frame', 'request-packet', 'foreign-task', 'depth',
    'global-context', 'installer-context', 'code'))
def test_terminal_failure_cannot_publish_an_installed_result(observed, monkeypatch, change):
    h = observed
    ready(h)
    def mutate(h, arguments):
        if change == 'event-pointer': arguments['registers'] = (0x033BC05C, 39, 0, EVENT+4)
        elif change == 'owner': arguments['registers'] = (0x033BC05D, 39, 0, EVENT)
        elif change == 'module': arguments['registers'] = (0x033BC05C, 38, 0, EVENT)
        elif change == 'stacked-size': h.put(FRAME, 23)
        elif change == 'saved-context': h.put(FRAME+0x5BC, 0)
        elif change == 'saved-packet': h.put(FRAME+0x5C0, PACKET+4)
        elif change == 'saved-flags': h.put(FRAME+0x5C4, 1)
        elif change == 'saved-return': h.put(FRAME+0x5DC, 0)
        elif change == 'caller-frame': h.put(PARSER_SP+4, 0)
        elif change == 'request-packet': h.put(PACKET+16, FID+1)
        elif change == 'foreign-task': h.put(0x2D30, h.tcb+0x40)
        elif change == 'depth': h.put(0x2D35, 1, 1)
        elif change == 'global-context': h.put(0x033BE1AC, 0)
        elif change == 'installer-context': h.put(0x033BE2FC, 0)
        else:
            def changed_code(machine): raise ValueError('Original native Java code differs')
            monkeypatch.setattr(module, '_original', changed_code)
    event(h, change=mutate)
    assert h.observer.result['status'] == 'unknown'


@pytest.mark.parametrize('event_code,value', ((0x85, 2), (0x86, 0), (0x86, 101)))
def test_unknown_terminal_shape_retains_raw_diagnostic_scope(observed, event_code, value):
    ready(observed)
    event(observed, event_code, value)
    assert observed.observer.result['status'] == 'unknown'


def test_missing_parser_event_does_not_guess_success_from_native_return(observed):
    h = observed
    ready(h)
    enter(h, 0x03B0196A, (0,), sp=PARSER_SP, lr=0x03B01959)
    assert h.observer.result['status'] == 'unknown'
    assert 'without an observed terminal event' in h.observer.result['diagnostic']


def test_allocator_header_changes_do_not_forge_or_invalidate_message_identity(observed):
    h = observed
    producer(h)
    packet(h)
    h.put(PACKET, b'QUEUE!')  # Native allocator/queue ownership bytes precede its message header.
    delivery(h)
    h.put(PACKET, b'TASK!!')
    parser(h)
    event(h)
    assert h.observer.result['status'] == 'native-installer-succeeded'


def test_closed_or_recreated_observer_cannot_reconstruct_past_packet_history(observed):
    h = observed
    producer(h)
    packet(h)
    old = h.observer
    old.close()
    old.close()
    assert not h.hooks
    h.observer = module.create(h.m, FID, CHANNEL)
    delivery(h)
    parser(h)
    event(h)
    assert h.observer.result is None and h.observer.snapshot()['history'] == []
    assert old.snapshot()['closed'] is True and old.result is None


def test_published_snapshot_does_not_allow_host_mutation_of_retained_evidence(observed):
    ready(observed)
    event(observed)
    first = observed.observer.snapshot()
    first['result']['status'] = 'invented'
    first['history'].clear()
    observed.observer.result['app_id'] = 100
    second = observed.observer.snapshot()
    assert second['result']['status'] == 'native-installer-succeeded'
    assert second['result']['app_id'] == 2 and len(second['history']) == 5


@pytest.mark.parametrize('file_id,channel', ((True, 90), (1, 90), (0x90000001, 90),
    (FID, True), (FID, 0), (FID, 256)))
def test_invalid_request_identity_refuses_before_hook_registration(host, file_id, channel):
    with pytest.raises(ValueError):
        module.create(host.m, file_id, channel)
    assert not host.hooks and not host.writes


@pytest.mark.parametrize('address,size', module.CODE)
def test_changed_original_producer_dispatch_parser_or_caller_code_rejects_creation(
        controlled_library, address, size):
    machine = controlled_library
    observer = module.create(machine, FID, CHANNEL)
    observer.close()
    raw = machine.read(address, size)
    machine.memory.write_code(address, bytes((raw[0] ^ 1,)))
    with pytest.raises((ValueError, Trap)):
        module.create(machine, FID, CHANNEL)
