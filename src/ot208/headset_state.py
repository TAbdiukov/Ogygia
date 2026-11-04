"""Validate complete virtual accessory input ownership without issuing an edge."""
from .variant import UNLOCKED_VARIANT
from .virtual_headset import VirtualHeadset


def validate_headset(machine, *, pristine=False):
    owner = machine.virtual_headset
    if machine.profile.variant != UNLOCKED_VARIANT:
        if owner is not None:
            raise ValueError('OT208 original-image state cannot select a virtual headset')
        return
    if type(owner) is not VirtualHeadset:
        raise ValueError('OT208 unlocked state lost its virtual headset endpoint')
    expected = (machine.profile.mode == 'ui-first' and machine.profile.boot_inputs
                and machine.profile.interrupts)
    if owner.enabled is not expected:
        raise ValueError('OT208 virtual headset capability differs from the selected board')
    owner.validate_state()
    for callback, target, method in (
            (owner._read, machine, 'read'),
            (owner._eint, machine.external_interrupts, 'snapshot'),
            (owner._irq_line, machine, 'native_irq_line'),
            (owner._set_irq, machine, 'publish_headset_irq'),
            (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 virtual headset lost its native transport binding')
    if pristine and (owner._actions or owner._events or owner._requested_connected is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct accessory input history')
    if owner._last_device_tick is not None and owner._last_device_tick > machine.device_clock():
        raise ValueError('OT208 virtual headset history is ahead of the device clock')
    line = owner._published_line
    if line is not None:
        if (machine.native_irq_line(11) != line
                or bool(machine.interrupts.asserted & (1 << line)) is not owner._irq_asserted):
            raise ValueError('OT208 virtual headset lost its native IRQ level ownership')
