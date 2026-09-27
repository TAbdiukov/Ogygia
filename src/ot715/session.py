"""OT-only host restart for an explicitly inserted or removed local SIM."""
import copy
from dataclasses import replace

from .machine import OT715Machine


def restart_with_sim(machine, inserted):
    """Reset the real firmware; no unevidenced hotplug/card-detect event.

    Keep committed NOR bytes even when its backing file is read-only. A reset
    abandons unfinished device transactions; it never completes them early.
    The configured card's durable files survive this phone restart, while its
    ATR/APDU and PIN-verification session starts again.
    """
    if type(inserted) is not bool or machine.sim_card is None:
        raise ValueError('OT715 SIM restart requires a local card and boolean insertion state')
    machine.flash_bus.restore()
    machine.flash.save()
    machine.display.capture_if_dirty(machine.read)
    replacement = OT715Machine(machine.firmware.path, trace=machine.trace,
        stop_at=machine.stop_at, native_hooks=machine.cpu.native_hooks.mode,
        output_dir=machine.display.output_dir,
        profile=replace(machine.profile, sim_inserted=inserted),
        nvram=machine.flash.path, fresh_nvram=False, read_only_nvram=machine.flash.read_only)
    replacement.flash.data[:] = machine.flash.data
    replacement.flash.dirty = machine.flash.dirty
    replacement.flash_bus._sync(replacement.flash.base, bytes(replacement.flash.data))
    replacement.display.counts.update(machine.display.counts)
    for field in ('files', 'records', 'invalidated', 'pin', 'pin_required', 'retries'):
        setattr(replacement.sim_card, field, copy.deepcopy(getattr(machine.sim_card, field)))
    replacement.sim_card.pin_verified = not replacement.sim_card.pin_required
    machine.trace('sim', 'phone_restarted', inserted=inserted,
                  operator_name=replacement.sim_card.operator_name,
                  policy='original reset; hotplug detection is not established')
    machine.flash_bus.close()
    if machine.factory_fallback is not None:
        machine.factory_fallback.close()
    if machine.power_idle is not None:
        machine.power_idle.close()
    return replacement
