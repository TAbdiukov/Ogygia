"""Third native16-H16 copy; all firmware and coherent archives stay external."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest

from phoneemu.errors import Trap
from ot208.dsp_third_upsample_fir_copy import DSPThirdUpsampleFIRCopy
from ot208.dsp_upsample_fir_copy import DESTINATION, SOURCE, WORD_COUNT, STORE_PC, FRAME_SP, LOOP_EXIT_PC
from ot208.variant import load_unlocked


@pytest.fixture(scope='module')
def third_fir_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_THIRD_UPSAMPLE_FIR_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked firmware and complete third FIR checkpoint are required')
    root = Path(capture).resolve()
    assert not root.is_relative_to(Path(__file__).resolve().parents[1])
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return SimpleNamespace(root=root, firmware=image, image=load_unlocked(image)[0].data,
        diagnostic=json.loads((root / 'boundary-diagnostic.json').read_text()),
        low=(root / 'low-ram.bin').read_bytes(), sram=(root / 'sram.bin').read_bytes())


@pytest.fixture
def third_fir_fixture(third_fir_evidence):
    e = third_fir_evidence
    f = SimpleNamespace(evidence=e, image=e.image, low=bytearray(e.low), sram=bytearray(e.sram),
        first=copy.deepcopy(e.diagnostic['dsp_upsample_fir_copy']),
        second=copy.deepcopy(e.diagnostic['dsp_second_upsample_fir_copy']),
        analog=copy.deepcopy(e.diagnostic['analog_audio_power_request']),
        low2=copy.deepcopy(e.diagnostic['opaque_second_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(e.diagnostic['virtual_second_wt_stop_service']),
        afe=copy.deepcopy(e.diagnostic['afe_pending_audio_start']),
        regs=e.diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < address + size <= 0x08400000:
            return f.image[address - 0x08000000:address - 0x08000000 + size]
        if 0 <= address < address + size <= len(f.low): return bytes(f.low[address:address + size])
        if 0x40000000 <= address < address + size <= 0x4000A000:
            return bytes(f.sram[address - 0x40000000:address - 0x40000000 + size])
        raise AssertionError('guard requested device data')
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        first_copy_snapshot=lambda: f.first, second_copy_snapshot=lambda: f.second,
        analog_power_snapshot=lambda: f.analog, second_low2_clear_snapshot=lambda: f.low2,
        second_wt_snapshot=lambda: f.wt, afe_start_snapshot=lambda: f.afe)
    f.owner = DSPThirdUpsampleFIRCopy(f.image, **f.kwargs)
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


def test_intrinsic_default_and_earlier_copy_phases_delegate_without_guest_inspection(third_fir_fixture):
    f = third_fir_fixture
    f.owner._copy._read = lambda *args: pytest.fail('early phase read guest state')
    f.owner._copy._regs = lambda *args: pytest.fail('early phase read guest registers')
    assert not issue(f)
    f.owner.enabled = True
    for state, field in ((f.first, 'mcu_copy_stores_complete'), (f.second, 'mcu_copy_stores_complete'),
                         (f.wt, 'native_state2_observed')):
        state[field] = False
        assert not issue(f)
        state[field] = True
    assert f.owner.snapshot()['captured_halfwords'] == 0


def test_third_copy_is_new_history_without_consuming_pending_zero_or_resetting_old_copies(third_fir_fixture):
    f = third_fir_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.first, f.second, f.analog, f.low2, f.wt, f.afe))
    for index in range(16):
        prepare(f, index)
        assert issue(f, index)
    snapshot = f.owner.snapshot()
    assert snapshot['captured_halfwords'] == 16 and snapshot['mcu_copy_stores_complete']
    assert snapshot['captured_writes'] == f.first['captured_writes'] == f.second['captured_writes']
    assert snapshot['predecessor_history_sha256'] and not f.owner.sequence_pending
    assert snapshot['phase'] == 'second-stop-low2-cleared-before-pending-zero-dequeue'
    assert before == (bytes(f.low), bytes(f.sram), (f.first, f.second, f.analog, f.low2, f.wt, f.afe))
    snapshot['captured_writes'][0]['value'] ^= 1
    assert f.owner.snapshot()['captured_writes'][0]['value'] == 0x88
    with pytest.raises(Trap, match='fourth invocation'): issue(f, 0)
    assert f.owner.read_override(DESTINATION, 2) is None


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=True), dict(value=0), dict(value=-1), dict(value=0x10000),
    dict(address=DESTINATION + 2), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_loop_address_width_value_pc_and_frame_remain_required(third_fir_fixture, changes):
    f = third_fir_fixture
    f.owner.enabled = True
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f, **changes)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 13, 14, 15])
def test_exact_native_loop_operands_and_same_args_are_required(third_fir_fixture, register):
    f = third_fir_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_halfwords'] == 0


@pytest.mark.parametrize('address', [0x45B75, 0x45B77, 0x45B78, 0x45B7C, 0x45B80,
    0x45B8C, 0x45B90, 0x45B94, 0x45B98, 0x45BA0, 0x45BAC, 0x45BB0, 0x45BB4, 0x45BB8,
    0x45BBC, 0x45BC4, 0x45BCC, 0x45BD4, 0x45BD8, 0x12748, 0x12749, 0x1275C,
    0x127E0, 0x127E4, 0x127E8, 0x1C9EC, 0x1C9F0, FRAME_SP + 0x94])
def test_mixed_cleanup_queue_asset_or_callback_context_is_not_accepted(third_fir_fixture, address):
    f = third_fir_fixture
    f.owner.enabled = True
    f.low[address] ^= 1
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_halfwords'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.first['captured_writes'][0].update(value=0),
    lambda f: f.second['captured_writes'][0].update(index=True),
    lambda f: f.second.update(captured_halfwords=15),
    lambda f: f.second.update(first_copy_and_predecessor_history_sha256=None),
    lambda f: f.second.pop('pending_analog_ff_before_cleanup'),
    lambda f: f.second.update(pending_analog_ff_before_cleanup={}),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(flags_hex='0001000001000000'),
    lambda f: f.analog.update(authored_configuration_word=0xFF),
    lambda f: f.analog.update(mcu_second_shutdown_low2_clears=0),
    lambda f: f.analog.update(mcu_partial_low2_clears=1),
    lambda f: f.analog.update(mcu_second_queued_zero_requests=1),
    lambda f: f.analog['captured_pending_ff_restart'].update(value=0),
    lambda f: f.analog['captured_second_shutdown_low2_clear'].update(source_known_value=0),
    lambda f: f.analog['partial_control_word'].update(known_mask=0xFFFF),
    lambda f: f.low2.update(unknown_mask=0),
    lambda f: f.low2.update(completed=False),
    lambda f: f.wt.update(issued_notifications=8),
    lambda f: f.wt['request'].update(source='diagnostic reconstruction'),
    lambda f: f.wt['invalidating_stop_write'].update(pc=0x080E90CE),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.wt['captured_pending_vbi839'].update(value=0x838),
    lambda f: f.afe.update(pending_engine_request=False),
])
def test_old_histories_and_completed_second_cleanup_must_be_intact(third_fir_fixture, change):
    f = third_fir_fixture
    f.owner.enabled = True
    change(f)
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_halfwords'] == 0


@pytest.mark.parametrize('address', [0x080D97B4, 0x08188068, 0x080E8F38,
    0x0813D2F8, 0x080D9740, 0x080D9048, 0x081844F4, SOURCE])
def test_live_code_copy_caller_and_firmware_source_are_verified(third_fir_fixture, address):
    f = third_fir_fixture
    f.owner.enabled = True
    original = f.read
    f.owner._copy._read = lambda a, size: b'\0' * size if a <= address < a + size else original(a, size)
    with pytest.raises(Trap): issue(f)


def test_prior_snapshot_changes_skipped_index_and_replay_cannot_append_record(third_fir_fixture):
    f = third_fir_fixture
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


def test_unrelated_preserved_registers_are_not_pinned_to_earlier_scheduling_epochs(third_fir_fixture):
    f = third_fir_fixture
    f.owner.enabled = True
    for n in range(6, 13): f.regs[n] = 0xDEAD0000 + n
    assert issue(f)


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(first_copy_snapshot=None),
    dict(second_copy_snapshot=None), dict(analog_power_snapshot=None), dict(second_low2_clear_snapshot=None),
    dict(second_wt_snapshot=None), dict(afe_start_snapshot=None), dict(memory_read=None), dict(registers=None)])
def test_constructor_requires_typed_enable_and_complete_callbacks(third_fir_fixture, changes):
    f = third_fir_fixture
    with pytest.raises(ValueError): DSPThirdUpsampleFIRCopy(f.image, **(f.kwargs | changes))


def test_unrelated_outputs_delegate_and_wrong_image_is_rejected(third_fir_fixture):
    f = third_fir_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(DESTINATION + 32, 2, 0, pc=0)
    assert not f.owner.write_override(0x80500208, 2, 0, pc=0x080D8EAA)
    assert f.owner.read_override(DESTINATION, 2) is None
    with pytest.raises(ValueError): DSPThirdUpsampleFIRCopy(b'not firmware', **f.kwargs)


def test_actual_coherent_archive_executes_third_original16_stores_with_no_dsp_input(third_fir_evidence):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as arm
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    e = third_fir_evidence
    machine = load_state(OT208Machine(e.firmware, OT208Profile(**e.diagnostic['settings'])),
                         e.root / 'next-boundary.ppst')
    assert machine.cpu.reg(15) == STORE_PC
    low = machine.diagnostic_memory_read(0, 0x100000)
    sram = machine.diagnostic_memory_read(0x40000000, 0xA000)
    assert low == e.low and sram == e.sram
    parents = (machine.dsp_upsample_fir_copy, machine.dsp_second_upsample_fir_copy,
        machine.analog_audio_power_request, machine.opaque_second_analog_audio_power_low2_clear,
        machine.virtual_second_wt_stop_service, machine.afe_pending_audio_start)
    before = [copy.deepcopy(owner.snapshot()) for owner in parents]
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, data in ((0, low), (0x08000000, e.image), (0x40000000, sram)):
        cpu.mem_map(address, len(data))
        cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x68107000, 0x1000)
    ids = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, machine.cpu.cpsr)
    for n, register in enumerate(ids): cpu.reg_write(register, machine.cpu.reg(n))
    owner = DSPThirdUpsampleFIRCopy(e.image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), first_copy_snapshot=parents[0].snapshot,
        second_copy_snapshot=parents[1].snapshot, analog_power_snapshot=parents[2].snapshot,
        second_low2_clear_snapshot=parents[3].snapshot, second_wt_snapshot=parents[4].snapshot,
        afe_start_snapshot=parents[5].snapshot, enabled=True)
    writes = []
    def code(uc, pc, size, user):
        if pc == LOOP_EXIT_PC: uc.emu_stop()
    def write(uc, kind, address, width, value, user):
        assert owner.write_override(address, width, value,
            pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: pytest.fail('native copy requested DSP readback'),
                 begin=0x68107000, end=0x68107FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1000)
    assert cpu.reg_read(ids[15]) == LOOP_EXIT_PC
    assert writes == [(row['address'], row['width'], row['value']) for row in before[0]['captured_writes']]
    assert owner.snapshot()['captured_halfwords'] == 16 and owner.snapshot()['mcu_copy_stores_complete']
    assert [p.snapshot() for p in parents] == before
    assert bytes(cpu.mem_read(0, len(low))) == low and bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert struct.unpack_from('<2I', low, 0x45B7C) == (3, 2)
    assert machine.cpu.reg(15) == STORE_PC  # Isolated replay never steps or patches the archived Machine.
