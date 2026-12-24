"""Explicit local TEST SIM over the MT6223 halfword controller.

The existing cold pre/store/commit proof is reused, without its no-ATR reply.
ATR, byte latency, reserved-zero bus representation and controller events are
virtual conventions. Card bytes come from the shared synthetic T=0 backend;
no guest RAM, native callback, queue or MMI state is written by this owner.
"""
from collections import deque
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import marshal
import struct
from types import MethodType

from phoneemu.errors import Trap
from phoneemu.sim_card import LocalSIMProfile, SimCard
from .virtual_sim_no_atr import VirtualSIMNoATR, BASE, STATUS, STATUS_PC, ATIME, UNLOCKED_SHA256
from .virtual_sim_no_atr import READ_PC,OR_PC,WRITE_PC,POST_PC,CODE_WINDOWS,_same
from .sim_dma import captured_sim_frame,native_sim_frame,SIM_TASK_STACK,SIM_TASK_STACK_SIZE,SIM_TASK_ENTRY


CONTROL, CONFIG, BAUD, IRQEN = BASE, BASE + 4, BASE + 8, BASE + 0x10
RETRY, TIDE, DATA, COUNT = BASE + 0x20, BASE + 0x24, BASE + 0x30, BASE + 0x34
ACTIVATION, DEACTIVATION, WAIT, GUARD, ERROR = (BASE + n for n in (0x40, 0x44, 0x48, 0x4C, 0x50))
INS, P3, SW1, SW2 = (BASE + n for n in (0x60, 0x64, 0x68, 0x6C))
RW_MASKS = {CONTROL: 3, CONFIG: 0x7FF, BAUD: 0x7FF, IRQEN: 0x7FF,
    RETRY: 0x707, TIDE: 0xF0F, ACTIVATION: 0xFFFF, DEACTIVATION: 0xFFF,
    WAIT: 0xFFFF, GUARD: 0xFFFF, ERROR: 0xFFFF, INS: 0x1FF, P3: 0x1FF}
REGISTERS = (*RW_MASKS, STATUS, DATA, COUNT, SW1, SW2)
RX, TX, T0END, SIMOFF = 2, 1, 0x80, 0x40
FIFO_CAPACITY, MAX_RESPONSE, MAX_COMMANDS = 16, 256, 512
PHONE_OFF_PC = 0x080F6A4A
PHONE_OFF_FLUSH_PC = 0x080F6A52
LEGACY_CARD_CONFIG = dict(inserted=True, operator_name='OT208 TEST', imsi='001010208000001',
                         iccid='89010000000208000001', pin='1234', pin_required=False)
CARD_FILE_FIXTURE = 'ot208-empty-bcch16-v1'
CARD_CONFIG = dict(LEGACY_CARD_CONFIG, ot208_file_fixture=CARD_FILE_FIXTURE)


def _new_card(config):
    """Device-local, labelled reset data; never resize an existing card."""
    card = SimCard(config)
    if config.get('ot208_file_fixture') == CARD_FILE_FIXTURE:
        # ETSI TS151011 10.3.14 specifies sixteen bytes for EFBCCH. These are
        # deliberately zero test bytes, not recovered network information.
        card.files[0x6F74] = bytes(16)
    return card


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 local TEST SIM: ' + detail)


class VirtualSIMCard(VirtualSIMNoATR):
    """One verified cold activation, then bounded local T=0 controller work.

    A saved no-SIM phone cannot adopt a missing activation. Select this owner
    before reset and let the original SIM task perform its actual first store.
    The strict/no-ATR owners remain independent policies.
    """
    def __init__(self, firmware_data, *, memory_read, registers, sim_snapshot,
                 second_status_snapshot, clock, on_irq, on_activation=None,
                 instructions_per_qbit=32, dma_snapshot=None, publication_observer=None,
                 shutdown_cleanup=None, card_profile=None, enabled=False):
        if dma_snapshot is not None and not callable(dma_snapshot):
            raise ValueError('SIM DMA provenance callback must be callable or absent')
        if publication_observer is not None and not callable(publication_observer):
            raise ValueError('SIM publication observer must be callable or absent')
        if shutdown_cleanup is not None and not callable(shutdown_cleanup):
            raise ValueError('SIM phone shutdown proof must be callable or absent')
        if card_profile is not None and (type(card_profile) is not LocalSIMProfile or not card_profile.inserted):
            raise ValueError('OT208 controller requires an inserted local SIM profile')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            sim_snapshot=sim_snapshot, second_status_snapshot=second_status_snapshot,
            clock=clock, on_irq=on_irq, on_activation=on_activation,
            instructions_per_qbit=instructions_per_qbit, enabled=enabled)
        self._card_config = (dict(asdict(card_profile), ot208_file_fixture=CARD_FILE_FIXTURE)
                             if card_profile is not None else None)
        self.card = self.new_backend()
        self._registers = {}
        self._rx, self._tx, self._wire = deque(), [], deque()
        self._scheduled = None
        self._active_source_key = None
        self._dma, self._dma_request = dma_snapshot, None
        self._publication_observer = publication_observer
        self._shutdown_cleanup = shutdown_cleanup
        self._phone_shutdown = None
        self._latched = self._status_reads = self._data_reads = self._data_writes = 0
        self._commands = self._atr_events = self._deactivations = 0
        self._powered = False
        self._history = deque(maxlen=48)
        # Chosen virtual timing, not measured MT6223 or physical card timing.
        self._delay = ((3 * (ATIME + 1) + 400) * instructions_per_qbit + 2) // 3
        self._byte_delay = max(1, (372 * 12 * instructions_per_qbit + 2) // 3)

    def new_backend(self):
        return _new_card(self._card_config if self._card_config is not None else CARD_CONFIG)

    def next_deadline(self):
        return (self._scheduled['deadline'] if self.enabled and self._scheduled is not None else None)

    def _matches_active_source(self):
        sim = self._sim()
        # Compare all live and saved fields. Reuse a successful exact check
        # only when their typed contents match the last checked pair.
        try:
            key = marshal.dumps((sim, self._active_proof), 2)
        except ValueError:
            return _same(sim, self._active_proof)
        if key == self._active_source_key:
            return True
        matched = _same(sim, self._active_proof)
        self._active_source_key = key if matched else None
        return matched

    def _legacy_token(self):
        return (getattr(self,'_dma_request',None) or {}).get('legacy_activation')

    @property
    def sequence_pending(self):
        token=self._legacy_token()
        return super().sequence_pending or type(token) is dict and token['phase'] in ('read','store')

    def _begin_legacy_activation(self,sp):
        _guard(self._dma_request is not None and self._legacy_token() is None
            and all(type(v) is int for v in (self._atr_events,self._deactivations,self._commands,
                self._data_reads,self._data_writes))
            and self._atr_events == 1 and self._deactivations == 1 and self._commands == 2
            and self._data_reads == 24 and self._data_writes == 10
            and not self._powered and self._scheduled is None and not self._rx and not self._wire and not self._tx
            and not self._latched and not self._irq
            and self._registers[CONTROL] == 0 and self._registers[CONFIG] == 0x43
            and self._registers[IRQEN] == 0x122 and self._registers[TIDE] == 1
            and type(sp) is int and sp == self._regs(13) == 0x246D4,
            'only one actual legacy reactivation after both commands and native deactivation is established')
        entry=tuple(self._regs(n) for n in range(15))
        expected=self._request_registers(sp)
        _guard(all(type(v) is int for v in entry) and all(entry[n] == v for n,v in expected.items())
            and self._regs(15) == READ_PC,'legacy reactivation lacks the original native read/OR/store producer')
        frame=self._native_frame(sp)
        dma=self._dma()
        _guard(type(dma) is dict and dma.get('accepted_starts') == 2
            and dma.get('active_transfer') is None and dma.get('next_deadline') is None
            and len(dma.get('completed_transfers',[])) == 2
            and dma['completed_transfers'][1].get('legacy_reset_stop_pc') == 0x08187C48
            and dma['completed_transfers'][1].get('legacy_reset_ack_pc') == 0x08187C4E,
            'legacy reset cannot reconstruct an unobserved stop or either earlier native command')
        source=self.snapshot()
        token=dict(phase='read',entry=entry,frame=frame,source_history=source,
            source_dma_history=deepcopy(dma),read_tick=self._tick(),next_pc=OR_PC,
            board_store=False,global_store=False,store_tick=None,post_tick=None,atr_tick=None)
        self._dma_request['legacy_activation']=token

    def _legacy_store(self,address,width,value,pc,sp):
        token=self._legacy_token()
        _guard(type(token) is dict and token['phase'] == 'store' and token['next_pc'] == POST_PC
            and type(address) is int and address == CONTROL and type(width) is int and width == 2
            and type(value) is int and value == 1 and type(pc) is int and pc == self._regs(15) == WRITE_PC
            and sp == self._regs(13) == 0x246D4 and self._regs(0) == 1 and self._regs(1) == CONTROL,
            'only the actual ordered native legacy reactivation H16 store is established')

    def observe_guest_write(self,address,size,value,*,pc):
        token=self._legacy_token()
        if token is not None and token['phase'] in ('read','store'):
            self._legacy_store(address,size,value,pc,self._regs(13))
            _guard(not token['global_store'],'duplicate global legacy request store')
            token['global_store']=True
            return
        super().observe_guest_write(address,size,value,pc=pc)

    def _status(self):
        rx = RX if len(self._rx) > (self._registers[TIDE] & 15) else 0
        # This bounded controller stages one complete <=16-byte command.
        # DMA has its own actual START/token owner; FIFO level is never completion.
        return self._latched | rx

    def _sync_irq(self):
        asserted = bool(self._status() & self._registers[IRQEN])
        if asserted != self._irq:
            self._irq = asserted
            self._on_irq(asserted)

    def _journal(self, operation, address, value, pc):
        self._history.append(dict(operation=operation, address=address, width=2, value=value, pc=pc))

    def _access(self, address, width, pc, value=None):
        _guard(type(address) is int and address in REGISTERS and type(width) is int and width == 2,
               'only identified H16 controller registers are implemented')
        _guard(type(pc) is int and 0x08000000 <= pc < 0x08400000 and self._regs(15) == pc,
               'controller access lacks an actual native instruction')
        _guard(value is None or type(value) is int and 0 <= value <= 0xFFFF,
               'native halfword data is untyped or out of range')
        self._still_active()  # The retired passive prefix cannot change underneath this owner.

    def observe_instruction(self, pc, **context):
        token=self._legacy_token()
        if token is not None and token['phase'] in ('read','store'):
            _guard(type(pc) is int and pc == self._regs(15) == token['next_pc']
                and context.get('sp') == 0x246D4,'native legacy reactivation path diverged')
            self._code(CODE_WINDOWS)
            self._still_active()
            _guard(self._digest(self._dma()) == self._digest(token['source_dma_history']),
                   'native legacy activation lost its actual DMA predecessor history')
            expected=list(token['entry'])
            expected[0]=0 if pc == OR_PC else 1
            _guard(tuple(self._regs(n) for n in range(15)) == tuple(expected)
                and context.get('cpsr') == (0x80000033 if pc == OR_PC else 0x33)
                and self._ordinary(0x246D4,0x80) == token['frame'],
                'native legacy OR/store registers/flags/frame changed')
            if pc == OR_PC:token.update(phase='store',next_pc=WRITE_PC)
            elif pc == WRITE_PC:token['next_pc']=POST_PC
            else:
                _guard(token['board_store'] is True and token['global_store'] is True,
                       'legacy request requires both actual MCU store observations')
                tick=self._tick()
                token.update(phase='issued',next_pc=None,post_tick=tick)
                self._scheduled=dict(kind='reset',deadline=tick+self._delay)
            return
        was_armed = self._armed
        super().observe_instruction(pc, **context)
        if not was_armed and self._armed:
            state = self._proof
            self._registers = {CONTROL: 1, CONFIG: state['configuration']['value'],
                BAUD: state['baud_rate']['value'], IRQEN: state['irq_enable'],
                RETRY: state['retry_limits']['value'], TIDE: state['tide_configuration']['value'],
                WAIT: state['waiting_time']['value'], ACTIVATION: ATIME, DEACTIVATION: 0x3E7,
                GUARD: 10, ERROR: 15, INS: 0, P3: 0, SW1: 0, SW2: 0}
            self._scheduled = dict(kind='reset', deadline=self._deadline)
            self._deadline = None

    def _observe_publication(self, phase, observation):
        """Host-only passive callback; it can never reject a controller event."""
        observer = getattr(self, '_publication_observer', None)
        if observer is None:
            return
        try:
            observer(phase, observation=deepcopy(observation))
        except Exception as error:
            # The existing publication/IRQ remains authoritative even if a
            # diagnostic observer is unavailable. Do not leave fresh credit.
            try:
                observer('unavailable', observation=dict(reason=type(error).__name__ + ': ' + str(error)[:384]))
            except Exception:
                pass

    def advance(self):
        if not self.enabled or not self._armed:
            return
        self._still_active()
        tick = self._tick()
        event = self._scheduled
        publication = None
        if event is not None and tick >= event['deadline']:
            if event['kind'] == 'reset':
                _guard(not self._rx and not self._wire and not self._tx,
                       'ATR would overwrite an unfinished controller exchange')
                self.card.reset()
                self._rx.extend(self.card.rx)
                self.card.rx.clear()
                self._powered = True
                self._atr_events += 1
                token=self._legacy_token()
                if token is not None:
                    _guard(token['phase'] == 'issued' and self._atr_events == 2,
                           'legacy ATR cannot replay or consume a missing native request')
                    token.update(phase='atr-published',atr_tick=tick)
            elif event['kind'] == 't0':
                if getattr(self, '_publication_observer', None) is not None:
                    try:
                        publication = dict(command_serial=self._commands+1, deadline=event['deadline'],
                            publication_tick=tick, payload_hex=event['payload'].hex(),
                            status=list(event['status']), planned_backend=event['card'].snapshot())
                        self._observe_publication('begin', publication)
                    except Exception as error:
                        self._observe_publication('unavailable', dict(reason=type(error).__name__ + ': ' + str(error)[:384]))
                self.card = event['card']
                self._wire.extend(event['payload'])
                self._registers[SW1], self._registers[SW2] = event['status']
                self._commands += 1
                self._tx.clear()
                self._fill_rx()
            elif event['kind'] == 'refill':
                self._fill_rx()
            elif event['kind'] == 'off':
                if self._phone_shutdown is not None:
                    _guard(self._phone_shutdown['published_tick'] is None and self._deactivations == 1
                           and self._phone_shutdown['flush_tick'] is not None
                           and self._phone_shutdown['deadline'] == event['deadline'],
                           'SIMOFF cannot replace the accepted phone shutdown command')
                    self._phone_shutdown['published_tick'] = tick
                self._powered = False
                self._latched |= SIMOFF
                self._deactivations += 1
            else:
                raise Trap('Unsupported OT208 local TEST SIM: malformed pending event')
            self._scheduled = None
        self._sync_irq()
        if publication is not None:
            self._observe_publication('finish', publication)

    def _fill_rx(self):
        while self._wire and len(self._rx) < FIFO_CAPACITY:
            self._rx.append(self._wire.popleft())
        self._registers[P3] = len(self._wire) + len(self._rx)
        receive=self._current_receive_request()
        # A preserved completed receive is history, not the current byte
        # owner. Only its actual unfinished DMA request defers T0END.
        receive_active=type(receive) is dict and receive.get('phase') in ('awaiting-start','receiving')
        if not self._wire and not receive_active:
            self._latched |= T0END

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled:
            return None
        if not self._armed:
            return super().read_override(address, width, pc=pc, sp=sp, r2=r2)
        if type(address) is not int or not BASE <= address < BASE + 0x1000:
            return None
        token=self._legacy_token()
        _guard(token is None or token['phase'] not in ('read','store'),
               'no second SIM access may interrupt the native legacy read/OR/store sequence')
        if address == CONTROL and pc == READ_PC and not self._powered:
            self._access(address,width,pc)
            self._begin_legacy_activation(sp)
            self._journal('read',address,0,pc)
            return 0
        self._access(address, width, pc)
        self.advance()
        if address == STATUS:
            if pc == STATUS_PC:
                self._failure_context(sp)  # Same registered DRIVER HISR; different virtual card event.
                _guard(self._irq, 'native SIM interrupt consumer has no owned pending event')
            value = self._status()
            self._latched = 0  # R/C event lanes only; FIFO tide levels remain derived.
            self._status_reads += 1
        elif address == DATA:
            _guard((self._current_receive_request() or {}).get('phase')
                not in ('awaiting-start','receiving'),
                'native DATA cannot steal bytes from an owned receive-DMA exchange')
            _guard(self._rx, 'DATA read outside a visible received-byte window')
            value = self._rx.popleft()
            self._data_reads += 1
            if self._registers[P3]:
                self._registers[P3] -= 1
            if not self._rx and self._wire:
                _guard(self._scheduled is None, 'receive refill overlaps an existing event')
                self._scheduled = dict(kind='refill', deadline=self._tick() + self._byte_delay)
        elif address == COUNT:
            value = len(self._rx) if self._rx else len(self._tx)
        else:
            value = self._registers[address]
        self._sync_irq()
        self._journal('read', address, value, pc)
        return value

    def _plan_t0(self, value):
        _guard(self._powered and self._scheduled is None and not self._rx and not self._wire
            and not self._latched and self._registers[CONFIG] & 0x200 and self._registers[CONTROL] == 1,
            'T=0 request requires powered, idle FIFO/controller and native T0EN')
        _guard(self._commands < MAX_COMMANDS and 5 <= len(self._tx) <= FIFO_CAPACITY,
               'T=0 header or finite command bound is unsupported')
        header, data = bytes(self._tx[:5]), bytes(self._tx[5:])
        _guard(value & 255 == header[1] and self._registers[P3] == header[4],
               'INS/P3 do not match the actual staged five-byte header')
        sends = bool(value & 0x100)
        _guard((sends and len(data) == header[4]) or (not sends and not data),
               'partial, overlong or mixed-direction T=0 payload is unsupported')
        # Plan on a private backend with no trace callback. Rejected writes
        # cannot commit a card command, event, IRQ or file update.
        candidate = deepcopy(self.card)
        response = candidate.command(header, data)
        _guard(len(response) >= 2 and len(response) - 2 <= MAX_RESPONSE,
               'backend response exceeds the bounded T=0 exchange')
        return dict(kind='t0', deadline=self._tick() + self._byte_delay,
                    card=candidate, payload=response[:-2], status=tuple(response[-2:]))

    @staticmethod
    def _digest(value):
        return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def _plan_dma_send(self, value, *, pc, sp):
        """Capture INS before DMA_RUN; no transfer or card response occurs here."""
        if self._commands >= 2:
            return self._plan_later_select(value,pc=pc,sp=sp)
        _guard(self._dma is not None and self._dma_request is None and self._commands == 0
            and self._atr_events == 1 and self._data_reads == 2 and self._data_writes == 5
            and self._powered and self._scheduled is None and not self._rx and not self._wire
            and not self._latched and self._tx == [0xA0, 0xA4, 0, 0, 2]
            and value == 0x1A4 and pc == 0x081A94A6 and sp == self._regs(13) == 0x245D4
            and self._regs(0) == value and self._regs(1) == INS
            and self._regs(4) == 0x42EEC and self._regs(5) == 0x24768
            and self._regs(7) == 0 and self._registers[P3] == 2
            and self._registers[CONFIG] == 0x283 and self._registers[CONTROL] == 1,
            'only the real first send-header/INS-before-DMA request is established')
        for address, size in ((0x081A9496, 0x40), (0x080DC5D0, 0x1C)):
            _guard(bytes(self._read(address, size)) == self._image[address-0x08000000:address-0x08000000+size],
                   'native INS or following DMA_RUN code changed')
        _guard(bytes(self._read(0x24768, 7)) == bytes.fromhex('a0a40000027f20'),
               'native first SELECT header/data source changed')
        dma = self._dma()
        _guard(isinstance(dma, dict) and dma.get('configured') is True
            and type(dma.get('captured_configuration_writes')) is int
            and dma['captured_configuration_writes'] == 3
            and type(dma.get('accepted_starts')) is int and dma['accepted_starts'] == 0
            and dma.get('registers') == {'0x8003052c': 0x2476D, '0x80030514': 0x14, '0x80030510': 2},
            'INS lacks its actual unstarted DMA5 programming')
        return dict(phase='awaiting-payload', address=INS, width=2, value=value, pc=pc,
            frame_sp=sp, header=bytes(self._tx).hex(), data_length=2, device_tick=self._tick(),
            dma_configuration_sha256=self._digest(dma), transferred_payload=None)

    def _plan_later_select(self,value,*,pc,sp):
        serial=self._commands+1
        previous=(self._dma_request or {}).get('later_requests',[])
        legacy=self._legacy_token()
        dma=self._dma()if self._dma is not None else None
        done=dma.get('completed_transfers',[])if type(dma)is dict else []
        setup=done[-1].get('next_command_setup')if done else None
        frame=captured_sim_frame(setup)
        _guard(self._dma is not None and self._dma_request is not None
            and all(type(v) is int for v in (self._commands,self._atr_events,self._deactivations,self._data_writes))
            and 3 <= serial <= MAX_COMMANDS and type(previous) is list and len(previous)==serial-3
            and all(row.get('phase') == ('data-transferred' if 'transferred_bytes' in row else 'payload-transferred')
                    for row in previous)
            and self._atr_events==2 and self._deactivations==1 and type(legacy) is dict and legacy.get('phase')=='atr-published'
            and self._powered and self._scheduled is None and not self._rx and not self._wire and not self._latched
            and self._tx==[0xA0,0xA4,0,0,2] and self._data_writes==5*serial
            and type(value) is int and value==0x1A4 and type(pc) is int and pc==self._regs(15)==0x081A94A6
            and sp==self._regs(13)==frame and self._regs(0)==value and self._regs(1)==INS
            and self._regs(4)==0x42EEC and self._regs(7)==0
            and self._registers[P3]==2 and self._registers[CONFIG]==0x2C3 and self._registers[CONTROL]==1,
            'later SELECT needs its fresh serial/header/P3 and continuously observed second activation')
        pointer=self._regs(5)
        _guard(type(pointer) is int and 0 <= pointer < pointer+7 <= 0x100000
            and bytes(self._read(pointer,5))==bytes(self._tx)
            and bytes(self._read(0x081A9496,0x40))==self._image[0x1A9496:0x1A94D6],
            'later SELECT native caller/header or original INS-before-run code changed')
        if serial>=5:
            _guard(setup['native_frame']==native_sim_frame(self._ordinary,self._image,frame,False,0xA4),
                   'later SELECT lost its actual captured native caller/task frame')
        rows=dma.get('captured_writes') if type(dma) is dict else None
        done=dma.get('completed_transfers') if type(dma) is dict else None
        _guard(type(rows) is list and len(rows)==3*serial and type(done) is list and len(done)==serial-1
            and dma.get('accepted_starts')==serial-1 and dma.get('active_transfer') is None
            and dma.get('next_deadline') is None and dma.get('configured') is True
            and rows[-3].get('command_serial')==serial and rows[-3].get('header')==bytes(self._tx).hex()
            and rows[-3].get('transfer_kind')=='send'
            and done[-1].get('next_command_setup',{}).get('configure_ack_pc')==0x08187C4E
            and dma.get('registers')=={'0x8003052c':pointer+5,'0x80030514':0x14,'0x80030510':2,'0x80030518':0},
            'later SELECT INS lacks its own exact nine-or-later native DMA programming prefix')
        payload=bytes(self._read(pointer+5,2))
        return dict(command_serial=serial,phase='awaiting-payload',address=INS,width=2,value=value,pc=pc,
            frame_sp=sp,header=bytes(self._tx).hex(),data_length=2,device_tick=self._tick(),
            source_address=pointer+5,source_payload=payload.hex(),
            dma_configuration_sha256=self._digest(dma),transferred_payload=None)

    def current_send_request(self):
        """Detached actual current INS token; never reconstruct a missing one."""
        later=(self._dma_request or {}).get('later_requests',[])
        return deepcopy(later[-1] if later else self._dma_request)

    def _send_pending(self):
        return (self.current_send_request() or {}).get('phase')=='awaiting-payload'

    def _current_receive_request(self):
        later=(self._dma_request or {}).get('later_requests',[])
        if later and 'transferred_bytes' in later[-1]:
            return later[-1]
        return (self._dma_request or {}).get('receive_request')

    def accept_dma_transmit(self, payload, *, request_sha256):
        """Device-to-device bytes from the fresh native DMA request, not a RAM patch."""
        request = self.current_send_request()
        later=type(request) is dict and 'command_serial' in request
        _guard(self.enabled and type(request) is dict and request.get('phase') == 'awaiting-payload'
            and request_sha256 == self._digest(request) and type(payload) is bytes
            and payload == bytes.fromhex(request['source_payload'] if later else '7f20')
            and self._tx == [0xA0, 0xA4, 0, 0, 2]
            and self._registers[INS] == 0x1A4 and self._registers[P3] == 2
            and self._scheduled is None and self._powered and not self._rx and not self._wire,
            'DMA bytes do not belong to the continuously captured first INS request')
        candidate = deepcopy(self.card)
        response = candidate.command(bytes(self._tx), payload)
        _guard(2 <= len(response) <= MAX_RESPONSE+2, 'DMA card response exceeds the finite exchange')
        event = dict(kind='t0', deadline=self._tick()+self._byte_delay, card=candidate,
                     payload=response[:-2], status=tuple(response[-2:]))
        if later:
            _guard(request['command_serial']==self._commands+1 and len(response)==2,
                   'later SELECT status must retain exact current serial and no fabricated response payload')
            self._dma_request['later_requests'][-1]=dict(request,phase='payload-transferred',transferred_payload=payload.hex())
        else:
            self._dma_request = dict(request, phase='payload-transferred', transferred_payload=payload.hex())
        self._scheduled = event

    def _plan_dma_receive(self,value,*,pc,sp,event=None):
        if self._commands>=3:
            return self._plan_later_receive(value,pc=pc,sp=sp,event=event)
        first=self._dma_request
        _guard(self._dma is not None and type(first) is dict
            and first.get('phase') == 'payload-transferred' and 'receive_request' not in first
            and self._commands == 1 and self._data_reads == 2 and self._data_writes == 10
            and self._tx == [0xA0,0xC0,0,0,22] and value == 0xC0
            and pc == 0x081A94A6 and sp == self._regs(13) == 0x245D4
            and self._regs(0) == value and self._regs(1) == INS
            and self._regs(4) == 0x42EEC and self._regs(5) == 0x2468C
            and self._regs(6) == 22 and self._regs(7) == 0
            and self._registers[P3] == 22 and self._registers[CONFIG] == 0x283,
            'only the native fresh first GET RESPONSE receive request is established')
        _guard(bytes(self._read(0x081A9496,0x40)) == self._image[0x1A9496:0x1A94D6]
            and bytes(self._read(0x2468C,5)) == bytes.fromhex('a0c0000016'),
            'original receive caller or native staged header source changed')
        dma=self._dma()
        _guard(type(dma) is dict and dma.get('configured') is True
            and type(dma.get('captured_configuration_writes')) is int and dma['captured_configuration_writes'] == 6
            and type(dma.get('accepted_starts')) is int and dma['accepted_starts'] == 1
            and dma.get('registers') == {'0x8003052c':0x247A8,'0x80030514':0x40018,
                '0x80030510':22,'0x80030518':0},
            'GET RESPONSE INS lacks its actual fresh receive-DMA programming')
        return dict(phase='awaiting-start',address=INS,width=2,value=value,pc=pc,frame_sp=sp,
            header='a0c0000016',data_length=22,device_tick=self._tick(),
            dma_configuration_sha256=self._digest(dma),transferred_bytes=0,
            transferred_payload='',native_dma_start_tick=None)

    def _plan_later_receive(self,value,*,pc,sp,event):
        serial=self._commands+1
        later=(self._dma_request or {}).get('later_requests',[])
        header=bytes(self._tx)
        dma=self._dma()if self._dma is not None else None
        done=dma.get('completed_transfers',[])if type(dma)is dict else []
        setup=done[-1].get('next_command_setup')if done else None
        frame=captured_sim_frame(setup)
        _guard(type(self._commands) is int and 4 <= serial <= MAX_COMMANDS
            and type(later) is list and len(later)==serial-3
            and all(row.get('phase')==('data-transferred' if 'transferred_bytes' in row else 'payload-transferred')
                    for row in later)
            and self._atr_events==2 and self._deactivations==1 and self._powered
            and len(header)==5 and header[0]==0xA0 and header[1] in (0xC0,0xB0,0xB2,0xF2)
            and 1 <= header[4] <= 255 and type(value) is int and value==header[1]
            and self._registers[P3]==header[4] and self._registers[CONFIG]==0x2C3
            and self._data_writes==5*serial and not self._rx and not self._wire and not self._latched
            and self._scheduled is None and type(event) is dict and event.get('kind')=='t0'
            and type(event.get('payload')) is bytes and len(event['payload'])==header[4]
            and event.get('status')==(0x90,0),
            'later receive needs its actual fresh header/P3 and exact-length local-card response; short/error responses stay diagnostic')
        pointer=self._regs(5)
        _guard(type(pc) is int and pc==self._regs(15)==0x081A94A6 and sp==self._regs(13)==frame
            and self._regs(0)==value and self._regs(1)==INS and self._regs(4)==0x42EEC
            and self._regs(6)==header[4] and self._regs(7)==0
            and bytes(self._read(pointer,5))==header
            and bytes(self._read(0x081A9496,0x40))==self._image[0x1A9496:0x1A94D6],
            'later receive caller/header/native INS path changed')
        if serial>=5:
            _guard(setup['native_frame']==native_sim_frame(self._ordinary,self._image,frame,True,header[1]),
                   'later receive lost its actual captured native caller/task frame')
        rows=dma.get('captured_writes',[]);done=dma.get('completed_transfers',[])
        _guard(len(rows)==3*serial and len(done)==serial-1 and dma.get('accepted_starts')==serial-1
            and dma.get('active_transfer') is None and dma.get('next_deadline') is None
            and rows[-3].get('command_serial')==serial and rows[-3].get('header')==header.hex()
            and rows[-3].get('transfer_kind')=='receive'
            and done[-1].get('next_command_setup',{}).get('configure_ack_pc')==0x08187C4E
            and dma.get('registers')=={'0x8003052c':rows[-3]['value'],'0x80030514':0x40018,
                '0x80030510':header[4],'0x80030518':0},
            'later receive INS lost its actual fresh descriptor and previous native cleanup')
        return dict(command_serial=serial,phase='awaiting-start',address=INS,width=2,value=value,pc=pc,
            frame_sp=sp,header=header.hex(),data_length=header[4],device_tick=self._tick(),
            dma_configuration_sha256=self._digest(dma),transferred_bytes=0,transferred_payload='',
            native_dma_start_tick=None,planned_response_sha256=sha256(event['payload']).hexdigest(),
            planned_response=event['payload'].hex())

    def dma_receive_port(self,operation,*,request_sha256):
        """Bounded byte handshake for this actual GET RESPONSE DMA request."""
        request=self._current_receive_request()
        _guard(self.enabled and type(request) is dict and operation in ('preflight','begin','state','read'),
               'no actual native receive-DMA command token')
        original=dict(request,phase='awaiting-start',transferred_bytes=0,
                      transferred_payload='',native_dma_start_tick=None)
        _guard(request_sha256 == self._digest(original), 'receive DMA token/caller/timestamp changed')
        if operation in ('preflight','begin'):
            serial=request.get('command_serial',2)
            _guard(request['phase'] == 'awaiting-start' and self._scheduled is not None
                and self._scheduled['kind'] == 't0' and self._commands == serial-1,
                'receive DMA requires the fresh uncommitted native GET RESPONSE')
            if operation == 'begin':
                request.update(phase='receiving',native_dma_start_tick=self._tick())
            return None
        _guard(request['phase'] == 'receiving', 'receive-byte grant is absent, exhausted or replayed')
        if operation == 'state':
            return dict(available=len(self._rx),next_deadline=self.next_deadline(),
                        transferred_bytes=request['transferred_bytes'])
        length=request['data_length'];serial=request.get('command_serial',2)
        _guard(self._rx and request['transferred_bytes'] < length and self._commands == serial,
               'DMA cannot read a missing/local-card response byte')
        value=self._rx.popleft()
        self._data_reads+=1
        self._registers[P3]-=1
        request['transferred_bytes']+=1
        request['transferred_payload']+=bytes([value]).hex()
        if not self._rx and self._wire:
            _guard(self._scheduled is None, 'DMA receive refill overlaps a pending card event')
            self._scheduled=dict(kind='refill',deadline=self._tick()+self._byte_delay)
        if request['transferred_bytes'] == length:
            _guard(not self._rx and not self._wire and self._registers[P3] == 0,
                   'GET RESPONSE byte count and native remaining counter disagree')
            _guard('planned_response_sha256' not in request or sha256(bytes.fromhex(request['transferred_payload'])).hexdigest()
                ==request['planned_response_sha256'],'received bytes differ from this actual private local-card plan')
            request['phase']='data-transferred'
            self._latched |= T0END
        self._sync_irq()
        return value

    def _phone_off_command(self, pc, sp, tick, deadline):
        cleanup = self._shutdown_cleanup() if self._shutdown_cleanup is not None else None
        legacy = self._legacy_token()
        _guard(pc == PHONE_OFF_PC and sp == self._regs(13) == 0x247F4
               and self._phone_shutdown is None and self._atr_events == 2
               and type(legacy) is dict and legacy.get('phase') == 'atr-published'
               and type(cleanup) is dict and cleanup.get('completed') is True
               and cleanup.get('resource_id') == 0x99
               and cleanup.get('ordinary_flag_store_observed') is True,
               'second deactivation requires the native phone shutdown after resource99 cleanup')
        for live, original, size in ((0x080F6A1C, 0x080F6A1C, 0x48),
                                     (0x40001B74, 0x0827E104, 0x64)):
            offset = original - 0x08000000
            _guard(self._ordinary(live, size) == self._image[offset:offset+size],
                   'native phone shutdown caller or copied timer changed')
        task = 0x24860
        _guard(self._ordinary(0x40006594, 4) == struct.pack('<I', task)
               and self._ordinary(task+0xC, 8) == b'KSATSIM\0'
               and self._ordinary(task+0x24, 4) == struct.pack('<I', SIM_TASK_STACK)
               and self._ordinary(task+0x30, 4) == struct.pack('<I', SIM_TASK_STACK_SIZE)
               and self._ordinary(task+0x5C, 4) == struct.pack('<I', SIM_TASK_ENTRY)
               and all(self._regs(n) == v for n,v in ((0,0),(1,5),(4,CONTROL),(5,0),(10,SIM_TASK_STACK),(14,0x40001B9D)))
               and self._ordinary(0x96A38, 8) == bytes.fromhex('0000000000010000')
               and self._ordinary(0x712C6, 4) == bytes(4)
               and self._ordinary(0x42EBC, 1) == b'\5'
               and self._registers[CONTROL] == 1 and self._registers[IRQEN] == SIMOFF
               and list(self._history)[-3:] == [dict(operation=op,address=addr,width=2,value=v,pc=src)
                   for op,addr,v,src in (('write',IRQEN,0,0x080F6A3A),('write',IRQEN,SIMOFF,0x080F6A42),
                                        ('read',CONTROL,1,0x080F6A44))],
               'native SIM task, shutdown state or continuous command history changed')
        return dict(address=CONTROL, width=2, value=0, pc=pc, sp=sp, device_tick=tick, deadline=deadline,
                    flush_tick=None, published_tick=None, commands=self._commands, cleanup_sha256=self._digest(cleanup))

    def _flush_for_phone_off(self, value, pc, sp):
        request = self._phone_shutdown
        if request is None or pc != PHONE_OFF_FLUSH_PC or self._scheduled is None:
            return False
        tick = self._tick()
        _guard(value == 1 and sp == self._regs(13) == request['sp']
               and self._scheduled == dict(kind='off', deadline=request['deadline'])
               and request['device_tick'] <= tick < request['deadline']
               and request['flush_tick'] is None and not self._rx and not self._tx and not self._wire,
               'phone shutdown COUNT1 can only flush an empty exchange while SIMOFF is pending')
        request['flush_tick'] = tick
        return True

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled:
            return False
        if not self._armed:
            return super().write_override(address, width, value, pc=pc, sp=sp)
        if type(address) is not int or not BASE <= address < BASE + 0x1000:
            return False
        token=self._legacy_token()
        if token is not None and token['phase'] in ('read','store'):
            self._legacy_store(address,width,value,pc,sp)
            _guard(not token['board_store'],'duplicate Board legacy request store')
            token.update(board_store=True,store_tick=self._tick())
            self._registers[CONTROL]=value
            self._journal('write',address,value,pc)
            return True
        self._access(address, width, pc, value)
        self.advance()
        receiving=(self._current_receive_request() or {}).get('phase') in ('awaiting-start','receiving')
        _guard(not receiving or address == CONFIG and value == self._registers[CONFIG],
               'a pending receive-DMA exchange cannot be flushed or reconfigured')
        if address == DATA:
            _guard(self._powered and self._scheduled is None and not self._rx and not self._wire
                and not self._send_pending()
                and self._registers[CONFIG] & 0x200 and value <= 255 and len(self._tx) < FIFO_CAPACITY,
                'only bounded native T=0 staging is implemented; PPS/byte TX and DMA remain diagnostic')
            self._tx.append(value)
            self._data_writes += 1
        elif address == INS:
            _guard(value & ~RW_MASKS[INS] == 0, 'reserved INS lanes were written')
            if value & 0x100 and len(self._tx) == 5 and self._tx[4]:
                request = self._plan_dma_send(value, pc=pc, sp=sp)
                self._registers[INS] = value
                if 'command_serial' in request:
                    self._dma_request.setdefault('later_requests',[]).append(request)
                else:
                    self._dma_request = request
            else:
                event = self._plan_t0(value)
                receive=self._plan_dma_receive(value,pc=pc,sp=sp,event=event) if self._dma is not None and not value & 0x100 else None
                self._registers[INS], self._scheduled = value, event
                if receive is not None:
                    if 'command_serial' in receive:self._dma_request.setdefault('later_requests',[]).append(receive)
                    else:self._dma_request['receive_request']=receive
        elif address == COUNT:
            shutdown_flush = self._flush_for_phone_off(value, pc, sp)
            _guard(shutdown_flush or value == 1 and self._scheduled is None and not self._wire,
                   'only native COUNT1 flush outside an unfinished transfer is implemented')
            _guard(not self._send_pending(),
                   'COUNT cannot discard a pending native DMA send')
            self._rx.clear()
            self._tx.clear()
            self._latched = 0
        elif address in (STATUS, SW1, SW2):
            raise Trap('Unsupported OT208 local TEST SIM: write to read-only status/procedure register')
        elif address == CONTROL:
            _guard(value in (0, 1, 3) and self._scheduled is None,
                   'warm reset or overlapping control operation is not implemented')
            _guard(not self._send_pending(),
                   'control cannot discard a pending native DMA send')
            if value == 0:
                _guard(self._powered and self._deactivations < 2 and not self._rx and not self._tx and not self._wire,
                       'deactivation cannot discard a pending exchange')
                delay = (3 * (self._registers[DEACTIVATION] + 1) * self.instructions_per_qbit + 11) // 12
                tick = self._tick()
                deadline = tick + max(1, delay)
                if self._deactivations == 1:
                    self._phone_shutdown = self._phone_off_command(pc, sp, tick, deadline)
                self._scheduled = dict(kind='off', deadline=deadline)
            else:
                _guard(self._powered, 'later activation cannot reconstruct the original cold token')
            self._registers[CONTROL] = value
        else:
            _guard(not self._send_pending()
                or address == CONFIG and value == self._registers[CONFIG],
                'pending DMA-send configuration cannot be changed')
            _guard(value & ~RW_MASKS[address] == 0, 'reserved configuration lanes were written')
            _guard(address != IRQEN or not value & TX, 'streaming TX-tide interrupt service is unimplemented')
            _guard(address != CONFIG or not value & 0x100, 'T=1 transport is unimplemented')
            _guard(address != BAUD or value == 0x5D1, 'only the observed372-ETU selector1 timing is implemented')
            self._registers[address] = value
        self._sync_irq()
        self._journal('write', address, value, pc)
        return True

    def _snapshot(self, *, detached):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='EMULATOR POLICY: local synthetic TEST SIM; virtual controller timing/status/reserved-zero representation',
            native_control_read_issued=self._issued, activation_epoch_started=self._armed,
            board_store_validated=self._board_store, global_store_observed=self._global_store,
            sequence_pending=self.sequence_pending, irq_asserted=self._irq, powered=self._powered,
            frame_sp=self._sp, start_tick=self._start, next_deadline=self.next_deadline(),
            atr_events=self._atr_events, atr_hex='3b00', t0_commands=self._commands,
            deactivations=self._deactivations, status_reads=self._status_reads,
            data_reads=self._data_reads, data_writes=self._data_writes,
            registers={hex(a): v for a, v in self._registers.items()},
            rx=list(self._rx), tx=list(self._tx), wire_remaining=len(self._wire),
            pending_kind=self._scheduled['kind'] if self._scheduled else None,
            card=self.card.snapshot(), recent=deepcopy(list(self._history)) if detached else list(self._history),
            physical_card_electrical_timing_and_network='UNKNOWN; no credentials, radio service or authentication supplied',
            unimplemented='PPS, DMA, warm reset, late adoption and unknown registers stay diagnostic')
        if self.card.config.get('ot208_file_fixture') == CARD_FILE_FIXTURE:
            state['local_card_file_fixture'] = CARD_FILE_FIXTURE
        if self._dma_request is not None:
            state['dma_request'] = deepcopy(self._dma_request) if detached else dict(self._dma_request)
            legacy=state['dma_request'].get('legacy_activation')
            if legacy is not None:
                if not detached:
                    state['dma_request']['legacy_activation'] = legacy = dict(legacy)
                legacy['frame']=legacy['frame'].hex()
            state['unimplemented'] = 'PPS, receive/later DMA, warm reset, late adoption and unknown registers stay diagnostic'
        if self._phone_shutdown is not None:
            state['phone_shutdown'] = deepcopy(self._phone_shutdown) if detached else self._phone_shutdown
        return state

    def snapshot(self):
        return self._snapshot(detached=True)

    def validate_state(self):
        """Pure archive validation: retain histories, never start or replay work."""
        def require(condition, detail):
            if not condition:
                raise ValueError('Invalid OT208 local TEST SIM state: ' + detail)
        def byte(value):
            return type(value) is int and 0 <= value <= 255
        def backend(card, commands):
            require(type(card) is SimCard,'foreign synthetic card backend')
            allowed = ((self._card_config,) if self._card_config is not None else (LEGACY_CARD_CONFIG, CARD_CONFIG))
            known_config = next((config for config in allowed
                if type(card.config) is dict and card.config == config
                and all(type(card.config[k]) is type(v) for k,v in config.items())),None)
            require(known_config is not None and card.inserted is True
                and card.operator_name == known_config['operator_name'], 'foreign synthetic card policy')
            require(type(card.transactions) is int and card.transactions == commands
                and type(card.resets) is int and card.resets == self._atr_events,
                'card transaction/reset history disagrees with the controller')
            prototype = _new_card(known_config)
            require(type(card.files) is dict and set(card.files) == set(prototype.files)
                and all(type(data) is bytes and len(data) == len(prototype.files[fid]) for fid, data in card.files.items())
                and card.records == prototype.records and type(card.invalidated) is set
                and card.invalidated <= set(card.files), 'card file geometry or invalidation is unsupported')
            require(type(card.retries) is int and 0 <= card.retries <= 3
                and type(card.pin_required) is bool and type(card.pin_verified) is bool
                and type(card.pin) is str and card.pin == known_config['pin']
                and type(card.terminal_profile) is bytes and len(card.terminal_profile) <= 255
                and type(card.response) is bytes and len(card.response) <= MAX_RESPONSE
                and card.directory in (0x3F00, 0x7F10, 0x7F20)
                and card.selected in (*card.files, 0x3F00, 0x7F10, 0x7F20), 'malformed synthetic card state')
            require(type(card.header) is bytearray and not card.header and type(card.data) is bytearray
                and not card.data and type(card.rx) is deque and not card.rx and card.pending_data == 0,
                'byte-protocol state cannot be mixed with this T=0 controller')
        require(all(type(value) is bool for value in (self._enabled, self._armed, self._irq, self._powered)), 'untyped policy/state')
        require(type(self._rx) is deque and len(self._rx) <= FIFO_CAPACITY and all(map(byte, self._rx))
            and type(self._wire) is deque and len(self._wire) <= MAX_RESPONSE and all(map(byte, self._wire))
            and type(self._tx) is list and len(self._tx) <= FIFO_CAPACITY and all(map(byte, self._tx))
            and not (self._rx and self._tx), 'invalid FIFO/staging state')
        require(all(type(getattr(self, field)) is int and getattr(self, field) >= 0 for field in
            ('_commands', '_atr_events', '_deactivations', '_status_reads', '_data_reads', '_data_writes'))
            and self._commands <= MAX_COMMANDS and self._atr_events <= (2 if self._legacy_token() is not None else 1)
            and self._deactivations <= 2,
            'finite counters are malformed')
        shutdown = self._phone_shutdown
        event = self._scheduled
        if shutdown is None:
            require(self._deactivations < 2
                and not (self._deactivations == 1 and type(event) is dict and event.get('kind') == 'off'),
                'later SIMOFF lost its native phone command')
        else:
            cleanup = self._shutdown_cleanup() if self._shutdown_cleanup is not None else None
            require(type(shutdown) is dict and set(shutdown) == {'address','width','value','pc','sp',
                'device_tick','deadline','flush_tick','published_tick','commands','cleanup_sha256'}
                and all(type(shutdown[key]) is int and shutdown[key] == value for key,value in
                        dict(address=CONTROL,width=2,value=0,pc=PHONE_OFF_PC,sp=0x247F4,commands=self._commands).items())
                and type(shutdown['device_tick']) is int and type(shutdown['deadline']) is int
                and self._start <= shutdown['device_tick'] < shutdown['deadline']
                and type(cleanup) is dict and cleanup.get('completed') is True
                and shutdown['cleanup_sha256'] == self._digest(cleanup)
                and self._armed and self._atr_events == 2 and not self._rx and not self._tx and not self._wire
                and self._registers[CONTROL] == 0,
                'later SIMOFF lost its accepted command, idle exchange or audio shutdown proof')
            flushed, published = shutdown['flush_tick'], shutdown['published_tick']
            require(flushed is None and published is None
                or type(flushed) is int and shutdown['device_tick'] <= flushed < shutdown['deadline'],
                'phone shutdown flush chronology changed')
            require((published is None and self._deactivations == 1 and self._powered
                     and event == dict(kind='off', deadline=shutdown['deadline']))
                or (type(published) is int and published >= shutdown['deadline']
                    and self._deactivations == 2 and not self._powered and event is None),
                'phone SIMOFF publication disagrees with the native command or clock')
        require(type(self._latched) is int and not self._latched & ~(T0END | SIMOFF), 'unknown event lane')
        backend(self.card, self._commands)
        request = self._dma_request
        if request is not None:
            keys={'phase','address','width','value','pc','frame_sp','header','data_length','device_tick',
                  'dma_configuration_sha256','transferred_payload'}
            require(type(request) is dict and keys <= set(request)
                and set(request) <= keys | {'receive_request','legacy_activation','later_requests'}
                and request['phase'] in ('awaiting-payload','payload-transferred')
                and all(type(request[k]) is int and request[k] == v for k,v in
                    dict(address=INS,width=2,value=0x1A4,pc=0x081A94A6,frame_sp=0x245D4,data_length=2).items())
                and request['header'] == 'a0a4000002' and type(request['device_tick']) is int
                and request['device_tick'] >= self._start and type(request['dma_configuration_sha256']) is str
                and len(request['dma_configuration_sha256']) == 64
                and request['transferred_payload'] == (None if request['phase']=='awaiting-payload' else '7f20'),
                'DMA send lacks its exact actual INS history')
            later=request.get('later_requests',[])
            require(type(later) is list and len(later)<=MAX_COMMANDS-2,
                    'later SELECT request ledger is not bounded')
            for index,row in enumerate(later):
                if type(row) is dict and 'transferred_bytes' in row:
                    fields={'command_serial','phase','address','width','value','pc','frame_sp','header','data_length',
                        'device_tick','dma_configuration_sha256','transferred_bytes','transferred_payload',
                        'native_dma_start_tick','planned_response_sha256','planned_response'}
                    require(set(row)==fields and row.get('phase') in ('awaiting-start','receiving','data-transferred')
                        and type(row.get('command_serial')) is int and row['command_serial']==index+3
                        and all(type(row.get(k)) is int and row[k]==v for k,v in
                            dict(address=INS,width=2,pc=0x081A94A6).items())
                        and type(row.get('frame_sp'))is int and not row['frame_sp']&3
                        and SIM_TASK_STACK<=row['frame_sp']-100 and row['frame_sp']+0xA0<=SIM_TASK_STACK+SIM_TASK_STACK_SIZE
                        and type(row.get('header')) is str and len(row['header'])==10
                        and all(c in '0123456789abcdef'for c in row['header'])
                        and type(row.get('data_length')) is int and 1 <= row['data_length'] <= 255
                        and bytes.fromhex(row['header'])[0]==0xA0
                        and bytes.fromhex(row['header'])[1] in (0xC0,0xB0,0xB2,0xF2)
                        and type(row.get('value')) is int and row['value']==bytes.fromhex(row['header'])[1]
                        and row['data_length']==bytes.fromhex(row['header'])[4]
                        and type(row.get('device_tick')) is int and row['device_tick']>=self._start
                        and all(type(row.get(k)) is str and len(row[k])==64
                            and all(c in '0123456789abcdef'for c in row[k])
                            for k in ('dma_configuration_sha256','planned_response_sha256'))
                        and type(row.get('planned_response')) is str and len(row['planned_response'])==2*row['data_length']
                        and all(c in '0123456789abcdef'for c in row['planned_response'])
                        and sha256(bytes.fromhex(row['planned_response'])).hexdigest()==row['planned_response_sha256']
                        and type(row.get('transferred_bytes')) is int and 0 <= row['transferred_bytes'] <= row['data_length']
                        and row.get('transferred_payload')==row['planned_response'][:2*row['transferred_bytes']]
                        and (row['phase']=='awaiting-start' and row['transferred_bytes']==0 and row['native_dma_start_tick'] is None
                            or row['phase']!='awaiting-start' and type(row['native_dma_start_tick']) is int
                            and row['native_dma_start_tick']>=row['device_tick'])
                        and (row['phase']!='data-transferred' or row['transferred_bytes']==row['data_length'])
                        and (row['phase']=='data-transferred' or index==len(later)-1),
                        'later receive lost its actual request/response/ordered byte history')
                    if index==len(later)-1 and row['phase'] in ('awaiting-start','receiving'):
                        if self._commands==row['command_serial']-1:
                            require(type(self._scheduled) is dict and self._scheduled.get('kind')=='t0'
                                and self._scheduled.get('payload')==bytes.fromhex(row['planned_response'])
                                and not self._rx and not self._wire,
                                'uncommitted later receive lost its exact private response')
                        else:
                            require(self._commands==row['command_serial']
                                and (bytes(self._rx)+bytes(self._wire)).hex()==row['planned_response'][2*row['transferred_bytes']:]
                                and self._registers[P3]==row['data_length']-row['transferred_bytes'],
                                'visible later receive FIFO/remaining bytes disagree with its actual plan')
                    continue
                required=keys|{'command_serial','source_address','source_payload'}
                require(type(row) is dict and set(row)==required
                    and all(type(row.get(k)) is int and row[k]==v for k,v in dict(command_serial=index+3,
                        address=INS,width=2,value=0x1A4,pc=0x081A94A6,data_length=2).items())
                    and type(row.get('frame_sp'))is int and not row['frame_sp']&3
                    and SIM_TASK_STACK<=row['frame_sp']-100 and row['frame_sp']+0xA0<=SIM_TASK_STACK+SIM_TASK_STACK_SIZE
                    and row.get('phase') in ('awaiting-payload','payload-transferred')
                    and row.get('header')=='a0a4000002' and type(row.get('device_tick')) is int
                    and type(row.get('source_address')) is int and 0 <= row['source_address'] < 0xFFFFE
                    and type(row.get('source_payload')) is str and len(row['source_payload'])==4
                    and all(c in '0123456789abcdef' for c in row['source_payload'])
                    and type(row.get('dma_configuration_sha256')) is str and len(row['dma_configuration_sha256'])==64
                    and all(c in '0123456789abcdef' for c in row['dma_configuration_sha256'])
                    and row.get('transferred_payload')==(None if row['phase']=='awaiting-payload' else row['source_payload'])
                    and (row['phase']=='payload-transferred' or index==len(later)-1),
                    'later SELECT lost its own actual INS/byte/direction/history token')
                if row['phase']=='awaiting-payload':
                    require(self._commands==index+2 and self._scheduled is None
                        and self._tx==[0xA0,0xA4,0,0,2] and not self._rx and not self._wire,
                        'untransferred later SELECT contains an invented card result')
            if request['phase'] == 'awaiting-payload':
                require(self._scheduled is None and self._commands == 0 and self._tx == [0xA0,0xA4,0,0,2]
                    and self._registers[INS] == 0x1A4 and not self._rx and not self._wire,
                    'awaiting DMA request contains an invented transfer/result')
            receive=request.get('receive_request')
            if receive is not None:
                require(type(receive) is dict and set(receive) == {'phase','address','width','value','pc','frame_sp',
                    'header','data_length','device_tick','dma_configuration_sha256','transferred_bytes',
                    'transferred_payload','native_dma_start_tick'}
                    and receive['phase'] in ('awaiting-start','receiving','data-transferred')
                    and all(type(receive[k]) is int and receive[k] == v for k,v in
                        dict(address=INS,width=2,value=0xC0,pc=0x081A94A6,frame_sp=0x245D4,data_length=22).items())
                    and receive['header'] == 'a0c0000016' and type(receive['device_tick']) is int
                    and type(receive['transferred_bytes']) is int and 0 <= receive['transferred_bytes'] <= 22
                    and type(receive['transferred_payload']) is str
                    and len(receive['transferred_payload']) == 2*receive['transferred_bytes']
                    and receive['transferred_payload'] == self.card.file_status(0x7F20)[:receive['transferred_bytes']].hex()
                    and type(receive['dma_configuration_sha256']) is str
                    and len(receive['dma_configuration_sha256']) == 64
                    and all(c in '0123456789abcdef' for c in receive['dma_configuration_sha256'])
                    and (receive['phase'] == 'awaiting-start' or type(receive['native_dma_start_tick']) is int
                        and receive['native_dma_start_tick'] >= receive['device_tick'])
                    and (receive['phase'] != 'data-transferred' or receive['transferred_bytes'] == 22)
                    and (receive['phase'] != 'awaiting-start' or receive['transferred_bytes'] == 0
                        and receive['native_dma_start_tick'] is None),
                    'receive DMA lacks its actual command and ordered byte history')
            legacy=request.get('legacy_activation')
            if legacy is not None:
                keys={'phase','entry','frame','source_history','source_dma_history','read_tick','next_pc',
                      'board_store','global_store','store_tick','post_tick','atr_tick'}
                require(type(legacy) is dict and set(legacy) == keys
                    and legacy['phase'] in ('issued','atr-published') and legacy['next_pc'] is None
                    and legacy['board_store'] is True and legacy['global_store'] is True
                    and type(legacy['entry']) is tuple and len(legacy['entry']) == 15
                    and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in legacy['entry'])
                    and all(legacy['entry'][n] == v for n,v in self._request_registers(0x246D4).items())
                    and type(legacy['frame']) is bytes and len(legacy['frame']) == 0x80
                    and all(type(legacy[k]) is int for k in ('read_tick','store_tick','post_tick'))
                    and legacy['read_tick'] <= legacy['store_tick'] <= legacy['post_tick']
                    and type(legacy['source_history']) is dict and type(legacy['source_dma_history']) is dict
                    and legacy['source_history'].get('atr_events') == 1
                    and legacy['source_history'].get('t0_commands') == 2
                    and legacy['source_history'].get('deactivations') == 1
                    and legacy['source_history'].get('powered') is False
                    and legacy['source_dma_history'].get('accepted_starts') == 2,
                    'legacy reactivation lost its actual pre/store/commit and earlier command/deactivation history')
                if legacy['phase'] == 'issued':
                    require(self._atr_events == 1 and legacy['atr_tick'] is None
                        and self._scheduled == dict(kind='reset',deadline=legacy['post_tick']+self._delay),
                        'legacy activation contains a premature/reconstructed ATR')
                else:
                    require(self._atr_events == 2 and type(legacy['atr_tick']) is int
                        and legacy['atr_tick'] >= legacy['post_tick']+self._delay,
                        'second ATR lacks positive virtual time after its actual native request')
        if not self._armed:
            require(self._registers == {} and not self._rx and not self._tx and not self._wire
                and self._scheduled is None and not self._irq and not self._powered
                and self._commands == self._atr_events == self._deactivations == 0,
                'unobserved cold request contains fabricated controller work')
            return
        require(self._issued is True and self._board_store is True and self._global_store is True
            and self._next is None and type(self._start) is int and self._start >= 0
            and type(self._active_proof) is dict and type(self._proof) is dict and type(self._second_proof) is dict
            and type(self._entry) is tuple and type(self._frame) is bytes and type(self._sp) is int
            and self._virtual_events == 0 and self._consumed is False and self._pending is False and self._retired is False,
            'active card lacks its original continuous cold pre/store/commit history')
        self._still_active()
        require(type(self._registers) is dict and set(self._registers) == set(RW_MASKS) | {SW1, SW2}
            and all(type(value) is int and 0 <= value <= (RW_MASKS.get(address, 255))
                and not value & ~RW_MASKS.get(address, 255) for address, value in self._registers.items())
            and self._registers[CONTROL] in (0, 1, 3) and self._registers[BAUD] == 0x5D1
            and self._irq == bool(self._status() & self._registers[IRQEN]), 'register/IRQ ownership differs')
        event = self._scheduled
        if event is not None:
            require(type(event) is dict and event.get('kind') in ('reset', 't0', 'refill', 'off')
                and type(event.get('deadline')) is int and event['deadline'] >= self._start,
                'pending event lacks actual typed scheduling history')
            require(set(event) == ({'kind', 'deadline', 'card', 'payload', 'status'} if event['kind'] == 't0'
                                  else {'kind', 'deadline'}), 'pending event schema changed')
            if event['kind'] == 't0':
                require(event['card'] is not self.card and type(event['payload']) is bytes
                    and len(event['payload']) <= MAX_RESPONSE and type(event['status']) is tuple
                    and len(event['status']) == 2 and all(map(byte, event['status'])), 'invalid private T=0 plan')
                backend(event['card'], self._commands + 1)

    def trace_snapshot(self):
        state = self.snapshot()
        state['recent'] = state['recent'][-4:]
        return state


_CARD_SNAPSHOT = VirtualSIMCard.snapshot


def live_card_snapshot(snapshot):
    """Borrow current local-card history for an immediate read-only proof."""
    if (type(snapshot) is MethodType and snapshot.__func__ is _CARD_SNAPSHOT
            and type(snapshot.__self__) is VirtualSIMCard):
        return snapshot.__self__._snapshot(detached=False)
    return snapshot()
