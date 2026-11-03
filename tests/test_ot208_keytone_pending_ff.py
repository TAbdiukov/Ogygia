"""Actual pendingFF idle/request/Sleep-call prefix; future waits are test-only."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from ot208.variant import load_unlocked
from ot208.virtual_keytone_start import (VirtualKeytoneStart, ADDRESS, IDLE_PC,
    REQUEST_PC, POLL_PC, SLEEP_CALL, FRAME_SP)
from phoneemu.errors import Trap
from tests.test_ot208_virtual_keytone_start import (REGS, idle, request, initial_poll,
    synthetic_wait, accepted_write)


@pytest.fixture(scope='module')
def pending_ff_keytone_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_KEYTONE_PENDING_FF_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete actual pendingFF keytone idle checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['instruction_admissions'] == 195376814
    assert diagnostic['registers']['registers'][15] == IDLE_PC
    return (load_unlocked(image)[0].data, diagnostic,
            (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes())


@pytest.fixture
def pending_ff_keytone_fixture(pending_ff_keytone_evidence):
    image, diagnostic, low, sram = pending_ff_keytone_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:], afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        initial=copy.deepcopy(diagnostic['virtual_initial_playback_ack']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']), sherif=copy.deepcopy(diagnostic['known_mcu_sherif']),
        second=copy.deepcopy(diagnostic['dsp_second_upsample_fir_copy']),
        cycle=copy.deepcopy(diagnostic['afe_med_configuration_cycle']),
        operation=copy.deepcopy(diagnostic['opaque_afe_audio_operation_reassert']),
        second_vbi=copy.deepcopy(diagnostic['vbi_second_audio_notification']),
        zero=copy.deepcopy(diagnostic['analog_queued_zero_request']),
        ff=copy.deepcopy(diagnostic['analog_third_queued_ff_request']),
        word=[3, 0xFFFF], clock={'now': diagnostic['device_clock_ticks']})
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        data, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], authored_word=lambda: tuple(f.word),
        sherif_snapshot=lambda: f.sherif, second_vbi_snapshot=lambda: f.second_vbi,
        operation_snapshot=lambda: f.operation, med_cycle_snapshot=lambda: f.cycle,
        second_fir_snapshot=lambda: f.second, afe_start_snapshot=lambda: f.afe,
        initial_ack_snapshot=lambda: f.initial, wt_stop_snapshot=lambda: f.wt,
        device_clock=lambda: f.clock['now'], queued_zero_snapshot=lambda: f.zero,
        queued_ff_snapshot=lambda: f.ff)
    f.owner = VirtualKeytoneStart(image, **f.kwargs)
    return f


def test_pending_ff_idle_keeps_actual3_and_freezes_only_the_real_agreed_phase(pending_ff_keytone_fixture):
    f = pending_ff_keytone_fixture
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.afe, f.initial, f.wt, f.sherif))
    assert 'pending_analog_ff_before_cleanup' not in f.owner.snapshot()
    assert idle(f) == 0
    state = f.owner.snapshot()
    assert state['pending_analog_ff_before_cleanup'] == f.second['pending_analog_ff_before_cleanup']
    assert state['issued_test_inputs'] == 1 and state['issued_start_replies'] == 0
    assert f.word == [3, 0xFFFF]
    assert (bytes(f.low), bytes(f.sram), (f.afe, f.initial, f.wt, f.sherif)) == before
    state['pending_analog_ff_before_cleanup']['register_queue_words'][0] = 999
    assert f.owner.snapshot()['pending_analog_ff_before_cleanup']['register_queue_words'][0] == 1


@pytest.mark.parametrize('owner_name', ['second', 'cycle', 'operation', 'second_vbi'])
@pytest.mark.parametrize('change', ['missing', 'different', 'bool'])
def test_all_four_phase_proofs_must_match_canonically_before_input(pending_ff_keytone_fixture, owner_name, change):
    f = pending_ff_keytone_fixture
    state = getattr(f, owner_name)
    key = 'pending_analog_ff_before_cleanup'
    if change == 'missing':
        state.pop(key)
    elif change == 'different':
        state[key]['original_analog_snapshot_sha256'] = '0' * 64
    else:
        state[key]['register_queue_words'][0] = True
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        idle(f)
    assert f.owner.snapshot() == before | {'enabled': True}


@pytest.mark.parametrize('change', [
    lambda f: f.second_vbi['captured_request']['proof'].pop('pending_analog_ff_before_cleanup'),
    lambda f: f.second_vbi['captured_request']['proof']['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.low.__setitem__(0x45B77, 0),
    lambda f: f.low.__setitem__(0x45B78, 1),
    lambda f: f.low.__setitem__(0x45B75, 0),
    lambda f: f.low.__setitem__(0x45B7C, 2),
    lambda f: f.low.__setitem__(0x45B80, 0),
    lambda f: f.low.__setitem__(slice(0x45B8C, 0x45B94), struct.pack('<2I', 0x80500208, 0)),
    lambda f: f.zero.update(mcu_zero_requests=1),
    lambda f: f.zero.update(captured_request={}),
    lambda f: f.ff.update(mcu_ff_requests=1),
    lambda f: f.ff.update(mcu_ff_requests=False),
])
def test_pending_ff_cannot_borrow_cleanup_or_replay_a_different_queue(pending_ff_keytone_fixture, change):
    f = pending_ff_keytone_fixture
    change(f)
    with pytest.raises(Trap):
        idle(f)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


def test_synthetic_same_queue_future_wait_still_has_only_two_finite_inputs(pending_ff_keytone_fixture):
    f = pending_ff_keytone_fixture
    synthetic_wait(f)  # Explicit component-only future timer/register fixture.
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.word == [1, 0xFFFF]
    assert f.owner.snapshot()['issued_test_inputs'] == 2
    assert f.owner.snapshot()['recorded_native_requests'] == 1
    with pytest.raises(Trap):
        f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)


@pytest.mark.parametrize('queue', [
    (2, 1, 0x80500208, 0xFF, 0x80500208, 0),
    (2, 2, 0x80500208, 0xFF, 0x80500208, 0),
    (2, 1, 0x80500208, 0xFF, 0x80500208, 0xFF),
    (2, 2, 0x80500208, 0xFF, 0x80500208, 0xFF),
    (3, 3, 0x80500208, 0xFF, 0x80500208, 0),
])
def test_unvisited_future_queue_evolution_cannot_receive_start2(pending_ff_keytone_fixture, queue):
    f = pending_ff_keytone_fixture
    synthetic_wait(f)
    struct.pack_into('<6I', f.low, 0x45B7C, *queue)
    before = f.owner.snapshot()
    with pytest.raises(Trap, match='exact1/1'):
        f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot() == before


def test_no_native_request_or_wait_can_be_bootstrapped_from_existing_future_state(pending_ff_keytone_fixture):
    f = pending_ff_keytone_fixture
    f.owner.enabled = True
    f.regs[15] = POLL_PC
    with pytest.raises(Trap, match='bootstrap'):
        f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


def test_actual_pending_ff_native_prefix_reaches_real_request1_and_sleep_call_without_cleanup(pending_ff_keytone_fixture):
    f = pending_ff_keytone_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    owner = VirtualKeytoneStart(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before = copy.deepcopy((f.second, f.cycle, f.operation, f.second_vbi, f.wt, f.afe))
    accesses = []
    def read(cpu, offset, width, user):
        address, pc = 0x58000000 + offset, cpu.reg_read(REGS[15])
        value = owner.read_override(address, width, pc=pc, sp=cpu.reg_read(REGS[13]))
        assert value is not None
        accesses.append(('read', value, pc))
        return value
    def write(cpu, offset, width, value, user):
        address, pc, sp = 0x58000000 + offset, cpu.reg_read(REGS[15]), cpu.reg_read(REGS[13])
        assert owner.preflight_native_request(address, width, value, pc=pc, sp=sp)
        # Record this actual native STRH through the same component observer
        # order as the Board. No RAM/CPU state or analog history is patched.
        f.sherif['counts']['writes'] += 1
        f.sherif['recent'] = (f.sherif['recent'] + [dict(operation='write', address=address, width=width, pc=pc)])[-64:]
        f.word[:] = [value, 0xFFFF]
        f.initial['invalidating_native_write'] = dict(address=address, width=width, value=value, pc=pc)
        assert owner.observe_native_request(address, width, value, pc=pc, sp=sp)
        accesses.append(('write', value, pc))
    def code(cpu, pc, width, user):
        if pc in owner.hook_pcs:
            owner.observe_native_instruction(pc)
        if pc == SLEEP_CALL:
            cpu.emu_stop()
    cpu.mmio_map(0x58000000, 0x10000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(IDLE_PC | 1, 0, count=128)
    assert cpu.reg_read(REGS[15]) == SLEEP_CALL
    assert accesses == [('read', 0, IDLE_PC), ('write', 1, REQUEST_PC), ('read', 1, POLL_PC)]
    state = owner.snapshot()
    assert state['issued_idle_inputs'] == state['recorded_native_requests'] == state['initial_authored_polls'] == 1
    assert state['issued_start_replies'] == 0 and state['native_sleep_return'] is None
    assert state['native_sleep_call']['registers'][0] == 2
    assert state['pending_analog_ff_before_cleanup'] == f.second['pending_analog_ff_before_cleanup']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.second, f.cycle, f.operation, f.second_vbi, f.wt, f.afe) == before
    assert f.word == [1, 0xFFFF]
