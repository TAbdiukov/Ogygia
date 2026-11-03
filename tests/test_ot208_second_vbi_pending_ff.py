"""Constructed pending-FF VBI contexts, not a live arrival at this consumer.

The actual fresh FIR capture supplies the untouched analog/stop history and
its accepted second-copy phase proof. The future VBI registers, callback
frame, completed OP/cycle metadata and SHERIF suffix are constructed from the
separately captured original path. Only the unchanged native output STRH is
executed here; no future DSP input or actual B-path arrival is claimed.
"""
import copy
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm_const as arm

from ot208.vbi_second_audio_notification import VBISecondAudioNotification
from ot208.vbi_pending_audio_notification import PORT, STORE_PC, FRAME_SP
from phoneemu.errors import Trap
from tests.test_ot208_vbi_second_audio_notification import (
    REGS, second_vbi_evidence, second_vbi_fixture, issue)
from tests.test_ot208_second_fir_pending_ff import pending_ff_fir_evidence, pending_ff_fir_fixture
from tests.test_ot208_dsp_second_upsample_fir_copy import prepare, issue as issue_fir


PHASE = 'pending_analog_ff_before_cleanup'


@pytest.fixture
def constructed_pending_ff_vbi(second_vbi_fixture, pending_ff_fir_fixture):
    """Synthetic later callback context using the actual pending-FF history."""
    f, fir = second_vbi_fixture, pending_ff_fir_fixture
    assert f.image == fir.image
    for index in range(16):
        prepare(fir, index)
        assert issue_fir(fir, index)
    f.second = fir.owner.snapshot()
    phase = copy.deepcopy(f.second[PHASE])
    f.operation[PHASE] = copy.deepcopy(phase)
    f.cycle[PHASE] = copy.deepcopy(phase)
    f.afe, f.wt = copy.deepcopy(fir.afe), copy.deepcopy(fir.wt)
    f.first = copy.deepcopy(fir.diagnostic['vbi_pending_audio_notification'])
    # These are explicitly constructed *future* callback fields: the native
    # audio-on leaf has cleared flag78, while flag77 and the sole FF remain.
    f.low[0x45B74:0x45B7C] = bytes.fromhex('0001000100000000')
    struct.pack_into('<6I', f.low, 0x45B7C, 1, 1, 0x80500208, 0xFF, 0, 0)
    f.owner = VBISecondAudioNotification(f.image, **f.kwargs, enabled=True)
    f.pending_ff_analog = copy.deepcopy(fir.analog)
    f.pending_ff_low2 = copy.deepcopy(fir.low2)
    return f


def test_constructed_pending_ff_output_carries_one_immutable_phase_without_inputs(constructed_pending_ff_vbi):
    f = constructed_pending_ff_vbi
    before = (bytes(f.low), bytes(f.sram), copy.deepcopy((f.operation, f.second, f.cycle,
              f.afe, f.first, f.wt, f.words, f.sherif, f.pending_ff_analog, f.pending_ff_low2)))
    assert PHASE not in f.owner.snapshot()
    assert issue(f)
    state = f.owner.snapshot()
    phase = state[PHASE]
    assert phase == f.second[PHASE] == f.operation[PHASE] == f.cycle[PHASE]
    assert state['captured_request']['proof'][PHASE] == phase
    assert state['mcu_notification_requests'] == 1 and state['pending_notification']
    assert f.words[0x5800041C] == 3 and phase['unknown_mask'] == 0xFFE0
    assert f.pending_ff_analog['authored_configuration_word'] == 0xFF
    assert 'captured_partial_low2_clear' not in f.pending_ff_analog
    assert not f.pending_ff_low2['issued']
    assert before == (bytes(f.low), bytes(f.sram), (f.operation, f.second, f.cycle,
                      f.afe, f.first, f.wt, f.words, f.sherif, f.pending_ff_analog, f.pending_ff_low2))
    state[PHASE]['register_queue_words'][0] = 2
    state['captured_request']['proof'][PHASE]['authored_bus_word'] = 0
    assert f.owner.snapshot()[PHASE] == f.second[PHASE]
    assert f.owner.snapshot()['captured_request']['proof'][PHASE] == f.second[PHASE]
    f.owner.enabled = False
    with pytest.raises(Trap): issue(f)
    with pytest.raises(Trap): f.owner.read_override(PORT, 2)


@pytest.mark.parametrize('name', ['operation', 'second', 'cycle', 'all'])
def test_missing_or_mixed_phase_cannot_relabel_a_future_callback(constructed_pending_ff_vbi, name):
    f = constructed_pending_ff_vbi
    for target in ('operation', 'second', 'cycle') if name == 'all' else (name,):
        getattr(f, target).pop(PHASE)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('name', ['operation', 'second', 'cycle'])
def test_phase_identity_cannot_be_rebased_at_vbi(constructed_pending_ff_vbi, name):
    f = constructed_pending_ff_vbi
    getattr(f, name)[PHASE]['original_analog_snapshot_sha256'] = '0' * 64
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['mcu_notification_requests'] == 0


@pytest.mark.parametrize('name', ['operation', 'cycle'])
def test_python_equal_bool_integer_phase_substitution_is_not_identical(constructed_pending_ff_vbi, name):
    f = constructed_pending_ff_vbi
    getattr(f, name)[PHASE]['register_queue_words'][0] = True
    assert getattr(f, name)[PHASE] == f.second[PHASE]  # Python's bool/int equality is insufficient.
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['mcu_notification_requests'] == 0


@pytest.mark.parametrize('change', [
    dict(unknown_mask=0), dict(documented_rw_control_mask=0xFFFF), dict(authored_bus_word=0x1C),
    dict(flags_hex='0001000001000000'), dict(register_queue_words=[2, 1, 0x80500208, 0xFF, 0x80500208, 0]),
    dict(register_queue_words=[True, 1, 0x80500208, 0xFF, 0, 0]),
    dict(original_analog_snapshot_sha256='bad'), dict(unissued_low2_snapshot_sha256=True),
    dict(unissued_low2_snapshot_sha256='G' * 64), dict(unexpected_phase_key=1),
])
def test_equal_but_malformed_phase_is_not_an_authority(constructed_pending_ff_vbi, change):
    f = constructed_pending_ff_vbi
    for name in ('operation', 'second', 'cycle'):
        getattr(f, name)[PHASE].update(copy.deepcopy(change))
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['mcu_notification_requests'] == 0


@pytest.mark.parametrize('address,value', [
    (0x45B75, 0), (0x45B77, 0), (0x45B78, 1),
    (0x45B7C, 2), (0x45B80, 0), (0x45B8C, 8), (0x45BB8, 2),
    (0x12749, 1),
])
def test_pending_ff_live_flags_queue_and_native_state_are_exact(constructed_pending_ff_vbi, address, value):
    f = constructed_pending_ff_vbi
    f.low[address] = value
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


def test_unchanged_native_strh_in_constructed_b_context_is_one_output_only(constructed_pending_ff_vbi):
    f = constructed_pending_ff_vbi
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
        assert owner.write_override(address, width, value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80320000, end=0x80320FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: pytest.fail('passive output attempted physical readback'),
                 begin=0x80320000, end=0x80320FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert writes == [(PORT, 2, 0x838)] and cpu.reg_read(REGS[15]) == STORE_PC + 2
    assert owner.snapshot()[PHASE] == f.second[PHASE]
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.operation, f.second, f.cycle, f.afe, f.first, f.wt, f.sherif, f.words) == before


def test_original_cleanup_path_retains_its_old_snapshot_shape_and_digests(second_vbi_fixture):
    f = second_vbi_fixture
    f.owner.enabled = True
    before_keys = set(f.owner.snapshot())
    assert issue(f)
    state = f.owner.snapshot()
    assert set(state) == before_keys
    assert PHASE not in state and PHASE not in state['captured_request']['proof']
    assert state['captured_request']['proof']['predecessor_history_sha256'] == f.owner._parents(None)[0]
