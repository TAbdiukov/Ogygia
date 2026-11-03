"""Capture actual B secondFF while the real keytone Sleep2 is still pending."""
import copy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn import arm_const as arm

from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP, RETURN_PC
from ot208.analog_pending_ff_restart_request import AnalogPendingFFRestartRequest
from ot208.variant import load_unlocked
from ot208.virtual_keytone_start import VirtualKeytoneStart
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def pending_ff_restart_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_PENDING_FF_RESTART_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and complete actual pendingFF restart checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    assert diagnostic['instruction_admissions'] == 195382591
    return load_unlocked(firmware)[0].data, diagnostic, (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()


@pytest.fixture
def pending_ff_restart_fixture(pending_ff_restart_evidence):
    image, diagnostic, low, sram = pending_ff_restart_evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:],
        backing={int(k, 16): v for k, v in diagnostic['afe_configuration']['registers'].items()},
        analog=copy.deepcopy(diagnostic['analog_audio_power_request']),
        keytone=copy.deepcopy(diagnostic['virtual_keytone_start']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        operation=copy.deepcopy(diagnostic['opaque_afe_audio_operation_reassert']),
        second_vbi=copy.deepcopy(diagnostic['vbi_second_audio_notification']))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        data, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset + size])
    f.read = read
    f.analog_owner = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    f.analog_owner._request = copy.deepcopy(f.analog['captured_request'])
    assert f.analog_owner.snapshot() == f.analog
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog_owner.snapshot,
        keytone_snapshot=lambda: f.keytone, afe_start_snapshot=lambda: f.afe,
        operation_snapshot=lambda: f.operation, second_vbi_snapshot=lambda: f.second_vbi,
        known_gain_word=lambda: f.backing.get(0x80500200), record_pending_ff_restart=f.analog_owner.record_pending_ff_restart)
    f.owner = AnalogPendingFFRestartRequest(image, **f.kwargs)
    return f


def issue(f, **changes):
    args = dict(address=PORT, width=2, value=0xFF, pc=STORE_PC, sp=FRAME_SP)
    return f.owner.write_override(**(args | changes))


def restored_keytone(f):
    """Restore actually observed host history in an isolated test owner only."""
    d = f.diagnostic
    owner = VirtualKeytoneStart(f.image, memory_read=f.read, registers=lambda n: f.regs[n],
        authored_word=lambda: (1, 0xFFFF), sherif_snapshot=lambda: d['known_mcu_sherif'],
        second_vbi_snapshot=lambda: f.second_vbi, operation_snapshot=lambda: f.operation,
        med_cycle_snapshot=lambda: d['afe_med_configuration_cycle'],
        second_fir_snapshot=lambda: d['dsp_second_upsample_fir_copy'], afe_start_snapshot=lambda: f.afe,
        initial_ack_snapshot=lambda: d['virtual_initial_playback_ack'],
        wt_stop_snapshot=lambda: d['virtual_wt_stop_service'], device_clock=lambda: d['device_clock_ticks'],
        queued_zero_snapshot=lambda: d['analog_queued_zero_request'],
        queued_ff_snapshot=lambda: d['analog_third_queued_ff_request'], enabled=True)
    for attr, key in (('_idle', 'idle_input'), ('_request', 'request'), ('_initial_poll', 'initial_authored_poll'),
                      ('_sleep_call', 'native_sleep_call')):
        setattr(owner, attr, copy.deepcopy(f.keytone[key]))
    owner._observed_total = f.keytone['observed_absolute_writes']
    owner._parents = f.keytone['request']['predecessor_history_sha256']
    owner._frame_hash = f.keytone['request']['frame_sha256']
    owner._pending_analog_ff = copy.deepcopy(f.keytone['pending_analog_ff_before_cleanup'])
    assert owner.snapshot() == f.keytone
    return owner


def test_default_and_earlier_phases_do_not_inspect_guest_or_grant_output(pending_ff_restart_fixture):
    f = pending_ff_restart_fixture
    f.owner._read = lambda *a: pytest.fail('unready output owner inspected RAM')
    f.owner._regs = lambda *a: pytest.fail('unready output owner inspected CPU')
    assert not issue(f)
    f.owner.enabled = True
    f.keytone['native_sleep_call'] = None
    assert not issue(f)


def test_output_preserves_first_ff_and_absent_cleanup_with_strict_unknown_readback(pending_ff_restart_fixture):
    f = pending_ff_restart_fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), copy.deepcopy((f.keytone, f.afe, f.operation, f.second_vbi))
    assert issue(f)
    state, analog = f.owner.snapshot(), f.analog_owner.snapshot()
    assert analog['captured_request'] == f.analog['captured_request']
    assert analog['mcu_power_requests'] == analog['mcu_pending_ff_restart_requests'] == 1
    assert state['mcu_restart_ff_requests'] == 1 and state['pending_power_request']
    assert f.backing[PORT] == analog['authored_configuration_word'] == state['authored_bus_word'] == 0xFF
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert not any(key in analog for key in ('captured_partial_low2_clear', 'captured_second_queued_zero', 'captured_third_queued_ff'))
    assert (bytes(f.low), bytes(f.sram), (f.keytone, f.afe, f.operation, f.second_vbi)) == before
    f.owner.enabled = f.analog_owner.enabled = False
    for action in (lambda: issue(f), lambda: f.owner.read_override(PORT, 2),
                   lambda: f.analog_owner.read_override(PORT, 2),
                   lambda: f.analog_owner.record_pending_ff_restart(),
                   lambda: f.analog_owner.record_partial_low2_clear()):
        with pytest.raises(Trap):
            action()


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(width=2.0),
    dict(value=0), dict(value=True), dict(value=0x1F), dict(address=PORT + 4), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_only_exact_second_ff_bus_output_is_admitted(pending_ff_restart_fixture, changes):
    f = pending_ff_restart_fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        issue(f, **changes)
    assert (f.owner.snapshot(), f.analog_owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('register', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_actual_queue_store_operands_and_caller_remain_required(pending_ff_restart_fixture, register):
    f = pending_ff_restart_fixture
    f.owner.enabled = True
    f.regs[register] ^= 1
    with pytest.raises(Trap):
        issue(f)
    assert f.owner.snapshot()['mcu_restart_ff_requests'] == 0


@pytest.mark.parametrize('change', [
    lambda f: f.backing.__setitem__(PORT, 0),
    lambda f: f.backing.__setitem__(0x80500200, 0x77),
    lambda f: f.analog_owner.__setattr__('_partial_low2_clear', {}),
    lambda f: f.analog_owner.__setattr__('_second_queued_zero', {}),
    lambda f: f.analog_owner.__setattr__('_third_queued_ff', {}),
    lambda f: f.keytone.update(issued_start_replies=1),
    lambda f: f.keytone.update(native_sleep_return={}),
    lambda f: f.keytone.update(invalidating_native_write={}),
    lambda f: f.keytone['request'].update(write_ordinal=True),
    lambda f: f.keytone['pending_analog_ff_before_cleanup'].update(original_analog_snapshot_sha256='0' * 64),
    lambda f: f.operation['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.second_vbi.update(captured_request=None),
    lambda f: f.low.__setitem__(0x45B7C, 3),
    lambda f: f.low.__setitem__(0x45B80, 1),
    lambda f: f.low.__setitem__(0x45B90, 0),
    lambda f: f.low.__setitem__(0x45B94, 1),
    lambda f: f.low.__setitem__(0x45B77, 1),
    lambda f: f.low.__setitem__(0x280AC + 0x7C, 1),
    lambda f: f.sram.__setitem__(FRAME_SP - 0x40000000 + 0x14, 0),
    lambda f: f.sram.__setitem__(0x5ED8, 0),
])
def test_old_cleanup_or_changed_native_sleep_phase_cannot_grant_second_ff(pending_ff_restart_fixture, change):
    f = pending_ff_restart_fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot(), f.analog_owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        issue(f)
    assert (f.owner.snapshot(), f.analog_owner.snapshot(), f.backing) == before


def test_actual_native_second_ff_store_and_leaf_tail_require_no_new_input_or_guest_patch(pending_ff_restart_fixture):
    f = pending_ff_restart_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    owner = AnalogPendingFFRestartRequest(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before = copy.deepcopy((f.keytone, f.afe, f.operation, f.second_vbi))
    writes = []
    def read(*args):
        pytest.fail('the captured zero-flag tail requested physical analog readback')
    def write(cpu, offset, width, value, user):
        assert owner.write_override(0x80500000 + offset, width, value,
            pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        writes.append((0x80500000 + offset, width, value, cpu.reg_read(REGS[15])))
    def code(cpu, pc, width, user):
        if pc == RETURN_PC:
            cpu.emu_stop()
    cpu.mmio_map(0x80500000, 0x1000, read, None, write, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(STORE_PC | 1, 0, count=64)
    assert cpu.reg_read(REGS[15]) == RETURN_PC
    assert writes == [(PORT, 2, 0xFF, STORE_PC)]
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert (f.keytone, f.afe, f.operation, f.second_vbi) == before
    assert owner.snapshot()['mcu_restart_ff_requests'] == 1
    assert f.analog_owner.snapshot()['captured_request'] == f.analog['captured_request']


def test_actual_output_proof_allows_only_future_return_reply_and_rejects_old_queue_rollback(pending_ff_restart_fixture):
    f = pending_ff_restart_fixture
    policy = restored_keytone(f)
    before = policy.snapshot()
    policy.configure_pending_ff_restart_snapshot(f.owner.snapshot)
    assert policy.snapshot() == before
    with pytest.raises(Trap):
        policy._register_queue('sleep-return')  # Dequeued guest output has not yet been accepted by its owner.
    f.owner.enabled = True
    assert issue(f)
    policy._register_queue('sleep-return')
    policy._register_queue('reply')
    assert policy.snapshot() == before
    for phase in ('idle', 'request', 'initial-poll', 'sleep-call'):
        with pytest.raises(Trap):
            policy._register_queue(phase)
    struct.pack_into('<8I', f.low, 0x45B7C, 1, 1, PORT, 0xFF, 0, 0, 0, 0)
    f.low[0x45B74:0x45B7C] = bytes.fromhex('0001000100000000')
    with pytest.raises(Trap, match='no1/1 rollback'):
        policy._register_queue('reply')


@pytest.mark.parametrize('key', ['keytone_request_sha256', 'keytone_sleep_call_sha256'])
def test_another_request_or_wait_cannot_borrow_the_restart_output(pending_ff_restart_fixture, key):
    f = pending_ff_restart_fixture
    f.owner.enabled = True
    assert issue(f)
    policy = restored_keytone(f)
    policy.configure_pending_ff_restart_snapshot(f.owner.snapshot)
    f.owner._request['proof'][key] = '0' * 64
    with pytest.raises(Trap):
        policy._register_queue('reply')
    assert policy.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(registers=None),
    dict(analog_power_snapshot=None), dict(keytone_snapshot=None), dict(afe_start_snapshot=None),
    dict(operation_snapshot=None), dict(second_vbi_snapshot=None), dict(known_gain_word=None), dict(record_pending_ff_restart=None)])
def test_typed_constructor_callbacks_are_required(pending_ff_restart_fixture, changes):
    f = pending_ff_restart_fixture
    with pytest.raises(ValueError):
        AnalogPendingFFRestartRequest(f.image, **(f.kwargs | changes))


def test_image_identity_and_callback_binding_do_not_create_or_reset_history(pending_ff_restart_fixture):
    f = pending_ff_restart_fixture
    with pytest.raises(ValueError):
        AnalogPendingFFRestartRequest(b'not the external image', **f.kwargs)
    policy = restored_keytone(f)
    with pytest.raises(ValueError):
        policy.configure_pending_ff_restart_snapshot(None)
    policy.configure_pending_ff_restart_snapshot(f.owner.snapshot)
    with pytest.raises(ValueError):
        policy.configure_pending_ff_restart_snapshot(f.owner.snapshot)
    assert not f.owner.write_override(PORT + 4, 2, 0, pc=0)
    assert f.owner.read_override(PORT + 4, 2) is None
