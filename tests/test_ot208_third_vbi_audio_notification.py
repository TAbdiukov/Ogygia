"""Actual third838 output capture; no virtual input, notification delivery or UI.

Positive fixtures load the external pre-store diagnostic, ROM, RAM and SRAM.
Altered negative fixtures are explicit test data, never runtime observations.
"""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256
from ot208.vbi_pending_audio_notification import VBIPendingAudioNotification, PORT, STORE_PC, FRAME_SP, PREFIX_OUTPUTS
from ot208.vbi_second_audio_notification import VBISecondAudioNotification
from ot208.vbi_third_audio_notification import VBIThirdAudioNotification
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
PARENTS = ('operation', 'third', 'med', 'previous', 'first', 'wt', 'afe', 'analog', 'low2', 'sherif', 'words')


def word_digest(words):
    return sha256(b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()))).hexdigest()


@pytest.fixture(scope='module')
def third_vbi_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    location = os.environ.get('OT208_THIRD_VBI_CHECKPOINT')
    if not firmware or not location:
        pytest.skip('external unlocked image and complete third VBI checkpoint are required')
    root = Path(location)
    encoded = (root / 'boundary-diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == '811ae75b52aad22b0d9dbf850d458d0a0a44db0802ce23f028a6baeac77d9716'
    diagnostic = json.loads(encoded)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    assert diagnostic['instruction_admissions'] == 198646694
    assert diagnostic['device_clock_ticks'] == 361709279
    assert diagnostic['registers']['registers'][15] == STORE_PC
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert sha256(low).hexdigest() == '7826c5b1a089048402c71533bf5354e4e0da565b3a12ea998cd02006f57ed60d'
    assert sha256(sram).hexdigest() == 'db5e98c60670737e03b0641f014e469cb1049cf2115e28cc42ddb1e378d8ab8d'
    encoded_words = (root / 'sherif-authored-words.json').read_bytes()
    assert sha256(encoded_words).hexdigest() == '784c8d6ccc79ba1456db3a14dd6e2704a31e11a4b82ea5a89f53efe5bd870bd0'
    words = {int(k, 16): v for k, v in json.loads(encoded_words).items()}
    assert len(words) == 213 and word_digest(words) == diagnostic['known_mcu_sherif']['full_known_words_sha256']
    assert words[0x5800041C] == 3
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    return image, diagnostic, low, sram, words


@pytest.fixture
def third_vbi_fixture(third_vbi_evidence):
    image, diagnostic, low, sram, words = third_vbi_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:],
        operation=copy.deepcopy(diagnostic['opaque_third_afe_audio_operation_reassert']),
        third=copy.deepcopy(diagnostic['dsp_third_upsample_fir_copy']),
        med=copy.deepcopy(diagnostic['afe_third_med_configuration_cycle']),
        previous=copy.deepcopy(diagnostic['vbi_second_audio_notification']),
        first=copy.deepcopy(diagnostic['vbi_pending_audio_notification']),
        wt=copy.deepcopy(diagnostic['virtual_second_wt_stop_service']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        low2=copy.deepcopy(diagnostic['opaque_second_analog_audio_power_low2_clear']),
        sherif=copy.deepcopy(diagnostic['known_mcu_sherif']), words=copy.deepcopy(words))

    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            offset = address - 0x08000000
            return image[offset:offset + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])

    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], third_operation_snapshot=lambda: f.operation,
        third_fir_snapshot=lambda: f.third, third_med_snapshot=lambda: f.med,
        previous_vbi_snapshot=lambda: f.previous, first_vbi_snapshot=lambda: f.first,
        second_wt_snapshot=lambda: f.wt, afe_start_snapshot=lambda: f.afe,
        analog_power_snapshot=lambda: f.analog, second_low2_snapshot=lambda: f.low2,
        sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words)
    f.owner = VBIThirdAudioNotification(image, **f.kwargs)
    return f


def issue(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0x838,
        pc=STORE_PC, sp=FRAME_SP) | changes))


def parents(f):
    return copy.deepcopy(tuple(getattr(f, name) for name in PARENTS))


def test_default_and_earlier_operation_phase_delegate_without_guest_inspection(third_vbi_fixture):
    f = third_vbi_fixture
    f.owner._read = lambda *args: pytest.fail('disabled or early output owner inspected guest memory')
    f.owner._regs = lambda *args: pytest.fail('disabled or early output owner inspected CPU operands')
    before = f.owner.snapshot()
    assert not issue(f) and f.owner.snapshot() == before
    f.owner.enabled = True
    f.operation['completed'] = False
    assert not issue(f) and f.owner.snapshot()['mcu_notification_requests'] == 0


def test_single_third_output_preserves_same_parameter_map_and_all_spent_histories(third_vbi_fixture):
    f = third_vbi_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), parents(f)
    assert issue(f)
    state = f.owner.snapshot()
    assert state['mcu_notification_requests'] == 1 and state['pending_notification'] and not state['sequence_pending']
    proof = state['captured_request']['proof']
    assert proof['native_prefix_final_write_count'] == 54997
    assert proof['previous_prefix_final_write_count'] == 35719
    assert proof['sherif_known_word_count'] == 213
    assert proof['sherif_known_words_sha256'] == f.previous['captured_request']['proof']['sherif_known_words_sha256']
    assert proof['sherif_known_words_sha256'] == word_digest(f.words)
    assert proof['retained_mcu_playback_control'] == f.words[0x5800041C] == 3
    assert len(proof['native_parameter_prefix']) == 9
    assert (bytes(f.low), bytes(f.sram), parents(f)) == before
    state['captured_request']['proof']['native_parameter_prefix'][0]['value'] = 0
    assert f.owner.snapshot()['captured_request']['proof']['native_parameter_prefix'][0]['value'] == 2
    f.owner.enabled = False
    for action in (lambda: issue(f), lambda: issue(f, value=0x839), lambda: f.owner.read_override(PORT, 2)):
        with pytest.raises(Trap):
            action()


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=0), dict(value=0x839), dict(value=True), dict(address=PORT + 4),
    dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_bus_request_and_frame_are_required_atomically(third_vbi_fixture, changes):
    f = third_vbi_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), parents(f)
    with pytest.raises(Trap):
        issue(f, **changes)
    assert (f.owner.snapshot(), parents(f)) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_native_notification_operands_and_callback_return_are_required(third_vbi_fixture, register):
    f = third_vbi_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('change', [
    lambda f: f.operation['operation_partial_word'].update(unknown_mask=0),
    lambda f: f.operation['operation_partial_word'].update(representative=True),
    lambda f: f.operation.update(operation_global_store_observed=False),
    lambda f: f.third['captured_writes'][0].update(value=0),
    lambda f: f.med['captured_accesses'][0].update(value=0x100),
    lambda f: f.previous['captured_request'].update(value=0x839),
    lambda f: f.previous['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.first['captured_request']['proof'].update(afe_start_pending=False),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.wt['request'].update(source='continuously-observed-native-store'),
    lambda f: f.wt['virtual_inputs'][0].update(notification=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.low2.update(global_store_observed=False),
])
def test_third_prefix_old_notifications_uncertainty_and_second_stop_cannot_be_changed(third_vbi_fixture, change):
    f = third_vbi_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [0x45BB4, 0x45BB8, 0x45B80, 0x45B78, 0x1C9EC,
    FRAME_SP + 0x44, 0x40003220])
def test_changed_am5_queue3_2_asset_or_copied_caller_is_diagnostic(third_vbi_fixture, address):
    f = third_vbi_fixture
    f.owner.enabled = True
    source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
    source[offset] ^= 1  # Explicit negative fixture; never emulator behavior.
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [row[0] for row in PREFIX_OUTPUTS] + [0x5800041C])
def test_native_parameter_values_and_authored_control3_remain_required(third_vbi_fixture, address):
    f = third_vbi_fixture
    f.owner.enabled = True
    f.words[address] ^= 1
    # Keep the deliberately changed map internally consistent so rejection
    # must still enforce source parameters/control, not only digest mismatch.
    digest = word_digest(f.words)
    f.sherif['full_known_words_sha256'] = digest
    f.previous['captured_request']['proof']['sherif_known_words_sha256'] = digest
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot()['captured_request'] is None


@pytest.mark.parametrize('kind', ['missing', 'reordered', 'stale', 'read', 'width', 'pc', 'boolpc', 'pre-read'])
def test_exact_fresh_nine_store_suffix_is_required_even_when_map_is_unchanged(third_vbi_fixture, kind):
    f = third_vbi_fixture
    f.owner.enabled = True
    recent = f.sherif['recent']
    if kind == 'missing':
        recent.pop()
    elif kind == 'reordered':
        recent[-1], recent[-2] = recent[-2], recent[-1]
    elif kind == 'stale':
        recent.append(dict(operation='read', address=0x58000218, width=2))
    elif kind == 'read':
        recent[-1]['operation'] = 'read'
    elif kind == 'width':
        recent[-1]['width'] = 4
    elif kind == 'pc':
        recent[-1]['pc'] += 2
    elif kind == 'boolpc':
        recent[-1]['pc'] = True
    else:
        recent[-10]['address'] += 2
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('kind', ['map-digest', 'map-count', 'inactive', 'stale-cursor', 'boolcursor'])
def test_authoritative_map_and_new_absolute_cursor_must_agree(third_vbi_fixture, kind):
    f = third_vbi_fixture
    f.owner.enabled = True
    if kind == 'map-digest':
        f.sherif['full_known_words_sha256'] = '0' * 64
    elif kind == 'map-count':
        f.sherif['known_word_count'] -= 1
    elif kind == 'inactive':
        f.sherif['active'] = False
    elif kind == 'stale-cursor':
        f.sherif['counts']['writes'] = f.previous['captured_request']['proof']['native_prefix_final_write_count'] + 8
    else:
        f.sherif['counts']['writes'] = True
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot()['captured_request'] is None


def test_changed_source_window_cannot_capture_notification(third_vbi_fixture):
    f = third_vbi_fixture
    f.owner.enabled = True
    ordinary = f.owner._read
    f.owner._read = lambda a, n: bytes(n) if a == 0x08184AF8 else ordinary(a, n)
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot()['captured_request'] is None


def test_actual_single_native_strh_stops_before_am_or10_and_preserves_all_prior_state(third_vbi_fixture):
    f = third_vbi_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in zip(REGS, f.regs):
        cpu.reg_write(register, value)
    owner = VBIThirdAudioNotification(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before = parents(f)
    accesses, ordinary_writes = [], []

    def unsupported_read(*args):
        pytest.fail('output capture attempted a physical VBI read')

    def write(cpu, offset, width, value, user):
        address, pc = 0x80320000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        accesses.append((address, width, value, pc))

    cpu.mmio_map(0x80320000, 0x1000, unsupported_read, None, write, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, mode, a, w, v, user:
        ordinary_writes.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert cpu.reg_read(REGS[15]) == STORE_PC + 2
    assert accesses == [(PORT, 2, 0x838, STORE_PC)] and ordinary_writes == []
    assert [cpu.reg_read(register) for register in REGS[:15]] == f.regs[:15]
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == f.diagnostic['registers']['cpsr']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert bytes(cpu.mem_read(0x08000000, len(f.image))) == f.image
    assert parents(f) == before and owner.snapshot()['pending_notification']
    assert bytes(cpu.mem_read(0x45BAC, 4)) == bytes(4)  # Native OR10 has not executed.
    assert f.words[0x5800041C] == 3
    assert (f.diagnostic['virtual_wt_stop_service']['issued_notifications'], f.wt['issued_notifications'],
            f.diagnostic['virtual_keytone_start']['issued_test_inputs']) == (7, 7, 2)


def test_old_first_and_second_owners_remain_retired_with_their_original_histories(third_vbi_fixture):
    f = third_vbi_fixture
    first = VBIPendingAudioNotification(f.image, memory_read=f.read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, sherif_snapshot=lambda: f.sherif,
        sherif_words=lambda: f.words, enabled=True)
    first._request = copy.deepcopy(f.first['captured_request'])
    second = VBISecondAudioNotification(f.image, memory_read=f.read, registers=lambda n: f.regs[n],
        operation_reassert_snapshot=lambda: f.diagnostic['opaque_afe_audio_operation_reassert'],
        second_fir_snapshot=lambda: f.diagnostic['dsp_second_upsample_fir_copy'],
        med_cycle_snapshot=lambda: f.diagnostic['afe_med_configuration_cycle'],
        afe_start_snapshot=lambda: f.afe, first_vbi_snapshot=first.snapshot,
        wt_stop_snapshot=lambda: f.diagnostic['virtual_wt_stop_service'],
        sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words, enabled=True)
    second._request = copy.deepcopy(f.previous['captured_request'])
    assert first.snapshot() == f.first and second.snapshot() == f.previous
    for old in (first, second):
        before = old.snapshot()
        with pytest.raises(Trap):
            old.write_override(PORT, 2, 0x838, pc=STORE_PC, sp=FRAME_SP)
        with pytest.raises(Trap):
            old.read_override(PORT, 2)
        assert old.snapshot() == before


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(third_operation_snapshot=None), dict(previous_vbi_snapshot=None), dict(analog_power_snapshot=None),
    dict(second_low2_snapshot=None), dict(sherif_words=None)])
def test_constructor_requires_typed_enable_and_actual_new_callbacks(third_vbi_fixture, changes):
    f = third_vbi_fixture
    with pytest.raises(ValueError):
        VBIThirdAudioNotification(f.image, **(f.kwargs | changes))


def test_unrelated_ports_delegate_and_external_image_identity_is_required(third_vbi_fixture):
    f = third_vbi_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(0x5800041C, 2, 0, pc=0)
    assert f.owner.read_override(0x5800041C, 2) is None
    with pytest.raises(ValueError):
        VBIThirdAudioNotification(b'not firmware', **f.kwargs)
