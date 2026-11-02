"""Explicit virtual input cannot mutate SHERIF or bypass exact provenance."""
import hashlib
import os
import struct

import pytest

from ot208 import virtual_frame_marker as virtual
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_bfe_failure_restore import failure_metadata


SP = 0x40005C44


def build_context(image):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    for destination, source, size in ((virtual.PRODUCER, virtual.PRODUCER_SOURCE, virtual.PRODUCER_SIZE),
            (virtual.FRAME_CALLER, virtual.FRAME_CALLER_SOURCE, virtual.FRAME_CALLER_SIZE),
            (virtual.CALLER, virtual.CALLER_SOURCE, virtual.CALLER_SIZE)):
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[
            source - 0x08000000:source - 0x08000000 + size]
    struct.pack_into('<I', sram, SP - 0x40000000 + 4, virtual.SAVED_RETURN)
    struct.pack_into('<I', sram, SP - 0x40000000 + 0x2C, virtual.OUTER_RETURN)
    low[0x459EC] = 12
    low[0x459C8:0x459CA] = b'\xFF\x7F'
    regs = {0: 0x50000220, 1: virtual.CONSUMER | 1, 3: 0x12, 4: 0xB9E28, 5: 1,
            6: 0x08230D24, 7: 0x08230C28, 13: SP, 14: virtual.SAVED_RETURN}
    marker = dict(enabled=True, issued=True, sequence_pending=False,
        discarded_register_and_flags_verified=True, board_store_validated=True, global_store_observed=True)
    sherif = dict(enabled=True, active=True, firmware_sha256=virtual.UNLOCKED_SHA256)
    words, mask = {virtual.ADDRESS: 1}, [0xFFFF]
    fault = failure_metadata(SP - 0x40, virtual.UNLOCKED_SHA256)
    restore = dict(enabled=True, issued=True, sequence_pending=False, discarded_register_verified=True,
        board_echo_validated=True, global_echo_observed=True, persistent_unknown_lanes_preserved=True,
        read_pc=0x080EB4AE)
    backup = dict(enabled=True, issued=True, sequence_pending=False, discarded_register_and_flags_verified=True,
        initial_stores_observed=2, unknown_byte_mask=2, unknown_bit_mask=0xE000,
        known_overwrite_bytes=0, failure_restore=restore)
    reads = []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('review candidate accessed device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, marker_snapshot=lambda: marker,
        sherif_snapshot=lambda: sherif, known_words=lambda: dict(words), word_known_mask=lambda a: mask[0],
        failure_snapshot=lambda: fault, backup_snapshot=lambda: backup)
    model = virtual.VirtualFrameMarkerInput(image, enabled=True, **args)
    return dict(model=model, args=args, image=live, low=low, sram=sram, regs=regs, marker=marker,
                sherif=sherif, words=words, mask=mask, fault=fault, backup=backup, restore=restore, reads=reads)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def issue(context, **changes):
    args = dict(address=virtual.ADDRESS, width=2, pc=virtual.READ_PC, sp=SP)
    args.update(changes)
    return context['model'].read_override(**args)


def test_disabled_default_does_not_inspect_or_supply_any_runtime_input(context):
    def unexpected(*args):
        raise AssertionError('disabled review candidate consulted runtime state')
    args = {key: unexpected for key in context['args']}
    model = virtual.VirtualFrameMarkerInput(context['image'], **args)
    context['model'] = model
    assert issue(context) is None and model.snapshot()['issued_test_inputs'] == 0
    assert 'default strict' in model.snapshot()['selection']


def test_one_explicit_test_input_leaves_actual_fully_known_mcu_word_and_ram_unchanged(context):
    before = bytes(context['low']), bytes(context['sram']), dict(context['words']), context['mask'][0]
    assert issue(context, pc=virtual.READ_PC + 2) is None
    assert issue(context) == 0x1234 and not context['model'].sequence_pending
    assert (bytes(context['low']), bytes(context['sram']), dict(context['words']), context['mask'][0]) == before
    assert context['model'].snapshot()['issued_test_inputs'] == 1
    assert context['model'].write_override(virtual.ADDRESS, 2, 0, pc=0) is False
    assert issue(context, pc=virtual.READ_PC + 2) is None
    with pytest.raises(Trap, match='only one exact'):
        issue(context)
    assert context['words'][virtual.ADDRESS] == 1 and context['mask'][0] == 0xFFFF


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(pc=float(virtual.READ_PC)), dict(address=float(virtual.ADDRESS)), dict(sp=None),
    dict(sp=SP + 2), dict(sp=0x50000000), dict(sp=0x40000000)])
def test_candidate_requires_exact_bus_types_and_bounded_pre_sub_frame(context, changes):
    with pytest.raises(Trap): issue(context, **changes)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('failure', ['producer_store', 'producer_discard', 'sherif', 'unknown_mask', 'wrong_word',
    'fault_count', 'fault_frame', 'fault_value', 'fault_pending', 'restore', 'backup_unknown', 'backup_overwrite',
    'consumer', 'consumer_literal', 'producer_code', 'frame_caller', 'dispatcher', 'saved_return', 'outer_return',
    'state12', 'measurement_shadow', 'override', 'trace', 'r0', 'r1', 'r3', 'r4', 'r5', 'r6', 'r7', 'lr'])
def test_all_native_provenance_state_and_source_guards_are_required(context, failure):
    if failure == 'producer_store': context['marker']['global_store_observed'] = False
    elif failure == 'producer_discard': context['marker']['discarded_register_and_flags_verified'] = False
    elif failure == 'sherif': context['sherif']['active'] = False
    elif failure == 'unknown_mask': context['mask'][0] = 0
    elif failure == 'wrong_word': context['words'][virtual.ADDRESS] = 0
    elif failure == 'fault_count': context['fault']['issued_test_words'] = 2
    elif failure == 'fault_frame': context['fault']['frame_sp'] += 4
    elif failure == 'fault_value': context['fault']['values'][0]['value'] = 0
    elif failure == 'fault_pending': context['fault']['sequence_pending'] = True
    elif failure == 'restore': context['restore']['board_echo_validated'] = False
    elif failure == 'backup_unknown': context['backup']['unknown_bit_mask'] = 0
    elif failure == 'backup_overwrite': context['backup']['known_overwrite_bytes'] = 1
    elif failure in ('consumer', 'consumer_literal'):
        context['image'][0x197418 if failure == 'consumer' else 0x1974AC] ^= 1
    elif failure in ('producer_code', 'frame_caller', 'dispatcher', 'saved_return', 'outer_return'):
        offset = dict(producer_code=virtual.PRODUCER - 0x40000000,
            frame_caller=virtual.FRAME_CALLER - 0x40000000, dispatcher=virtual.CALLER - 0x40000000,
            saved_return=SP - 0x40000000 + 4, outer_return=SP - 0x40000000 + 0x2C)[failure]
        context['sram'][offset] ^= 1
    elif failure in ('state12', 'measurement_shadow', 'override', 'trace'):
        context['low'][dict(state12=0x459EC, measurement_shadow=0x459C8, override=0xB9E36, trace=0x5FA0)[failure]] ^= 1
    else: context['regs'][14 if failure == 'lr' else int(failure[1:])] ^= 1
    with pytest.raises(Trap): issue(context)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


def test_real_native_consumer_takes_benign_branch_only_for_the_explicit_virtual_test_input():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    context = build_context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, data in ((0, context['low']), (0x08000000, image), (0x40000000, context['sram'])):
        cpu.mem_map(address, len(data)); cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x50000000, 0x1000)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n, value in context['regs'].items(): cpu.reg_write(ids[n], value)
    cpu.reg_write(arm.UC_ARM_REG_SP, SP + 8)  # Native PUSH produces the guarded read frame.
    args = context['args'] | dict(memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n]))
    model = virtual.VirtualFrameMarkerInput(image, enabled=True, **args)
    stops, reads, writes = [], [], []
    def code(cpu, pc, width, user):
        if pc in (0x081D3EAC, virtual.SAVED_RETURN & ~1):
            stops.append(pc); cpu.emu_stop()
    def read(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            response = model.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            assert response == 0x1234 and address == virtual.ADDRESS
            cpu.mem_write(address, struct.pack('<H', response)); reads.append((address, width))
    def write(cpu, access, address, width, value, user):
        if address >= 0x50000000: writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_CODE, code); cpu.hook_add(UC_HOOK_MEM_READ, read); cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(virtual.CONSUMER | 1, 0x081D3EAE, count=100)
    assert stops == [virtual.SAVED_RETURN & ~1] and reads == [(virtual.ADDRESS, 2)] and not writes
    assert cpu.reg_read(arm.UC_ARM_REG_SP) == SP + 8
    assert context['words'][virtual.ADDRESS] == 1 and context['mask'][0] == 0xFFFF
    assert cpu.mem_read(0xB9E36, 2) == b'\0\0'
    assert model.snapshot()['issued_test_inputs'] == 1 and not model.sequence_pending
    assert 'default strict' in model.snapshot()['selection']
