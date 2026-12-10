"""OT-only phone reset and local SIM insertion, preserving committed storage."""
import copy
from dataclasses import replace

from phoneemu import APP_NAME
from phoneemu.startup_settings import save_preferences

from .machine import OT715Machine
from . import startup_settings


def restart_with_sim(machine, inserted):
    """Reset the real firmware; no unevidenced hotplug/card-detect event.

    Keep committed NOR bytes even when its backing file is read-only. A reset
    abandons unfinished device transactions; it never completes them early.
    The configured card's durable files survive this phone restart, while its
    ATR/APDU and PIN-verification session starts again.
    """
    if type(inserted) is not bool or machine.sim_card is None:
        raise ValueError('OT715 SIM restart requires a local card and boolean insertion state')
    return _restart(machine, inserted, sim_action=True)


def restart_phone(machine, *, startup_mode=None, startup_preferences=None):
    """Restart through the original vector with the current card and NOR state."""
    inserted = machine.sim_card.inserted if machine.sim_card is not None else False
    return _restart(machine, inserted, sim_action=False, startup_mode=startup_mode,
                    startup_preferences=startup_preferences)


def restart_with_nvram(machine, bundle=None, *, protected_inputs=()):
    """Import portable committed storage, or discard local data on a fresh reset.

    Construct and validate the replacement before replacing its one local
    backing file. An unsuccessful import leaves the running phone untouched.
    """
    from phoneemu.nvram import local_nvram_target
    from .profile import OT715Profile
    from .state import dispose
    target = local_nvram_target(machine, protected_inputs=protected_inputs)
    profile = machine.profile if bundle is None else OT715Profile(**bundle.config)
    replacement = None
    try:
        replacement = OT715Machine(machine.firmware.path, trace=machine.trace,
            stop_at=machine.stop_at, native_hooks=machine.cpu.native_hooks.mode,
            output_dir=machine.display.output_dir, profile=profile,
            nvram=machine.flash.path, fresh_nvram=True, read_only_nvram=False,
            audio_config=dict(machine.host_audio.config),
            elapsed_work_pacing=machine.elapsed_work_pacing,
            native_irq_gate=machine.native_irq_gate,
            native_poll_cache_enabled=machine.native_poll_cache_enabled,
            native_repeat_writes=machine.native_repeat_writes)
        if bundle is not None:
            flash, data = replacement.flash, bundle.data
            if type(data) is not bytes or len(data) != flash.size:
                raise ValueError('Imported NVRAM does not match the OT715 NOR size')
            # A custom profile may authorize a different data partition, but
            # never overwrite bytes its own NOR policy keeps protected.
            cursor = 0
            for start, end in (*flash.writable_ranges, (flash.base + flash.size,) * 2):
                offset = start - flash.base
                if data[cursor:offset] != flash._baseline[cursor:offset]:
                    raise ValueError('Imported NVRAM changes protected OT715 firmware bytes')
                cursor = end - flash.base
            flash.data[:] = data
            flash.dirty = True
            replacement.flash_bus._sync(flash.base, bytes(flash.data))
        replacement.display.counts.update(machine.display.counts)
        if machine.sim_card is not None and replacement.sim_card is not None:
            for field in ('files', 'records', 'invalidated', 'pin', 'pin_required', 'retries'):
                setattr(replacement.sim_card, field, copy.deepcopy(getattr(machine.sim_card, field)))
            replacement.sim_card.pin_verified = not replacement.sim_card.pin_required
        startup_settings.arm(replacement, machine.startup_optimization_mode)
        # Recheck aliases after construction and immediately before mutation.
        target = local_nvram_target(machine, protected_inputs=protected_inputs)
        if bundle is None:
            if target is not None:
                target.unlink(missing_ok=True)
        else:
            replacement.flash.save()
    except BaseException:
        if replacement is not None:
            dispose(replacement)
        raise
    machine.flash.dirty = False
    interfaces = getattr(machine, 'at_interfaces', None)
    if interfaces is not None:
        try:
            interfaces.rebind(replacement)
        except Exception as error:
            # Storage has committed; the caller must adopt the new machine
            # even if retiring an old host endpoint encounters an error.
            print(f'[{APP_NAME}] Previous interfaces could not close cleanly: ' + str(error), flush=True)
    try:
        dispose(machine)
    except Exception as error:
        print(f'[{APP_NAME}] Previous phone cleanup failed: ' + str(error), flush=True)
    try:
        machine.trace('host', 'nvram_imported' if bundle is not None else 'nvram_reset',
                      policy='native firmware reset; local backing path retained')
    except (OSError, ValueError) as error:
        print(f'[{APP_NAME}] NVRAM reset diagnostics failed: ' + str(error), flush=True)
    return replacement


def restart_with_serial_cable(machine):
    """Attach the proved wired accessory through a full native firmware reset."""
    if not machine.profile.factory_resource_fallback:
        raise ValueError('OT715 virtual serial cable requires factory-resource HLE')
    inserted = machine.sim_card.inserted if machine.sim_card is not None else False
    return _restart(machine, inserted, sim_action=False, serial_cable=True)


def restart_without_serial_cable(machine):
    """Remove the virtual accessory through reset, including strict profiles.

    Detaching does not request compatibility hardware or change UART registers
    in the running guest. The normal reset retains committed phone/card data
    and closes host endpoints after the replacement machine is valid.
    """
    inserted = machine.sim_card.inserted if machine.sim_card is not None else False
    return _restart(machine, inserted, sim_action=False, serial_cable=False)


def restart_with_cyberpoint(machine, enabled):
    """Refresh the native Games menu with an explicit, reversible route override."""
    if type(enabled) is not bool:
        raise ValueError('OT715 Cyberpoint selection must be boolean')
    inserted = machine.sim_card.inserted if machine.sim_card is not None else False
    return _restart(machine, inserted, sim_action=False, enable_cyberpoint=enabled)


def _restart(machine, inserted, *, sim_action, serial_cable=None, enable_cyberpoint=None,
             startup_mode=None, startup_preferences=None):
    machine.flash_bus.restore()
    machine.flash.save()
    machine.display.capture_if_dirty(machine.read)
    profile = replace(machine.profile, sim_inserted=inserted,
                      **({'serial_cable': serial_cable} if serial_cable is not None else {}),
                      **({'enable_cyberpoint': enable_cyberpoint} if enable_cyberpoint is not None else {}))
    replacement = OT715Machine(machine.firmware.path, trace=machine.trace,
        stop_at=machine.stop_at, native_hooks=machine.cpu.native_hooks.mode,
        output_dir=machine.display.output_dir,
        profile=profile,
        # The committed in-memory array below is authoritative for this reset.
        # A fresh read-only session may deliberately ignore a stale state file.
        nvram=machine.flash.path, fresh_nvram=True, read_only_nvram=machine.flash.read_only,
        audio_config=dict(machine.host_audio.config))
    replacement.flash.data[:] = machine.flash.data
    replacement.flash.dirty = machine.flash.dirty
    replacement.flash_bus._sync(replacement.flash.base, bytes(replacement.flash.data))
    replacement.display.counts.update(machine.display.counts)
    if machine.sim_card is not None:
        for field in ('files', 'records', 'invalidated', 'pin', 'pin_required', 'retries'):
            setattr(replacement.sim_card, field, copy.deepcopy(getattr(machine.sim_card, field)))
        replacement.sim_card.pin_verified = not replacement.sim_card.pin_required
    try:
        startup_settings.arm(replacement, startup_mode or machine.startup_optimization_mode)
        if startup_preferences is not None:
            save_preferences(startup_preferences, startup_mode)
    except (ValueError, OSError):
        from .state import dispose
        dispose(replacement)
        raise
    machine.trace('sim' if sim_action else 'host', 'phone_restarted', inserted=inserted,
                  operator_name=(replacement.sim_card.operator_name if replacement.sim_card else None),
                  policy='original reset; committed NOR and card files retained')
    interfaces = getattr(machine, 'at_interfaces', None)
    if interfaces is not None:
        interfaces.rebind(replacement)
    guard = getattr(getattr(machine, 'dsp_mailbox', None), 'guard', None)
    for name in ('vox_stream', 'radio_transport', 'shutdown'):
        endpoint = getattr(guard, name, None)
        if endpoint is not None:
            endpoint.close()
    if hasattr(machine, 'text_input'):
        machine.text_input.close()
    if machine._startup_settings is not None:
        machine._startup_settings.close()
    machine.poll_reads.close()
    machine.flash_bus.close()
    machine._frame_return_gate.close()
    if machine.factory_fallback is not None:
        machine.factory_fallback.close()
    if machine.power_idle is not None:
        machine.power_idle.close()
    machine.host_audio.close()
    return replacement
