"""OT756 graphical diagnostic session; guest work and clocks stay model-owned."""
import time

from phoneemu.errors import Trap
from phoneemu.savestates import SlotStore

from .window import OT756Window


def restart_with_nvram(machine, bundle=None, *, protected_inputs=()):
    """Create a native reset using imported data or the original NOR baseline."""
    from phoneemu.nvram import local_nvram_target
    from .flash import BANK_SIZE, SECTOR_SIZE, SECTOR_COUNT
    from .profile import OT756Profile
    from .state import dispose
    local_nvram_target(machine, protected_inputs=protected_inputs)
    profile = machine.profile if bundle is None else OT756Profile(**bundle.config)
    replacement = machine.reset(profile=profile)
    try:
        sectors = {}
        if bundle is not None:
            data, baseline = bundle.data, replacement.flash._baseline
            end = SECTOR_COUNT * SECTOR_SIZE
            if type(data) is not bytes or len(data) != BANK_SIZE:
                raise ValueError('Imported NVRAM does not match the OT756 NOR size')
            if data[end:] != baseline[end:]:
                raise ValueError('Imported NVRAM changes protected OT756 firmware bytes')
            for index in range(SECTOR_COUNT):
                start = index * SECTOR_SIZE
                sector = data[start:start + SECTOR_SIZE]
                if sector != baseline[start:start + SECTOR_SIZE]:
                    sectors[index] = sector
        state = replacement.flash.snapshot()
        state['sectors'] = sectors
        replacement.flash.restore(state)
        target = local_nvram_target(machine, protected_inputs=protected_inputs)
        if bundle is None:
            if target is not None:
                target.unlink(missing_ok=True)
        else:
            replacement.flash._persist(sectors)
    except BaseException:
        dispose(replacement)
        raise
    try:
        machine.trace('host', 'nvram_imported' if bundle is not None else 'nvram_reset',
                      policy='native firmware reset; local backing path retained')
    except (OSError, ValueError) as error:
        print('[emulator] NVRAM reset diagnostics failed: ' + str(error), flush=True)
    return replacement


def run_windowed(machine, settings, *, max_quanta, protected_inputs=(),
                 interfaces=None, interface_requests=()):
    """Poll host input between ordinary opportunities, retaining stopped screens.

    A reset/load starts a new host work budget. Neither polling nor waiting on
    a stopped window advances guest time. Return the adopted machine so CLI
    reports and captures always describe the live replacement.
    """
    if type(max_quanta) is not int or max_quanta < 0:
        raise ValueError('OT756 window requires a nonnegative work budget; 0 is unlimited')
    states = SlotStore(machine, settings['save_state_directory'],
                       protected_inputs=protected_inputs)
    ui = OT756Window(machine, host_settings=settings)
    used = total = resets = loads = 0
    paused = None
    result, status = 'window_closed', 0
    host = dict(interactive=True, key_bindings='tentative virtual handset labels',
                native_keypad_irq=False, open_firmware_path=None,
                work_budget_scope='per successful host reset/load; no guest time while stopped')
    try:
        ui.set_savestates(states)
        if interfaces is not None:
            ui.set_at_interfaces(interfaces)
            interfaces.start_requests(interface_requests)
        ui.set_status('Starting original firmware')
        while ui.pump():
            action = ui.take_action()
            if action is not None:
                adopted = False
                try:
                    if action == 'export_nvram_requested':
                        from phoneemu.nvram import export_nvram
                        path = export_nvram(machine, ui.take_nvram_path(),
                                            protected_inputs=protected_inputs)
                        ui.set_notice(f'Exported NVRAM to {path}')
                    elif action in ('reset_requested', 'insert_sim_requested', 'eject_sim_requested',
                                    'import_nvram_requested', 'delete_nvram_requested'):
                        reset_options = ({} if action == 'reset_requested' else
                                         {'sim_inserted': action == 'insert_sim_requested'})
                        if action in ('import_nvram_requested', 'delete_nvram_requested'):
                            from phoneemu.nvram import read_nvram
                            path = ui.take_nvram_path() if action == 'import_nvram_requested' else None
                            if action == 'import_nvram_requested' and path is None:
                                raise ValueError('Choose an NVRAM file to import')
                            bundle = read_nvram(machine, path) if path is not None else None
                            replacement = restart_with_nvram(machine, bundle,
                                                            protected_inputs=(*protected_inputs, path))
                        else:
                            replacement = machine.reset(**reset_options)
                        machine = replacement
                        adopted = True
                        states.machine = machine
                        paused = None
                        used = 0
                        resets += 1
                        if interfaces is not None: interfaces.rebind(machine)
                        ui.rebind(machine)
                        ui.set_status('Restarting original firmware')
                        if action in ('import_nvram_requested', 'delete_nvram_requested'):
                            ui.set_notice('Imported NVRAM. Restarting phone.'
                                          if action == 'import_nvram_requested' else
                                          'Local NVRAM reset. Restarting phone.')
                    elif action == 'load_state_requested':
                        # SlotStore validates before adopting a replacement.
                        # A failed load leaves the old machine and keys intact.
                        machine = states.load()
                        adopted = True
                        paused = None
                        used = 0
                        loads += 1
                        if interfaces is not None: interfaces.rebind(machine)
                        ui.rebind(machine)
                        ui.set_status('Resuming original firmware')
                        ui.set_notice(f'Loaded state slot {states.slot}')
                    elif action == 'save_state_requested':
                        ui.release_state_inputs()
                        states.save()
                        ui.set_notice(f'Saved state slot {states.slot}')
                    elif action == 'next_state_slot_requested':
                        states.cycle_slot()
                        ui.set_notice(f'Selected state slot {states.slot}')
                    ui.set_savestates(states)
                except (Trap, ValueError, OSError) as error:
                    if adopted:
                        raise  # Report the validated replacement if host rebind failed.
                    machine.trace('host', 'window_action_failed', action=action, reason=str(error))
                    ui.set_notice(str(error), timeout=None)
            if interfaces is not None: interfaces.poll()
            if paused is not None:
                time.sleep(0.01)
                continue
            if max_quanta and used >= max_quanta:
                paused = ('budget_exhausted', 2)
                ui.release_state_inputs()
                ui.set_status('Work budget reached — Reset, load a state, or close')
                continue
            try:
                used += 1
                total += 1
                result = ui.after_run(machine.run(1))
                if interfaces is not None: interfaces.poll()
                if result != 'budget_exhausted':
                    paused = (result, 0)
                    ui.release_state_inputs()
                    ui.set_status('Phone stopped — Reset, load a state, or close')
            except (Trap, ValueError, OSError) as error:
                result = str(error)
                paused = (result, 1)
                machine.trace('cpu', 'trap', reason=result)
                ui.release_state_inputs()
                ui.set_status('Emulation stopped — Reset, load a state, or close')
                ui.set_notice(result, timeout=None)
        result, status = paused if paused is not None else ('window_closed', 0)
    except KeyboardInterrupt:
        result, status = 'interrupted', 130
    except Exception as error:
        result, status = f'OT756 window stopped: {type(error).__name__}: {error}', 1
        machine.trace('host', 'window_failed', reason=result)
    finally:
        host.update(resets=resets, loads=loads, requested_opportunities=total,
                    opportunities_since_restart=used,
                    open_firmware_path=ui.open_firmware_path)
        try:
            ui.close()
        except Exception as error:
            result, status = f'{result}; window cleanup failed: {error}', 1
        host['direct_typing'] = ui.text_input.snapshot()
        if interfaces is not None: host['serial_interfaces'] = interfaces.snapshot()
    return machine, result, status, host
