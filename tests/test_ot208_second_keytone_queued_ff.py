"""Real second-tone queued FF output; no additional reply/readback/IRQ.

Positive component records come from the complete external pre-store capture.
Negative mutations are labelled unit fixtures, not runtime observations.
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
from ot208.analog_second_keytone_queued_ff import AnalogSecondKeytoneQueuedFFRequest
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
PARENTS = ('keytone', 'low2', 'wt', 'vbi', 'fir', 'med', 'operation', 'afe', 'zero')


@pytest.fixture(scope='module')
def evidence():
    firmware, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SECOND_KEYTONE_FF_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and actual second-keytone queued-FF checkpoint are required')
    root = Path(capture)
    encoded = (root / 'boundary-diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == '0eb1be03197bcc6e12a7e5dcefa02b4d7a44879cf7ee794a8e3e33d2c1345b5a'
    diagnostic = json.loads(encoded)
    assert diagnostic['instruction_admissions'] == 198654298 and diagnostic['device_clock_ticks'] == 362029061
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    assert sha256(low).hexdigest() == '252f5de13dbf5b152c0569e5ae08b25221624dcb05cdff34096c28861d2046ae'
    assert sha256(sram).hexdigest() == '04987b100a80701c4a8354badb38ea8e5162068375bae425cbede91491701b6d'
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
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        zero=copy.deepcopy(diagnostic['analog_second_keytone_queued_zero']))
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
    for private, public in (('_request', 'captured_request'), ('_pending_ff_restart', 'captured_pending_ff_restart'),
        ('_second_shutdown_low2', 'captured_second_shutdown_low2_clear'), ('_second_keytone_zero', 'captured_second_keytone_zero')):
        setattr(f.analog, private, copy.deepcopy(actual[public]))
    assert f.analog.snapshot() == actual
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog.snapshot,
        keytone_snapshot=lambda: f.keytone, second_low2_snapshot=lambda: f.low2, second_wt_snapshot=lambda: f.wt,
        third_vbi_snapshot=lambda: f.vbi, third_fir_snapshot=lambda: f.fir, third_med_snapshot=lambda: f.med,
        third_operation_snapshot=lambda: f.operation, afe_start_snapshot=lambda: f.afe,
        zero_snapshot=lambda: f.zero, known_gain_word=lambda: f.backing[0x80500200],
        record_queued_ff=f.analog.record_second_keytone_queued_ff)
    f.owner = AnalogSecondKeytoneQueuedFFRequest(image, **f.kwargs)
    return f


def issue(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0xFF, pc=STORE_PC, sp=FRAME_SP) | changes))


def parents(f):
    return copy.deepcopy(tuple(getattr(f, k) for k in PARENTS))


def test_complete_actual_archive_preserves_zero_and_pending_sleep_without_execution(evidence, monkeypatch):
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state
    root, firmware, image, diagnostic, low, sram = evidence
    monkeypatch.setattr(OT208Machine, 'run', lambda *a, **kw: pytest.fail('archive check executed firmware'))
    m = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])),
                   root / 'next-boundary.ppst')
    assert m.cpu.reg(15) == STORE_PC and m.device_clock() == 362029061
    assert m.analog_audio_power_request.snapshot() == diagnostic['analog_audio_power_request']
    assert m.analog_second_keytone_queued_zero.snapshot() == diagnostic['analog_second_keytone_queued_zero']
    assert json.loads(json.dumps(m.virtual_second_keytone_start.snapshot())) == diagnostic['virtual_second_keytone_start']
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram


def test_default_and_unissued_zero_delegate_without_guest_inspection(fixture):
    f = fixture
    f.owner._read = lambda *a: pytest.fail('disabled or early owner inspected memory')
    f.owner._regs = lambda *a: pytest.fail('disabled or early owner inspected CPU')
    before = f.owner.snapshot(), f.analog.snapshot()
    assert not issue(f) and (f.owner.snapshot(), f.analog.snapshot()) == before
    f.owner.enabled = True
    f.zero['mcu_zero_requests'] = 0
    assert not issue(f)


def test_one_ff_preserves_every_prior_record_and_unknown_upper11(fixture):
    f = fixture
    f.owner.enabled = True
    before = bytes(f.low), bytes(f.sram), parents(f), f.analog.snapshot()
    assert issue(f)
    expected = before[3] | dict(authored_configuration_word=0xFF, mcu_second_keytone_ff_requests=1,
        captured_second_keytone_ff=dict(address=PORT, width=2, value=0xFF, pc=STORE_PC),
        partial_control_word=dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected
    assert (bytes(f.low), bytes(f.sram), parents(f)) == before[:3]
    state = f.owner.snapshot()
    assert (state['authored_bus_word'], state['representative'], state['known_mask'], state['unknown_mask']) == (0xFF, 0x1F, 0x1F, 0xFFE0)
    proof = state['captured_request']['proof']
    assert proof['known_gain_word'] == 0x44 and proof['keytone_observed_write_count'] == 55060
    assert proof['keytone_request_write_ordinal'] == 55033
    for key, value in (('keytone_request_sha256', f.keytone['request']),
        ('keytone_sleep_call_sha256', f.keytone['native_sleep_call']), ('zero_request_sha256', f.zero['captured_request']),
        ('source_analog_zero_history_sha256', before[3])):
        assert proof[key] == sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    old = copy.deepcopy(proof)
    state['captured_request']['proof']['zero_request_sha256'] = 'changed copy'
    assert f.owner.snapshot()['captured_request']['proof'] == old
    assert f.keytone['native_sleep_return'] is None and f.keytone['start_reply'] is None


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=1), dict(width=4), dict(value=0),
    dict(value=True), dict(address=PORT + 4), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_exact_ff_bus_shape_is_required_before_publication(fixture, changes):
    f = fixture
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap): issue(f, **changes)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == before


@pytest.mark.parametrize('n', [0, 1, 2, 3, 4, 5, 6, 7, 13, 14, 15])
def test_actual_ff_dequeue_operands_are_required(fixture, n):
    f = fixture
    f.owner.enabled = True
    f.regs[n] ^= 1
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('address', [0x45B7C, 0x45B80, 0x45BA0, 0x45BB4, 0x45BB8,
    0x45B75, 0x280C4, 0x28120, 0x28128, 0x2812C, 0x28130, 0x40005ED8, 0x40006594, FRAME_SP + 0x44])
def test_live_queue4_flags_am5_and_subsequent_kernel_timer_context_are_required(fixture, address):
    f = fixture
    f.owner.enabled = True
    memory, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
    memory[offset] ^= 1  # Deliberately malformed test capture.
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('change', [
    lambda f: f.zero['captured_request'].update(value=0xFF),
    lambda f: f.zero['captured_request']['proof'].update(keytone_request_sha256='0' * 64),
    lambda f: f.zero['captured_request']['proof'].update(keytone_sleep_call_sha256='0' * 64),
    lambda f: f.zero['captured_request']['proof'].update(source_analog_history_sha256='0' * 64),
    lambda f: f.zero['captured_request']['proof'].update(predecessor_history_sha256='0' * 64),
    lambda f: f.zero.update(known_mask=0xFFFF),
    lambda f: f.keytone.update(native_sleep_return={'synthetic': 'late'}),
    lambda f: f.keytone.update(start_reply={'value': 2}),
    lambda f: f.keytone.update(invalidating_native_write={'value': 1}),
    lambda f: f.keytone.update(observed_absolute_writes=55032),
    lambda f: f.keytone['native_sleep_call'].update(kernel_clock=1869),
    lambda f: f.wt['virtual_inputs'][6].update(control=2),
    lambda f: f.low2.update(global_store_observed=False),
    lambda f: f.analog._second_shutdown_low2.update(unknown_mask=0),
    lambda f: f.analog._second_keytone_zero.update(value=1),
])
def test_changed_zero_request_wait_source_history_or_spent_predecessor_is_rejected(fixture, change):
    f = fixture
    f.owner.enabled = True
    change(f)
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('gain', [0, True, 0x44 + 1])
def test_authored_gain44_is_fresh_typed_input_to_output_guard(fixture, gain):
    f = fixture
    f.owner.enabled = True
    f.backing[0x80500200] = gain
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('changes', [dict(value=True), dict(value=0), dict(pc=STORE_PC + 2)])
def test_dedicated_ff_publication_is_atomic_on_wrong_shape(fixture, changes):
    before = fixture.analog.snapshot(), dict(fixture.backing)
    with pytest.raises(Trap): fixture.analog.record_second_keytone_queued_ff(**changes)
    assert (fixture.analog.snapshot(), fixture.backing) == before


def test_replay_readback_and_original_authority_retirement_remain_strict(fixture):
    f = fixture
    f.owner.enabled = True
    assert issue(f)
    f.owner.enabled = False
    before = f.owner.snapshot(), f.analog.snapshot()
    for action in (lambda: issue(f), lambda: f.owner.read_override(PORT, 2),
                   lambda: f.analog.read_override(PORT, 2, pc=0)):
        with pytest.raises(Trap): action()
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


def test_changed_live_code_or_failed_publication_cannot_capture_ff(fixture):
    f = fixture
    f.owner.enabled = True
    ordinary = f.owner._read
    f.owner._read = lambda a, n: bytes(n) if a == 0x080D8E20 else ordinary(a, n)
    before = f.owner.snapshot(), f.analog.snapshot()
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before
    f.owner._read = ordinary
    f.owner._record = lambda **kwargs: None  # Explicit failed-publication test double.
    with pytest.raises(Trap): issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


def test_native_single_ff_strh_has_no_ram_readback_irq_or_reply_effect(fixture):
    f = fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for a, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image), (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(a, size)
        cpu.mem_write(a, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs): cpu.reg_write(reg, value)
    owner = AnalogSecondKeytoneQueuedFFRequest(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    before, writes, ordinary = parents(f), [], []
    def forbidden_read(*args): pytest.fail('output-only FF requested physical readback')
    def write(cpu, offset, width, value, user):
        address, pc = 0x80500000 + offset, cpu.reg_read(REGS[15])
        assert owner.write_override(address, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        writes.append((address, width, value, pc))
    cpu.mmio_map(0x80500000, 0x1000, forbidden_read, None, write, None)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, mode, a, w, v, user: ordinary.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STORE_PC | 1, 0, count=1)
    assert cpu.reg_read(REGS[15]) == STORE_PC + 2 and writes == [(PORT, 2, 0xFF, STORE_PC)]
    assert not ordinary and parents(f) == before
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert [cpu.reg_read(r) for r in REGS[:15]] == f.regs[:15]
    assert f.backing[PORT] == 0xFF and f.keytone['issued_start_replies'] == 0
    assert f.analog.snapshot()['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)


@pytest.mark.parametrize('changes', [dict(enabled=1), dict(zero_snapshot=None),
    dict(known_gain_word=None), dict(record_queued_ff=None)])
def test_typed_constructor_and_new_callbacks_are_required(fixture, changes):
    with pytest.raises(ValueError): AnalogSecondKeytoneQueuedFFRequest(fixture.image, **(fixture.kwargs | changes))
