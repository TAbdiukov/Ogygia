"""Capture observed native RGB565 transfers without drawing a host-made UI.

The supported path is one selected, untransformed layer. Descriptor packing is
established by 0x081129D2..EA; ROI packing by 0x081B536A..90. Logical placement
uses an explicit overrideable coordinate-bias policy. Other control flags,
composition, panel orientation, and physical transfer timing remain UNKNOWN.
"""
from copy import deepcopy
from dataclasses import dataclass
import hashlib

from phoneemu.errors import Trap
from .lcd import BASE, COMMAND_PORT, DATA_PORT, decode_rgb565


@dataclass(frozen=True)
class LCDFrame:
    raw: bytes
    rgb: bytes
    width: int
    height: int
    metadata: dict


class LCDFrameCapture:
    def __init__(self, memory_read, width=128, height=128, bias=128, on_frame=None,
                 *, max_source_bytes=8 * 1024 * 1024):
        if not callable(memory_read):
            raise ValueError('memory_read must be callable')
        if on_frame is not None and not callable(on_frame):
            raise ValueError('on_frame must be callable or None')
        if any(type(value) is not int or not 1 <= value <= 0xFFFF for value in (width, height)):
            raise ValueError('display width and height must be positive halfwords')
        if type(bias) is not int or not 0 <= bias <= 0xFFFF:
            raise ValueError('coordinate bias must be an unsigned halfword')
        if type(max_source_bytes) is not int or max_source_bytes <= 0:
            raise ValueError('max_source_bytes must be a positive integer')
        if width * height * 2 > max_source_bytes:
            raise ValueError('display canvas exceeds configured source byte limit')
        self.memory_read = memory_read
        self.width, self.height, self.bias = width, height, bias
        self.on_frame = on_frame
        self.max_source_bytes = max_source_bytes
        self.last_frame = None
        self.frame_count = 0

    @staticmethod
    def _word(registers, address):
        value = registers.get(address)
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise Trap(f'OT208 LCD capture missing/invalid word register {address:#010x}')
        return value

    @staticmethod
    def _panel_window(command_state, roi_width, roi_height):
        if not isinstance(command_state, dict) or command_state.get('current_command') != 0x2C:
            raise Trap('OT208 LCD capture requires the native 0x2C pixel command')
        if command_state.get('data', []):
            raise Trap('OT208 LCD capture has unexpected direct data after pixel command')
        history = command_state.get('port_writes')
        if history is None:
            return None
        commands = []
        try:
            for address, width, value in history:
                if type(width) is not int or width != 1 or type(value) is not int or not 0 <= value <= 255:
                    raise ValueError('invalid byte access')
                if address == COMMAND_PORT:
                    commands.append([value, []])
                elif address == DATA_PORT and commands:
                    commands[-1][1].append(value)
                else:
                    raise ValueError('unknown port or data without command')
        except (TypeError, ValueError) as error:
            raise Trap(f'OT208 LCD capture invalid command history: {error}') from error
        if len(commands) < 3 or [item[0] for item in commands[-3:]] != [0x2A, 0x2B, 0x2C]:
            raise Trap('OT208 LCD capture requires final native 0x2A/0x2B/0x2C window sequence')
        xdata, ydata, pixels = (item[1] for item in commands[-3:])
        if len(xdata) != 4 or len(ydata) != 4 or pixels:
            raise Trap('OT208 LCD capture requires four-byte column and row windows')
        x1, x2 = xdata[0] << 8 | xdata[1], xdata[2] << 8 | xdata[3]
        y1, y2 = ydata[0] << 8 | ydata[1], ydata[2] << 8 | ydata[3]
        if x2 - x1 + 1 != roi_width or y2 - y1 + 1 != roi_height:
            raise Trap('OT208 LCD capture panel window differs from native ROI extent')
        return dict(x=x1, y=y1, width=roi_width, height=roi_height)

    def transfer(self, registers, command_state, *, pc=None):
        if not isinstance(registers, dict):
            raise Trap('OT208 LCD capture requires a register snapshot')
        selected = self._word(registers, BASE + 0x50) & 0xF0000000
        layers = [index for index in range(4) if selected & (1 << (31 - index))]
        if len(layers) != 1:
            raise Trap('OT208 LCD capture supports exactly one selected layer; composition UNKNOWN')
        layer = layers[0]
        descriptor = BASE + 0x70 + layer * 16
        control = self._word(registers, descriptor)
        if control != 0:
            raise Trap(f'OT208 LCD capture unsupported layer control {control:#x}; transforms/flags UNKNOWN')
        position = self._word(registers, descriptor + 4)
        source_address = self._word(registers, descriptor + 8)
        dimensions = self._word(registers, descriptor + 12)
        source_width, source_height = dimensions & 0xFFFF, dimensions >> 16
        roi_position = self._word(registers, BASE + 0x54)
        roi_size = self._word(registers, BASE + 0x60)
        roi_width, roi_height = roi_size & 0xFFFF, roi_size >> 16
        if not all((source_width, source_height, roi_width, roi_height)):
            raise Trap('OT208 LCD capture has zero source or ROI dimensions')
        destination_x = (roi_position & 0xFFFF) - self.bias
        destination_y = (roi_position >> 16) - self.bias
        source_x = (roi_position & 0xFFFF) - (position & 0xFFFF)
        source_y = (roi_position >> 16) - (position >> 16)
        if (source_x < 0 or source_y < 0 or source_x + roi_width > source_width or
                source_y + roi_height > source_height):
            raise Trap('OT208 LCD capture ROI is outside the native source layer')
        if (destination_x < 0 or destination_y < 0 or destination_x + roi_width > self.width or
                destination_y + roi_height > self.height):
            raise Trap('OT208 LCD capture ROI is outside the configured logical display')
        if self.last_frame is None and (destination_x != 0 or destination_y != 0 or
                                       roi_width != self.width or roi_height != self.height):
            raise Trap('OT208 LCD first transfer must cover the complete display; GRAM is uninitialized')
        source_size = source_width * source_height * 2
        if source_size > self.max_source_bytes or source_address + source_size > 0x100000000:
            raise Trap('OT208 LCD capture source extent exceeds configured read bound or address space')
        if source_address & 1:
            raise Trap('OT208 LCD capture RGB565 source is not halfword aligned')
        panel_window = self._panel_window(command_state, roi_width, roi_height)
        try:
            source = self.memory_read(source_address, source_size)
        except Exception as error:
            raise Trap(f'OT208 LCD capture cannot read native source {source_address:#x}+{source_size:#x}: {error}') from error
        if not isinstance(source, (bytes, bytearray, memoryview)) or len(source) != source_size:
            raise Trap(f'OT208 LCD capture native read must return exactly {source_size} bytes')
        source = bytes(source)
        rows = [source[((source_y + row) * source_width + source_x) * 2:
                       ((source_y + row) * source_width + source_x + roi_width) * 2]
                for row in range(roi_height)]
        native_roi = b''.join(rows)
        if self.last_frame is None:
            # Full coverage has been proved above; initialize exclusively from
            # firmware pixels rather than inventing untouched GRAM contents.
            canvas = bytearray(native_roi)
        else:
            canvas = bytearray(self.last_frame.raw)
            for row, pixels in enumerate(rows):
                offset = ((destination_y + row) * self.width + destination_x) * 2
                canvas[offset:offset + len(pixels)] = pixels
        raw = bytes(canvas)
        # Reuse only the immutable RGB projection. All descriptor, panel,
        # source-read and canvas work above still runs for every transfer.
        previous = self.last_frame
        rgb = (previous.rgb if previous is not None
               and (previous.width, previous.height) == (self.width, self.height)
               and previous.raw == raw else decode_rgb565(raw, self.width, self.height))
        metadata = dict(frame=self.frame_count + 1, layer=layer, control=control,
                        source_address=source_address, source_size=source_size,
                        source_width=source_width, source_height=source_height,
                        source_stride=source_width * 2,
                        source_roi=dict(x=source_x, y=source_y, width=roi_width, height=roi_height),
                        destination_roi=dict(x=destination_x, y=destination_y,
                                             width=roi_width, height=roi_height),
                        panel_window=panel_window, coordinate_bias=self.bias,
                        native_sha256=hashlib.sha256(source).hexdigest(),
                        native_roi_sha256=hashlib.sha256(native_roi).hexdigest(),
                        canvas_sha256=hashlib.sha256(raw).hexdigest(),
                        rgb_sha256=hashlib.sha256(rgb).hexdigest(),
                        projection_policy='single zero-control RGB565 layer; configured coordinate bias',
                        physical_orientation='UNKNOWN')
        if pc is not None:
            metadata['pc'] = pc
        frame = LCDFrame(raw, rgb, self.width, self.height, metadata)
        self.last_frame = frame
        self.frame_count += 1
        if self.on_frame is not None:
            self.on_frame(frame)
        return frame

    def snapshot(self):
        return dict(width=self.width, height=self.height, coordinate_bias=self.bias,
                    max_source_bytes=self.max_source_bytes, frame_count=self.frame_count,
                    initialized=self.last_frame is not None,
                    last_frame=deepcopy(self.last_frame.metadata) if self.last_frame else None,
                    scope='native pixels; no host UI drawing; unsupported composition traps')
