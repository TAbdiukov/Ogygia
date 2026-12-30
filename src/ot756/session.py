"""OT756 graphical session; guest work and clocks stay model-owned."""
from dataclasses import replace
from functools import partial
import time

from phoneemu import APP_NAME, wap_gateway as gateway_settings
from phoneemu.crash_report import save_crash_report
from phoneemu.errors import Trap
from phoneemu.file_transfer import FileTransferSession
from phoneemu.host_actions import PHONE_OFF_REBOOT_STATUS, show_action_error
from phoneemu.savestates import SlotStore

from . import boot_progress, java_exceptions, startup_settings
from .file_transfer import DOCUMENT_IMPORT_DEFAULT, NativeFileTransfer
from .window import FAST_NOR_ACTIONS, HEAP_ACTIONS, OT756Window, report_error
from .wap_udp import (LOOPBACK_RECEIVER, GatewayProbe, WapUdp, endpoint,
                      load_gateway_preferences, save_gateway_preferences)


def restart_with_nvram(machine, bundle=None, *, protected_inputs=()):
    """Create a native reset using imported data or the original NOR baseline."""
    from phoneemu.nvram import local_nvram_target
    from .flash import BANK_SIZE, SECTOR_SIZE, WRITABLE_SECTORS
    from .profile import OT756Profile
    from .state import dispose
    local_nvram_target(machine, protected_inputs=protected_inputs)
    profile = machine.profile if bundle is None else OT756Profile(**bundle.config)
    audio_settings = None
    if getattr(getattr(machine, 'board', None), 'sound', None) is not None:
        from .sound import host_settings
        audio_settings = host_settings(machine)
    replacement = machine.reset(profile=profile)
    try:
        sectors = {}
        if bundle is not None:
            data, baseline = bundle.data, replacement.flash._baseline
            if type(data) is not bytes or len(data) != BANK_SIZE:
                raise ValueError('Imported NVRAM does not match the OT756 NOR size')
            replacement.flash.validate_array_bytes(data)
            for index in sorted(WRITABLE_SECTORS):
                start = index * SECTOR_SIZE
                sector = data[start:start + SECTOR_SIZE]
                if not replacement.flash.valid_sector(index,sector):
                    raise ValueError('Invalid imported OT756 NOR sector')
                if sector != baseline[start:start + SECTOR_SIZE]:
                    sectors[index] = sector
        state = replacement.flash.snapshot()
        state['sectors'] = sectors
        replacement.flash.restore(state)
        replacement.flash_execute.refresh_committed()
        target = local_nvram_target(machine, protected_inputs=protected_inputs)
        if bundle is None:
            if target is not None:
                target.unlink(missing_ok=True)
        else:
            replacement.flash._persist(sectors)
    except BaseException:
        try:
            dispose(replacement)
        finally:
            if audio_settings is not None:
                from .sound import configure_host
                configure_host(machine, audio_settings)  # Lazy; the old guest resumes its own stream.
        raise
    try:
        machine.trace('host', 'nvram_imported' if bundle is not None else 'nvram_reset',
                      policy='native firmware reset; local backing path retained')
    except (OSError, ValueError) as error:
        print(f'[{APP_NAME}] NVRAM reset diagnostics failed: ' + str(error), flush=True)
    return replacement


def _transfer_notice(receipt):
    name = receipt['path'].rsplit('/', 1)[-1]
    if receipt.get('installed') is True and receipt.get('persistence_confirmed') is True:
        return f"Installed {name}. Open JBlend's All view to play."
    if receipt.get('java_install_requested') is True:
        return f'Sent {name}. Finish installation on the phone, then open JBlend.'
    if receipt['path'].startswith('/UD/HTML/'):
        return f'Saved {name} to the phone’s HTML folder.'
    return f'Saved {name} to the phone. Open Album to find it.'


def run_windowed(machine, settings, *, max_quanta, protected_inputs=(),
                 interfaces=None, interface_requests=(), startup_preferences=None,
                 startup_mode=startup_settings.DEFAULT_MODE, document_import=DOCUMENT_IMPORT_DEFAULT,
                 wap_gateway=None, allow_nonloopback_wap=False, wap_gateway_preferences=None,
                 enable_internet=False, report_boot_progress=True, report_crash=None):
    """Poll host input between ordinary opportunities, retaining stopped screens.

    A reset/load starts a new host work budget. Neither polling nor waiting on
    a stopped window advances guest time. Return the adopted machine so CLI
    reports and captures always describe the live replacement.
    """
    if type(max_quanta) is not int or max_quanta < 0:
        raise ValueError('OT756 window requires a nonnegative work budget; 0 is unlimited')
    report_crash = report_crash or partial(save_crash_report, 'alcatel-ot756')
    states = SlotStore(machine, settings['save_state_directory'],
                       protected_inputs=protected_inputs)
    ui = OT756Window(machine, host_settings=settings, document_import=document_import)
    if startup_preferences is not None:
        ui.set_optimization_mode(startup_mode)
    used = total = resets = loads = 0
    paused = None
    last_error = None
    internet = None
    transfer = FileTransferSession(
        ui, lambda phone: NativeFileTransfer(phone, document_import=document_import), _transfer_notice)
    result, status = 'window_closed', 0
    host = dict(interactive=True, key_bindings='tentative virtual handset labels',
                native_keypad_irq=False, open_firmware_path=None,
                errors=[],
                file_transfers=transfer.receipts,
                work_budget_scope='per successful host reset/load; no guest time while stopped')

    def pause_audio():
        if getattr(getattr(machine, 'board', None), 'sound', None) is not None:
            try:
                from .sound import stop_host
                stop_host(machine)
            except Exception as error:
                ui.set_notice('Audio: ' + str(error), timeout=None)

    def retire_audio(previous):
        if getattr(getattr(previous, 'board', None), 'sound', None) is not None:
            from .sound import close_host, take_host_error
            reason = None
            try:
                close_host(previous)
                reason = take_host_error(previous)
            except Exception as error:
                reason = str(error)
            if reason is not None:
                ui.set_notice('Audio: ' + reason, timeout=None)

    def apply_gateway(host, port, allow_nonloopback):
        nonlocal wap_gateway, allow_nonloopback_wap
        address = gateway_settings.window_gateway_address(host, port, allow_nonloopback)
        host, port = address[1]
        gateway = gateway_settings.format_gateway(host, port)

        def persist():
            if wap_gateway_preferences is not None:
                save_gateway_preferences(wap_gateway_preferences, gateway, allow_nonloopback)

        switched = internet is not None and internet.socket is not None and address != internet.address
        if internet is None:
            persist()
        else:
            internet.set_gateway(address, persist=persist)
        wap_gateway = gateway
        allow_nonloopback_wap = allow_nonloopback
        if switched:
            ui.set_notice(f'WAP gateway switched to {wap_gateway}. Reopen the page to connect.')
        else:
            ui.set_notice(f'WAP gateway saved as {wap_gateway}.')
        return host, port, allow_nonloopback

    def probe_gateway(host, port, allow_nonloopback):
        return gateway_settings.probe_window_gateway(host, port, allow_nonloopback, GatewayProbe)

    def toggle_internet():
        nonlocal internet
        enabled = internet is None or internet.socket is None
        try:
            if internet is None:
                internet = WapUdp.open_window_transport(machine, wap_gateway, allow_nonloopback_wap)
            else:
                internet.set_live_enabled(enabled)
        except (OSError, ValueError) as error:
            ui.set_notice(f'Could not change Internet setting: {error}')
            return
        ui.set_internet_enabled(enabled)
        ui.set_notice(f'Internet enabled through the WAP gateway at {wap_gateway}.'
                      if enabled else 'Internet disabled.')

    def rebind_internet():
        nonlocal internet
        if internet is not None:
            enabled = internet.socket is not None
            internet.close()
            internet = None
            ui.set_internet_enabled(False)
            if enabled:
                try:
                    internet = WapUdp.open_window_transport(machine, wap_gateway, allow_nonloopback_wap)
                except (OSError, ValueError) as error:
                    ui.set_notice(f'Could not reconnect Internet: {error}')
                else:
                    ui.set_internet_enabled(True)

    def retain_error(error, origin):
        nonlocal result, paused, last_error
        reason = (str(error) if isinstance(error, (Trap, ValueError, OSError))
                  else f'{type(error).__name__}: {error}')
        recovering = paused is None or paused[1] != 1
        if recovering:
            report_crash(error, machine=machine, phase=origin)
            result, paused = reason, (reason, 1)
        row = dict(origin=origin, reason=reason)
        if recovering or row != last_error:
            report_error(reason)
        last_error = row
        if row not in host['errors']:
            if len(host['errors']) < 16:
                host['errors'].append(row)
        # An unavailable trace or input cleanup must not hide the first error
        # or close an otherwise usable host window.
        try:
            machine.trace('cpu' if origin == 'execution' else 'host', 'window_error', **row)
        except Exception:
            pass
        try:
            ui.release_state_inputs()
        except Exception:
            pass
        try:
            if getattr(getattr(machine, 'board', None), 'sound', None) is not None:
                from .sound import stop_host
                stop_host(machine)
        except Exception:
            pass  # Presentation cleanup must preserve the original emulation error.
        ui.set_status('Emulation stopped — reboot, load a state, or close')
        ui.set_notice(reason, timeout=None)
        try:
            transfer.stop(reason)
        except Exception:
            pass  # A presentation error must preserve the original stop reason.

    try:
        if wap_gateway is None:
            wap_gateway = LOOPBACK_RECEIVER
            if wap_gateway_preferences is not None:
                try:
                    wap_gateway, allow_nonloopback_wap = load_gateway_preferences(wap_gateway_preferences)
                except (OSError, ValueError) as error:
                    ui.set_notice(f'Could not load saved WAP gateway. Using {wap_gateway}. {error}')
        _, (gateway_host, gateway_port) = endpoint(wap_gateway, allow_nonloopback_wap)
        ui.configure_internet_gateway(gateway_host, gateway_port, allow_nonloopback_wap,
                                      apply=apply_gateway, probe=probe_gateway)
        if enable_internet:
            toggle_internet()
        ui.set_savestates(states)
        if hasattr(ui, 'set_keypad_clock'):
            from .time_grid import corrected
            ui.set_keypad_clock(lambda: machine.board.timers.elapsed_ticks /
                (32768 if corrected(machine.profile) else 1024 * 650 / 3), owner=ui)
        ui.set_status('Starting original firmware')
        if report_boot_progress:
            boot_progress.attach(machine, set_status=ui.set_status)
        if interfaces is not None:
            try:
                ui.set_at_interfaces(interfaces)
                interfaces.start_requests(interface_requests)
            except Exception as error:
                retain_error(error, 'interfaces')
        while True:
            try:
                if not ui.pump():
                    break
                action = ui.take_action()
            except Exception as error:
                retain_error(error, 'window')
                # poll() may already have collected Reset/load before the
                # presentation failed. Keep those host controls usable even
                # when the old LCD cannot be presented on a later iteration.
                try:
                    action = ui.take_action()
                except Exception:
                    action = None
                if action is None:
                    time.sleep(0.01)
                    continue
            if action is not None:
                adopted = False
                try:
                    selection = (startup_settings.validate_mode(ui.take_optimization_request())
                                 if action == 'optimization_apply_requested' else None)
                    optimization_restart = startup_settings.restarts_now(selection)
                    heap_change = HEAP_ACTIONS.get(action)
                    if heap_change is not None and transfer.busy:
                        raise ValueError('Wait for the file transfer to finish before changing a heap setting')
                    if action == 'export_nvram_requested':
                        from phoneemu.nvram import export_nvram
                        path = export_nvram(machine, ui.take_nvram_path(),
                                            protected_inputs=protected_inputs)
                        ui.set_notice(f'Exported NVRAM to {path}')
                    elif action == 'send_file_requested':
                        reason = transfer.request(
                            machine, stopped=paused is not None or bool(max_quanta and used >= max_quanta))
                        if reason is not None:
                            report_error(reason)
                            try:
                                machine.trace('host', 'window_action_failed', action=action, reason=reason)
                            except Exception:
                                pass
                    elif action == 'cancel_file_transfer_requested':
                        transfer.cancel()
                    elif action == 'internet_toggle_requested':
                        toggle_internet()
                    elif action in FAST_NOR_ACTIONS:
                        enabled = FAST_NOR_ACTIONS[action]
                        machine.set_fast_nor(enabled)
                        ui.set_hack_enabled('fast_nor', enabled)
                        ui.set_notice('Fast NOR enabled. Flash completes at the first eligible poll.'
                                      if enabled else 'Stock NOR timing restored.')
                    elif heap_change is not None and not machine.heap_requires_restart(heap_change[0]):
                        name, enabled = heap_change
                        change_heap = (machine.set_large_java_heap if name == 'large_java_heap'
                                       else machine.set_large_openwave_heap)
                        change_heap(enabled)
                        ui.set_hack_enabled(name, enabled)
                        label = 'Larger Java heap' if name == 'large_java_heap' else 'Extra Openwave heap'
                        ui.set_notice(f'{label} {"enabled" if enabled else "disabled"}.')
                    elif selection is not None and not optimization_restart:
                        if startup_preferences is not None:
                            startup_settings.save_preferences(startup_preferences, selection)
                        startup_mode = selection
                        ui.set_optimization_mode(selection)
                        ui.set_notice('Saved optimization mode for future startups.')
                    elif (action in ('reset_requested', 'insert_sim_requested', 'eject_sim_requested',
                                     'import_nvram_requested', 'delete_nvram_requested')
                          or optimization_restart or heap_change is not None):
                        audio_settings = None
                        if optimization_restart and transfer.busy:
                            raise ValueError('Wait for the file transfer to finish before rebooting')
                        if optimization_restart:
                            if machine.flash.read_only:
                                raise ValueError('Startup settings require writable NVRAM')
                            if getattr(getattr(machine, 'board', None), 'sound', None) is not None:
                                from .sound import host_settings
                                audio_settings = host_settings(machine)
                        if action in ('import_nvram_requested', 'delete_nvram_requested'):
                            from phoneemu.nvram import read_nvram
                            path = ui.take_nvram_path() if action == 'import_nvram_requested' else None
                            if action == 'import_nvram_requested' and path is None:
                                raise ValueError('Choose an NVRAM file to import')
                            bundle = read_nvram(machine, path) if path is not None else None
                            replacement = restart_with_nvram(machine, bundle,
                                                            protected_inputs=(*protected_inputs, path))
                        elif heap_change is not None:
                            name, enabled = heap_change
                            replacement = machine.reset(profile=replace(machine.profile, **{name: enabled}))
                        elif optimization_restart or action == 'reset_requested':
                            replacement = machine.reset()
                        else:
                            replacement = machine.reset(sim_inserted=action == 'insert_sim_requested')
                        try:
                            if startup_preferences is not None or optimization_restart:
                                startup_settings.arm(replacement, selection or startup_mode)
                            if optimization_restart:
                                if startup_preferences is not None:
                                    startup_settings.save_preferences(startup_preferences, selection)
                                startup_mode = selection
                        except BaseException:
                            from .state import dispose
                            try:
                                dispose(replacement)
                            finally:
                                if audio_settings is not None:
                                    from .sound import configure_host
                                    configure_host(machine, audio_settings)
                            raise
                        boot_progress.rebind(machine, replacement)
                        java_exceptions.rebind(machine, replacement)
                        previous_settings = getattr(machine, '_startup_settings', None)
                        if previous_settings is not None:
                            previous_settings.close()
                        machine = replacement
                        adopted = True
                        states.machine = machine
                        paused = None
                        used = 0
                        resets += 1
                        transfer.reset()
                        if optimization_restart:
                            ui.set_optimization_mode(startup_mode)
                        rebind_internet()
                        ui.rebind(machine)
                        if interfaces is not None: interfaces.rebind(machine)
                        ui.set_status('Rebooting phone')
                        if action in ('import_nvram_requested', 'delete_nvram_requested'):
                            ui.set_notice('Imported NVRAM. Rebooting phone.'
                                          if action == 'import_nvram_requested' else
                                          'Local NVRAM reset. Rebooting phone.')
                    elif action == 'load_state_requested':
                        # SlotStore validates before adopting a replacement.
                        # A failed load leaves the old machine and keys intact.
                        previous = machine
                        machine = states.load()
                        boot_progress.rebind(previous, machine)
                        java_exceptions.rebind(previous, machine)
                        adopted = True
                        paused = None
                        used = 0
                        loads += 1
                        try:
                            transfer.reset()
                            rebind_internet()
                            ui.rebind(machine)
                            if interfaces is not None: interfaces.rebind(machine)
                            ui.set_status('Resuming original firmware')
                            ui.set_notice(f'Loaded state slot {states.slot}')
                        finally:
                            previous_settings = getattr(previous, '_startup_settings', None)
                            if previous_settings is not None:
                                previous_settings.close()
                            retire_audio(previous)
                    elif action == 'save_state_requested':
                        ui.release_state_inputs()
                        states.save()
                        ui.set_notice(f'Saved state slot {states.slot}')
                    elif action == 'next_state_slot_requested':
                        states.cycle_slot()
                        ui.set_notice(f'Selected state slot {states.slot}')
                    ui.set_savestates(states)
                except Exception as error:
                    if adopted:
                        retain_error(error, 'replacement')
                    elif isinstance(error, (Trap, ValueError, OSError)):
                        report_error(str(error))
                        try:
                            machine.trace('host', 'window_action_failed', action=action, reason=str(error))
                        except Exception:
                            pass
                        show_action_error(ui, str(error), error)
                    else:
                        retain_error(error, 'action')
            if paused is not None:
                time.sleep(0.01)
                continue
            if max_quanta and used >= max_quanta:
                paused = ('budget_exhausted', 2)
                ui.release_state_inputs()
                ui.set_status('Work budget reached — reboot, load a state, or close')
                transfer.stop('The work budget was reached.')
                continue
            try:
                milestones = getattr(machine, 'milestones', {})
                native_off = (type(milestones) is dict and milestones.get('POWER_OFF') is True
                              and getattr(getattr(getattr(machine, 'board', None), 'power', None),
                                          'phase', None) == 'off')
                # A loaded off phone must reject endpoint polling before its
                # early POWER_OFF return, as well as during the paused wait.
                if interfaces is not None and not native_off: interfaces.poll()
                used += 1
                total += 1
                native_result = machine.run(1)
                native_result = transfer.after_run(native_result)
                if (native_result != 'POWER_OFF'
                        and (native_result != 'budget_exhausted' or max_quanta and used >= max_quanta)):
                    # Stop presentation before the existing after_run notice drain;
                    # native error notices keep priority over audio advisories.
                    pause_audio()
                result = ui.after_run(native_result)
                if interfaces is not None and result == 'budget_exhausted': interfaces.poll()
                if result != 'budget_exhausted':
                    paused = (result, 0)
                    transfer.stop('The phone is off.' if result == 'POWER_OFF' else str(result))
                    ui.release_state_inputs()
                    ui.set_status(PHONE_OFF_REBOOT_STATUS if result == 'POWER_OFF'
                                  else 'Phone stopped — reboot, load a state, or close')
            except Exception as error:
                retain_error(error, 'execution')
        result, status = paused if paused is not None else ('window_closed', 0)
    except KeyboardInterrupt:
        result, status = 'interrupted', 130
    except Exception as error:
        report_crash(error, machine=machine, phase='window')
        result, status = f'OT756 window stopped: {type(error).__name__}: {error}', 1
        machine.trace('host', 'window_failed', reason=result)
    finally:
        boot_progress.detach(machine)
        transfer.close()
        host.update(resets=resets, loads=loads, requested_opportunities=total,
                    opportunities_since_restart=used,
                    open_firmware_path=ui.open_firmware_path,
                    dashboard_requested=getattr(ui, 'dashboard_requested', False))
        try:
            ui.close()
        except Exception as error:
            report_crash(error, machine=machine, phase='cleanup')
            result, status = f'{result}; window cleanup failed: {error}', 1
        finally:
            try:
                if internet is not None:
                    internet.close()
            finally:
                if getattr(getattr(machine, 'board', None), 'sound', None) is not None:
                    from .sound import close_host
                    close_host(machine)
        host['direct_typing'] = ui.text_input.snapshot()
        errors = getattr(ui, 'native_errors', None)
        if errors is not None: host['native_errors'] = errors.snapshot()
        if interfaces is not None: host['serial_interfaces'] = interfaces.snapshot()
    return machine, result, status, host
