"""Deterministic blank camera policy behind the native processor wire protocol.

This service supplies processor data, never guest callbacks, RAM, CPU returns or
LCD pixels. The native driver must consume the reply, later metadata event,
event response, buffer sequence, stream and acknowledgment itself.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

POLICY = 'ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2'
CODE = ((0x03B267B8, 0xF64), (0x03BBA336, 0x4E),
        (0x03BBAB64, 0x1C), (0x03BBAD5C, 8))
EVENTS = (0x23, 0x26)
COMMANDS = {0x20: (4, 1), 0x21: (None, 1), 0x22: (0, 1),
            0x24: (2, 1), 0x25: (0, 1), 0x27: (0, 1),
            0x28: (2, 30), 0x29: (0, 1)}
# Original raw B84BDC and B84BA9 tables join each native resolution selector
# to dimensions. Selector1 has two GUI choices with identical 128x96 geometry.
DIMENSIONS = MappingProxyType({1: (128, 96), 4: (128, 72), 2: (128, 160),
                              3: (128, 128), 5: (64, 64), 6: (32, 32)})
MAX_FRAME_BYTES = 128 * 160 * 2
# About100ms of the declared32768-tick virtual counter, rounded to the default
# four-tick grid. This is a policy cadence, not sensor/oscillator calibration.
PREVIEW_PERIOD_TICKS = 3280
BUFFER_BASES, BUFFER_WORDS = (0x1000, 0x2000), 0x100
FIELDS = {'machine', 'mode', 'phase', 'configuration', 'generation',
          'opens', 'closes', 'previews', 'captures', 'sensor_writes',
          'frame_kind', 'frame_size', 'frame_offset', 'frame_ready',
          'sequence', 'read_cursor', 'read_limit', 'chunk_read_bytes',
          'pending_ack', 'response_words', 'retries', 'cancel_mask', 'next_frame_ticks'}


def _segment(marker, data):
    return b'\xff' + bytes((marker,)) + (len(data) + 2).to_bytes(2, 'big') + data


def _black_jpeg(width, height):
    """Small baseline 4:2:0 black JPEG, made once for each supported geometry.

    Y=0, Cb=Cr=128. Quantizer8 gives Y's first DC=-128 and all later
    differences0. Custom prefix-free Huffman tables encode category0/category8
    and EOB. No image library, frame raster or run-time encoder is needed.
    """
    table = bytes((0,)) + bytes((8,)) * 64
    frame = bytes((8,)) + height.to_bytes(2, 'big') + width.to_bytes(2, 'big')
    frame += bytes((3, 1, 0x22, 0, 2, 0x11, 0, 3, 0x11, 0))
    # DC0: symbol0 code0; symbol8 code10. AC0: EOB code0.
    dc = bytes((0, 1, 1)) + bytes(14) + bytes((0, 8))
    ac = bytes((0x10, 1)) + bytes(15) + bytes((0,))
    scan = bytes((3, 1, 0, 2, 0, 3, 0, 0, 63, 0))
    # Four Y blocks and two neutral chroma blocks per MCU. Only the first
    # Y block has a nonzero DC difference; every remaining block is DC0/EOB.
    blocks = ((width + 15) // 16) * ((height + 15) // 16) * 6
    bits = '10' + '01111111' + '0' + '00' * (blocks - 1)
    bits += '1' * (-len(bits) % 8)
    entropy = bytes(int(bits[i:i+8], 2) for i in range(0, len(bits), 8))
    entropy = entropy.replace(b'\xff', b'\xff\x00')
    value = (b'\xff\xd8' + _segment(0xDB, table) + _segment(0xC0, frame)
             + _segment(0xC4, dc + ac) + _segment(0xDA, scan) + entropy + b'\xff\xd9')
    # The original transport transfers an even byte count. A single trailing
    # zero is outside EOI and does not alter the JPEG image.
    return value + b'\x00' * (len(value) & 1)


BLACK_JPEGS = MappingProxyType({key: _black_jpeg(*size)
                               for key, size in DIMENSIONS.items()})


def supported_format(resolution, output):
    return resolution in DIMENSIONS and (output == 0 or output == 2 and resolution == 1)


def preview_size(configuration):
    width, height = DIMENSIONS[configuration[0]]
    return width*height*2 if configuration[2] == 0 else width*height*3//2


def command_spec(code, arguments):
    """Return exact native request/reply lengths, including variable command21."""
    spec = COMMANDS.get(code) if type(code) is int else None
    if spec is None:
        return None
    if code == 0x21:
        if (type(arguments) is not list or not arguments
                or type(arguments[0]) is not int or not 1 <= arguments[0] <= 29
                or len(arguments) != arguments[0] + 1):
            return None
        return len(arguments), 1
    return spec


def event_words(code, words):
    """Wire grammar only; historical receipts do not re-open a live frame."""
    if type(code) is not int or type(words) is not list or any(type(v) is not int or not 0 <= v <= 65535 for v in words):
        return False
    if code == 0x23:
        return (len(words) == 4 and words[0] == 0 and 0 < 2*words[1] <= MAX_FRAME_BYTES
                and words[3] == 0 and (words[2] == 0 or words[2] == 2 and words[1] == 9216))
    if code == 0x26:
        return len(words) == 3 and words[0:2] == [0, 0] and 0 < 2*words[2] <= 512
    return False


class VirtualCamera:
    def __init__(self, machine):
        self.machine = machine
        self.mode = None
        self.phase = 'closed'
        self.configuration = None
        self.generation = self.opens = self.closes = 0
        self.previews = self.captures = self.sensor_writes = 0
        self.retries = 0
        self.cancel_mask = None
        self.frame_kind = None
        self.frame_size = self.frame_offset = self.sequence = 0
        self.frame_ready = False
        self.read_cursor = self.read_limit = None
        self.chunk_read_bytes = 0
        self.pending_ack = False
        self.response_words = []
        self.next_frame_ticks = None

    def _fail(self, reason):
        raise Trap('OT756 virtual camera: ' + reason)

    def _clear_frame(self):
        self.frame_kind = None
        self.frame_size = self.frame_offset = self.sequence = 0
        self.frame_ready = False
        self.read_cursor = self.read_limit = None
        self.chunk_read_bytes = 0
        self.pending_ack = False
        self.response_words.clear()
        self.cancel_mask = None
        self.next_frame_ticks = None

    def select_mode(self, mode):
        self.validate_state()
        if type(mode) is not int or mode not in (1, 2, 3):
            self._fail('unsupported native processor mode')
        if (self.read_cursor is not None or self.chunk_read_bytes or self.pending_ack
                or self.cancel_mask is not None):
            self._fail('mode change during an unfinished native read')
        if mode != 1 and self.mode is None:
            return  # Other processor users keep a wholly dormant camera.
        self.mode = mode
        self.configuration = None
        self._clear_frame()
        self.phase = 'ready' if mode == 1 else 'closed'
        if mode == 1:
            self.opens += 1

    def reset_native(self):
        self.mode = None
        self.phase = 'closed'
        self.configuration = None
        self._clear_frame()

    def request(self, code, arguments):
        """Prepare a reply and optional metadata for the link's later epoch."""
        self.validate_state()
        spec = command_spec(code, arguments)
        if (spec is None or type(arguments) is not list or len(arguments) != spec[0]
                or any(type(v) is not int or not 0 <= v <= 65535 for v in arguments)
                or self.mode != 1 or self.phase == 'closed'
                or self.read_cursor is not None or self.chunk_read_bytes or self.pending_ack
                or self.cancel_mask is not None):
            self._fail('native camera mode, command grammar or unfinished read')
        event = None
        if code == 0x24 and (arguments[0] > 6 or arguments[1] > 3):
            self._fail('unsupported native still-camera setting')
        if code == 0x28 and (arguments[0] != 1 or arguments[1] & 0xFF):
            self._fail('sensor query must select one native byte register')
        if code == 0x20:
            resolution, flags, output, effect = arguments
            if not supported_format(resolution, output) or flags not in (1, 0x8000) or effect > 4:
                self._fail('unsupported native camera resolution/format')
            restart = self.configuration_emits_frame(arguments)
            self.configuration = tuple(arguments)
            self._clear_frame()
            self.phase = 'configured'
            if restart:
                event = self._begin_preview()
        elif code == 0x21:
            self.sensor_writes += arguments[0]
        elif code == 0x22:
            if self.configuration is None:
                self._fail('preview before native camera configuration')
            event = self._begin_preview()
        elif code == 0x25:
            if self.configuration is None or self.phase != 'preview' or self.configuration[2] != 0:
                self._fail('capture before native preview initialization')
            self._begin_frame('capture', len(BLACK_JPEGS[self.configuration[0]]))
            self.phase = 'captured'
            self.captures += 1
            event = (0x26, [0, 0, self.frame_size//2])
        elif code == 0x27:
            self._clear_frame()
            self.phase = 'configured' if self.configuration is not None else 'ready'
        elif code == 0x29:
            self._clear_frame()
            self.configuration = None
            self.phase = 'closed'
            self.closes += 1
        return [0] * spec[1], event

    def _begin_frame(self, kind, size):
        self._clear_frame()
        self.generation += 1
        self.frame_kind, self.frame_size = kind, size

    def configuration_emits_frame(self, arguments):
        """Original Video switches an active stream with command20, without22."""
        return (self.phase == 'preview' and self.configuration is not None
                and arguments[2] != self.configuration[2])

    def _preview_event(self):
        return 0x23, [0, self.frame_size//2, self.configuration[2], 0]

    def _begin_preview(self):
        self._begin_frame('preview', preview_size(self.configuration))
        self.phase = 'preview'
        self.previews += 1
        return self._preview_event()

    def owns_event(self, code, words):
        if self.frame_kind is None or self.frame_ready or self.cancel_mask is not None:
            return False
        expected = (self._preview_event()[1] if self.frame_kind == 'preview'
                    else [0, 0, self.frame_size//2])
        return code == (0x23 if self.frame_kind == 'preview' else 0x26) and words == expected

    def response_word(self, code, value):
        if code != 0x23 or self.response_words or type(value) is not int or value not in (0, 1):
            self._fail('unsupported native camera event response payload')
        self.response_words.append(value)

    def finish_event(self, code):
        if (code not in EVENTS or self.frame_kind != ('preview' if code == 0x23 else 'capture')
                or self.frame_ready or self.cancel_mask is not None
                or (self.response_words not in ([0], [1]) if code == 0x23 else self.response_words != [])):
            self._fail('metadata response does not own the pending frame')
        rejected = self.response_words == [1]
        self.response_words.clear()
        if rejected:
            self.cancel_mask = 0
        else:
            self.frame_ready = True

    def cancel_buffer(self, selector, value):
        """Original rejected-preview path acknowledges both advertised windows."""
        self.validate_state()
        if (self.cancel_mask is None or selector not in tuple(v-1 for v in BUFFER_BASES)
                or type(value) is not int or value != 0xFFFF):
            self._fail('camera cancellation does not own its rejected preview')
        bit = 1 << (0 if selector == BUFFER_BASES[0]-1 else 1)
        if self.cancel_mask & bit:
            self._fail('camera cancellation acknowledged the same window twice')
        self.cancel_mask |= bit
        if self.cancel_mask != 3:
            return None
        # A rejected frame may be retried. The link delays this packet to a
        # later positive epoch after the second original cancel store retires.
        # Accepted frames instead wait for full stream ACK and the cadence.
        self.cancel_mask = None
        self.generation += 1
        self.retries += 1
        return self._preview_event()

    def buffer_value(self, selector):
        self.validate_state()
        if selector not in tuple(base-1 for base in BUFFER_BASES):
            self._fail('unknown camera buffer selector')
        return (self.sequence if selector == BUFFER_BASES[0]-1 and self.frame_ready
                and not self.pending_ack
                and self.frame_offset < self.frame_size else 0xFFFF)

    def begin_read(self, index, count):
        self.validate_state()
        words = min(BUFFER_WORDS, (self.frame_size-self.frame_offset)//2)
        if (type(index) is not int or type(count) is not int or not self.frame_ready
                or self.read_cursor is not None or not 0 < count <= words
                or self.pending_ack or 2*(index-BUFFER_BASES[0]) != self.chunk_read_bytes
                or not BUFFER_BASES[0] <= index < BUFFER_BASES[0]+words
                or index-BUFFER_BASES[0]+count > words):
            self._fail('native camera read exceeds its current bounded chunk')
        offset = 2 * (index-BUFFER_BASES[0])
        self.read_cursor = self.frame_offset + offset
        self.read_limit = self.read_cursor + 2*count

    def read_stream(self, width):
        if (type(width) is not int or width not in (2, 4) or self.read_cursor is None
                or self.read_cursor+width > self.read_limit):
            self._fail('native camera read has no remaining stream extent')
        value = 0
        if self.frame_kind == 'capture':
            data = BLACK_JPEGS[self.configuration[0]]
            for i in range(width):
                value |= data[self.read_cursor+i] << (8*i)
        elif self.configuration[2] == 2 and self.read_cursor >= 128*96:
            # Original Video consumes planar4:2:0. A neutral chroma pair is
            # 128/128; the aligned Y/chroma boundary needs no frame storage.
            value = 0x8080 if width == 2 else 0x80808080
        self.read_cursor += width
        self.chunk_read_bytes += width
        if self.read_cursor == self.read_limit:
            self.read_cursor = self.read_limit = None
        return value

    def acknowledge(self, selector, value):
        self.validate_state()
        if (selector != BUFFER_BASES[0]-1 or type(value) is not int or value != 0xFFFF
                or not self.frame_ready or self.read_cursor is not None
                or self.pending_ack or self.frame_offset >= self.frame_size
                or self.chunk_read_bytes != min(2*BUFFER_WORDS, self.frame_size-self.frame_offset)):
            self._fail('camera buffer ACK does not own a consumed native chunk')
        self.frame_offset += min(2*BUFFER_WORDS, self.frame_size-self.frame_offset)
        self.sequence = (self.sequence+1) & 0xFFFF
        self.chunk_read_bytes = 0
        self.pending_ack = True

    def notify(self, ticks):
        self.validate_state()
        if type(ticks) is not int or ticks < 0 or not self.pending_ack:
            self._fail('camera0505 notification lacks the original buffer ACK')
        self.pending_ack = False
        if self.frame_kind == 'preview' and self.frame_offset == self.frame_size:
            self.next_frame_ticks = ticks + PREVIEW_PERIOD_TICKS

    def preview_due(self, ticks):
        return self.next_frame_ticks is not None and ticks >= self.next_frame_ticks

    def advance_preview(self, ticks):
        self.validate_state()
        if type(ticks) is not int or not self.preview_due(ticks):
            self._fail('preview frame precedes its virtual cadence deadline')
        return self._begin_preview()

    def validate_state(self):
        if set(vars(self)) != FIELDS:
            raise ValueError('Invalid OT756 camera saved field grammar')
        counters = ('generation', 'opens', 'closes', 'previews', 'captures', 'sensor_writes', 'retries',
                    'frame_size', 'frame_offset', 'sequence', 'chunk_read_bytes')
        if (self.mode not in (None, 1, 2, 3) or type(self.mode) not in (int, type(None))
                or self.phase not in ('closed', 'ready', 'configured', 'preview', 'captured')
                or any(type(getattr(self, key)) is not int or not 0 <= getattr(self, key) <= 0xFFFFFFFF for key in counters)
                or self.sequence > 65535 or type(self.frame_ready) is not bool
                or type(self.pending_ack) is not bool or self.chunk_read_bytes & 1
                or self.next_frame_ticks is not None and (type(self.next_frame_ticks) is not int
                                                          or self.next_frame_ticks < PREVIEW_PERIOD_TICKS)
                or self.cancel_mask is not None and (type(self.cancel_mask) is not int or self.cancel_mask not in (0,1,2))
                or type(self.response_words) is not list or len(self.response_words) > 1
                or any(type(v) is not int or v not in (0, 1) for v in self.response_words)):
            raise ValueError('Invalid OT756 camera typed protocol scalars')
        if (self.generation != self.previews+self.captures+self.retries
                or self.closes > self.opens or self.captures > self.previews
                or (self.previews or self.captures or self.retries) and not self.opens):
            raise ValueError('Invalid OT756 camera operation chronology')
        config = self.configuration
        if config is not None and (type(config) is not tuple or len(config) != 4
                or any(type(v) is not int for v in config) or not supported_format(config[0], config[2])
                or config[1] not in (1, 0x8000) or not 0 <= config[3] <= 4):
            raise ValueError('Invalid OT756 camera saved native configuration')
        if ((self.phase in ('configured', 'preview', 'captured')) != (config is not None)
                or self.phase != 'closed' and self.mode != 1):
            raise ValueError('Invalid OT756 camera mode/configuration lifetime')
        if (self.next_frame_ticks is not None) != (self.phase == 'preview' and self.frame_ready
                and self.frame_offset == self.frame_size and not self.pending_ack):
            raise ValueError('Invalid OT756 camera next-frame deadline owner')
        if self.frame_kind is None:
            if (self.frame_size or self.frame_offset or self.sequence or self.frame_ready
                    or self.read_cursor is not None or self.read_limit is not None or self.response_words
                    or self.chunk_read_bytes or self.pending_ack
                    or self.cancel_mask is not None
                    or self.phase in ('preview', 'captured')):
                raise ValueError('Inactive OT756 camera owns hidden frame work')
            return
        if self.frame_kind not in ('preview', 'capture') or config is None:
            raise ValueError('Invalid OT756 camera frame owner')
        width, height = DIMENSIONS[config[0]]
        size = preview_size(config) if self.frame_kind == 'preview' else len(BLACK_JPEGS[config[0]])
        if (self.frame_size != size or not 0 <= self.frame_offset <= size or self.frame_offset & 1
                or self.frame_kind == 'capture' and config[2] != 0
                or self.frame_offset != min(self.sequence*2*BUFFER_WORDS, size)
                or self.phase != ('preview' if self.frame_kind == 'preview' else 'captured')
                or self.generation != self.previews+self.captures+self.retries):
            raise ValueError('Invalid OT756 camera bounded frame progress')
        if (self.chunk_read_bytes > min(2*BUFFER_WORDS, size-self.frame_offset)
                or self.pending_ack and (self.chunk_read_bytes or not self.frame_ready or self.sequence == 0)
                or self.response_words and (self.frame_kind != 'preview' or self.frame_ready)
                or not self.frame_ready and (self.chunk_read_bytes or self.frame_offset or self.sequence)):
            raise ValueError('Invalid OT756 camera native handshake progress')
        if self.cancel_mask is not None and (self.frame_kind != 'preview' or self.frame_ready
                or self.response_words or self.read_cursor is not None or self.read_limit is not None):
            raise ValueError('Invalid OT756 rejected-preview cancellation')
        if (self.read_cursor is None) != (self.read_limit is None):
            raise ValueError('Invalid OT756 camera read extent')
        if self.read_cursor is not None and (type(self.read_cursor) is not int or type(self.read_limit) is not int
                or not self.frame_ready or self.read_cursor & 1 or self.read_limit & 1
                or self.chunk_read_bytes != self.read_cursor-self.frame_offset
                or not self.frame_offset <= self.read_cursor < self.read_limit
                    <= min(size, self.frame_offset+2*BUFFER_WORDS)):
            raise ValueError('Invalid OT756 camera native read cursor')

    def summary(self):
        return {key: value for key, value in vars(self).items() if key != 'machine'} | {
            'policy': POLICY,
            'pixel_format': 'YUV420P' if self.configuration is not None and self.configuration[2] == 2 else 'RGB565',
            'pixel_value': [0, 128, 128] if self.configuration is not None and self.configuration[2] == 2 else 0,
            'host_camera': False, 'recurring_preview': True,
            'preview_period_ticks': PREVIEW_PERIOD_TICKS,
            'storage': 'constant scalar reads; immutable bounded JPEG catalog'}
