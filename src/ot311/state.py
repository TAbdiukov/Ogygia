"""OT-311 state adapter: reconstruct hooks and remaps around serialized guest data."""
from dataclasses import asdict
from pathlib import Path
import sys
import uuid

MODEL, VERSION = 'alcatel-ot311', 1


def state_adapter():
    return sys.modules[__name__]


CLASSES = tuple('ot311.' + item for item in (
    'machine.OT311Machine', 'devices.Devices', 'display.OT311Display',
    'interrupts.InterruptController', 'frame_timer.FrameTimer',
    'flash.DescriptorNor', 'flash_bus.DescriptorNorBus', 'hle.HighWindowHLE',
))
EXCLUDED = {
    'OT311Machine': ('regions', 'flash', '_native_transaction_state', '_native_transaction_devices',
                     '_guest_running', '_updating_hle_stub'),
    'HighWindowHLE': ('_handlers',),
    'DescriptorNorBus': ('_write_hook',),
    'Devices': ('trace_mmio',),
}


def configuration(machine):
    return asdict(machine.profile)


def before_save(machine):
    if machine.pending is not None:
        raise ValueError('Save state requires a completed OT311 stop boundary')
    if machine.device_transaction is not None:
        raise ValueError('Save state requires a completed device transaction')
    if any(getattr(machine.cpu, name) is not None for name in
           ('_pending_unaligned', '_pending_thumb_bx_pc', '_pending_exception')):
        raise ValueError('CPU compatibility transaction has not finished')
    if machine._guest_running or machine._updating_hle_stub:
        raise ValueError('Save state requires a stopped guest slice')
    machine.nor_bus.restore()


def construct(machine):
    from .machine import OT311Machine
    directory = Path(machine.display.output_dir) / ('state-load-' + uuid.uuid4().hex[:12])
    trace = machine.trace
    if getattr(trace, 'directory', None) is not None:
        class _TraceDirectory:
            def __init__(self, inner, path):
                self._trace, self.directory = inner, path
                path.mkdir(parents=True, exist_ok=True)
            def __call__(self, *args, **kwargs):
                return self._trace(*args, **kwargs)
            def __getattr__(self, name):
                return getattr(self._trace, name)
        trace = _TraceDirectory(trace, directory)
    return OT311Machine(machine.firmware.path, trace=trace, stop_at=machine.stop_at,
                        profile=machine.profile,
                        native_hooks=machine.cpu.native_hooks.mode)


def prepare_memory(machine, manifest):
    # Boot remaps the low 4 KiB from the image alias to executable RAM. A later
    # warm restart maps the alias again. The saved region name is the topology.
    low = next((region for region in manifest['memory'] if region['base'] == 0), None)
    if low is None:
        raise ValueError('Saved OT311 memory is missing the low 4 KiB region')
    if low['name'] == 'OT311 low executable RAM':
        if machine.low_boot_alias:
            machine._remap_low_ram()
        return
    if low['name'] != 'OT311 boot vector alias':
        raise ValueError(f'Saved OT311 low region has unknown name {low["name"]!r}')
    if not machine.low_boot_alias:
        raise ValueError('Saved OT311 boot alias cannot replace remapped low RAM')


def new_object(cls, machine):
    allowed = {'PixelFormat', 'ScreenDescriptor'}
    if cls.__name__ not in allowed:
        raise ValueError(f'Saved OT311 object has no constructed device counterpart: {cls.__name__}')
    return cls.__new__(cls)


def after_load(machine):
    machine.devices.machine = machine
    machine.display.machine = machine
    machine.nor.machine = machine
    machine.flash = machine.nor
    machine.nor_bus.machine = machine
    machine.nor_bus.nor = machine.nor
    machine.nor_bus.uc = machine.uc
    machine.hle.machine = machine
    trace = machine.trace if machine.trace_enabled else None
    machine.devices.irq.trace = trace
    machine.devices.frame_timer.trace = trace
    machine.devices.frame_timer.irq = machine.devices.irq
    machine.devices.trace_mmio = machine.trace_enabled
    machine.nor.trace_enabled = machine.trace_enabled
    machine.nor_bus._pending = []
    machine.nor_bus._restore_gate.disarm()
    machine.memory.write(machine.nor.base, bytes(machine.nor.data))
    machine._guest_running = False
    machine._updating_hle_stub = False
    machine.display.dirty = True
    machine.display.capture_if_dirty(machine.read)


def dispose(machine):
    return None
