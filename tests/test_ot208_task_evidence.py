"""Independent ABI fixtures; observers must not read devices or change guests."""
import hashlib
import os
import struct
from types import SimpleNamespace

import pytest

from ot208 import task_evidence as evidence
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


def fixture(monkeypatch):
    pattern = bytes((index * 7 + 11) & 255 for index in range(256))
    image = bytearray(pattern * (0x300000 // 256))
    name_pointer = 0x08210000
    image[0x210000:0x210008] = b'DRVKBD\0!'
    low = bytearray(0x100000)
    sram = bytearray(0xA000)
    fingerprints = {}
    for name, (live, offset, size, _) in evidence.FINGERPRINTS.items():
        code = image[offset:offset + size]
        fingerprints[name] = live, offset, size, hashlib.sha256(code).hexdigest()
        if live == evidence.SCHEDULER_ENTRY:
            sram[live - 0x40000000:live - 0x40000000 + size] = code
    immutable = bytes(image)
    monkeypatch.setattr(evidence, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(immutable).hexdigest())
    monkeypatch.setattr(evidence, 'FINGERPRINTS', fingerprints)
    registers = [name_pointer, 0x55, 0x300, evidence.KEY_WORKER_ENTRY | 1] + [0] * 9
    registers += [0x40008000, 0x08225777, evidence.CREATE_ENTRY]
    reads = []

    def read(address, size):
        reads.append((address, size))
        for base, data in [(0x08000000, image), (0, low), (0x40000000, sram)]:
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('observer attempted MMIO or an unbounded read')

    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000),
                              firmware=SimpleNamespace(data=immutable),
                              cpu=SimpleNamespace(reg=lambda index: registers[index]), read=read,
                              memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, len(image), permissions='rx'),
                                  MemoryRegion(0, len(low)),
                                  MemoryRegion(0x40000000, len(sram))]))
    observer = evidence.NativeTaskEvidence(machine)
    # Test fixture represents guest-built state, independent of observer code.
    tcb, stack, saved_sp = 0x10000, 0x20000, 0x202B8
    struct.pack_into('<I', low, tcb + 0x0C, 0x5441534B)
    low[tcb + 0x10:tcb + 0x18] = b'DRVKBD\0!'
    low[tcb + 0x1A] = 0x55
    for offset, value in [(0x1C, 1), (0x24, stack), (0x2C, saved_sp),
                          (0x30, 0x300), (0x5C, evidence.KEY_WORKER_ENTRY | 1)]:
        struct.pack_into('<I', low, tcb + offset, value)
    struct.pack_into('<2I', low, saved_sp, 1, 0x33)
    struct.pack_into('<I', low, saved_sp + 0x44, evidence.KEY_WORKER_ENTRY)
    struct.pack_into('<I', sram, evidence.CURRENT_TCB - 0x40000000, tcb)
    struct.pack_into('<5I', sram, 0x7FEC, 4, 5, 6, 7, registers[14])
    return observer, machine, image, low, sram, registers, reads


def test_real_boundary_creation_return_and_dispatch_are_read_only(monkeypatch):
    observer, machine, image, low, sram, registers, reads = fixture(monkeypatch)
    before = bytes(image), bytes(low), bytes(sram)
    assert not any(observer.snapshot()['counts'].values())
    attempt = observer.observe(evidence.CREATE_ENTRY)
    assert attempt['arguments'] == [0x08210000, 0x55, 0x300, 0x081D4701]
    assert attempt['name'] == 'DRVKBD' and attempt['errors'] == []
    registers[0], registers[13] = 0x10000, 0x40007FEC
    returned = observer.observe(evidence.CREATE_EXIT)
    assert returned['errors'] == [] and returned['tcb']['entry'] == 0x081D4701
    scheduler = observer.observe(evidence.SCHEDULER_ENTRY)
    assert scheduler['kind'] == 'native_scheduler_entry'
    dispatched = observer.observe(evidence.DISPATCH_ENTRY)
    assert dispatched['errors'] == [] and dispatched['resume_pc'] == 0x081D4700
    assert dispatched['frame_kind'] == 1 and dispatched['saved_cpsr'] == 0x33
    key = observer.observe(evidence.KEY_WORKER_ENTRY)
    assert key['kind'] == 'native_drvkbd_worker_entry'
    snapshot = observer.snapshot()
    assert snapshot['counts'] == dict(creation_attempts=1, creation_returns=1,
                                      confirmed_creations=1, scheduler_entries=1,
                                      dispatch_entries=1, confirmed_dispatches=1,
                                      key_worker_entries=1)
    assert snapshot['message_exchange'] == snapshot['gui_key_transition'] == 'NOT ESTABLISHED'
    assert (bytes(image), bytes(low), bytes(sram)) == before
    assert all(size <= 0xD8 for _, size in reads)


def test_short_context_frame_and_native_current_task_are_observed(monkeypatch):
    observer, _, _, low, _, registers, _ = fixture(monkeypatch)
    registers[0] = 0x10000
    struct.pack_into('<2I', low, 0x202B8, 0, 0x20)
    struct.pack_into('<I', low, 0x202B8 + 0x2C, 0x08012345)
    event = observer.observe(evidence.DISPATCH_ENTRY)
    assert event['errors'] == [] and event['resume_pc'] == 0x08012345
    assert event['current_tcb'] == 0x10000 and event['frame_kind'] == 0


@pytest.mark.parametrize('kind,size', [(0, 0x30), (1, 0x48)])
def test_dispatch_does_not_consume_opaque_saved_general_registers(monkeypatch, kind, size):
    observer, machine, image, low, sram, registers, reads = fixture(monkeypatch)
    saved_sp = 0x202B8
    registers[0] = 0x10000
    struct.pack_into('<2I', low, saved_sp, kind, 0x80000033)
    struct.pack_into('<I', low, saved_sp + size - 4, 0x080E35FE)
    original_read = machine.read
    def guarded_read(address, count):
        if address < saved_sp + 10 and saved_sp + 8 < address + count:
            raise Trap('unknown saved R0 lanes must remain opaque')
        return original_read(address, count)
    machine.read = guarded_read
    before = bytes(image), bytes(low), bytes(sram)
    event = observer.observe(evidence.DISPATCH_ENTRY)
    assert event['errors'] == [] and event['frame_kind'] == kind
    assert (event['saved_cpsr'], event['resume_pc']) == (0x80000033, 0x080E35FE)
    assert (saved_sp, 8) in reads and (saved_sp + size - 4, 4) in reads
    assert (saved_sp, size) not in reads
    assert (bytes(image), bytes(low), bytes(sram)) == before
    with pytest.raises(Trap, match='remain opaque'):
        machine.read(saved_sp + 8, 4)


@pytest.mark.parametrize('offset', [0, 4, 0x44])
def test_dispatch_still_rejects_unknown_kind_flags_or_return_pc(monkeypatch, offset):
    observer, machine, _, _, _, registers, _ = fixture(monkeypatch)
    registers[0] = 0x10000
    original_read = machine.read
    def guarded_read(address, size):
        if address <= 0x202B8 + offset < address + size:
            raise Trap('essential saved frame field is unknown')
        return original_read(address, size)
    machine.read = guarded_read
    with pytest.raises(Trap, match='essential saved frame'):
        observer.observe(evidence.DISPATCH_ENTRY)
    assert observer.counts['confirmed_dispatches'] == 0


@pytest.mark.parametrize('change,error', [
    ('entry', 'creation_tcb_disagrees_with_arguments'),
    ('return_frame', 'creation_return_frame_mismatch'),
    ('no_entry', 'unmatched_creation_entry'),
    ('name_device', 'creation_entry_incomplete'),
])
def test_creation_requires_matching_real_entry_frame_and_tcb(monkeypatch, change, error):
    observer, _, _, low, sram, registers, reads = fixture(monkeypatch)
    if change == 'name_device':
        registers[0] = 0x801700D0
    if change != 'no_entry':
        observer.observe(evidence.CREATE_ENTRY)
    if change == 'entry':
        struct.pack_into('<I', low, 0x1005C, 0x08000101)
    if change == 'return_frame':
        struct.pack_into('<I', sram, 0x7FFC, 0x08000101)
    registers[0], registers[13] = 0x10000, 0x40007FEC
    event = observer.observe(evidence.CREATE_EXIT)
    assert error in event['errors']
    assert observer.snapshot()['counts']['confirmed_creations'] == 0
    assert all(address != 0x801700D0 for address, _ in reads)


@pytest.mark.parametrize('change,error', [
    ('device', 'outside_configured_ram'), ('unaligned', 'unaligned_tcb'),
    ('magic', 'unrecognized_tcb_magic'), ('frame_kind', 'unknown_saved_frame_kind'),
    ('frame_bounds', 'saved_frame_outside_task_stack'),
    ('current', 'dispatch_current_tcb_mismatch'),
    ('stack_wrap', 'stack:invalid_or_wrapping_extent'),
])
def test_unproven_dispatch_is_never_counted_as_confirmed(monkeypatch, change, error):
    observer, _, _, low, sram, registers, reads = fixture(monkeypatch)
    registers[0] = 0x10000
    if change == 'device':
        registers[0] = 0x801700D0
    elif change == 'unaligned':
        registers[0] += 1
    elif change == 'magic':
        struct.pack_into('<I', low, 0x1000C, 0)
    elif change == 'frame_kind':
        struct.pack_into('<I', low, 0x202B8, 2)
    elif change == 'frame_bounds':
        struct.pack_into('<I', low, 0x1002C, 0x202FC)
    elif change == 'current':
        struct.pack_into('<I', sram, evidence.CURRENT_TCB - 0x40000000, 0x10004)
    else:
        struct.pack_into('<I', low, 0x10024, 0xFFFFFFFC)
    event = observer.observe(evidence.DISPATCH_ENTRY)
    assert error in event['errors']
    assert observer.snapshot()['counts']['confirmed_dispatches'] == 0
    assert all(address != 0x801700D0 for address, _ in reads)


def test_wrong_image_variant_immutable_or_live_code_rejects_before_abi(monkeypatch):
    observer, machine, image, _, _, _, reads = fixture(monkeypatch)
    with pytest.raises(Trap, match='exact boundaries'):
        observer.observe(evidence.CREATE_ENTRY + 2)
    assert reads == []
    image[0x1D3FD4] ^= 1
    with pytest.raises(Trap, match='live creation fingerprint'):
        observer.observe(evidence.CREATE_ENTRY)
    assert reads == [(evidence.CREATE_ENTRY, 0xC0)]
    assert observer.snapshot()['counts']['creation_attempts'] == 0
    machine.profile = OT208Profile()
    with pytest.raises(Trap, match='exact unlocked image'):
        evidence.NativeTaskEvidence(machine)
    machine.profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000)
    machine.firmware.data += b'!'
    with pytest.raises(Trap, match='exact unlocked image'):
        evidence.NativeTaskEvidence(machine)


def test_copied_scheduler_code_is_checked_in_live_sram(monkeypatch):
    observer, _, _, _, sram, _, _ = fixture(monkeypatch)
    sram[0x494] ^= 1
    with pytest.raises(Trap, match='live scheduler fingerprint'):
        observer.observe(evidence.DISPATCH_ENTRY)
    assert observer.snapshot()['counts']['dispatch_entries'] == 0


def test_immutable_fingerprint_is_checked_separately_from_image_identity(monkeypatch):
    _, machine, _, _, _, _, _ = fixture(monkeypatch)
    bad = dict(evidence.FINGERPRINTS)
    address, offset, size, _ = bad['creation']
    bad['creation'] = address, offset, size, '0' * 64
    monkeypatch.setattr(evidence, 'FINGERPRINTS', bad)
    with pytest.raises(Trap, match='immutable creation fingerprint'):
        evidence.NativeTaskEvidence(machine)


def test_real_strict_unlocked_boot_creates_tasks_without_dispatch_claim():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.machine import OT208Machine
    from unicorn import UC_HOOK_CODE
    machine = OT208Machine(path, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000))
    observer = evidence.NativeTaskEvidence(machine)
    for pc in observer.hook_pcs:
        machine.uc.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: observer.observe(address),
                            begin=pc, end=pc)
    with pytest.raises(Trap, match='essential enabled cipher output'):
        machine.run(1000)
    assert machine.display.frame_count == 1
    assert observer.snapshot()['counts'] == dict(creation_attempts=24, creation_returns=24,
                                                confirmed_creations=24, scheduler_entries=0,
                                                dispatch_entries=0, confirmed_dispatches=0,
                                                key_worker_entries=0)
    created = {event['attempt']['name']: event for event in observer.recent
               if event['kind'] == 'task_creation_return'}
    assert {'MMI', 'NVRAM', 'DRVKBD'} <= created.keys()
    keyboard = created['DRVKBD']
    assert keyboard['errors'] == []
    assert keyboard['tcb_pointer'] == 0x29B4C
    assert keyboard['attempt']['requested_stack_size'] == 0x300
    assert keyboard['tcb']['stack_size'] == 0x2F8  # native alignment consumes eight bytes
    assert keyboard['tcb']['entry'] == 0x081D4701 and keyboard['tcb']['priority'] == 0x55
