"""OT756 halfword card controller backed by the shared synthetic T=0 card.

Known OT756 halfword byte-controller ABI with shared SimCard T=0 bytes.
Reset/TX latency, one-byte RX visibility and final STATUS acknowledgement are
virtual policies, not recovered electrical timing. No guest RAM/CPU writes,
native callbacks, GPIO/presence flags, radio replies or forced CPU exceptions.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap
from phoneemu.sim_card import SimCard

POLICY = 'ot756-card-byte-transport-v1'
C300, TX, C30C, C310 = 0x0600C300, 0x0600C308, 0x0600C30C, 0x0600C310
STATUS, RX, C31C, COUNT, CLOCK8 = 0x0600C314, 0x0600C318, 0x0600C31C, 0x0600C320, 0x06000008
STORED = (C300, C30C, C310, C31C, CLOCK8)
REGISTERS = (*STORED, TX, STATUS, RX, COUNT)
PULSE, IRQ_SOURCE, IRQ_OWNER, IRQ_VECTOR, IRQ_ENTRY = 0x06000800, 8, 'card-byte-transport', 0x3C328, 0x03B46071
MAX_BURST, MAX_CARD_RX = 16, 1024
CARD_CONFIG = dict(inserted=False, operator_name='OT756 Lab',
                   imsi='001010756000001', iccid='89010000000756000001',
                   pin='1234', pin_required=False)
FIELDS = {'machine', 'bank', 'card', 'powered', 'reset_phase', 'last_ticks',
          'last_epoch', 'last_entry', 'reset_generation', 'tx_generation', 'serviced',
          'tx', 'tx_started', 'pending', 'event', 'receipt', 'history', 'irq_owned'}
CARD_FIELDS = {'config', 'trace', 'inserted', 'operator_name', 'pin', 'pin_required',
               'pin_verified', 'retries', 'files', 'records', 'invalidated',
               'terminal_profile', 'directory', 'selected', 'response', 'header',
               'data', 'rx', 'pending_data', 'transactions', 'read_files', 'resets'}


class CardChannelTransport:
    def __init__(self, machine, bank):
        self.machine, self.bank = machine, bank
        self.card = SimCard(CARD_CONFIG, trace=machine.trace)
        self.powered, self.reset_phase = False, 'off'
        self.last_ticks = self.last_epoch = self.last_entry = 0
        self.reset_generation = self.tx_generation = self.serviced = 0
        self.tx, self.tx_started = [], False
        self.pending = self.event = self.receipt = None
        self.history, self.irq_owned = deque(maxlen=32), False
        # Constructor deliberately does not register source8 or reset the card.

    @staticmethod
    def handles(address):
        return type(address) is int and address in REGISTERS

    def _fail(self, message):
        raise Trap('OT756 card byte transport: ' + message)

    def _attachment(self):
        from ot756.board import Board
        from ot756.card_channel_config import CardChannelConfig
        b = getattr(self.machine, 'board', None)
        if (type(b) is not Board or b.machine is not self.machine
                or getattr(b, 'card_channel_transport', None) is not self
                or type(self.bank) is not CardChannelConfig or self.bank.machine is not self.machine
                or getattr(b, 'card_channel_config', None) is not self.bank):
            self._fail('typed shared Board/bank/transport ownership changed')
        return b

    def _values(self):
        # The sole current backing is bank.configuration. A cold access may
        # prepare the actual completed Aux snapshot, without committing it yet.
        self.bank._structure()
        return dict(self.bank.configuration if self.bank.initialized else self.bank._seed())

    def _commit_values(self, values):
        if self.bank.initialized:
            self.bank.configuration.clear()
            self.bank.configuration.update(values)
        else:
            self.bank.configuration = dict(values)
            self.bank.initialized = True

    def _irq_preflight(self):
        from ot756.interrupts import InterruptController
        from ot756.rom_library import RomLibrary
        b = self._attachment()
        lib = getattr(self.machine, 'rom_library', None)
        if type(lib) is not RomLibrary or lib.machine is not self.machine:
            self._fail('foreign supported-image service')
        lib._image()
        self.bank._structure()
        irq = b.interrupts
        if type(irq) is not InterruptController:
            self._fail('foreign IRQ controller')
        owner = irq.owners.get(IRQ_SOURCE)
        if (owner not in (None, IRQ_OWNER) or (owner == IRQ_OWNER) != self.irq_owned
                or owner is None and irq.causes & (1<<IRQ_SOURCE)):
            self._fail('foreign or incoherent source8 ownership')
        ready = (self.machine.u32(IRQ_VECTOR) == IRQ_ENTRY
                 and type(irq.configuration[IRQ_SOURCE]) is int
                 and 0 <= irq.configuration[IRQ_SOURCE] <= 0x3F
                 and irq.initialization_control == 0 and irq.fiq_selection == 0)
        if self.irq_owned and not ready:
            self._fail('owned source8 native vector/configuration disappeared')
        if ready:
            # Identity of the original status/dispatch/final-poll consumer only;
            # no caller or live PC is an admission requirement for this bus.
            lib._original(0x03B46070, 0x4C)
        return irq, ready

    def _sync_irq(self, irq, ready):
        if ready and not self.irq_owned:
            irq.register_source(IRQ_SOURCE, IRQ_OWNER)
            self.irq_owned = True
        if self.irq_owned:
            irq.set_source(IRQ_SOURCE, self.irq_asserted, owner=IRQ_OWNER)

    @property
    def irq_asserted(self):
        event = self.event
        mask = self.bank.configuration.get(C31C, 0)
        return bool(self.powered and event is not None and not event['consumed']
                    and mask & (1 if event['kind'] == 'rx' else 2))

    def _preflight(self, address=None, width=None, value=None, *, write=False, entry=None):
        from ot756.rom_library import RomLibrary
        self.validate_state()
        b = self._attachment()
        m = self.machine
        lib = getattr(m, 'rom_library', None)
        if type(lib) is not RomLibrary or lib.machine is not m:
            self._fail('foreign supported-image service')
        lib._image()
        entry = m.instruction_entries if entry is None else entry
        if (type(entry) is not int or entry < self.last_entry
                or entry != m.instruction_entries or m.pending is not None):
            self._fail('pending work or nonmonotonic actual instruction entry')
        if address is not None:
            pulse = write and address == PULSE and type(value) is int and value in (0x100,0x200)
            if (not self.handles(address) and not pulse or type(width) is not int or width != 2
                    or write and (type(value) is not int or not 0 <= value <= 0xFFFF)):
                self._fail('known aligned halfword address/typed value required')
            lease = m.device_transaction
            if lease is not None and (not write or type(lease) is not tuple or len(lease) != 3
                    or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                    or lease[1:] != (address, address+2)):
                self._fail('foreign bus transaction')
        elif m.device_transaction is not None:
            self._fail('foreign bus transaction')
        if (self.last_ticks != b.timers.elapsed_ticks or self.last_epoch != b.timers.epochs):
            self._fail('device observer has not consumed the current actual epoch')
        irq, ready = self._irq_preflight()
        return entry, irq, ready

    def _replay(self, operation, address, value, entry):
        r = self.receipt
        if r is None or r['entry'] != entry:
            return None
        if (r['operation'], r['address']) != (operation, address) or operation != 'read' and r['value'] != value:
            self._fail('pre-retirement bus replay changed')
        return r

    def _remember(self, operation, address, value, entry):
        self.last_entry = entry
        self.receipt = dict(operation=operation, address=address, value=value, entry=entry)

    def _journal(self, kind, entry, **values):
        row=dict(kind=kind,ticks=self.last_ticks,epoch=self.last_epoch,entry=entry,**values)
        self.history.append(row)
        return row

    def _emit_journal(self,row):
        self.machine.trace('card_channel',row['kind'],
                           **{key:value for key,value in row.items() if key!='kind'})

    def _clear_wire(self):
        self.pending = self.event = None
        self.tx.clear()
        self.tx_started = False
        self.card.header.clear(); self.card.data.clear(); self.card.rx.clear()
        self.card.pending_data = 0

    def command_pulse(self, value):
        if type(value) is not int or value not in (0x100, 0x200):
            self._fail('known accepted native card power pulse required')
        # Caller integration must preflight this alongside Power/Aux ownership,
        # before accepting the real shared06000800 write. No backing is changed.
        entry, irq, ready = self._preflight(PULSE, 2, value, write=True)
        if self._replay('pulse', PULSE, value, entry) is not None:
            return
        values = self._values()
        self._commit_values(values)
        self.powered = value == 0x200
        if not self.powered:
            self._clear_wire(); self.reset_phase = 'off'
        self._remember('pulse', PULSE, value, entry)
        row=self._journal('power', entry, value=value)
        self._sync_irq(irq, ready)
        self._emit_journal(row)

    def read(self, address, width):
        entry, irq, ready = self._preflight(address, width)
        replay = self._replay('read', address, None, entry)
        if replay is not None:
            return replay['value']
        values, e = self._values(), self.event
        retire = select = consume = False
        row=None
        if address in STORED:
            value = values[address]
        elif address == COUNT:
            value = 0x100 if e is not None and e['kind'] == 'rx' and not e['consumed'] else 0
        elif address == STATUS:
            if e is None:
                value = 0x8000
            elif e['consumed']:
                value, retire = 0x8000, True
            else:
                value, select, consume = (1 if e['kind'] == 'rx' else 2), True, e['kind'] == 'tx'
        elif address == RX:
            if e is None or e['kind'] != 'rx' or e['consumed']:
                self._fail('empty receive window')
            value, select, consume = e['value'], True, True
        else:
            self._fail('TX aperture is write-only')
        self._commit_values(values)
        if retire:
            row=self._journal('retired', entry, event_kind=e['kind'], generation=e['generation'], value=e['value'])
            self.serviced += 1; self.event = None
        elif e is not None:
            if select: e['selected'] = True
            if consume: e['consumed'] = True
        self._remember('read', address, value, entry)
        self._sync_irq(irq, ready)
        if row is not None:self._emit_journal(row)
        return value

    def _pending(self, kind, entry, data):
        return dict(kind=kind, entry=entry, ticks=self.last_ticks, epoch=self.last_epoch, data=data)

    def write(self, address, width, value):
        entry, irq, ready = self._preflight(address, width, value, write=True)
        if self._replay('write', address, value, entry) is not None:
            return
        values = self._values()
        action, phase, pending, started = None, self.reset_phase, self.pending, self.tx_started
        if address == TX:
            if (not self.powered or phase != 'active' or pending is not None or self.event is not None
                    or self.card.rx or started or len(self.tx) >= MAX_BURST or value > 255):
                self._fail('inactive, overlapping, overflowing or nonbyte TX')
            action = 'byte'
        elif address in STORED:
            if address == C300 and self.powered:
                if value & 3 == 0:
                    if not value & 0x80:
                        action, phase, pending, started = 'assert', 'asserted', None, False
                    elif phase == 'asserted':
                        phase = 'pulse'
                elif value & 3 == 3 and phase == 'pulse':
                    if pending is not None or self.event is not None or self.tx:
                        self._fail('reset release overlaps owned wire work')
                    pending, phase = self._pending('reset', entry, ()), 'released'
                elif self.tx:
                    if pending is not None or self.event is not None:
                        self._fail('TX controls overlap an event')
                    if not started and value & 0x100 and not value & 0x400:
                        started = True
                    elif started and value & 0x400:
                        pending = self._pending('tx', entry, tuple(self.tx))
                    else:
                        self._fail('native TX control order requires bit100 then bit400')
            values[address] = value
        else:
            self._fail('status/count/RX apertures are read-only')
        self._commit_values(values)
        if action == 'assert': self._clear_wire()
        elif action == 'byte': self.tx.append(value)
        self.reset_phase, self.pending, self.tx_started = phase, pending, started
        self._remember('write', address, value, entry)
        self._sync_irq(irq, ready)

    @staticmethod
    def validate_durable(value):
        """Validate only card data retained across a fresh phone reset."""
        baseline=SimCard(CARD_CONFIG)
        if (type(value)is not dict or set(value)!={'inserted','files','invalidated','pin_required','retries'}
                or any(type(value[k])is not bool for k in ('inserted','pin_required'))
                or type(value['retries'])is not int or not 0<=value['retries']<=3
                or type(value['files'])is not dict or set(value['files'])!=set(baseline.files)
                or any(type(k)is not int or type(v)is not bytes or len(v)!=len(baseline.files[k])
                       for k,v in value['files'].items())
                or type(value['invalidated'])is not set or not value['invalidated']<=value['files'].keys()
                or any(type(k)is not int for k in value['invalidated'])):
            raise ValueError('Invalid OT756 persistent SIM data')

    def durable_state(self):
        self.validate_state()
        value=dict(inserted=self.card.inserted,files=dict(self.card.files),
                   invalidated=set(self.card.invalidated),pin_required=self.card.pin_required,
                   retries=self.card.retries)
        self.validate_durable(value)
        return value

    def adopt_durable(self,value):
        """Host-only fresh-reset handoff, with no card reset or ATR."""
        self.validate_state();self.validate_durable(value)
        if (self.machine.instruction_entries!=0 or self.last_ticks or self.last_epoch or self.last_entry
                or self.powered or self.reset_phase!='off' or self.reset_generation or self.tx_generation
                or self.serviced or self.tx or self.tx_started or self.pending is not None or self.event is not None
                or self.receipt is not None or self.history or self.irq_owned or self.bank.initialized):
            self._fail('persistent card handoff requires a pristine fresh phone')
        self.card.files=dict(value['files'])
        self.card.invalidated=set(value['invalidated'])
        self.card.pin_required=value['pin_required']
        self.card.pin_verified=not self.card.pin_required
        self.card.retries=value['retries']
        self.card.set_inserted(value['inserted'])

    def _clone_card(self,events):
        # Shared backend trace is buffered while planning. A rejected operation
        # emits no card command/ATR and mutates no live backend/clock state.
        def collect(*args,**fields):
            if (len(events)>=64 or len(args)!=2 or args[0]!='sim'
                    or type(args[1])is not str or not args[1] or len(args[1])>64 or not args[1].isascii()
                    or len(fields)>12 or any(type(key)is not str or len(key)>64
                        or key in ('category','event') or type(value) not in (str,int,bool,type(None))
                        or type(value)is str and len(value)>4096 for key,value in fields.items())):
                self._fail('bounded shared-card trace exhausted or changed')
            events.append((args,dict(fields)))
        clone = SimCard(CARD_CONFIG,trace=collect)
        for key, value in vars(self.card).items():
            if key != 'trace': setattr(clone, key, deepcopy(value))
        return clone

    def advance(self, ticks, epoch):
        """Normal observer only; no CPU opportunity/clock is created here."""
        self.validate_state()
        b = self._attachment(); m = self.machine; entry = m.instruction_entries
        if (type(ticks) is not int or type(epoch) is not int or type(entry) is not int
                or ticks != b.timers.elapsed_ticks or epoch != b.timers.epochs
                or ticks < self.last_ticks or epoch < self.last_epoch or entry < self.last_entry
                or epoch > ticks or (ticks == self.last_ticks) != (epoch == self.last_epoch)):
            self._fail('incoherent actual device clock')
        irq, ready = self._irq_preflight()
        if ticks == self.last_ticks:
            return  # No masked/read/same-epoch operation creates another event.
        p, backend = self.pending, None
        backend_events=[];rows=[]
        complete = p is not None and entry > p['entry'] and ticks > p['ticks'] and epoch > p['epoch']
        if complete:
            backend = self._clone_card(backend_events)
            if p['kind'] == 'reset': backend.reset()
            else:
                for byte in p['data']: backend.transmit(byte)
            if len(backend.rx) > MAX_CARD_RX:
                self._fail('bounded shared-card response exhausted')
        self.last_ticks, self.last_epoch, self.last_entry = ticks, epoch, entry
        if complete:
            for key, value in vars(backend).items():
                if key != 'trace': setattr(self.card, key, value)
            if p['kind'] == 'reset':
                self.reset_generation += 1; self.reset_phase = 'active'
                rows.append(self._journal('reset', entry, generation=self.reset_generation, inserted=self.card.inserted))
            else:
                self.tx_generation += 1
                rows.append(self._journal('tx', entry, generation=self.tx_generation, data=p['data']))
                self.event = self._event('tx', None, entry)
                self.tx.clear(); self.tx_started = False
            self.pending = None
        if (self.powered and self.reset_phase == 'active' and self.pending is None
                and self.event is None and self.card.rx
                and (self.receipt is None or entry > self.receipt['entry'])):
            self.event = self._event('rx', self.card.rx.popleft(), entry)
        self._sync_irq(irq, ready)
        # Only committed work reaches the external diagnostic sink, exactly once.
        for args,fields in backend_events:m.trace(*args,**fields)
        for row in rows:self._emit_journal(row)

    def _event(self, kind, value, entry):
        return dict(kind=kind, generation=self.serviced+1, value=value, selected=False,
                    consumed=False, ticks=self.last_ticks, epoch=self.last_epoch, entry=entry)

    def set_inserted(self, inserted):
        self.validate_state()
        if type(inserted) is not bool:
            self._fail('host presence requires an exact boolean')
        if inserted == self.card.inserted: return
        if self.machine.instruction_entries != 0 or self.last_entry != 0:
            self._fail('host presence changes require a fresh CPU reset handoff')
        if (self.pending is not None or self.event is not None or self.tx or self.card.rx
                or self.card.header or self.card.data or self.card.pending_data):
            self._fail('host presence change during active wire/T=0 data is unsupported')
        self.card.set_inserted(inserted)
        # No reset/ATR, counter advance, source registration, GPIO or native flag.

    def _validate_card(self):
        c, baseline = self.card, SimCard(CARD_CONFIG)
        if (type(c) is not SimCard or set(vars(c)) != CARD_FIELDS or c.config != CARD_CONFIG
                or type(c.config) is not dict or any(type(c.config[k]) is not type(v) for k,v in CARD_CONFIG.items())
                or type(c.operator_name) is not str or c.operator_name != baseline.operator_name
                or type(c.pin) is not str or c.pin != baseline.pin
                or any(type(getattr(c,k)) is not bool for k in ('inserted','pin_required','pin_verified'))
                or type(c.retries) is not int or not 0 <= c.retries <= 3
                or type(c.files) is not dict or set(c.files) != set(baseline.files)
                or any(type(k) is not int or type(v) is not bytes or len(v) != len(baseline.files[k])
                       for k,v in c.files.items())
                or type(c.records) is not dict or c.records != baseline.records
                or any(type(k) is not int or type(v) is not int for k,v in c.records.items())
                or type(c.invalidated) is not set or not c.invalidated <= c.files.keys()
                or any(type(k) is not int for k in c.invalidated)
                or type(c.terminal_profile) is not bytes or len(c.terminal_profile) > 255
                or type(c.directory) is not int or c.directory not in (0x3F00,0x7F10,0x7F20)
                or type(c.selected) is not int or c.selected not in (*c.files,0x3F00,0x7F10,0x7F20)
                or type(c.response) is not bytes or len(c.response) not in (0,15,22)
                or type(c.header) is not bytearray or len(c.header) > 5
                or type(c.data) is not bytearray or type(c.pending_data) is not int
                or not 0 <= len(c.data) <= c.pending_data <= 255
                or type(c.rx) is not deque or c.rx.maxlen is not None or len(c.rx) > MAX_CARD_RX
                or any(type(v) is not int or not 0 <= v <= 255 for v in c.rx)
                or any(type(getattr(c,k)) is not int or getattr(c,k) < 0 for k in ('transactions','resets'))
                or type(c.read_files) is not dict or any(type(k) is not int or k not in c.files
                    or type(v) is not int or v < 1 for k,v in c.read_files.items())
                or sum(c.read_files.values()) > c.transactions or c.resets > self.reset_generation
                or c.transactions > MAX_BURST*self.tx_generation):
            raise ValueError('Invalid OT756 synthetic SIM fields/files')
        if ((len(c.header) < 5 and (c.data or c.pending_data))
                or len(c.header) == 5 and (c.header[1] not in (0xA4,0xD6,0xDC,0x20,0x26,0x28,0x10,0x88,0xC2)
                    or c.pending_data != c.header[4] or not len(c.data) < c.pending_data)):
            raise ValueError('Invalid OT756 synthetic SIM T=0 progress')

    def validate_state(self):
        """Pure scalar/ref proof. Native vector/code checks belong after mapping."""
        from ot756.card_channel_config import CardChannelConfig
        if (set(vars(self)) != FIELDS or type(self.bank) is not CardChannelConfig
                or self.bank.machine is not self.machine or type(self.bank.initialized) is not bool
                or type(self.bank.configuration) is not dict
                or (set(self.bank.configuration) != set(STORED) if self.bank.initialized else bool(self.bank.configuration))
                or any(type(k) is not int or type(v) is not int or not 0 <= v <= 65535
                       for k,v in self.bank.configuration.items())
                or any(type(getattr(self,k)) is not bool for k in ('powered','tx_started','irq_owned'))
                or type(self.reset_phase) is not str or self.reset_phase not in ('off','asserted','pulse','released','active')
                or any(type(getattr(self,k)) is not int or getattr(self,k) < 0 for k in
                    ('last_ticks','last_epoch','last_entry','reset_generation','tx_generation','serviced'))
                or self.last_epoch > self.last_ticks or type(self.tx) is not list or len(self.tx) > MAX_BURST
                or any(type(v) is not int or not 0 <= v <= 255 for v in self.tx)
                or type(self.history) is not deque or self.history.maxlen != 32):
            raise ValueError('Invalid OT756 card transport fields/shared bank')
        self._validate_card()
        p,e,r = self.pending,self.event,self.receipt
        if p is not None:
            if (type(p) is not dict or set(p) != {'kind','entry','ticks','epoch','data'}
                    or type(p['kind']) is not str or p['kind'] not in ('reset','tx') or type(p['data']) is not tuple
                    or any(type(p[k]) is not int or not 0 <= p[k] <= getattr(self,'last_'+k) for k in ('entry','ticks','epoch'))
                    or p['epoch'] > p['ticks'] or any(type(v) is not int or not 0 <= v <= 255 for v in p['data'])):
                raise ValueError('Invalid OT756 pending SIM wire operation')
            if ((p['kind']=='reset' and (p['data'] != () or self.reset_phase != 'released' or self.tx or self.tx_started))
                    or p['kind']=='tx' and (not 1 <= len(p['data']) <= MAX_BURST or p['data'] != tuple(self.tx)
                                            or not self.tx_started or self.reset_phase != 'active')):
                raise ValueError('Invalid OT756 pending SIM wire owner')
        if e is not None and (type(e) is not dict or set(e) != {'kind','generation','value','selected','consumed','ticks','epoch','entry'}
                or type(e['kind']) is not str or e['kind'] not in ('rx','tx')
                or type(e['generation']) is not int or e['generation'] != self.serviced+1
                or any(type(e[k]) is not bool for k in ('selected','consumed')) or e['consumed'] and not e['selected']
                or e['kind']=='tx' and e['selected'] != e['consumed']
                or (e['value'] is not None if e['kind']=='tx' else type(e['value']) is not int or not 0 <= e['value'] <= 255)
                or any(type(e[k]) is not int or not 0 <= e[k] <= getattr(self,'last_'+k) for k in ('ticks','epoch','entry'))
                or e['epoch'] > e['ticks'] or self.reset_phase != 'active'):
            raise ValueError('Invalid OT756 selected SIM event')
        if r is not None and (type(r) is not dict or set(r) != {'operation','address','value','entry'}
                or type(r['operation']) is not str or r['operation'] not in ('read','write','pulse')
                or type(r['address']) is not int or r['address'] not in (*REGISTERS,PULSE)
                or (r['operation']=='pulse') != (r['address']==PULSE)
                or type(r['value']) is not int or not 0 <= r['value'] <= 65535
                or type(r['entry']) is not int or not 0 <= r['entry'] <= self.last_entry
                or r['operation']=='pulse' and r['value'] not in (0x100,0x200)
                or r['operation']=='read' and r['address']==TX
                or r['operation']=='write' and r['address'] not in (*STORED,TX)
                or r['address'] in (RX,TX) and r['value']>255
                or r['address']==STATUS and r['value'] not in (1,2,0x8000)
                or r['address']==COUNT and r['value'] not in (0,0x100)):
            raise ValueError('Invalid OT756 SIM replay receipt')
        if (p is not None and e is not None or not self.powered and
                (self.reset_phase != 'off' or p is not None or e is not None or self.tx or self.tx_started
                 or self.card.rx or self.card.header or self.card.data or self.card.pending_data)
                or self.tx_started and not self.tx
                or self.reset_phase=='released' and (p is None or p['kind']!='reset')
                or not self.bank.initialized and (self.powered or p is not None or e is not None or self.tx)):
            raise ValueError('Incoherent OT756 SIM protocol owners')
        mutable = [self.tx,self.history,self.bank.configuration,self.card.config,self.card.files,
                   self.card.records,self.card.invalidated,self.card.header,self.card.data,self.card.rx,self.card.read_files]
        mutable += [v for v in (p,e,r) if v is not None]
        previous = (0,0,0)
        journal_keys = {
            'power': {'kind','ticks','epoch','entry','value'},
            'reset': {'kind','ticks','epoch','entry','generation','inserted'},
            'tx': {'kind','ticks','epoch','entry','generation','data'},
            'retired': {'kind','ticks','epoch','entry','event_kind','generation','value'}}
        for row in self.history:
            if type(row) is not dict: raise ValueError('Invalid OT756 SIM journal row')
            mutable.append(row)
            kind = row.get('kind')
            if type(kind) is not str: raise ValueError('Invalid OT756 SIM journal kind')
            expected = journal_keys.get(kind)
            if (expected is None or set(row) != expected
                    or any(type(row[k]) is not int or not previous[i] <= row[k] <= getattr(self,'last_'+k)
                           for i,k in enumerate(('ticks','epoch','entry'))) or row['epoch'] > row['ticks']):
                raise ValueError('Invalid OT756 SIM journal chronology')
            previous = tuple(row[k] for k in ('ticks','epoch','entry'))
            if (kind=='power' and (type(row['value']) is not int or row['value'] not in (256,512))
                    or kind in ('reset','tx','retired') and (type(row['generation']) is not int or row['generation']<1)
                    or kind=='reset' and (type(row['inserted']) is not bool or row['generation']>self.reset_generation)
                    or kind=='tx' and (row['generation']>self.tx_generation or type(row['data']) is not tuple
                        or not 1<=len(row['data'])<=MAX_BURST or any(type(v)is not int or not 0<=v<=255 for v in row['data']))
                    or kind=='retired' and (row['event_kind'] not in ('rx','tx') or row['generation']>self.serviced
                        or (row['value'] is not None if row['event_kind']=='tx' else type(row['value'])is not int or not 0<=row['value']<=255))):
                raise ValueError('Invalid OT756 SIM journal payload')
        if len({id(v) for v in mutable}) != len(mutable):
            raise ValueError('Aliased OT756 SIM mutable owners')

    def validate_live(self):
        self.validate_state()
        irq,ready = self._irq_preflight()
        if self.irq_owned and bool(irq.causes & (1<<IRQ_SOURCE)) != self.irq_asserted:
            raise ValueError('OT756 SIM cause differs from its retained latent event/mask')

    def summary(self):
        return dict(policy=POLICY,inserted=self.card.inserted,powered=self.powered,
                    reset_phase=self.reset_phase,pending=deepcopy(self.pending),event=deepcopy(self.event),
                    reset_generation=self.reset_generation,tx_generation=self.tx_generation,
                    serviced=self.serviced,irq_owned=self.irq_owned,irq_asserted=self.irq_asserted,
                    card=self.card.snapshot(),history=deepcopy(list(self.history)))


# Host-only original producer/entry-fence identities, captured at definition
# time rather than from a possibly replaced method on the first poll.
POLL_ACCESSORS = (CardChannelTransport.__getattribute__, object.__getattribute__)
POLL_TRANSPORT_CLASS = tuple(vars(CardChannelTransport).items())
POLL_ENTRY_METHODS = tuple((name, getattr(CardChannelTransport, name))
    for name in ('advance', 'read', '_preflight', '_event'))
