"""Explicit OT-only diagnostic HLE: decline requests before native ownership.

The original driver error blocks perform returns and owned-buffer cleanup.
No mailbox response, completion, resource byte or DSP ownership is fabricated.
The original startup and image-bound SEQ requests retain their native route;
unproved formats still take the logged original error path.
"""
from collections import OrderedDict
from hashlib import sha256
import json
import os
from pathlib import Path

from phoneemu.errors import Trap
from .display_views import VOICE_MEMO_VIEW, native_view_id
from .factory_resources import EXPECTED_SHA256
from .text_targets import BOUND_ROOT, _ram


class SoundDiagnostics:
    KEY_PC, KEY_ERROR = 0x03C02D90, 0x03C02D94
    TONE_PC, TONE_ERROR = 0x03C05816, 0x03C0581C
    STREAM_PC, STREAM_ERROR = 0x03C05934, 0x03C05952
    ARRAY_PC, ARRAY_ERROR = 0x03C058AC, 0x03C058AE
    VOLUME_PC, VOLUME_ERROR = 0x03C05A12, 0x03C05A16
    RECORD_PC, RECORD_ERROR = 0x03DD51F6, 0x03DD54E6
    KEY_CALLERS = (0x03C0A543, 0x03C0A8AD, 0x03C0A993)
    TONE_CALLERS = (0x03C05873, 0x03D19A07)
    STREAM_CALLER = 0x03D19AA5
    ARRAY_CALLER, VOLUME_CALLER = 0x03D19B0B, 0x03D19CB9
    RECORD_CALLER = 0x03D89DF3
    STARTUP_FILE = 0x90A3A307
    MAX_LOG_BYTES, LOG_BACKUPS, MAX_REPEAT_KEYS = 1024 * 1024, 4, 256
    RANGES = (
        (0x03C02D8C, 0x03C02DBE), (0x03C03010, 0x03C0301C),
        (0x03C0580E, 0x03C05874), (0x03C0592E, 0x03C05988),
        (0x03C05896, 0x03C05904), (0x03C05A0A, 0x03C05A54),
        (0x03C05AD0, 0x03C05B08),
        (0x03C0A524, 0x03C0A548), (0x03C0A898, 0x03C0A8B4),
        (0x03C0A97C, 0x03C0A9A0), (0x03D199DC, 0x03D19ACE),
        (0x03D19AD2, 0x03D19B34), (0x03D19C94, 0x03D19CD8),
        (0x03D89D36, 0x03D89E18), (0x03DD51DA, 0x03DD550C),
        # Original startup file identity and its original score remain checked.
        (0x03B3DE30, 0x03B3DE70), (0x03B3DF68, 0x03B3DFA0),
        (0x03AFB644, 0x03AFB710), (0x03AFB710, 0x03AFB750),
        (0x03AFB880, 0x03AFB906),
    )

    def __init__(self, machine):
        self.machine = machine
        fallback = machine.factory_fallback
        if (fallback is None or not fallback.active
                or machine.firmware.sha256 != EXPECTED_SHA256
                or sha256(machine.firmware.data).hexdigest() != EXPECTED_SHA256):
            raise Trap('OT715 diagnostic sound HLE requires its exact-image active factory profile')
        self.policy = machine.profile.sound_diagnostics
        if type(self.policy) is not bool or not self.policy:
            raise ValueError('OT715 diagnostic sound policy must be enabled explicitly by a boolean profile')
        self.code = [(start, fallback._original(start, end - start)) for start, end in self.RANGES]
        self.log_path = Path(machine.display.output_dir) / 'sound-errors.jsonl'
        self.repeats = OrderedDict()
        self.declined = self.startup_allowed = 0
        self.hooks = [machine._code_hook(callback, pc) for callback, pc in (
            (self.key, self.KEY_PC), (self.tone, self.TONE_PC), (self.stream, self.STREAM_PC),
            (self.array, self.ARRAY_PC), (self.volume, self.VOLUME_PC),
            (self.record, self.RECORD_PC))]

    def validate(self):
        if self.policy is not True or self.machine.profile.sound_diagnostics is not True:
            raise Trap('OT715 diagnostic sound policy differs from its constructed profile')
        if not self.machine.factory_fallback.active:
            raise Trap('OT715 diagnostic sound HLE requires its active factory profile')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 diagnostic sound original code/resource changed at {address:#010x}')

    def _context(self, address, callers, pushed_words, *, local_bytes=0):
        machine, cpu = self.machine, self.machine.cpu
        if cpu.reg(14) not in callers:
            return None  # Unproved callers retain the original strict path.
        self.validate()
        stack = cpu.reg(13)
        frame_size = local_bytes + 4 * pushed_words
        if cpu.cpsr & 0x3F != 0x33 or cpu.reg(15) != address or stack & 3:
            raise Trap('OT715 diagnostic sound requires its original native API prologue/caller')
        current = machine.u32(0x25D4)
        task = next((row for row in machine.tasks if row['tcb'] == current), None)
        if (task is None or machine.u32(current + 0x18) != task['stack_base']
                or machine.u32(current + 0x1C) != task['stack_size']
                or not task['stack_base'] <= stack <= task['stack_base'] + task['stack_size'] - frame_size):
            raise Trap('OT715 diagnostic sound requires its original created task stack')
        if machine.u32(stack + frame_size - 4) != cpu.reg(14):
            raise Trap('OT715 diagnostic sound requires its original native API prologue/caller')
        return task

    def _bytes(self, address, amount):
        if (type(address) is not int or type(amount) is not int or amount < 0
                or not ((0 <= address <= 0x60000 - amount)
                        or (0x03000000 <= address <= 0x04000000 - amount))):
            return None
        try:
            return self.machine.read(address, amount).hex()
        except Exception:
            return None  # Diagnostic metadata is bounded and never dereferenced by the guest.

    def _log(self, kind, task, metadata, *, reason, error, error_pc):
        machine, cpu = self.machine, self.machine.cpu
        key = (kind, cpu.reg(14), json.dumps(metadata, sort_keys=True))
        repeat = self.repeats.pop(key, 0) + 1
        self.repeats[key] = repeat
        if len(self.repeats) > self.MAX_REPEAT_KEYS:
            self.repeats.popitem(last=False)
        stack = cpu.reg(13)
        length = min(128, task['stack_base'] + task['stack_size'] - stack)
        stack_hex = self._bytes(stack, length)
        record = dict(event='sound_request_declined', policy='OT715 explicit diagnostic HLE',
            firmware_sha256=machine.firmware.sha256, reason=reason, kind=kind,
            pc=cpu.reg(15), state='Thumb' if cpu.cpsr & 0x20 else 'ARM', mode=cpu.cpsr & 31,
            guest_ticks=machine.time, guest_seconds=machine.time * 3 / 5200,
            frame_events=machine.frame_timer.frame_events, task=dict(task),
            lr=cpu.reg(14), sp=stack, cpsr=cpu.cpsr,
            registers=[cpu.reg(index) for index in range(16)], request=metadata,
            caller_stack_hex=stack_hex,
            caller_stack_words=([int.from_bytes(bytes.fromhex(stack_hex)[offset:offset + 4], 'little')
                                 for offset in range(0, length - 3, 4)] if stack_hex is not None else None),
            repeat_count=repeat,
            native_error_status=error, native_error_pc=error_pc)
        line = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode('utf8')
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if self.log_path.exists() and self.log_path.stat().st_size + len(line) > self.MAX_LOG_BYTES:
            for index in range(self.LOG_BACKUPS, 0, -1):
                source = self.log_path if index == 1 else self.log_path.with_suffix(f'.jsonl.{index - 1}')
                target = self.log_path.with_suffix(f'.jsonl.{index}')
                if source.exists():
                    os.replace(source, target)
        with self.log_path.open('ab') as output:
            output.write(line)
            output.flush()
            os.fsync(output.fileno())
        self.declined += 1

    def _decline(self, kind, task, metadata, reason, error, error_pc):
        # Persist the complete request before selecting the native error path.
        # Failure to retain evidence traps without changing the guest request.
        self._log(kind, task, metadata, reason=reason, error=error, error_pc=error_pc)
        self.machine.cpu.branch(error_pc | 1)

    def key(self, uc, address, size, data):
        task = self._context(address, self.KEY_CALLERS, 4)
        if task is None or self.machine.cpu.reg(0) >= 2:
            return
        if (self.machine.cpu.reg(0) == 1 and self.machine.cpu.reg(14) == 0x03C0A543):
            # The observed alternate physical-key cue retains original190C
            # allocation/packing/stream ownership. Its bounded1709 model is
            # separate from zero1708 and from generated1907 tone selectors.
            return
        self._decline('key_tone', task, dict(selector=self.machine.cpu.reg(0)),
            'Physical key-tone calibration is provisional; decline before event190C allocation',
            0x10003C00, self.KEY_ERROR)

    def tone(self, uc, address, size, data):
        task = self._context(address, self.TONE_CALLERS, 10)
        if task is None:
            return
        cpu = self.machine.cpu
        parameters = dict(selector=cpu.reg(0), r1=cpu.reg(1), r2=cpu.reg(2), r3=cpu.reg(3),
                          mode=self.machine.u32(cpu.reg(13) + 0x28))
        if parameters['selector'] >= 0x58 or parameters['mode'] >= 3:
            return
        self._decline('generated_tone', task, parameters,
            'Generated tone has no evidenced DSP synthesis; decline before event1907 allocation',
            0x10004405, self.TONE_ERROR)

    def stream(self, uc, address, size, data):
        task = self._context(address, (self.STREAM_CALLER,), 4)
        if task is None:
            return
        cpu = self.machine.cpu
        pointer = cpu.reg(4)
        if not 0x03000000 <= pointer <= 0x031FFFF4 or pointer & 3:
            raise Trap('OT715 diagnostic sound requires its native aligned request descriptor')
        descriptor = self.machine.read(pointer, 12)
        source = int.from_bytes(descriptor[:4], 'little')
        kind, format_id = descriptor[4:6]
        if cpu.reg(0) != kind:
            raise Trap('OT715 diagnostic sound native descriptor kind differs from its byte load')
        if (kind >= 2 or format_id >= 3 or (kind == 0 and format_id != 1)
                or not descriptor[7] or not descriptor[10]):
            return  # Invalid descriptors already take this native failure path.
        endpoint = getattr(getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None),
                           'sound_endpoint', None)
        if (kind == 1 and format_id == 1 and source == self.STARTUP_FILE
                and endpoint is not None and not endpoint.started and endpoint.request_id is None):
            self.startup_allowed += 1
            return
        melody = getattr(getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None),
                         'melody_stream', None)
        if kind == 1 and format_id == 1 and melody is not None and melody.admits(descriptor):
            return  # Original file/event/producer path owns the supported SEQ.
        vox = getattr(getattr(getattr(self.machine, 'dsp_mailbox', None), 'guard', None),
                      'vox_stream', None)
        if kind == 1 and format_id == 2 and vox is not None and vox.admits(descriptor):
            return  # Original framed producer owns the evidenced GSM-HR file.
        tone = getattr(self.machine, 'ial_tone', None)
        if kind == 1 and format_id == 0 and tone is not None and tone.admits(descriptor):
            return  # Original ARM IAL interpreter owns oscillator progression.
        metadata = dict(pointer=pointer, descriptor_hex=descriptor.hex(), source=source,
                        source_kind=kind, format_id=format_id,
                        source_evidence=self._source(source, kind))
        self._decline('stream', task, metadata,
            'This stream format is unsupported; decline before event1905 allocation',
            0x10003C00, self.STREAM_ERROR)

    def _source(self, source, kind):
        if kind == 0:
            return dict(address=source, bytes=128, prefix_hex=self._bytes(source, 128))
        # Read-only evidence helper, never a firmware-visible resource adapter.
        # Only this original catalogue/bank layout is understood. Other encoded
        # filenames remain opaque instead of being interpreted as pointers.
        if source >> 16 != 0x90A3 or (source >> 8) & 255 != 0xA3:
            return dict(encoded_file=source, unresolved=True)
        index = source & 255
        if index >= 48:
            return dict(encoded_file=source, unresolved=True)
        for record in range(46):
            pointer = 0x03B3DE50 + 56 * record
            row = self.machine.read(pointer, 56)
            if int.from_bytes(row[8:10], 'little') != source & 0xFFFF:
                continue
            length = int.from_bytes(row[:4], 'little')
            offset = self.machine.u32(0x03AFB64C + 4 * index)
            address = 0x03AFB644 + offset
            amount = min(length, 128)
            return dict(encoded_file=source, catalogue_record=pointer,
                        catalogue_hex=row.hex(), resource_address=address,
                        resource_bytes=length, captured_bytes=amount,
                        prefix_hex=self._bytes(address, amount))
        return dict(encoded_file=source, unresolved=True)

    def array(self, uc, address, size, data):
        task = self._context(address, (self.ARRAY_CALLER,), 10)
        if task is None:
            return
        cpu = self.machine.cpu
        pointer, count, mode = cpu.reg(5), cpu.reg(0), cpu.reg(7)
        if count == 0 or mode >= 3:
            return
        amount = min(count + 1, 128)
        self._decline('generated_array', task,
            dict(pointer=pointer, count=count, mode=mode, byte_argument=cpu.reg(1),
                 captured_bytes=amount, source_prefix_hex=self._bytes(pointer, amount)),
            'Generated tone array has no evidenced DSP synthesis; decline before copying/event1909 allocation',
            0x10004404, self.ARRAY_ERROR)

    def volume(self, uc, address, size, data):
        task = self._context(address, (self.VOLUME_CALLER,), 6)
        if task is None:
            return
        cpu = self.machine.cpu
        values = dict(index=cpu.reg(0), first_level=cpu.reg(1), second_level=cpu.reg(2))
        if values['index'] >= 9 or values['first_level'] > 6 or values['second_level'] > 6:
            return
        # The observed Sounds preview submits event190F(0,6,3). This API
        # only queues a property: C04D42 stores the two levels at EB84+80.
        # The subsequent format1 descriptor has ramp flag zero, so C03B74
        # consumes primary+1 directly instead of using the unknown170F
        # ramp timer. Retain the native allocation, write and consumer; do
        # not turn the levels into guessed DSP gain or force an API result.
        if (values['index'], values['first_level'], values['second_level']) == (0, 6, 3):
            if tuple(cpu.reg(index) for index in (5, 6, 7)) != (0, 6, 3):
                raise Trap('OT715 native preview volume prologue values changed')
            for start, end in ((0x03C05B14, 0x03C05B18),
                               (0x03C46744, 0x03C46754),
                               (0x03C46574, 0x03C4657D),
                               (0x03C04D42, 0x03C04E08)):
                expected = self.machine.factory_fallback._original(start, end - start)
                if self.machine.read(start, end - start) != expected:
                    raise Trap(f'OT715 native preview volume contract changed at {start:#010x}')
            return
        self._decline('volume_ramp', task, values,
            'Volume-ramp factory timing170F is unknown; decline before event190F allocation',
            0x10004402, self.VOLUME_ERROR)

    def record(self, uc, address, size, data):
        task = self._context(address, (self.RECORD_CALLER,), 9, local_bytes=0x154)
        if task is None:
            return
        machine = self.machine
        stack = machine.cpu.reg(13)
        context = machine.u32(BOUND_ROOT + 8)
        if (task['entry'] != 0x03DF07DD or task['handle'] != 7
                or native_view_id(machine) != VOICE_MEMO_VIEW or not _ram(context, 0x119, 4)
                or tuple(machine.u32(stack + offset) for offset in range(0x154, 0x164, 4))
                != (context + 0x114, context + 0x108, context, 0)
                or machine.u32(stack + 0x13C) != 1):
            raise Trap('OT715 diagnostic recording requires its original Voice memo request')
        # The native return block uses the initialized failure status. The
        # Record caller displays Service not available before taking ownership.
        self._decline('voice_memo_record', task, dict(context=context, view=VOICE_MEMO_VIEW),
            'Microphone recording is unavailable in the emulated DSP', 1, self.RECORD_ERROR)

    def snapshot(self):
        return dict(enabled=True, declined=self.declined, startup_allowed=self.startup_allowed,
                    log=str(self.log_path), max_log_bytes=self.MAX_LOG_BYTES,
                    retained_logs=self.LOG_BACKUPS + 1,
                    limitation='Explicit HLE: unsupported requests follow original failure paths before ownership')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
