"""Strict OT-311 MMIO bus. Unknown reads trap; writes retain exact bytes."""
from collections import deque

from phoneemu.errors import Trap

from .hardware import MMIO_BASE, MMIO_SIZE


RESET_CAUSE = 0x06000818
COLD_FLAGS = 0x0600080C
BOARD_STATUS = 0x060080D4
INHIBIT_DECREMENT = 0x060028C0
INHIBIT_PEEK = 0x060028C4
INHIBIT_INCREMENT = 0x060028C8
IRQ_PENDING_LOW = 0x060028A8
IRQ_PENDING_HIGH = 0x060028AC
FREE_COUNTER = 0x0600D000
FREE_COUNTER_MASK = (1 << 48) - 1
SERIAL_BASE = 0x06009800
SERIAL_CONTROL = 0x06009800
SERIAL_STATUS = 0x06009804
SERIAL_TX = 0x06009808
SERIAL_RX = 0x06009814
CLOCK_MODE = 0x06000004
POWER_CONFIG = 0x06000814
DSP_REVISION = 0x0600403C
POWER_CONTROL = 0x06000800
POWER_STATUS = 0x06000804
FRAME_STATUS = 0x06006028
FRAME_REQUEST = 0x06006048
FRAME_T1 = 0x06006030
FRAME_T2 = 0x06006038
FRAME_T3 = 0x06006040
FRAME_COMPONENTS = (FRAME_T1, FRAME_T2, FRAME_T3)
# Halfword RMW sites observed in native boot. Cold reads return stored bytes
# or zero. Physical meanings remain UNKNOWN.
STORAGE_HALFWORDS = {
    0x0600B000, 0x0600B004, 0x060068C0, 0x060068C4, 0x060068C8,
    0x060068CC, 0x060068D0, 0x0600E800, 0x0600E808,
    0x06008014, 0x06008028, 0x0600802C, 0x06008034,
}


class Devices:
    def __init__(self, machine, *, reset_cause=1, cold_memory_flags=0, board_status=0,
                 trace_mmio=True):
        self.machine = machine
        self.reset_cause = reset_cause
        self.cold_memory_flags = cold_memory_flags
        self.board_status = board_status
        self.shadow = {}
        self.recent = deque(maxlen=64)
        self.reads = 0
        self.writes = 0
        self.trace_mmio = trace_mmio
        self.inhibit_depth = 0
        self.free_counter = 0
        self.serial_control = 0
        self.serial_tx = []
        self.serial_rx = []
        self.serial_occupancy = 0
        self.serial_regs = {}
        self.serial_pending = []
        self.power_config = 0
        self.power_control = 0
        self.power_status = 0
        self.frame_requested = False
        self.frame_phase = 1
        self.frame_counter = 0

    def _record(self, operation, address, size, value, known):
        # Polling loops repeat the same gate reads. Capture the PC only when a
        # trace or an unknown access needs the native context.
        if self.trace_mmio or not known:
            pc, cpsr = self.machine.cpu.execution_position()
            state = 'Thumb' if cpsr & 32 else 'ARM'
        else:
            pc, state = None, None
        row = dict(operation=operation, address=address, width=size, value=value,
                   known=known, pc=pc, state=state)
        self.recent.append(row)
        if self.trace_mmio or not known:
            self.machine.trace('mmio', 'access', **row)

    def _note(self, event, **fields):
        if self.trace_mmio:
            self.machine.trace('mmio', event, **fields)

    def _shadow_read(self, address, size):
        value = 0
        for index in range(size):
            byte = self.shadow.get(address + index)
            if byte is None:
                return None
            value |= byte << (8 * index)
        return value

    def read(self, address, size):
        self.reads += 1
        if size not in (1, 2, 4) or address % size:
            self._record('read', address, size, None, False)
            raise Trap(f'Unsupported OT311 MMIO read width {address:#010x}/{size}')
        if RESET_CAUSE <= address < RESET_CAUSE + 2 and address + size <= RESET_CAUSE + 2:
            value = (self.reset_cause >> (8 * (address - RESET_CAUSE))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            self._note( 'reset_cause', address=address, width=size, value=value,
                               confidence='TENTATIVE',
                               policy='cold reset; physical cause encoding UNKNOWN')
            return value
        if (COLD_FLAGS <= address < COLD_FLAGS + 2
                and address + size <= COLD_FLAGS + 2):
            value = (self.cold_memory_flags >> (8 * (address - COLD_FLAGS))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            return value
        if (BOARD_STATUS <= address < BOARD_STATUS + 2
                and address + size <= BOARD_STATUS + 2):
            value = (self.board_status >> (8 * (address - BOARD_STATUS))) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            self._note( 'board_status', address=address, width=size, value=value,
                               confidence='TENTATIVE',
                               policy='cold boot sample; physical meaning UNKNOWN')
            return value
        if address == SERIAL_STATUS and size == 2:
            # Native writers queue a byte while bit 15 is clear. Low three
            # bits are compared with the just-queued count after the kick.
            value = self.serial_occupancy & 7
            self._record('read', address, size, value, True)
            self._note( 'serial_status', value=value,
                               occupancy=self.serial_occupancy,
                               confidence='STRONG INFERENCE')
            return value
        if address == SERIAL_RX and size in (1, 2):
            # Native idle waits discard this byte; the following status read
            # overwrites the result. Empty FIFO therefore returns zero.
            value = self.serial_rx.pop(0) if self.serial_rx else 0
            self._record('read', address, size, value, True)
            return value
        if FREE_COUNTER <= address < FREE_COUNTER + 0x0A and address + size <= FREE_COUNTER + 0x0A:
            shift = 8 * (address - FREE_COUNTER)
            value = (self.free_counter >> shift) & ((1 << (8 * size)) - 1)
            self._record('read', address, size, value, True)
            self._note( 'free_counter', address=address, width=size,
                               value=value, counter=self.free_counter,
                               confidence='STRONG INFERENCE')
            return value
        if size == 2 and address in (IRQ_PENDING_LOW, IRQ_PENDING_HIGH):
            # Native NOR poll at the relocated program routine reads both
            # halves and keeps waiting while their OR is zero. No OT-311 IRQ
            # source is modelled yet, so the idle pending value is zero.
            value = 0
            self._record('read', address, size, value, True)
            self._note( 'irq_pending', address=address, value=value,
                               confidence='TENTATIVE',
                               policy='idle pending; interrupt delivery UNKNOWN')
            return value
        if size == 2 and address in (INHIBIT_DECREMENT, INHIBIT_PEEK, INHIBIT_INCREMENT):
            if address == INHIBIT_INCREMENT:
                if self.inhibit_depth == 0xFFFF:
                    raise Trap('OT311 interrupt-inhibit depth overflow')
                self.inhibit_depth += 1
            elif address == INHIBIT_DECREMENT:
                self.inhibit_depth = max(0, self.inhibit_depth - 1)
            value = self.inhibit_depth
            self._record('read', address, size, value, True)
            self._note( 'inhibit_gate', address=address, width=size, value=value,
                               depth=self.inhibit_depth, confidence='STRONG INFERENCE')
            return value
        if address in STORAGE_HALFWORDS and size == 2:
            shadowed = self._shadow_read(address, size)
            value = 0 if shadowed is None else shadowed
            self._record('read', address, size, value, True)
            self._note( 'storage_halfword', address=address, value=value,
                               shadowed=shadowed is not None, confidence='TENTATIVE')
            return value
        if address in FRAME_COMPONENTS and size == 2:
            # Native 0x03C164BC re-reads T2 until two samples match, then
            # extracts T1 bits 10:0, T2 low phase bits, and T3 bits 5:0.
            # A stable cold snapshot of zero is a labelled virtual idle frame.
            value = 0
            self._record('read', address, size, value, True)
            self._note( 'frame_component', address=address, value=value,
                               confidence='TENTATIVE',
                               policy='stable idle snapshot; physical frame clock UNKNOWN')
            return value
        if address == FRAME_STATUS and size == 2:
            # Native 0x03C1636C waits for bit 15, then extracts phase bits
            # 14:12. Callers discard phases 0 and 7.
            value = 0
            if self.frame_requested:
                value = 0x8000 | ((self.frame_phase & 7) << 12) | (self.frame_counter & 0xFFF)
            self._record('read', address, size, value, True)
            self._note( 'frame_status', value=value,
                               requested=self.frame_requested, confidence='TENTATIVE')
            return value
        if address == POWER_STATUS and size == 2:
            value = self.power_status
            self._record('read', address, size, value, True)
            self._note( 'power_status', value=value,
                               control=self.power_control, confidence='TENTATIVE')
            return value
        if address == POWER_CONTROL and size == 2:
            value = self.power_control
            self._record('read', address, size, value, True)
            return value
        if address == DSP_REVISION and size == 2:
            # Native 0x03C16F88 compares this halfword with 4163. Returning a
            # non-matching cold value keeps the documented non-upload path.
            value = 0
            self._record('read', address, size, value, True)
            self._note( 'dsp_revision', value=value,
                               confidence='TENTATIVE',
                               policy='cold non-match; physical revision UNKNOWN')
            return value
        if address == POWER_CONFIG and size == 2:
            value = self.power_config
            self._record('read', address, size, value, True)
            self._note( 'power_config', value=value,
                               confidence='TENTATIVE',
                               policy='cold storage zero; physical bits UNKNOWN')
            return value
        if address == CLOCK_MODE and size == 2:
            shadowed = self._shadow_read(address, size)
            value = 0 if shadowed is None else shadowed
            self._record('read', address, size, value, True)
            self._note( 'clock_mode', value=value,
                               shadowed=shadowed is not None,
                               confidence='TENTATIVE')
            return value
        value = self._shadow_read(address, size)
        if value is None:
            self._record('read', address, size, None, False)
            pc = self.machine.cpu.reg(15)
            raise Trap(f'Unknown OT311 MMIO read at PC={pc:#010x}, '
                       f'address={address:#010x}, width={size}; inspect preceding writes')
        self._record('read', address, size, value, False)
        return value

    def write(self, address, size, value):
        self.writes += 1
        if size not in (1, 2, 4) or address % size:
            self._record('write', address, size, value, False)
            raise Trap(f'Unsupported OT311 MMIO write width {address:#010x}/{size}')
        if not MMIO_BASE <= address or address + size > MMIO_BASE + MMIO_SIZE:
            self._record('write', address, size, value, False)
            raise Trap(f'OT311 MMIO write outside mapped window {address:#010x}/{size}')
        if address == FRAME_REQUEST and size == 2:
            self.frame_requested = bool(value & 1)
            if self.frame_requested:
                self.frame_counter = (self.frame_counter + 1) & 0xFFF
                self.frame_phase = 1 + (self.frame_counter % 6)
            self._record('write', address, size, value, True)
            self._note( 'frame_request', value=value & 0xFFFF,
                               phase=self.frame_phase, confidence='TENTATIVE')
            return
        if address == POWER_CONTROL and size == 2:
            self.power_control = value & 0xFFFF
            # Native 0x03C16F4C writes 128 and waits for status bit 0.
            # Writes 64 and 16 wait for that bit to clear. Other bits stay 0.
            if self.power_control == 128:
                self.power_status |= 1
            elif self.power_control in (16, 64):
                self.power_status &= ~1
            self._record('write', address, size, value, True)
            self._note( 'power_control', value=self.power_control,
                               status=self.power_status, confidence='TENTATIVE')
            return
        if address == POWER_CONFIG and size == 2:
            self.power_config = value & 0xFFFF
            self._record('write', address, size, value, True)
            self._note( 'power_config', value=self.power_config,
                               confidence='TENTATIVE')
            return
        if address == SERIAL_CONTROL and size == 2:
            self.serial_control = value & 0xFFFF
            if self.serial_control == 0:
                self.serial_occupancy = 0
                self.serial_pending = []
            elif self.serial_control != 512:
                self._complete_serial_transfer()
            self._record('write', address, size, value, True)
            self._note( 'serial_control', value=self.serial_control,
                               confidence='STRONG INFERENCE')
            return
        if address == SERIAL_TX and size == 2:
            self.serial_pending.append(value & 0xFF)
            self.serial_tx.append(value & 0xFF)
            self._record('write', address, size, value, True)
            self._note( 'serial_tx', value=value & 0xFF,
                               pending=len(self.serial_pending),
                               confidence='STRONG INFERENCE')
            return
        for index in range(size):
            self.shadow[address + index] = (value >> (8 * index)) & 255
        self._record('write', address, size, value, True)

    def _complete_serial_transfer(self):
        data = bytes(self.serial_pending)
        self.serial_pending = []
        self.serial_occupancy = min(7, len(data))
        if not data:
            return
        command = data[0]
        if command in (0xC0, 0x82, 0xC4, 0xC6, 0xCC, 0xCE, 0xDE):
            self.serial_regs[command] = data[1:]
            self._note( 'serial_write', command=command,
                               payload=data[1:].hex(), confidence='STRONG INFERENCE')
            return
        if command & 0xE0 == 0xE0 and len(data) == 2:
            value = self.serial_regs.get(0xC0 | (command & 0x1F), b'\x00')[:1] or b'\x00'
            self.serial_rx.extend([0, value[0]])
            self._note( 'serial_read', command=command, value=value[0],
                               confidence='TENTATIVE')
            return
        if command & 0xE0 == 0xA0 and len(data) == 3:
            raw = self.serial_regs.get(0x80 | (command & 0x1F), b'\x00\x00')
            raw = (raw + b'\x00\x00')[:2]
            self.serial_rx.extend([0, raw[0], raw[1]])
            self._note( 'serial_read16', command=command,
                               value=int.from_bytes(raw, 'big'),
                               confidence='TENTATIVE')
            return
        raise Trap(f'OT311 serial unknown board-control transaction tx={data.hex(" ")}')

    def snapshot(self):
        return dict(reads=self.reads, writes=self.writes, recent=list(self.recent),
                    reset_cause=self.reset_cause, cold_memory_flags=self.cold_memory_flags,
                    board_status=self.board_status, inhibit_depth=self.inhibit_depth,
                    free_counter=self.free_counter,
                    serial_control=self.serial_control,
                    serial_occupancy=self.serial_occupancy,
                    serial_tx=list(self.serial_tx[-32:]),
                    serial_rx=list(self.serial_rx),
                    serial_regs={hex(k): v.hex() for k, v in self.serial_regs.items()},
                    power_config=self.power_config,
                    power_control=self.power_control,
                    power_status=self.power_status)

    def advance_free_counter(self, counts=64):
        # Reads stay stable inside a quantum so the native double-read loops
        # can match. Delay loops that poll the low halfword need the value to
        # change between quanta.
        self.free_counter = (self.free_counter + counts) & FREE_COUNTER_MASK
