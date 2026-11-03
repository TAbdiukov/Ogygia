"""Third nativeFF is an output, preserving firstFF/partial1C/zero histories."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.variant import load_unlocked
from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP
from ot208.analog_third_queued_ff_request import AnalogThirdQueuedFFRequest


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def analog_ff_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_THIRD_QUEUED_ANALOG_FF_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete third queued analogFF checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return (load_unlocked(image)[0].data, json.loads((root / 'diagnostic.json').read_text()),
        (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes(),
        {name: json.loads((root / filename).read_text()) for name, filename in (
            ('keytone', 'keytone-start-snapshot.json'), ('queued_zero', 'queued-analog-zero-snapshot.json'),
            ('operation', 'second-operation-echo-snapshot.json'), ('second_vbi', 'second-vbi-output-snapshot.json'))},
        {int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()})


@pytest.fixture
def analog_ff_fixture(analog_ff_evidence):
    image, diagnostic, low, sram, sidecars, backing = analog_ff_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:], backing=copy.deepcopy(backing),
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']), afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        **copy.deepcopy(sidecars))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])
    f.read = read
    f.analog_owner = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    for attr, key in (('_request', 'captured_request'), ('_partial_low2_clear', 'captured_partial_low2_clear'),
                      ('_second_queued_zero', 'captured_second_queued_zero')):
        setattr(f.analog_owner, attr, copy.deepcopy(f.analog[key]))
    assert f.analog_owner.snapshot() == f.analog
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog_owner.snapshot,
        keytone_snapshot=lambda: f.keytone, queued_zero_snapshot=lambda: f.queued_zero,
        afe_start_snapshot=lambda: f.afe, operation_snapshot=lambda: f.operation, second_vbi_snapshot=lambda: f.second_vbi,
        record_queued_ff=f.analog_owner.record_third_queued_ff)
    f.owner = AnalogThirdQueuedFFRequest(image, **f.kwargs)
    return f


def issue(f, **changes):
    args = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC, sp=FRAME_SP)
    args.update(changes)
    return f.owner.write_override(**args)


def test_default_and_preceding_zero_phase_delegate_without_guest_inspection(analog_ff_fixture):
    f = analog_ff_fixture
    f.owner._read = lambda *a: pytest.fail('disabled third capture inspected RAM')
    f.owner._regs = lambda *a: pytest.fail('disabled third capture inspected CPU')
    before = f.owner.snapshot()
    assert not issue(f) and f.owner.snapshot() == before
    f.owner.enabled = True
    f.queued_zero['mcu_zero_requests'] = 0
    assert not issue(f) and f.owner.snapshot()['mcu_ff_requests'] == 0


def test_third_ff_preserves_all_prior_outputs_and_unknown_reserved_readback(analog_ff_fixture):
    f = analog_ff_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.keytone, f.queued_zero, f.afe, f.operation, f.second_vbi))
    assert issue(f)
    analog, state = f.analog_owner.snapshot(), f.owner.snapshot()
    for key in ('captured_request', 'captured_partial_low2_clear', 'captured_second_queued_zero'):
        assert analog[key] == f.analog[key]
    assert f.backing[PORT] == 0xFF and analog['authored_configuration_word'] == 0xFF
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert analog['mcu_power_requests'] == analog['mcu_partial_low2_clears'] == analog['mcu_second_queued_zero_requests'] == 1
    assert analog['mcu_third_queued_ff_requests'] == state['mcu_ff_requests'] == 1
    assert state['authored_bus_word'] == 0xFF and state['representative'] == 0x1F and state['unknown_mask'] == 0xFFE0
    assert (bytes(f.low), bytes(f.sram), (f.keytone, f.queued_zero, f.afe, f.operation, f.second_vbi)) == before
    f.owner.enabled = f.analog_owner.enabled = False
    for action in (lambda: issue(f), lambda: f.owner.read_override(PORT, 2),
                   lambda: f.analog_owner.read_override(PORT, 2), lambda: f.analog_owner.record_third_queued_ff(),
                   lambda: f.analog_owner.write_override(PORT, 2, 0, pc=STORE_PC)):
        with pytest.raises(Trap): action()


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=True), dict(value=0), dict(value=0x1F), dict(address=PORT + 4),
    dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_third_halfword_width_value_port_pc_and_frame_are_required(analog_ff_fixture, changes):
    f = analog_ff_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): issue(f, **changes)
    assert (f.owner.snapshot(), f.analog_owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_actual_third_queue_consumer_operands_are_verified(analog_ff_fixture, register):
    f = analog_ff_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap): issue(f)
    assert f.backing[PORT] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.backing.__setitem__(PORT, 0x1C),
    lambda f: f.analog_owner._second_queued_zero.update(value=1),
    lambda f: f.keytone.update(issued_start_replies=1),
    lambda f: f.keytone.update(native_sleep_return={}),
    lambda f: f.keytone.update(invalidating_native_write={'value': 1}),
    lambda f: f.queued_zero['captured_request']['proof'].update(keytone_request_sha256='0' * 64),
    lambda f: f.queued_zero['captured_request']['proof'].update(keytone_sleep_call_sha256='0' * 64),
    lambda f: f.queued_zero.update(unknown_mask=0),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.low.__setitem__(0x45B7C, 2),
    lambda f: f.low.__setitem__(0x45B80, 2),
    lambda f: f.low.__setitem__(0x45B94, 0),
    lambda f: f.low.__setitem__(0x45B98, 0),
    lambda f: f.low.__setitem__(0x45B75, 1),
    lambda f: f.low.__setitem__(0x280AC + 0x7C, 1),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x14, 0),
])
def test_prior_zero_current_sleep_and_complete_three_payload_queue_are_required(analog_ff_fixture, change):
    f = analog_ff_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot() == before


def test_actual_native_third_store_changes_only_current_power_control_knowledge(analog_ff_fixture):
    f = analog_ff_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size); cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x80500000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = AnalogThirdQueuedFFRequest(f.image, **dict(f.kwargs, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True))
    before = copy.deepcopy((f.keytone, f.queued_zero, f.afe, f.operation, f.second_vbi))
    writes = []
    def write(cpu, access, address, width, value, user):
        assert owner.write_override(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=0x80500000, end=0x80500FFF)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert writes == [(PORT, 2, 0xFF)] and cpu.reg_read(REGS[15]) == STORE_PC + 2
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.keytone, f.queued_zero, f.afe, f.operation, f.second_vbi) == before
    assert f.keytone['issued_start_replies'] == 0 and f.keytone['native_sleep_return'] is None


@pytest.mark.parametrize('changes', [dict(value=True), dict(value=0), dict(pc=STORE_PC + 2)])
def test_authoritative_third_publication_rejects_other_commands(analog_ff_fixture, changes):
    f = analog_ff_fixture
    before = f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog_owner.record_third_queued_ff(**changes)
    assert (f.analog_owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(analog_power_snapshot=None), dict(keytone_snapshot=None), dict(queued_zero_snapshot=None),
    dict(afe_start_snapshot=None), dict(operation_snapshot=None), dict(second_vbi_snapshot=None), dict(record_queued_ff=None)])
def test_constructor_requires_typed_and_complete_actual_callbacks(analog_ff_fixture, changes):
    f = analog_ff_fixture
    with pytest.raises(ValueError): AnalogThirdQueuedFFRequest(f.image, **(f.kwargs | changes))


def test_other_ports_delegate_and_external_image_identity_is_required(analog_ff_fixture):
    f = analog_ff_fixture
    f.owner.enabled = True
    assert not f.owner.write_override(PORT + 4, 2, 0, pc=0)
    assert f.owner.read_override(PORT + 4, 2) is None
    with pytest.raises(ValueError): AnalogThirdQueuedFFRequest(b'not firmware', **f.kwargs)
