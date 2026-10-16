"""OT-756 interrupt inhibit and IRQ-source contracts.

Binary sites and limits are recorded in irq-evidence.md. Counted gate behavior
is a virtual policy supported by native nested acquisition/release. The selected
image configures no FIQ sources; nonzero FIQ selection stops until its meaning is
proved. This endpoint never clears a peripheral cause merely by reading status.
"""
from phoneemu.errors import Trap


BASE = 0x06002800
SOURCE_COUNT = 28
SOURCE_MASK = (1 << SOURCE_COUNT) - 1
POLICY = 'ot756-counted-inhibit-irq-v1'


class InterruptController:
    def __init__(self):
        self.depth = 0
        # Virtual initial condition; reset immediately masks both banks itself.
        self.mask = SOURCE_MASK
        self.causes = 0
        self.configuration = [None] * SOURCE_COUNT
        self.owners = {19: 'deferred-work'}
        self.initialization_control = None
        self.fiq_selection = 0

    @staticmethod
    def handles(address):
        return (BASE <= address < BASE + 4 * SOURCE_COUNT
                or address in {BASE + offset for offset in
                    (0x90, 0x94, 0x98, 0x9C, 0xA4, 0xA8, 0xAC, 0xB8,
                     0xC0, 0xC4, 0xC8, 0xCC, 0xD0, 0xD4, 0xD8)})

    @staticmethod
    def _width(address, width):
        if width != 2 or address & 1:
            raise Trap(f'OT756 interrupt access {address:#010x} requires halfword width, got {width}')

    @staticmethod
    def _source(source):
        if type(source) is not int or not 0 <= source < SOURCE_COUNT:
            raise ValueError('OT756 interrupt source outside the 28-source controller')

    def register_source(self, source, owner):
        self._source(source)
        if not isinstance(owner, str) or not owner:
            raise ValueError('OT756 interrupt source needs a nonempty owner')
        if source in self.owners and self.owners[source] != owner:
            raise ValueError(f'OT756 interrupt source {source} already has an owner')
        self.owners[source] = owner

    def set_source(self, source, asserted, *, owner):
        self._source(source)
        if self.owners.get(source) != owner or type(asserted) is not bool:
            raise ValueError('OT756 interrupt cause must be changed by its registered owner')
        bit = 1 << source
        self.causes = self.causes | bit if asserted else self.causes & ~bit

    @property
    def pending_irq(self):
        return self.causes & ~self.mask & SOURCE_MASK

    def eligible_irq(self, cpsr):
        # CPSR.F does not mask an IRQ. Guest exception entry remains machine-owned.
        return bool(self.depth == 0 and not cpsr & 0x80 and self.pending_irq)

    def read(self, address, width):
        self._width(address, width)
        offset = address - BASE
        if 0 <= offset < 4 * SOURCE_COUNT and offset % 4 == 0:
            value = self.configuration[offset // 4]
            if value is None:
                raise Trap(f'OT756 interrupt configuration {address:#010x} read before initialization')
            return value
        if offset == 0xC8:
            if self.depth == 0xFFFF:
                raise Trap('OT756 interrupt inhibit nesting exhausted its bounded virtual counter')
            self.depth += 1
            return self.depth
        if offset == 0xC0:
            if self.depth == 0:
                raise Trap('OT756 interrupt inhibit release without owned acquisition')
            self.depth -= 1
            return self.depth
        if offset == 0xC4:
            return self.depth
        if offset in (0xA8, 0xAC):
            return (self.pending_irq >> (16 * (offset == 0xAC))) & 0xFFFF
        raise Trap(f'OT756 unsupported interrupt read {address:#010x} width={width}')

    def write(self, address, width, value):
        self._width(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT756 interrupt halfword value outside its original access width')
        offset = address - BASE
        if 0 <= offset < 4 * SOURCE_COUNT and offset % 4 == 0:
            if value & ~0x3F:
                raise Trap('OT756 interrupt configuration has unverified upper bits')
            self.configuration[offset // 4] = value
            return
        if offset in (0x90, 0x94, 0x98, 0x9C):
            bits = value << (16 * (offset in (0x94, 0x9C)))
            if offset in (0x90, 0x94):
                self.mask &= ~bits
            else:
                self.mask |= bits
            self.mask &= SOURCE_MASK
            return
        if offset == 0xA4:
            # Original BB91B0 writes 6 then 0. No invented completion/readback.
            if not ((self.initialization_control is None and value == 6)
                    or (self.initialization_control == 6 and value == 0)):
                raise Trap('OT756 unsupported interrupt initialization-control sequence')
            self.initialization_control = value
            return
        if offset == 0xB8:
            if value not in (0, 2):
                raise Trap('OT756 deferred-work request requires native value 0 or 2')
            self.set_source(19, bool(value), owner='deferred-work')
            return
        if offset in (0xCC, 0xD0):
            if value:
                raise Trap('OT756 nonzero FIQ-source selection is not yet verified')
            return
        if offset in (0xD4, 0xD8):
            # The selected native table sets no routing bits. Clearing its
            # dormant selection is represented without inventing a FIQ route.
            self.fiq_selection &= ~(value << (16 * (offset == 0xD8)))
            return
        raise Trap(f'OT756 unsupported interrupt write {address:#010x} width={width} value={value:#x}')

    def snapshot(self):
        return dict(policy=POLICY, depth=self.depth, mask=self.mask,
                    causes=self.causes, configuration=list(self.configuration),
                    owners={str(key): value for key, value in self.owners.items()},
                    initialization_control=self.initialization_control,
                    fiq_selection=self.fiq_selection)

    def restore(self, state):
        expected = set(self.snapshot())
        if not isinstance(state, dict) or set(state) != expected or state['policy'] != POLICY:
            raise ValueError('Incompatible OT756 interrupt state')
        if (type(state['depth']) is not int or not 0 <= state['depth'] <= 0xFFFF
                or any(type(state[key]) is not int or not 0 <= state[key] <= SOURCE_MASK
                       for key in ('mask', 'causes'))
                or type(state['fiq_selection']) is not int or state['fiq_selection'] != 0
                or (state['initialization_control'] is not None
                    and (type(state['initialization_control']) is not int
                         or state['initialization_control'] not in (0, 6)))):
            raise ValueError('Invalid OT756 interrupt state values')
        configuration = state['configuration']
        if (not isinstance(configuration, list) or len(configuration) != SOURCE_COUNT
                or any(value is not None and (type(value) is not int or not 0 <= value <= 0x3F)
                       for value in configuration)):
            raise ValueError('Invalid OT756 interrupt configuration state')
        owners = state['owners']
        if not isinstance(owners, dict) or owners.get('19') != 'deferred-work':
            raise ValueError('Invalid OT756 interrupt owner state')
        decoded_owners = {}
        for key, value in owners.items():
            if not isinstance(key, str) or not key.isdecimal() or str(int(key)) != key:
                raise ValueError('Invalid OT756 interrupt owner key')
            source = int(key)
            self._source(source)
            if not isinstance(value, str) or not value:
                raise ValueError('Invalid OT756 interrupt owner name')
            decoded_owners[source] = value
        if any(state['causes'] & (1 << source) and source not in decoded_owners
               for source in range(SOURCE_COUNT)):
            raise ValueError('OT756 interrupt cause has no owning peripheral')
        # Validate the complete state before changing the live endpoint.
        self.depth, self.mask, self.causes = state['depth'], state['mask'], state['causes']
        self.configuration = list(configuration)
        self.owners = decoded_owners
        self.initialization_control = state['initialization_control']
        self.fiq_selection = 0
