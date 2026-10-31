"""Exact-width LCD register transport, without a fabricated panel or GUI.

Raw init 0x082253BC establishes the word/halfword configuration accesses.
0x081129D2..EA writes four-word layer descriptors; 0x081A2FA8 writes byte
command/data ports and clears status with STRB 0 before its halfword transfer
trigger. Physical panel identity, register bit meanings and transfer timing
remain UNKNOWN. Zero register reset and immediate idle are EMULATOR POLICY.
"""
from phoneemu.errors import Trap


BASE = 0x90000000
COMMAND_PORT = 0x90009000
DATA_PORT = 0x90009100


def decode_rgb565(data, width, height, stride=None):
    """Decode an exact little-endian RGB565 buffer to packed RGB888 bytes.

Stride is in bytes and includes any padding after every row, including the
last. Channel expansion repeats high bits (5->8 and 6->8). This is a pixel
decoder only; it does not establish the firmware's active framebuffer format.
"""
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError('RGB565 width and height must be positive integers')
    if stride is None:
        stride = width * 2
    if type(stride) is not int or stride < width * 2 or stride & 1:
        raise ValueError('RGB565 stride must be even and at least width * 2 bytes')
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ValueError('RGB565 data must be a byte buffer')
    data = bytes(data)
    if len(data) != stride * height:
        raise ValueError(f'RGB565 buffer length must be exactly {stride * height} bytes')
    output = bytearray(width * height * 3)
    dest = 0
    for row in range(height):
        start = row * stride
        for column in range(width):
            offset = start + column * 2
            pixel = data[offset] | data[offset + 1] << 8
            red, green, blue = pixel >> 11, (pixel >> 5) & 63, pixel & 31
            output[dest:dest + 3] = bytes(((red << 3) | (red >> 2),
                                         (green << 2) | (green >> 4),
                                         (blue << 3) | (blue >> 2)))
            dest += 3
    return bytes(output)


class LCDController:
    WORD_REGISTERS = frozenset(BASE + offset for offset in
                              (0x50, 0x54, 0x58, 0x5C, 0x60, *range(0x70, 0xB0, 4)))
    HALF_REGISTERS = frozenset(BASE + offset for offset in (4, 0x10, 0x14, 0x20))

    def __init__(self, transfer_callback=None, *, immediate_idle=True, reset_values=None):
        if transfer_callback is not None and not callable(transfer_callback):
            raise ValueError('transfer_callback must be callable or None')
        if type(immediate_idle) is not bool:
            raise ValueError('immediate_idle must be boolean')
        self.transfer_callback = transfer_callback
        self.immediate_idle = immediate_idle
        self.registers = {address: 0 for address in self.WORD_REGISTERS | self.HALF_REGISTERS}
        if reset_values is not None:
            if not isinstance(reset_values, dict):
                raise ValueError('reset_values must map absolute modeled register addresses to values')
            for address, value in reset_values.items():
                width = 4 if address in self.WORD_REGISTERS else 2 if address in self.HALF_REGISTERS else 0
                if (type(address) is not int or not width or type(value) is not int or
                        not 0 <= value < 1 << (width * 8)):
                    raise ValueError('reset_values contains an unknown register or out-of-width value')
                self.registers[address] = value
        self.busy = False
        self.transfer_count = 0
        self.completed_transfers = 0
        self.current_command = None
        self.current_data = []
        self.port_writes = []

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 LCD {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}')

    def _register_width(self, address):
        return 4 if address in self.WORD_REGISTERS else 2 if address in self.HALF_REGISTERS else None

    def read(self, address, width):
        if type(address) is not int or type(width) is not int:
            self._reject(address, width, 'read')
        if address == BASE and width == 2:
            return int(self.busy)
        if address == BASE + 8 and width == 2:
            return 0  # Native idle acknowledgement read; physical flags UNKNOWN.
        if width == self._register_width(address):
            return self.registers[address]
        # Panel command/data reads require independent identification evidence.
        self._reject(address, width, 'read')

    def write(self, address, width, value):
        if (type(address) is not int or type(width) is not int or width not in (1, 2, 4) or
                type(value) is not int or not 0 <= value < 1 << (width * 8)):
            self._reject(address, width, 'write', value)
        if address in (COMMAND_PORT, DATA_PORT) and width == 1:
            self.port_writes.append((address, width, value))
            if address == COMMAND_PORT:
                self.current_command = value
                self.current_data = []
            else:
                self.current_data.append(value)
            return
        # Native panel helpers use a byte-zero status clear, not STRH.
        if address == BASE and width == 1 and value == 0:
            return
        if address == BASE + 0x0C and width == 2 and value in (0, 0x8000):
            if value == 0:
                return
            if self.busy:
                raise Trap('OT208 LCD transfer started while a prior transfer is active')
            self.transfer_count += 1
            if self.transfer_callback is None:
                raise Trap('OT208 LCD framebuffer transfer handler is not configured')
            self.busy = True
            self.transfer_callback(dict(self.registers), self.command_state())
            if self.immediate_idle:
                self.complete_transfer()
            return
        if width == self._register_width(address):
            self.registers[address] = value
            return
        self._reject(address, width, 'write', value)

    def complete_transfer(self):
        if not self.busy:
            raise Trap('OT208 LCD completion without an active transfer')
        self.busy = False
        self.completed_transfers += 1

    def command_state(self):
        return dict(current_command=self.current_command, data=list(self.current_data),
                    port_writes=list(self.port_writes))

    def snapshot(self):
        return dict(registers=dict(self.registers), busy=self.busy,
                    transfer_count=self.transfer_count, completed_transfers=self.completed_transfers,
                    command_state=self.command_state(), immediate_idle=self.immediate_idle,
                    policy='zero-register-reset; explicit-immediate-idle-after-transfer-handler',
                    physical_panel_and_timing='UNKNOWN')
