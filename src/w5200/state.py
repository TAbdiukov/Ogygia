"""W5200 state adapter, including suspended native callbacks and HLE queues."""
import copy
from pathlib import Path
import uuid
import sys

MODEL, VERSION = 'lg-w5200', 1


def state_adapter(): return sys.modules[__name__]


CLASSES = tuple('w5200.' + item for item in (
    'models.lg_w5200.machine.LGW5200Machine', 'devices.Devices', 'display.Display',
    'flash.NorFlash', 'native_rtos.NativeRtosObserver', 'callbacks.NativeCallbacks',
    'deferred.NativeAudioWorker', 'sim.NativeSimTransport', 'sound.W5200Audio',
    'sound.W5200SoundAdapter', 'atconsole.NativeATConsole', 'network.NativeLocalNetwork',
    'battery.NativeBatteryAdc', 'text_input.NativeTextInput', 'score_device.NativeScoreDevice',
    'audio_policy.AudioStartPolicy', 'kernel.Kernel', 'kernel.Wait',
    'objects.Task', 'objects.TaskState', 'objects.FIFOQueue', 'objects.Semaphore',
    'objects.EventWait', 'objects.EventFlags', 'objects.FixedPool', 'objects.VariablePool',
))
EXCLUDED = {'W5200Audio': ('pressed',), 'NativeATConsole': ('records', '_host_rx', '_host_tx',
                                                        '_host_tx_overflow'),
            'LGW5200Machine': ('savestates', 'at_interfaces', '_wap_udp', '_startup_settings'),
            'NorFlash': ('read_only',)}
# This output is a guest RAM destination, unlike host capture/console outputs.
INCLUDED = {'Wait': ('output',)}


def configuration(machine):
    config = copy.deepcopy(machine.config)
    # Storage/host presentation paths are independent of the captured guest.
    for field in ('path', 'fresh', 'read_only'): config['nvram'].pop(field, None)
    config.pop('diagnostics', None)
    config.pop('at', None)
    config['scheduler'].pop('realtime_quantum', None)
    for field in ('playback', 'volume', 'wav_dump'): config['audio'].pop(field, None)
    config.pop('display', None)
    config['input'].pop('bindings', None)
    config['input'].pop('numpad_arrangement', None)
    # Older archives can retain unmatched overlapping downs without the host
    # contact/selection state needed to release them under the scanner policy.
    config['input']['matrix_policy'] = 'native-single-selection-v1'
    return config


def configuration_variants(machine):
    """Accept historical digests differing only in retired terminal exposure."""
    config = configuration(machine)
    return tuple(dict(config, at={'enabled': enabled}) for enabled in (True, False))


def before_save(machine):
    if machine._startup_settings is not None:
        raise ValueError('Wait for the phone startup settings to be applied before saving the phone state.')
    wap = machine._wap_udp
    if ((wap is not None and (wap.bound or wap.awaiting_release))
            or any(work['kind'] == 'wap' for work in machine.network.pending)
            or (machine.network.active is not None and machine.network.active['kind'] == 'wap')):
        raise ValueError('Close the active WAP connection before saving the phone state.')
    if machine.device_transaction is not None:
        raise ValueError('Save state requires a completed device transaction')
    if any(getattr(machine.cpu, name) is not None for name in
           ('_pending_unaligned', '_pending_thumb_bx_pc', '_pending_exception')):
        raise ValueError('CPU compatibility transaction has not finished')
    if machine.flash_restores:
        machine.restore_image(machine.uc, machine.cpu.reg(15), 0, None)


class _TraceDirectory:
    def __init__(self, trace, directory):
        self._trace, self.directory = trace, directory
        directory.mkdir(parents=True, exist_ok=True)
    def __call__(self, *args, **kwargs): return self._trace(*args, **kwargs)
    def __getattr__(self, name): return getattr(self._trace, name)


def construct(machine):
    from .models.lg_w5200.machine import LGW5200Machine
    config = copy.deepcopy(machine.config)
    config['nvram']['fresh'] = True
    trace = _TraceDirectory(machine.trace, Path(machine.trace.directory) / ('state-load-' + uuid.uuid4().hex[:12]))
    return LGW5200Machine(machine.firmware.path, config, trace, machine.stop_at,
                         sparse_code_hooks=machine.cpu.native_hooks.sparse_code is not None)


def prepare_memory(machine, manifest):
    # These two booleans described the old Python terminal. They are never
    # restored into the new guest transport or interpreted as endpoint intent.
    for node in manifest['graph']['nodes']:
        if node.get('cls') != 'w5200.atconsole.NativeATConsole':
            continue
        for field in ('_io_enabled', 'closed'):
            if field in node['attrs']:
                if type(node['attrs'][field]) is not bool:
                    raise ValueError('Invalid historical LG AT terminal state')
                node['attrs'].pop(field)


def new_object(cls, machine):
    if cls.__name__ == 'Kernel': return cls(machine)
    if cls.__module__ in ('w5200.objects', 'w5200.kernel', 'phoneemu.display', 'phoneemu.audio.smaf_score'):
        return cls.__new__(cls)
    raise ValueError(f'Saved W5200 object has no constructed counterpart: {cls.__name__}')


def after_load(machine):
    from unicorn import UC_HOOK_CODE
    machine.flash.dirty = True
    for address in machine.native.pending_returns:
        machine.native.return_hooks[address] = machine.uc.hook_add(UC_HOOK_CODE,
            machine.native._returned, begin=address, end=address)
    # Absolute host timestamps must not add time spent outside this process.
    machine.host_clock = None
    # Diagnostic scripts and live host staging belong to the retired host
    # session. Preserve any already executing native AT callback allocation.
    machine.at.commands.clear()
    machine.at.waiting = None
    machine.at.reset_host_buffers()
    machine.audio.pressed.clear()
    for name in machine.display.screens:
        machine.display.capture(machine.read, secondary=name == 'secondary')


def dispose(machine):
    interfaces = getattr(machine, 'at_interfaces', None)
    if interfaces is not None:
        interfaces.close()
    machine.audio.close()
