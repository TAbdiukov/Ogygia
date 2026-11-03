"""A single explicit shutdown test input; external native state is required."""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.power_gates import PowerGates
from ot208.virtual_commanded_off import VirtualCommandedOffInput, ADDRESS, READ_PC, FRAME_SP, POWER_PC
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


def test_intrinsic_policy_is_strict_and_refuses_unproved_profiles():
    assert OT208Profile().shutdown_policy == 'strict'
    for choice in (True, 'zero', 'virtual-commanded-off'):
        with pytest.raises(ValueError):
            OT208Profile(shutdown_policy=choice)


@pytest.fixture(scope='module')
def actual():
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_SHUTDOWN_OFF_STATE')
    if not firmware or not filename:
        pytest.skip('external unlocked firmware and actual delayed-shutdown pre-read state required')
    path = Path(filename)
    diagnostic = json.loads(path.with_name('diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(firmware, profile), path)
    assert machine.cpu.reg(15) == READ_PC and machine.instruction_clock() == 206917886
    assert machine.analog_shutdown_queued_zero.snapshot()['mcu_shutdown_zero_requests'] == 1
    return firmware, path, profile, machine


@pytest.fixture
def f(actual):
    m = actual[3]
    row = m.audio_runtime_epochs.active
    c = SimpleNamespace(image=m.firmware.data,
        low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)),
        regs=[m.cpu.reg(n) for n in range(16)],
        zero=deepcopy(m.analog_shutdown_queued_zero.snapshot()),
        stop=deepcopy(row.stop.snapshot()), off=deepcopy(row.off.snapshot()),
        shutdown=deepcopy(row.shutdown.snapshot()), program=deepcopy(row.program.snapshot()),
        tone=deepcopy(row.tone.snapshot()), analog=deepcopy(m.analog_audio_power_request.snapshot()),
        afe=deepcopy(m.afe_pending_audio_start.snapshot()), operation=deepcopy(m.latest_native_audio_operation()),
        clock=m.device_clock(), power=PowerGates(deepcopy(m.board.power_gates.backing)))
    # Restore actual noncanonical passive fields, not invented device responses.
    for key, value in vars(m.board.power_gates).items():
        if key != 'backing':
            setattr(c.power, key, deepcopy(value))
    def read(address, size):
        if 0x08000000 <= address < address + size <= 0x08400000:
            start = address - 0x08000000
            return c.image[start:start + size]
        data, start = (c.sram, address - 0x40000000) if address >= 0x40000000 else (c.low, address)
        return bytes(data[start:start + size])
    c.kwargs = dict(memory_read=read, registers=lambda n: c.regs[n],
        shutdown_zero_snapshot=lambda: c.zero, stop_snapshot=lambda: c.stop,
        off_snapshot=lambda: c.off, shutdown_snapshot=lambda: c.shutdown,
        program_snapshot=lambda: c.program, tone_snapshot=lambda: c.tone,
        analog_power_snapshot=lambda: c.analog, authored_power_word=lambda: c.analog['authored_configuration_word'],
        afe_start_snapshot=lambda: c.afe, latest_operation_snapshot=lambda: c.operation,
        power_snapshot=c.power.snapshot, device_clock=lambda: c.clock)
    c.owner = VirtualCommandedOffInput(c.image, **c.kwargs)
    return c


def read(f, **changes):
    return f.owner.read_override(**(dict(address=ADDRESS, width=2, pc=READ_PC, sp=FRAME_SP) | changes))


def test_default_off_preserves_all_guest_authority_and_does_not_inspect(f):
    f.owner._read = lambda *args: pytest.fail('disabled policy inspected guest memory')
    assert read(f) is None and f.owner.snapshot()['issued_test_inputs'] == 0
    f.owner.enabled = True
    f.zero['mcu_shutdown_zero_requests'] = 0
    assert read(f) is None


def test_actual_request_supplies_only_one_labelled_input_and_real_w1s_is_separate(f):
    f.owner.enabled = True
    parents = deepcopy((f.zero, f.stop, f.off, f.shutdown, f.program, f.tone, f.analog, f.afe, f.operation))
    assert read(f) == 0
    snapshot = f.owner.snapshot()
    assert snapshot['issued_test_inputs'] == 1 and snapshot['retained_control_known_mask'] == 31
    assert snapshot['retained_control_unknown_mask'] == 0xFFE0 and snapshot['captured_native_power_output'] is None
    assert read(f) is None
    assert (f.zero, f.stop, f.off, f.shutdown, f.program, f.tone, f.analog, f.afe, f.operation) == parents
    f.regs[1], f.regs[15] = 0x1000, POWER_PC
    arguments = dict(address=0x80000318, width=2, value=0x1000, pc=POWER_PC, sp=FRAME_SP)
    assert f.owner.preflight_native_power_output(**arguments)
    before = deepcopy(f.power.snapshot())
    assert f.power.write_override(arguments['address'], 2, 0x1000, pc=POWER_PC)
    f.owner.observe_native_power_output(**arguments)
    assert f.owner.snapshot()['captured_native_power_output']['value'] == 0x1000
    assert f.power.snapshot()['canonical_registers'][0x80000308] == before['canonical_registers'][0x80000308] | 0x1000
    f.owner.validate_state()
    snapshot['input']['entry_registers'][0] = 0
    assert f.owner.snapshot()['input']['entry_registers'][0] == 0x80000300


@pytest.mark.parametrize('bad', ['width', 'bool-width', 'pc', 'sp', 'register', 'flag', 'screen',
    'queue', 'code', 'copy', 'zero-hash', 'authority', 'latest-operation', 'next-start', 'clock'])
def test_unproved_consumers_never_consume_input_or_publish_full_zero(f, bad):
    f.owner.enabled = True
    arguments = {}
    if bad == 'width': arguments['width'] = 4
    elif bad == 'bool-width': arguments['width'] = True
    elif bad == 'pc': arguments['pc'] = READ_PC + 2
    elif bad == 'sp': arguments['sp'] = FRAME_SP + 4
    elif bad == 'register': f.regs[0] ^= 4
    elif bad in ('flag', 'screen', 'queue'): f.low[dict(flag=0x96A3D, screen=0x712C6, queue=0x45B80)[bad]] ^= 1
    elif bad == 'code':
        at = READ_PC - 0x08000000
        f.image = f.image[:at] + bytes([f.image[at] ^ 1]) + f.image[at + 1:]
    elif bad == 'copy': f.sram[0x3200] ^= 1
    elif bad == 'zero-hash': f.zero['captured_request']['proof']['stop_history_sha256'] = '0' * 64
    elif bad == 'authority': f.analog['partial_control_word']['unknown_mask'] = 0
    elif bad == 'latest-operation': f.operation['cycle_serial'] -= 1
    elif bad == 'next-start': f.program['phase'] = 'complete'
    else: f.clock = 0
    before = deepcopy(f.analog)
    with pytest.raises(Trap): read(f, **arguments)
    assert f.owner.snapshot()['issued_test_inputs'] == 0 and f.analog == before


def test_wrong_power_output_preflight_is_atomic_and_cannot_grant_afe_permission(f):
    f.owner.enabled = True
    assert read(f) == 0
    f.regs[1], f.regs[15] = 0x1000, POWER_PC
    before = deepcopy(f.power.snapshot())
    with pytest.raises(Trap):
        f.owner.preflight_native_power_output(0x80000318, 4, 0x1000, pc=POWER_PC, sp=FRAME_SP)
    assert f.power.snapshot() == before and f.owner.snapshot()['captured_native_power_output'] is None


def selected(actual):
    firmware, path, profile, _ = actual
    machine = load_state(OT208Machine(firmware, profile), path)
    machine.profile = replace(profile, shutdown_policy='virtual-commanded-off')
    machine.install_commanded_shutdown_policy()
    return machine


def test_explicit_prospective_choice_preserves_legacy_history_and_normal_archive_identity(actual, tmp_path):
    m = selected(actual)
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 0
    target = tmp_path / 'prospective-shutdown.ppst'
    save_state(m, target)
    restored = load_state(OT208Machine(actual[0], m.profile), target)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    with pytest.raises(ValueError):
        load_state(OT208Machine(actual[0], m.profile), actual[1])


def test_real_native_zero_branch_preserves_upper_uncertainty_then_clobbers(actual, tmp_path):
    m = selected(actual)
    memory = bytes(m.diagnostic_memory_read(0, 0x100000))
    prior = deepcopy((m.analog_audio_power_request.snapshot(), [e.stop.snapshot() for e in m.audio_runtime_epochs.epochs]))
    irq = deepcopy(m.interrupts.snapshot())
    assert m.run(19, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == 0x080D978C
    assert m.virtual_commanded_off.snapshot()['issued_test_inputs'] == 1
    assert m.opaque_afe_shutdown_clear.snapshot()['completed'] is True
    assert m.board.afe.backing[0x80500208] == 0 and m.board.afe.backing[0x80400020] == 0
    after = bytearray(memory); after[0x45B78] = 0
    assert m.diagnostic_memory_read(0, 0x100000) == bytes(after)
    assert (m.analog_audio_power_request.snapshot(), [e.stop.snapshot() for e in m.audio_runtime_epochs.epochs]) == prior
    assert m.interrupts.snapshot() == irq
    for address in (0x80500208, 0x80400020):
        with pytest.raises(Trap): m.board.read(address, 2)
    target = tmp_path / 'native-shutdown-tail.ppst'
    save_state(m, target)
    restored = load_state(OT208Machine(actual[0], m.profile), target)
    result = compare(m, restored)
    assert result['equal'], result['differences']


@pytest.fixture(scope='module')
def prepared_state(actual, tmp_path_factory):
    machine = selected(actual)
    path = tmp_path_factory.mktemp('commanded-off') / 'prepared.ppst'
    save_state(machine, path)
    return machine, path


@pytest.mark.parametrize('kind', ['missing-owner', 'null-owner', 'missing-budget', 'missing-zero-history'])
def test_current_archives_cannot_drop_new_or_existing_provenance(actual, prepared_state, tmp_path, kind):
    machine, source = prepared_state
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        if kind == 'missing-owner': root.pop('virtual_commanded_off')
        elif kind == 'null-owner': root['virtual_commanded_off'] = None
        elif kind == 'missing-budget': nodes[root['virtual_commanded_off']['ref']]['attrs'].pop('_input')
        else: nodes[root['analog_audio_power_request']['ref']]['attrs'].pop('_shutdown_zero')
    broken = tmp_path / (kind + '.ppst')
    rewrite(source, broken, change)
    before = (export_context(machine.cpu.save(), machine.cpu), machine.device_clock(),
              deepcopy(machine.analog_audio_power_request.snapshot()), machine.virtual_commanded_off.snapshot())
    with pytest.raises(ValueError): load_state(machine, broken)
    assert (export_context(machine.cpu.save(), machine.cpu), machine.device_clock(),
            machine.analog_audio_power_request.snapshot(), machine.virtual_commanded_off.snapshot()) == before


def test_real_later_med_open_preserves_spent_shutdown_input_and_complete_state(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    filename = os.environ.get('OT208_SHUTDOWN_AFTER_INPUT_STATE')
    if not firmware or not filename:
        pytest.skip('genuine post-input/pre-next-FIR archive required')
    source = Path(filename)
    diagnostic = json.loads(source.with_name('diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    m = load_state(OT208Machine(firmware, profile), source)
    assert m.cpu.reg(15) == 0x080D97C4 and m.instruction_clock() == 210544602
    assert profile.shutdown_policy == 'virtual-commanded-off'
    policy = m.virtual_commanded_off
    assert policy.snapshot()['issued_test_inputs'] == 1
    assert policy._sources['stop']['invalidating_stop_write'] is None
    actual = dict(address=0x12749, width=1, value=0, pc=0x080E8F50)
    assert m.audio_runtime_epochs.active.stop.snapshot()['invalidating_stop_write'] == actual
    assert m.opaque_afe_shutdown_clear.snapshot()['operation_partial_word'] == dict(
        representative=0, known_mask=1, unknown_mask=0xFFFE)
    assert m.analog_audio_power_request.snapshot()['partial_control_word'] == dict(
        representative=0, known_mask=31, unknown_mask=0xFFE0)
    assert not m.keypad.pressed
    policy.validate_state()
    target = tmp_path / 'later-med-open.ppst'
    save_state(m, target)
    restored = load_state(OT208Machine(firmware, profile), target)
    result = compare(m, restored)
    assert result['equal'], result['differences']
    # Explicitly malformed passive history, not a second runtime input.
    m.audio_runtime_epochs.active.stop._invalid = dict(actual, pc=actual['pc'] + 2)
    with pytest.raises(ValueError): policy.validate_state()
