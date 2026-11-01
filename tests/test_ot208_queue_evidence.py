"""Native queue observation fixtures provide metadata, never emulated messages."""
import hashlib
import os
import struct
from types import SimpleNamespace

import pytest

from ot208 import queue_evidence as evidence
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


PAYLOAD = b'one message only'


def fixture(monkeypatch, *, initial_count=0):
    image = bytearray(bytes(range(256)) * (0x300000 // 256))
    low, sram = bytearray(0x100000), bytearray(0xA000)
    fingerprints = {}
    for name, (live, offset, size, _) in evidence.FINGERPRINTS.items():
        data = image[offset:offset + size]
        fingerprints[name] = live, offset, size, hashlib.sha256(data).hexdigest()
        if live >= 0x40000000:
            sram[live - 0x40000000:live - 0x40000000 + size] = data
    immutable = bytes(image)
    monkeypatch.setattr(evidence, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(immutable).hexdigest())
    monkeypatch.setattr(evidence, 'FINGERPRINTS', fingerprints)
    registers, reads = [0] * 16, []

    def read(address, size):
        reads.append((address, size))
        for base, data in [(0, low), (0x08000000, image), (0x40000000, sram)]:
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('observer attempted MMIO or an unbounded read')

    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000),
                              firmware=SimpleNamespace(data=immutable), read=read,
                              cpu=SimpleNamespace(reg=lambda index: registers[index]),
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0, len(low), permissions='rwx'),
                                  MemoryRegion(0x08000000, len(image), permissions='rx'),
                                  MemoryRegion(0x40000000, len(sram), permissions='rwx')]))

    def word(pointer, value):
        struct.pack_into('<I', low, pointer, value)

    table, queue = 0x1000, 0x2000
    word(evidence.TASK_TABLE, table)
    row = table + evidence.MMI_INDEX * evidence.TASK_RECORD_SIZE
    word(row, evidence.MMI_NAME_POINTER)
    word(row + 0x14, queue)
    word(row + 0x1C, evidence.MMI_TASK_ENTRY)
    word(queue + 0xC, 0x51554555)
    low[queue + 0x10:queue + 0x18] = b'MMI Q\0!!'
    low[queue + 0x18:queue + 0x1A] = b'\x01\x01'
    for offset, value in [(0x1C, 64), (0x24, 4), (0x2C, 0x3000),
                          (0x30, 0x3100), (0x34, 0x3000), (0x38, 0x3000)]:
        word(queue + offset, value)

    def occupancy(count):
        word(queue + 0x20, count)
        word(queue + 0x28, 64 - count * 4)

    occupancy(initial_count)
    for pointer, name, stack, entry in [(0x4000, b'SENDER', 0x6000, 0x08001001),
                                         (0x5000, b'MMI', 0x8000, 0x08002001)]:
        word(pointer + 0xC, 0x5441534B)
        low[pointer + 0x10:pointer + 0x18] = name.ljust(8, b'\0')
        word(pointer + 0x24, stack)
        word(pointer + 0x30, 0x1000)
        word(pointer + 0x5C, entry)
    low[0xA000:0xA010] = PAYLOAD
    observer = evidence.NativeQueueEvidence(machine)
    calls = {}

    def observe(pc):
        before = bytes(image), bytes(low), bytes(sram), tuple(registers)
        result = observer.observe(pc)
        assert (bytes(image), bytes(low), bytes(sram), tuple(registers)) == before
        return result

    def entry(operation, *, tcb=None, sp=None, pointer=None, words=4, actual_pointer=0xB100):
        tcb = (0x5000 if operation == 'receive' else 0x4000) if tcb is None else tcb
        sp = (0x8F00 if tcb == 0x5000 else 0x6F00) if sp is None else sp
        pc = {'send': evidence.SEND_ENTRY, 'receive': evidence.RECEIVE_ENTRY,
              'front': evidence.FRONT_ENTRY}[operation]
        pointer = (0xB000 if operation == 'receive' else 0xA000) if pointer is None else pointer
        registers[:4] = [queue, pointer, words, actual_pointer if operation == 'receive' else 0]
        registers[13:16] = [sp, 0x08001111 + (operation == 'receive') * 0x100, pc]
        struct.pack_into('<I', sram, evidence.CURRENT_TCB - 0x40000000, tcb)
        word(sp, 0)
        key = operation, tcb, sp
        calls[key] = tuple(registers)
        return observe(pc)

    def returned(operation, *, tcb=None, sp=None, status=0):
        tcb = (0x5000 if operation == 'receive' else 0x4000) if tcb is None else tcb
        sp = (0x8F00 if tcb == 0x5000 else 0x6F00) if sp is None else sp
        previous = calls[(operation, tcb, sp)]
        pc = {'send': evidence.SEND_EXIT, 'receive': evidence.RECEIVE_EXIT,
              'front': evidence.FRONT_EXIT}[operation]
        registers[0], registers[13], registers[15] = status, sp - 20, pc
        struct.pack_into('<I', sram, evidence.CURRENT_TCB - 0x40000000, tcb)
        struct.pack_into('<5I', low, sp - 20, 4, 5, 6, 7, previous[14])
        return observe(pc)

    def copied(payload=PAYLOAD, words=4):
        low[0xB000:0xB010] = payload
        word(0xB100, words)

    def exchange():
        entry('send')
        occupancy(1)
        returned('send')
        entry('receive')
        copied()
        occupancy(0)
        returned('receive')

    return SimpleNamespace(observer=observer, machine=machine, image=image, low=low,
                           sram=sram, registers=registers, reads=reads, queue=queue,
                           word=word, occupancy=occupancy, observe=observe, entry=entry,
                           returned=returned, copied=copied, exchange=exchange)


def test_native_successful_fifo_transfer_between_two_tasks_is_hash_only(monkeypatch):
    f = fixture(monkeypatch)
    assert not f.observer.snapshot()['two_task_message_exchange_confirmed']
    f.exchange()
    snapshot = f.observer.snapshot()
    assert snapshot['counts']['matched_payloads'] == snapshot['counts']['task_exchanges'] == 1
    event = snapshot['exchanges'][0]
    assert event['sender'] == dict(tcb=0x4000, name='SENDER', entry=0x08001001)
    assert event['receiver'] == dict(tcb=0x5000, name='MMI', entry=0x08002001)
    assert event['words'] == 4 and event['sha256'] == hashlib.sha256(PAYLOAD).hexdigest()
    assert snapshot['gui_key_transition'] == 'NOT ESTABLISHED'
    assert PAYLOAD.decode() not in repr(snapshot)
    assert all(size <= 0x220 for _, size in f.reads)


def test_receive_resumes_before_sender_returns_requires_both_statuses(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('receive')
    f.word(f.queue + 0x3C, 1)
    f.word(f.queue + 0x44, 0x8E00)
    f.entry('send')
    f.copied()
    f.word(f.queue + 0x3C, 0)
    f.word(f.queue + 0x44, 0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    f.returned('send')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


def test_failed_sender_after_receiver_return_cannot_confirm_transfer(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('receive')
    f.entry('send')
    f.copied()
    f.returned('receive')
    f.returned('send', status=0xFFFFFFD2)
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert any(e.get('reason') == 'receive_completed_for_failed_send'
               for e in f.observer.recent)


def test_unknown_sender_occupies_fifo_position_but_cannot_prove_task_pair(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('send', tcb=0)
    f.occupancy(1)
    f.returned('send', tcb=0)
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['matched_payloads'] == 1
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert any(e.get('reason') == 'unknown_send_task_origin' for e in f.observer.recent)
    f.exchange()
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


def test_initial_nonempty_queue_requires_safe_empty_reanchor(monkeypatch):
    f = fixture(monkeypatch, initial_count=1)
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert f.observer.snapshot()['counts']['empty_reanchors'] == 1
    f.exchange()
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


@pytest.mark.parametrize('operation', ['send', 'receive'])
def test_overlapping_same_kind_loses_order_until_all_calls_finish_empty(monkeypatch, operation):
    f = fixture(monkeypatch)
    f.entry(operation)
    f.entry(operation, sp=0x6D00 if operation == 'send' else 0x8D00)
    assert not f.observer.snapshot()['fifo_anchored']
    f.returned(operation, status=1)
    assert not f.observer.snapshot()['fifo_anchored']
    f.returned(operation, sp=0x6D00 if operation == 'send' else 0x8D00, status=1)
    assert f.observer.snapshot()['fifo_anchored']
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    f.exchange()
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


def test_send_to_front_is_an_observed_gap_until_its_return(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('front')
    f.entry('receive')
    f.returned('receive', status=1)
    assert not f.observer.snapshot()['fifo_anchored']
    f.returned('front', status=1)
    assert f.observer.snapshot()['fifo_anchored']
    assert f.observer.snapshot()['counts']['unsupported_mutations'] == 1
    f.exchange()
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


@pytest.mark.parametrize('problem', ['digest', 'count'])
def test_native_success_status_alone_does_not_prove_payload_match(monkeypatch, problem):
    f = fixture(monkeypatch)
    f.entry('send')
    f.occupancy(1)
    f.returned('send')
    f.entry('receive')
    f.copied(payload=b'wrong data here!', words=4 if problem == 'digest' else 3)
    if problem == 'count':
        f.copied(words=3)
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert f.observer.snapshot()['counts']['evidence_gaps'] > 0


def test_failed_operations_do_not_supply_or_consume_a_message(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('send')
    f.returned('send', status=0xFFFFFFD2)
    f.entry('receive')
    f.returned('receive', status=0xFFFFFFD3)
    assert f.observer.snapshot()['counts']['matched_payloads'] == 0
    assert f.observer.snapshot()['unmatched_send_count'] == 0
    f.exchange()
    assert f.observer.snapshot()['counts']['task_exchanges'] == 1


def test_unobserved_queue_occupancy_change_is_a_gap(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('receive')
    f.returned('receive', status=1)
    f.occupancy(1)
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert any(e.get('reason') == 'unobserved_queue_occupancy_change'
               for e in f.observer.recent)


def test_task_identity_change_and_same_task_never_establish_two_task_exchange(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('send')
    f.word(0x4000 + 0x5C, 0x08003001)
    f.occupancy(1)
    f.returned('send')
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    f.entry('send', tcb=0x5000)
    f.occupancy(1)
    f.returned('send', tcb=0x5000)
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0


@pytest.mark.parametrize('field', ['source', 'destination', 'actual_count'])
def test_device_pointers_never_consume_mmio_or_establish_exchange(monkeypatch, field):
    f = fixture(monkeypatch)
    if field == 'source':
        f.entry('send', pointer=0x801700D0)
        f.returned('send')
    else:
        f.entry('receive', pointer=0x801700D0 if field == 'destination' else None,
                actual_pointer=0x801700D0 if field == 'actual_count' else 0xB100)
        f.returned('receive')
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert all(address != 0x801700D0 for address, _ in f.reads)


def test_wrong_live_code_image_or_entry_diagnoses_contract_only(monkeypatch):
    f = fixture(monkeypatch)
    with pytest.raises(Trap, match='exact boundaries'):
        f.observe(evidence.SEND_ENTRY + 2)
    f.sram[evidence.SEND_ENTRY - 0x40000000] ^= 1
    with pytest.raises(Trap, match='live send fingerprint'):
        f.entry('send')
    assert f.observer.snapshot()['counts']['send_attempts'] == 0
    f.machine.profile = OT208Profile()
    with pytest.raises(Trap, match='exact unlocked image'):
        evidence.NativeQueueEvidence(f.machine)


def test_unknown_queue_and_unmatched_return_are_ignored(monkeypatch):
    f = fixture(monkeypatch)
    f.registers[0] = 0x1234
    assert f.observe(evidence.SEND_ENTRY) is None
    assert f.observe(evidence.SEND_EXIT) is None
    assert not any(f.observer.snapshot()['counts'].values())


def test_mismatched_known_return_loses_anchor_instead_of_leaving_a_false_token(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('send')
    f.registers[0], f.registers[13] = 0, 0x6F00 - 20
    struct.pack_into('<5I', f.low, 0x6F00 - 20, 4, 5, 6, 7, 0x08009999)
    assert f.observe(evidence.SEND_EXIT) is None
    assert not f.observer.snapshot()['fifo_anchored']
    assert f.observer.snapshot()['pending_operation_count'] == 0
    assert any(e.get('reason') == 'native_return_frame_or_current_task_mismatch'
               for e in f.observer.recent)


def test_unobserved_native_waiter_destroys_an_empty_anchor(monkeypatch):
    f = fixture(monkeypatch)
    f.entry('receive')
    f.returned('receive', status=1)
    f.word(f.queue + 0x3C, 1)
    f.word(f.queue + 0x44, 0x8E00)
    f.entry('send')
    assert not f.observer.snapshot()['fifo_anchored']
    assert any(e.get('reason') == 'native_waiter_without_observed_operation'
               for e in f.observer.recent)


def test_pending_bound_is_a_permanent_evidence_gap_not_a_guest_trap(monkeypatch):
    f = fixture(monkeypatch)
    monkeypatch.setattr(evidence, 'MAX_PENDING', 1)
    f.entry('receive')
    assert f.entry('send') is None
    assert f.observer.snapshot()['permanent_evidence_gap']
    f.returned('receive', status=1)
    assert not f.observer.snapshot()['fifo_anchored']
    assert not f.observer.snapshot()['two_task_message_exchange_confirmed']


@pytest.mark.parametrize('change', ['contract', 'occupancy'])
def test_postreturn_queue_validation_precedes_any_positive_exchange(monkeypatch, change):
    f = fixture(monkeypatch)
    f.entry('send')
    f.occupancy(1)
    f.returned('send')
    f.entry('receive')
    f.copied()
    f.occupancy(0)
    if change == 'contract':
        f.low[f.queue + 0x18] = 0
    else:
        f.occupancy(1)  # unobserved mutation apparent at the completion boundary
    f.returned('receive')
    assert f.observer.snapshot()['counts']['matched_payloads'] == 0
    assert f.observer.snapshot()['counts']['task_exchanges'] == 0
    assert f.observer.snapshot()['exchanges'] == []


def test_immutable_code_and_image_hashes_are_separate_guards(monkeypatch):
    f = fixture(monkeypatch)
    fingerprints = dict(evidence.FINGERPRINTS)
    address, offset, size, _ = fingerprints['send']
    fingerprints['send'] = address, offset, size, '0' * 64
    monkeypatch.setattr(evidence, 'FINGERPRINTS', fingerprints)
    with pytest.raises(Trap, match='immutable send fingerprint'):
        evidence.NativeQueueEvidence(f.machine)
    f.machine.firmware.data += b'!'
    with pytest.raises(Trap, match='exact unlocked image'):
        evidence.NativeQueueEvidence(f.machine)


def test_real_strict_unlocked_boot_has_no_invented_two_task_exchange():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.machine import OT208Machine
    from unicorn import UC_HOOK_CODE
    machine = OT208Machine(path, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000))
    observer = evidence.NativeQueueEvidence(machine)
    for pc in observer.hook_pcs:
        machine.uc.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: observer.observe(address),
                            begin=pc, end=pc)
    with pytest.raises(Trap, match='essential enabled cipher output'):
        machine.run(1000)
    assert machine.display.frame_count == 1
    assert not observer.snapshot()['two_task_message_exchange_confirmed']
    assert observer.snapshot()['exchanges'] == []
