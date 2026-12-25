"""Read-only native MIDI request observer and optional host sound presentation.

Only continuously recorded native requests can trigger live output. The host
backend never supplies a guest value, IRQ, callback, completion or clock tick.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct
from pathlib import Path
from weakref import WeakKeyDictionary

from phoneemu import APP_NAME
from phoneemu.artifacts import user_data_root

from .audio_renderer import render_payload
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_keytone_start import CODE_WINDOWS, FRAME_SP, MED_TCB, REQUEST_PC


START_COMMIT, STOP_COMMIT, STOP_PC = 0x0818810A, 0x080E90D0, 0x080E90CE
CHANNEL = ('ot208', 'native-midi')
MAX_HISTORY = 64
_HOST = WeakKeyDictionary()


def _host_entry(machine):
    try: return _HOST.get(machine)
    except TypeError: return None


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _matches(value, expected):
    return isinstance(value, dict) and all(type(value.get(k)) is type(v) and value[k] == v for k, v in expected.items())


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class NativeAudioBridge:
    def __init__(self, firmware_data, *, memory_read, registers, device_clock, output=None):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Native audio bridge requires the external unlocked image')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Native audio bridge unlocked image identity mismatch')
        if any(not callable(fn) for fn in (memory_read, registers, device_clock)):
            raise ValueError('Native audio bridge requires actual memory/register/clock callbacks')
        if output is not None and (not callable(getattr(output, 'firmware_pcm_clip', None))
            or not callable(getattr(output, 'stop', None))):
            raise ValueError('Native audio bridge requires a shared finite PCM clip output and stop method')
        self._read, self._regs, self._clock, self._output = memory_read, registers, device_clock, output
        self._last_ordinal = 0
        self._active = None
        self._history = []
        self._errors = []
        self._pending = []
        self._presented = False
        self._last_render = None
        self._render_cache_hits = 0

    def _ordinary(self, address, size):
        if not (type(address) is int and type(size) is int and 0 < size <= (1 << 20)
            and any(lo <= address < address+size <= hi for lo, hi in
                ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000)))):
            raise ValueError('Audio source/proof must remain in bounded ordinary memory')
        data = self._read(address, size)
        if not isinstance(data, (bytes, bytearray, memoryview)) or len(data) != size:
            raise ValueError('Audio source/proof bytes are incomplete')
        return bytes(data)

    def _u32(self, address):
        return struct.unpack('<I', self._ordinary(address, 4))[0]

    def _shutdown_source(self, owner, request, commit):
        """The distinct native catalog/caller source, never stale Wood metadata."""
        serial = owner.get('program_serial')
        if not (type(serial) is int and serial >= 5
                and _matches(owner, dict(phase='native-feeling-off-start',resource_id=0x99))
                and _matches(request, dict(source='continuously-observed-native-feeling-off-start-store',
                    program_serial=serial,resource_id=0x99))):
            raise ValueError('Shutdown audio requires its separate real resource99 request')
        player = self._u32(FRAME_SP+0x14)
        frame = struct.pack('<9I',0x0828AC8E,0x355,2,0,0xFFFFFFFF,2,0,0x11,0x081B623F)
        if (player not in (0x12748, 0x127D8) or self._u32(0x6B624) != player
                or self._ordinary(player, 4) != b'\x03\0\x01\x64'
                or self._ordinary(FRAME_SP+0x6C,36) != frame
                or self._u32(FRAME_SP+0x94) != 0x10E68
                or self._u32(FRAME_SP+0xA4) != 0x081B6713
                or self._ordinary(0x1C9EC,12) != struct.pack('<3I',0x0828AC8E,0x355,1)
                or self._u32(0x1C54C+8) != 0x0828ACED
                or self._ordinary(0x1C54C+0x234,64) != bytes(64)):
            raise ValueError('Actual shutdown MIDI frame, parser extent or channels changed')
        if self._u32(0xFE10) != 0x08292A38:
            raise ValueError('Native shutdown resource catalog changed')
        address,size,native_format=struct.unpack('<3I',self._ordinary(0x08292AA8,12))
        if (address,size,native_format) != (0x0828AC8E,0x355,0x11):
            raise ValueError('Shutdown catalog row does not name the actual external MIDI')
        for pc,length in (*CODE_WINDOWS,(0x081B6158,0x238)):
            offset=pc-0x08000000
            if self._ordinary(pc,length) != self._image[offset:offset+length]:
                raise ValueError('Native shutdown audio request/catalog/caller code changed')
        payload=self._ordinary(address,size)
        expected='dea0e9c22911f809a9415acd58e4802853338239b8c7b4c3c3b9481b46f099f7'
        if sha256(payload).hexdigest() != expected:
            raise ValueError('Native shutdown MIDI bytes differ from its external resource')
        return request,dict(address=address,size=size,native_format=native_format,native_argument=2,
            resource_id=0x99,resource_name='Feeling_Off_mid',native_source='catalog-and-live-caller-frame',
            payload_sha256=expected,request_sha256=_digest(request),commit_sha256=_digest(commit)),payload

    def _source(self, owner, *, archival=False, catalog_stop=None, game=None):
        request = owner.get('request') if isinstance(owner, dict) else None
        pre = owner.get('native_request_pre') if isinstance(owner, dict) else None
        commit = owner.get('native_request_commit') if isinstance(owner, dict) else None
        if not (_matches(owner, dict(firmware_sha256=UNLOCKED_IMAGE_SHA256, recorded_native_requests=1))
            and _matches(request, dict(address=0x5800041C, width=2, value=1, pc=REQUEST_PC))
            and type(request.get('write_ordinal')) is int and request['write_ordinal'] > 0
            and _sha(request.get('frame_sha256')) and _sha(request.get('predecessor_history_sha256'))
            and _matches(pre, dict(pc=REQUEST_PC, frame_sha256=request['frame_sha256'],
                predecessor_history_sha256=request['predecessor_history_sha256']))
            and _matches(commit, dict(pc=START_COMMIT, frame_sha256=request['frame_sha256']))
            and owner.get('accepted_native_store') == request
            and type(owner.get('observed_absolute_writes')) is int
            and owner['observed_absolute_writes'] >= request['write_ordinal']
            and owner.get('invalidating_native_write') is None):
            raise ValueError('Audio needs the actual continuous native pre/store/commit/request history')
        if not all(type(row.get('device_tick')) is int and type(row.get('kernel_clock')) is int
            for row in (pre, request, commit)):
            raise ValueError('Audio request/commit clocks are incomplete')
        if not pre['device_tick'] <= request['device_tick'] <= commit['device_tick']:
            raise ValueError('Audio request/commit clocks regressed')
        if not pre['kernel_clock'] == request['kernel_clock'] == commit['kernel_clock']:
            raise ValueError('Audio request/commit native kernel changed')
        if (owner.get('phase') == 'native-feeling-off-start'
                or request.get('source') == 'continuously-observed-native-feeling-off-start-store'):
            return self._shutdown_source(owner,request,commit)
        from . import game_midi_request
        from .wt_cycle_object import REPLACEMENT_PLAY, catalog_asset, owned_play_packet
        catalog = catalog_asset(self._image, catalog_stop) if catalog_stop is not None else None
        replacement = (catalog_stop or {}).get(REPLACEMENT_PLAY)
        parser_flag = 1
        if game is not None:
            if not game_midi_request.live_start(self, game, FRAME_SP):
                raise ValueError('Native MIDI frame differs from the admitted MED request after idle')
            _, _, address, size, fmt = struct.unpack_from('<5I', bytes.fromhex(game['parameter_hex']))
            flags, parser_flag = 0x240001, int(game.get('menu') is True)
        elif self._ordinary(0x12748, 4) != b'\x03\0\x01\x64':
            raise ValueError('Native MIDI playing handle/format state changed')
        elif catalog is not None:
            address, size = catalog
            flags, fmt = None, 0x11
            frame = struct.pack('<9I', address, size, 2, 0, 0xFFFFFFFF, 2, 0, fmt, 0x081B623F)
            if (self._ordinary(FRAME_SP+0x6C, len(frame)) != frame
                    or self._u32(FRAME_SP+0xA4) != 0x081B6713):
                raise ValueError('Actual catalog MIDI frame differs from the admitted MED request')
        elif type(replacement) is dict and replacement.get('post_f1') is True:
            owned = owned_play_packet(replacement)
            if owned is None:
                raise ValueError('Native post-race keytone lost its MED request')
            local, packet, parameter = owned
            if (self._u32(FRAME_SP+0x94) != local or self._ordinary(game_midi_request.ILM, 16) != packet
                    or self._ordinary(local, 36) != parameter):
                raise ValueError('Native post-race keytone differs from the admitted MED request')
            flags, _, address, size, fmt = struct.unpack_from('<5I', parameter)
        else:
            flags, zero, address, size, fmt, end = struct.unpack('<6I', self._ordinary(0x127D8, 24))
            flags_ok = flags in (0x240000, 0x240001) if archival else flags == 0x240001
            if not flags_ok or (zero, fmt, end) != (0, 0x11, 0) or not 0 < size <= (1 << 20):
                raise ValueError('Native MediaParameters are not the evidenced bounded MIDI memory source')
        if self._ordinary(0x1C9EC, 12) != struct.pack('<3I', address, size, parser_flag):
            raise ValueError('Native parser pointer/extent disagrees with MediaParameters')
        payload = self._ordinary(address, size)
        if not payload.startswith(b'MThd'):
            raise ValueError('Native MIDI format requires actual complete Standard MIDI bytes')
        for pc, length in CODE_WINDOWS:
            offset = pc-0x08000000
            if self._ordinary(pc, length) != self._image[offset:offset+length]:
                raise ValueError('Native audio setup/request/caller code changed')
        return request, dict(address=address, size=size, native_format=fmt, native_flags=flags,
            payload_sha256=sha256(payload).hexdigest(), request_sha256=_digest(request),
            commit_sha256=_digest(commit)), payload

    def render_archived_request(self, owner):
        """Explicit read-only audition, never a live request or input token."""
        request, proof, payload = self._source(owner, archival=True)
        return render_payload(payload), dict(proof, classification='ARCHIVED native request audition; no guest execution/input',
            request_write_ordinal=request['write_ordinal'])

    def observe_start(self, owner, *, catalog_stop=None, game=None):
        """Call after the actual native MCU1 commit hook, never on discovery."""
        if self._regs(15) != START_COMMIT or self._regs(13) != FRAME_SP or self._u32(0x40006594) != MED_TCB:
            raise ValueError('Live audio start must be observed at the actual MED request commit')
        request, proof, payload = self._source(owner, catalog_stop=catalog_stop, game=game)
        if request['write_ordinal'] <= self._last_ordinal:
            raise ValueError('A retained or repeated native request cannot replay host sound')
        if sha256(self._ordinary(FRAME_SP, 0x60)).hexdigest() != request['frame_sha256']:
            raise ValueError('Actual native audio request frame changed')
        tick = self._clock()
        if type(tick) is not int or tick < owner['native_request_commit']['device_tick']:
            raise ValueError('Actual audio observation clock regressed')
        row = dict(event='start', ordinal=request['write_ordinal'], device_tick=tick,
            **proof, rendering_pending=True, host_submitted=False)
        self._last_ordinal = request['write_ordinal']
        self._active = dict(ordinal=self._last_ordinal, request_sha256=proof['request_sha256'], device_tick=tick)
        self._pending.append(('start', deepcopy(self._active), payload, row))
        self._pending[:] = self._pending[-MAX_HISTORY:]
        self._history.append(row)
        self._history[:] = self._history[-MAX_HISTORY:]
        return deepcopy(row)

    def observe_stop(self, owner):
        """Observe the native stop STRB commit; never execute its callback."""
        request = owner.get('request') if isinstance(owner, dict) else None
        player = self._regs(4)
        if not (_matches(request, dict(address=player+1, width=1, value=1, pc=STOP_PC))
            and type(request.get('commit_device_tick')) is int and type(request.get('store_device_tick')) is int
            and request['store_device_tick'] <= request['commit_device_tick'] == self._clock()
            and isinstance(request.get('parents'), dict)
            and type(request.get('source')) is str and request['source'].startswith('continuously-observed-')
            and (self._active is None or self._active['device_tick'] <= request['store_device_tick'])):
            raise ValueError('Live audio stop lacks continuously observed native stop-store history')
        if self._regs(15) != STOP_COMMIT or self._ordinary(player, 2) != b'\x03\x01':
            raise ValueError('Live audio stop must be the actual playing-stop commit')
        row = dict(event='stop', request_sha256=_digest(request), device_tick=self._clock(),
            active_request_sha256=None if self._active is None else self._active['request_sha256'])
        self._active = None
        self._pending.append(('stop', None, None, row))
        self._pending[:] = self._pending[-MAX_HISTORY:]
        self._history.append(row)
        self._history[:] = self._history[-MAX_HISTORY:]
        return deepcopy(row)

    def stop_host(self):
        self._pending.clear()
        self._active = None
        self._stop_output()

    def _stop_output(self):
        self._presented = False
        if self._output is not None:
            try: self._output.stop(CHANNEL)
            except Exception as error:
                self._errors.append(str(error)); self._errors[:] = self._errors[-16:]

    def service(self):
        """Decode/render and perform host I/O outside every CPU callback."""
        pending, self._pending = self._pending, []
        for kind, token, payload, row in pending:
            if kind == 'stop':
                self._stop_output()
                continue
            row['rendering_pending'] = False
            if self._active != token:
                row['presentation_cancelled'] = 'native stop/replacement preceded host service'
                continue
            if self._presented:
                # Retire the old channel even when the new score takes time
                # to decode or cannot be rendered.
                self._stop_output()
            try:
                if self._last_render is not None and self._last_render[0] == payload:
                    _, rendered, metadata = self._last_render
                    self._render_cache_hits += 1
                else:
                    rendered = render_payload(payload)
                    metadata = rendered.snapshot()
                    self._last_render = payload, rendered, metadata
                row['rendered'] = metadata.copy()
                if self._output is not None:
                    self._presented = self._output.firmware_pcm_clip(rendered.pcm, rendered.sample_rate,
                        channel=CHANNEL, level=1.0) is True
                    row['host_submitted'] = self._presented
            except Exception as error:
                row['host_error'] = str(error)
                self._errors.append(str(error)); self._errors[:] = self._errors[-16:]
        if self._output is not None and callable(getattr(self._output, 'service', None)):
            try: self._output.service()
            except Exception as error:
                self._errors.append(str(error)); self._errors[:] = self._errors[-16:]

    def snapshot(self):
        return dict(classification='HOST PRESENTATION ONLY: verified native MIDI source with approximate voices',
            last_observed_request_ordinal=self._last_ordinal, active=deepcopy(self._active),
            history=deepcopy(self._history), errors=list(self._errors), pending_host_actions=len(self._pending),
            render_cache_hits=self._render_cache_hits,
            guest_values_writes_irqs_callbacks_clocks='none; host output never grants guest credit',
            hardware_dsp_samples_timbres_timing='UNKNOWN; MIDI rendering is an explicit host approximation')


def _record_error(entry, error, *, notify=True):
    text = str(error)
    entry['errors'].append(text); entry['errors'][:] = entry['errors'][-16:]
    if notify:
        entry['notices'].append(text); entry['notices'][:] = entry['notices'][-16:]


def configure_host(machine, config=None):
    """Host-only attachment. Loading/configuring never plays a retained request."""
    if config is not None and type(config) is not dict:
        raise ValueError('OT208 host audio settings must be a dictionary')
    close_host(machine)
    if getattr(getattr(machine, 'profile', None), 'variant', None) != 'alnl1-unlocked': return
    if not hasattr(getattr(machine, 'firmware', None), 'data'): return
    from phoneemu.audio import HostAudio
    import uuid
    options = dict({'buffer_frames': 256, **(config or {})}, keyclick_fallback=False)
    default_root = user_data_root() / 'ot208'
    output = Path(options.pop('output_directory', getattr(machine, 'output', default_root)))/'audio'/uuid.uuid4().hex[:12]
    sink = HostAudio(options, machine.trace, output)
    bridge = NativeAudioBridge(machine.firmware.data, memory_read=machine.diagnostic_memory_read,
        registers=machine.cpu.reg, device_clock=machine.device_clock, output=sink)
    # Suppress old presentation on attach/load. This is no guest request age,
    # budget, status or native-history reconstruction.
    bridge._last_ordinal = machine.board.sherif.counts['writes']
    _HOST[machine] = dict(bridge=bridge, output=sink, config=options, errors=[], notices=[], reported=0, backend_reported=0)


def observe_native_start(machine, owner):
    entry = _host_entry(machine)
    if entry is None: return
    try:
        state = owner.snapshot()
        request, commit = state.get('request'), state.get('native_request_commit')
        if (not isinstance(request, dict) or not isinstance(commit, dict)
            or commit.get('device_tick') != machine.device_clock()
            or request.get('write_ordinal') != machine.board.sherif.counts['writes']): return
        from .game_midi_request import idle_descriptor
        fresh = owner is machine.virtual_keytone_epoch
        stop = machine.virtual_wt_stop_cycle.snapshot() if fresh else None
        game = idle_descriptor(machine.native_audio_programming_epoch.snapshot()) if fresh else None
        entry['bridge'].observe_start(state, catalog_stop=stop, game=game)
    except Exception as error: _record_error(entry, error, notify=False)


def observe_native_stop(machine, owner):
    entry = _host_entry(machine)
    if entry is None: return
    try:
        state = owner.snapshot()
        request = state.get('request')
        if not isinstance(request, dict) or request.get('commit_device_tick') != machine.device_clock(): return
        entry['bridge'].observe_stop(state)
    except Exception as error: _record_error(entry, error, notify=False)


def service_host(machine):
    entry = _host_entry(machine)
    if entry is None: return
    try: entry['bridge'].service()
    except Exception as error: _record_error(entry, error)
    errors = entry['bridge']._errors
    for error in errors[entry['reported']:]: _record_error(entry, error)
    entry['reported'] = len(errors)
    failures = list(entry['output'].errors)
    for row in failures[entry['backend_reported']:]: _record_error(entry, row.get('reason', str(row)))
    entry['backend_reported'] = len(failures)


def stop_host(machine):
    entry = _host_entry(machine)
    if entry is not None: entry['bridge'].stop_host()


def close_host(machine):
    try: entry = _HOST.pop(machine, None)
    except TypeError: return
    if entry is not None:
        entry['bridge'].stop_host()
        try: entry['output'].close()
        except Exception: pass  # Presentation cleanup cannot change a guest result.


def take_host_notice(machine):
    entry = _host_entry(machine)
    return entry['notices'].pop(0) if entry is not None and entry['notices'] else None


def host_settings(machine):
    entry = _host_entry(machine)
    return {} if entry is None else dict(entry['output'].config)


def set_volume(machine, value):
    import math
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Host audio volume must be finite from zero through one')
    entry = _host_entry(machine)
    if entry is not None:
        entry['bridge'].stop_host()
        entry['output'].config['volume'] = float(value)


def set_muted(machine, value):
    if type(value) is not bool: raise ValueError('Host audio mute must be boolean')
    entry = _host_entry(machine)
    if entry is not None:
        entry['bridge'].stop_host()
        entry['output'].config['enabled'] = not value


def host_snapshot(machine):
    entry = _host_entry(machine)
    return None if entry is None else dict(bridge=entry['bridge'].snapshot(),
        output=entry['output'].snapshot(), errors=list(entry['errors']))


def main(argv=None):
    """Explicit archive audition and WAV capture, without guest execution."""
    import argparse
    import time
    from phoneemu.audio import HostAudio
    from phoneemu.savestates import load_state
    from .machine import OT208Machine
    from .profile import load_profile
    parser = argparse.ArgumentParser(description=f'{APP_NAME} auditions verified archived OT-208 MIDI on the host')
    parser.add_argument('--firmware', required=True)
    parser.add_argument('--state', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--profile', default='profiles/ot208-unlocked.toml')
    parser.add_argument('--playback', action='store_true')
    args = parser.parse_args(argv)
    if args.output.exists(): raise ValueError('Audio audition requires a new output directory')
    machine = load_state(OT208Machine(args.firmware, load_profile(args.profile)), args.state)
    clocks = machine.instruction_clock(), machine.device_clock()
    bridge = NativeAudioBridge(machine.firmware.data, memory_read=machine.diagnostic_memory_read,
        registers=machine.cpu.reg, device_clock=machine.device_clock)
    rendered, proof = bridge.render_archived_request(machine.virtual_keytone_cycle.snapshot())
    args.output.mkdir(parents=True)
    sink = HostAudio(dict(playback=args.playback, wav_dump=True, keyclick_fallback=False), lambda *a, **k: None, args.output)
    try:
        accepted = sink.firmware_pcm_clip(rendered.pcm, rendered.sample_rate, channel=CHANNEL)
        deadline = time.monotonic()+rendered.duration_us/1_000_000+5
        if args.playback and CHANNEL in sink.channels:
            channel, sound = sink.channels[CHANNEL]
            while channel.get_busy() and channel.get_sound() is sound:
                sink.service()
                if time.monotonic() > deadline: raise ValueError('Host audition did not finish within its bounded clip duration')
                time.sleep(.01)
        output_state = sink.snapshot()
        if sink.errors or not accepted: raise ValueError('Host output refused the archived MIDI audition')
    finally: sink.close()
    if clocks != (machine.instruction_clock(), machine.device_clock()):
        raise ValueError('Archive audition unexpectedly changed guest clocks')
    report = dict(classification='EXPLICIT ARCHIVE AUDITION, no guest execution, no DSP input/completion',
        archive_sha256=sha256(Path(args.state).read_bytes()).hexdigest(), clocks=clocks,
        source=proof, rendered=rendered.snapshot(), host=output_state,
        wav_sha256=sha256((args.output/'audio.wav').read_bytes()).hexdigest())
    (args.output/'audio-evidence.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(dict(output=str(args.output), source=proof['payload_sha256'], pcm=rendered.snapshot(), guest_executed=False)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
