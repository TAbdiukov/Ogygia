"""Constructed future OP contexts for the actual source-cold pending-FF prefix.

The source-cold capture proves the second FIR entry, and its native owners
validate the copy/configuration prefix. The callback RAM/register context
below is explicitly constructed from the earlier real OP capture plus the
raw callback's AM dequeue and flag78 clear. It is not a captured B arrival.
"""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.opaque_afe_audio_operation_reassert import (
    OpaqueAFEAudioOperationReassert, OPERATION, CONFIGURATION, READ_PC,
    STORE_PC, CONFIG_READ_PC, FRAME_SP, PATH)
from tests.test_ot208_opaque_afe_audio_operation_reassert import (
    operation_evidence, operation_fixture, admit, run_native, REGS)
from tests.test_ot208_med_configuration_pending_ff import pending_ff_med_fixture
from tests.test_ot208_second_fir_pending_ff import pending_ff_fir_evidence, pending_ff_fir_fixture
from tests.test_ot208_afe_med_configuration_cycle import prepare, access


@pytest.fixture
def pending_ff_operation_fixture(operation_fixture, pending_ff_med_fixture):
    f, prefix = operation_fixture, pending_ff_med_fixture
    for stage in range(4):
        prepare(prefix, stage)
        assert access(prefix, stage) is not None
    f.second, f.cycle = copy.deepcopy(prefix.second), prefix.owner.snapshot()
    f.afe, f.analog, f.wt = copy.deepcopy((prefix.afe, prefix.analog, prefix.wt))
    f.backing.clear()
    f.backing.update(prefix.backing)
    # Synthetic future callback shape, derived from native AM dequeue and
    # 08184590's actual STRB0 to45B78; no cleanup/read/zero event is invented.
    f.low[0x45B74:0x45B7C] = bytes.fromhex('0001000100000000')
    struct.pack_into('<6I', f.low, 0x45B7C, 1, 1, 0x80500208, 0xFF, 0, 0)
    f.owner = OpaqueAFEAudioOperationReassert(f.image, f.backing, **f.kwargs)
    return f


def parents(f):
    return copy.deepcopy((f.second, f.cycle, f.afe, f.analog, f.wt))


def test_pending_ff_proof_is_published_only_after_guarded_admission_and_is_detached(pending_ff_operation_fixture):
    f = pending_ff_operation_fixture
    before = parents(f), dict(f.backing), bytes(f.low), bytes(f.sram)
    assert 'pending_analog_ff_before_cleanup' not in f.owner.snapshot()
    assert admit(f) == 1
    proof = f.owner.snapshot()['pending_analog_ff_before_cleanup']
    assert proof == f.second['pending_analog_ff_before_cleanup'] == f.cycle['pending_analog_ff_before_cleanup']
    proof['register_queue_words'][0] = 999
    assert f.owner.snapshot()['pending_analog_ff_before_cleanup']['register_queue_words'][0] == 1
    assert (parents(f), f.backing, bytes(f.low), bytes(f.sram)) == before
    assert f.analog['authored_configuration_word'] == 0xFF and 'partial_control_word' not in f.analog


@pytest.mark.parametrize('change', [
    lambda f: f.second.pop('pending_analog_ff_before_cleanup'),
    lambda f: f.cycle.pop('pending_analog_ff_before_cleanup'),
    lambda f: f.second.update(pending_analog_ff_before_cleanup=None),
    lambda f: f.cycle['pending_analog_ff_before_cleanup'].update(flags_hex='0001000001000000'),
    lambda f: f.cycle['pending_analog_ff_before_cleanup']['register_queue_words'].__setitem__(0, True),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unissued_low2_snapshot_sha256='z' * 64),
    lambda f: f.analog.update(authored_configuration_word=0x1C),
    lambda f: f.analog.update(captured_partial_low2_clear=None),
    lambda f: f.analog.update(mcu_second_queued_zero_requests=0),
    lambda f: f.analog.update(captured_third_queued_ff=None),
    lambda f: f.backing.__setitem__(0x80500208, 0x1C),
    lambda f: f.low.__setitem__(0x45B77, 0),
    lambda f: f.low.__setitem__(0x45B78, 1),
    lambda f: f.low.__setitem__(0x45B7C, 2),
    lambda f: f.low.__setitem__(0x45B80, 0),
    lambda f: f.low.__setitem__(slice(0x45B8C, 0x45B94), struct.pack('<2I', 0x80500208, 0)),
    lambda f: f.wt.update(issued_notifications=6),
    lambda f: f.wt['invalidating_stop_write'].update(value=1),
    lambda f: f.low.__setitem__(0x12749, 1),
])
def test_mixed_phase_or_missing_provenance_cannot_publish_opaque_bits(pending_ff_operation_fixture, change):
    f = pending_ff_operation_fixture
    change(f)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        admit(f)
    # admit only enables this explicit component fixture; no credit/history
    # may be published by a failed proof.
    assert f.owner.snapshot() == dict(before[0], enabled=True)
    assert f.backing == before[1]


@pytest.mark.parametrize('global_first', [True, False])
def test_synthetic_pending_ff_native_echo_converges_without_touching_analog_or_old_inputs(
        pending_ff_operation_fixture, global_first):
    f = pending_ff_operation_fixture
    before = parents(f), dict(f.backing), bytes(f.low), bytes(f.sram)
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(OPERATION, 2, 1, READ_PC), (CONFIGURATION, 2, 0x900, CONFIG_READ_PC)]
    assert writes == [(OPERATION, 2, 1, STORE_PC), (CONFIGURATION, 2, 0x900, 0x081845B0)]
    state = owner.snapshot()
    assert state['completed'] and state['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert state['pending_analog_ff_before_cleanup'] == f.second['pending_analog_ff_before_cleanup']
    assert cpu.reg_read(REGS[0]) == cpu.reg_read(REGS[2]) == 0x900
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (parents(f), f.backing, bytes(f.low), bytes(f.sram)) == before
    assert f.analog['authored_configuration_word'] == 0xFF and f.wt['issued_notifications'] == 7


@pytest.mark.parametrize('change', [
    lambda f: f.cycle['pending_analog_ff_before_cleanup'].update(unissued_low2_snapshot_sha256='0' * 64),
    lambda f: f.analog.update(physical_readback_power_stabilization='changed'),
    lambda f: f.low.__setitem__(0x45B77, 0),
    lambda f: f.backing.__setitem__(0x80500208, 0),
])
def test_admitted_phase_cannot_change_or_rebase_while_upper15_are_live(pending_ff_operation_fixture, change):
    f = pending_ff_operation_fixture
    assert admit(f) == 1
    change(f)
    f.regs[2], f.regs[15] = 1, PATH[0]
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.observe_instruction(PATH[0], r0=0, r1=OPERATION, r2=1, cpsr=0x33, sp=FRAME_SP)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('missing', ['Board', 'global'])
def test_pending_ff_still_requires_both_operation_store_observations(pending_ff_operation_fixture, missing):
    f = pending_ff_operation_fixture
    cpu, owner, _, _, _ = run_native(f, stop=STORE_PC)
    if missing == 'Board':
        owner.observe_guest_write(OPERATION, 2, 1, pc=STORE_PC)
    else:
        assert owner.write_override(OPERATION, 2, 1, pc=STORE_PC, sp=FRAME_SP)
    cpu.reg_write(REGS[15], CONFIG_READ_PC)
    with pytest.raises(Trap, match='both Board and global'):
        owner.observe_instruction(CONFIG_READ_PC, r0=0, r1=OPERATION, r2=1, cpsr=0x33, sp=FRAME_SP)


@pytest.fixture(scope='module')
def actual_pending_ff_operation_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_PENDING_FF_OPERATION_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external image and complete actual pending-FF OP arrival are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['instruction_admissions'] == 195374938
    assert diagnostic['registers']['registers'][15] == READ_PC
    return root, load_unlocked(firmware)[0].data, diagnostic


@pytest.mark.parametrize('global_first', [True, False])
def test_actual_pending_ff_native_op_capture_needs_no_constructed_context(
        actual_pending_ff_operation_evidence, global_first):
    root, image, diagnostic = actual_pending_ff_operation_evidence
    def load(name):
        return json.loads((root / name).read_text())
    f = SimpleNamespace(image=image, diagnostic=diagnostic,
        low=bytearray((root / 'low-ram.bin').read_bytes()),
        sram=bytearray((root / 'sram.bin').read_bytes()),
        regs=diagnostic['registers']['registers'][:],
        backing={int(k, 16): v for k, v in load('board-config-authored.json').items()},
        second=load('dsp_second_upsample_fir_copy.json'),
        cycle=load('afe_med_configuration_cycle.json'),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], second_fir_snapshot=lambda: f.second,
        med_cycle_snapshot=lambda: f.cycle, afe_start_snapshot=lambda: f.afe,
        analog_power_snapshot=lambda: f.analog, wt_stop_snapshot=lambda: f.wt)
    assert f.second == diagnostic['dsp_second_upsample_fir_copy']
    assert f.cycle == diagnostic['afe_med_configuration_cycle']
    assert f.analog['authored_configuration_word'] == 0xFF and 'partial_control_word' not in f.analog
    assert not diagnostic['opaque_analog_audio_power_read']['issued']
    assert not diagnostic['opaque_analog_audio_power_low2_clear']['issued']
    before = parents(f), dict(f.backing)
    cpu, owner, reads, writes, path = run_native(f, global_first=global_first)
    assert path == [READ_PC, *PATH]
    assert reads == [(OPERATION, 2, 1, READ_PC), (CONFIGURATION, 2, 0x900, CONFIG_READ_PC)]
    assert writes == [(OPERATION, 2, 1, STORE_PC), (CONFIGURATION, 2, 0x900, 0x081845B0)]
    assert owner.snapshot()['completed'] and owner.snapshot()['unknown_mask'] == 0xFFFE
    assert owner.snapshot()['pending_analog_ff_before_cleanup'] == f.second['pending_analog_ff_before_cleanup']
    assert (parents(f), f.backing) == before
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
