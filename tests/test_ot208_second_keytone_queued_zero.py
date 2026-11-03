"""Actual second-tone queued zero: output only, no new wait reply or power status.

Component fixtures copy the matching complete external capture's public owner
records; the normal-loader check separately verifies archive completeness.
Negative mutations are explicit test data, never observations or guest fixes.
"""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP
from ot208.analog_second_keytone_queued_zero import AnalogSecondKeytoneQueuedZeroRequest
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
PARENTS = ('keytone', 'low2', 'wt', 'vbi', 'fir', 'med', 'operation', 'afe')


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_SECOND_KEYTONE_ZERO_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual second-keytone queued-zero checkpoint are required')
    root = Path(capture)
    encoded = (root / 'boundary-diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == 'ffc3ac9bb5ce5533fc88c8cc384b2b81c0205aa3141547521385f9dc5b135ef9'
    diagnostic = json.loads(encoded)
    assert diagnostic['instruction_admissions'] == 198650057
    assert diagnostic['device_clock_ticks'] == 361869068
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert sha256(low).hexdigest() == '26a141cdf81330a3fec7487cf154a65c271c9b1069ae634fc67c1a2ff9fe4c31'
    assert sha256(sram).hexdigest() == '759cfcdf71869ab58a805cdd70a0390c2fb4077f88e25e1c84f9c4b82abd009b'
    return root, Path(firmware), load_unlocked(firmware)[0].data, diagnostic, low, sram


@pytest.fixture
def fixture(evidence):
    root, firmware, image, diagnostic, low, sram = evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:],
        backing={int(k, 16): v for k, v in diagnostic['afe_configuration']['registers'].items()},
        keytone=copy.deepcopy(diagnostic['virtual_second_keytone_start']),
        low2=copy.deepcopy(diagnostic['opaque_second_analog_audio_power_low2_clear']),
        wt=copy.deepcopy(diagnostic['virtual_second_wt_stop_service']),
        vbi=copy.deepcopy(diagnostic['vbi_third_audio_notification']),
        fir=copy.deepcopy(diagnostic['dsp_third_upsample_fir_copy']),
        med=copy.deepcopy(diagnostic['afe_third_med_configuration_cycle']),
        operation=copy.deepcopy(diagnostic['opaque_third_afe_audio_operation_reassert']),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']))

    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            offset = address - 0x08000000
            return image[offset:offset + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])

    f.read = read
    f.analog = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    actual = diagnostic['analog_audio_power_request']
    f.analog._request = copy.deepcopy(actual['captured_request'])
    f.analog._pending_ff_restart = copy.deepcopy(actual['captured_pending_ff_restart'])
    f.analog._second_shutdown_low2 = copy.deepcopy(actual['captured_second_shutdown_low2_clear'])
    assert f.analog.snapshot() == actual
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog.snapshot,
        keytone_snapshot=lambda: f.keytone, second_low2_snapshot=lambda: f.low2,
        second_wt_snapshot=lambda: f.wt, third_vbi_snapshot=lambda: f.vbi,
        third_fir_snapshot=lambda: f.fir, third_med_snapshot=lambda: f.med,
        third_operation_snapshot=lambda: f.operation, afe_start_snapshot=lambda: f.afe,
        record_queued_zero=f.analog.record_second_keytone_queued_zero)
    f.owner = AnalogSecondKeytoneQueuedZeroRequest(image, **f.kwargs)
    return f


def issue(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0, pc=STORE_PC, sp=FRAME_SP) | changes))


def parents(f):
    return copy.deepcopy(tuple(getattr(f, k) for k in PARENTS))


def test_complete_actual_archive_loads_same_pending_request_without_execution(evidence, monkeypatch):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    root, firmware, image, diagnostic, low, sram = evidence
    monkeypatch.setattr(OT208Machine, 'run', lambda *args, **kwargs: pytest.fail('archive check executed firmware'))
    m = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])),
                   root / 'next-boundary.ppst')
    assert m.cpu.reg(15) == STORE_PC and m.device_clock() == 361869068
    assert m.analog_audio_power_request.snapshot() == diagnostic['analog_audio_power_request']
    # Diagnostic JSON renders native immutable register tuples as JSON arrays;
    # compare that presentation while preserving exact tuple types in memory.
    snapshot = m.virtual_second_keytone_start.snapshot()
    assert type(snapshot['native_sleep_call']['registers']) is tuple
    assert type(snapshot['native_request_pre']['registers']) is tuple
    assert json.loads(json.dumps(snapshot)) == diagnostic['virtual_second_keytone_start']
    assert m.diagnostic_memory_read(0, len(low)) == low
    assert m.diagnostic_memory_read(0x40000000, len(sram)) == sram


def test_default_and_pre_wait_delegate_without_guest_inspection(fixture):
    f = fixture
    f.owner._read = lambda *args: pytest.fail('disabled or early owner inspected guest memory')
    f.owner._regs = lambda *args: pytest.fail('disabled or early owner inspected registers')
    before = f.owner.snapshot(), f.analog.snapshot()
    assert not issue(f) and (f.owner.snapshot(), f.analog.snapshot()) == before
    f.owner.enabled = True
    f.keytone['native_sleep_call'] = None
    assert not issue(f) and f.owner.snapshot()['mcu_zero_requests'] == 0


def test_one_zero_preserves_ff_ff_second1c_and_publishes_only_known_low5(fixture):
    f = fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), parents(f), f.analog.snapshot()
    assert issue(f)
    expected = before[3] | dict(authored_configuration_word=0, mcu_second_keytone_zero_requests=1,
        captured_second_keytone_zero=dict(address=PORT, width=2, value=0, pc=STORE_PC),
        partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected
    assert (bytes(f.low), bytes(f.sram), parents(f)) == before[:3]
    state = f.owner.snapshot()
    assert state['mcu_zero_requests'] == 1 and state['pending_power_request']
    assert (state['representative'], state['known_mask'], state['unknown_mask']) == (0, 0x1F, 0xFFE0)
    proof = state['captured_request']['proof']
    assert proof['keytone_request_write_ordinal'] == 55033
    for key, value in (('keytone_request_sha256', f.keytone['request']),
                       ('keytone_sleep_call_sha256', f.keytone['native_sleep_call']),
                       ('source_analog_history_sha256', before[3])):
        assert proof[key] == sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    original_proof = copy.deepcopy(proof)
    state['captured_request']['proof']['source_analog_history_sha256'] = 'changed copy'
    assert f.owner.snapshot()['captured_request']['proof'] == original_proof
    assert f.keytone['issued_start_replies'] == 0 and f.keytone['native_sleep_return'] is None


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(value=1),
    dict(value=False), dict(address=PORT + 4), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_wrong_bus_request_is_rejected_before_publication(fixture, changes):
    f = fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): issue(f, **changes)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('n', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_real_native_zero_dequeue_operands_are_required(fixture, n):
    f = fixture
    f.owner.enabled = True
    f.regs[n] ^= 1
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('address', [0x45B7C, 0x45B80, 0x45B94, 0x45BB4, 0x45BB8,
    0x45B77, 0x280C4, 0x28120, 0x28128, 0x2812C, 0x28130, 0x40005ED8, 0x40006594, FRAME_SP + 0x44])
def test_actual_queue_am_current_task_and_med_timer_are_required(fixture, address):
    f = fixture
    f.owner.enabled = True
    memory, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
    memory[offset] ^= 1  # Deliberate negative fixture corruption.
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('change', [
    lambda f: f.keytone.update(native_request_pre=None),
    lambda f: f.keytone.update(accepted_native_store=None),
    lambda f: f.keytone.update(native_request_commit=None),
    lambda f: f.keytone['request'].update(source='continuously-observed-new-native-store'),
    lambda f: f.keytone['native_sleep_call'].update(frame_sha256='0' * 64),
    lambda f: f.keytone['native_sleep_call'].update(kernel_clock=1869),
    lambda f: f.keytone['native_sleep_call']['registers'].__setitem__(0, 1),
    lambda f: f.keytone.update(native_sleep_return={'synthetic': 'already returned'}),
    lambda f: f.keytone.update(start_reply={'value': 2}),
    lambda f: f.keytone.update(invalidating_native_write={'value': 1}),
    lambda f: f.keytone.update(observed_absolute_writes=55032),
    lambda f: f.low2.update(global_store_observed=False),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.wt.update(native_state2_observed=False),
    lambda f: f.fir['captured_writes'][0].update(value=0),
    lambda f: f.med['captured_accesses'][0].update(value=0x100),
    lambda f: f.operation['operation_partial_word'].update(known_mask=True),
    lambda f: f.vbi['captured_request'].update(value=0x839),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.analog._second_shutdown_low2.update(unknown_mask=0),
])
def test_stale_or_missing_native_request_wait_and_predecessors_cannot_publish_zero(fixture, change):
    f = fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


def test_changed_native_code_and_failed_publication_are_diagnostic(fixture):
    f = fixture
    f.owner.enabled = True
    ordinary = f.owner._read
    f.owner._read = lambda a, n: bytes(n) if a == 0x080D8E20 else ordinary(a, n)
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_request'] is None
    f.owner._read = ordinary
    f.owner._record = lambda **kwargs: None  # Explicit failed publication double.
    with pytest.raises(Trap): issue(f)
    assert f.owner.snapshot()['captured_request'] is None and f.backing[PORT] == 0x1C


def test_readback_replay_and_original_full_read_retirement_remain_strict(fixture):
    f = fixture
    f.owner.enabled = True
    assert issue(f)
    f.owner.enabled = False
    before = f.owner.snapshot(), f.analog.snapshot()
    for action in (lambda: issue(f), lambda: f.owner.read_override(PORT, 2),
                   lambda: f.analog.read_override(PORT, 2, pc=0)):
        with pytest.raises(Trap): action()
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('changes', [dict(value=False), dict(value=1), dict(pc=STORE_PC + 2)])
def test_dedicated_analog_publication_rejects_wrong_shape_atomically(fixture, changes):
    f = fixture
    before = f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): f.analog.record_second_keytone_queued_zero(**changes)
    assert (f.analog.snapshot(), f.backing) == before


def test_actual_native_single_strh_publishes_zero_without_ram_irq_or_reply(fixture):
    f = fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for a, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(a, size)
        cpu.mem_write(a, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = AnalogSecondKeytoneQueuedZeroRequest(f.image, **(f.kwargs | dict(
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before, writes, ordinary = parents(f), [], []
    def forbidden_read(*args): pytest.fail('queued-zero output requested physical readback')
    def write(cpu, offset, width, value, user):
        address, pc = 0x80500000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
    cpu.mmio_map(0x80500000, 0x1000, forbidden_read, None, write, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, mode, a, w, v, user: ordinary.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert cpu.reg_read(REGS[15]) == STORE_PC + 2 and writes == [(PORT, 2, 0, STORE_PC)]
    assert not ordinary and parents(f) == before
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert [cpu.reg_read(r) for r in REGS[:15]] == f.regs[:15]
    assert f.backing[PORT] == 0 and owner.snapshot()['mcu_zero_requests'] == 1
    assert f.keytone['issued_test_inputs'] == 1 and f.keytone['start_reply'] is None
    assert (f.diagnostic['virtual_wt_stop_service']['issued_notifications'], f.wt['issued_notifications'],
            f.diagnostic['virtual_keytone_start']['issued_test_inputs']) == (7, 7, 2)


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(memory_read=None), dict(keytone_snapshot=None),
    dict(second_low2_snapshot=None), dict(record_queued_zero=None)])
def test_typed_constructor_and_actual_callbacks_are_required(fixture, changes):
    with pytest.raises(ValueError): AnalogSecondKeytoneQueuedZeroRequest(fixture.image, **(fixture.kwargs | changes))
