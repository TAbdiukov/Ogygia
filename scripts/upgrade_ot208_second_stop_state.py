"""Prospectively select one approved OT-208 policy in a genuine archive.

No CPU instruction, contact, guest-memory write or device event is executed.
The input remains unchanged; a new complete archive is verified by the normal
selected-profile loader. Existing observations are never repaired or rebased.
"""
from dataclasses import replace
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sys

REPOSITORY = Path(__file__).resolve().parents[1]
if str(REPOSITORY / 'src') not in sys.path:
    sys.path.insert(0, str(REPOSITORY / 'src'))
DEFAULT_CONFIG = REPOSITORY / 'profiles/ot208-unlocked.toml'


def _external(value, label):
    path = Path(value).expanduser().resolve()
    if path.is_relative_to(REPOSITORY):
        raise ValueError(f'{label} must be outside the repository')
    return path


def _paths(firmware, input_archive, output_archive, config):
    if Path(output_archive).is_symlink():
        raise ValueError('Output must not be a symbolic link')
    firmware = _external(firmware, 'Firmware')
    seed = _external(input_archive, 'Input archive')
    target = _external(output_archive, 'Output archive')
    config = Path(config).expanduser().resolve()
    if not firmware.exists() or not seed.is_file() or not config.is_file():
        raise ValueError('Firmware, input archive and configuration must exist')
    for protected in (firmware, seed, config):
        if target == protected or (target.exists() and target.samefile(protected)):
            raise ValueError('Output aliases a protected firmware, input archive or configuration')
    if target.exists():
        raise ValueError('Output must be a new archive; existing files are never overwritten')
    if firmware.is_dir() and target.is_relative_to(firmware):
        raise ValueError('Output must be separate from the firmware directory')
    return firmware, seed, target, config


def _require_unobserved(machine):
    owner = machine.virtual_second_wt_stop_service
    if owner is None or owner.enabled is not False:
        raise ValueError('A fresh disabled second-stop observer is required')
    if (any(getattr(owner, name) is not None for name in (
            '_pre', '_request', '_invalid', '_clear', '_control_stop', '_vbi_stop',
            '_native_clear', '_deadline', '_last_tick'))
            or owner._saw_store or owner._event or owner._completed or owner._stage
            or owner._inputs or owner._end_store or owner._native_state2):
        raise ValueError('Existing second-stop request, pre-store, invalidation or input history cannot be upgraded')
    if machine.diagnostic_memory_read(0x12748, 2) != b'\x03\0':
        raise ValueError('Upgrade requires native playing state3/stop0 before the future stop store')
    first, keytone = machine.virtual_wt_stop_service.snapshot(), machine.virtual_keytone_start.snapshot()
    if (first['issued_notifications'], keytone['issued_test_inputs']) not in ((0, 0), (7, 2)):
        raise ValueError('Upgrade supports genuine no-SIM or completed first-Star histories only')


def _require_second_keytone_unobserved(machine):
    owner = machine.virtual_second_keytone_start
    if owner is None or owner.enabled is not False:
        raise ValueError('A fresh disabled second-keytone observer is required')
    fields = (
            '_idle', '_pre', '_accepted_request', '_request_commit', '_request',
            '_initial_poll', '_sleep_call', '_sleep_return', '_reply', '_invalidated',
            '_parents', '_frame_hash')
    if (any(not hasattr(owner, name) or getattr(owner, name) is not None for name in fields)
            or getattr(owner, '_pending_analog_ff', None) is not None):
        raise ValueError('Existing second-keytone input, pre/store/commit, wait or invalidation history cannot be upgraded')
    total = owner._observed_total
    if total is not None and (type(total) is not int or total < 1):
        raise ValueError('Second-keytone accepted-write observation is invalid')
    state = owner.snapshot()
    if any(type(state.get(name)) is not int or state[name] != 0 for name in (
            'issued_test_inputs', 'issued_idle_inputs', 'issued_start_replies',
            'recorded_native_requests', 'initial_authored_polls')):
        raise ValueError('Second-keytone input or request credit must remain unused')
    vbi = machine.vbi_third_audio_notification.snapshot()
    if vbi.get('pending_notification') is True:
        # This is the actual native precondition, before a fresh MCU request1.
        # Never reinterpret a retained1 or a later poll as missing idle history.
        from ot208.virtual_second_keytone_start import ADDRESS, IDLE_PC, FRAME_SP, SETUP_WRITES
        if (machine.cpu.reg(15) != IDLE_PC
                or machine.board.sherif._words.get(ADDRESS) != 3
                or machine.board.sherif.word_known_mask(ADDRESS) != 0xFFFF):
            raise ValueError('Second-keytone upgrade requires the native idle precondition and authored control3 before a fresh request')
        owner._context(IDLE_PC, FRAME_SP, phase='idle')
        owner._predecessors()
        _, recent = owner._history(3)
        expected = [dict(operation='write', address=a, width=2, pc=p) for a, p in SETUP_WRITES]
        if len(recent) < len(expected) or recent[-len(expected):] != expected:
            raise ValueError('Second-keytone native setup history is incomplete')
    elif (vbi.get('pending_notification') is not False
            or vbi.get('mcu_notification_requests') != 0 or vbi.get('captured_request') is not None):
        raise ValueError('Third-notification history is neither an earlier phase nor the guarded native idle boundary')


def _require_third_stop_unobserved(machine):
    owner = machine.virtual_third_wt_stop_service
    if owner is None or owner.enabled is not False:
        raise ValueError('A fresh disabled third-stop observer is required')
    if (any(getattr(owner, name) is not None for name in (
            '_pre', '_request', '_invalid', '_clear', '_control_stop', '_vbi_stop',
            '_native_clear', '_deadline', '_last_tick'))
            or owner._saw_store or owner._event or owner._completed or owner._stage
            or owner._inputs or owner._end_store or owner._native_state2):
        raise ValueError('Existing third-stop pre/store/input/invalidation history cannot be upgraded')
    if machine.cpu.reg(15) == 0x080E90CE:
        owner._first_context(committed=False)
        return
    # Earlier genuine idle/editor checkpoints may select the same future
    # capability as reset does. No producer, request or input is reconstructed;
    # the later original store must still pass every third-stop guard.
    budgets = (machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        machine.virtual_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'])
    screen = machine.diagnostic_memory_read(0x712C6, 4)
    if (budgets not in ((1, 0, 0, 0, 0), (1, 7, 2, 0, 0), (1, 7, 2, 7, 2))
            or machine.diagnostic_memory_read(0x12748, 2) != b'\x03\0'
            or screen not in (bytes.fromhex('e536e536'), bytes.fromhex('ed36ed36'))
            or machine.keypad.pressed or machine.keypad.snapshot()['status']
            or machine._pending_contact_irq
            or machine.diagnostic_memory_read(0x42E38, 1) != machine.diagnostic_memory_read(0x42E39, 1)):
        raise ValueError('Third-stop upgrade requires a genuine earlier released standby/editor or native pre-store boundary')


def _require_keytone_cycle_unobserved(machine):
    owner = machine.virtual_keytone_cycle
    if owner is None or owner.enabled is not False:
        raise ValueError('A fresh disabled keytone-cycle3 observer is required')
    fields = ('_idle', '_pre', '_accepted_request', '_request_commit', '_request',
              '_initial_poll', '_sleep_call', '_sleep_return', '_reply', '_invalidated',
              '_parents', '_frame_hash')
    if (type(owner.cycle_serial) is not int or owner.cycle_serial != 3
            or any(not hasattr(owner, name) or getattr(owner, name) is not None for name in fields)
            or getattr(owner, '_pending_analog_ff', None) is not None):
        raise ValueError('Existing keytone-cycle3 input, pre/store/commit, wait or invalidation history cannot be upgraded')
    total = owner._observed_total
    if total is not None and (type(total) is not int or total < 1):
        raise ValueError('Keytone-cycle3 accepted-write observation is invalid')
    public = owner.snapshot()
    if any(type(public.get(name)) is not int or public[name] != 0 for name in (
            'issued_test_inputs', 'issued_idle_inputs', 'issued_start_replies',
            'recorded_native_requests', 'initial_authored_polls')):
        raise ValueError('Keytone-cycle3 input or request credit must remain unused')
    for name, count in (('_queued_zero', 'mcu_zero_requests'), ('_queued_ff', 'mcu_ff_requests')):
        callback = getattr(owner, name, None)
        output = callback() if callable(callback) else None
        if output is not None and (type(output) is not dict or output.get('captured_request') is not None
                or type(output.get(count)) is not int or output[count] != 0):
            raise ValueError('Existing keytone-cycle3 queued-output history cannot be upgraded')
    program = machine.native_audio_programming_cycle.snapshot()
    if not isinstance(program, dict):
        raise ValueError('Keytone-cycle3 programming history is unavailable')
    if program.get('completed') is True:
        from ot208.virtual_keytone_cycle import ADDRESS, IDLE_PC, FRAME_SP, SETUP_WRITES
        if (machine.cpu.reg(15) != IDLE_PC
                or machine.board.sherif._words.get(ADDRESS) != 3
                or machine.board.sherif.word_known_mask(ADDRESS) != 0xFFFF):
            raise ValueError('Keytone-cycle3 upgrade requires the native idle precondition and authored control3')
        owner._context(IDLE_PC, FRAME_SP, phase='idle')
        owner._predecessors()
        _, recent = owner._history(3)
        expected = [dict(operation='write', address=a, width=2, pc=p) for a, p in SETUP_WRITES]
        if len(recent) < len(expected) or recent[-len(expected):] != expected:
            raise ValueError('Keytone-cycle3 native setup history is incomplete')
        return
    # Earlier states may choose the same future capability as reset. Partial
    # programming cannot be normalized into an unobserved or completed job.
    if (program.get('phase') != 'unissued' or program.get('completed') is not False
            or any(program.get(name) is not None for name in (
                'captured_native_request', 'captured_am_enqueue', 'captured_am_dequeue',
                'captured_am_dequeue_store', 'captured_notification', 'predecessor_history_sha256',
                'source_analog_history_sha256', 'third_stop_history_sha256', 'invalidating_native_observation'))
            or program.get('native_am_store_history') != [] or program.get('prefix_stores') != []
            or type(program.get('fir', {}).get('captured_halfwords')) is not int
            or program['fir']['captured_halfwords'] != 0
            or program.get('med', {}).get('captured_accesses') != []
            or program.get('operation', {}).get('issued') is not False):
        raise ValueError('Keytone-cycle3 requires unissued earlier programming or the exact complete native idle boundary')
    budgets = (machine.virtual_initial_playback_ack.snapshot()['issued_test_inputs'],
        machine.virtual_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_second_wt_stop_service.snapshot()['issued_notifications'],
        machine.virtual_second_keytone_start.snapshot()['issued_test_inputs'],
        machine.virtual_third_wt_stop_service.snapshot()['issued_notifications'])
    if (budgets not in ((1, 0, 0, 0, 0, 0), (1, 7, 2, 0, 0, 0), (1, 7, 2, 7, 2, 0))
            or machine.diagnostic_memory_read(0x12748, 2) != b'\x03\0'
            or machine.diagnostic_memory_read(0x712C6, 4) not in (bytes.fromhex('e536e536'), bytes.fromhex('ed36ed36'))
            or machine.keypad.pressed or machine.keypad.snapshot()['status']
            or machine._pending_contact_irq
            or machine.diagnostic_memory_read(0x42E38, 1) != machine.diagnostic_memory_read(0x42E39, 1)):
        raise ValueError('Keytone-cycle3 upgrade requires a genuine earlier released standby/editor')


def _inspection(machine):
    """Observe actual guest data through the model's archive-read contract."""
    from phoneemu.savestates import export_context
    from ot208.state import read_memory_for_archive
    return dict(cpu=export_context(machine.cpu.save(), machine.cpu),
        memory=[dict(region.snapshot(), sha256=sha256(read_memory_for_archive(
            machine, region.base, region.size)).hexdigest()) for region in machine.memory.descriptors],
        nor_sha256=sha256(bytes(machine.flash_bus.baseline)).hexdigest(),
        instruction_clock=machine.instruction_clock(), device_clock=machine.device_clock(),
        sleep_elapsed_ticks=machine._sleep_elapsed_ticks, pending=machine.pending,
        first_stop=machine.virtual_wt_stop_service.snapshot(), keytone=machine.virtual_keytone_start.snapshot(),
        initial_playback=machine.virtual_initial_playback_ack.snapshot(),
        second_stop=machine.virtual_second_wt_stop_service.snapshot(),
        second_keytone=machine.virtual_second_keytone_start.snapshot(),
        third_stop=machine.virtual_third_wt_stop_service.snapshot(),
        keytone_cycle=(machine.virtual_keytone_cycle.snapshot()
                       if getattr(machine, 'virtual_keytone_cycle', None) is not None else None),
        known_mcu_sherif=machine.board.sherif.snapshot(), keypad=machine.keypad.snapshot())


def upgrade(firmware, input_archive, output_archive, *, config=DEFAULT_CONFIG, policy='second-wt-stop'):
    if policy not in ('second-wt-stop', 'second-keytone-start', 'third-wt-stop', 'keytone-cycle3'):
        raise ValueError('Policy must be second-wt-stop, second-keytone-start, third-wt-stop or keytone-cycle3')
    firmware, seed, target, config = _paths(firmware, input_archive, output_archive, config)
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import load_state, save_state
    selected = load_profile(config)
    if selected.variant != 'alnl1-unlocked' or selected.second_wt_stop_policy != 'virtual-second-stop':
        raise ValueError('Configuration must explicitly select the approved unlocked virtual-second-stop policy')
    if policy == 'second-wt-stop':
        # Selecting one capability must not activate the later keytone inputs.
        selected = replace(selected, second_keytone_start_policy='strict', third_wt_stop_policy='strict',
                           keytone_cycle_policy='strict')
        strict = replace(selected, second_wt_stop_policy='strict')
        component, inspection_key = 'virtual_second_wt_stop_service', 'second_stop'
    elif policy == 'second-keytone-start':
        selected = replace(selected, third_wt_stop_policy='strict', keytone_cycle_policy='strict')
        if selected.second_keytone_start_policy != 'virtual-second-keytone-start':
            raise ValueError('Configuration must explicitly select virtual-second-keytone-start for this target')
        strict = replace(selected, second_keytone_start_policy='strict')
        component, inspection_key = 'virtual_second_keytone_start', 'second_keytone'
    elif policy == 'third-wt-stop':
        selected = replace(selected, keytone_cycle_policy='strict')
        if selected.third_wt_stop_policy != 'virtual-third-stop':
            raise ValueError('Configuration must explicitly select virtual-third-stop for this target')
        strict = replace(selected, third_wt_stop_policy='strict')
        component, inspection_key = 'virtual_third_wt_stop_service', 'third_stop'
    else:
        if selected.keytone_cycle_policy != 'virtual-cycle3-start':
            raise ValueError('Configuration must explicitly select virtual-cycle3-start for this target')
        strict = replace(selected, keytone_cycle_policy='strict')
        component, inspection_key = 'virtual_keytone_cycle', 'keytone_cycle'
    seed_hash = sha256(seed.read_bytes()).hexdigest()
    machine = load_state(OT208Machine(firmware, strict), seed)
    before_guard = _inspection(machine)
    guards = {'second-wt-stop': _require_unobserved,
              'second-keytone-start': _require_second_keytone_unobserved,
              'third-wt-stop': _require_third_stop_unobserved,
              'keytone-cycle3': _require_keytone_cycle_unobserved}
    guards[policy](machine)
    if _inspection(machine) != before_guard:
        raise ValueError('Read-only prospective policy guards unexpectedly changed state')
    before = _inspection(machine)
    # The sole prospective change: select the separately approved capability
    # before any new producer. Never execute/reconstruct that future request.
    machine.profile = selected
    getattr(machine, component).enabled = True
    active = _inspection(machine)
    comparable = dict(active, **{inspection_key: dict(active[inspection_key], enabled=False)})
    if comparable != before:
        raise ValueError('Policy selection unexpectedly changed guest state or existing histories')
    metadata = machine.variant_metadata or {}
    protected = tuple(path for path in (firmware, seed, config, metadata.get('scatter_path'),
        *(item['path'] for item in metadata.get('inputs', ()))) if path is not None)
    save_state(machine, target, protected_inputs=protected)
    restored = load_state(OT208Machine(firmware, selected), target)
    if _inspection(restored) != active:
        raise ValueError('Active-profile archive roundtrip changed CPU, memory, clocks or policy histories')
    if sha256(seed.read_bytes()).hexdigest() != seed_hash:
        raise ValueError('Input archive changed during the upgrade')
    results = {'second-wt-stop': 'prospective_second_stop_policy_selected',
               'second-keytone-start': 'prospective_second_keytone_start_policy_selected',
               'third-wt-stop': 'prospective_third_stop_policy_selected',
               'keytone-cycle3': 'prospective_keytone_cycle3_policy_selected'}
    return dict(result=results[policy],
        chosen_policy=policy, input=str(seed), input_sha256=seed_hash,
        output=str(target), output_sha256=sha256(target.read_bytes()).hexdigest(),
        second_wt_stop_policy=selected.second_wt_stop_policy,
        second_keytone_start_policy=selected.second_keytone_start_policy,
        third_wt_stop_policy=selected.third_wt_stop_policy,
        keytone_cycle_policy=selected.keytone_cycle_policy,
        output_profile=selected.snapshot(),
        instruction_clock=restored.instruction_clock(), device_clock=restored.device_clock(),
        native_second_requests=restored.virtual_second_wt_stop_service.snapshot()['recorded_native_stop_requests'],
        native_second_keytone_requests=restored.virtual_second_keytone_start.snapshot()['recorded_native_requests'],
        native_third_requests=restored.virtual_third_wt_stop_service.snapshot()['recorded_native_stop_requests'],
        native_keytone_cycle_requests=(restored.virtual_keytone_cycle.snapshot()['recorded_native_requests']
                                       if restored.virtual_keytone_cycle is not None else 0),
        guest_execution=False, guest_memory_writes=False, reconstructed_request_history=False,
        prior_histories_preserved=True, active_profile_roundtrip_verified=True)


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path, help='verified external unlocked package')
    parser.add_argument('--input', required=True, type=Path, dest='input_archive', help='genuine earlier complete state')
    parser.add_argument('--output', required=True, type=Path, dest='output_archive', help='new external complete state')
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--policy', choices=('second-wt-stop', 'second-keytone-start', 'third-wt-stop', 'keytone-cycle3'), default='second-wt-stop',
        help='select only this future capability; earlier targets keep every later policy strict; load with the exact output profile')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    from phoneemu.errors import Trap
    try:
        report = upgrade(args.firmware, args.input_archive, args.output_archive, config=args.config, policy=args.policy)
    except (ValueError, OSError, Trap) as error:
        print('OT208 state upgrade refused: ' + str(error), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
