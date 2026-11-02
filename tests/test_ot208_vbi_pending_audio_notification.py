"""Only the native notification request is captured; no interrupt is delivered."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct

import pytest

from ot208 import vbi_pending_audio_notification as vbi
from phoneemu.errors import Trap


def word_digest(words):
    return hashlib.sha256(b''.join(struct.pack('<IH', address, value)
        for address, value in sorted(words.items()))).hexdigest()


@pytest.fixture
def context(monkeypatch):
    image, low, sram = bytearray(b'\xA5' * 0x400000), bytearray(0x100000), bytearray(0xA000)
    row = (10, 10, 0x424F)
    struct.pack_into('<3H', image, vbi.IDLE_ROW - 0x08000000, *row)
    monkeypatch.setattr(vbi, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    struct.pack_into('<6I', low, 0x45BAC, 0, 0, 1, 1, 0x08184AF9, 0x20040)
    struct.pack_into('<5I', sram, vbi.FRAME_SP - 0x40000000 + 0x14,
                    0x45BAC, 1, 0x580002A4, 0, 0x080D977F)
    registers = {n: 0x12340000 + n for n in range(16)}
    registers.update({0: 0x838, 1: 0x80320000, 2: 10, 3: 10, 4: 0x360,
        5: 2, 6: 64, 7: 64, 13: vbi.FRAME_SP, 14: 0x08184B83, 15: vbi.STORE_PC})
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('notification guard attempted an unsupported input read')
    afe = dict(enabled=True, firmware_sha256=vbi.UNLOCKED_IMAGE_SHA256,
        mcu_start_requests=1, pending_engine_request=True, mcu_configuration_reads=1,
        mcu_configuration_reasserts=1, shared_operation_bus_word=1,
        captured_start=dict(address=0x80400020, width=2, value=1, pc=0x081845A2),
        captured_configuration_read=dict(address=0x80400024, width=2, value=0x900, pc=0x081845A4),
        captured_configuration_reassert=dict(address=0x80400024, width=2, value=0x900, pc=0x081845B0))
    words = {address: row[index - 5] if value is None else value
        for index, (address, value, pc) in enumerate(vbi.PREFIX_OUTPUTS)}
    sherif = dict(enabled=True, active=True, firmware_sha256=vbi.UNLOCKED_IMAGE_SHA256,
        known_word_count=len(words), full_known_words_sha256=word_digest(words),
        recent=[dict(operation='write', address=address, width=2, pc=pc)
                for address, value, pc in vbi.PREFIX_OUTPUTS])
    args = dict(memory_read=read, registers=registers.__getitem__,
        afe_start_snapshot=lambda: copy.deepcopy(afe), sherif_snapshot=lambda: copy.deepcopy(sherif),
        sherif_words=lambda: dict(words))
    return dict(image=image, low=low, sram=sram, regs=registers, reads=reads,
        afe=afe, words=words, sherif=sherif, args=args,
        policy=vbi.VBIPendingAudioNotification(image, enabled=True, **args))


def issue(context, **changes):
    args = dict(address=vbi.PORT, width=2, value=0x838, pc=vbi.STORE_PC, sp=vbi.FRAME_SP)
    args.update(changes)
    return context['policy'].write_override(**args)


def test_default_is_disabled_and_does_not_consult_runtime_inputs(context):
    context['policy'] = vbi.VBIPendingAudioNotification(context['image'], **context['args'])
    assert not issue(context)
    assert context['policy'].read_override(vbi.PORT, 2) is None
    assert context['reads'] == []


def test_exact_notification_is_pending_without_guest_changes_results_or_irqs(context):
    before = (bytes(context['low']), bytes(context['sram']), copy.deepcopy(context['afe']),
              dict(context['words']), copy.deepcopy(context['sherif']))
    assert issue(context)
    state = context['policy'].snapshot()
    assert state['mcu_notification_requests'] == 1 and state['pending_notification'] is True
    assert state['captured_request']['value'] == 0x838
    assert len(state['captured_request']['proof']['native_parameter_prefix']) == 9
    assert state['captured_request']['proof']['sherif_known_words_sha256'] == word_digest(context['words'])
    assert 'none generated' in state['dsp_and_mcu_interrupt_delivery']
    assert 'no response or completion' in state['dsp_processing_samples_results_acknowledgements']
    assert 'no reset0, readiness2' in state['playback_control_5800041c']
    assert not context['policy'].sequence_pending
    assert (bytes(context['low']), bytes(context['sram']), context['afe'], context['words'], context['sherif']) == before
    state['captured_request']['proof']['native_parameter_prefix'][0]['value'] = 0
    assert context['policy'].snapshot()['captured_request']['proof']['native_parameter_prefix'][0]['value'] == 2


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(width=2.0),
    dict(value=0x839), dict(value=0), dict(value=True), dict(value=0x838 + 0.0),
    dict(address=vbi.PORT + 4), dict(pc=vbi.STORE_PC + 2), dict(sp=vbi.FRAME_SP + 4)])
def test_width_value_port_pc_and_frame_must_be_exact_before_capture(context, changes):
    before = context['policy'].snapshot()
    with pytest.raises(Trap): issue(context, **changes)
    assert context['policy'].snapshot() == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_relevant_notification_operands_and_caller_registers_are_required(context, register):
    context['regs'][register] ^= 1
    with pytest.raises(Trap): issue(context)
    assert context['policy'].snapshot()['mcu_notification_requests'] == 0


def test_unrelated_saved_registers_and_unused_stack_locals_are_not_pinned(context):
    for register in range(8, 13): context['regs'][register] = register
    offset = vbi.FRAME_SP - 0x40000000
    context['sram'][offset:offset + 0x14] = b'\xCC' * 0x14
    assert issue(context)


@pytest.mark.parametrize('address', [0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8, 0x45BBC, 0x45BC0, 0x45B78])
def test_consumed_packet_callback_and_current_am_state_are_required(context, address):
    context['low'][address] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('offset', [0x14, 0x18, 0x1C, 0x20, 0x24])
def test_saved_dispatcher_context_is_required(context, offset):
    context['sram'][vbi.FRAME_SP - 0x40000000 + offset] ^= 1
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('address', [window[0] for window in vbi.CODE_WINDOWS])
def test_code_literals_and_selected_idle_table_row_must_match_external_image(context, address):
    context['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='changed'): issue(context)


@pytest.mark.parametrize('key,value', [('enabled', False), ('mcu_start_requests', 0),
    ('mcu_start_requests', True), ('pending_engine_request', False), ('mcu_configuration_reads', 0),
    ('mcu_configuration_reasserts', 0), ('shared_operation_bus_word', 0),
    ('firmware_sha256', '0' * 64)])
def test_actual_pending_afe_request_and_complete_configuration_tail_are_required(context, key, value):
    context['afe'][key] = value
    with pytest.raises(Trap): issue(context)


@pytest.mark.parametrize('key', ['captured_start', 'captured_configuration_read', 'captured_configuration_reassert'])
def test_predecessor_bus_records_cannot_be_replaced_with_metadata_counts(context, key):
    context['afe'][key]['pc'] ^= 2
    with pytest.raises(Trap, match='predecessor'): issue(context)


@pytest.mark.parametrize('address', [record[0] for record in vbi.PREFIX_OUTPUTS])
def test_every_native_parameter_word_must_be_fully_known_and_unchanged(context, address):
    context['words'][address] ^= 1
    context['sherif']['full_known_words_sha256'] = word_digest(context['words'])
    with pytest.raises(Trap, match='payload'): issue(context)


@pytest.mark.parametrize('change', ['missing', 'reversed', 'stale', 'width', 'pc', 'read', 'boolpc'])
def test_exact_ordered_nine_store_history_cannot_be_inferred_from_current_values(context, change):
    recent = context['sherif']['recent']
    if change == 'missing': recent.pop()
    elif change == 'reversed': recent.reverse()
    elif change == 'stale': recent.append(dict(operation='read', address=0x58000218, width=2))
    elif change == 'width': recent[0]['width'] = 4
    elif change == 'pc': recent[0]['pc'] ^= 2
    elif change == 'read': recent[0]['operation'] = 'read'
    else: recent[0]['pc'] = True
    with pytest.raises(Trap, match='preceding'): issue(context)


@pytest.mark.parametrize('change', ['inactive', 'disabled', 'identity', 'hash', 'count', 'maptype', 'partial', 'boolword'])
def test_authoritative_snapshot_and_fully_known_word_map_must_match(context, change):
    state = context['sherif']
    if change == 'inactive': state['active'] = False
    elif change == 'disabled': state['enabled'] = False
    elif change == 'identity': state['firmware_sha256'] = '0' * 64
    elif change == 'hash': state['full_known_words_sha256'] = '0' * 64
    elif change == 'count': state['known_word_count'] -= 1
    elif change == 'maptype': context['words']['bad'] = 0
    elif change == 'partial': context['words'].pop(0x580003F8)
    else: context['words'][0x580003F8] = True
    with pytest.raises(Trap): issue(context)


def test_unrelated_known_sherif_words_are_preserved_and_only_the_relevant_suffix_is_bound(context):
    context['words'][0x58000020] = 0x1234
    context['sherif']['known_word_count'] += 1
    context['sherif']['full_known_words_sha256'] = word_digest(context['words'])
    context['sherif']['recent'].insert(0, dict(operation='read', address=0x58000020, width=2))
    assert issue(context)


@pytest.mark.parametrize('pending', [False, True])
@pytest.mark.parametrize('width', [1, 2, 4])
def test_readback_reset_and_acknowledgement_never_become_known(context, pending, width):
    if pending: assert issue(context)
    with pytest.raises(Trap, match='readback'):
        context['policy'].read_override(vbi.PORT, width, pc=vbi.STORE_PC)


def test_retries_remain_strict_even_after_capture_is_disabled(context):
    assert issue(context)
    context['policy'].enabled = False
    with pytest.raises(Trap, match='already pending'): issue(context)
    with pytest.raises(Trap, match='readback'): context['policy'].read_override(vbi.PORT, 2)
    assert context['policy'].snapshot()['pending_notification']


def test_other_share_ports_delegate_without_becoming_registers_or_results(context):
    assert not context['policy'].write_override(vbi.PORT + 4, 2, 0x838, pc=0)
    assert context['policy'].read_override(vbi.PORT + 4, 2) is None
    assert context['policy'].read_override(0x5800041C, 2) is None
    assert context['reads'] == []
    assert issue(context)
    assert not context['policy'].write_override(0x5800041C, 2, 2, pc=0)


@pytest.mark.parametrize('callback', [lambda address, size: None, lambda address, size: b''])
def test_incomplete_memory_does_not_establish_provenance(context, callback):
    context['policy'] = vbi.VBIPendingAudioNotification(context['image'], enabled=True,
        **(context['args'] | dict(memory_read=callback)))
    with pytest.raises(Trap, match='incomplete'): issue(context)


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(afe_start_snapshot=None), dict(sherif_snapshot=None), dict(sherif_words=None)])
def test_constructor_requires_explicit_typed_callback_contract(context, change):
    with pytest.raises(ValueError): vbi.VBIPendingAudioNotification(context['image'], **(context['args'] | change))


def test_external_image_identity_is_required_even_when_disabled(context):
    with pytest.raises(ValueError, match='identity mismatch'):
        vbi.VBIPendingAudioNotification(context['image'][:-1], **context['args'])


def test_external_native_notification_returns_with_only_native_am_state_update():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_VBI_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and complete native VBI-notification checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    native = json.loads((root / 'native-vbi-context.json').read_text())
    words = {int(address, 16): value for address, value in json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    assert diagnostic['registers']['registers'][15] == vbi.STORE_PC
    assert native['registers'] == diagnostic['registers']['registers']
    assert native['sherif'] == diagnostic['known_mcu_sherif']
    assert word_digest(words) == native['sherif']['full_known_words_sha256']
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80320000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    policy = vbi.VBIPendingAudioNotification(image, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), afe_start_snapshot=lambda: copy.deepcopy(native['afe']),
        sherif_snapshot=lambda: copy.deepcopy(native['sherif']), sherif_words=lambda: dict(words))
    writes = []
    def write(cpu, access, address, width, value, user):
        assert policy.write_override(address, width, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        raise AssertionError('native VBI notification unexpectedly read interrupt/status state')
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80320000, end=0x80320FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80320000, end=0x80320FFF)
    before_sram = bytes(cpu.mem_read(0x40000000, 0xA000))
    cpu.emu_start(vbi.STORE_PC | 1, vbi.RETURN_PC, count=100)
    assert cpu.reg_read(ids[15]) == vbi.RETURN_PC
    assert writes == [(vbi.PORT, 2, 0x838)]
    assert bytes(cpu.mem_read(0x45BAC, 24)) == struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040)
    assert bytes(cpu.mem_read(0x40000000, 0xA000)) == before_sram
    assert policy.snapshot()['pending_notification']
    assert policy.snapshot()['mcu_notification_requests'] == 1
    assert word_digest(words) == native['sherif']['full_known_words_sha256']
    assert diagnostic['dsp_runtime_request']['request_count'] == diagnostic['dsp_runtime_request']['pending_request_count'] == 2220
    with pytest.raises(Trap): policy.read_override(vbi.PORT, 2)
    with pytest.raises(Trap): policy.write_override(vbi.PORT, 2, 0x838, pc=vbi.STORE_PC, sp=vbi.FRAME_SP)
