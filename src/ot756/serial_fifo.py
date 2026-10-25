"""Bounded virtual transport for the native two-descriptor transmit routine.

Ordinary receive tokens model occupancy and discarded bytes only. Separate
finite material/task-query endpoints require explicit virtual inputs; they
supply no general peripheral or SIM/RF service.
"""
from collections import deque

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .serial_rx_error import ReceiveError
from .serial_material_reply import SerialMaterialReply
from .serial_query_reply import SerialQueryReply

POLICY = 'ot756-tx-token-fifo-owned-material-task-query-replies-v9'
BASE, CAPACITY, COMPLETION_TICKS = 0x06009800, 7, 1
ROUTINE_START, ROUTINE_RAW, ROUTINE_SIZE = 0x16410, 0xFD596C, 0x114
DESCRIPTOR = 0x03168314
# Native16284 allocates either16-byte slot. Both share the physical FIFO and
# the arbitration/countdown words at DESCRIPTOR+20/+24/+28; slot2 is not a
# second UART or a receive service. Exact callbacks were installed natively.
DESCRIPTORS = {DESCRIPTOR: (0x03BBA965, 0x03BBA983),
               DESCRIPTOR+0x10: (0x03B2BC11, 0x03B2BC09)}
CHANNEL_TWO_CODE_SPANS = ((0x16284, 0xFD57E0, 0x54),
                          (0x03B2BC08, 0xB2BC08, 0x2C),
                          (0x03B2BFAC, 0xB2BFAC, 0x18),
                          (0x03B6B09C, 0xB6B09C, 0x10),
                          (0x03B851E4, 0xB851E4, 5))
READ_SITES = {BASE + 4: frozenset((0x16488, 0x164A6, 0x164D4, 0x164DA)),
              BASE + 0x14: frozenset((0x16486,))}
WRITE_SITES = {BASE: frozenset((0x03B7563C, 0x16480, 0x164B4, 0x16504)),
               BASE + 8: frozenset((0x1649E,))}


class SerialFIFO:
    def __init__(self, machine):
        self.machine = machine
        # A host-only cache, reconstructed after load. Validate lazily because
        # board-only fixtures need no image. Immutable real images hash once;
        # synthetic mutable fixtures retain cheap per-access identity checks.
        self.firmware = None
        self.initialized = False
        self.phase = 'uninitialized'
        self.tx_queue = []
        self.rx_tokens = []
        self.owner = None
        self.pending = None
        self.elapsed_ticks = 0
        self.epochs = 0
        self.transfer_count = 0
        self.total_bytes = 0
        self.cancelled_transfers = 0
        self.history = deque(maxlen=32)
        self.receive_error = ReceiveError(machine,self)
        self.material_reply = SerialMaterialReply(machine,self)
        self.query_reply = SerialQueryReply(machine,self)
        if getattr(getattr(machine, 'profile', None), 'virtual_full_battery', False):
            from .serial_adc import SerialAdc
            self.adc = SerialAdc(machine, self)

    def _query(self):
        reply = self.query_reply
        if (type(reply) is not SerialQueryReply or reply.machine is not self.machine
                or reply.transport is not self):
            self._fail('task-query reply endpoint ownership changed')
        return reply

    def _material(self):
        reply = self.material_reply
        if (type(reply) is not SerialMaterialReply or reply.machine is not self.machine
                or reply.transport is not self):
            self._fail('material-reply endpoint ownership changed')
        return reply

    @staticmethod
    def handles(address):
        return address in (BASE, BASE + 4, BASE + 8, BASE + 0x14)

    def _fail(self, reason):
        raise Trap(f'OT756 serial FIFO: {reason}; {self.machine.context()}')

    def _ram(self, address, size):
        from .machine import LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and type(size) is int and size > 0
                and any(start <= address and address + size <= end
                        for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= address and address + size <= region.base + region.size
                        and 'r' in region.permissions and 'w' in region.permissions
                        for region in self.machine.memory.descriptors))

    def _descriptor_valid(self, sp, selected, stacks, *, active=True):
        """Current native descriptor proof; never called for retired history."""
        callbacks = DESCRIPTORS.get(selected)
        if callbacks is None or not self._ram(sp, 0x30) or not self._ram(selected, 16):
            return False
        # Original16410 PUSH/SUB retains channel R0 at SP+10. Bind both
        # directions: selecting slot1 must not hide a live slot2 frame.
        # Zero remains the historical controlled channel1 fixture grammar;
        # real channel1/2 entries save1/2. No third descriptor is admitted.
        channel = int.from_bytes(self.machine.read(sp+0x10, 4), 'little')
        expected = DESCRIPTOR if channel in (0, 1) else DESCRIPTOR+0x10 if channel == 2 else None
        if selected != expected:
            return False
        if selected != DESCRIPTOR:
            firmware = self.firmware
            if firmware is None:
                return False
            for runtime, raw, size in CHANNEL_TWO_CODE_SPANS:
                original = firmware.data[raw:raw+size]
                if len(original) != size or self.machine.read(runtime, size) != original:
                    return False
        record = self.machine.read(selected, 16)
        return (int.from_bytes(record[:4], 'little') in stacks
                and int.from_bytes(record[4:8], 'little') == callbacks[0]
                and int.from_bytes(record[8:12], 'little') == callbacks[1]
                and int.from_bytes(record[12:14], 'little') == 1
                and record[14] == 7
                and int.from_bytes(self.machine.read(DESCRIPTOR+0x20, 4), 'little') == (selected if active else 0))

    def _context(self, address, width, operation, *, adc_cleanup=False, retired_status=False):
        context = self.machine.context()
        pc = context['pc']
        sites = READ_SITES if operation == 'read' else WRITE_SITES
        expected_width = 1 if address == BASE + 0x14 else 2
        if (address not in sites or pc not in sites[address] or width != expected_width
                or context['state'] != 'Thumb' or context['mode'] != 0x13
                or not self.machine.board.requested_clock_mask & 0x10 and not retired_status):
            self._fail('unsupported access width, original site, image, mode or clock request')
        firmware = getattr(self.machine, 'firmware', None)
        if self.firmware is None:
            if firmware is None or firmware.sha256 != IMAGE_SHA256:
                self._fail('unsupported image identity')
            self.firmware = firmware
        if (firmware is not self.firmware
                or not (type(firmware) is FirmwareImage and type(firmware.data) is bytes
                        and type(firmware.file_data) is bytes) and firmware.sha256 != IMAGE_SHA256):
            self._fail('image object/identity changed')
        if pc == 0x03B7563C:
            if self.machine.read(pc, 2) != self.firmware.data[0xB7563C:0xB7563E]:
                self._fail('original startup instruction identity')
            return context
        expected = self.firmware.data[ROUTINE_RAW:ROUTINE_RAW+ROUTINE_SIZE]
        if (not self.machine.remapped
                or self.machine.read(ROUTINE_START, ROUTINE_SIZE) != expected):
            self._fail('copied transmit routine/literal pool lifetime or identity')
        sp = context['sp']
        if (sp & 3 or not self._ram(sp, 0x30)
                or self.machine.cpu.reg(4) not in DESCRIPTORS
                or self.machine.cpu.reg(6) != DESCRIPTOR
                or self.machine.cpu.reg(7) != 0x060028C0):
            self._fail('native selected descriptor or stack ownership')
        selected = self.machine.cpu.reg(4)
        if retired_status:
            if (not self._retired_status_candidate(address, width, operation)
                    or not self._descriptor_valid(sp, selected, (0,), active=False)
                    or int.from_bytes(self.machine.read(sp+0x10, 4), 'little') not in (1, 2)
                    or any(int.from_bytes(self.machine.read(slot, 4), 'little')
                           for slot in DESCRIPTORS)
                    or self.machine.cpu.reg(3) != BASE):
                self._fail('retired status read lost its original frame or idle controller')
            m = self.machine
            tcb = int.from_bytes(m.read(0x2D30, 4), 'little')
            if (not 0x1A3C <= tcb < 0x26BC or (tcb-0x1A3C) % 0x40
                    or not self._ram(tcb, 0x40) or m.read(0x2D35, 1) != b'\0'
                    or m.pending is not None or m.device_transaction is not None):
                self._fail('retired status read is not an ordinary native task')
            base = int.from_bytes(m.read(tcb+0x18, 4), 'little')
            size = int.from_bytes(m.read(tcb+0x1C, 4), 'little')
            if (not self._ram(base, size) or not base+4 <= sp < sp+0x30 <= base+size
                    or m.read(base+size-12, 4) != (0x03B80EF3).to_bytes(4, 'little')):
                self._fail('retired status read left its live task stack')
            try:
                self.validate_state()
            except ValueError as error:
                self._fail(str(error))
            return context
        # Original 164FC clears descriptor[0] immediately before the cleanup
        # reset at16504. Retain the independently captured owner across that
        # native store; other transmit accesses still require descriptor[0]=SP.
        expected_stack = 0 if pc == 0x16504 else sp
        if (pc == 0x16504 and (self.owner is None and not adc_cleanup
                             or self.owner is not None and self.owner['sp'] != sp)
                or not self._descriptor_valid(sp, selected, (expected_stack,))):
            self._fail('unsupported descriptor control/flags/callbacks or active transaction')
        if self.owner is not None and self.owner['sp'] != sp:
            self._fail('foreign native transaction stack')
        return context

    def _retired_status_candidate(self, address, width, operation):
        """An original poll can resume after another task retires the wire.

        164D0 checks the owner, then 164D4 and164DA read STATUS separately.
        A task switch after the owner check can clear both ownership and the
        clock request. Either read observes the now empty controller;
        original164E2/164CE then rechecks arbitration. It owns no transfer.
        """
        mask = self.machine.board.requested_clock_mask
        adc = getattr(self, 'adc', None)
        return (operation == 'read' and type(address) is int and address == BASE+4
                and type(width) is int and width == 2
                and type(mask) is int and 0 <= mask <= 0xFFFF and not mask & 0x10
                and self.machine.cpu.reg(15) in (0x164D4, 0x164DA)
                and self.initialized is True and self.phase == 'idle'
                and self.owner is None and self.pending is None
                and not self.tx_queue and not self.rx_tokens
                and (adc is None or adc.phase == 'idle' and adc.pending is None
                     and not adc.tx_bytes and not adc.rx_bytes)
                and not any(endpoint.active for endpoint in
                            (self.receive_error, self.material_reply, self.query_reply)))


    def _full_battery_wire(self):
        """Cheap shared-wire invariant; quiet epochs do not scan journals."""
        from .serial_adc import SerialAdc
        adc = getattr(self, 'adc', None)
        if (type(adc) is not SerialAdc or adc.machine is not self.machine
                or adc.transport is not self
                or adc.phase not in ('idle', 'queue', 'busy', 'complete', 'error')
                or self.phase not in ('uninitialized', 'idle', 'queue', 'busy', 'complete')):
            raise ValueError('Invalid full-battery shared-wire endpoint/phase')
        generic = (self.owner is not None or self.pending is not None
            or self.tx_queue or self.rx_tokens
            or self.phase in ('queue', 'busy', 'complete'))
        if generic:
            pin = self.machine.board.configuration.get(0x06008020)
            allowed = (3, 0x8003) if self.phase == 'complete' else (0x8003,)
            if (self.initialized is not True or type(self.owner) is not dict
                    or adc.phase != 'idle'
                    or type(pin) is not int or pin not in allowed
                    or any(endpoint.active for endpoint in
                           (self.receive_error, self.material_reply, self.query_reply))):
                raise ValueError('Invalid shared ADC/slot-two wire ownership or chip select')
        return adc

    def _adc_route(self, address, width, operation):
        """Select the native second CS lane without interpreting its bytes.

        Active generic ownership wins through the final controller reset, even
        after its native callback deasserts CS. The independent ADC conversion
        may continue, but the two endpoints cannot own the wire together.
        """
        if not getattr(getattr(self.machine, 'profile', None), 'virtual_full_battery', False):
            return None
        from .serial_adc import SerialAdc
        adc = getattr(self, 'adc', None)
        if type(adc) is not SerialAdc or adc.machine is not self.machine or adc.transport is not self:
            self._fail('full-battery SPI endpoint ownership changed')
        try:
            adc.validate_state()
            self._full_battery_wire()
        except ValueError as error:
            self._fail(str(error))
        if any(endpoint.active for endpoint in
                (self.receive_error, self.material_reply, self.query_reply)):
            self._fail('another serial endpoint owns the shared wire')
        pc = self.machine.context()['pc']
        generic = self.owner is not None
        # The original copied TX routine retains its actual selection in R4.
        # Validate all of that routine's accesses before choosing either lane,
        # so a changed selection cannot fall back into ADC command semantics.
        native_tx = ROUTINE_START <= pc < ROUTINE_START + ROUTINE_SIZE
        pin = self.machine.board.configuration.get(0x06008020)
        slot_two_asserted = type(pin) is int and bool(pin & 0x8000)
        if generic or native_tx or slot_two_asserted:
            adc_cleanup = (pc == 0x16504 and self.owner is None
                and self.machine.cpu.reg(4) == DESCRIPTOR
                and adc.phase in ('complete', 'error') and adc.pending is not None)
            self._context(address, width, operation, adc_cleanup=adc_cleanup)
            selected = self.machine.cpu.reg(4)
            if slot_two_asserted and (pin != 0x8003 or selected != DESCRIPTOR + 0x10):
                self._fail('asserted slot-two chip select conflicts with native selection')
            if generic and selected != DESCRIPTOR + 0x10:
                self._fail('active slot-two transport lost its native selection')
            if selected == DESCRIPTOR + 0x10:
                if adc.phase != 'idle':
                    self._fail('ADC and slot-two transport overlap on the shared wire')
                lease = self.machine.device_transaction
                if (self.machine.pending is not None or lease is not None and not
                        (operation == 'write' and type(lease) is tuple and len(lease) == 3
                         and lease[0] is self.machine.board
                         and type(lease[1]) is int and type(lease[2]) is int
                         and lease[1:] == (address, address + width))):
                    self._fail('foreign pending work or architectural device transaction')
                # Original B2BC10 asserts8003 before queue/data/status; B2BC08
                # deasserts3 before16504. This is a virtual device-select
                # contract, not an inferred peripheral response or identity.
                expected = 3 if pc == 0x16504 else 0x8003
                if self.machine.board.configuration.get(0x06008020) != expected:
                    self._fail('slot-two native chip select is not in its required state')
                return None
        return adc

    def _recover_full_battery_initialization(self):
        """Recover only a real prior common reset at a validated queue store.

        Older full-ADC archives retained their controller0200 cleanups only in
        the ADC journal. No restore-time defaults or guest memory are changed.
        """
        adc = getattr(self, 'adc', None)
        return (getattr(getattr(self.machine, 'profile', None), 'virtual_full_battery', False)
            and self.phase == 'uninitialized' and self.initialized is False
            and self.owner is None and self.pending is None and not self.tx_queue
            and not self.rx_tokens and not self.history
            and self.transfer_count == self.total_bytes == self.cancelled_transfers == 0
            and adc is not None and adc.phase == 'idle' and adc.calls > 0
            and adc.history and adc.history[-1]['cleanup_ticks'] <= self.elapsed_ticks
            and adc.history[-1]['cleanup_epoch'] <= self.epochs)

    def read(self, address, width):
        if self._retired_status_candidate(address, width, 'read'):
            self._context(address, width, 'read', retired_status=True)
            # All endpoints are independently validated idle and empty above.
            # This is STATUS occupancy only, never a payload or a completion.
            return 0
        adc = self._adc_route(address, width, 'read')
        if adc is not None:
            return adc.read(address, width)
        query = self._query()
        if query.owns_site(address):
            return query.read(address,width)
        reply = self._material()
        if reply.owns_site(address):
            return reply.read(address,width)
        if self.receive_error.owns_site(address):
            return self.receive_error.read(address,width)
        if self.receive_error.active:
            self._fail('E0 receive transaction owns the transport bus')
        self._context(address, width, 'read')
        if not self.initialized or self.owner is None:
            self._fail('read without an initialized owned transmit transaction')
        if address == BASE + 4:
            # The original consumers inspect only RX count, TX full and bit 11.
            # Unassigned bits are virtual zero; bit 11 is never invented as an IRQ/error.
            return len(self.rx_tokens) | (0x8000 if len(self.tx_queue) == CAPACITY else 0)
        if self.pending is not None or self.phase != 'queue':
            self._fail('RX payload is unknown; only native pre-transfer discard is supported')
        if self.rx_tokens:
            self.rx_tokens.pop(0)
        # At 16486 this is immediately overwritten by LDRH status at 16488.
        # Zero is a virtual discarded token value, not a peripheral response.
        return 0

    def write(self, address, width, value):
        adc = self._adc_route(address, width, 'write')
        if adc is not None:
            result = adc.write(address, width, value)
            if address == BASE and value == 0x200:
                # This is the same physical controller reset for both native
                # descriptors. Conversion state remains owned by the ADC.
                self.initialized = True
                self.phase = 'idle'
            return result
        query = self._query()
        if query.owns_site(address):
            return query.write(address,width,value)
        reply = self._material()
        if reply.owns_site(address):
            return reply.write(address,width,value)
        if self.receive_error.owns_site(address):
            return self.receive_error.write(address,width,value)
        if self.receive_error.active:
            self._fail('E0 receive transaction owns the transport bus')
        context = self._context(address, width, 'write')
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            self._fail('halfword command/data value outside original width')
        pc = context['pc']
        if address == BASE:
            if pc in (0x03B7563C, 0x16504):
                if value != 0x200:
                    self._fail('unsupported reset/control command')
                if pc == 0x16504 and self.phase == 'complete':
                    record = self.history[-1] if self.history else None
                    if (record is None or record['sp'] != self.owner['sp']
                            or record['source'] != self.owner['source']
                            or record['count'] != self.owner['count']
                            or record['cleanup_ticks'] is not None):
                        self._fail('native cleanup does not own the completed final TX chunk')
                    # This is the original controller-reset boundary. Later
                    # EA admission also checks its caller frame and the native
                    # clock-clear path; this event alone is not a guest return.
                    record['cleanup_ticks'] = self.elapsed_ticks
                    record['cleanup_epoch'] = self.epochs
                self.cancelled_transfers += self.pending is not None
                self.initialized = True
                self.phase = 'idle'
                self.tx_queue.clear()
                self.rx_tokens.clear()
                self.pending = self.owner = None
                return
            recover = (not self.initialized and pc == 0x16480
                       and self._recover_full_battery_initialization())
            if not self.initialized and not recover:
                self._fail('transfer before original startup initialization')
            if pc == 0x16480:
                if value != 0 or self.pending is not None or self.tx_queue:
                    self._fail('queue command overlaps unfinished transmit work')
                sp = context['sp']
                source = int.from_bytes(self.machine.read(sp, 4), 'little')
                count = int.from_bytes(self.machine.read(sp+8, 4), 'little')
                if not self._ram(source, count):
                    self._fail('transmit buffer outside bounded ordinary RAM')
                # Source/frame/count and the entire route were checked before
                # publishing either recovered initialization or a new owner.
                self.initialized = True
                self.owner = dict(sp=sp, source=source, count=count)
                self.phase = 'queue'
                return
            if (pc != 0x164B4 or value != 1 or self.phase != 'queue'
                    or self.owner is None or self.pending is not None
                    or not self.tx_queue or self.rx_tokens):
                self._fail('unsupported start command or unfinished RX/TX ownership')
            self.pending = dict(remaining_ticks=COMPLETION_TICKS, data=list(self.tx_queue),
                                owner=dict(self.owner), started_epoch=self.epochs,
                                started_ticks=self.elapsed_ticks)
            self.phase = 'busy'
            return
        if (self.phase != 'queue' or self.owner is None or self.pending is not None
                or len(self.tx_queue) >= CAPACITY or value > 255):
            self._fail('unowned/full TX queue or non-byte payload')
        index = len(self.tx_queue)
        pointer = int.from_bytes(self.machine.read(context['sp']+0x14, 4), 'little')
        if (index >= self.owner['count'] or pointer != self.owner['source'] + index + 1
                or self.machine.read(self.owner['source']+index, 1) != bytes([value])):
            self._fail('native transmit buffer/payload ownership changed')
        self.tx_queue.append(value)

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT756 serial FIFO ticks must be a nonnegative integer')
        if not ticks:
            return
        query = self._query()
        reply = self._material()
        adc = None
        if getattr(self.machine.profile, 'virtual_full_battery', False):
            from .serial_adc import SerialAdc
            adc = getattr(self, 'adc', None)
            if type(adc) is not SerialAdc or adc.machine is not self.machine or adc.transport is not self:
                self._fail('full-battery SPI endpoint ownership changed')
        if adc is not None:
            try:
                self._full_battery_wire()
                if self.owner is not None:
                    self.validate_state()
            except ValueError as error:
                self._fail(str(error))
        has_pending = (self.pending is not None or self.receive_error.pending is not None
                       or reply.pending is not None or query.pending is not None
                       or adc is not None and adc.phase == 'busy')
        if has_pending and not self.machine.board.requested_clock_mask & 0x10:
            self._fail('pending transfer lost its native clock request')
        self.elapsed_ticks += ticks
        self.epochs += 1
        self.receive_error.advance(ticks)
        reply.observe_epoch()
        query.observe_epoch()
        if adc is not None:
            adc.observe_epoch()
        if self.pending is None:
            return
        self.pending['remaining_ticks'] = max(0, self.pending['remaining_ticks'] - ticks)
        if self.pending['remaining_ticks']:
            return
        data = self.pending['data']
        if self.rx_tokens or self.tx_queue != data:
            self._fail('pending transfer queues changed before completion')
        record = dict(data=list(data), count=len(data), source=self.owner['source'],
                      sp=self.owner['sp'], started_epoch=self.pending['started_epoch'],
                      started_ticks=self.pending['started_ticks'], completed_epoch=self.epochs,
                      completed_ticks=self.elapsed_ticks, cleanup_ticks=None, cleanup_epoch=None)
        self.rx_tokens = [None] * len(data)
        self.tx_queue.clear()
        self.pending = None
        self.phase = 'complete'
        self.transfer_count += 1
        self.total_bytes += len(data)
        self.history.append(record)
        self.machine.trace('serial_fifo', 'virtual_transport_complete', policy=POLICY, **record)

    def validate_state(self):
        if getattr(self.machine.profile, 'virtual_full_battery', False):
            from .serial_adc import SerialAdc
            if type(getattr(self, 'adc', None)) is not SerialAdc:
                raise ValueError('Invalid full-battery serial endpoint')
            self.adc.validate_state()
        elif hasattr(self, 'adc'):
            raise ValueError('Disabled full-battery profile has an ADC component')
        def integer(value, lower=0, upper=None):
            return type(value) is int and lower <= value and (upper is None or value <= upper)

        def valid_owner(owner):
            return (type(owner) is dict and set(owner) == {'sp', 'source', 'count'}
                    and integer(owner['sp']) and not owner['sp'] & 3
                    and self._ram(owner['sp'], 0x30)
                    and self._ram(owner['source'], owner['count']))

        if (type(self.initialized) is not bool or self.phase not in
                ('uninitialized', 'idle', 'queue', 'busy', 'complete')
                or type(self.tx_queue) is not list or len(self.tx_queue) > CAPACITY
                or any(not integer(value, 0, 255) for value in self.tx_queue)
                or type(self.rx_tokens) is not list or len(self.rx_tokens) > CAPACITY
                or any(token is not None for token in self.rx_tokens)
                or any(not integer(getattr(self, field)) for field in
                       ('elapsed_ticks', 'epochs', 'transfer_count', 'total_bytes', 'cancelled_transfers'))
                or self.epochs > self.elapsed_ticks
                or not self.transfer_count <= self.total_bytes <= CAPACITY*self.transfer_count
                or self.owner is not None and not valid_owner(self.owner)
                or self.owner is not None and len(self.tx_queue) > self.owner['count']
                or self.initialized != (self.phase != 'uninitialized')
                or self.phase in ('uninitialized', 'idle') and
                   (self.owner is not None or self.tx_queue or self.rx_tokens or self.pending is not None)
                or self.phase in ('queue', 'busy', 'complete') and self.owner is None
                or self.phase == 'complete' and self.tx_queue
                or (self.pending is not None) != (self.phase == 'busy')):
            raise ValueError('Invalid OT756 serial FIFO state/ownership')
        if self.pending is not None:
            pending = self.pending
            if (type(pending) is not dict or set(pending) !=
                    {'remaining_ticks', 'data', 'owner', 'started_epoch', 'started_ticks'}
                    or not integer(pending['remaining_ticks'], 1, COMPLETION_TICKS)
                    or not valid_owner(pending['owner']) or pending['owner'] != self.owner
                    or not self.tx_queue or self.rx_tokens
                    or type(pending['data']) is not list or pending['data'] != self.tx_queue
                    or any(not integer(value, 0, 255) for value in pending['data'])
                    or not self.machine.board.requested_clock_mask & 0x10
                    or type(pending['started_epoch']) is not int or pending['started_epoch'] != self.epochs
                    or type(pending['started_ticks']) is not int or pending['started_ticks'] != self.elapsed_ticks):
                raise ValueError('Invalid OT756 pending serial FIFO transfer')
        if self.owner is not None:
            firmware = getattr(self.machine, 'firmware', None)
            if self.firmware is None and firmware is not None and firmware.sha256 == IMAGE_SHA256:
                self.firmware = firmware
            selected = int.from_bytes(self.machine.read(DESCRIPTOR+0x20, 4), 'little')
            if (firmware is not self.firmware or firmware is None or not self.machine.remapped
                    or self.machine.read(ROUTINE_START, ROUTINE_SIZE) !=
                       firmware.data[ROUTINE_RAW:ROUTINE_RAW+ROUTINE_SIZE]
                    or not self._descriptor_valid(self.owner['sp'], selected,
                        (self.owner['sp'], 0) if self.phase == 'complete' else (self.owner['sp'],))):
                raise ValueError('Invalid OT756 saved serial FIFO code/descriptor ownership')
        if (not isinstance(self.history, deque) or self.history.maxlen != 32
                or len(self.history) != min(self.transfer_count, 32)):
            raise ValueError('Invalid OT756 serial FIFO history')
        previous_epoch = -1
        history_bytes = 0
        fields = {'data', 'count', 'source', 'sp', 'started_epoch', 'started_ticks',
                  'completed_epoch', 'completed_ticks', 'cleanup_epoch', 'cleanup_ticks'}
        for record in self.history:
            if (type(record) is not dict or set(record) != fields or type(record['data']) is not list
                    or any(not integer(record[name]) for name in fields - {'data','cleanup_epoch','cleanup_ticks'})
                    or not integer(record['count'], 1, CAPACITY)
                    or len(record['data']) != record['count']
                    or any(not integer(value, 0, 255) for value in record['data'])
                    or not self._ram(record['source'], record['count'])
                    or not integer(record['sp']) or record['sp'] & 3 or not self._ram(record['sp'], 0x30)
                    or not integer(record['started_epoch'], 0, record['completed_epoch']-1)
                    or not integer(record['completed_epoch'], previous_epoch+1, self.epochs)
                    or not integer(record['started_ticks'], 0, record['completed_ticks']-1)
                    or not integer(record['completed_ticks'], 0, self.elapsed_ticks)):
                raise ValueError('Invalid OT756 serial FIFO history record')
            if (record['cleanup_ticks'] is None) != (record['cleanup_epoch'] is None) or (
                    record['cleanup_ticks'] is not None and
                    (not integer(record['cleanup_ticks'], record['completed_ticks'], self.elapsed_ticks)
                     or not integer(record['cleanup_epoch'], record['completed_epoch'], self.epochs)
                     or record['cleanup_epoch'] > record['cleanup_ticks'])):
                raise ValueError('Invalid OT756 native serial FIFO cleanup proof')
            previous_epoch = record['completed_epoch']
            history_bytes += record['count']
        if (self.total_bytes < history_bytes
                or self.transfer_count <= 32 and self.total_bytes != history_bytes
                or self.rx_tokens and (not self.history or len(self.rx_tokens) > self.history[-1]['count'])
                or self.phase == 'complete' and
                   (not self.history or len(self.rx_tokens) != self.history[-1]['count']
                    or self.owner['sp'] != self.history[-1]['sp']
                    or self.owner['source'] != self.history[-1]['source'])):
            raise ValueError('Invalid OT756 serial FIFO completion/history totals')
        if getattr(getattr(self.machine, 'profile', None), 'virtual_full_battery', False):
            self._full_battery_wire()
            if (self.owner is not None
                    and self.machine.u32(DESCRIPTOR+0x20) != DESCRIPTOR+0x10):
                raise ValueError('Full-battery generic wire does not own slot two')
        if self.receive_error.machine is not self.machine or self.receive_error.transport is not self:
            raise ValueError('Invalid OT756 E0 serial error transport ownership')
        self.receive_error.validate_state()
        self._material().validate_state()
        self._query().validate_state()

    def summary(self):
        result = dict(policy=POLICY, phase=self.phase, initialized=self.initialized,
                    capacity=CAPACITY, completion_ticks=COMPLETION_TICKS,
                    elapsed_ticks=self.elapsed_ticks, epochs=self.epochs,
                    tx_count=len(self.tx_queue), rx_token_count=len(self.rx_tokens),
                    pending=self.pending, transfer_count=self.transfer_count,
                    total_bytes=self.total_bytes, cancelled_transfers=self.cancelled_transfers,
                    history=list(self.history),
                    receive_error=self.receive_error.summary(),
                    material_reply=self._material().summary(),
                    query_reply=self._query().summary(),
                    coverage='virtual transmit/error transport and optional finite startup/task-query data; other replies unknown')
        if getattr(self.machine.profile, 'virtual_full_battery', False):
            result['adc'] = self.adc.summary()
        return result
