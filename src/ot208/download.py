"""Passive, exact-width sinks for two observed native download streams.

Raw firmware helpers 0x081D3458/0x081D34A4 write a first word to
0x6000F000/0x6800F000 and subsequent words to fixed FIFO-like addresses
0x60310000/0x68310000. These sinks retain that traffic for investigation.
They do not execute a DSP, manufacture a completion, or expose ordinary RAM.
Physical receiver behavior remains UNKNOWN; accepting writes is EMULATOR POLICY.
"""
from collections import deque
import hashlib
import struct

from phoneemu.errors import Trap


ENDPOINTS = ((0x6000F000, 0x60310000), (0x6800F000, 0x68310000))


class DownloadPorts:
    def __init__(self, *, max_words=1023, history_limit=8, recent_limit=8):
        if type(max_words) is not int or max_words < 1023:
            raise ValueError('max_words must be an integer of at least 1023')
        for name, value in (('history_limit', history_limit), ('recent_limit', recent_limit)):
            if type(value) is not int or value <= 0:
                raise ValueError(f'{name} must be a positive integer')
        self.max_words = max_words
        self.recent_limit = recent_limit
        self.words = {first: [] for first, _ in ENDPOINTS}
        self.transfer_counts = {first: 0 for first, _ in ENDPOINTS}
        self.previous_transfers = {first: deque(maxlen=history_limit)
                                   for first, _ in ENDPOINTS}

    @staticmethod
    def handles(address):
        return type(address) is int and any(address in pair for pair in ENDPOINTS)

    def _reject(self, operation, address, width, value=None, reason='unsupported access'):
        detail = f'address={address!r} width={width!r}'
        if value is not None:
            detail += f' value={value!r}'
        raise Trap(f'Unsupported OT208 download {operation}: {detail}; {reason}')

    @staticmethod
    def _digest(words):
        digest = hashlib.sha256()
        for value in words:
            digest.update(struct.pack('<I', value))
        return digest.hexdigest()

    def _summary(self, first):
        words = self.words[first]
        return dict(transfer=self.transfer_counts[first], word_count=len(words),
                    sha256_le32=self._digest(words),
                    recent_words=list(words[-self.recent_limit:]))

    def write(self, address, width, value):
        """Accept one architectural word store or stop without changing state."""
        if (not self.handles(address) or type(width) is not int or width != 4 or
                type(value) is not int or not 0 <= value <= 0xFFFFFFFF):
            self._reject('write', address, width, value,
                         'only the four observed aligned 32-bit ports are supported')
        first, stream = next(pair for pair in ENDPOINTS if address in pair)
        if address == first:
            if self.words[first]:
                prior = self._summary(first)
                prior['disposition'] = 'restarted; completion UNKNOWN'
                self.previous_transfers[first].append(prior)
            self.transfer_counts[first] += 1
            self.words[first] = [value]
            return
        if not self.words[first]:
            self._reject('write', address, width, value, 'stream has no initial-address write')
        if len(self.words[first]) >= self.max_words:
            self._reject('write', address, width, value,
                         f'transfer exceeds configured maximum of {self.max_words} words')
        self.words[first].append(value)

    def read(self, address, width):
        """No receiver read or completion status has been established."""
        self._reject('read', address, width, reason='receiver reads and status are UNKNOWN')

    def snapshot(self):
        return dict(policy='passive-download-sink', physical_dsp_execution='UNKNOWN',
                    completion_status='UNKNOWN', max_words=self.max_words,
                    endpoints=[dict(first_address=first, stream_address=stream,
                                    active=bool(self.words[first]),
                                    **self._summary(first),
                                    previous_transfers=[dict(item, recent_words=list(item['recent_words']))
                                                        for item in self.previous_transfers[first]])
                               for first, stream in ENDPOINTS])
