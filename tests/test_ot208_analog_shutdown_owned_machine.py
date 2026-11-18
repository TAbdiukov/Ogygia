"""Genuine fifth analog CPU paths and complete retained-state joins."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_SHUTDOWN_OWNED_FOLLOWUP_RUN')
    if not fw or not value:
        pytest.skip('external image and genuine fifth analog capture required')
    root = Path(value)
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['no_new_contacts']
    profile = OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return fw, profile, root


def until(m, pc):
    def gate(cpu, where, n, user):
        if m.pending is None:
            m.pending = ('stop', 'actual_owned_fifth_analog_gate'); cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, gate, begin=pc, end=pc)
    try: assert m.run(1, quantum=32) == 'actual_owned_fifth_analog_gate'
    finally: m.uc.hook_del(h)


def test_actual_nonzero8_is_readonly_and_roundtrips_full_graph(evidence, tmp_path):
    fw, profile, root = evidence
    path = Path(os.environ['OT208_ANALOG_SHUTDOWN_OWNED_FOLLOWUP_STATE'])
    m = load_state(OT208Machine(fw, profile), path)
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    before = deepcopy((m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_cycle.snapshot(),
        m.opaque_audio_off_cycle.snapshot(), m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()))
    until(m, 0x080D978A)
    assert m.analog_shutdown_epoch._nonzero_done and not m.analog_shutdown_epoch._low2_issued
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_cycle.snapshot(),
        m.opaque_audio_off_cycle.snapshot(), m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()) == before
    target = tmp_path/'actual-fifth-nonzero.ppst'; save_state(m, target)
    r = load_state(OT208Machine(fw, profile), target)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']


@pytest.fixture(scope='module')
def low2(evidence, tmp_path_factory):
    fw, profile, root = evidence
    source = root/'before-low2.ppst'
    assert sha256(source.read_bytes()).hexdigest() == '74749afc798f5377881e8c6a5a40ebfc74b251cd6b7cbb0aa13327d3a24de94e'
    m = load_state(OT208Machine(fw, profile), source)
    before = deepcopy(m.analog_audio_power_request.snapshot())
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    until(m, 0x081842C4)
    o = m.analog_shutdown_epoch
    assert o._low2_done and o._board_store and o._global_store
    expected = deepcopy(before)
    expected.update(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=3,
        captured_shutdown_cycle_low2=[*before['captured_shutdown_cycle_low2'], o._publication()],
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert m.analog_audio_power_request.snapshot() == expected
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    target = tmp_path_factory.mktemp('actual-fifth-low2')/'closed.ppst'; save_state(m, target)
    return m, target


def test_actual_low2_echo_and_fullstate_keep_all139_and_released_digit2(evidence, low2):
    fw, profile, root = evidence
    m, p = low2
    assert m.analog_shutdown_epoch.snapshot()['unknown_mask'] == 0xFFE0
    assert m.analog_audio_power_request.snapshot()['mcu_keytone_cycle_outputs'] == 4
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 12
    assert m.diagnostic_memory_read(0x42E38, 2) == b'\x09\x0A'
    assert m.virtual_sim_card.snapshot()['t0_commands'] == m.sim_dma.snapshot()['accepted_starts'] == 139
    r = load_state(OT208Machine(fw, profile), p)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert r.analog_shutdown_epoch._wt.__self__ is r.virtual_wt_stop_cycle
    assert r.analog_shutdown_epoch._off.__self__ is r.opaque_audio_off_cycle


@pytest.mark.parametrize('kind', ['nonzero', 'ledger', 'stop-hash', 'queue-hash'])
def test_complete_archive_cannot_lose_its_owned_source_or_published_echo(evidence, low2, tmp_path, kind):
    fw, profile, root = evidence
    m = load_state(OT208Machine(fw, profile), low2[1]); o = m.analog_shutdown_epoch
    if kind == 'nonzero': o._nonzero_history = None
    elif kind == 'ledger': m.analog_audio_power_request._shutdown_cycle_low2 = m.analog_audio_power_request._shutdown_cycle_low2[:-1]
    elif kind == 'stop-hash': o._stop_request_hash = None
    else: o._source_queue_hash = None
    target = tmp_path/(kind+'.ppst')
    try: save_state(m, target)
    except (ValueError, Trap): return
    with pytest.raises(ValueError): load_state(OT208Machine(fw, profile), target)


def test_actual_retained_low2_survives_native_reopen_without_expired_memory(evidence):
    fw, profile, root = evidence
    p = root/'before-sixth-fir.ppst'
    assert sha256(p.read_bytes()).hexdigest() == '9235c02eea9d801f64f9b0b52d8a02773a5967b0f779bce0391a938f0aefb418'
    m = load_state(OT208Machine(fw, profile), p)
    assert m.analog_shutdown_epoch._low2_done and m.virtual_wt_stop_cycle._invalid['pc'] == 0x080E8F50
    o = m.analog_shutdown_epoch
    o._read = o._regs = lambda *args: pytest.fail('retained fifth analog proof read expired native data')
    o.validate_state()
