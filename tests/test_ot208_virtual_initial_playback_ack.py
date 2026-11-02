"""Explicit candidate tests; no approved policy or live DSP reply is implied."""
import copy
import hashlib
import os
from pathlib import Path
import json
import struct

import pytest

from ot208 import virtual_initial_playback_ack as virtual
from phoneemu.errors import Trap


def build_context(image):
    # Deliberately synthetic ordinary-state/callback fixtures for guard tests.
    # The external regression below separately checks the real poll context.
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    regs = dict(enumerate((0x58000400, 0x40006594, 0x20, 2, 0x2BD, 1,
        0x08247F90, 0, 0, 0, 0x274B0, 0x280A4, 0x081AB889,
        virtual.FRAME_SP, 0x08101B23, virtual.READ_PC)))
    struct.pack_into('<I', sram, 0x6594, virtual.MED_TCB)
    struct.pack_into('<I4s', low, virtual.MED_TCB + 0xC, 0x5441534B, b'MED\0')
    struct.pack_into('<I', low, virtual.MED_TCB + 0x24, 0x274B0)
    struct.pack_into('<I', low, virtual.MED_TCB + 0x30, 0xBF8)
    struct.pack_into('<I', low, virtual.MED_TCB + 0x80, virtual.MED_TCB)
    for offset, value in virtual.SAVED_RETURNS:
        struct.pack_into('<I', low, virtual.FRAME_SP + offset, value)
    struct.pack_into('<6I', low, 0x45BAC, 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
    struct.pack_into('<I', sram, virtual.KERNEL_CLOCK - 0x40000000, 200)
    afe = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, mcu_start_requests=1, pending_engine_request=True,
        mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1,
        captured_start=dict(address=0x80400020, width=2, value=1, pc=0x081845A2),
        captured_configuration_read=dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4),
        captured_configuration_reassert=dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))
    vbi = dict(enabled=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, mcu_notification_requests=1, pending_notification=True,
        captured_request=dict(address=0x80320004, width=2, value=0x838, pc=0x08184B86))
    recent = [dict(operation='read', address=virtual.ADDRESS, width=2),
              dict(operation='write', address=virtual.ADDRESS, width=2, pc=virtual.REQUEST_PC),
              dict(operation='read', address=virtual.ADDRESS, width=2)]
    sherif = dict(enabled=True, active=True, firmware_sha256=virtual.UNLOCKED_IMAGE_SHA256,
                  counts=dict(writes=100), recent=recent)
    reads, clock, authored = [], {'now': 10000}, [1, 0xFFFF]

    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('candidate accessed device or unbounded memory')

    args = dict(memory_read=read, registers=regs.__getitem__, authored_word=lambda: tuple(authored),
        sherif_snapshot=lambda: sherif, afe_start_snapshot=lambda: afe,
        vbi_snapshot=lambda: vbi, device_clock=lambda: clock['now'])
    return dict(model=virtual.VirtualInitialPlaybackAck(image, **args), args=args, image=live,
        low=low, sram=sram, regs=regs, afe=afe, vbi=vbi, sherif=sherif,
        reads=reads, clock=clock, authored=authored)


@pytest.fixture
def context(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(virtual, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    return build_context(image)


def read(c, **changes):
    args = dict(address=virtual.ADDRESS, width=2, pc=virtual.READ_PC, sp=virtual.FRAME_SP)
    args.update(changes)
    return c['model'].read_override(**args)


def test_disabled_candidate_delegates_without_inspection_or_input_credit_even_after_capture(context):
    c = context
    assert read(c) is None and not c['reads']
    c['model'].capture_existing_request()
    c['reads'].clear()
    before = c['model'].snapshot()
    assert read(c) is None and read(c, width=4, pc=0) is None
    assert not c['reads'] and c['model'].snapshot() == before
    assert before['recorded_native_requests'] == 1 and before['issued_test_inputs'] == 0


def test_synthetic_held_candidate_supplies_one_test2_and_never_mutates_word1(context):
    c = context
    before = bytes(c['low']), bytes(c['sram']), tuple(c['authored']), copy.deepcopy(c['sherif'])
    c['model'].capture_existing_request()
    c['model'].enabled = True  # Isolated unit test only; not a profile selection.
    assert read(c) == 2
    assert (bytes(c['low']), bytes(c['sram']), tuple(c['authored']), c['sherif']) == before
    assert c['model'].snapshot()['issued_test_inputs'] == 1
    with pytest.raises(Trap): read(c)
    c['model'].enabled = False
    with pytest.raises(Trap): read(c)
    with pytest.raises(Trap): c['model'].capture_existing_request()
    assert c['model'].write_override(virtual.ADDRESS, 2, 1, pc=virtual.REQUEST_PC) is False


def test_synthetic_observed_request_delegates_initial1_then_requires_native_two_tick_progress(context):
    c = context
    c['regs'].update({0: 1, 4: 0x58000400, 5: 0, 15: virtual.REQUEST_PC})
    c['sherif']['recent'].pop()
    assert c['model'].observe_native_request(virtual.ADDRESS, 2, 1,
        pc=virtual.REQUEST_PC, sp=virtual.FRAME_SP)
    c['model'].enabled = True
    c['regs'].update({0: 0x58000400, 4: 0x2BD, 15: virtual.READ_PC})
    assert read(c) is None
    assert c['model'].snapshot()['issued_test_inputs'] == 0
    c['sherif']['recent'].append(dict(operation='read', address=virtual.ADDRESS, width=2))
    c['regs'][5] = 1
    c['clock']['now'] += 200
    struct.pack_into('<I', c['sram'], virtual.KERNEL_CLOCK - 0x40000000, 202)
    assert read(c) == 2 and c['authored'] == [1, 0xFFFF]
    assert c['model'].observe_native_request(virtual.ADDRESS, 2, 1,
        pc=virtual.REQUEST_PC, sp=virtual.FRAME_SP) is False
    assert c['model'].snapshot()['invalidating_native_write']


def test_synthetic_enabled_from_reset_delegates_known_precondition_then_follows_native_request_sleep(context):
    c = context
    c['model'] = virtual.VirtualInitialPlaybackAck(c['image'], **c['args'], enabled=True)
    c['authored'][0] = 0
    before = c['model'].snapshot()
    assert read(c, pc=virtual.PRECONDITION_PC) is None
    assert not c['reads'] and c['model'].snapshot() == before
    assert c['authored'] == [0, 0xFFFF]
    # Explicit synthetic native-store metadata: after the unchanged firmware
    # checks control0, its authoritative owner records the real request1.
    c['authored'][0] = 1
    c['regs'].update({0: 1, 4: 0x58000400, 5: 0, 15: virtual.REQUEST_PC})
    c['sherif']['recent'].pop()
    assert c['model'].observe_native_request(virtual.ADDRESS, 2, 1,
        pc=virtual.REQUEST_PC, sp=virtual.FRAME_SP)
    c['regs'].update({0: 0x58000400, 4: 0x2BD, 15: virtual.READ_PC})
    assert read(c) is None
    assert c['model'].snapshot()['issued_test_inputs'] == 0
    c['sherif']['recent'].append(dict(operation='read', address=virtual.ADDRESS, width=2))
    c['regs'][5] = 1
    c['clock']['now'] += 200
    struct.pack_into('<I', c['sram'], virtual.KERNEL_CLOCK - 0x40000000, 202)
    assert read(c) == 2
    assert c['authored'] == [1, 0xFFFF]
    with pytest.raises(Trap): read(c, pc=virtual.PRECONDITION_PC)


@pytest.mark.parametrize('width,pc', [(1, virtual.PRECONDITION_PC), (4, virtual.PRECONDITION_PC),
    (True, virtual.PRECONDITION_PC), (2, virtual.PRECONDITION_PC + 2), (2, virtual.READ_PC)])
def test_enabled_pre_request_delegate_is_exact_width_and_native_consumer(context, width, pc):
    c = context
    c['model'].enabled = True
    with pytest.raises(Trap): read(c, width=width, pc=pc)
    assert not c['reads'] and c['model'].snapshot()['recorded_native_requests'] == 0
    assert c['model'].snapshot()['issued_test_inputs'] == 0


def test_precondition_read_cannot_delegate_after_the_request_is_owned(context):
    c = context
    c['model'].capture_existing_request()
    c['model'].enabled = True
    with pytest.raises(Trap): read(c, pc=virtual.PRECONDITION_PC)
    assert c['model'].snapshot()['issued_test_inputs'] == 0


def observed_context(c):
    """Synthetic source-cold metadata, explicitly distinct from a live store."""
    c['regs'].update({0: 1, 4: 0x58000400, 5: 0, 15: virtual.REQUEST_PC})
    c['sherif']['recent'].pop()
    assert c['model'].observe_native_request(virtual.ADDRESS, 2, 1,
        pc=virtual.REQUEST_PC, sp=virtual.FRAME_SP)
    c['model'].enabled = True
    c['regs'].update({0: 0x58000400, 4: 0x2BD, 5: 1, 15: virtual.READ_PC})
    c['clock']['now'] += 200
    struct.pack_into('<I', c['sram'], virtual.KERNEL_CLOCK - 0x40000000, 202)


def rolled_history(c):
    # A contiguous bounded suffix fixture after the observed request aged out.
    c['sherif']['recent'][:] = [dict(operation='write', address=0x58000300,
        width=2, pc=0x08000000) for _ in range(64)]
    c['sherif']['counts']['writes'] += 64


def test_synthetic_observed_request_survives_real_owner_history_rollover(context):
    c = context
    observed_context(c)
    rolled_history(c)
    before = tuple(c['authored']), copy.deepcopy(c['sherif'])
    assert read(c) == 2
    assert (tuple(c['authored']), c['sherif']) == before
    assert c['model'].snapshot()['request']['write_ordinal'] == 100


def test_synthetic_prior_native_initialization_does_not_poison_or_credit_the_first_request(context):
    c = context
    before = c['model'].snapshot()
    assert c['model'].observe_native_request(virtual.ADDRESS, 2, 0, pc=0x08187778) is False
    assert c['model'].snapshot() == before
    observed_context(c)
    c['sherif']['recent'].append(dict(operation='read', address=virtual.ADDRESS, width=2))
    assert read(c) == 2


@pytest.mark.parametrize('failure', ['rewrite_other_pc', 'rewrite_same_pc', 'partial_suffix',
    'other_word_write_hidden', 'counter_regressed', 'extra_read', 'kernel_tick', 'kernel_wrap'])
def test_synthetic_rollover_keeps_rewrites_gaps_extra_polls_and_wrong_epochs_diagnostic(context, failure):
    c = context
    observed_context(c)
    rolled_history(c)
    if failure.startswith('rewrite_'):
        pc = virtual.REQUEST_PC if failure == 'rewrite_same_pc' else virtual.REQUEST_PC + 2
        assert c['model'].observe_native_request(virtual.ADDRESS, 2, 1,
            pc=pc, sp=virtual.FRAME_SP) is False
    elif failure == 'partial_suffix': c['sherif']['recent'].pop()
    elif failure == 'other_word_write_hidden':
        c['sherif']['recent'][-1].update(address=virtual.ADDRESS, pc=virtual.REQUEST_PC + 2)
    elif failure == 'counter_regressed': c['sherif']['counts']['writes'] = 99
    elif failure == 'extra_read':
        c['sherif']['recent'][-2:] = [dict(operation='read', address=virtual.ADDRESS, width=2)] * 2
    else:
        struct.pack_into('<I', c['sram'], virtual.KERNEL_CLOCK - 0x40000000,
            201 if failure == 'kernel_tick' else 0)
    with pytest.raises(Trap): read(c)
    assert c['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'pc', 'sp', 'iteration', 'lr',
    'timer_active', 'timer_remaining', 'task', 'frame', 'code', 'audio_queue', 'word', 'mask',
    'afe', 'afe_record', 'vbi', 'producer', 'missing_history', 'new_write', 'extra_read', 'write_count'])
def test_synthetic_held_binding_rejects_unproved_context_without_publishing(context, failure):
    c = context
    changes = {}
    if failure in ('width', 'bool_width', 'pc', 'sp'):
        c['model'].capture_existing_request()
        c['model'].enabled = True
        changes[{'bool_width': 'width'}.get(failure, failure)] = dict(width=4, bool_width=True, pc=0, sp=0)[failure]
    elif failure == 'iteration': c['regs'][5] = 2
    elif failure == 'lr': c['regs'][14] ^= 2
    elif failure == 'timer_active': struct.pack_into('<I', c['low'], virtual.MED_TCB + 0x74, 1)
    elif failure == 'timer_remaining': struct.pack_into('<I', c['low'], virtual.MED_TCB + 0x7C, 1)
    elif failure == 'task': c['sram'][0x6594] ^= 4
    elif failure == 'frame': c['low'][virtual.FRAME_SP + 0xC] ^= 2
    elif failure == 'code': c['image'][virtual.CODE_WINDOWS[0][0] - 0x08000000] ^= 1
    elif failure == 'audio_queue': c['low'][0x45BB8] ^= 1
    elif failure == 'word': c['authored'][0] = 2
    elif failure == 'mask': c['authored'][1] = 0xFFFE
    elif failure == 'afe': c['afe']['pending_engine_request'] = False
    elif failure == 'afe_record': c['afe']['captured_start']['pc'] ^= 2
    elif failure == 'vbi': c['vbi']['captured_request']['value'] = 0x839
    elif failure == 'producer': c['sherif']['recent'][1]['pc'] ^= 2
    elif failure == 'missing_history': c['sherif']['recent'] = c['sherif']['recent'][2:]
    elif failure == 'new_write': c['sherif']['recent'].append(dict(c['sherif']['recent'][1]))
    elif failure == 'extra_read': c['sherif']['recent'].append(dict(c['sherif']['recent'][0]))
    elif failure == 'write_count': c['sherif']['counts']['writes'] = True
    with pytest.raises(Trap):
        read(c, **changes) if changes else c['model'].capture_existing_request()
    assert c['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('failure', ['device_tick', 'kernel_tick', 'same_value_rewrite', 'predecessor'])
def test_synthetic_held_token_cannot_move_epochs_or_bind_to_a_later_same_value_write(context, failure):
    c = context
    c['model'].capture_existing_request()
    c['model'].enabled = True
    if failure == 'device_tick': c['clock']['now'] += 1
    elif failure == 'kernel_tick': struct.pack_into('<I', c['sram'], virtual.KERNEL_CLOCK - 0x40000000, 201)
    elif failure == 'same_value_rewrite': c['sherif']['counts']['writes'] += 1
    else: c['vbi']['captured_request']['proof'] = {'changed': True}
    with pytest.raises(Trap): read(c)
    assert c['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('field', ['enabled', 'image', 'memory_read', 'registers', 'authored_word',
    'sherif_snapshot', 'afe_start_snapshot', 'vbi_snapshot', 'device_clock'])
def test_constructor_validation_is_strict(context, field):
    args = dict(firmware_data=context['image'], **context['args'])
    if field == 'enabled': args['enabled'] = 1
    elif field == 'image': args['firmware_data'] = b'\0' * 0x400000
    else: args[field] = None
    with pytest.raises(ValueError): virtual.VirtualInitialPlaybackAck(**args)


def test_snapshot_is_detached_and_unowned_addresses_do_not_inspect(context):
    c = context
    assert read(c, address=virtual.ADDRESS - 2) is None and not c['reads']
    c['model'].capture_existing_request()
    state = c['model'].snapshot()
    state['request']['frame_sha256'] = 'caller changed copy'
    assert c['model'].snapshot()['request']['frame_sha256'] != 'caller changed copy'


def test_actual_fresh_poll_stays_disabled_and_rejects_missing_current_request_history():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PLAYBACK_ACK_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and real playback-poll checkpoint are not configured')
    from ot208.variant import load_unlocked
    root = Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    c = build_context(load_unlocked(path)[0].data)
    c['low'][:] = (root / 'low-ram.bin').read_bytes()
    c['sram'][:] = (root / 'sram.bin').read_bytes()
    c['regs'].update(dict(enumerate(diagnostic['registers']['registers'])))
    c['afe'].clear(); c['afe'].update(diagnostic['afe_pending_audio_start'])
    c['vbi'].clear(); c['vbi'].update(diagnostic['vbi_pending_audio_notification'])
    c['sherif'].clear(); c['sherif'].update(diagnostic['known_mcu_sherif'])
    words = json.loads((root / 'sherif-authored-words.json').read_text())
    assert words[hex(virtual.ADDRESS)] == 1
    c['clock']['now'] = diagnostic['device_clock_ticks']
    assert c['model']._context(virtual.READ_PC, virtual.FRAME_SP, poll=True)
    c['reads'].clear()
    assert read(c) is None and not c['reads']
    with pytest.raises(Trap, match='history is missing or changed'):
        c['model'].capture_existing_request()
    assert c['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('enabled', [False, True])
def test_actual_unchanged_native_poll_branch_with_explicit_synthetic_retained_history(enabled):
    """Native branch execution; history fixture is NOT a live eligibility claim."""
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PLAYBACK_ACK_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and real playback-poll checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    cpu.mem_write(0, low)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40000000, sram)
    cpu.mem_write(virtual.ADDRESS, b'\x01\0')
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    sherif = copy.deepcopy(diagnostic['known_mcu_sherif'])
    # Explicit synthetic guard fixture: the real current suffix has lost these
    # records and is independently required to reject bootstrap above.
    sherif['recent'] = [dict(operation='read', address=virtual.ADDRESS, width=2),
        dict(operation='write', address=virtual.ADDRESS, width=2, pc=virtual.REQUEST_PC),
        dict(operation='read', address=virtual.ADDRESS, width=2)]
    authored = (1, 0xFFFF)
    owner = virtual.VirtualInitialPlaybackAck(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), authored_word=lambda: authored,
        sherif_snapshot=lambda: sherif, afe_start_snapshot=lambda: diagnostic['afe_pending_audio_start'],
        vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'],
        device_clock=lambda: diagnostic['device_clock_ticks'])
    if enabled:
        owner.capture_existing_request()
        owner.enabled = True  # Isolated candidate test; no live/profile selection.
    reads = []
    expected_stop = 0x08188142 if enabled else 0x08188134
    def code(cpu, pc, width, user):
        if pc == expected_stop:
            # This mapped bus cell is temporary transport, not authoritative
            # SHERIF storage. The candidate never writes the actual owner word.
            cpu.mem_write(virtual.ADDRESS, b'\x01\0')
            cpu.emu_stop()
    def read_bus(cpu, access, address, width, value, user):
        result = owner.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        reads.append((address, width, result))
        cpu.mem_write(address, (authored[0] if result is None else result).to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read_bus, begin=virtual.ADDRESS, end=virtual.ADDRESS + 1)
    cpu.emu_start(virtual.READ_PC | 1, 0, count=30)
    assert cpu.reg_read(ids[15]) == expected_stop
    assert reads == [(virtual.ADDRESS, 2, 2 if enabled else None)]
    assert owner.snapshot()['issued_test_inputs'] == int(enabled)
    assert authored == (1, 0xFFFF) and bytes(cpu.mem_read(virtual.ADDRESS, 2)) == b'\x01\0'
    assert bytes(cpu.mem_read(0, len(low))) == low
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image


def test_unchanged_native_precondition_request_and_first_sleep_with_explicit_entry_fixture():
    """Constructed entry state; the native instructions create the request proof."""
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PLAYBACK_ACK_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and real playback-poll checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    cpu.mem_write(0, low)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x40000000, sram)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    # Explicit fixture changes, not a recovered earlier CPU checkpoint: enter
    # the unchanged precondition with its documented base and initial counter.
    cpu.reg_write(ids[4], 0x58000400)
    cpu.reg_write(ids[5], 0)
    authored, accesses = [0, 0xFFFF], []
    sherif = copy.deepcopy(diagnostic['known_mcu_sherif'])
    sherif['recent'] = []
    owner = virtual.VirtualInitialPlaybackAck(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), authored_word=lambda: tuple(authored),
        sherif_snapshot=lambda: sherif, afe_start_snapshot=lambda: diagnostic['afe_pending_audio_start'],
        vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'],
        device_clock=lambda: diagnostic['device_clock_ticks'], enabled=True)
    def code(cpu, pc, width, user):
        if pc == 0x08188136: cpu.emu_stop()
    def read_bus(cpu, access, address, width, value, user):
        pc = cpu.reg_read(ids[15])
        assert owner.read_override(address, width, pc=pc, sp=cpu.reg_read(ids[13])) is None
        cpu.mem_write(address, authored[0].to_bytes(width, 'little'))
        sherif['recent'].append(dict(operation='read', address=address, width=width))
        accesses.append(('read', pc, authored[0]))
    def write_bus(cpu, access, address, width, value, user):
        pc = cpu.reg_read(ids[15])
        authored[0] = value  # Exact native MCU output, not a candidate reply.
        sherif['counts']['writes'] += 1
        sherif['recent'].append(dict(operation='write', address=address, width=width, pc=pc))
        assert owner.observe_native_request(address, width, value, pc=pc, sp=cpu.reg_read(ids[13]))
        accesses.append(('write', pc, value))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read_bus, begin=virtual.ADDRESS, end=virtual.ADDRESS + 1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write_bus, begin=virtual.ADDRESS, end=virtual.ADDRESS + 1)
    cpu.emu_start(virtual.PRECONDITION_PC | 1, 0, count=50)
    assert cpu.reg_read(ids[15]) == 0x08188136 and cpu.reg_read(ids[0]) == 2
    assert accesses == [('read', virtual.PRECONDITION_PC, 0),
        ('write', virtual.REQUEST_PC, 1), ('read', virtual.READ_PC, 1)]
    assert owner.snapshot()['recorded_native_requests'] == 1
    assert owner.snapshot()['issued_test_inputs'] == 0 and authored == [1, 0xFFFF]
    assert bytes(cpu.mem_read(0, len(low))) == low
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
