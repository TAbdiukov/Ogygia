"""Scoped SMAF synthesis device with the original guest sequence lifecycle.

The native parser, sequence handle, repeats, notifications and freeing still run
in firmware. Only a validated composer score's synthesizer operations are owned
by this adapter. Missing track pointers are neither filled nor made readable.
"""
from collections import Counter, deque
from hashlib import sha256

from unicorn import UC_HOOK_CODE, UcError

from phoneemu.audio.smaf_score import decode_smaf_score
from .timing import _tick_rate
from .trace import Trap


class NativeScoreDevice:
    START_OFFSET = 0x209D70
    PREPARE_OFFSET = 0x210E80
    PLAY_OFFSET = 0x2110D4
    STOP_OFFSET = 0x211170
    REFILL_OFFSET = 0x21165C
    FREE_OFFSET = 0x210E20
    COMPLETE_OFFSET = 0x210296
    MEDIA = 0x08160314
    SEQUENCE = 0x08160340
    CONTEXT = 0x0816093C
    TRACK_BASE = 0x0815FF9C
    CURRENT_CHANNEL = 0x08016DBC
    CHANNEL = 4
    CHANNEL_ADDRESS = 0x080E3BF0 + 616 * 4
    SIGNATURES = {
        0x209D70: 'f0b582b0141c0d1c1f1c079e03f074f9',
        0x209FE2: '00950398029a019b211cfff7c0fe002807d0',
        0x50D34: '00200123391c0094b9f118f8002807d0',
        0x210E80: 'f1b58ab00a9e9048746806600025fcf7',
        0x2110D4: 'f0b5051c41680020234a012601300006',
        0x211170: 'b0b5071c79680020cc1d193421790025',
        0x21165C: 'f0b582b045680c1cef1d193738790028',
        0x210E20: '90b50027041cfdf77dfa012801d00228',
        0x210296: 'b0b50024e443002803d1201cb0bc08bc',
        0x21006C: '00f008ffb0420bd0',
        0x210106: '00f0e5ffa04203d1',
        0x210172: '00f0fdffa84201d1',
        0x2102C2: '01f0cbf9a0420cd0',
        0x21000E: '00f007ffa84201d1',
    }
    CALLERS = {
        PREPARE_OFFSET: 0x210070,
        PLAY_OFFSET: 0x21010A,
        STOP_OFFSET: 0x210176,
        REFILL_OFFSET: 0x2102C6,
        FREE_OFFSET: 0x210012,
    }

    def __init__(self, machine, audio):
        self.machine, self.cpu, self.audio = machine, machine.cpu, audio
        self.enabled = machine.config.get('audio', {}).get('smaf_scores', True)
        memory = machine.config['memory']
        self.sentinel = memory['hle_base'] + memory['hle_size'] - 28
        if not memory['hle_base'] <= self.sentinel < memory['hle_base'] + memory['hle_size']:
            raise ValueError('Score completion sentinel lies outside HLE aperture')
        self.active = self.playing = self.candidate = self.owned = None
        self._saved_context = None
        self.counts = Counter()
        self.recent = deque(maxlen=24)
        self.hooks = []
        for offset in self.CALLERS:
            address = machine.code_base + offset
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._device_hook,
                                                 begin=address, end=address))
        self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                                             begin=self.sentinel, end=self.sentinel))

    def _record(self, event, **fields):
        row = dict(event=event, tick=self.machine.virtual_ticks, **fields)
        self.counts[event] += 1
        self.recent.append(row)
        self.machine.trace('audio', 'score_device_' + event, **{k: v for k, v in row.items() if k != 'event'})

    def _word(self, address):
        return int.from_bytes(self.machine.read(address, 4), 'little')

    def _verify_code(self):
        for offset, expected in self.SIGNATURES.items():
            expected = bytes.fromhex(expected)
            if self.machine.read(self.machine.code_base + offset, len(expected)) != expected:
                raise ValueError(f'score instructions differ at offset {offset:#x}')

    @staticmethod
    def _sequence_extents(blob):
        """Locate each accepted Mtsq in the blob for native parser validation."""
        tracks = {}
        at = 8
        while at < len(blob) - 2:
            tag, size = blob[at:at + 4], int.from_bytes(blob[at + 4:at + 8], 'big')
            end = at + 8 + size
            if tag[:3] == b'MTR':
                sub = at + 14
                while sub < end:
                    length = int.from_bytes(blob[sub + 4:sub + 8], 'big')
                    if blob[sub:sub + 4] == b'Mtsq':
                        tracks[tag[3]] = (sub + 8, length)
                    sub += 8 + length
            at = end
        return tracks

    def observe_asset(self, format_id, pointer, length, repeat, channel, level, blob):
        """Accept a validated native request, without playing or claiming success."""
        self.candidate = None
        if not self.enabled:
            return False
        m, cpu = self.machine, self.cpu
        try:
            if cpu.reg(15) != m.code_base + self.START_OFFSET or not cpu.cpsr & 0x20:
                raise ValueError('not a Thumb native asset start')
            self._verify_code()
            info = m.callbacks._safe_context() if m.callbacks else None
            if not info or info['logical_id'] != 8:
                raise ValueError('not native audio task eight')
            if channel != self.CHANNEL or m.read(self.CURRENT_CHANNEL, 1) != b'\x04':
                raise ValueError('not native channel four')
            if (format_id, pointer, length, repeat) != tuple(cpu.reg(i) for i in range(4)):
                raise ValueError('observer arguments differ from native arguments')
            if (not 18 <= length <= 65535 or len(blob) != length
                    or pointer > 0xffffffff - length or not 0 <= repeat <= 255
                    or not 0 <= level <= 100 or self._word(cpu.reg(13)) != level):
                raise ValueError('unbounded native score arguments')
            # New native starts reset/reuse the one score engine. A rejected new
            # request cannot inherit ownership of an earlier parsed sequence.
            self._cancel('superseded')
            if format_id == 0:
                if (cpu.reg(14) != ((m.code_base + 0x50D40) | 1)
                        or pointer != 0x08007FE8 or length not in (188, 190) or repeat != 1):
                    raise ValueError('outside native composer note preview')
            elif format_id == 3:
                if cpu.reg(14) != ((m.code_base + 0x209FF0) | 1):
                    raise ValueError('outside native converted resource start')
                descriptor = m.read(self.CHANNEL_ADDRESS, 64)
                resource = int.from_bytes(descriptor[56:60], 'little')
                if (descriptor[:2] != b'\x01\x02' or not descriptor[6] & 1
                        or descriptor[12] != repeat or resource < 0x08000000
                        or resource > 0xffffffff - 28):
                    raise ValueError('converted resource descriptor differs')
                if (m.read(resource + 20, 1) != b'\x03'
                        or self._word(0x08016DB0) != pointer
                        or self._word(0x08016DB4) != length
                        or m.read(0x08016DE5, 1) != b'\x01'):
                    raise ValueError('native conversion result differs')
            else:
                raise ValueError('not a composer score format')
            if m.read(pointer, length) != blob:
                raise ValueError('asset bytes differ from guest memory')
            score = decode_smaf_score(blob)
            tracks = self._sequence_extents(blob)
            if set(tracks) != {track.track for track in score.tracks}:
                raise ValueError('score track identity mismatch')
            self.candidate = dict(format_id=format_id, pointer=pointer, length=length,
                                  repeat=repeat, channel=channel, level=level, score=score,
                                  tracks=tracks, digest=sha256(blob).hexdigest())
            self._record('accepted', format_id=format_id, pointer=pointer, length=length,
                         repeat=repeat, duration_ms=score.duration_ms, tracks=sorted(tracks))
            return True
        except (ValueError, UcError) as error:
            self._record('outside_policy', reason=str(error), format_id=format_id)
            return False

    def _cancel(self, reason):
        if self.owned is not None or self.playing is not None:
            self.audio.stop(self.CHANNEL)
            self._record('cancelled', reason=reason)
        self.owned = self.playing = None

    def _validate_media(self, candidate):
        m = self.machine
        if self._word(self.SEQUENCE) != self.MEDIA or self._word(self.SEQUENCE + 4) != 1:
            raise ValueError('native sequence does not own the parsed media')
        if self._word(self.SEQUENCE + 8) != self.CONTEXT:
            raise ValueError('native sequence context differs')
        if (self._word(self.CONTEXT), self._word(self.CONTEXT + 4)) != (self.SEQUENCE, self.MEDIA):
            raise ValueError('native context ownership differs')
        if self._word(self.SEQUENCE + 24) != ((m.code_base + 0x209956) | 1):
            raise ValueError('native completion callback differs')
        mask = sum(1 << (track - 1) for track in candidate['tracks'])
        if m.read(self.MEDIA + 36, 2) != bytes((mask, 0)) or m.read(self.MEDIA + 40, 1) != b'\x01':
            raise ValueError('native media mask or kind differs')
        for track, (offset, length) in candidate['tracks'].items():
            address = self.TRACK_BASE + track * 64
            if self._word(self.MEDIA + 4 * track) != address:
                raise ValueError('native active track pointer differs')
            if (self._word(address + 24), self._word(address + 28)) != (candidate['pointer'] + offset, length):
                raise ValueError('native sequence extent differs')
        if sha256(m.read(candidate['pointer'], candidate['length'])).hexdigest() != candidate['digest']:
            raise ValueError('owned score bytes changed')
        return mask

    def _device_hook(self, uc, address, size, user):
        offset = address - self.machine.code_base
        candidate = self.candidate if offset == self.PREPARE_OFFSET else self.owned
        if not self.enabled or candidate is None:
            return
        try:
            self._verify_code()
            if (not self.cpu.cpsr & 0x20 or self.cpu.reg(0) != self.CONTEXT
                    or self.cpu.reg(14) != ((self.machine.code_base + self.CALLERS[offset]) | 1)):
                raise ValueError('unrecognized native synthesizer call')
            mask = self._validate_media(candidate)
            state = self.machine.read(self.SEQUENCE + 12, 2)
            if offset == self.PREPARE_OFFSET:
                if state != b'\x00\x00':
                    raise ValueError('prepare without a newly opened native sequence')
                self.owned, self.candidate = candidate, None
                self.machine.write(self.CONTEXT + 8, b'\x00')
                self._record('prepared', tracks=sorted(candidate['tracks']))
            elif offset == self.PLAY_OFFSET:
                if state != b'\x02\x01':
                    raise ValueError('start without native playing state')
                self.machine.write(self.CONTEXT + 8, bytes((mask,)))
                self.machine.write(0x08016ECC, b'\x01')
                rate = _tick_rate(self.machine.config['timer']['tick_hz'])
                numerator = candidate['score'].duration_ms * rate.numerator
                denominator = 1000 * rate.denominator
                ticks = max(1, (numerator + denominator - 1) // denominator)
                self.audio.firmware_score(candidate['score'], channel=self.CHANNEL, level=candidate['level'] / 100)
                adjustment = 0
                clock = self.machine.host_clock
                if self.machine.timing_mode == 'realtime' and clock is not None and clock.armed:
                    # Rendering and mixer startup consume host time while guest
                    # ticks stand still. Observe that time without consuming the
                    # timer's next delta, including prior deterministic offsets.
                    now = clock.clock_ns()
                    if type(now) is not int:
                        raise ValueError('clock_ns must return integer nanoseconds')
                    elapsed = max(now, clock.high_water_ns) - clock.anchor_ns
                    live_ticks = (elapsed * clock.rate_numerator + clock.tick_denominator - 1) // clock.tick_denominator
                    # Round upward so the fractional current tick cannot trim
                    # the audible tail when completion reaches a safe point.
                    adjustment = max(0, live_ticks - clock.emitted_ticks)
                started_tick = self.machine.virtual_ticks + adjustment
                self.playing = dict(deadline_tick=started_tick + ticks,
                                    started_tick=started_tick, duration_ticks=ticks,
                                    duration_ms=candidate['score'].duration_ms,
                                    host_start_adjustment_ticks=adjustment)
                self._record('started', **self.playing, repeat=self._word(self.SEQUENCE + 16))
            elif offset == self.STOP_OFFSET:
                if state[0] != 2:
                    raise ValueError('stop outside native playing state')
                self.machine.write(self.CONTEXT + 8, b'\x00')
                self.audio.stop(self.CHANNEL)
                self.playing = None
                self._record('stopped')
            elif offset == self.REFILL_OFFSET:
                if (state != b'\x01\x00' or self.cpu.reg(1) != 0
                        or self.active is None):
                    raise ValueError('refill outside original completion callback')
                self.machine.write(self.CONTEXT + 8, b'\x00')
                self.playing = None
                self._record('rewound')
            elif offset == self.FREE_OFFSET:
                if state[0] not in (0, 1):
                    raise ValueError('free while native sequence is still playing')
                self._cancel('native_close')
                self.candidate = None
                # The original free releases channels and clears all context
                # fields; observing this boundary never skips its instructions.
                return
            self.cpu.return_call(0)
        except (ValueError, UcError) as error:
            self._record('contract_rejected', offset=offset, reason=str(error))

    @property
    def pending_completion(self):
        return (self.playing is not None and self.active is None
                and self.machine.virtual_ticks >= self.playing['deadline_tick'])

    def maybe_start(self):
        """Borrow a safe guest context to deliver the original end-of-media call."""
        if not self.enabled or not self.pending_completion or self.owned is None:
            return False
        info = self.machine.callbacks._safe_context() if self.machine.callbacks else None
        if info is None:
            return False
        try:
            self._verify_code()
            self._validate_media(self.owned)
            if self.machine.read(self.SEQUENCE + 12, 2) != b'\x02\x01':
                raise ValueError('completion without native playing sequence')
        except (ValueError, UcError) as error:
            self._record('contract_rejected', offset=self.COMPLETE_OFFSET, reason=str(error))
            self._cancel('native_state_changed')
            return False
        saved_cpu = self.cpu.snapshot()
        self._saved_context = self.cpu.save()
        self.active = dict(origin_tcb=info['tcb'], origin_task=info['logical_id'],
                           origin_sp=self.cpu.reg(13), saved_cpu=saved_cpu,
                           sequence=self.SEQUENCE, completed_mask=1)
        self.cpu.set_reg(0, self.SEQUENCE)
        self.cpu.set_reg(1, 1)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch((self.machine.code_base + self.COMPLETE_OFFSET) | 1)
        self._record('completion_started', task=info['logical_id'])
        return True

    def _returned_hook(self, uc, address, size, user):
        self.machine.pending = (('score_return', self.SEQUENCE) if self.active is not None
                                else ('trap', 'Unexpected score completion sentinel'))
        uc.emu_stop()

    def on_return(self):
        if self.cpu.reg(15) != self.sentinel or self.active is None or self._saved_context is None:
            raise Trap('Score completion return without its sentinel and saved context')
        info, work = self.machine.native.current(), self.active
        if info is None or info['tcb'] != work['origin_tcb'] or self.cpu.reg(13) != work['origin_sp']:
            raise Trap('Score completion returned on a different task or stack; context retained')
        result = self.cpu.reg(0)
        self.cpu.restore(self._saved_context)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('Score completion CPU context restoration failed')
        self.active = self._saved_context = None
        self._record('completion_returned', result=result)
        return work

    def snapshot(self):
        def brief(value):
            return None if value is None else {k: v for k, v in value.items() if k not in ('score', 'tracks')}
        return dict(enabled=self.enabled, active=self.active, playing=self.playing,
                    candidate=brief(self.candidate), owned=brief(self.owned),
                    counts=dict(self.counts), recent=list(self.recent), sentinel=self.sentinel,
                    mechanism='validated composer score synthesis; original parse, repeat, notification and free')

    def close(self):
        self._cancel('host_close')
        self.candidate = None
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
