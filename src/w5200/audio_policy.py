"""Configurable failure of unsupported SMAF score-device startup.

TENTATIVE audio-device transaction policy: the original caller executes its
failure/reset path. This establishes no historical low-memory mapping.
"""
from binascii import crc_hqx
from collections import Counter, deque
from unicorn import UC_HOOK_CODE, UcError


def score_tracks(data):
    """Recognize bounded, checksum-valid format-0 scores; events stay opaque.

    Unknown extensions and mixed ATR tracks are outside this policy.
    """
    if not 18 <= len(data) <= 65535 or data[:4] != b'MMMD':
        raise ValueError('not a bounded MMMD container')
    if int.from_bytes(data[4:8], 'big') + 8 != len(data):
        raise ValueError('MMMD extent mismatch')
    if (crc_hqx(data[:-2], 0xffff) ^ 0xffff) != int.from_bytes(data[-2:], 'big'):
        raise ValueError('MMMD checksum mismatch')

    def chunks(blob, start, end):
        while start < end:
            if end - start < 8:
                raise ValueError('truncated chunk header')
            tag = blob[start:start + 4]
            following = start + 8 + int.from_bytes(blob[start + 4:start + 8], 'big')
            if following > end:
                raise ValueError('chunk outside parent')
            yield tag, blob[start + 8:following]
            start = following

    tracks, content_seen = [], False
    for tag, body in chunks(data, 8, len(data) - 2):
        if tag == b'CNTI' and not content_seen and not tracks and len(body) >= 5:
            content_seen = True
            continue
        if not content_seen or tag[:3] != b'MTR' or tag[3] > 4 or tag[3] in tracks:
            raise ValueError('unknown, duplicate, or mixed top-level track')
        # Observed format0/sequence0/duration2/gate2 plus two status bytes.
        if len(body) < 6 or body[:4] != b'\x00\x00\x02\x02':
            raise ValueError('score header outside the observed format')
        seen = set()
        for subtag, content in chunks(body, 6, len(body)):
            if subtag not in (b'MspI', b'Mtsu', b'Mtsq') or subtag in seen:
                raise ValueError('unknown or duplicate score subchunk')
            seen.add(subtag)
            if subtag == b'Mtsq' and (len(content) <= 6 or not content.endswith(b'\xff\x00\x00\x00\x00\x00')):
                raise ValueError('score sequence lacks its bounded end marker')
        if b'Mtsq' not in seen:
            raise ValueError('score sequence missing')
        tracks.append(tag[3])
    if not tracks:
        raise ValueError('no score tracks')
    return tuple(tracks)


class AudioStartPolicy:
    START_OFFSET = 0x209D70
    RETURN_OFFSET = 0x209FF0
    START_BYTES = bytes.fromhex('f0b582b0141c0d1c1f1c079e')
    CALL_BYTES_OFFSET = 0x209FE2
    CALL_BYTES = bytes.fromhex('00950398029a019b211cfff7c0fe002807d0fff746fd0120fff72dff0020fff790fe')
    CHANNEL = 4
    CHANNEL_BASE = 0x080E3BF0
    CHANNEL_STRIDE = 616
    CURRENT_CHANNEL = 0x08016DBC

    def __init__(self, machine):
        self.machine = machine
        self.enabled = machine.config.get('mmio', {}).get('unsupported_smaf_failure', True)
        self.counts = Counter()
        self.recent = deque(maxlen=16)
        address = machine.code_base + self.START_OFFSET
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._start, begin=address, end=address)

    def _validate(self, address):
        m, cpu = self.machine, self.machine.cpu
        if address != m.code_base + self.START_OFFSET or not cpu.cpsr & 0x20:
            raise ValueError('not the Thumb audio start entry')
        if cpu.reg(14) != ((m.code_base + self.RETURN_OFFSET) | 1):
            raise ValueError('unrecognized audio start caller')
        if m.read(address, len(self.START_BYTES)) != self.START_BYTES:
            raise ValueError('audio start instructions differ')
        if m.read(m.code_base + self.CALL_BYTES_OFFSET, len(self.CALL_BYTES)) != self.CALL_BYTES:
            raise ValueError('audio caller/error-path instructions differ')
        info = m.callbacks._safe_context() if m.callbacks else None
        if not info or info['logical_id'] != 8:
            raise ValueError('not a validated native audio task context')
        format_id, pointer, length, repeat = (cpu.reg(index) for index in range(4))
        if format_id != 2 or not 18 <= length <= 65535 or repeat > 255:
            raise ValueError('audio arguments outside the evidenced format')
        if pointer > 0xffffffff - length:
            raise ValueError('audio extent wraps the guest address space')
        if m.read(self.CURRENT_CHANNEL, 1)[0] != self.CHANNEL:
            raise ValueError('unrecognized native audio channel')
        descriptor = m.read(self.CHANNEL_BASE + self.CHANNEL_STRIDE * self.CHANNEL, 64)
        resource = int.from_bytes(descriptor[56:60], 'little')
        if (descriptor[:2] != b'\x01\x02' or not descriptor[6] & 1
                or descriptor[12] != repeat or resource > 0xffffffff - 28
                or pointer != resource + 28):
            raise ValueError('channel descriptor and start arguments disagree')
        header = m.read(resource, 28)
        if header[20] != format_id or int.from_bytes(header[26:28], 'little') != length:
            raise ValueError('resource header and start extent disagree')
        level = int.from_bytes(m.read(cpu.reg(13), 4), 'little')
        if level > 100:
            raise ValueError('native audio level outside the evidenced range')
        tracks = score_tracks(m.read(pointer, length))
        return dict(pc=address, caller=cpu.reg(14), task=info['logical_id'],
                    channel=self.CHANNEL, pointer=pointer, length=length,
                    format_id=format_id, score_tracks=list(tracks), repeat=repeat,
                    original_request=int.from_bytes(descriptor[6:8], 'little'))

    def _start(self, uc, address, size, user):
        if not self.enabled:
            return
        try:
            row = self._validate(address)
        except (ValueError, UcError) as error:
            self.counts['outside_policy'] += 1
            self.machine.trace('audio', 'smaf_failure_policy_not_applied', reason=str(error))
            return
        # Before the prologue: changing PC cancels this instruction. Tests
        # verify that only the ABI result and return PC change, never the stack.
        self.machine.cpu.return_call(0xffffffff)
        self.counts['unsupported_score_failures'] += 1
        row.update(result=0xffffffff, confidence='TENTATIVE',
                   policy='explicit unsupported score-device startup failure')
        self.recent.append(row)
        self.machine.trace('audio', 'unsupported_score_start_failed', **row)

    def snapshot(self):
        return dict(enabled=self.enabled, counts=dict(self.counts), recent=list(self.recent),
                    policy='Fail validated unsupported MTR startup; original caller performs cleanup')

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
