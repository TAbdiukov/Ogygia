"""Host runtime lifetime: original firmware reset and explicit local NVRAM erase."""
import copy
import gc
import json
from pathlib import Path
import weakref
from phoneemu import APP_NAME
from phoneemu.host_actions import show_action_error
from phoneemu.startup_settings import save_preferences
from .models.lg_w5200.machine import LGW5200Machine as Machine
from .startup_settings import arm as arm_startup_settings
from .trace import Trace, Trap


def nvram_target(machine, *, delete=False):
    """Validate the one configured data file before any reset-time mutation."""
    flash = machine.flash
    if delete and flash.read_only:
        raise ValueError('NVRAM is read-only; Delete NVRAM is unavailable')
    if flash.path is None:
        return None
    path = Path(flash.path).absolute()
    if path.is_symlink():
        raise ValueError('NVRAM must be a regular file, not a symbolic link')
    target = path.resolve()
    firmware = Path(machine.firmware.path).resolve()
    if target == firmware or (target.exists() and firmware.exists() and target.samefile(firmware)):
        raise ValueError('NVRAM path aliases the firmware image; refusing to modify it')
    if target.exists():
        if not target.is_file():
            raise ValueError('NVRAM path is not a regular file')
        if target.stat().st_size != flash.size:
            raise ValueError('NVRAM file size does not match the configured NOR device')
    return target


def save_nvram(machine):
    if not machine.flash.read_only:
        nvram_target(machine)
    return machine.flash.save()


def summary(machine, result):
    expected = ('scatterload','vectors','reset_vector','stateful_rtos','task64_created',
        'task_count','gui_entry','gui_loop','first_frame','nonblank_frame',
        'native_audio_worker','timer_callback','key_event','key_received','frame_after_key')
    return {
        'milestone_status': {name: 'PASS' if machine.milestones.get(name) else 'NOT_REACHED' for name in expected},
        'result': result, 'milestones': machine.milestones, 'quanta': machine.quanta,
        'model': {'id': machine.model_id, 'hardware': machine.hardware_snapshot()},
        'timing': {'mode': machine.timing_mode, 'host_clock': machine.host_clock.snapshot() if machine.host_clock else None},
        'native_hooks': machine.cpu.native_hooks.snapshot(), 'virtual_ticks': machine.virtual_ticks,
        'cpu_compatibility': machine.cpu.compatibility_snapshot(),
        'callbacks': machine.callbacks.snapshot(), 'audio_worker': machine.audio_worker.snapshot(),
        'sim': machine.sim.snapshot(), 'network': machine.network.snapshot(),
        **({'wap_udp': machine._wap_udp.snapshot()} if machine._wap_udp is not None else {}),
        'battery': machine.battery.snapshot(), 'audio': machine.audio.snapshot(),
        'at': machine.at.snapshot(), 'text_input': machine.text_input.snapshot(),
        'display': {'counts': machine.display.counts, 'changed': machine.display.changed},
        'output_directory': str(machine.trace.directory.resolve()),
    }


class RuntimeSession:
    """One host window can own successive, independent guest machines."""
    def __init__(self, firmware, config, output, categories=None, stop_at=None, *, startup_mode='no-action'):
        self.firmware, self.output = firmware, Path(output)
        self.categories, self.stop_at = categories, stop_at
        self.boot = 1
        self.history = []
        self.retired = []
        self.closed = False
        self.startup_mode = startup_mode
        self._stopped_summary = None
        self.trace = Trace(self.output, categories)
        self.machine = None
        try:
            self.machine = Machine(firmware, config, self.trace, stop_at)
            arm_startup_settings(self.machine, startup_mode)
        except BaseException:
            self.trace.close()
            raise
        self._manifest()

    def _manifest(self):
        value = dict(current_boot=self.boot, current_output=str(self.trace.directory.resolve()),
                     boots=self.history)
        (self.output/'session.json').write_text(json.dumps(value, indent=2), encoding='utf8')

    def _capture(self, machine, trace, result, boot):
        machine.audio.close()
        machine.snapshot(result)
        result_summary = summary(machine, result)
        text = json.dumps(result_summary, indent=2)
        (trace.directory/'summary.json').write_text(text, encoding='utf8')
        # The root summary remains the latest boot, while this separate copy
        # preserves the first boot whose captures use the historical root path.
        if boot == 1:
            (self.output/'summary-boot-0001.json').write_text(text, encoding='utf8')
        (self.output/'summary.json').write_text(text, encoding='utf8')
        self.history.append(dict(boot=boot, result=result, output=str(trace.directory.resolve())))
        return result_summary

    def capture_trap(self, reason):
        self._stopped_summary = self._capture(self.machine, self.trace, reason, self.boot)
        self._manifest()

    def restart(self, action, ui=None, *, nvram_bundle=None, protected_inputs=(),
                startup_mode=None, startup_preferences=None):
        """Return false with a UI notice when a reset cannot safely be performed."""
        if action not in ('reset_requested', 'delete_nvram_requested', 'import_nvram_requested'):
            raise ValueError('Unknown runtime restart action')
        old, old_trace = self.machine, self.trace
        deleting = action == 'delete_nvram_requested'
        importing = action == 'import_nvram_requested'
        replacement = replacement_trace = None
        try:
            if importing and nvram_bundle is None:
                raise ValueError('Import NVRAM requires a validated NVRAM bundle')
            if importing or deleting:
                from phoneemu.nvram import local_nvram_target
                target = local_nvram_target(old, protected_inputs=protected_inputs)
            else:
                target = nvram_target(old)
            config = copy.deepcopy(nvram_bundle.config if importing else old.config)
            config['sim']['inserted'] = old.sim.card.inserted
            config['nvram']['fresh'] = deleting or importing
            seed = nvram_bundle.data if importing else None
            if not deleting and not importing:
                save_nvram(old)
                if old.flash.path is None or old.flash.read_only:
                    seed = bytes(old.flash.data)
            next_boot = self.boot + 1
            directory = self.output/f'boot-{next_boot:04d}'
            # Avoid replacing captures from a previous invocation in this folder.
            while directory.exists():
                next_boot += 1
                directory = self.output/f'boot-{next_boot:04d}'
            replacement_trace = Trace(directory, self.categories)
            replacement = Machine(self.firmware, config, replacement_trace, self.stop_at)
            # The card is separate from phone NOR. Preserve its durable data,
            # but start a new T=0 transaction/PIN-verification session.
            card, prior_card = replacement.sim.card, old.sim.card
            for field in ('files', 'records', 'invalidated', 'pin', 'pin_required', 'retries'):
                setattr(card, field, copy.deepcopy(getattr(prior_card, field)))
            card.pin_verified = not card.pin_required
            if seed is not None:
                if len(seed) != replacement.flash.size:
                    raise ValueError('Imported NVRAM does not match the configured NOR size')
                replacement.flash.data[:] = seed
            mode = self.startup_mode if startup_mode is None else startup_mode
            arm_startup_settings(replacement, mode)
            if importing:
                replacement.flash.dirty = True
                # Imported geometry can change the file length. Validate
                # its destination without applying the old file's size to
                # the new NOR, then atomically replace that file.
                local_nvram_target(replacement, protected_inputs=protected_inputs)
                replacement.flash.save()
            # Construction is complete before erasing the only configured file.
            # An unsuccessful constructor never erases saved data.
            if deleting and target is not None:
                target = local_nvram_target(old, protected_inputs=protected_inputs)
                if target.exists():
                    target.unlink()
            if startup_preferences is not None:
                save_preferences(startup_preferences, mode)
        except (Trap, ValueError, OSError) as error:
            if replacement is not None:
                replacement.audio.close()
            if replacement_trace is not None:
                replacement_trace.close()
            message = f'Reboot refused: {error}'
            old_trace('host', 'restart_refused', action=action, reason=str(error))
            if ui is not None:
                ui.restart_requested = None
                ui.set_notice(message, timeout=None)
            print(f'[{APP_NAME}] '+message, flush=True)
            return False
        # No later cleanup path may write the retired, pre-erasure NOR contents.
        if deleting or importing:
            old.flash.dirty = False
        try:
            if self._stopped_summary is None:
                self._capture(old, old_trace, action, self.boot)
        except (OSError, ValueError) as error:
            # Replacement construction and the explicit erase have committed.
            # Losing an old diagnostic file must not resurrect or keep running
            # retired NOR state; finish attaching the new firmware runtime.
            self.history.append(dict(boot=self.boot, result=action,
                output=str(old_trace.directory.resolve()), capture_error=str(error)))
            print(f'[{APP_NAME}] Previous boot diagnostics could not be saved: '+str(error), flush=True)
        finally:
            old.audio.close()
        interfaces = getattr(self, 'at_interfaces', None)
        if interfaces is not None:
            interfaces.rebind(replacement)
        try:
            old_trace.close()
        except OSError as error:
            print(f'[{APP_NAME}] Previous trace could not be closed cleanly: '+str(error), flush=True)
        self.retired.append((weakref.ref(old), weakref.ref(old.uc)))
        self.machine, self.trace, self.boot = replacement, replacement_trace, next_boot
        self.startup_mode = mode
        self._stopped_summary = None
        if hasattr(self, 'savestates'):
            self.savestates.machine = replacement
            if ui is not None: ui.set_savestates(self.savestates)
        if ui is not None:
            ui.rebind_display(replacement.display, replacement.config)
        try:
            self._manifest()
        except OSError as error:
            print(f'[{APP_NAME}] Session manifest could not be saved: '+str(error), flush=True)
        print(f'[{APP_NAME}] Firmware rebooted. Boot {self.boot} captures are in {self.trace.directory}', flush=True)
        del old, old_trace, replacement, card, prior_card
        gc.collect()
        return True

    def nvram_action(self, action, ui, *, protected_inputs=()):
        """Apply portable phone storage only between guest instruction quanta."""
        from phoneemu.nvram import export_nvram, read_nvram
        try:
            if action == 'export_nvram_requested':
                path = export_nvram(self.machine, ui.take_nvram_path(),
                                    protected_inputs=protected_inputs)
                ui.set_notice(f'Exported NVRAM to {path}')
                return True
            if action == 'import_nvram_requested':
                path = ui.take_nvram_path()
                if path is None:
                    raise ValueError('Choose an NVRAM file to import')
                bundle = read_nvram(self.machine, path)
                if self.restart(action, ui, nvram_bundle=bundle,
                                protected_inputs=(*protected_inputs, path)):
                    ui.set_notice('Imported NVRAM. Rebooting phone.')
                    return True
                return False
            raise ValueError('Unknown NVRAM action')
        except (Trap, ValueError, OSError) as error:
            ui.set_notice(f'NVRAM action failed: {error}', timeout=None)
            return False
        finally:
            ui.restart_requested = None

    def close(self, result):
        if self.closed:
            return None
        self.closed = True
        try:
            save_nvram(self.machine)
            result_summary = self._stopped_summary
            if result_summary is None:
                result_summary = self._capture(self.machine, self.trace, result, self.boot)
            self._manifest()
            return result_summary
        finally:
            interfaces = getattr(self, 'at_interfaces', None)
            try:
                if interfaces is not None:
                    interfaces.close()
            finally:
                try:
                    self.machine.audio.close()
                finally:
                    self.trace.close()

    def state_action(self, action, ui=None):
        """Handle host slots between guest instruction quanta."""
        store = self.savestates
        old = self.machine
        try:
            if action == 'next_state_slot_requested':
                store.cycle_slot()
            elif action == 'save_state_requested':
                if ui is not None:
                    for event in ui.release_state_inputs(): old.queue_key(*event)
                store.save()
            elif action == 'load_state_requested':
                replacement = store.load()
                interfaces = getattr(self, 'at_interfaces', None)
                if interfaces is not None:
                    interfaces.rebind(replacement)
                old.audio.close()
                # Loading rewinds memory; it never flushes the retired future
                # state into the separately configured NVRAM backing file.
                self.retired.append((weakref.ref(old), weakref.ref(old.uc)))
                self.machine, self.trace = replacement, replacement.trace
                if ui is not None:
                    ui.rebind_display(replacement.display, replacement.config)
                if self._stopped_summary is not None:
                    self.boot += 1
                    self._stopped_summary = None
                    try:
                        self._manifest()
                    except OSError as error:
                        print(f'[{APP_NAME}] Session manifest could not be saved: {error}', flush=True)
                gc.collect()
            else:
                raise ValueError('Unknown save-state action')
        except (ValueError, OSError) as error:
            message = f'Save state failed: {error}'
            if ui is not None:
                show_action_error(ui, message, error)
            print(f'[{APP_NAME}] '+message, flush=True)
            return False
        if ui is not None:
            ui.set_savestates(store)
            operation = {'save_state_requested':'Saved', 'load_state_requested':'Loaded',
                         'next_state_slot_requested':'Selected'}[action]
            ui.set_notice(f'{operation} state slot {store.slot}')
        return True
