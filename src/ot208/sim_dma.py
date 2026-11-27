"""First native SIM DMA5 send, after exact MCU programming and INS history.

The selected local test-card model supplies virtual positive-time byte movement.
Unstarted programming creates no transfer. Other channels/requests stay strict.
"""
from copy import deepcopy
from hashlib import sha256
import json
from types import MethodType

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


CHANNEL_BASE = 0x80030500
PROGRAM_ADDRESS, CONTROL, COUNT, START = (CHANNEL_BASE + n for n in (0x2C, 0x14, 0x10, 0x18))
ACK = CHANNEL_BASE + 0x20
STORES = ((PROGRAM_ADDRESS, 0x080DC22A), (CONTROL, 0x080DC3BC), (COUNT, 0x080DC3C0))
RECEIVE_STORES = ((PROGRAM_ADDRESS, 0x080DC24C), (CONTROL, 0x080DC3BC), (COUNT, 0x080DC3C0))
MAX_NATIVE_COMMANDS = 512
FRAME_SP = 0x2459C
REMAINING, REMAINING_PC, REMAINING_SP = CHANNEL_BASE + 0x24, 0x081A9432, 0x245D4
CODE_START, CODE_SIZE = 0x080DC1D8, 0x2EC
SIM_TASK_STACK,SIM_TASK_STACK_SIZE,SIM_TASK_ENTRY=0x24060,0x800,0x0816C711


def _native_outer_returns(receive,command):
    # The first APDU call accepts either direction.  The second call is the
    # wrapper's automatic GET RESPONSE, not a universal receive caller.
    _guard(type(receive)is bool and type(command)is int and 0<=command<=255,
           'native APDU direction or command is untyped')
    return (0x080F67C3,0x080F6835)if receive and command==0xC0 else (0x080F67C3,)


def native_sim_frame(read,image,frame_sp,receive,command):
    """Actual registered-task/caller proof; no inferred fixed stack depth."""
    _guard(type(frame_sp)is int and not frame_sp&3
        and SIM_TASK_STACK <= frame_sp-100 and frame_sp+0xA0 <= SIM_TASK_STACK+SIM_TASK_STACK_SIZE,
        'per-command frame is outside the registered native SIM stack')
    word=lambda address:int.from_bytes(read(address,4),'little')
    task=word(0x40006594)
    outer=word(frame_sp+0x9C)
    _guard(word(task+0xC)==0x5441534B and read(task+0x10,4)==b'SIM\0'
        and word(task+0x24)==SIM_TASK_STACK and word(task+0x30)==SIM_TASK_STACK_SIZE
        and word(task+0x5C)==SIM_TASK_ENTRY and word(frame_sp+0x54)==0x081A2715
        and outer in _native_outer_returns(receive,command),
        'per-command task registration or immediate native caller return changed')
    # The unchanged T0 prologue loads R6 through its saved R3 argument.  This
    # proves direction before the later logger populates its SP+4 argument.
    _guard((int.from_bytes(read(word(frame_sp+0x40),2),'little')!=0)==receive,
           'native direction differs from its saved receive-length argument')
    for address,size in ((0x081A91A0,0x14),(0x081A26D0,0x48),(0x080F67B0,0x90)):
        offset=address-0x08000000
        _guard(read(address,size)==image[offset:offset+size],'native APDU caller code changed')
    return dict(frame_sp=frame_sp,task_address=task,stack_base=SIM_TASK_STACK,stack_size=SIM_TASK_STACK_SIZE,
        task_entry=SIM_TASK_ENTRY,inner_return=0x081A2715,outer_return=outer)


def captured_sim_frame(setup):
    serial=setup.get('command_serial')if type(setup)is dict else None
    _guard(type(serial)is int and serial>=3,'native setup serial is absent')
    if serial<5:
        _guard('native_frame'not in setup,'legacy fixed-frame receipt cannot be reinterpreted')
        return 0x245D4
    proof=setup.get('native_frame')
    _guard(type(proof)is dict and type(proof.get('frame_sp'))is int,'later command lost its actual captured task frame')
    return proof['frame_sp']


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 SIM DMA channel5: ' + detail)


def _staging_identity(card):
    """Only the exact later native tide/IRQ staging outputs may differ."""
    view=deepcopy(card)
    view.pop('recent',None)
    view.pop('status_reads',None)
    view['registers'].pop('0x80140010',None)
    view['registers'].pop('0x80140024',None)
    return _digest(view)


class SIMDMAChannel:
    def __init__(self, firmware_data, *, memory_read, registers, card_snapshot,
                 idle_snapshot, clock=None, card_transmit=None, on_start=None,
                 byte_delay=None, receive_port=None, memory_write=None, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in
                (memory_read, registers, card_snapshot, idle_snapshot)):
            raise ValueError('SIM DMA requires a boolean and explicit native/card/idle callbacks')
        if any(fn is not None and not callable(fn) for fn in (clock, card_transmit, on_start, byte_delay,receive_port,memory_write)):
            raise ValueError('SIM DMA transfer callbacks must be explicit callables or absent')
        self._image = bytes(firmware_data)
        if len(self._image) != 0x400000 or sha256(self._image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('SIM DMA requires the exact external unlocked image')
        self.enabled = enabled
        self._read, self._regs, self._card, self._idle = memory_read, registers, card_snapshot, idle_snapshot
        self._clock, self._transmit, self._on_start, self._delay = clock, card_transmit, on_start, byte_delay
        self._receive,self._write=receive_port,memory_write
        self._registers, self._records = {}, []
        self._card_proof = self._idle_proof = None
        self._active = self._pending = None
        self._completed = []

    @property
    def sequence_pending(self):
        return False

    def _ordinary(self, address, size):
        _guard(type(address) is int and type(size) is int and size > 0 and any(
            start <= address < address + size <= end for start, end in
            ((0, 0x100000), (0x08000000, 0x08400000), (0x40000000, 0x4000A000))),
            'proof source is outside bounded ordinary memory')
        data = self._read(address, size)
        _guard(isinstance(data, (bytes, bytearray, memoryview)) and len(data) == size, 'incomplete native proof bytes')
        return bytes(data)

    def _word(self, address):
        return int.from_bytes(self._ordinary(address, 4), 'little')

    def _context(self):
        _guard(self._ordinary(CODE_START, CODE_SIZE) == self._image[CODE_START - 0x08000000:CODE_START - 0x08000000 + CODE_SIZE],
               'original DMA configure helper or literals changed')
        _guard(self._regs(13) == FRAME_SP and self._regs(4) == 0x42FE4 and self._regs(6) == CHANNEL_BASE
            and self._word(FRAME_SP + 0x14) == 5 and self._word(FRAME_SP + 0x18) == 0x42FE4
            and self._word(FRAME_SP + 0x34) == 0x081A93BB,
            'first native SIM DMA caller/channel/frame changed')
        tcb = self._word(0x40006594)
        _guard(self._ordinary(tcb + 0x10, 4) == b'SIM\0' and self._word(tcb + 0x0C) == 0x5441534B,
               'DMA configuration is not from the actual SIM task')
        card, idle = self._card(), self._idle()
        _guard(isinstance(card, dict) and card.get('enabled') is True
            and card.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
            and card.get('activation_epoch_started') is True and card.get('powered') is True
            and type(card.get('atr_events')) is int and card['atr_events'] == 1
            and type(card.get('data_reads')) is int and card['data_reads'] == 2
            and type(card.get('data_writes')) is int and card['data_writes'] == 5
            and type(card.get('t0_commands')) is int and card['t0_commands'] == 0 and card.get('pending_kind') is None
            and card.get('rx') == [] and type(card.get('wire_remaining')) is int and card['wire_remaining'] == 0
            and type(card.get('tx')) is list and card['tx'] == [0xA0, 0xA4, 0, 0, 2]
            and all(type(value) is int for value in card['tx'])
            and type(card.get('registers', {}).get('0x80140064')) is int
            and card['registers']['0x80140064'] == 2,
            'first native SELECT header/ATR/current card ownership changed')
        _guard(isinstance(idle, dict) and idle.get('known_quiet') is True
            and type(idle.get('accepted_dma_starts')) is int and idle['accepted_dma_starts'] == 0
            and type(idle.get('quiet_stop_writes')) is int and idle['quiet_stop_writes'] >= 1
            and idle.get('quiet_stop_writes') == idle.get('quiet_ack_writes')
            and idle.get('quiet_stop_pending') is False, 'old DMA owner is not genuinely idle after native stop/ack')
        return card, idle

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if self.enabled and (self._active is not None or self._completed):
            self.advance()
            if address in (0x80030000, START, REMAINING, CHANNEL_BASE+0x1C):
                if address == REMAINING and width == 2:
                    last=self._completed[-1]if self._completed else None
                    setup=last.get('next_command_setup')if last else None
                    frame=captured_sim_frame(setup)if setup is not None else last['frame_sp']+8 if last else REMAINING_SP
                    _guard(type(width) is int and self._active is None and pc == self._regs(15) == REMAINING_PC
                        and sp == self._regs(13) == frame and self._regs(1) == CHANNEL_BASE+0x20,
                        'remaining halfword read requires the exact native stopped-transfer diagnostic')
                    return 0
                _guard(type(width) is int and width == 4, 'active DMA status requires its exact word access')
                if address == 0x80030000:
                    return 0x100 if self._active is not None else 0  # RUN5 only; ITEN is not set in CON14.
                if address == START:
                    return self._registers[START]  # STR is retained until the actual native STOP0.
                if address == REMAINING:
                    return (self._active['byte_count']-len(self._pending['payload'])
                        if self._active is not None and self._active.get('transfer_kind') == 'receive'
                        else 2 if self._active is not None else 0)
                return 0  # No DMA IRQ: the actual CON14 has ITEN clear.
        if not self.enabled or address not in (PROGRAM_ADDRESS, CONTROL, COUNT, REMAINING):
            return None
        if address == REMAINING:
            idle = self._idle()
            _guard(len(self._records) == 3 and self._active is None and self._pending is None
                and self._completed == [] and type(width) is int and width == 2
                and type(pc) is int and pc == REMAINING_PC == self._regs(15)
                and sp == REMAINING_SP == self._regs(13) and self._regs(1) == CHANNEL_BASE + 0x20
                and isinstance(idle, dict) and idle.get('known_quiet') is True
                and type(idle.get('accepted_dma_starts')) is int and idle['accepted_dma_starts'] == 0,
                'remaining-length reset read requires exact native pre-start consumer and no accepted DMA start')
            offset, size = 0x081A9426, 0x10
            _guard(self._ordinary(offset, size) == self._image[offset-0x08000000:offset-0x08000000+size],
                   'native remaining-counter address calculation changed')
            return 0  # Documented RLCT reset; COUNT2 alone never starts/loads the transfer counter.
        _guard(type(width) is int and width == 4 and address in self._registers,
               'configuration read requires its actual prior native W32 store')
        return self._registers[address]

    def write_override(self, address, width, value, *, pc, sp=None):
        if not self.enabled or type(address) is not int or not CHANNEL_BASE <= address < CHANNEL_BASE + 0x100:
            return False
        if self._completed and address in (START, ACK) and value in (0, 0x8000):
            if address != START or value != 0x8000:
                return self._stop_ack(address, width, value, pc=pc, sp=sp)
        if address == START:
            _guard(type(value) is int, 'START requires an integer native control value')
        if address == START and value == 0x8000 and all(fn is not None for fn in
                (self._clock, self._transmit, self._on_start, self._delay)):
            if len(self._completed)>=2 and len(self._records)==3*(len(self._completed)+1):
                if self._records[-3].get('transfer_kind')=='receive':
                    return self._start_later_receive(address,width,value,pc=pc,sp=sp)
                return self._start_later_select(address,width,value,pc=pc,sp=sp)
            if len(self._completed) == 1 and len(self._records) == 6 and self._receive is not None and self._write is not None:
                return self._start_receive(address,width,value,pc=pc,sp=sp)
            return self._start(address, width, value, pc=pc, sp=sp)
        if len(self._records) >= 3 and address in (PROGRAM_ADDRESS, CONTROL, COUNT) and self._completed:
            if len(self._records) >= 6:
                return self._configure_next_command(address,width,value,pc=pc,sp=sp)
            return self._configure_receive(address,width,value,pc=pc,sp=sp)
        if address not in (PROGRAM_ADDRESS, CONTROL, COUNT):
            return False  # Existing idle owner still rejects START and other unknown registers.
        index = len(self._records)
        _guard(index < len(STORES) and (address, pc) == STORES[index]
            and type(width) is int and width == 4 and type(value) is int and 0 <= value <= 0xFFFFFFFF
            and type(pc) is int and self._regs(15) == pc and sp == FRAME_SP,
            'only the ordered actual PGMADDR/CON/COUNT word stores are established')
        card, idle = self._context()
        if index:
            _guard(card == self._card_proof and _digest(card) == _digest(self._card_proof)
                and idle == self._idle_proof and _digest(idle) == _digest(self._idle_proof),
                'native card or old DMA authority changed within configuration')
        if address == PROGRAM_ADDRESS:
            _guard(value == self._regs(1) and self._ordinary(value, 2) == bytes.fromhex('7f20')
                and self._word(0x42FE8) == 2 and self._word(0x42FEC) == 0x42EB4
                and self._word(0x42EB8) == value, 'actual first SELECT-to-DFGSM payload provenance changed')
        elif address == CONTROL:
            _guard(value == self._regs(5) == 0x14, 'first SIM byte/DREQ/increment control changed')
        else:
            _guard(value == self._regs(0) == 2, 'first native two-byte DMA transfer count changed')
        if not index:
            self._card_proof, self._idle_proof = deepcopy(card), deepcopy(idle)
        self._registers[address] = value
        self._records.append(dict(address=address, width=width, value=value, pc=pc))
        return True

    def _configure_receive(self,address,width,value,*,pc,sp):
        """The actual next GET RESPONSE configuration; no receive/result yet."""
        index=len(self._records)-3
        _guard(0 <= index < 3 and type(width) is int and width == 4
            and type(value) is int and type(pc) is int and (address,pc) == RECEIVE_STORES[index]
            and self._regs(15) == pc and sp == self._regs(13) == FRAME_SP
            and self._regs(4) == 0x42FE4 and self._regs(6) == CHANNEL_BASE
            and self._word(sp+0x14) == 5 and self._word(sp+0x18) == 0x42FE4
            and self._word(sp+0x34) == 0x081A93BB and self._registers[START] == 0
            and self._active is self._pending is None and len(self._completed) == 1,
            'only the three fresh native GET RESPONSE DMA destination/control/count stores are established')
        previous=self._completed[0]
        _guard(previous.get('next_setup_ack_pc') == previous.get('next_configure_ack_pc') == 0x08187C4E
            and self._ordinary(CODE_START,CODE_SIZE) == self._image[CODE_START-0x08000000:CODE_START-0x08000000+CODE_SIZE]
            and self._word(0x42FE8) == 22 and self._word(0x42FEC) == 0x42EB4
            and self._word(0x42EB8) == 0x247A8,
            'fresh native receive descriptor or its completed first-transfer/stop provenance changed')
        card=self._card()
        _guard(type(card.get('t0_commands')) is int and card['t0_commands'] == 1
            and card.get('tx') == [0xA0,0xC0,0,0,22] and card.get('data_writes') == 10
            and card.get('pending_kind') is None and card.get('irq_asserted') is False
            and card.get('card',{}).get('selected') == '0x7f20',
            'GET RESPONSE header must follow the native completed SELECT')
        expected=(0x247A8,0x40018,22)[index]
        register=(1,5,0)[index]
        _guard(value == expected == self._regs(register), 'native receive destination/DIR/DINC/DREQ/count changed')
        if index:
            _guard(self._records[3]['card_history_sha256'] == _digest(card)
                and self._records[3]['previous_transfer_sha256'] == _digest(previous),
                'receive programming cannot replace its fresh actual card/previous-transfer history')
        record=dict(address=address,width=width,value=value,pc=pc)
        if not index:
            record.update(card_history_sha256=_digest(card),previous_transfer_sha256=_digest(previous))
        self._records.append(record)
        self._registers[address]=value
        return True

    def _stop_ack(self, address, width, value, *, pc, sp):
        record = self._completed[-1]
        stop = address == START
        if self._regs(14) == 0x080F6EBD:
            return self._legacy_reset_quiet(address,width,value,pc=pc,sp=sp)
        card = self._card()
        if self._regs(14)==0x080DC5D9 and len(self._completed)>=2:
            return self._later_run_quiet(address,width,value,pc=pc,sp=sp,card=card)
        if record.get('command_serial') is not None and self._regs(14)==0x081A952B:
            return self._later_cleanup(address,width,value,pc=pc,sp=sp,card=card)
        if (self._regs(14) in (0x081A933D,0x080DC1DD)
                and type(card) is dict and type(card.get('t0_commands')) is int
                and card['t0_commands'] >= 2 and len(card.get('tx',[])) == 5):
            return self._next_command_quiet(address,width,value,pc=pc,sp=sp,card=card)
        setup = self._regs(14) == 0x081A933D
        configure = self._regs(14) == 0x080DC1DD
        run = self._regs(14) == 0x080DC5D9
        expected_pc = 0x08187C48 if stop else 0x08187C4E
        expected_value = 0 if stop else 0x8000
        _guard(len(self._completed) in (1,2) and self._active is self._pending is None
            and type(width) is int and width == 4 and type(value) is int and value == expected_value
            and type(pc) is int and pc == self._regs(15) == expected_pc
            and sp == self._regs(13) == (0x2459C if configure else 0x245CC if run else 0x245D4)
            and self._regs(0) == CHANNEL_BASE
            and self._regs(1) == expected_value and self._regs(2) == 0x500
            and self._regs(4) == (0x42FE4 if configure else 5 if run else 0x42EEC)
            and self._regs(14) in (0x081A952B,0x081A933D,0x080DC1DD,0x080DC5D9),
            'first completed transfer requires exact native SIM stop/ack instructions')
        _guard(self._ordinary(0x08187C40, 0x18) == self._image[0x187C40:0x187C58],
               'native channel5 stop/ack code or literal changed')
        card = self._card()
        _guard(type(card.get('t0_commands')) is int and card['t0_commands'] == len(self._completed)
            and card.get('irq_asserted') is False and card.get('pending_kind') == ('t0' if run else None)
            and card.get('dma_request', {}).get('phase') == 'payload-transferred',
            'stop/ack must follow the native consumed first T0 response')
        if len(self._completed) == 2:
            receive=card.get('dma_request',{}).get('receive_request',{})
            _guard(not setup and not configure and not run and receive.get('phase') == 'data-transferred'
                and type(receive.get('transferred_bytes')) is int and receive['transferred_bytes'] == 22,
                'only the completed first GET RESPONSE native cleanup is established')
        if setup or configure or run:
            _guard(record.get('stop_pc') == 0x08187C48 and record.get('ack_pc') == 0x08187C4E
                and (configure or self._regs(5) == 0x2468C) and self._regs(6) == 22
                and card.get('tx') == [0xA0,0xC0,0,0,22] and card.get('data_writes') == 10
                and card.get('registers',{}).get('0x80140064') == 22
                and self._registers[START] == 0,
                'fresh GET RESPONSE staging must precede its native quiet setup pair')
            prefix = 'next_run' if run else 'next_configure' if configure else 'next_setup'
            if run:
                _guard(len(self._records) == 6 and record.get('next_configure_ack_pc') == 0x08187C4E
                    and card.get('dma_request',{}).get('receive_request',{}).get('phase') == 'awaiting-start'
                    and self._word(sp+4) == 0x081A94D9,
                    'DMA_RUN quiet pair requires the actual new receive INS and configured request')
            if configure:
                _guard(record.get('next_setup_ack_pc') == 0x08187C4E
                    and self._word(sp+0x14) == 5 and self._word(sp+0x18) == 0x42FE4,
                    'native next configure frame must follow the actual setup pair')
            if stop:
                _guard(prefix+'_stop_pc' not in record and prefix+'_ack_pc' not in record,
                       'next native setup stop cannot replay')
                record[prefix+'_stop_pc'] = pc
            else:
                _guard(record.get(prefix+'_stop_pc') == 0x08187C48 and prefix+'_ack_pc' not in record,
                       'next native setup ack lacks its fresh stop')
                record[prefix+'_ack_pc'] = pc
            return True
        if stop:
            _guard('stop_pc' not in record and 'ack_pc' not in record
                and self._registers[START] == 0x8000,
                'native stop cannot replay or discard another transfer')
            self._registers[START] = 0
            record['stop_pc'] = pc
        else:
            _guard(record.get('stop_pc') == 0x08187C48 and 'ack_pc' not in record
                and self._registers[START] == 0, 'native ack requires its actual first stop')
            record['ack_pc'] = pc
        return True

    def _later_request(self, card):
        rows=card.get('dma_request',{}).get('later_requests',[])
        _guard(type(rows) is list and rows and type(rows[-1]) is dict,
               'later DMA has no actual current INS token')
        return rows[-1]

    @staticmethod
    def _without_run_receipt(transfers):
        # The outer list is local. Detach only the last row and its setup,
        # whose post-configuration fields are absent from the original digest.
        last = transfers[-1]
        setup = dict(last['next_command_setup'])
        for key in ('run_stop_pc', 'run_ack_pc', 'run_request_sha256'):
            setup.pop(key, None)
        transfers[-1] = dict(last, next_command_setup=setup)
        return transfers

    def _later_configuration_history(self):
        view=live_dma_snapshot(self.snapshot)
        view['completed_transfers'] = self._without_run_receipt(view['completed_transfers'][:])
        return _digest(view)

    def _historical_later_configuration(self,serial):
        """Hash-only projection of retained rows; never mutate/recreate a token."""
        view=live_dma_snapshot(self.snapshot)
        rows=view['captured_writes'][:3*serial]
        completed=self._without_run_receipt(view['completed_transfers'][:serial-1])
        registers={hex(row['address']):row['value'] for row in rows}
        registers[hex(START)]=0
        view.update(captured_configuration_writes=len(rows),configured=True,captured_writes=rows,
            registers=registers,accepted_starts=serial-1,active_transfer=None,
            completed_transfers=completed,next_deadline=None)
        return _digest(view)

    def _later_run_quiet(self,address,width,value,*,pc,sp,card):
        serial=len(self._completed)+1
        request=self._later_request(card)
        token=self._completed[-1].get('next_command_setup')
        frame=captured_sim_frame(token)
        stop=address==START
        receive='transferred_bytes' in request
        length=request['data_length']
        _guard(type(token) is dict and token.get('command_serial')==serial
            and token.get('configure_ack_pc')==0x08187C4E and token.get('receive_length')==(length if receive else 0)
            and len(self._records)==3*serial and self._active is self._pending is None
            and self._registers[START]==0 and request.get('command_serial')==serial
            and request.get('phase')==('awaiting-start' if receive else 'awaiting-payload') and card.get('t0_commands')==serial-1
            and card.get('tx')==list(bytes.fromhex(request['header']))
            and card.get('pending_kind')==('t0' if receive else None)
            and card.get('irq_asserted') is False
            and request.get('dma_configuration_sha256')==self._later_configuration_history()
            and all(type(v) is int for v in (address,width,value,pc,sp)) and width==4
            and (address,value,pc)==((START,0,0x08187C48) if stop else (ACK,0x8000,0x08187C4E))
            and self._regs(15)==pc and self._regs(13)==sp==frame-8
            and self._regs(0)==CHANNEL_BASE and self._regs(1)==value and self._regs(2)==0x500
            and self._regs(4)==5 and self._regs(5)==token['header_address']
            and self._regs(6)==(length if receive else 0) and self._regs(7)==0 and self._word(sp+4)==0x081A94D9,
            'later DMA_RUN quiet pair requires its actual fresh SELECT INS, caller and complete configuration')
        key='run_stop_pc' if stop else 'run_ack_pc'
        _guard(key not in token and (stop or token.get('run_stop_pc')==0x08187C48),
               'later DMA_RUN quiet stop/ack is replayed or reordered')
        if stop:
            _guard('run_request_sha256' not in token,'native run cannot replace its first observed INS token')
        else:
            _guard(token.get('run_request_sha256')==_digest(request),'INS token changed between run stop and ack')
        token[key]=pc
        token['run_request_sha256']=_digest(request)
        return True

    def _start_later_select(self,address,width,value,*,pc,sp):
        serial=len(self._completed)+1
        card,idle=self._card(),self._idle()
        request=self._later_request(card)
        token=self._completed[-1]['next_command_setup']
        frame=captured_sim_frame(token)
        _guard(3 <= serial <= MAX_NATIVE_COMMANDS and all(type(v) is int for v in (address,width,value,pc,sp))
            and (address,width,value,pc,sp)==(START,4,0x8000,0x080DC5E2,frame-8)
            and self._regs(15)==pc and self._regs(13)==sp and self._regs(0)==value
            and self._regs(1)==CHANNEL_BASE and self._regs(2)==0x80030000 and self._regs(4)==5
            and self._regs(5)==token['header_address'] and self._regs(6)==self._regs(7)==0
            and self._regs(14)==0x080DC5D9 and self._word(sp+4)==0x081A94D9
            and token.get('run_stop_pc')==0x08187C48 and token.get('run_ack_pc')==0x08187C4E
            and token.get('run_request_sha256')==_digest(request)
            and request.get('command_serial')==serial and request.get('phase')=='awaiting-payload'
            and request.get('dma_configuration_sha256')==self._later_configuration_history()
            and card.get('tx')==[0xA0,0xA4,0,0,2] and card.get('t0_commands')==serial-1
            and card.get('pending_kind') is None and card.get('irq_asserted') is False
            and self._active is self._pending is None and self._registers[START]==0
            and self._registers[CONTROL]==0x14 and self._registers[COUNT]==2
            and self._registers[PROGRAM_ADDRESS]==request.get('source_address')
            and idle.get('accepted_dma_starts')==serial-1 and idle.get('known_quiet') is False,
            'later SELECT START lacks its fresh native INS/run pair/source/count or original transfer histories')
        _guard(self._ordinary(0x080DC5D0,0x1C)==self._image[0xDC5D0:0xDC5EC],
               'original native DMA_RUN code changed')
        payload=self._ordinary(self._registers[PROGRAM_ADDRESS],2)
        tick,delay=self._clock(),self._delay()
        _guard(payload.hex()==request['source_payload'] and type(tick) is int and tick>=request['device_tick']
            and type(delay) is int and delay>0,'later source changed or virtual transfer timing regressed')
        request_sha=_digest(request)
        active=dict(command_serial=serial,address=address,width=width,value=value,pc=pc,frame_sp=sp,
            source_address=self._registers[PROGRAM_ADDRESS],byte_count=2,control=0x14,
            payload=payload.hex(),start_tick=tick,card_request_sha256=request_sha)
        pending=dict(deadline=tick+2*delay,payload=payload,card_request_sha256=request_sha)
        self._on_start(serial-1,native_request_sha256=request_sha,native_configuration_writes=len(self._records))
        self._active,self._pending=active,pending
        self._registers[START]=value
        return True

    def _start_later_receive(self,address,width,value,*,pc,sp):
        serial=len(self._completed)+1;card,idle=self._card(),self._idle()
        request=self._later_request(card);setup=self._completed[-1]['next_command_setup']
        frame=captured_sim_frame(setup)
        length=request.get('data_length');pointer=self._registers.get(PROGRAM_ADDRESS)
        _guard(all(type(v) is int for v in (address,width,value,pc,sp,length,pointer))
            and 4 <= serial <= MAX_NATIVE_COMMANDS and 1 <= length <= 255
            and (address,width,value,pc,sp)==(START,4,0x8000,0x080DC5E2,frame-8)
            and self._regs(15)==pc and self._regs(13)==sp and self._regs(0)==value
            and self._regs(1)==CHANNEL_BASE and self._regs(2)==0x80030000 and self._regs(4)==5
            and self._regs(5)==setup['header_address'] and self._regs(6)==length and self._regs(7)==0
            and self._regs(14)==0x080DC5D9 and self._word(sp+4)==0x081A94D9
            and setup.get('run_stop_pc')==0x08187C48 and setup.get('run_ack_pc')==0x08187C4E
            and setup.get('run_request_sha256')==_digest(request)
            and request.get('phase')=='awaiting-start' and request.get('command_serial')==serial
            and request.get('dma_configuration_sha256')==self._later_configuration_history()
            and card.get('t0_commands')==serial-1 and card.get('pending_kind')=='t0'
            and card.get('irq_asserted') is False and self._registers[START]==0
            and self._registers[CONTROL]==0x40018 and self._registers[COUNT]==length
            and idle.get('accepted_dma_starts')==serial-1 and idle.get('known_quiet') is False
            and self._active is self._pending is None and self._receive is not None and self._write is not None
            and self._ordinary(0x080DC5D0,0x1C)==self._image[0xDC5D0:0xDC5EC],
            'later receive START lacks its fresh native INS/run/descriptor and prior complete transfers')
        request_sha=_digest(request)
        self._receive('preflight',request_sha256=request_sha)
        tick=self._clock();_guard(type(tick) is int and tick>=request['device_tick'],'later receive clock regressed')
        active=dict(command_serial=serial,address=address,width=width,value=value,pc=pc,frame_sp=sp,
            transfer_kind='receive',destination_address=pointer,byte_count=length,control=0x40018,
            start_tick=tick,card_request_sha256=request_sha)
        pending=dict(deadline=tick+1,payload=bytearray(),card_request_sha256=request_sha)
        self._on_start(serial-1,native_request_sha256=request_sha,native_configuration_writes=len(self._records))
        self._receive('begin',request_sha256=request_sha)
        self._active,self._pending=active,pending;self._registers[START]=value
        return True

    def _later_cleanup(self,address,width,value,*,pc,sp,card):
        record=self._completed[-1]
        stop=address==START
        request=self._later_request(card)
        _guard(record.get('command_serial')==len(self._completed)==card.get('t0_commands')
            and self._active is self._pending is None
            and request.get('phase')==('data-transferred' if record.get('transfer_kind')=='receive' else 'payload-transferred')
            and request.get('command_serial')==record['command_serial']
            and card.get('pending_kind') is None and card.get('irq_asserted') is False
            and all(type(v) is int for v in (address,width,value,pc,sp)) and width==4
            and (address,value,pc)==((START,0,0x08187C48) if stop else (ACK,0x8000,0x08187C4E))
            and self._regs(15)==pc and self._regs(13)==sp==request.get('frame_sp')
            and self._regs(0)==CHANNEL_BASE and self._regs(1)==value and self._regs(2)==0x500
            and self._regs(4)==0x42EEC,
            'later SELECT cleanup requires its own completed native request/result and exact stop/ack caller')
        if stop:
            _guard('stop_pc' not in record and 'ack_pc' not in record and self._registers[START]==0x8000,
                   'later cleanup stop is stale/replayed')
            self._registers[START]=0;record['stop_pc']=pc
        else:
            _guard(record.get('stop_pc')==0x08187C48 and 'ack_pc' not in record and self._registers[START]==0,
                   'later cleanup ack lacks its actual stop')
            record['ack_pc']=pc
        return True

    def _next_command_context(self, card):
        """Fresh native T=0 staging, independent of its selected file/result.

        The second ATR and every previous transfer remain owned. This proof
        admits CPU setup only; it cannot start DMA or produce a card reply.
        """
        serial = len(self._completed) + 1
        header = card.get('tx')
        _guard(3 <= serial <= MAX_NATIVE_COMMANDS and self._active is self._pending is None
            and len(self._records) in (3*(serial-1), 3*(serial-1)+1, 3*(serial-1)+2)
            and self._registers.get(START) == 0 and card.get('enabled') is True
            and card.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
            and type(card.get('t0_commands')) is int and card['t0_commands'] == serial-1
            and type(card.get('data_writes')) is int and card['data_writes'] == 5*serial
            and type(card.get('atr_events')) is int and card['atr_events'] == 2
            and type(card.get('deactivations')) is int and card['deactivations'] == 1
            and card.get('powered') is True and card.get('irq_asserted') is False
            and card.get('pending_kind') is None and card.get('rx') == []
            and card.get('wire_remaining') == 0
            and type(header) is list and len(header) == 5
            and all(type(v) is int and 0 <= v <= 255 for v in header)
            and header[0] == 0xA0 and 1 <= header[4] <= 255
            and card.get('registers',{}).get('0x80140064') == header[4]
            and card.get('registers',{}).get('0x80140004') == 0x2C3
            and card.get('registers',{}).get('0x80140000') == 1
            and self._completed[-1].get('stop_pc') == 0x08187C48
            and self._completed[-1].get('ack_pc') == 0x08187C4E,
            'later command requires its fresh bounded header/P3, second ATR and all completed native transfers')
        task = self._word(0x40006594)
        _guard(self._ordinary(task+0x10,4) == b'SIM\0' and self._word(task+0xC) == 0x5441534B
            and self._ordinary(CODE_START,CODE_SIZE) == self._image[CODE_START-0x08000000:CODE_START-0x08000000+CODE_SIZE]
            and self._ordinary(0x081A9304,0x2C) == self._image[0x1A9304:0x1A9330],
            'later setup requires the original SIM task/channel/configuration caller')
        return serial, bytes(header)

    def _next_command_quiet(self,address,width,value,*,pc,sp,card):
        serial,header = self._next_command_context(card)
        configure = self._regs(14) == 0x080DC1DD
        stop = address == START
        phase = 'configure' if configure else 'setup'
        record=self._completed[-1];token=record.get('next_command_setup')
        frame=captured_sim_frame(token)if token is not None else sp
        if serial<5:_guard(frame==0x245D4,'legacy command frame changed')
        proof=native_sim_frame(self._ordinary,self._image,frame,
            self._regs(6)!=0 if token is None else token['receive_length']!=0,header[1])
        _guard(all(type(v) is int for v in (address,width,value,pc,sp))
            and width == 4 and (address,value,pc) == ((START,0,0x08187C48) if stop else (ACK,0x8000,0x08187C4E))
            and self._regs(15) == pc and self._regs(13) == sp == (frame-0x38 if configure else frame)
            and self._regs(0) == CHANNEL_BASE and self._regs(1) == value and self._regs(2) == 0x500
            and self._regs(4) == (0x42FE4 if configure else 0x42EEC)
            and self._regs(7) == 0,
            'later quiet pair must execute the exact native W32 channel5 stop/ack helper')
        if token is None:
            _guard(stop and not configure and len(self._records) == 3*(serial-1),
                   'later command setup cannot reconstruct a missing first stop')
            pointer,receive = self._regs(5),self._regs(6)
            _guard(type(pointer) is int and type(receive) is int and receive in (0,header[4])
                and self._ordinary(pointer,len(header)) == header,
                'native staged header or receive-length argument differs from fresh FIFO/P3')
            token = dict(command_serial=serial,header=header.hex(),header_address=pointer,
                receive_length=receive,data_length=header[4],
                card_history_sha256=_digest(card),previous_transfer_sha256=_digest(record),
                staging_identity_sha256=_staging_identity(card),
                initial_status_reads=card['status_reads'],initial_tide=card['registers']['0x80140024'],
                initial_irq_enable=card['registers']['0x80140010'])
            if serial>=5:token['native_frame']=proof
        else:
            _guard(type(token) is dict and token.get('command_serial') == serial
                and token.get('header') == header.hex() and token.get('data_length') == header[4]
                and token.get('staging_identity_sha256') == _staging_identity(card),
                'later quiet pair lost its actual same-command staging history')
            _guard(serial<5 or token.get('native_frame')==proof,'actual per-command native task frame changed')
            if configure:
                tide = 0 if token['receive_length'] else 0x100
                suffix=[dict(operation=op,address=a,width=2,value=v,pc=p) for op,a,v,p in (
                    ('read',0x80140024,token['initial_tide'],0x081A9B8A),
                    ('write',0x80140024,token['initial_tide']&~0xF,0x081A9B94),
                    ('read',0x80140024,token['initial_tide']&~0xF,0x080FFE9E),
                    ('write',0x80140024,tide,0x080FFEAC),
                    ('read',0x80140014,0,0x081A939C),
                    ('write',0x80140010,0x19C,0x081A93A4))]
                _guard(card.get('recent',[])[-6:] == suffix
                    and card['status_reads'] == token['initial_status_reads']+1
                    and card['registers']['0x80140024'] == tide
                    and card['registers']['0x80140010'] == 0x19C,
                    'later configuration requires its exact unchanged native tide/status/IRQ staging suffix')
                if 'configured_card_history_sha256' in token:
                    _guard(token['configured_card_history_sha256'] == _digest(card),
                           'card state changed within the native configure quiet pair')
                else:
                    token=dict(token,configured_card_history_sha256=_digest(card))
            else:
                _guard(token['card_history_sha256'] == _digest(card),
                       'card state changed within the native first setup quiet pair')
        key = phase + ('_stop_pc' if stop else '_ack_pc')
        _guard(key not in token and (not configure or token.get('setup_ack_pc') == 0x08187C4E)
            and (stop or token.get(phase+'_stop_pc') == 0x08187C48),
            'later native quiet stop/ack is replayed or reordered')
        token = dict(token, **{key:pc})
        record['next_command_setup'] = token
        return True

    def _configure_next_command(self,address,width,value,*,pc,sp):
        card = self._card()
        serial,header = self._next_command_context(card)
        index = len(self._records)-3*(serial-1)
        token = self._completed[-1].get('next_command_setup')
        _guard(type(token) is dict and token.get('command_serial') == serial
            and token.get('configure_ack_pc') == 0x08187C4E
            and token.get('header') == header.hex() and token.get('configured_card_history_sha256') == _digest(card)
            and self._ordinary(token['header_address'],5) == header,
            'later configuration lacks actual ordered setup/configure quiet pairs')
        receive = token['receive_length'] != 0
        frame=captured_sim_frame(token)
        _guard(serial<5 or token.get('native_frame')==native_sim_frame(self._ordinary,self._image,frame,receive,header[1]),
               'configuration lost its actual per-command caller frame')
        stores = RECEIVE_STORES if receive else STORES
        _guard(0 <= index < 3 and all(type(v) is int for v in (address,width,value,pc,sp))
            and width == 4 and (address,pc) == stores[index]
            and self._regs(15) == pc and self._regs(13) == sp == frame-0x38
            and self._regs(4) == 0x42FE4 and self._regs(6) == CHANNEL_BASE
            and self._word(sp+0x14) == 5 and self._word(sp+0x18) == 0x42FE4
            and self._word(sp+0x34) == 0x081A93BB and self._word(0x42FE8) == header[4]
            and self._word(0x42FEC) == 0x42EB4,
            'later programming must retain the exact native descriptor/frame and ordered W32 accesses')
        pointer = self._word(0x42EB8)
        _guard(type(pointer) is int and 0 <= pointer < pointer+header[4] <= 0x100000
            and (receive or pointer == token['header_address']+5),
            'later source/destination is not the actual bounded native descriptor')
        expected = (pointer,0x40018 if receive else 0x14,header[4])[index]
        _guard(value == expected == self._regs((1,5,0)[index]),
               'later descriptor pointer, byte/DREQ/direction/increment or P3 count differs')
        row = dict(address=address,width=width,value=value,pc=pc)
        if index == 0:
            row.update(command_serial=serial,header=header.hex(),transfer_kind='receive' if receive else 'send',
                card_history_sha256=_digest(card),previous_transfer_sha256=_digest(self._completed[-1]))
        self._records.append(row)
        self._registers[address] = value
        return True

    def _legacy_reset_quiet(self,address,width,value,*,pc,sp):
        """Actual legacy L1 reset's passive pair; no reset/ATR is supplied."""
        stop=address == START
        expected_pc=0x08187C48 if stop else 0x08187C4E
        expected_value=0 if stop else 0x8000
        _guard(len(self._completed) == 2 and self._active is self._pending is None
            and self._registers[START] == 0 and type(width) is int and width == 4
            and type(value) is int and value == expected_value
            and type(pc) is int and pc == self._regs(15) == expected_pc
            and sp == self._regs(13) == 0x24724 and self._regs(0) == CHANNEL_BASE
            and self._regs(1) == value and self._regs(2) == 0x500
            and self._regs(4) == 0x67CBC and self._regs(5) == 0x80140000
            and self._regs(6) == 2 and self._regs(7) == 0x67CFC
            and self._word(0x67CFC) == 5
            and self._ordinary(0x080F6DE8,0xD6) == self._image[0xF6DE8:0xF6EBE],
            'only the actual post-GET-RESPONSE legacy reset quiet DMA pair is established')
        card=self._card()
        record=self._completed[1]
        _guard(type(card.get('t0_commands')) is int and card['t0_commands'] == 2
            and card.get('tx') == [] and card.get('pending_kind') is None and card.get('irq_asserted') is False
            and record.get('stop_pc') == 0x08187C48 and record.get('ack_pc') == 0x08187C4E,
            'legacy reset quiet pair requires both genuine completed commands/native cleanup')
        if stop:
            _guard('legacy_reset_stop_pc' not in record and 'legacy_reset_ack_pc' not in record,
                   'legacy reset quiet stop cannot replay')
            record['legacy_reset_stop_pc']=pc
        else:
            _guard(record.get('legacy_reset_stop_pc') == 0x08187C48 and 'legacy_reset_ack_pc' not in record,
                   'legacy reset quiet ack requires its actual stop')
            record['legacy_reset_ack_pc']=pc
        return True

    def _start(self, address, width, value, *, pc, sp):
        _guard(type(width) is int and width == 4 and type(value) is int and value == 0x8000
            and type(pc) is int and pc == self._regs(15) == 0x080DC5E2
            and sp == self._regs(13) == 0x245CC and self._regs(0) == 0x8000
            and self._regs(1) == CHANNEL_BASE and self._regs(2) == 0x80030000
            and self._regs(4) == 5 and self._regs(14) == 0x080DC5D9
            and self._word(sp+4) == 0x081A94D9 and len(self._records) == 3
            and self._active is self._pending is None and self._completed == [],
            'only the continuously observed first native SIM DMA_RUN word start is established')
        _guard(self._ordinary(0x080DC5D0, 0x1C) == self._image[0xDC5D0:0xDC5EC]
            and self._ordinary(0x081A9496, 0x40) == self._image[0x1A9496:0x1A94D6],
            'native DMA start or first SELECT caller changed')
        card, idle = self._card(), self._idle()
        request = card.get('dma_request') if isinstance(card, dict) else None
        _guard(isinstance(request, dict) and request.get('phase') == 'awaiting-payload'
            and request.get('dma_configuration_sha256') == _digest(self.snapshot())
            and request.get('header') == 'a0a4000002' and type(request.get('data_length')) is int
            and request['data_length'] == 2 and card.get('tx') == [0xA0,0xA4,0,0,2]
            and type(card.get('t0_commands')) is int and card['t0_commands'] == 0
            and card.get('pending_kind') is None and card.get('irq_asserted') is False,
            'DMA_RUN lacks the actual preceding INS/P3 and waiting controller request')
        _guard(isinstance(idle, dict) and idle.get('known_quiet') is True
            and type(idle.get('accepted_dma_starts')) is int and idle['accepted_dma_starts'] == 0
            and idle.get('quiet_stop_pending') is False,
            'the old DMA authority is no longer genuinely reset-idle')
        payload = self._ordinary(self._registers[PROGRAM_ADDRESS], self._registers[COUNT])
        tick, delay = self._clock(), self._delay()
        _guard(payload == b'\x7f\x20' and self._registers[CONTROL] == 0x14
            and type(tick) is int and tick >= request['device_tick']
            and type(delay) is int and delay > 0,
            'actual first source bytes, byte/SINC/DREQ configuration or virtual timing changed')
        active = dict(address=address, width=width, value=value, pc=pc, frame_sp=sp,
            source_address=self._registers[PROGRAM_ADDRESS], byte_count=2, control=0x14,
            payload=payload.hex(), start_tick=tick, card_request_sha256=_digest(request))
        pending = dict(deadline=tick+2*delay, payload=payload,
                       card_request_sha256=_digest(request))
        self._on_start(0)  # Checked callback retires the old global reset-idle authority first.
        self._active, self._pending = active, pending
        self._registers[START] = value
        return True

    def _start_receive(self,address,width,value,*,pc,sp):
        _guard(type(width) is int and width == 4 and type(value) is int and value == 0x8000
            and pc == self._regs(15) == 0x080DC5E2 and sp == self._regs(13) == 0x245CC
            and self._regs(0) == value and self._regs(1) == CHANNEL_BASE and self._regs(2) == 0x80030000
            and self._regs(4) == 5 and self._regs(5) == 0x2468C and self._regs(6) == 22
            and self._regs(14) == 0x080DC5D9 and self._word(sp+4) == 0x081A94D9
            and self._active is self._pending is None and self._registers[START] == 0
            and self._registers[PROGRAM_ADDRESS] == 0x247A8 and self._registers[CONTROL] == 0x40018
            and self._registers[COUNT] == 22,
            'only the actual first GET RESPONSE receive-DMA word start is established')
        _guard(self._ordinary(0x080DC5D0,0x1C) == self._image[0xDC5D0:0xDC5EC],
               'native receive DMA_RUN code changed')
        card=self._card()
        request=card.get('dma_request',{}).get('receive_request')
        _guard(type(request) is dict and request.get('phase') == 'awaiting-start'
            and card.get('pending_kind') == 't0' and card.get('t0_commands') == 1
            and card.get('tx') == [0xA0,0xC0,0,0,22] and card.get('irq_asserted') is False,
            'receive start lost the actual fresh native INS and private local-card plan')
        before_run=self.snapshot()
        record=before_run['completed_transfers'][0]
        _guard(record.get('next_run_stop_pc') == 0x08187C48 and record.get('next_run_ack_pc') == 0x08187C4E,
               'receive DMA_RUN lacks its actual quiet stop/ack pair')
        del record['next_run_stop_pc'],record['next_run_ack_pc']
        _guard(request.get('dma_configuration_sha256') == _digest(before_run),
               'receive INS does not bind the exact current configuration before its verified DMA_RUN pair')
        digest=_digest(request)
        self._receive('preflight',request_sha256=digest)
        tick=self._clock()
        _guard(type(tick) is int and tick >= request['device_tick'], 'receive DMA clock regressed')
        active=dict(address=address,width=width,value=value,pc=pc,frame_sp=sp,
            transfer_kind='receive',destination_address=0x247A8,byte_count=22,control=0x40018,
            start_tick=tick,card_request_sha256=digest)
        pending=dict(deadline=tick+1,payload=bytearray(),card_request_sha256=digest)
        self._on_start(1)
        self._receive('begin',request_sha256=digest)
        self._active,self._pending=active,pending
        self._registers[START]=value
        return True

    def next_deadline(self):
        return self._pending['deadline'] if self.enabled and self._pending is not None else None

    def advance(self):
        if not self.enabled or self._pending is None:
            return False
        _guard(self._clock is not None and self._transmit is not None and self._active is not None,
               'pending transfer lost its clock/controller bindings')
        tick = self._clock()
        _guard(type(tick) is int and tick >= self._active['start_tick'], 'DMA device clock regressed')
        if tick < self._pending['deadline']:
            return False
        if self._active.get('transfer_kind') == 'receive':
            return self._advance_receive(tick)
        _guard(self._ordinary(self._active['source_address'],self._active['byte_count']) == self._pending['payload'],
               'ordinary source bytes changed before their actual DMA handshake')
        self._transmit(self._pending['payload'], request_sha256=self._pending['card_request_sha256'])
        self._completed.append(dict(self._active, completion_tick=tick))
        self._active = self._pending = None
        return True

    def _advance_receive(self,tick):
        pending=self._pending
        peer=self._receive('state',request_sha256=pending['card_request_sha256'])
        _guard(type(peer) is dict and type(peer.get('available')) is int and peer['available'] >= 0
            and peer.get('transferred_bytes') == len(pending['payload']), 'receive DMA/card byte histories disagree')
        if not peer['available']:
            deadline=peer.get('next_deadline')
            _guard(type(deadline) is int and deadline > tick,
                   'no received byte and no positive local-card handshake deadline')
            pending['deadline']=deadline
            return False
        value=self._receive('read',request_sha256=pending['card_request_sha256'])
        _guard(type(value) is int and 0 <= value <= 255, 'receive port returned an invalid byte')
        self._write(self._active['destination_address']+len(pending['payload']),bytes([value]))
        pending['payload'].append(value)
        if len(pending['payload']) == self._active['byte_count']:
            self._completed.append(dict(self._active,payload=bytes(pending['payload']).hex(),completion_tick=tick))
            self._active=self._pending=None
        else:
            pending['deadline']=tick+1 # Explicit virtual DMA byte progression, not bus-cycle accuracy.
        return True

    def validate_state(self):
        started = self._active is not None or bool(self._completed)
        if type(self._records) is not list or any(type(record) is not dict for record in self._records):
            raise ValueError('Invalid OT208 native SIM DMA configuration records')
        receive_active=type(self._active) is dict and self._active.get('transfer_kind') == 'receive'
        later_active=type(self._active) is dict and 'command_serial' in self._active
        initial_receive_active=receive_active and not later_active
        if (type(self.enabled) is not bool or type(self._records) is not list or len(self._records) > 3*MAX_NATIVE_COMMANDS
                or type(self._completed) is not list or len(self._completed) > MAX_NATIVE_COMMANDS
                or (self._active is None) != (self._pending is None)
                or self._active is not None and self._completed and not (
                    receive_active and len(self._completed) == 1 or later_active and len(self._completed)>=2)
                or type(self._registers) is not dict
                or set(self._registers) != {record.get('address') for record in self._records} | ({START} if started else set())):
            raise ValueError('Invalid OT208 passive SIM DMA configuration state')
        latest={record.get('address'):record.get('value') for record in self._records}
        if any(type(self._registers.get(address)) is not int or self._registers[address] != value
               for address,value in latest.items()):
            raise ValueError('OT208 SIM DMA retained configuration disagrees with actual ordered stores')
        for index, record in enumerate(self._records):
            later = index >= 6
            extras=({'command_serial','header','transfer_kind','card_history_sha256','previous_transfer_sha256'}
                    if later and index%3 == 0 else {'card_history_sha256','previous_transfer_sha256'} if index == 3 else set())
            group = self._records[index-index%3]
            receive = group.get('transfer_kind') == 'receive' if later else index >= 3
            stores = RECEIVE_STORES if receive else STORES
            if later:
                if (type(group.get('command_serial')) is not int or group['command_serial'] != index//3+1
                        or type(group.get('header')) is not str or len(group['header']) != 10
                        or any(c not in '0123456789abcdef' for c in group['header'])
                        or bytes.fromhex(group['header'])[0] != 0xA0 or not bytes.fromhex(group['header'])[4]
                        or group.get('transfer_kind') not in ('send','receive')):
                    raise ValueError('Later SIM DMA programming lost its fresh serial/header/direction')
                length=bytes.fromhex(group['header'])[4]
                values=(group['value'],0x40018 if receive else 0x14,length)
            else:
                values=(0x2476D,0x14,2) if index < 3 else (0x247A8,0x40018,22)
            if (type(record) is not dict or set(record) != {'address', 'width', 'value', 'pc'} | extras
                    or any(type(record[key]) is not int for key in ('address','width','value','pc'))
                    or (record['address'], record['pc']) != stores[index%3]
                    or record['width'] != 4 or record['value'] != values[index%3]
                    or index >= len(self._records)-min(3,len(self._records)%3 or 3)
                        and self._registers.get(record['address']) != record['value']):
                raise ValueError('Incomplete OT208 ordered SIM DMA programming history')
            if (index == 3 or later and index%3 == 0) and any(type(record[key]) is not str or len(record[key]) != 64
                    or any(c not in '0123456789abcdef' for c in record[key])
                    for key in ('card_history_sha256','previous_transfer_sha256')):
                raise ValueError('Receive DMA configuration lost typed native predecessor hashes')
        for index,completed in enumerate(self._completed):
            token=completed.get('next_command_setup')
            if token is None:
                continue
            required={'command_serial','header','header_address','receive_length','data_length',
                      'card_history_sha256','previous_transfer_sha256','setup_stop_pc',
                      'staging_identity_sha256','initial_status_reads','initial_tide','initial_irq_enable'}
            optional={'setup_ack_pc','configure_stop_pc','configure_ack_pc','configured_card_history_sha256',
                      'run_stop_pc','run_ack_pc','run_request_sha256','native_frame'}
            if (index < 1 or type(token) is not dict or not required <= set(token) <= required|optional
                    or type(token.get('command_serial')) is not int or token['command_serial'] != index+2
                    or not 3 <= token['command_serial'] <= MAX_NATIVE_COMMANDS
                    or type(token.get('header')) is not str or len(token['header']) != 10
                    or any(c not in '0123456789abcdef' for c in token['header'])
                    or type(token.get('data_length')) is not int or not 1 <= token['data_length'] <= 255
                    or bytes.fromhex(token['header'])[4] != token['data_length']
                    or bytes.fromhex(token['header'])[0] != 0xA0
                    or type(token.get('receive_length')) is not int or token['receive_length'] not in (0,token['data_length'])
                    or type(token.get('header_address')) is not int or not 0 <= token['header_address'] < 0xFFFFB
                    or any(type(token.get(k)) is not str or len(token[k]) != 64
                        or any(c not in '0123456789abcdef' for c in token[k])
                        for k in ('card_history_sha256','previous_transfer_sha256','staging_identity_sha256'))
                    or any(type(token.get(k)) is not int or token[k] < 0
                        for k in ('initial_status_reads','initial_tide','initial_irq_enable'))
                    or any(type(token[k]) is not int or token[k] != (0x08187C48 if 'stop' in k else 0x08187C4E)
                        for k in set(token)&{'setup_stop_pc','setup_ack_pc','configure_stop_pc','configure_ack_pc','run_stop_pc','run_ack_pc'})
                    or 'configure_stop_pc' in token and 'setup_ack_pc' not in token
                    or 'configure_ack_pc' in token and 'configure_stop_pc' not in token
                    or 'run_stop_pc' in token and 'configure_ack_pc' not in token
                    or 'run_ack_pc' in token and 'run_stop_pc' not in token
                    or 'run_stop_pc' in token and (type(token.get('run_request_sha256')) is not str
                        or len(token['run_request_sha256'])!=64
                        or any(c not in '0123456789abcdef' for c in token['run_request_sha256']))
                    or 'configure_stop_pc' in token and (type(token.get('configured_card_history_sha256')) is not str
                        or len(token['configured_card_history_sha256']) != 64)):
                raise ValueError('Later SIM DMA quiet-pair history is incomplete or reordered')
            frame=token.get('native_frame')
            if token['command_serial']>=5:
                expected={'frame_sp','task_address','stack_base','stack_size','task_entry','inner_return','outer_return'}
                if (type(frame)is not dict or set(frame)!=expected or any(type(v)is not int for v in frame.values())
                        or frame['stack_base']!=SIM_TASK_STACK or frame['stack_size']!=SIM_TASK_STACK_SIZE
                        or frame['task_entry']!=SIM_TASK_ENTRY or frame['inner_return']!=0x081A2715
                        or frame['outer_return'] not in _native_outer_returns(token['receive_length']!=0,
                            bytes.fromhex(token['header'])[1])
                        or frame['frame_sp']&3 or not SIM_TASK_STACK<=frame['frame_sp']-100
                        or frame['frame_sp']+0xA0>SIM_TASK_STACK+SIM_TASK_STACK_SIZE):
                    raise ValueError('Later SIM DMA lost its captured registered-task/caller frame')
            elif frame is not None:
                raise ValueError('Legacy fixed-frame receipt was retroactively changed')
            previous=deepcopy(completed);previous.pop('next_command_setup')
            if _digest(previous) != token['previous_transfer_sha256']:
                raise ValueError('Later SIM DMA setup reinterpreted the previous actual transfer')
        if ((self._records and (type(self._card_proof) is not dict or type(self._idle_proof) is not dict))
                or not self._records and (self._card_proof is not None or self._idle_proof is not None)):
            raise ValueError('OT208 SIM DMA programming lacks its genuine card/idle source history')
        if started:
            record = self._completed[0] if self._completed else self._active
            latest_transfer=self._active if self._active is not None else self._completed[-1]
            fixed = dict(address=START,width=4,value=0x8000,pc=0x080DC5E2,frame_sp=0x245CC,
                         source_address=0x2476D,byte_count=2,control=0x14,payload='7f20')
            if (len(self._records) < 3 or type(record) is not dict
                    or any(type(record.get(k)) is not type(v) or record[k] != v for k,v in fixed.items())
                    or type(record.get('start_tick')) is not int or record['start_tick'] < 0
                    or self._registers.get(START) != (0 if 'stop_pc' in latest_transfer else 0x8000)
                    or 'stop_pc' in record and (type(record['stop_pc']) is not int or record['stop_pc'] != 0x08187C48)
                    or 'ack_pc' in record and (record.get('stop_pc') != 0x08187C48
                        or type(record['ack_pc']) is not int or record['ack_pc'] != 0x08187C4E)
                    or 'next_setup_stop_pc' in record and (record.get('ack_pc') != 0x08187C4E
                        or type(record['next_setup_stop_pc']) is not int or record['next_setup_stop_pc'] != 0x08187C48)
                    or 'next_setup_ack_pc' in record and (record.get('next_setup_stop_pc') != 0x08187C48
                        or type(record['next_setup_ack_pc']) is not int or record['next_setup_ack_pc'] != 0x08187C4E)):
                raise ValueError('Invalid OT208 first native SIM DMA transfer history')
            if self._pending is not None and not receive_active and not later_active and (type(self._pending) is not dict
                    or self._pending.get('payload') != b'\x7f\x20'
                    or self._pending.get('card_request_sha256') != record.get('card_request_sha256')
                    or type(self._pending.get('deadline')) is not int
                    or self._pending['deadline'] <= record['start_tick']):
                raise ValueError('Invalid OT208 pending SIM DMA byte movement')
            if self._completed and (type(record.get('completion_tick')) is not int
                    or record['completion_tick'] <= record['start_tick']):
                raise ValueError('SIM DMA completion lacks positive virtual device time')
            card,idle=self._card(),self._idle()
            request=deepcopy(card.get('dma_request')) if type(card) is dict else None
            if type(request) is not dict or request.get('phase') not in ('awaiting-payload','payload-transferred'):
                raise ValueError('SIM DMA transfer lost its actual card INS token')
            if request['phase'] != ('awaiting-payload' if self._active is not None and not receive_active and not later_active else 'payload-transferred'):
                raise ValueError('SIM DMA/card phases disagree about actual byte delivery')
            request.pop('receive_request',None) # Appended later request is not part of the first INS history.
            request.pop('legacy_activation',None) # Nor the later continuously observed cold request.
            request.pop('later_requests',None) # Later INS tokens never rewrite the original first request hash.
            # Exact immutable historical projection; original tick/caller/hash
            # remain untouched. This never creates or enables a request.
            request.update(phase='awaiting-payload',transferred_payload=None)
            if (_digest(request) != record.get('card_request_sha256') or type(idle) is not dict
                    or idle.get('known_quiet') is not False
                    or type(idle.get('accepted_dma_starts')) is not int
                    or idle['accepted_dma_starts'] != len(self._completed)+int(self._active is not None)):
                raise ValueError('SIM DMA/controller/retired-idle histories disagree')
            if receive_active or len(self._completed) >= 2:
                received=self._active if initial_receive_active else self._completed[1]
                token=deepcopy(card.get('dma_request',{}).get('receive_request'))
                fixed=dict(address=START,width=4,value=0x8000,pc=0x080DC5E2,frame_sp=0x245CC,
                    transfer_kind='receive',destination_address=0x247A8,byte_count=22,control=0x40018)
                if (len(self._records) < 6 or type(received) is not dict
                        or any(type(received.get(k)) is not type(v) or received[k] != v for k,v in fixed.items())
                        or type(received.get('start_tick')) is not int or received['start_tick'] <= record['completion_tick']
                        or type(token) is not dict
                        or token.get('phase') != ('receiving' if initial_receive_active else 'data-transferred')):
                    raise ValueError('Receive DMA lost its actual second request/phase/history')
                payload=bytes(self._pending['payload']).hex() if initial_receive_active else received.get('payload')
                if (token.get('transferred_payload') != payload
                        or token.get('transferred_bytes') != len(payload)//2
                        or not initial_receive_active and (len(payload) != 44
                            or type(received.get('completion_tick')) is not int
                            or received['completion_tick'] <= received['start_tick'])):
                    raise ValueError('Receive DMA byte history differs from its local controller')
                token.update(phase='awaiting-start',transferred_bytes=0,transferred_payload='',native_dma_start_tick=None)
                if _digest(token) != received.get('card_request_sha256'):
                    raise ValueError('Receive DMA original INS timestamp/provenance was lost')
                if initial_receive_active and (type(self._pending) is not dict
                        or type(self._pending.get('payload')) is not bytearray or len(self._pending['payload']) >= 22
                        or type(self._pending.get('deadline')) is not int
                        or self._pending['deadline'] <= received['start_tick']
                        or self._pending.get('card_request_sha256') != received['card_request_sha256']):
                    raise ValueError('Pending receive DMA has incomplete byte/deadline history')
            transfers=self._completed[2:]+([self._active] if later_active else [])
            tokens=card.get('dma_request',{}).get('later_requests',[])
            if len(tokens) not in (len(transfers),len(transfers)+1):
                raise ValueError('Later SIM INS/transfer ledger lengths disagree')
            for index,transfer in enumerate(transfers):
                serial=index+3;token=deepcopy(tokens[index])
                active=later_active and transfer is self._active
                receive='transferred_bytes' in token
                length=token['data_length']
                fixed=dict(command_serial=serial,address=START,width=4,value=0x8000,pc=0x080DC5E2,frame_sp=token['frame_sp']-8,
                    byte_count=length,control=0x40018 if receive else 0x14)
                if receive:
                    fixed.update(transfer_kind='receive',destination_address=self._records[3*(serial-1)]['value'])
                    payload=bytes(self._pending['payload']).hex() if active else transfer.get('payload')
                    if (type(payload) is not str or token.get('transferred_payload')!=payload
                            or token.get('transferred_bytes')!=len(payload)//2
                            or payload!=token['planned_response'][:len(payload)]
                            or not active and len(payload)!=2*length):
                        raise ValueError('Later receive DMA byte history differs from its actual local-card plan')
                else:
                    fixed.update(source_address=token['source_address'],payload=token['source_payload'])
                if (any(type(transfer.get(k)) is not type(v) or transfer[k]!=v for k,v in fixed.items())
                        or type(transfer.get('start_tick')) is not int or transfer['start_tick']<token['device_tick']
                        or token['phase']!=(('receiving' if active else 'data-transferred') if receive
                            else ('awaiting-payload' if active else 'payload-transferred'))
                        or not active and (type(transfer.get('completion_tick')) is not int
                            or transfer['completion_tick']<=transfer['start_tick'])
                        or 'stop_pc' in transfer and transfer['stop_pc']!=0x08187C48
                        or 'ack_pc' in transfer and (transfer.get('stop_pc')!=0x08187C48 or transfer['ack_pc']!=0x08187C4E)):
                    raise ValueError('Later SIM DMA source/byte/tick/cleanup history differs from its actual INS')
                if receive:
                    token.update(phase='awaiting-start',transferred_bytes=0,transferred_payload='',native_dma_start_tick=None)
                else:
                    token.update(phase='awaiting-payload',transferred_payload=None)
                if _digest(token)!=transfer['card_request_sha256']:
                    raise ValueError('Later SIM DMA original INS timestamp/caller/hash was lost')
                if self._completed[serial-2]['next_command_setup'].get('run_request_sha256')!=_digest(token):
                    raise ValueError('Later SIM DMA run lost its continuously observed current INS token')
                if token['dma_configuration_sha256']!=self._historical_later_configuration(serial):
                    raise ValueError('Later SIM DMA INS lost its exact retained programming/run predecessor')
                if active:
                    pending=self._pending
                    bad_payload=(type(pending.get('payload')) is not bytearray or len(pending['payload'])>=length
                                 if receive else pending.get('payload')!=bytes.fromhex(token['source_payload']))
                    if (bad_payload or pending.get('card_request_sha256')!=transfer['card_request_sha256']
                            or type(pending.get('deadline')) is not int or pending['deadline']<=transfer['start_tick']):
                        raise ValueError('Later SIM DMA pending source/deadline history is malformed')
            if len(tokens)>len(transfers):
                token=tokens[-1];serial=len(self._completed)+1
                if (token.get('phase')!=('awaiting-start' if 'transferred_bytes' in token else 'awaiting-payload')
                        or token.get('command_serial')!=serial
                        or token.get('frame_sp')!=captured_sim_frame(self._completed[-1]['next_command_setup'])
                        or len(self._records)!=3*serial
                        or token.get('dma_configuration_sha256')!=self._historical_later_configuration(serial)):
                    raise ValueError('Unstarted later SIM token lost its actual fresh native programming')
            if transfers:
                latest=transfers[-1]
                expected=dict(operation='external_sim_channel5_start',address=START,width=4,value=0x8000,
                    command_serial=latest['command_serial'],native_request_sha256=latest['card_request_sha256'],
                    native_configuration_writes=3*latest['command_serial'])
                if not idle.get('recent') or idle['recent'][-1]!=expected:
                    raise ValueError('Later SIM start lost the old idle owner\'s actual retirement receipt')

    def _snapshot(self, *, detached):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU OUTPUTS ONLY: first SIM DMA5 configuration; no transfer/status/completion supplied',
            sequence_pending=False, captured_configuration_writes=len(self._records),
            configured=len(self._records) >= 3 and len(self._records)%3 == 0,
            captured_writes=deepcopy(self._records) if detached else self._records,
            registers={hex(a): v for a, v in self._registers.items()},
            accepted_starts=len(self._completed) + int(self._active is not None),
            card_history_sha256=_digest(self._card_proof) if self._card_proof is not None else None,
            idle_history_sha256=_digest(self._idle_proof) if self._idle_proof is not None else None,
            transfer_memory_status_irq_completion='unimplemented; diagnostic')
        if self._active is not None or self._completed:
            state.update(active_transfer=deepcopy(self._active) if detached else self._active,
                         completed_transfers=deepcopy(self._completed) if detached else self._completed,
                         next_deadline=self.next_deadline(),
                         policy='VIRTUAL local-card DMA: exact first byte/SINC/DREQ send after native START',
                         transfer_memory_status_irq_completion='first source-byte transfer only; derived RUN5/RLCT, retained STR; no DMA IRQ',
                         transfer_policy='VIRTUAL local-card DMA: first two source bytes after real START; no DMA IRQ')
        return state

    def snapshot(self):
        return self._snapshot(detached=True)

    def trace_snapshot(self):
        return self.snapshot()


_DMA_SNAPSHOT = SIMDMAChannel.snapshot


def live_dma_snapshot(snapshot):
    """Borrow native DMA history for an immediate read-only proof."""
    if (type(snapshot) is MethodType and snapshot.__func__ is _DMA_SNAPSHOT
            and type(snapshot.__self__) is SIMDMAChannel):
        return snapshot.__self__._snapshot(detached=False)
    return snapshot()
