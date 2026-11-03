"""Capture the actual second native16-word output without restarting a DSP."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.dsp_upsample_fir_copy import (DSPUpsampleFIRCopy, DESTINATION, SOURCE, WORD_COUNT,
                                       STORE_PC, FRAME_SP, LOOP_EXIT_PC)
from ot208.dsp_second_upsample_fir_copy import DSPSecondUpsampleFIRCopy


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def second_fir_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_UPSAMPLE_FIR_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete second native FIR checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        json.loads((root / 'opaque-analog-low2-snapshot.json').read_text()))


@pytest.fixture
def second_fir_fixture(second_fir_evidence):
    image, diagnostic, low, sram, low2 = second_fir_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        first=copy.deepcopy(diagnostic['dsp_upsample_fir_copy']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']), low2=copy.deepcopy(low2),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        first_copy_snapshot=lambda: f.first, analog_power_snapshot=lambda: f.analog,
        low2_clear_snapshot=lambda: f.low2, wt_stop_snapshot=lambda: f.wt,
        afe_start_snapshot=lambda: f.afe)
    f.owner = DSPSecondUpsampleFIRCopy(image, **f.kwargs)
    return f


def prepare(f, index):
    value = int.from_bytes(f.image[SOURCE - 0x08000000 + 2 * index:SOURCE - 0x08000000 + 2 * index + 2], 'little')
    f.regs[0:4] = [15 - index, SOURCE + 2 * (index + 1), DESTINATION + 2 * index, value]
    return value


def issue(f, index=0, **changes):
    value = int.from_bytes(f.image[SOURCE - 0x08000000 + 2 * index:SOURCE - 0x08000000 + 2 * index + 2], 'little')
    args = dict(address=DESTINATION + 2 * index, width=2, value=value, pc=STORE_PC, sp=FRAME_SP)
    args.update(changes)
    return f.owner.write_override(**args)


def test_intrinsic_default_and_first_phase_delegation_do_not_inspect_guest(second_fir_fixture):
    f = second_fir_fixture
    f.owner._read = f.owner._copy._read = lambda *a: pytest.fail('unready owner inspected guest memory')
    f.owner._regs = f.owner._copy._regs = lambda *a: pytest.fail('unready owner inspected guest registers')
    before = f.owner.snapshot()
    assert not issue(f) and f.owner.snapshot() == before
    f.owner.enabled = True
    f.first['mcu_copy_stores_complete'] = False
    assert not issue(f) and f.owner.snapshot()['captured_halfwords'] == 0
    f.first['mcu_copy_stores_complete'] = True
    f.wt['native_state2_observed'] = False
    assert not issue(f) and f.owner.snapshot()['captured_halfwords'] == 0


def test_second_copy_preserves_first_records_and_all_pending_history(second_fir_fixture):
    f = second_fir_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.first, f.analog, f.low2, f.wt, f.afe))
    for index in range(16):
        prepare(f, index)
        assert issue(f, index)
    state = f.owner.snapshot()
    assert state['captured_halfwords'] == 16 and state['mcu_copy_stores_complete']
    assert state['captured_writes'] == f.first['captured_writes']
    assert state['first_copy_and_predecessor_history_sha256']
    assert not state['sequence_pending'] and not f.owner.sequence_pending
    assert (bytes(f.low), bytes(f.sram), (f.first, f.analog, f.low2, f.wt, f.afe)) == before
    state['captured_writes'][0]['value'] = 0
    assert f.owner.snapshot()['captured_writes'][0]['value'] == 0x88
    with pytest.raises(Trap, match='third invocation'): issue(f, 0)


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=True), dict(value=0), dict(value=-1), dict(value=0x10000),
    dict(address=DESTINATION + 2), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_halfword_payload_address_pc_and_frame_remain_required(second_fir_fixture, changes):
    f = second_fir_fixture
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f, **changes)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 14, 15])
def test_native_loop_and_same_hardware_setup_arguments_are_required(second_fir_fixture, register):
    f = second_fir_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_halfwords'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.first['captured_writes'][0].update(value=0),
    lambda f: f.first['captured_writes'][0].update(index=True),
    lambda f: f.first.update(captured_halfwords=15),
    lambda f: f.first.update(source_sha256='0' * 64),
    lambda f: f.analog['captured_request'].update(value=0),
    lambda f: f.analog.update(authored_configuration_word=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.low2.update(unknown_mask=0),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.wt.update(invalidating_stop_write=None),
    lambda f: f.wt.update(issued_notifications=8),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.low.__setitem__(0x12749, 1),
    lambda f: f.low.__setitem__(0x12748, 2),
    lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.low.__setitem__(0x127E4, 0),
    lambda f: f.low.__setitem__(0x127E8, 0),
    lambda f: f.low.__setitem__(0x45B75, 0),
    lambda f: f.low.__setitem__(0x45B7C, 1),
    lambda f: f.low.__setitem__(0x45B80, 2),
    lambda f: f.low.__setitem__(0x45B90, 1),
    lambda f: f.low.__setitem__(0x45BB8, 1),
    lambda f: f.low.__setitem__(FRAME_SP + 0x94, 0),
])
def test_second_phase_needs_the_actual_distinct_request_and_unchanged_spent_history(second_fir_fixture, change):
    f = second_fir_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [0x080D97B4, 0x08188068, 0x080E8F38, 0x0813D2F8, SOURCE])
def test_live_native_open_caller_copy_and_source_bytes_are_verified(second_fir_fixture, address):
    f = second_fir_fixture
    f.owner.enabled = True
    original = f.read
    f.owner._copy._read = lambda a, s: b'\0' * s if a <= address < a + s else original(a, s)
    with pytest.raises(Trap): issue(f)


def test_parent_mutation_or_skipped_replayed_index_cannot_append_a_second_record(second_fir_fixture):
    f = second_fir_fixture
    f.owner.enabled = True
    assert issue(f)
    prepare(f, 1)
    with pytest.raises(Trap): issue(f, 0)
    prepare(f, 2)
    with pytest.raises(Trap): issue(f, 2)
    prepare(f, 1)
    f.wt['virtual_inputs'][0]['device_tick'] += 1
    with pytest.raises(Trap, match='histories changed'): issue(f, 1)
    assert f.owner.snapshot()['captured_halfwords'] == 1


def test_unrelated_registers_are_not_pinned_to_the_first_invocation(second_fir_fixture):
    f = second_fir_fixture
    f.owner.enabled = True
    for n in range(6, 13): f.regs[n] = 0xDEAD0000 + n
    assert issue(f)


def test_actual_native_second_copy_outputs_all16_words_without_any_input_or_memory_patch(second_fir_fixture):
    f = second_fir_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x68107000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = DSPSecondUpsampleFIRCopy(f.image, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before = copy.deepcopy((f.first, f.analog, f.low2, f.wt, f.afe))
    writes = []
    def code(cpu, pc, width, user):
        if pc == LOOP_EXIT_PC: cpu.emu_stop()
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x68107000, end=0x68107FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *args: pytest.fail('copy requested a DSP result'),
                 begin=0x68107000, end=0x68107FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1000)
    assert cpu.reg_read(REGS[15]) == LOOP_EXIT_PC
    expected = [(row['address'], row['width'], row['value']) for row in f.first['captured_writes']]
    assert writes == expected and owner.snapshot()['captured_halfwords'] == 16
    assert cpu.reg_read(REGS[0]) == 0xFFFFFFFF
    assert cpu.reg_read(REGS[1]) == SOURCE + 32 and cpu.reg_read(REGS[2]) == DESTINATION + 32
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.first, f.analog, f.low2, f.wt, f.afe) == before
    assert owner.read_override(DESTINATION, 2) is None


def test_original_completed_owner_and_default_disabled_second_owner_remain_strict(second_fir_fixture):
    f = second_fir_fixture
    original = DSPUpsampleFIRCopy(f.image, memory_read=f.read, registers=lambda n: f.regs[n], enabled=True)
    original._writes = copy.deepcopy(f.first['captured_writes'])
    assert not issue(f)
    with pytest.raises(Trap, match='already captured'):
        original.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    assert original.snapshot() == f.first


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(first_copy_snapshot=None),
    dict(analog_power_snapshot=None), dict(low2_clear_snapshot=None), dict(wt_stop_snapshot=None),
    dict(afe_start_snapshot=None), dict(memory_read=None), dict(registers=None)])
def test_constructor_requires_typed_and_complete_contract(second_fir_fixture, changes):
    f = second_fir_fixture
    with pytest.raises(ValueError): DSPSecondUpsampleFIRCopy(f.image, **(f.kwargs | changes))


def test_unrelated_ports_delegate_and_wrong_external_image_is_rejected(second_fir_fixture):
    f = second_fir_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(DESTINATION + 32, 2, 0, pc=0)
    assert f.owner.read_override(DESTINATION, 2) is None
    assert not f.owner.write_override(0x80500208, 2, 0, pc=0x080D8EAA)
    with pytest.raises(ValueError): DSPSecondUpsampleFIRCopy(b'not firmware', **f.kwargs)
