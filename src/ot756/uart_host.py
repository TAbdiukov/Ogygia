"""Explicit host-only UART wire-enable overrides; never saved phone state.

The option supplies an always-powered virtual wire after the original driver
has published its bank and framing. It cannot construct a software ring, attach
a parser, unmask an IRQ, acknowledge a cause or manufacture received bytes.
"""
from weakref import WeakKeyDictionary

_force = WeakKeyDictionary()


def enabled(machine, index):
    return _force.get(machine, (False, False))[index]


def native_open(machine, index):
    address = 0x031645E8 + index * 0x10DC
    if not any(r.base <= address < address+4 <= r.base+r.size
               and 'r' in r.permissions and 'w' in r.permissions
               for r in machine.memory.descriptors):
        return False
    return machine.u32(address) == (0x0600A000, 0x0600A800)[index]


def set_enabled(machine, index, value):
    from .uart import UartChannels
    if type(index) is not int or index not in (0, 1) or type(value) is not bool:
        raise ValueError('Force UART requires a port index and boolean')
    uart = getattr(getattr(machine, 'board', None), 'uart', None)
    if type(uart) is not UartChannels or uart.machine is not machine:
        raise ValueError('Force UART requires its own OT756 controller')
    if machine.pending is not None or machine.device_transaction is not None:
        raise ValueError('Wait for the current native bus transaction')
    uart._image()
    uart.validate_state()
    values = list(_force.get(machine, (False, False)))
    values[index] = value
    _force[machine] = tuple(values)
    machine.trace('uart', 'host_force_enable', port=index, enabled=value,
                  policy='virtual wire enable/clock only; native framing and rings required')
