"""W5200 sound-device adapter and compatibility audio facade.

The shared host sink owns PCM/mixer/capture; this model owns native channel
commands, start policy and Composer preparation/completion. This remains the
existing bounded device approximation, not a complete Yamaha MMIO synthesizer.
"""
from phoneemu.audio import HostAudio as PCMSink
from phoneemu.audio import DEFAULT_AUDIO as DEFAULT_HOST_AUDIO

DEFAULT_AUDIO = {**DEFAULT_HOST_AUDIO, 'smaf_scores': True}


class W5200SoundAdapter:
    """Attach W5200-native sound protocols to an independently supplied sink."""

    def __init__(self, machine, sink):
        self.machine, self.sink = machine, sink
        self._hooks = []
        self.start_policy = None
        self.score_device = None
        self.closed = False
        self._attach()

    def firmware_request(self, channel, mask, *, format_id=None, data_pointer=None):
        """Observe sub_5515C/sub_48B84 commands without changing guest state."""
        row = dict(channel=channel, mask=mask, format_id=format_id, data_pointer=data_pointer)
        self.sink.counts['firmware_requests'] += 1
        self.sink.trace('audio', 'firmware_request', **row)
        if mask & 2:
            self.sink.stop(channel)
        if mask & 1:
            self.sink.counts['firmware_starts'] += 1
            self.sink.trace('audio', 'firmware_start_pending_decode', **row)
        if mask & ~3:
            self.sink.counts['undecoded_requests'] += 1
            self.sink.trace('audio', 'firmware_command_unsupported', **row)
        # Deliberately no success code for an HLE caller: this is an observer.

    def _attach(self):
        """Attach output observers and the separate scoped device-failure policy."""
        from unicorn import UC_HOOK_CODE
        from .score_device import NativeScoreDevice
        machine, sink = self.machine, self.sink
        self.score_device = NativeScoreDevice(machine, sink)
        def command(uc, address, size, user):
            try:
                channel = machine.cpu.reg(0)
                if not 0 <= channel < 12:
                    return
                offset = address - machine.code_base
                state = machine.read(0x080E3BF0 + channel * 616, 64)
                mask = machine.cpu.reg(1) if offset == 0x5515C else 1
                pointer = int.from_bytes(state[56:60], 'little') if offset == 0x5515C else machine.cpu.reg(1)
                self.firmware_request(channel, mask, format_id=state[1], data_pointer=pointer)
            except Exception as error:
                sink._error('firmware_request_observation', error)
        def asset(uc, address, size, user):
            try:
                format_id, pointer, length, repeat = [machine.cpu.reg(index) for index in range(4)]
                channel = machine.read(0x08016DBC, 1)[0]
                level = int.from_bytes(machine.read(machine.cpu.reg(13), 4), 'little')
                sink.trace('audio', 'firmware_asset', format_id=format_id, pointer=pointer,
                           length=length, channel=channel, firmware_volume=level, repeat=repeat)
                if not 0 < length <= 65535 or not 0 <= channel < 12:
                    raise ValueError('Unsupported firmware audio asset bounds')
                blob = machine.read(pointer, length)
                if blob[:4] != b'MMMD':
                    raise ValueError('Firmware audio format is not a supported SMAF wave')
                if not 0 <= level <= 100:
                    raise ValueError('Firmware channel volume is outside the observed 0..100 range')
                if self.score_device.observe_asset(format_id, pointer, length, repeat,
                                                    channel, level, blob):
                    return
                sink.firmware_smaf(blob, channel=channel, level=level / 100)
            except Exception as error:
                sink.counts['unsupported_assets'] += 1
                sink.trace('audio', 'firmware_asset_unsupported', reason=str(error))
        for offset, callback in [(0x5515C, command), (0x48B84, command),
                                 (0x48BD0, command), (0x209D70, asset)]:
            address = machine.code_base + offset
            self._hooks.append(machine.uc.hook_add(UC_HOOK_CODE, callback, begin=address, end=address))
        from .audio_policy import AudioStartPolicy
        self.start_policy = AudioStartPolicy(machine)
        sink.trace('audio', 'firmware_observer_attached',
                   file_offsets=[0x5515C, 0x48B84, 0x48BD0, 0x209D70])

    def snapshot(self):
        return dict(start_policy=self.start_policy.snapshot() if self.start_policy else None,
                    score_device=self.score_device.snapshot() if self.score_device else None)

    def close(self):
        if self.closed:
            return
        if self.score_device is not None:
            self.score_device.close()
        if self.start_policy is not None:
            self.start_policy.close()
        for handle in self._hooks:
            self.machine.uc.hook_del(handle)
        self._hooks.clear()
        self.closed = True


class W5200Audio(PCMSink):
    """W5200 session audio with explicit model adapter selection.

    The inherited output implementation has no knowledge of this adapter.
    Existing clients can still use attach(machine), score_device, start_policy
    and firmware_request; another handset can directly use phoneemu.audio.
    """

    def __init__(self, config, trace, output, *, adapter_factory=W5200SoundAdapter):
        source = config.get('audio', config)
        super().__init__({**DEFAULT_AUDIO, **source}, trace, output)
        self.adapter_factory = adapter_factory
        self.adapter = None

    def attach(self, machine):
        if self.adapter is not None:
            raise ValueError('Audio observer is already attached')
        self.adapter = self.adapter_factory(machine, self)

    @property
    def score_device(self):
        return self.adapter.score_device if self.adapter is not None else None

    @property
    def start_policy(self):
        return self.adapter.start_policy if self.adapter is not None else None

    def firmware_request(self, channel, mask, *, format_id=None, data_pointer=None):
        # Legacy observer calls are useful before a machine is attached too.
        W5200SoundAdapter.firmware_request(
            self.adapter if self.adapter is not None else _UnattachedObserver(self),
            channel, mask, format_id=format_id, data_pointer=data_pointer)

    def key(self, code, action):
        # W5200 codes 250+ are accessory transitions, not physical phone keys.
        if isinstance(code, int) and 250 <= code <= 65535 and action in (0, 1):
            if not action:
                self.pressed.discard(code)
            elif code in self.pressed:
                self.counts['repeat_ignored'] += 1
            else:
                self.pressed.add(code)
            return False
        return super().key(code, action)

    def firmware_score(self, score, *, channel=4, level=1.0):
        return super().firmware_score(score, channel=channel, level=level)

    def snapshot(self):
        state = super().snapshot()
        state.update(self.adapter.snapshot() if self.adapter is not None else
                     dict(start_policy=None, score_device=None))
        state['firmware_decoder'] = ('SMAF/Yamaha ADPCM waves and bounded composer '
                                     'HPS scores with approximate voices')
        return state

    def close(self):
        if self.closed:
            return
        if self.adapter is not None:
            self.adapter.close()
        super().close()


class _UnattachedObserver:
    def __init__(self, sink):
        self.sink = sink
