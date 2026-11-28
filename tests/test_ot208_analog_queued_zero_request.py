"""A queued MCU zero changes low5 requests, never supplies physical readzero."""
import copy
import json
import os
from pathlib import Path
from struct import pack_into
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.analog_audio_power_request import (
    AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP, med_sleep_head_links_match,
)
from ot208.analog_queued_zero_request import AnalogQueuedZeroRequest


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def analog_zero_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_QUEUED_ANALOG_ZERO_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete queued analog-zero checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        json.loads((root / 'keytone-start-snapshot.json').read_text()),
        json.loads((root / 'second-operation-echo-snapshot.json').read_text()),
        json.loads((root / 'second-vbi-output-snapshot.json').read_text()),
        {int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()})


@pytest.fixture
def analog_zero_fixture(analog_zero_evidence):
    image, diagnostic, low, sram, keytone, operation, vbi, backing = analog_zero_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:], keytone=copy.deepcopy(keytone), operation=copy.deepcopy(operation),
        second_vbi=copy.deepcopy(vbi), backing=copy.deepcopy(backing),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']), afe=copy.deepcopy(diagnostic['afe_pending_audio_start']))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.analog_owner = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    f.analog_owner._request = copy.deepcopy(f.analog['captured_request'])
    f.analog_owner._partial_low2_clear = copy.deepcopy(f.analog['captured_partial_low2_clear'])
    assert f.analog_owner.snapshot() == f.analog
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog_owner.snapshot,
        keytone_snapshot=lambda: f.keytone, afe_start_snapshot=lambda: f.afe, operation_snapshot=lambda: f.operation,
        second_vbi_snapshot=lambda: f.second_vbi, record_queued_zero=f.analog_owner.record_second_queued_zero)
    f.owner = AnalogQueuedZeroRequest(image, **f.kwargs)
    return f


def issue(f, **changes):
    args = dict(address=PORT, width=2, value=0, pc=STORE_PC, sp=FRAME_SP)
    args.update(changes)
    return f.owner.write_override(**args)


def test_default_and_prekeytone_phases_delegate_without_guest_inspection(analog_zero_fixture):
    f = analog_zero_fixture
    f.owner._read = lambda *a: pytest.fail('disabled capture inspected RAM')
    f.owner._regs = lambda *a: pytest.fail('disabled capture inspected registers')
    before = f.owner.snapshot()
    assert not issue(f) and f.owner.snapshot() == before
    f.owner.enabled = True
    f.keytone['native_sleep_call'] = None
    assert not issue(f) and f.owner.snapshot()['mcu_zero_requests'] == 0


def test_zero_output_preserves_old_records_and_only_changes_current_control_knowledge(analog_zero_fixture):
    f = analog_zero_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.keytone, f.afe, f.operation, f.second_vbi))
    assert issue(f)
    state, analog = f.owner.snapshot(), f.analog_owner.snapshot()
    assert state['mcu_zero_requests'] == 1 and state['pending_power_request']
    assert (state['representative'], state['known_mask'], state['unknown_mask']) == (0, 0x1F, 0xFFE0)
    assert f.backing[PORT] == 0
    assert analog['captured_request'] == f.analog['captured_request']
    assert analog['captured_partial_low2_clear'] == f.analog['captured_partial_low2_clear']
    assert analog['mcu_power_requests'] == analog['mcu_partial_low2_clears'] == 1
    assert analog['captured_second_queued_zero'] == dict(address=PORT, width=2, value=0, pc=STORE_PC)
    assert analog['partial_control_word'] == dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0)
    assert (bytes(f.low), bytes(f.sram), (f.keytone, f.afe, f.operation, f.second_vbi)) == before
    f.owner.enabled = f.analog_owner.enabled = False
    for action in (lambda: issue(f), lambda: f.owner.read_override(PORT, 2),
                   lambda: f.analog_owner.read_override(PORT, 2),
                   lambda: f.analog_owner.write_override(PORT, 2, 0, pc=STORE_PC),
                   lambda: f.analog_owner.record_second_queued_zero()):
        with pytest.raises(Trap): action()
    assert f.backing[PORT] == 0


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=True), dict(value=0x1C), dict(value=0xFF), dict(address=PORT + 4),
    dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_dequeued_zero_width_value_port_pc_and_frame_are_required(analog_zero_fixture, changes):
    f = analog_zero_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): issue(f, **changes)
    assert (f.owner.snapshot(), f.analog_owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_actual_native_zero_consumer_operands_are_required(analog_zero_fixture, register):
    f = analog_zero_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): issue(f)
    assert f.backing[PORT] == 0x1C


@pytest.mark.parametrize('change', [
    lambda f: f.backing.__setitem__(PORT, 0),
    lambda f: f.analog_owner._request.update(value=0),
    lambda f: f.keytone.update(issued_start_replies=1),
    lambda f: f.keytone.update(native_sleep_return={}),
    lambda f: f.keytone.update(invalidating_native_write={'value': 1}),
    lambda f: f.keytone['request'].update(source='reconstructed'),
    lambda f: f.keytone['native_sleep_call']['registers'].__setitem__(0, 1),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.operation.update(unknown_mask=0),
    lambda f: f.low.__setitem__(0x45B80, 1),
    lambda f: f.low.__setitem__(0x45B90, 1),
    lambda f: f.low.__setitem__(0x45B78, 1),
    lambda f: f.low.__setitem__(0x280AC + 0x18, 0),
    lambda f: f.low.__setitem__(0x280AC + 0x74, 0),
    lambda f: f.low.__setitem__(0x280AC + 0x7C, 1),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x14, 1),
])
def test_only_the_genuine_inprogress_sleep_and_current_zero_queue_can_publish(analog_zero_fixture, change):
    f = analog_zero_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


def test_mmi_base_timer_requires_native_reciprocal_list_links(analog_zero_fixture):
    f = analog_zero_fixture
    f.owner.enabled = True
    pack_into('<2I', f.low, 0x28130, 0x2F548, 0x2E2E4)
    pack_into('<I', f.low, 0x2E2F0, 0x28124)
    pack_into('<5I', f.low, 0x2F548, 1, 8, 0x2F518, 0x2F8A4, 0x28124)
    f.low[0x2F524:0x2F530] = b'EMITMMI_Base'
    pack_into('<I', f.low, 0x2F538, 1)
    pack_into('<I', f.sram, 0x5EC8, 0x28124)
    pack_into('<I', f.sram, 0x5EDC, 2)

    pack_into('<I', f.low, 0x2F558, 0x2E2E4)
    with pytest.raises(Trap, match='native MED Sleep2'):
        issue(f)
    assert f.owner.snapshot()['mcu_zero_requests'] == 0

    pack_into('<I', f.low, 0x2F558, 0x28124)
    assert issue(f)


@pytest.mark.parametrize('broken_address', [
    None, 0x40005EDC, 0x2E2F0, 0x2F5DC, 0x2F5E4, 0x2F5EC, 0x2F5B8, 0x2F5CC,
])
def test_sleep_head_uses_live_application_timer_ownership(broken_address):
    # The reported FF store had MED at the head and this application timer next.
    words = {
        0x40005EC8: 0x28124, 0x40005EDC: 1,
        0x28124: 0, 0x28128: 1, 0x28130: 0x2F5DC, 0x28134: 0x2E2E4,
        0x2E2F0: 0x28124, 0x2F5DC: 1, 0x2F5E4: 0x2F5AC, 0x2F5EC: 0x28124,
        0x2F5B8: 0x54494D45, 0x2F5CC: 1,
    }
    if broken_address is not None:
        words[broken_address] ^= 4

    def read(address, width):
        return words[address].to_bytes(width, 'little')

    assert med_sleep_head_links_match(read, words.__getitem__, 0x2F5DC, delay=1) == (broken_address is None)


def test_actual_pending_native_strh_zero_is_output_only_and_does_not_complete_wait(analog_zero_fixture):
    f = analog_zero_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size); cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x80500000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = AnalogQueuedZeroRequest(f.image, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before = copy.deepcopy((f.keytone, f.afe, f.operation, f.second_vbi))
    writes = []
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80500000, end=0x80500FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert writes == [(PORT, 2, 0)] and cpu.reg_read(REGS[15]) == STORE_PC + 2
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.keytone, f.afe, f.operation, f.second_vbi) == before
    assert f.keytone['issued_start_replies'] == 0 and f.keytone['native_sleep_return'] is None
    assert f.analog_owner.snapshot()['partial_control_word']['unknown_mask'] == 0xFFE0


@pytest.mark.parametrize('changes', [dict(value=True), dict(value=1), dict(pc=STORE_PC + 2)])
def test_authoritative_zero_publication_is_narrow_and_replay_safe(analog_zero_fixture, changes):
    f = analog_zero_fixture
    before = f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog_owner.record_second_queued_zero(**changes)
    assert (f.analog_owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(analog_power_snapshot=None), dict(keytone_snapshot=None), dict(afe_start_snapshot=None),
    dict(operation_snapshot=None), dict(second_vbi_snapshot=None), dict(record_queued_zero=None)])
def test_constructor_needs_typed_and_complete_callbacks(analog_zero_fixture, changes):
    f = analog_zero_fixture
    with pytest.raises(ValueError): AnalogQueuedZeroRequest(f.image, **(f.kwargs | changes))


def test_unrelated_ports_delegate_and_external_image_identity_is_required(analog_zero_fixture):
    f = analog_zero_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(PORT + 4, 2, 0, pc=0)
    assert f.owner.read_override(PORT + 4, 2) is None
    with pytest.raises(ValueError): AnalogQueuedZeroRequest(b'not firmware', **f.kwargs)
