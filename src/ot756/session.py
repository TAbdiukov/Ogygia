"""OT756 graphical diagnostic session; guest work and clocks stay model-owned."""
import time

from phoneemu.errors import Trap
from phoneemu.savestates import SlotStore

from .window import OT756Window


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
                    if action in ('reset_requested', 'insert_sim_requested', 'eject_sim_requested'):
                        reset_options = ({} if action == 'reset_requested' else
                                         {'sim_inserted': action == 'insert_sim_requested'})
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
