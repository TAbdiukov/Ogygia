"""The actual second838 is one MCU output, not another DSP input or reset."""
import copy
import hashlib
import json
import os
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.vbi_second_audio_notification import VBISecondAudioNotification
from ot208.vbi_pending_audio_notification import VBIPendingAudioNotification, PORT, STORE_PC, FRAME_SP, PREFIX_OUTPUTS


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


def word_digest(words):
    return hashlib.sha256(b''.join(struct.pack('<IH', a, v) for a, v in sorted(words.items()))).hexdigest()


@pytest.fixture(scope='module')
def second_vbi_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_VBI_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete second VBI output checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        json.loads((root / 'second-operation-echo-snapshot.json').read_text()),
        json.loads((root / 'second-native-fir-snapshot.json').read_text()),
        json.loads((root / 'second-med-cycle-snapshot.json').read_text()),
        {int(k, 16): v for k, v in json.loads((root / 'sherif-authored-words.json').read_text()).items()})


@pytest.fixture
def second_vbi_fixture(second_vbi_evidence):
    image, diagnostic, low, sram, operation, second, cycle, words = second_vbi_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        operation=copy.deepcopy(operation), second=copy.deepcopy(second), cycle=copy.deepcopy(cycle),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']), first=copy.deepcopy(diagnostic['vbi_pending_audio_notification']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']), sherif=copy.deepcopy(diagnostic['known_mcu_sherif']),
        words=copy.deepcopy(words), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], operation_reassert_snapshot=lambda: f.operation,
        second_fir_snapshot=lambda: f.second, med_cycle_snapshot=lambda: f.cycle, afe_start_snapshot=lambda: f.afe,
        first_vbi_snapshot=lambda: f.first, wt_stop_snapshot=lambda: f.wt,
        sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words)
    f.owner = VBISecondAudioNotification(image, **f.kwargs)
    return f


def issue(f, **changes):
    args = dict(address=PORT, width=2, value=0x838, pc=STORE_PC, sp=FRAME_SP)
    args.update(changes)
    return f.owner.write_override(**args)


def test_default_and_earlier_phase_delegate_without_reading_guest(second_vbi_fixture):
    f = second_vbi_fixture
    f.owner._read = lambda *a: pytest.fail('disabled output owner inspected guest memory')
    f.owner._regs = lambda *a: pytest.fail('disabled output owner inspected guest registers')
    before = f.owner.snapshot()
    assert not issue(f) and f.owner.snapshot() == before
    f.owner.enabled = True
    f.operation['completed'] = False
    assert not issue(f) and f.owner.snapshot()['mcu_notification_requests'] == 0


def test_one_second_output_retains_all_first_histories_and_control3_without_inputs(second_vbi_fixture):
    f = second_vbi_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.operation, f.second, f.cycle, f.afe, f.first, f.wt, f.sherif, f.words))
    assert issue(f)
    state = f.owner.snapshot()
    assert state['mcu_notification_requests'] == 1 and state['pending_notification']
    proof = state['captured_request']['proof']
    assert proof['native_prefix_final_write_count'] == f.sherif['counts']['writes']
    assert len(proof['native_parameter_prefix']) == 9 and proof['retained_mcu_playback_control'] == 3
    assert proof['sherif_known_words_sha256'] == word_digest(f.words)
    assert f.words[0x5800041C] == 3
    assert (bytes(f.low), bytes(f.sram), (f.operation, f.second, f.cycle, f.afe, f.first, f.wt, f.sherif, f.words)) == before
    state['captured_request']['proof']['native_parameter_prefix'][0]['value'] = 0
    assert f.owner.snapshot()['captured_request']['proof']['native_parameter_prefix'][0]['value'] == 2
    f.owner.enabled = False
    for action in (lambda: issue(f), lambda: issue(f, value=0x839), lambda: f.owner.read_override(PORT, 2)):
        with pytest.raises(Trap): action()


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=0), dict(value=0x839), dict(value=True), dict(address=PORT + 4),
    dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_second_output_width_port_value_pc_and_frame_are_required(second_vbi_fixture, changes):
    f = second_vbi_fixture
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f, **changes)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_relevant_native_notification_operands_are_verified(second_vbi_fixture, register):
    f = second_vbi_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): issue(f)


@pytest.mark.parametrize('change', [
    lambda f: f.operation.update(known_mask=0xFFFF),
    lambda f: f.operation['operation_partial_word'].update(unknown_mask=0),
    lambda f: f.operation.update(operation_global_store_observed=False),
    lambda f: f.operation.update(configuration_read_verified=False),
    lambda f: f.operation.update(clobber_gate=0x081845A6),
    lambda f: f.second['captured_writes'][0].update(value=0),
    lambda f: f.cycle['captured_accesses'][0].update(value=0),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.first['captured_request']['proof'].update(sherif_known_words_sha256='0' * 64),
    lambda f: f.first.update(mcu_notification_requests=2),
    lambda f: f.wt['invalidating_stop_write'].update(value=1),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.wt['request']['parents'].update(vbi='0' * 64),
    lambda f: f.low.__setitem__(0x45BB8, 2),
    lambda f: f.low.__setitem__(0x45BCC, 0),
    lambda f: f.low.__setitem__(0x45B80, 2),
    lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x44, 0),
    lambda f: f.sram.__setitem__(0x3220, f.sram[0x3220] ^ 1),
])
def test_completed_native_path_and_old_notifications_cannot_be_replaced_or_reset(second_vbi_fixture, change):
    f = second_vbi_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [p[0] for p in PREFIX_OUTPUTS] + [0x5800041C])
def test_fully_known_native_parameter_values_and_authored_control3_are_required(second_vbi_fixture, address):
    f = second_vbi_fixture
    f.owner.enabled = True
    f.words[address] ^= 1
    f.sherif['full_known_words_sha256'] = word_digest(f.words)
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['mcu_notification_requests'] == 0


@pytest.mark.parametrize('kind', ['missing', 'reordered', 'stale', 'read', 'width', 'pc', 'boolpc', 'pre-read'])
def test_current_nine_store_suffix_is_required_instead_of_reusing_values(second_vbi_fixture, kind):
    f = second_vbi_fixture
    f.owner.enabled = True
    recent = f.sherif['recent']
    if kind == 'missing': recent.pop()
    elif kind == 'reordered': recent[-1], recent[-2] = recent[-2], recent[-1]
    elif kind == 'stale': recent.append(dict(operation='read', address=0x58000218, width=2))
    elif kind == 'read': recent[-1]['operation'] = 'read'
    elif kind == 'width': recent[-1]['width'] = 4
    elif kind == 'pc': recent[-1]['pc'] += 2
    elif kind == 'boolpc': recent[-1]['pc'] = True
    else: recent[-10]['address'] += 2
    with pytest.raises(Trap): issue(f)


@pytest.mark.parametrize('kind', ['map-digest', 'map-count', 'inactive', 'cursor', 'boolcursor'])
def test_map_snapshot_and_actual_absolute_write_cursor_must_agree(second_vbi_fixture, kind):
    f = second_vbi_fixture
    f.owner.enabled = True
    if kind == 'map-digest': f.sherif['full_known_words_sha256'] = '0' * 64
    elif kind == 'map-count': f.sherif['known_word_count'] -= 1
    elif kind == 'inactive': f.sherif['active'] = False
    elif kind == 'cursor': f.sherif['counts']['writes'] = 8
    else: f.sherif['counts']['writes'] = True
    with pytest.raises(Trap): issue(f)


def test_actual_pending_native_store_is_captured_with_no_ram_register_or_irq_input_effect(second_vbi_fixture):
    f = second_vbi_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x80320000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = VBISecondAudioNotification(f.image, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before = copy.deepcopy((f.operation, f.second, f.cycle, f.afe, f.first, f.wt, f.sherif, f.words))
    writes = []
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80320000, end=0x80320FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: pytest.fail('output capture requested physical VBI readback'),
                 begin=0x80320000, end=0x80320FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert writes == [(PORT, 2, 0x838)] and cpu.reg_read(REGS[15]) == STORE_PC + 2
    assert owner.snapshot()['pending_notification']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.operation, f.second, f.cycle, f.afe, f.first, f.wt, f.sherif, f.words) == before
    assert f.words[0x5800041C] == 3


def test_original_first_owner_still_retires_the_same_port_and_preserves_its_history(second_vbi_fixture):
    f = second_vbi_fixture
    old = VBIPendingAudioNotification(f.image, memory_read=f.read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, sherif_snapshot=lambda: f.sherif, sherif_words=lambda: f.words, enabled=True)
    old._request = copy.deepcopy(f.first['captured_request'])
    assert old.snapshot() == f.first
    with pytest.raises(Trap): old.write_override(PORT, 2, 0x838, pc=STORE_PC, sp=FRAME_SP)
    with pytest.raises(Trap): old.read_override(PORT, 2)
    assert old.snapshot() == f.first


@pytest.mark.parametrize('change', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(operation_reassert_snapshot=None), dict(second_fir_snapshot=None), dict(med_cycle_snapshot=None),
    dict(afe_start_snapshot=None), dict(first_vbi_snapshot=None), dict(wt_stop_snapshot=None),
    dict(sherif_snapshot=None), dict(sherif_words=None)])
def test_constructor_requires_typed_complete_actual_callbacks(second_vbi_fixture, change):
    f = second_vbi_fixture
    with pytest.raises(ValueError): VBISecondAudioNotification(f.image, **(f.kwargs | change))


def test_unrelated_ports_delegate_and_image_identity_is_always_required(second_vbi_fixture):
    f = second_vbi_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(0x5800041C, 2, 0, pc=0)
    assert f.owner.read_override(0x5800041C, 2) is None
    with pytest.raises(ValueError): VBISecondAudioNotification(b'not firmware', **f.kwargs)
