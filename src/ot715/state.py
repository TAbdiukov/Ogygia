"""OT-715 state adapter: reconstruct hooks/remaps around serialized guest data."""
from dataclasses import asdict
from pathlib import Path
import uuid
import sys

# Factory layout policies identify changed native handles and pointers;
# older CPU/RAM archives cannot silently acquire a new calibrated container.
MODEL, VERSION = 'alcatel-ot715', 3


def state_adapter(): return sys.modules[__name__]


CLASSES = tuple('ot715.' + item for item in (
    'machine.OT715Machine', 'devices.Devices', 'system.SystemControl',
    'interrupts.InterruptController', 'irq_boundary.IRQBoundary',
    'timers.Timers', 'timers.TimerChannel', 'board_events.BoardEvents',
    'serial.SerialFIFO', 'serial.BoardControlEndpoint', 'dsp.DspControl',
    'frame_timer.FrameTimer', 'audio.AudioControl', 'comparators.ComparatorBank',
    'memory_ranges.MemoryRangeControl', 'aux_serial.AuxSerialPort',
    'async_serial.AsyncSerialPort', 'input.Keypad', 'display.LCDWriteBus',
    'serial_accessory.SerialAccessoryGuard', 'serial_accessory.SerialAccessoryPins',
    'serial_accessory.SerialCableBaudGuard',
    'display.OT715Display', 'flash.NorFlash', 'flash._Operation',
    'flash_bus.FlashBus', 'flash_bus.FlashMapping', 'factory_resources.FactoryResourceFallback',
    'clock.VirtualClock', 'dsp_mailbox.DspMailbox', 'dsp_guard.DspMailboxGuard',
    'dsp_sleep.OfflineDspSleep', 'packed_flash.PackedFlashByteLoads',
    'resource_probe.ResourceWriteProbe', 'ui_keys.UIKeyObserver',
    'power_idle.PowerIdle', 'startup.StartupPowerKey',
    'shutdown.NativeShutdown',
    'battery.VirtualBattery',
    'task_resources.TaskResourceGuard', 'watcher_resources.AnalogWatcherGuard',
    'radio_resources.RadioResourceGuard', 'radio_resources.RadioTransportGuard',
    'analog_requests.AnalogRequestGuard', 'analog_flags.AnalogFlagsGuard',
    'analog_control.AnalogControlGuard', 'analog_delay.AnalogDelayGuard',
    'output_resources.OutputResourceGuard', 'sound_resources.SoundResourceGuard',
    'sound_feature.SoundFeatureGuard', 'sound_cleanup.SoundCleanupGuard',
    'key_sound_cleanup.KeySoundCleanupGuard', 'melody_cleanup.MelodyCleanupGuard', 'dsp_factory_block.DspFactoryBlockGuard',
    'serial_baud.SerialBaudGuard', 'detection_resources.DetectionResourceGuard',
    'key_sound_resources.KeySoundResourceGuard', 'sim_idle_resources.SimIdleResourceGuard',
    'key_sound_stream.KeySoundStream', 'sound_endpoint.SoundEndpoint', 'melody_stream.MelodyStream',
    'vox_stream.VoxStream',
    'vox_cleanup.VoxCleanupGuard',
    'file_sound_prestart.FilePrestartCleanupGuard',
    'tone.IALTone', 'tone_resources.ToneResources',
    'display_timer_resources.DisplayTimerResourceGuard',
))
EXCLUDED = {'NorFlash': ('initial', '_baseline', 'read_only', 'on_bus_change'),
            'FlashBus': ('_previous_change', '_previous_memory_read', '_read_gates', '_previous_bus_change'),
            'OT715Machine': ('poll_reads', '_frame_return_gate', 'host_audio', '_audio_resume_pending',
                             'irq_gate_reads', '_input_trace', 'sound_diagnostics', 'nor_poll_wait', 'board_poll',
                             'at_interfaces', 'host_sound_cancel', 'text_input',
                             'repeat_writes', 'native_repeat_writes', 'dsp_read_cache', 'snapshot_latch',
                             'mailbox_reads', 'lcd_writes',
                             '_startup_settings', 'startup_optimization_mode',
                             '_native_transaction_state', '_native_transaction_devices', '_wap_udp'),
            'Devices': ('_gate_reads', '_repeat_writes', 'trace_mmio', '_position_supported'),
            'InterruptController': ('_gate_counter', '_status_source'),
            'DspControl': ('_frame_latch', '_frame_latch_revoke'),
            'FrameTimer': ('command_ready',),
            'OT715Display': ('_gui_pointer_dirty', '_gui_pointer_generation',
                            '_gui_pointer_regions', '_gui_pointer_cached', '_gui_pointer_owner',
                            '_gui_capture_descriptor', '_gui_capture_native',
                            '_gui_capture_packed', '_gui_write_counter', '_ram_write_counter'),
            'FactoryResourceFallback': ('raw',),
            'MelodyStream': ('_resources', '_plans', 'hooks'),
            'VoxStream': ('_resources', '_plans', 'hooks', '_decoder'),
            'IALTone': ('_resources', '_plans', 'hooks'),
            'ToneResources': ('hooks',),
            'NativeShutdown': ('hooks',)}


def configuration(machine):
    value = asdict(machine.profile)
    # Disabled archives keep their existing configuration identity; enabled
    # states require the same visibility policy before restoring native RAM.
    if value.pop('enable_cyberpoint', False):
        from .cyberpoint import POLICY
        value['enable_cyberpoint'] = POLICY
    # Historical idle/config-only archives lack UART FIFOs, live IRQ lines,
    # and UART0 entirely. Reject them explicitly instead of inferring state.
    value['asynchronous_serial_model'] = 'dual-pl010-byte-v1'
    if machine.profile.serial_cable:
        value['virtual_serial_cable'] = 'adc7-fullscale-fixed19200-cts-dsr-v1'
    # Default work rates/resolutions retain their archive configuration identity.
    # Timer0's independent domain is explicit, including with the new default:
    # older work-domain archives require an explicitly matching false profile.
    from fractions import Fraction
    if Fraction(value['cpu_work_scale']) == 1:
        value.pop('cpu_work_scale')
    if value['cpu_slice_divisor'] == 1:
        value.pop('cpu_slice_divisor')
    if type(value['timer0_board_clock']) is not bool:
        raise ValueError('OT715 timer0 board clock selection must be boolean')
    if not value['timer0_board_clock']:
        value.pop('timer0_board_clock')
    if type(value['sound_diagnostics']) is not bool:
        raise ValueError('OT715 diagnostic sound selection must be boolean')
    # Historical archives used the strict native sound path. Its policy remains
    # compatible only with an explicitly matching false profile.
    if not value['sound_diagnostics']:
        value.pop('sound_diagnostics')
    if type(machine.elapsed_work_pacing) is not bool:
        raise ValueError('OT715 elapsed CPU work pacing selection must be boolean')
    # Retain the pre-fix identity for explicitly selected legacy diagnostics.
    # An old unbounded archive must not silently change its in-flight timing
    # policy when loaded by the now-bounded default constructor.
    if machine.elapsed_work_pacing:
        value['elapsed_work_pacing'] = True
    if type(machine.native_irq_gate) is not bool:
        raise ValueError('OT715 native IRQ gate selection must be boolean')
    # Constructor defaults may improve between releases. Preserve an explicit
    # slow/debug selection as well as the supported native backend selection.
    value['native_irq_gate'] = machine.native_irq_gate
    if type(value['nor_deadline_clock']) is not bool:
        raise ValueError('OT715 NOR deadline clock selection must be boolean')
    # The experimental deadline and default read fallback cannot silently
    # retime each other's in-flight transactions at state installation.
    value['nor_completion_clock'] = ('board-time' if value['nor_deadline_clock']
                                     else 'status-polls-or-board-time')
    value['service_status_policy'] = 'native-dispatch-snapshot'
    # The host waveform applies to every register tone, regardless of whether
    # the missing-factory profile supplied its tuning. Reject preceding tone
    # archives before reconstructing an in-flight oscillator or changing audio.
    from .tone import WAVEFORM_POLICY
    value['ial_waveform_policy'] = WAVEFORM_POLICY
    if machine.profile.factory_resource_fallback:
        from .battery import POLICY
        value['virtual_battery'] = dict(policy=POLICY, sample=800)
        from .flash_identity import POLICY as IDENTITY_POLICY, VIRTUAL_IDENTITY
        # Old archives contain ASCII query words and native caches derived from
        # them. A new constructor cannot repair saved RAM by replacing the bus.
        value['virtual_flash_identity'] = dict(policy=IDENTITY_POLICY,
                                               identity=VIRTUAL_IDENTITY.hex())
        # New130C plus inaccessible alignment padding moves later synthetic
        # addresses. Old CPU/RAM archives cannot silently reuse those pointers.
        value['factory_resource_layout'] = 'display-timer-130c-v1'
        # RAM contains native timers and cached factory data from this cadence.
        # An older complete archive cannot be silently retimed at installation.
        from .display_timer_resources import DISPLAY_TIMER_POLICY
        value['display_cursor_timing'] = DISPLAY_TIMER_POLICY
        from .factory_resources import FACTORY_LAYOUT_POLICY
        value['factory_integrity_policy'] = FACTORY_LAYOUT_POLICY
        # Hands-free mode2 adds the original1705 second byte. Earlier archives
        # retain narrower field extents and cached synthetic factory pointers.
        value['factory_sound_layout'] = 'native-voice-mode0-handsfree2-v3'
        # Earlier graphs cache3024=0 and lack native20/21/22 owners. Replacing
        # their directory data cannot repair that saved native lifecycle.
        from .radio_resources import RADIO_POLICY
        value['factory_radio_layout'] = RADIO_POLICY
        from .shutdown import SHUTDOWN_POLICY
        value['native_shutdown_policy'] = SHUTDOWN_POLICY
        # Pre-VOX graphs lack stream1 retained ownership. Never infer an idle
        # endpoint when loading a graph created under the preceding policy.
        from .vox_stream import AUDIO_POLICY
        value['vox_audio_policy'] = AUDIO_POLICY
        # Older graphs lack retained ownership of file requests cancelled
        # before START. Their idle endpoints cannot reconstruct that history.
        from .file_sound_prestart import POLICY as FILE_CANCEL_POLICY
        value['file_sound_cancel_policy'] = FILE_CANCEL_POLICY
        # The fitted1709 row changes native packed bytes and retains a
        # gate-timed audio owner. A preceding zero-row archive cannot silently
        # acquire that resource or infer an in-flight rendering history.
        from .key_sound_synthesis import POLICY as KEY_AUDIO_POLICY
        value['key_sound_audio_policy'] = KEY_AUDIO_POLICY
        # The previous IAL factory tuning remains cached in guest RAM. Reject
        # preceding archives before replacing a live mixer or restoring notes.
        from .tone_resources import TUNING_POLICY
        value['ial_factory_tuning_policy'] = TUNING_POLICY
        # Cached descriptors/scores must not resume with the preceding
        # implicit melodic selection while new requests resolve differently.
        from .melody_resources import MELODIC_RESET_POLICY
        value['melodic_reset_policy'] = MELODIC_RESET_POLICY
        from .percussion_synthesis import POLICY as PERCUSSION_POLICY
        value['percussion_synthesis_policy'] = PERCUSSION_POLICY
        # Client5's original stream1 activation now retains virtual clock
        # class1. Archives with the preceding class0 byte retain its caches.
        from .factory_resources import CLOCK_VOX_CLIENT_POLICY
        value['factory_vox_clock_policy'] = CLOCK_VOX_CLIENT_POLICY
    if type(machine.native_poll_cache_enabled) is not bool:
        raise ValueError('OT715 native poll cache selection must be boolean')
    return value


def before_save(machine):
    if (transport := getattr(machine, '_wap_udp', None)) is not None and transport.callback is not None:
        raise ValueError('Wait for the native WAP UDP callback to return before saving')
    if machine._startup_settings is not None:
        raise ValueError('Wait for the phone to finish applying startup settings before saving')

    if getattr(machine, 'file_transfer', None) is not None:
        machine.file_transfer.before_save()
    if getattr(machine, 'lcd_writes', None) is not None: machine.lcd_writes.flush()
    if hasattr(machine, 'before_save_state'): machine.before_save_state()
    if hasattr(machine, 'text_input'): machine.text_input.before_save()
    if machine.irq_gate_reads is not None: machine.irq_gate_reads.flush()
    if hasattr(machine, 'poll_reads'): machine.poll_reads.flush()
    machine.dsp.sync_frame_latch()
    machine.nor_poll_wait.flush()
    repeated = getattr(machine, 'repeat_writes', None)
    if (repeated is not None and repeated.supported
            and repeated.cache.repeated.staged):
        raise ValueError('Save state requires a completed native MMIO write boundary')
    if machine.device_transaction is not None or machine.irq_boundary.running or machine.irq_boundary.replaying:
        raise ValueError('Save state requires a completed instruction/device boundary')
    if any(getattr(machine.cpu, name) is not None for name in
           ('_pending_unaligned', '_pending_thumb_bx_pc', '_pending_exception')):
        raise ValueError('CPU compatibility transaction has not finished')
    machine.flash_bus.restore()


def construct(machine):
    from .machine import OT715Machine
    directory = machine.display.output_dir / ('state-load-' + uuid.uuid4().hex[:12])
    return OT715Machine(machine.firmware.path, trace=machine._input_trace,
        stop_at=machine.stop_at, native_hooks=machine.cpu.native_hooks.mode,
        output_dir=directory, profile=machine.profile, nvram=machine.flash.path,
        fresh_nvram=True, read_only_nvram=machine.flash.read_only,
        audio_config=dict(machine.host_audio.config),
        elapsed_work_pacing=machine.elapsed_work_pacing,
        native_irq_gate=machine.native_irq_gate,
        native_repeat_writes=getattr(machine, 'native_repeat_writes', False),
        native_poll_cache_enabled=machine.native_poll_cache_enabled,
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
    if (latch := getattr(machine, 'snapshot_latch', None)) is not None:
        latch.rebind(restored=True)
    from .flash_identity import validate_restored_identity
    validate_restored_identity(machine)
    if (machine.serial_accessory_pins is not None) != machine.profile.serial_cable:
        raise ValueError('Saved OT715 virtual serial cable differs from the constructed profile')
    if machine.serial_accessory_pins is not None:
        machine.serial_accessory_pins.validate_state()
        machine.factory_fallback.serial_accessory.validate()
        baud = machine.factory_fallback.serial_cable_baud
        baud.validate()
        # Reset archives legitimately precede the native scatterload. Once
        # this consumer has run, also bind its copied low driver instructions.
        if baud._phase is not None or baud.loads or baud.applications:
            baud.validate(copied=True)
    for port, base, tx, rx in ((machine.wired_serial, 0x0600A000, 25, 24),
                              (machine.async_serial, 0x0600A800, 27, 26)):
        if port.BASE != base or port.offline != machine.profile.factory_resource_fallback:
            raise ValueError('Saved OT715 UART differs from its constructed port/profile')
        port.validate_state()
        port.rebind_irq(irq_tx=lambda asserted, source=tx: machine.irq.set_line(source, asserted),
                        irq_rx=lambda asserted, source=rx: machine.irq.set_line(source, asserted))
    if (machine.virtual_battery is not None) != machine.profile.factory_resource_fallback:
        raise ValueError('Saved OT715 virtual battery differs from its constructed backend')
    if machine.virtual_battery is not None:
        if machine.virtual_battery.machine is not machine:
            raise ValueError('Saved OT715 virtual battery is not bound to its constructed phone')
        machine.virtual_battery.validate()
    if type(machine.frame_timer.service_snapshot_open) is not bool:
        raise ValueError('Saved OT715 service snapshot state must be boolean')
    if type(machine.profile.nor_deadline_clock) is not bool:
        raise ValueError('Saved OT715 NOR deadline clock selection must be boolean')
    deadline = machine.profile.nor_deadline_clock
    policy = 'board-time' if deadline else 'status-polls-or-board-time'
    if (machine.flash.busy_reads is not None if deadline else
            type(machine.flash.busy_reads) is not int or machine.flash.busy_reads != 4):
        raise ValueError(f'Saved OT715 NOR completion policy differs from {policy} backend')
    if machine.flash.pending is not None:
        reads = machine.flash.pending.reads_remaining
        if (reads is not None if deadline else type(reads) is not int or not 0 <= reads <= 4):
            raise ValueError(f'Saved OT715 NOR operation differs from {policy} completion policy')
    if type(machine.profile.sound_diagnostics) is not bool:
        raise ValueError('Saved OT715 diagnostic sound selection must be boolean')
    if (machine.sound_diagnostics is not None) != (machine.profile.sound_diagnostics
                                                  and machine.profile.factory_resource_fallback):
        raise ValueError('Saved OT715 diagnostic sound policy differs from its constructed backend')
    if machine.sound_diagnostics is not None:
        machine.sound_diagnostics.validate()
    from .cyberpoint import validate_restored as validate_cyberpoint
    validate_cyberpoint(machine)
    if machine.factory_fallback is not None:
        # Reject malformed candidates before retiring the currently playing
        # phone. Rebuilding SDL playback remains deferred until installation.
        machine.factory_fallback.validate_factory_overlay()
        machine.dsp_mailbox.guard.refresh_vox_code_provenance()
        from .factory_resources import ACTIVATION_CLOCK_RANGES
        image = machine.firmware.data
        machine.factory_fallback._activation_clock_guards = [
            (start, image[start + delta:end + delta])
            for start, end, delta in ACTIVATION_CLOCK_RANGES]
        if machine.ial_tone.machine is not machine:
            raise ValueError('Saved OT715 IAL oscillator belongs to another machine')
        machine.ial_tone.validate()
        machine.factory_fallback.sound_resources.validate_state()
        machine.factory_fallback.radio_resources.validate_state()
        machine.dsp_mailbox.guard.radio_transport.validate_state()
        machine.factory_fallback.tone_resources.validate()
        machine.dsp_mailbox.guard.validate_voice_state()
        machine.dsp_mailbox.guard.vox_stream.validate_state()
        machine.dsp_mailbox.guard.key_sound_stream.validate_audio_state()
        machine.dsp_mailbox.guard.melody_stream.validate_state()
        machine.dsp_mailbox.guard.shutdown.validate_state()
    if type(machine.timers.timer0_board_clock) is not bool:
        raise ValueError('Saved OT715 timer0 board clock selection must be boolean')
    if machine.timers.timer0_board_clock != machine.profile.timer0_board_clock:
        raise ValueError('Saved OT715 timer0 clock selection differs from its constructed profile')
    if type(machine.elapsed_work_pacing) is not bool:
        raise ValueError('Saved OT715 elapsed CPU work pacing selection must be boolean')
    if type(machine.native_irq_gate) is not bool:
        raise ValueError('Saved OT715 native IRQ gate selection must be boolean')
    if machine.native_irq_gate != (machine.irq_gate_reads is not None):
        raise ValueError('Saved OT715 native IRQ gate selection differs from its constructed backend')
    if type(machine.native_poll_cache_enabled) is not bool:
        raise ValueError('Saved OT715 native poll cache selection must be boolean')
    # The graph restores the integer mirror directly. Seed it into the fresh
    # native scalar before changing bindings: detaching the constructor's zero
    # scalar first would overwrite a saved nonzero IRQ nesting depth.
    if machine.irq_gate_reads is not None:
        machine.irq_gate_reads.rebind(enabled=machine.native_poll_cache_enabled)
    machine.dsp_read_cache.rebind()
    machine.mailbox_reads.rebind()
    machine.lcd_writes.rebind()
    machine.poll_reads.enabled = (machine.poll_reads.supported
                                 and machine.native_poll_cache_enabled)
    # Write proofs and native callback pointers are host-only. A restored
    # retained value must be proved again by an original committed store.
    if getattr(machine, 'repeat_writes', None) is not None:
        machine.repeat_writes.rebind()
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
        machine.frame_timer.bind_command_ready(machine.dsp_mailbox.command_ready)
        guard = machine.dsp_mailbox.guard
        # Complete older archives include these derived code caches. Keep
        # native state and one-use tokens, but use this runtime's full original
        # dispatcher/feeder provenance rather than restoring a weaker cache.
        guard.refresh_stream_lifecycle_code()
        endpoint = guard.sound_endpoint
        if guard.shutdown.powered_off is True:
            # Completed voices may retain a finite presentation tail. The
            # committed native power cut owns that history, not a new sound.
            # Validate before touching the candidate sink; it has never owned
            # the current phone's playback channels.
            guard.shutdown.validate_state()
            machine._audio_resume_pending = False
            machine.host_audio.close()
        elif machine.host_audio.config['playback']:
            # The candidate phone shares SDL with the current phone. Wait
            # until its first run, after a successful installation retires
            # the previous mixer owner; failed loads leave that owner intact.
            machine._audio_resume_pending = (machine.dsp_mailbox.sound_due is not None
                                              and (endpoint.reply_pending or guard.melody_stream.reply_pending))
            machine._audio_resume_pending |= guard.vox_stream.audio_pending
            machine._audio_resume_pending |= guard.key_sound_stream.audio_pending
            machine._audio_resume_pending |= machine.ial_tone.active
        else:
            endpoint.resume_audio()
            guard.melody_stream.resume_audio()
            guard.vox_stream.resume_audio()
            guard.key_sound_stream.resume_audio()
            machine.ial_tone.resume_audio()


def dispose(machine):
    if (transport := getattr(machine, '_wap_udp', None)) is not None:
        transport.close()
    if getattr(machine, 'file_transfer', None) is not None: machine.file_transfer.close()
    if machine._startup_settings is not None: machine._startup_settings.close()
    if getattr(machine, 'lcd_writes', None) is not None: machine.lcd_writes.close()
    if hasattr(machine, 'text_input'): machine.text_input.close()
    interfaces = getattr(machine, 'at_interfaces', None)
    if interfaces is not None:
        interfaces.close()
    box = machine.dsp_mailbox
    if box is not None:
        vox = getattr(box.guard, 'vox_stream', None)
        if vox is not None:
            vox.close()
        radio = getattr(box.guard, 'radio_transport', None)
        if radio is not None:
            radio.close()
        shutdown = getattr(box.guard, 'shutdown', None)
        if shutdown is not None:
            shutdown.close()
    machine.host_audio.close()
    machine.ial_tone.close()
    if machine.host_sound_cancel is not None: machine.host_sound_cancel.close()
    if machine.virtual_battery is not None: machine.virtual_battery.close()
    if machine.sound_diagnostics is not None: machine.sound_diagnostics.close()
    if getattr(machine, 'repeat_writes', None) is not None: machine.repeat_writes.close()
    if getattr(machine, 'snapshot_latch', None) is not None: machine.snapshot_latch.close()
    if getattr(machine, 'dsp_read_cache', None) is not None: machine.dsp_read_cache.close()
    if getattr(machine, 'mailbox_reads', None) is not None: machine.mailbox_reads.close()
    if machine.irq_gate_reads is not None: machine.irq_gate_reads.close()
    machine.poll_reads.close()
    machine.nor_poll_wait.close()
    machine.board_poll.close()
    machine._frame_return_gate.close()
    machine.flash_bus.close()
    if machine.factory_fallback is not None: machine.factory_fallback.close()
    if machine.power_idle is not None: machine.power_idle.close()
    group = machine.cpu.native_hooks.pending_group
    if group is not None: group.close()
    sparse = machine.cpu.native_hooks.sparse_code
    if sparse is not None: sparse.close()
