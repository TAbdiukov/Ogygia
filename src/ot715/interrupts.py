"""OT-715 interrupt registers; evidence and provisional choices are documented.

The firmware, not this device, chooses a handler and manages nesting.  See
``docs/devices/alcatel-ot715/ot715-interrupts.md`` before changing register semantics.
"""
from __future__ import annotations

from phoneemu.errors import Trap


class InterruptController:
    BASE = 0x06002800
    SOURCE_COUNT = 28
    SOURCE_MASK = (1 << SOURCE_COUNT) - 1
    SOFTWARE_TRIGGER = BASE + 0xB8
    SOFTWARE_SOURCE = 19

    def __init__(self, trace=None):
        self.trace = trace
        self.pending = 0
        self.mask = self.SOURCE_MASK
        self.config = [0] * self.SOURCE_COUNT
        self.source_qualifier = 0
        self._gate_counter = None
        self._status_source = None
        self._mask_source = None
        self._mask_revoke = None
        self._mask_before_change = None
        self.gate_depth = 0
        self.shadow: dict[int, int] = {}

    @classmethod
    def contains(cls, address: int) -> bool:
        return cls.BASE <= address < cls.BASE + 0x100

    handles = contains

    @property
    def mask(self):
        source = getattr(self, '_mask_source', None)
        return source.value if source is not None else self.__dict__['mask']

    @mask.setter
    def mask(self, value):
        before_change = getattr(self, '_mask_before_change', None)
        if before_change is not None:
            before_change()
        self.__dict__['mask'] = value
        source = getattr(self, '_mask_source', None)
        if source is None:
            return
        if type(value) is int and 0 <= value <= self.SOURCE_MASK:
            source.value = value
        else:
            # Python diagnostics may deliberately inject values outside the
            # physical register. Preserve their original unbounded semantics.
            revoke = self._mask_revoke
            if revoke is not None:
                revoke()
            self._mask_source = None

    def bind_mask_source(self, source, *, revoke=None, before_change=None, restored=False):
        """Attach host transport to the existing guest register, never its policy."""
        value = self.__dict__['mask'] if restored else self.mask
        self._mask_source, self._mask_revoke = source, revoke
        self._mask_before_change = None
        self.mask = value
        self._mask_before_change = before_change

    def sync_mask_source(self):
        self.__dict__['mask'] = self.mask

    @property
    def gate_depth(self):
        counter = self._gate_counter
        return counter.value if counter is not None else self.__dict__['gate_depth']

    @gate_depth.setter
    def gate_depth(self, value):
        self.__dict__['gate_depth'] = value
        counter = getattr(self, '_gate_counter', None)
        if counter is not None:
            counter.value = value

    def bind_gate_counter(self, counter, *, status_source=None):
        """Bind an optional host scalar; no serialized ctypes pointer is retained."""
        depth = self.gate_depth
        self._gate_counter = counter
        self._status_source = status_source
        self.gate_depth = depth
        self.sync_gate_counter()

    def sync_gate_counter(self):
        before_change = getattr(self, '_mask_before_change', None)
        if before_change is not None:
            before_change()
        counter = self._gate_counter
        source = self._status_source
        if counter is not None or source is not None:
            irq, fiq = self.irq_pending, self.fiq_pending
            if source is not None:
                source.value = irq
        if counter is not None:
            self.__dict__['gate_depth'] = counter.value
            # The generic primitive knows only an opaque clear-bit condition.
            # OT IRQ/FIQ routing and the CPU's I/F eligibility stay local here.
            counter.release_clear_mask = ((0x80 if irq else 0) | (0x40 if fiq else 0))

    @staticmethod
    def _access(address: int, width: int) -> tuple[int, int]:
        if width not in (1, 2, 4) or address % width:
            raise Trap(f"OT715 IRQ unsupported access {address:#010x}/{width}")
        return address & ~3, (address & 3) * 8

    def _event(self, event: str, **fields):
        if self.trace:
            self.trace("irq", event, pending=self.pending, mask=self.mask, **fields)

    def _source(self, source: int) -> int:
        if not 0 <= source < self.SOURCE_COUNT:
            raise ValueError(f"IRQ source must be 0..27, got {source}")
        return 1 << source

    def raise_irq(self, source: int):
        bit = self._source(source)
        if not self.pending & bit:
            if self._mask_before_change is not None:
                self._mask_before_change()
            self.pending |= bit
            self.sync_gate_counter()
            self._event("pending_set", source=source)

    def clear_irq(self, source: int):
        bit = self._source(source)
        if self.pending & bit:
            if self._mask_before_change is not None:
                self._mask_before_change()
            self.pending &= ~bit
            self.sync_gate_counter()
            self._event("pending_clear", source=source)

    def set_line(self, source: int, asserted: bool):
        (self.raise_irq if asserted else self.clear_irq)(source)

    @property
    def fiq_routes(self) -> int:
        # STRONG INFERENCE: config bit 5 routes to the single FIQ dispatcher.
        return sum(1 << n for n, value in enumerate(self.config) if value & 0x20)

    @property
    def irq_pending(self) -> int:
        pending = self.pending & ~self.mask & self.SOURCE_MASK
        # A quiet/masked controller cannot assert either line. Avoid walking
        # all source configurations in the common no-interrupt path, while
        # retaining live routing when a source becomes eligible.
        return pending & ~self.fiq_routes if pending else 0

    @property
    def fiq_pending(self) -> int:
        pending = self.pending & ~self.mask & self.SOURCE_MASK
        return pending & self.fiq_routes if pending else 0

    @property
    def gate_blocked(self) -> bool:
        return self.gate_depth != 0

    @property
    def irq_asserted(self) -> bool:
        return bool(self.irq_pending) and not self.gate_blocked

    @property
    def fiq_asserted(self) -> bool:
        return bool(self.fiq_pending) and not self.gate_blocked

    def read(self, address: int, width: int) -> int:
        aligned, shift = self._access(address, width)
        offset = aligned - self.BASE
        if 0 <= offset < 4 * self.SOURCE_COUNT:
            value = self.config[offset // 4]
        elif offset in (0xA8, 0xAC):
            value = (self.irq_pending >> (16 if offset == 0xAC else 0)) & 0xFFFF
        elif offset in (0xC0, 0xC4, 0xC8) and shift == 0:
            # Original low ARM 0x324 drains C4/C0 until zero; 0x344 enters
            # through C8, and 0x374 returns early while C0 remains nonzero.
            # STRONG INFERENCE: counted gate, with post-decrement status.
            if offset == 0xC8:
                if self.gate_depth == 0xFFFF:
                    raise Trap("OT715 IRQ gate counter overflow is not established")
                self.gate_depth += 1
            elif offset == 0xC0:
                self.gate_depth = max(0, self.gate_depth - 1)
            value = self.gate_depth
            self._event("gate_read", address=address, depth=self.gate_depth)
        elif aligned in self.shadow:
            value = self.shadow[aligned]
        else:
            raise Trap(f"OT715 IRQ unknown read {address:#010x}/{width}")
        return (value >> shift) & ((1 << (width * 8)) - 1)

    def write(self, address: int, width: int, value: int):
        if self._mask_before_change is not None:
            self._mask_before_change()
        aligned, shift = self._access(address, width)
        if not self.contains(address):
            raise Trap(f"OT715 IRQ write outside controller {address:#010x}")
        offset = aligned - self.BASE
        if offset == 0xB8 and (address != self.SOFTWARE_TRIGGER or width != 2 or value not in (0, 2)):
            raise Trap(f"OT715 software IRQ control unsupported store {address:#010x}/{width}={value:#x}; "
                       "only native halfword 0/2 is established")
        lane_mask = ((1 << (width * 8)) - 1) << shift
        data = (value << shift) & lane_mask & 0xFFFF
        old = self.shadow.get(aligned, 0)
        self.shadow[aligned] = ((old & ~lane_mask) | data) & 0xFFFF
        if 0 <= offset < 4 * self.SOURCE_COUNT:
            old = self.config[offset // 4]
            self.config[offset // 4] = ((old & ~lane_mask) | data) & 0x3F
        elif offset in (0x90, 0x94):
            self.mask &= ~(data << (16 if offset == 0x94 else 0))
            self._event("mask_clear", address=address, value=data)
        elif offset in (0x98, 0x9C):
            self.mask |= data << (16 if offset == 0x9C else 0)
            self.mask &= self.SOURCE_MASK
            self._event("mask_set", address=address, value=data)
        elif offset in (0xCC, 0xD0):
            self.source_qualifier |= data << (16 if offset == 0xD0 else 0)
            self.source_qualifier &= self.SOURCE_MASK
        elif offset in (0xD4, 0xD8):
            self.source_qualifier &= ~(data << (16 if offset == 0xD8 else 0))
        elif offset == 0xB8:
            # Original low 6670 installs handler 64e9 for source 19. Queue
            # helpers write 2 here; that handler acknowledges with 0 at 64ee.
            # This is one software line, not a pending-bit mask or host task call.
            self.set_line(self.SOFTWARE_SOURCE, bool(data & 2))
            self._event("software_trigger", address=address, value=data,
                        source=self.SOFTWARE_SOURCE, asserted=bool(data & 2),
                        confidence="STRONG INFERENCE from native queue/handler pairing")
        else:
            # Unknown writes are retained, never treated as acknowledgement.
            self._event("shadow_write", address=address, width=width, value=value)
        self.sync_gate_counter()

    def snapshot(self) -> dict:
        return dict(pending=self.pending, mask=self.mask, config=self.config[:],
                    irq_pending=self.irq_pending, fiq_pending=self.fiq_pending,
                    gate_blocked=self.gate_blocked, gate_depth=self.gate_depth,
                    source_qualifier=self.source_qualifier)
