"""OT-715 state adapter: reconstruct hooks/remaps around serialized guest data."""
from dataclasses import asdict
from pathlib import Path
import uuid
import sys

MODEL, VERSION = 'alcatel-ot715', 1


def state_adapter(): return sys.modules[__name__]


CLASSES = tuple('ot715.' + item for item in (
    'machine.OT715Machine', 'devices.Devices', 'system.SystemControl',
    'interrupts.InterruptController', 'irq_boundary.IRQBoundary',
    'timers.Timers', 'timers.TimerChannel', 'board_events.BoardEvents',
    'serial.SerialFIFO', 'serial.BoardControlEndpoint', 'dsp.DspControl',
    'frame_timer.FrameTimer', 'audio.AudioControl', 'comparators.ComparatorBank',
    'memory_ranges.MemoryRangeControl', 'aux_serial.AuxSerialPort',
    'async_serial.AsyncSerialPort', 'input.Keypad', 'display.LCDWriteBus',
    'display.OT715Display', 'flash.NorFlash', 'flash._Operation',
    'flash_bus.FlashBus', 'flash_bus.FlashMapping', 'factory_resources.FactoryResourceFallback',
    'clock.VirtualClock', 'dsp_mailbox.DspMailbox', 'dsp_guard.DspMailboxGuard',
    'dsp_sleep.OfflineDspSleep', 'packed_flash.PackedFlashByteLoads',
    'resource_probe.ResourceWriteProbe', 'ui_keys.UIKeyObserver',
    'power_idle.PowerIdle', 'startup.StartupPowerKey',
    'task_resources.TaskResourceGuard', 'watcher_resources.AnalogWatcherGuard',
    'analog_requests.AnalogRequestGuard', 'analog_flags.AnalogFlagsGuard',
    'analog_control.AnalogControlGuard', 'analog_delay.AnalogDelayGuard',
    'output_resources.OutputResourceGuard', 'sound_resources.SoundResourceGuard',
    'sound_feature.SoundFeatureGuard', 'sound_cleanup.SoundCleanupGuard',
    'key_sound_cleanup.KeySoundCleanupGuard', 'dsp_factory_block.DspFactoryBlockGuard',
    'serial_baud.SerialBaudGuard', 'detection_resources.DetectionResourceGuard',
    'key_sound_resources.KeySoundResourceGuard', 'sim_idle_resources.SimIdleResourceGuard',
    'key_sound_stream.KeySoundStream', 'sound_endpoint.SoundEndpoint',
))
EXCLUDED = {'NorFlash': ('initial', '_baseline', 'read_only', 'on_bus_change'),
            'FlashBus': ('_previous_change', '_previous_memory_read', '_read_gates', '_previous_bus_change'),
            'OT715Machine': ('poll_reads', '_frame_return_gate', 'host_audio', '_audio_resume_pending'),
            'OT715Display': ('_gui_pointer_dirty', '_gui_pointer_generation',
                            '_gui_pointer_regions', '_gui_pointer_cached'),
            'FactoryResourceFallback': ('raw',)}


def configuration(machine):
    value = asdict(machine.profile)
    # Default-only profiles retain the existing archive configuration identity.
    # Experimental rates/resolutions remain explicit and must match on load.
    from fractions import Fraction
    if Fraction(value['cpu_work_scale']) == 1:
        value.pop('cpu_work_scale')
    if value['cpu_slice_divisor'] == 1:
        value.pop('cpu_slice_divisor')
    return value


def before_save(machine):
    if hasattr(machine, 'before_save_state'): machine.before_save_state()
    if hasattr(machine, 'poll_reads'): machine.poll_reads.flush()
    if machine.device_transaction is not None or machine.irq_boundary.running or machine.irq_boundary.replaying:
        raise ValueError('Save state requires a completed instruction/device boundary')
    if any(getattr(machine.cpu, name) is not None for name in
           ('_pending_unaligned', '_pending_thumb_bx_pc', '_pending_exception')):
        raise ValueError('CPU compatibility transaction has not finished')
    machine.flash_bus.restore()


def construct(machine):
    from .machine import OT715Machine
    directory = machine.display.output_dir / ('state-load-' + uuid.uuid4().hex[:12])
    return OT715Machine(machine.firmware.path, trace=machine.trace,
        stop_at=machine.stop_at, native_hooks=machine.cpu.native_hooks.mode,
        output_dir=directory, profile=machine.profile, nvram=machine.flash.path,
        fresh_nvram=True, read_only_nvram=machine.flash.read_only,
        audio_config=dict(machine.host_audio.config),
        sparse_code_hooks=machine.cpu.native_hooks.sparse_code is not None)


def prepare_memory(machine, manifest):
    # Exactly one board-controlled topology transition exists in this adapter.
    low = next((region for region in manifest['memory'] if region['base'] == 0), None)
    if low is not None and low['name'] == 'OT715 low executable RAM':
        machine._remap_low_ram()


def new_object(cls, machine):
    # Objects absent from a fresh board are data records, never resources.
    allowed = {'TimerChannel', '_Operation', 'FlashMapping', 'PixelFormat', 'ScreenDescriptor'}
    if cls.__name__ not in allowed:
        raise ValueError(f'Saved OT715 object has no constructed device counterpart: {cls.__name__}')
    return cls.__new__(cls)


def after_load(machine):
    # Restored data must be flushed eventually even if the saved image was clean.
    # Loading itself does not write the independently configured NVRAM file.
    machine.flash.dirty = True
    machine.flash_bus._restore_gate.disarm()
    machine.flash_bus.restore()
    if machine._frame_return_pending:
        machine._frame_return_gate.arm()
    else:
        machine._frame_return_gate.disarm()
    if hasattr(machine, 'after_load_state'): machine.after_load_state()
    if hasattr(machine, 'poll_reads'): machine.poll_reads.flush()
    for entry in machine._observed_task_entries:
        machine._code_hook(machine._task_start, entry)
    # Creation can be suspended across native scheduling. Restore its precise
    # diagnostic return observer, retaining the shared call/record identities.
    for call in machine._pending_task_creations.values():
        holder = []
        def returned(uc, address, size, data, call=call, holder=holder):
            if machine.cpu.reg(13) != call['sp']: return
            uc.hook_del(holder[0])
            machine._pending_task_creations.pop(call['sp'], None)
            result = machine.cpu.reg(0)
            handle = machine.u32(call['output']) if result == 0 else None
            machine.trace('task', 'create_return', result=result, handle=handle,
                **{key: value for key, value in call.items() if key != 'record'}, **machine.context())
            if result == 0:
                if call['record'] is None: raise ValueError('Task creation has no initialized record')
                call['record']['handle'] = handle
        holder.append(machine._code_hook(returned, call['return_pc']))
    # Display observation hooks bind to live RAM pointers, never saved handles.
    machine.display._install_hook()
    machine.display.invalidate_gui_pointer()
    if hasattr(machine.display, '_gui_code_dirty'):
        machine.display._gui_code_dirty = True
        machine.display._gui_code_valid = False
    machine.display.gui_surface = None
    machine.display.refresh_surface()
    if machine.display.source != 'ram_surface' or machine.display.ram_surface.framebuffer != 0x55430000:
        machine.display.dirty = True
        machine.display.capture_if_dirty(machine.read)
    if machine.dsp_mailbox is not None:
        guard = machine.dsp_mailbox.guard
        # Complete older archives include these derived code caches. Keep
        # native state and one-use tokens, but use this runtime's full original
        # dispatcher/feeder provenance rather than restoring a weaker cache.
        guard.refresh_stream_lifecycle_code()
        endpoint = guard.sound_endpoint
        if machine.host_audio.config['playback']:
            # The candidate phone shares SDL with the current phone. Wait
            # until its first run, after a successful installation retires
            # the previous mixer owner; failed loads leave that owner intact.
            machine._audio_resume_pending = (machine.dsp_mailbox.sound_due is not None
                                              and endpoint.reply_pending)
        else:
            endpoint.resume_audio()


def dispose(machine):
    machine.host_audio.close()
    machine.poll_reads.close()
    machine._frame_return_gate.close()
    machine.flash_bus.close()
    if machine.factory_fallback is not None: machine.factory_fallback.close()
    if machine.power_idle is not None: machine.power_idle.close()
    group = machine.cpu.native_hooks.pending_group
    if group is not None: group.close()
    sparse = machine.cpu.native_hooks.sparse_code
    if sparse is not None: sparse.close()
