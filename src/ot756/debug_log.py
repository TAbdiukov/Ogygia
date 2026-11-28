"""Console projection of the firmware's existing CP14 trace events."""
import sys

from phoneemu.trace import Trace
from .debug_channel import CALLS


MARKER_CALLERS = {call + 5: word for call, word in zip(CALLS[:4], b'MAYO')}
FRAME_START, FRAME_TYPE, ESCAPE_FIRST, ESCAPE_LAST, FRAME_BYTE = (
    call + 5 for call in CALLS[4:])


class DebugLogTrace(Trace):
    deferred_events = True

    def __init__(self, directory, categories):
        super().__init__(directory, categories)
        self.marker = bytearray()
        self.frame = None
        self.frame_type = None
        self.frame_length = None

    @staticmethod
    def _print(text):
        print(f'[ot756-dcc] {text}', file=sys.stderr, flush=True)

    def _flush_marker(self):
        if self.marker:
            self._print(self.marker.decode('ascii'))
            self.marker.clear()

    def _flush_frame(self, *, complete=False):
        if self.frame is not None and (self.frame or self.frame_type is not None):
            kind = f'type=0x{self.frame_type:02X}' if self.frame_type is not None else 'frame'
            chars = ''.join(chr(byte) if 32 <= byte <= 126 else '.' for byte in self.frame)
            suffix = '' if complete else ' (partial)'
            self._print(f'{kind}{suffix} {self.frame.hex(" ").upper()}  |{chars}|')
        self.frame = self.frame_type = self.frame_length = None

    def __call__(self, category, event, **fields):
        super().__call__(category, event, **fields)
        if category == 'debug_channel' and event == 'virtual_word':
            self._word(fields['caller'], fields['word'])

    def _word(self, caller, word):
        if MARKER_CALLERS.get(caller) == word:
            self._flush_frame()
            if word == ord('M'):
                self._flush_marker()
            self.marker.append(word)
            if word == ord('O'):
                self._flush_marker()
            return
        self._flush_marker()
        if caller == FRAME_START and word == 0x10:
            self._flush_frame()
            self.frame = bytearray()
        elif self.frame is not None and caller == FRAME_TYPE and word in (0x11, 0x12):
            self.frame_type = word
            if word == 0x12:
                self.frame_length = 4
        elif self.frame_type is not None and caller in (ESCAPE_FIRST, ESCAPE_LAST, FRAME_BYTE):
            # The native sender emits DLE twice for one payload byte.
            if caller == ESCAPE_FIRST:
                return
            self.frame.append(word & 0xFF)
            if self.frame_type == 0x11 and len(self.frame) == 8:
                self.frame_length = int.from_bytes(self.frame[6:8], 'little')
            if self.frame_length is not None and len(self.frame) >= self.frame_length:
                self._flush_frame(complete=len(self.frame) == self.frame_length)
        else:
            self._flush_frame()
            self._print(f'word=0x{word:08X}')

    def close(self):
        try:
            self._flush_marker()
            self._flush_frame()
        finally:
            super().close()
