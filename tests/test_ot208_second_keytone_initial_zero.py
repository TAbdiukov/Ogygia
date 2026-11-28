"""Actual A-order queued zero; no start reply or physical readback supplied."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack_into
from types import SimpleNamespace

import pytest

from ot208.analog_audio_power_request import AnalogAudioPowerRequest, PORT, STORE_PC, FRAME_SP
from ot208.analog_second_keytone_queued_zero import AnalogSecondKeytoneQueuedZeroRequest
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from unicorn import UC_HOOK_CODE
from tests import test_ot208_second_keytone_queued_zero as old


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_SECOND_KEYTONE_INITIAL_ZERO_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine A-order second-tone prezero archive required')
    root = Path(value)
    path = root / 'pre_queued_zero.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '84bb63c389c30c978b34183897b553b8e8d4a913e9dd64ea8006756f1526469b'
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    return root, Path(firmware), load_unlocked(firmware)[0].data, diagnostic, (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()


@pytest.fixture
def f(evidence):
    root, firmware, image, diagnostic, low, sram = evidence
    f = SimpleNamespace(image=image, diagnostic=diagnostic, low=bytearray(low), sram=bytearray(sram),
        regs=diagnostic['registers']['registers'][:],
        backing={int(k, 16): v for k, v in diagnostic['afe_configuration']['registers'].items()},
        **{name: deepcopy(diagnostic[key]) for name, key in (
            ('keytone', 'virtual_second_keytone_start'), ('low2', 'opaque_second_analog_audio_power_low2_clear'),
            ('wt', 'virtual_second_wt_stop_service'), ('vbi', 'vbi_third_audio_notification'),
            ('fir', 'dsp_third_upsample_fir_copy'), ('med', 'afe_third_med_configuration_cycle'),
            ('operation', 'opaque_third_afe_audio_operation_reassert'), ('afe', 'afe_pending_audio_start'))})

    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        source, offset = (f.sram, address - 0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(source[offset:offset + size])

    f.read = read
    f.analog = AnalogAudioPowerRequest(image, f.backing, memory_read=read, registers=lambda n: f.regs[n],
        afe_start_snapshot=lambda: f.afe, vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'], enabled=True)
    actual = diagnostic['analog_audio_power_request']
    for field, key in (('_request', 'captured_request'), ('_partial_low2_clear', 'captured_partial_low2_clear'),
        ('_second_queued_zero', 'captured_second_queued_zero'), ('_third_queued_ff', 'captured_third_queued_ff'),
        ('_second_shutdown_low2', 'captured_second_shutdown_low2_clear')):
        setattr(f.analog, field, deepcopy(actual[key]))
    assert f.analog.snapshot() == actual
    f.kwargs = dict(memory_read=read, registers=lambda n: f.regs[n], analog_power_snapshot=f.analog.snapshot,
        keytone_snapshot=lambda: f.keytone, second_low2_snapshot=lambda: f.low2, second_wt_snapshot=lambda: f.wt,
        third_vbi_snapshot=lambda: f.vbi, third_fir_snapshot=lambda: f.fir, third_med_snapshot=lambda: f.med,
        third_operation_snapshot=lambda: f.operation, afe_start_snapshot=lambda: f.afe,
        record_queued_zero=f.analog.record_second_keytone_queued_zero)
    f.owner = AnalogSecondKeytoneQueuedZeroRequest(image, **f.kwargs)
    return f


def test_one_actual_zero_retains_every_earlier_a_record_and_unknown_upper11(f):
    f.owner.enabled = True
    before = old.parents(f), bytes(f.low), bytes(f.sram), f.analog.snapshot()
    assert old.issue(f)
    expected = before[3] | dict(authored_configuration_word=0, mcu_second_keytone_zero_requests=1,
        captured_second_keytone_zero=dict(address=PORT, width=2, value=0, pc=STORE_PC),
        partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected
    assert (old.parents(f), bytes(f.low), bytes(f.sram)) == before[:3]
    proof = f.owner.snapshot()['captured_request']['proof']
    assert proof['keytone_request_write_ordinal'] == 53059
    assert proof['keytone_request_sha256'] == sha256(json.dumps(f.keytone['request'], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    assert f.keytone['issued_test_inputs'] == 1 and f.keytone['issued_start_replies'] == 0


def test_actual_original_single_strh_has_no_ram_irq_readback_or_reply(f):
    old.test_actual_native_single_strh_publishes_zero_without_ram_irq_or_reply(f)


@pytest.mark.parametrize('broken_address', [None, 0x28124, 0x2E2F0, 0x2F8AC, 0x2F8B4, 0x2F880])
def test_sche_timer_neighbor_requires_native_links_and_identity(f, broken_address):
    f.owner.enabled = True
    # Rearrange the two app timers from this capture into the observed menu order.
    pack_into('<I', f.low, 0x28130, 0x2F8A4)
    pack_into('<2I', f.low, 0x2F8B0, 0x2F5DC, 0x28124)
    pack_into('<I', f.low, 0x2F5EC, 0x2F8A4)
    if broken_address is None:
        assert old.issue(f)
    else:
        f.low[broken_address] ^= 4
        with pytest.raises(Trap, match='MED Sleep2 timer'):
            old.issue(f)
        assert f.owner.snapshot()['mcu_zero_requests'] == 0


@pytest.mark.parametrize('broken_address', [
    None, 0x28128, 0x28134, 0x2F550, 0x2F554, 0x2F538, 0x2E2F0, 0x2F5EC,
])
def test_mmi_base_head_requires_the_live_two_tick_chain(f, broken_address):
    f.owner.enabled = True
    pack_into('<5I', f.low, 0x28124, 0, 0, 0x280AC, 0x2F5DC, 0x2F548)
    pack_into('<5I', f.low, 0x2F548, 1, 2, 0x2F518, 0x28124, 0x2E2E4)
    pack_into('<I', f.low, 0x2E2F0, 0x2F548)
    f.low[0x2F524:0x2F530] = b'EMITMMI_Base'
    pack_into('<I', f.low, 0x2F538, 1)
    pack_into('<I', f.sram, 0x5EC8, 0x2F548)
    pack_into('<I', f.sram, 0x5EDC, 2)
    if broken_address is None:
        assert old.issue(f)
    else:
        f.low[broken_address] ^= 4
        with pytest.raises(Trap, match='MED Sleep2 timer'):
            old.issue(f)
        assert f.owner.snapshot()['mcu_zero_requests'] == 0


def test_disabled_and_before_wait_delegate_without_inspection(f):
    old.test_default_and_pre_wait_delegate_without_guest_inspection(f)


def test_replay_and_later_full_read_stay_diagnostic(f):
    old.test_readback_replay_and_original_full_read_retirement_remain_strict(f)


@pytest.mark.parametrize('changes', [dict(width=True), dict(width=4), dict(value=False),
    dict(value=1), dict(pc=STORE_PC + 2), dict(sp=FRAME_SP + 4)])
def test_invalid_native_bus_request_is_atomic(f, changes):
    old.test_wrong_bus_request_is_rejected_before_publication(f, changes)


@pytest.mark.parametrize('bad', ['fir', 'med', 'operation', 'vbi', 'nested', 'wait-descriptor',
    'old-zero', 'old-ff', 'partial', 'stale-request', 'missing-commit', 'timer', 'queue', 'source-stop'])
def test_a_provenance_and_actual_queue_timer_stay_mandatory(f, bad):
    if bad in ('fir', 'med', 'operation', 'vbi'):
        getattr(f, bad)['initial_followup_request']['handle_address'] = True
    elif bad == 'nested':
        f.vbi['captured_request']['proof'].pop('initial_followup_request')
    elif bad == 'wait-descriptor':
        f.keytone['initial_followup_request']['native_open_write']['value'] = False
    elif bad == 'old-zero':
        f.analog._second_queued_zero['value'] = 255
    elif bad == 'old-ff':
        f.analog._third_queued_ff['pc'] += 2
    elif bad == 'partial':
        f.analog._partial_low2_clear['known_mask'] = True
    elif bad == 'stale-request':
        f.keytone['request']['write_ordinal'] -= 1
    elif bad == 'missing-commit':
        f.keytone['native_request_commit'] = None
    elif bad == 'timer':
        f.low[0x280AC + 0x84] ^= 4
    elif bad == 'queue':
        f.low[0x45B7C] = 3
    else:
        f.wt['request']['parents']['analog'] = '0' * 64
    f.owner.enabled = True
    before = f.owner.snapshot(), f.analog.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        old.issue(f)
    assert (f.owner.snapshot(), f.analog.snapshot(), f.backing) == before


def test_failed_publication_or_changed_native_code_cannot_claim_output(f):
    old.test_changed_native_code_and_failed_publication_are_diagnostic(f)


def test_freed_packet_is_not_reconsulted_after_med_owned_lifetime(f):
    f.low[0x12820:0x12844] = bytes(36)
    f.owner.enabled = True
    assert old.issue(f)


@pytest.mark.parametrize('gap, waits', [
    (6_720_000, [(0, 0x28124, 2), (0xFF, 0x28124, 2)]),
    (7_040_000, [(0, 0x2F548, 0), (0xFF, 0x2F548, 0)]),
    (7_200_000, [(0, 0x2F548, 1), (0xFF, 0x28124, 1)]),
])
def test_repeated_zero_digits_render_with_native_timer_orders(gap, waits):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_RAPID_ZERO_RUN')
    if not firmware or not directory:
        pytest.skip('external firmware and native released first-zero checkpoint required')
    root = Path(directory)
    path = root / 'after-first-matched.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'a42d2d14b816902c314cfe87ab32aa49b47a5138b8a146e8e3fb767cae90588d'
    profile = OT208Profile(**json.loads((root / 'matched-settings.json').read_bytes()))
    machine = load_state(OT208Machine(firmware, profile), path)
    assert machine.virtual_sim_card is None and not machine.keypad.pressed
    second = machine.virtual_second_keytone_start
    stores = []

    def observe(uc, pc, size, user):
        if second._sleep_call is not None and second._reply is None:
            head = int.from_bytes(machine.read(0x40005EC8, 4), 'little')
            delta = int.from_bytes(machine.read(0x28128, 4), 'little')
            stores.append((machine.cpu.reg(0), head, delta))

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe, begin=STORE_PC, end=STORE_PC)

    def advance(ticks):
        deadline = machine.device_clock() + ticks
        while machine.device_clock() < deadline:
            assert machine.run(1, quantum=512) == 'budget_exhausted'

    try:
        advance(gap)
        for hold in (480_000, 420_000, 420_000):
            machine.set_contact(0, True)
            advance(hold)
            machine.set_contact(0, False)
            advance(4_000_000)
    finally:
        machine.uc.hook_del(hook)

    assert stores == waits
    assert machine.analog_second_keytone_queued_zero.snapshot()['mcu_zero_requests'] == 1
    assert machine.analog_second_keytone_queued_ff.snapshot()['mcu_ff_requests'] == 1
    assert second.snapshot()['issued_start_replies'] == 1
    assert machine.read(0x712C6, 4) == bytes.fromhex('ed36ed36')
    assert machine.read(0x735C, 10) == ('0000\0').encode('utf-16le')
    assert machine.read(0x42E38, 2) == b'\x08\x08'
    assert sha256(machine.display.last_frame.raw).hexdigest() == '3a79aa03b1d4918712993e61f374ed54a59cf336e53d1c71b72d15f171c50e2b'
