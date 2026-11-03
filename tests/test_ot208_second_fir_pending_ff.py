"""Actual source-cold MED copy before native analog idle/refresh cleanup.

The external capture supplies all ordinary state and predecessor records.
Tests never pretend the analog read, partial clear or queued zero happened.
"""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm_const as arm

from ot208.dsp_second_upsample_fir_copy import DSPSecondUpsampleFIRCopy
from ot208.dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC, FRAME_SP, LOOP_EXIT_PC
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from tests.test_ot208_dsp_second_upsample_fir_copy import REGS, issue, prepare


@pytest.fixture(scope='module')
def pending_ff_fir_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_FIR_PENDING_FF_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual source-cold pendingFF FIR checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['instruction_admissions'] == 195371858
    assert diagnostic['registers']['registers'][15] == STORE_PC
    return (load_unlocked(firmware)[0].data, diagnostic,
            (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes())


@pytest.fixture
def pending_ff_fir_fixture(pending_ff_fir_evidence):
    image, diagnostic, low, sram = pending_ff_fir_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        first=copy.deepcopy(diagnostic['dsp_upsample_fir_copy']),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        low2=copy.deepcopy(diagnostic['opaque_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']), regs=diagnostic['registers']['registers'][:])
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n],
        first_copy_snapshot=lambda: f.first, analog_power_snapshot=lambda: f.analog,
        low2_clear_snapshot=lambda: f.low2, wt_stop_snapshot=lambda: f.wt, afe_start_snapshot=lambda: f.afe)
    f.owner = DSPSecondUpsampleFIRCopy(image, **f.kwargs, enabled=True)
    return f


def parents(f):
    return copy.deepcopy((f.first, f.analog, f.low2, f.wt, f.afe))


def test_pending_ff_proof_is_only_published_after_an_accepted_second_word(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    initial = f.owner.snapshot()
    assert 'pending_analog_ff_before_cleanup' not in initial
    assert f.analog['authored_configuration_word'] == 0xFF
    assert not f.low2['issued'] and not f.low2['completed']
    before = parents(f)
    assert issue(f)
    state = f.owner.snapshot()
    proof = state['pending_analog_ff_before_cleanup']
    assert proof['flags_hex'] == '0001000101000000'
    assert proof['register_queue_words'] == [1, 1, 0x80500208, 0xFF, 0, 0]
    assert proof['authored_bus_word'] == 0xFF and proof['documented_rw_control_mask'] == 0x1F
    assert proof['unknown_mask'] == 0xFFE0
    assert len(proof['original_analog_snapshot_sha256']) == len(proof['unissued_low2_snapshot_sha256']) == 64
    assert parents(f) == before
    proof['register_queue_words'][0] = 999
    assert f.owner.snapshot()['pending_analog_ff_before_cleanup']['register_queue_words'][0] == 1


def test_disabled_and_initial_startup_still_delegate_without_inspecting_guest(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    f.owner.enabled = False
    f.owner._copy._read = f.owner._read = lambda *a: pytest.fail('early owner inspected guest memory')
    f.owner._copy._regs = f.owner._regs = lambda *a: pytest.fail('early owner inspected guest registers')
    assert not issue(f)
    f.owner.enabled = True
    f.wt['native_state2_observed'] = False
    assert not issue(f)


@pytest.mark.parametrize('change', [
    lambda f: f.low.__setitem__(0x45B77, 0),
    lambda f: f.low.__setitem__(0x45B75, 0),
    lambda f: f.low.__setitem__(0x45B78, 0),
    lambda f: f.low.__setitem__(0x45B76, 1),
    lambda f: f.low.__setitem__(0x45B7C, 2),
    lambda f: f.low.__setitem__(0x45B80, 0),
    lambda f: f.low.__setitem__(slice(0x45B8C, 0x45B94), struct.pack('<2I', 0x80500208, 0)),
    lambda f: f.analog.update(authored_configuration_word=0x1C),
    lambda f: f.analog.update(mcu_partial_low2_clears=0),
    lambda f: f.analog.update(captured_partial_low2_clear=None),
    lambda f: f.analog.update(partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)),
    lambda f: f.analog.update(mcu_second_queued_zero_requests=0),
    lambda f: f.analog.update(captured_second_queued_zero=None),
    lambda f: f.analog.update(mcu_third_queued_ff_requests=0),
    lambda f: f.analog.update(captured_third_queued_ff=None),
    lambda f: f.low2.update(issued=True),
    lambda f: f.low2.update(completed=True),
    lambda f: f.low2.update(board_store_validated=True),
    lambda f: f.low2.update(global_store_observed=True),
    lambda f: f.low2.update(known_mask=0x1F),
    lambda f: f.low2.update(unknown_mask=0xFFE0),
    lambda f: f.low2.update(representative=0x1F),
    lambda f: f.low2.update(issued=0),
    lambda f: f.wt.update(issued_notifications=6),
    lambda f: f.wt['invalidating_stop_write'].update(value=1),
    lambda f: f.first['captured_writes'][0].update(value=0),
    lambda f: f.low.__setitem__(0x12749, 1),
    lambda f: f.low.__setitem__(0x127E0, 0),
    lambda f: f.low.__setitem__(FRAME_SP + 0x94, 0),
])
def test_mixed_or_invented_cleanup_states_never_admit_pending_ff_copy(pending_ff_fir_fixture, change):
    f = pending_ff_fir_fixture
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address', [0x080D9740, 0x080D9048, 0x081844F4, 0x080E94C8])
def test_pending_ff_scheduling_and_flag_producer_code_is_live_guarded(pending_ff_fir_fixture, address):
    f = pending_ff_fir_fixture
    read = f.read
    f.owner._copy._read = lambda a, n: bytes(n) if a <= address < a + n else read(a, n)
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot()['captured_halfwords'] == 0


def test_selected_phase_and_real_parent_records_cannot_change_during_copy(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    assert issue(f)
    proof = f.owner.snapshot()['pending_analog_ff_before_cleanup']
    prepare(f, 1)
    f.analog['physical_readback_power_stabilization'] += ' changed'
    with pytest.raises(Trap, match='histories changed'):
        issue(f, 1)
    assert f.owner.snapshot()['captured_halfwords'] == 1
    assert f.owner.snapshot()['pending_analog_ff_before_cleanup'] == proof


def test_actual_source_cold_native_loop_captures16_without_cleanup_or_guest_patches(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x68107000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    owner = DSPSecondUpsampleFIRCopy(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before = parents(f)
    writes = []
    def code(cpu, pc, width, user):
        if pc == LOOP_EXIT_PC:
            cpu.emu_stop()
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x68107000, end=0x68107FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: pytest.fail('copy requested DSP readback'),
                 begin=0x68107000, end=0x68107FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1000)
    assert cpu.reg_read(REGS[15]) == LOOP_EXIT_PC
    assert writes == [(row['address'], row['width'], row['value']) for row in f.first['captured_writes']]
    assert owner.snapshot()['captured_halfwords'] == 16
    assert owner.snapshot()['mcu_copy_stores_complete']
    assert owner.snapshot()['pending_analog_ff_before_cleanup']['authored_bus_word'] == 0xFF
    assert cpu.reg_read(REGS[0]) == 0xFFFFFFFF
    assert cpu.reg_read(REGS[1]) == SOURCE + 32 and cpu.reg_read(REGS[2]) == DESTINATION + 32
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert parents(f) == before
    assert not f.low2['issued'] and not f.low2['completed']
    assert f.analog['authored_configuration_word'] == 0xFF
    assert 'partial_control_word' not in f.analog
    assert owner.read_override(DESTINATION, 2) is None
    with pytest.raises(Trap, match='third invocation'):
        owner.write_override(DESTINATION, 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
