"""Bounded virtual replies for two original initializer B4/B2 passes.

An optional exact-u32 virtual input supplies data, not hardware identity. The
native service still clocks three bytes, waits, stores/merges the two reply
bytes, releases its selection, resets the controller and returns its own count.
Both initializer passes were observed in an original-reset checkpoint lineage.
Later callers and the physical source of these values remain unknown.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY = 'ot756-task1002-two-initializer-b4-b2-material-replies-v2'
BASE, TABLE, HANDLE = 0x06009800, 0x03168314, 0x03168244
STACK_BASE, STACK_SIZE, ENTRY = 0x0314E948, 0xC80, 0x03CD66DB
EXPECTED, OBJECT = 0x32EB4, 0x32E40
COMPLETION_TICKS = 1
REQUESTS = (0xB4, 0xB2)
INITIALIZER_CALLS = (0x03CD7166, 0x03CD7180)
INITIALIZER_RETURNS = (0x03CD716B, 0x03CD7185)
CONTEXT, FRAME_EXTENT, MAX_CALLS = 0x32EDC, 0xB8, 4
READ_SITES = {BASE+4: (0x16332,0x1634C,0x16366,0x16394,0x1639A,0x163DA),
              BASE+0x14: (0x16330,0x163BE,0x163D0)}
WRITE_SITES = {BASE: (0x1632A,0x16378,0x163EE), BASE+8: (0x16344,0x1635E)}
# No future reply byte at SP+39/+3A, opaque saved registers or stack padding.
FRAME_WORDS = (0xC,0x10,0x14,0x1C,0x20,0x24,0x34,0x3C,0x44,0x4C,
               0x60,0x64,0x74,0x7C,0x94,0x98,0x9C,0xB4)
CODE_SPANS = ((0x16284,0x18C), (0x03B6B1BC,0x10),
              (0x03B4A5FC,0x56), (0x03B4A668,0x30),
              (0x03BBA964,0x3A), (0x03BBAA04,0xC),
              (0x11AD4,8), (0x11F00,0x40),
              (0x03CDA738,0x98), (0x03CD7EE0,0xC),
              (0x03CD6FA4,0x5C), (0x03CD7000,0x194), (0x03CD72CC,0x1C),
              (0x03CD66DA,0x2EC), (0x03B8499C,0x10), (0x03B486E8,4))
OWNER_FIELDS = {'sp','tcb','descriptor','handle','request','reply','source','output','frame',
                'pass_index','initializer_call','initializer_return'}
HISTORY_FIELDS = {'sequence','sp','tcb','descriptor','handle','request','reply',
                  'source','output','started_ticks','started_epoch','completed_ticks',
                  'completed_epoch','cleanup_ticks','cleanup_epoch',
                  'pass_index','initializer_call','initializer_return'}
RECEIPT_FIELDS = {'pc','post','sp','value','ticks','epoch','instruction_entries'}


def integer(value, lower=0, upper=0xFFFFFFFF):
    return type(value) is int and lower <= value <= upper


class SerialMaterialReply:
    def __init__(self, machine, transport):
        self.machine, self.transport = machine, transport
        self.phase = 'idle'
        self.owner = None
        self.tx_bytes, self.rx_bytes = [], []
        self.pending = None
        self.calls = 0
        self.history = deque(maxlen=32)
        self.receipt = None
        self.last_ticks, self.last_epoch = transport.elapsed_ticks, transport.epochs

    @property
    def active(self):
        return self.phase != 'idle'

    @staticmethod
    def handles(address):
        return type(address) is int and address in (BASE,BASE+4,BASE+8,BASE+0x14)

    def owns_site(self, address):
        if not self.handles(address):return False
        # Active ownership must never fall through to an unrelated endpoint.
        if self.active:return True
        cpu = self.machine.cpu
        if not 0x162D8 <= cpu.reg(15) < 0x16410:return False
        sp = cpu.reg(13)
        if not integer(sp) or sp & 3 or not STACK_BASE <= sp < sp+0x38 <= STACK_BASE+STACK_SIZE:
            return False
        return self.machine.u32(sp+0x34) == 0x03B4A617

    def _fail(self, reason):
        raise Trap(f'OT756 material serial reply: {reason}; {self.machine.context()}')

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        from .serial_fifo import SerialFIFO
        from .serial_rx_error import ReceiveError
        machine, transport = self.machine, self.transport
        board, profile = getattr(machine,'board',None), getattr(machine,'profile',None)
        library = getattr(machine,'rom_library',None)
        pair = getattr(profile,'virtual_property_pair',None)
        if (type(self) is not SerialMaterialReply
                or type(profile) is not OT756Profile or not hasattr(profile,'virtual_property_pair')
                or pair is not None and not integer(pair)
                or type(transport) is not SerialFIFO or transport.machine is not machine
                or getattr(board,'machine',None) is not machine
                or getattr(board,'serial',None) is not transport
                or getattr(transport,'material_reply',None) is not self
                or type(library) is not RomLibrary or library.machine is not machine
                or type(transport.receive_error) is not ReceiveError
                or transport.receive_error.machine is not machine
                or transport.receive_error.transport is not transport):
            raise ValueError('Invalid optional material-pair/endpoint ownership')
        return pair, library

    def _lease(self, address=None):
        lease = self.machine.device_transaction
        if lease is None:return
        if (address is not None and type(lease) is tuple and len(lease)==3
                and lease[0] is self.machine.board
                and type(lease[1]) is int and type(lease[2]) is int
                and lease[1] == address and lease[2] == address+2):return
        self._fail('foreign MMIO transaction or non-exact native halfword write lease')

    def _clock(self):
        if (not integer(self.transport.elapsed_ticks,upper=(1<<63)-1)
                or not integer(self.transport.epochs,upper=(1<<63)-1)
                or self.transport.epochs > self.transport.elapsed_ticks
                or (self.last_ticks,self.last_epoch) !=
                   (self.transport.elapsed_ticks,self.transport.epochs)):
            self._fail('transport epoch must be observed once before access/archive')

    def _hardware(self, write_address=None):
        from .interrupts import InterruptController
        pair, library = self._configuration()
        self._lease(write_address)
        transport, board = self.transport, self.machine.board
        irq = board.interrupts
        if (type(irq) is not InterruptController or type(irq.depth) is not int
                or not 0 <= irq.depth <= 0xFFFF
                or transport.initialized is not True or transport.phase != 'idle'
                or transport.owner is not None or transport.pending is not None
                or transport.tx_queue != [] or transport.rx_tokens != []
                or transport.receive_error.phase != 'idle'
                or type(board.requested_clock_mask) is not int
                or not board.requested_clock_mask & 0x10):
            self._fail('physical serial bus/configuration/clock is owned elsewhere')
        library._image()
        for address,size in CODE_SPANS:library._original(address,size)
        return pair, library

    def _frame_proof(self, sp, pair, library, *, cleanup=False, captured=None):
        machine, u32 = self.machine, self.machine.u32
        if (pair is None or not integer(sp) or sp & 3
                or not STACK_BASE <= sp < sp+FRAME_EXTENT <= STACK_BASE+STACK_SIZE):
            self._fail('disabled input or native task1002 relative frame extent')
        library._ram(STACK_BASE,STACK_SIZE,'material-reply task1002 stack')
        library._ram(TABLE,0x2C,'material-reply descriptor table/controller')
        if (u32(0x660),u32(0x664),u32(0x668)) != (0x1A3C,50,0x40):
            self._fail('native initialized TCB pool')
        tcb = u32(0x2D30) if captured is None else captured['tcb']
        if not integer(tcb,0x1A3C,0x26BB) or (tcb-0x1A3C)%0x40:
            self._fail('task1002 TCB pool slot')
        library._ram(tcb,0x40,'material-reply TCB')
        if (u32(tcb+0x18),u32(tcb+0x1C),u32(STACK_BASE)) != (STACK_BASE,STACK_SIZE,ENTRY):
            self._fail('original task1002 profile/entry lifetime')
        handle = u32(sp+0x14)
        if handle not in (1,2) or u32(HANDLE) != handle:
            self._fail('original bounded channel handle')
        descriptor = TABLE+0x10*(handle-1)
        library._ram(descriptor,0xF,'native initialized descriptor fields')
        if (u32(descriptor) != (0 if cleanup else sp+4)
                or u32(descriptor+4) != 0x03BBA965 or u32(descriptor+8) != 0x03BBA983
                or machine.read(descriptor+0xC,2) != b'\x01\0'
                or machine.read(descriptor+0xE,1) != b'\x07'
                or u32(TABLE+0x20) != descriptor):
            self._fail('native descriptor/callback/control/active selection')
        pin_values=(0x8003,) if cleanup else (3,0x8003) if self.phase=='complete' and not self.rx_bytes else (3,)
        if (machine.board.configuration.get(0x06002024)!=0x8A6A
                or machine.board.configuration.get(0x060080AC) not in pin_values):
            self._fail('native existing select/release GPIO configuration')
        request = machine.read(sp+0x38,1)[0]
        if request not in REQUESTS:self._fail('only B4/B2 data selectors are defined')
        output = sp+(0x5E if request==0xB4 else 0x5C)
        pass_index=self.calls//2
        if not integer(pass_index,upper=1):self._fail('finite initializer passes exhausted')
        expected = {0xC:1,0x10:2,0x1C:1,0x20:2,0x24:output,0x34:0x03B4A617,
            0x3C:sp+0x5C,0x44:0x03B4A63B if request==0xB4 else 0x03B4A647,
            0x4C:0x03CDA749,0x60:0,0x64:CONTEXT,0x74:0x03CD7EE9,0x7C:0x03CD6FD7,
            0x94:EXPECTED,0x98:OBJECT,0x9C:0x03CD7069,
            0xB4:INITIALIZER_RETURNS[pass_index]}
        frame = {offset:u32(sp+offset) for offset in FRAME_WORDS}
        if any(frame[offset] != value for offset,value in expected.items()):
            self._fail('original sparse word/property/material/startup ancestry')
        reply = (pair>>16)&0xFFFF if request==0xB4 else pair&0xFFFF
        proof = dict(sp=sp,tcb=tcb,descriptor=descriptor,handle=handle,request=request,
                     reply=reply,source=sp+0x38,output=output,frame=frame,
                     pass_index=pass_index,initializer_call=INITIALIZER_CALLS[pass_index],
                     initializer_return=INITIALIZER_RETURNS[pass_index])
        if captured is not None and proof != captured:
            self._fail('captured transaction input/frame/configuration changed')
        return proof

    def _context(self, address, width, operation):
        machine, cpu = self.machine, self.machine.cpu
        sites = READ_SITES if operation=='read' else WRITE_SITES
        pc = cpu.reg(15)
        if (type(address) is not int or type(width) is not int
                or address not in sites or pc not in sites[address]
                or width != (1 if address==BASE+0x14 else 2)
                or machine.remapped is not True or cpu.cpsr & 0x3F != 0x33
                or cpu.reg(14) != (0x163E7 if pc==0x163EE else 0x16327)
                or cpu.reg(10) != STACK_BASE or machine.read(0x2D35,1) != b'\0'):
            self._fail('unsupported original access/state/width/IRQ/caller')
        self._clock()
        pair, library = self._hardware(address if operation=='write' else None)
        proof = self._frame_proof(cpu.reg(13),pair,library,cleanup=pc==0x163EE,captured=self.owner)
        descriptor = proof['descriptor']
        if (machine.u32(0x2D30) != proof['tcb'] or cpu.reg(4) != descriptor
                or cpu.reg(7) != 2
                or cpu.reg(6) != (BASE if pc in (0x163DA,0x163D0,0x163EE) else 1)
                or (machine.board.interrupts.depth != 0 if pc in (0x16394,0x1639A)
                    else machine.board.interrupts.depth <= 0)):
            self._fail('original native descriptor/count registers and gate phase')
        if pc==0x163BE and cpu.reg(5)!=2 or pc==0x163EE and cpu.reg(5)!=0:
            self._fail('native remaining RX count at discard/cleanup')
        source = proof['source']
        pointer = machine.u32(proof['sp']+0x18)
        if pc in (0x1632A,0x16330,0x16332,0x1634C):expected_pointer=source
        elif pc==0x163D0:expected_pointer=source+4-len(self.rx_bytes)
        elif pc==0x163DA:expected_pointer=source+3-len(self.rx_bytes)
        elif pc==0x163EE:expected_pointer=source+3
        else:expected_pointer=source+1
        if pointer != expected_pointer:self._fail('native advancing buffer pointer')
        if pc in (0x16394,0x1639A,0x163BE,0x163DA,0x163D0,0x163EE):
            if not 1 <= machine.u32(TABLE+0x24) <= 0x8000:
                self._fail('native timeout count exhausted or unproved')
        return pc, proof

    def _receipt(self, pc, sp, value):
        self.receipt = dict(pc=pc,post=pc+2,sp=sp,value=value,
                            ticks=self.last_ticks,epoch=self.last_epoch,
                            instruction_entries=self.machine.instruction_entries)

    def read(self, address, width):
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        pc,proof = self._context(address,width,'read')
        if self.owner is None:self._fail('read without an owned material transaction')
        if address==BASE+4:
            if pc==0x16332 and (self.phase!='queue' or self.tx_bytes or self.rx_bytes):
                self._fail('pre-transfer empty status phase')
            if pc==0x1634C and (self.phase!='queue' or self.tx_bytes):
                self._fail('only the one native command byte may be queued')
            if pc==0x16366 and (self.phase!='queue' or len(self.tx_bytes) not in (1,2)):
                self._fail('only two native dummy clocks may be queued')
            if pc==0x163DA and (self.phase!='complete' or len(self.rx_bytes) not in (1,2)
                    or self.machine.cpu.reg(5)!=len(self.rx_bytes)):
                self._fail('native two-byte reply drain count')
            if pc in (0x16394,0x1639A) and self.phase not in ('busy','complete'):
                self._fail('status wait without a started transfer')
            return len(self.rx_bytes)  # No invented TXfull, abort, IRQ or ready bit.
        if pc==0x16330:
            if self.phase!='queue' or self.tx_bytes or self.rx_bytes:
                self._fail('unproved original pre-transfer discard')
            return 0  # Dead data immediately overwritten by original status read.
        if self.phase!='complete':self._fail('reply before positive-epoch transport completion')
        if pc==0x163BE:
            if len(self.rx_bytes)!=3 or self.rx_bytes[0] is not None:
                self._fail('only the command-response token may be discarded')
            value=0
        else:
            if (len(self.rx_bytes) not in (1,2) or self.machine.cpu.reg(5)!=len(self.rx_bytes)
                    or self.machine.cpu.reg(1)!=proof['source']+3-len(self.rx_bytes)):
                self._fail('native RX destination/remaining count')
            value=self.rx_bytes[0]
        self.rx_bytes.pop(0)
        self._receipt(pc,proof['sp'],value)
        return value

    def write(self, address, width, value):
        if not integer(value,upper=0xFFFF):self._fail('exact original halfword value')
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        pc,proof = self._context(address,width,'write')
        cpu=self.machine.cpu
        if pc==0x1632A:
            if (value!=0 or cpu.reg(0)!=0 or self.phase!='idle' or self.calls>=MAX_CALLS
                    or proof['request']!=REQUESTS[self.calls%2]):
                self._fail('only B4/B2 in each of two finite initializer passes may begin')
            if self.calls and any(proof[k]!=self.history[0][k] for k in ('sp','tcb','descriptor','handle','source')):
                self._fail('all four queries retain the original initializer scalar lineage')
            self.owner=proof;self.phase='queue'
        elif pc==0x16344:
            if (self.phase!='queue' or self.tx_bytes or value!=proof['request']
                    or cpu.reg(3)!=value or cpu.reg(2)!=1 or cpu.reg(5)!=proof['source']+1):
                self._fail('original one-byte command ownership')
            self.tx_bytes.append(value)
        elif pc==0x1635E:
            if (self.phase!='queue' or len(self.tx_bytes) not in (1,2)
                    or value!=0 or cpu.reg(5)!=0 or cpu.reg(2)!=3-len(self.tx_bytes)):
                self._fail('original two zero-valued RX clock writes')
            self.tx_bytes.append(0)
        elif pc==0x16378:
            if (value!=1 or cpu.reg(3)!=1 or cpu.reg(2)!=3 or self.phase!='queue'
                    or self.tx_bytes!=[proof['request'],0,0] or self.rx_bytes
                    or self.machine.u32(TABLE+0x28)!=3):
                self._fail('start requires all three actual native clock writes')
            self.pending=dict(started_ticks=self.last_ticks,started_epoch=self.last_epoch,
                              due_ticks=self.last_ticks+COMPLETION_TICKS)
            self.phase='busy'
        else:
            if (value!=0x200 or cpu.reg(0)!=0x200 or self.phase!='complete' or self.rx_bytes):
                self._fail('cleanup requires both native reply reads and descriptor release')
            record={k:proof[k] for k in HISTORY_FIELDS & set(proof)}
            record.update(sequence=self.calls+1,**self.pending,
                          cleanup_ticks=self.last_ticks,cleanup_epoch=self.last_epoch)
            record.pop('due_ticks')
            self.history.append(record);self.calls+=1
            self.phase='idle';self.owner=self.pending=None;self.tx_bytes=[]
        self._receipt(pc,proof['sp'],value)

    def observe_epoch(self):
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        ticks,epoch=self.transport.elapsed_ticks,self.transport.epochs
        if (ticks,epoch)==(self.last_ticks,self.last_epoch):return
        if (not integer(ticks,upper=(1<<63)-1) or not integer(epoch,upper=(1<<63)-1)
                or ticks<=self.last_ticks or epoch!=self.last_epoch+1):
            self._fail('transport clock must advance by one existing positive epoch')
        if self.owner is not None:
            self._lease()
            pair,library=self._hardware()
            released=self.phase=='complete' and not self.rx_bytes and self.machine.u32(self.owner['descriptor'])==0
            self._frame_proof(self.owner['sp'],pair,library,cleanup=released,captured=self.owner)
        if self.phase=='busy' and ticks>=self.pending['due_ticks']:
            self.pending.update(completed_ticks=ticks,completed_epoch=epoch)
            word=self.owner['reply']
            self.rx_bytes=[None,word>>8,word&0xFF]
            self.tx_bytes=[];self.phase='complete'
        self.last_ticks,self.last_epoch=ticks,epoch

    def _structure(self):
        fields={'machine','transport','phase','owner','tx_bytes','rx_bytes','pending',
                'calls','history','receipt','last_ticks','last_epoch'}
        if (set(vars(self))!=fields or self.phase not in ('idle','queue','busy','complete')
                or not integer(self.machine.instruction_entries,upper=(1<<63)-1)
                or not integer(self.last_ticks,upper=(1<<63)-1)
                or not integer(self.last_epoch,upper=(1<<63)-1) or self.last_epoch>self.last_ticks
                or not integer(self.calls,upper=MAX_CALLS) or type(self.tx_bytes) is not list
                or type(self.rx_bytes) is not list or len(self.tx_bytes)>3 or len(self.rx_bytes)>3
                or any(not integer(v,upper=255) for v in self.tx_bytes)
                or any(v is not None and not integer(v,upper=255) for v in self.rx_bytes)
                or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=self.calls
                or (self.owner is None)!=(self.phase=='idle')
                or (self.pending is not None)!=(self.phase in ('busy','complete'))
                or self.phase=='idle' and (self.tx_bytes or self.rx_bytes)
                or self.phase=='queue' and self.rx_bytes
                or self.phase=='busy' and self.rx_bytes
                or self.phase=='complete' and self.tx_bytes):
            raise ValueError('Invalid material-reply protocol structure')
        pair,_=self._configuration()
        for index,record in enumerate(self.history):
            if (type(record) is not dict or set(record)!=HISTORY_FIELDS
                    or any(not integer(v,upper=(1<<63)-1) for v in record.values())
                    or record['sequence']!=index+1 or record['request']!=REQUESTS[index%2]
                    or record['pass_index']!=index//2
                    or record['initializer_call']!=INITIALIZER_CALLS[index//2]
                    or record['initializer_return']!=INITIALIZER_RETURNS[index//2]
                    or record['handle'] not in (1,2)
                    or record['descriptor']!=TABLE+16*(record['handle']-1)
                    or not STACK_BASE<=record['sp']<record['sp']+FRAME_EXTENT<=STACK_BASE+STACK_SIZE
                    or record['sp']&3
                    or record['source']!=record['sp']+0x38
                    or record['output']!=record['sp']+(0x5E if index%2==0 else 0x5C)
                    or pair is None or record['reply']!=((pair>>16)&0xFFFF if index%2==0 else pair&0xFFFF)
                    or not 0x1A3C<=record['tcb']<0x26BC or (record['tcb']-0x1A3C)%0x40
                    or not record['started_ticks']<record['completed_ticks']<=record['cleanup_ticks']<=self.last_ticks
                    or not record['started_epoch']<record['completed_epoch']<=record['cleanup_epoch']<=self.last_epoch
                    or any(record[k+'_epoch']>record[k+'_ticks'] for k in ('started','completed','cleanup'))):
                raise ValueError('Invalid retired material-reply scalar history')
            if index and (any(record[k]!=self.history[0][k] for k in ('sp','tcb','descriptor','handle','source'))
                    or record['started_ticks']<self.history[index-1]['cleanup_ticks']
                    or record['started_epoch']<self.history[index-1]['cleanup_epoch']):
                raise ValueError('Invalid scalar two-pass query ownership/chronology')
        if self.owner is not None:
            if (type(self.owner) is not dict or set(self.owner)!=OWNER_FIELDS
                    or type(self.owner['frame']) is not dict or set(self.owner['frame'])!=set(FRAME_WORDS)
                    or any(type(k) is not int or not integer(v) for k,v in self.owner['frame'].items())
                    or any(not integer(v) for k,v in self.owner.items() if k!='frame')
                    or self.calls>=MAX_CALLS or self.owner['request']!=REQUESTS[self.calls%2]
                    or self.owner['pass_index']!=self.calls//2
                    or self.owner['initializer_call']!=INITIALIZER_CALLS[self.calls//2]
                    or self.owner['initializer_return']!=INITIALIZER_RETURNS[self.calls//2]):
                raise ValueError('Invalid active material-reply scalar owner')
            if self.calls and any(self.owner[k]!=self.history[0][k] for k in ('sp','tcb','descriptor','handle','source')):
                raise ValueError('Invalid active two-pass scalar lineage')
            request=self.owner['request']
            if (self.phase=='queue' and self.tx_bytes not in ([],[request],[request,0],[request,0,0])
                    or self.phase=='busy' and self.tx_bytes!=[request,0,0]
                    or self.phase=='complete' and self.rx_bytes not in
                       ([None,self.owner['reply']>>8,self.owner['reply']&255],
                        [self.owner['reply']>>8,self.owner['reply']&255],[self.owner['reply']&255],[])):
                raise ValueError('Invalid active material-reply byte queues')
            if self.pending is not None:
                p=self.pending
                keys={'started_ticks','started_epoch','due_ticks'}
                if self.phase=='complete':keys|={'completed_ticks','completed_epoch'}
                if (type(p) is not dict or set(p)!=keys
                        or any(not integer(v,upper=(1<<63)-1) for v in p.values())
                        or p['due_ticks']!=p['started_ticks']+COMPLETION_TICKS
                        or p['started_ticks']>self.last_ticks or p['started_epoch']>self.last_epoch
                        or p['started_epoch']>p['started_ticks']
                        or self.phase=='busy' and self.last_ticks>=p['due_ticks']
                        or self.phase=='complete' and
                           (not p['due_ticks']<=p['completed_ticks']<=self.last_ticks
                            or not p['started_epoch']<p['completed_epoch']<=self.last_epoch
                            or p['completed_epoch']>p['completed_ticks'])):
                    raise ValueError('Invalid material-reply positive-epoch completion')
        if self.receipt is not None:
            r=self.receipt
            if (type(r) is not dict or set(r)!=RECEIPT_FIELDS
                    or any(not integer(v,upper=(1<<63)-1) for v in r.values())
                    or r['pc'] not in (0x1632A,0x16344,0x1635E,0x16378,0x163BE,0x163D0,0x163EE)
                    or r['post']!=r['pc']+2 or r['ticks']>self.last_ticks or r['epoch']>self.last_epoch
                    or r['instruction_entries']>self.machine.instruction_entries):
                raise ValueError('Invalid material-reply receipt')
            expected={0x1632A:0,0x1635E:0,0x16378:1,0x163BE:0,0x163EE:0x200}.get(r['pc'])
            if r['pc']==0x16344:expected=self.owner['request'] if self.owner is not None else None
            if r['pc']==0x163D0:
                if self.owner is None or self.phase!='complete' or len(self.rx_bytes) not in (0,1):
                    raise ValueError('Invalid RX receipt lifetime')
                expected=self.owner['reply']>>8 if len(self.rx_bytes)==1 else self.owner['reply']&255
            receipt_sp=self.owner['sp'] if self.owner is not None else self.history[-1]['sp'] if self.history else None
            if r['value']!=expected or r['sp']!=receipt_sp or r['epoch']>r['ticks']:
                raise ValueError('Invalid material-reply scalar receipt value/owner')
        elif self.owner is not None or self.calls:
            raise ValueError('Owned material work is missing its instruction receipt')

    def _archive_boundary(self):
        """Reject partial host callbacks; preserve actual retired instructions.

        Nested work may use another SP/PC. Exact original MMIO sites and their
        immediately following instructions require their own current ABI. In
        particular a second native dummy/read at the same PC is distinguished
        by its remaining count, rather than blanket-rejecting reused sites.
        """
        cpu=self.machine.cpu;pc=cpu.reg(15)
        r=self.receipt
        if self.owner is not None:
            o=self.owner
            if pc==0x1632A:raise ValueError('Unretired initial queue write')
            if pc in (0x16344,0x1635E,0x16378,0x163BE,0x163D0):
                address=BASE+8 if pc in (0x16344,0x1635E) else BASE+0x14 if pc in (0x163BE,0x163D0) else BASE
                operation='read' if pc in (0x163BE,0x163D0) else 'write'
                self._context(address,1 if operation=='read' else 2,operation)
                if (pc==0x16344 and (self.phase!='queue' or self.tx_bytes)
                        or pc==0x1635E and (self.phase!='queue' or len(self.tx_bytes) not in (1,2)
                                          or cpu.reg(2)!=3-len(self.tx_bytes))
                        or pc==0x16378 and (self.phase!='queue' or self.tx_bytes!=[o['request'],0,0])
                        or pc==0x163BE and (self.phase!='complete' or len(self.rx_bytes)!=3)
                        or pc==0x163D0 and (self.phase!='complete' or len(self.rx_bytes) not in (1,2)
                                          or cpu.reg(5)!=len(self.rx_bytes))):
                    raise ValueError('Unretired mutating material-reply callback')
        if r is None or self.machine.instruction_entries>r['instruction_entries']+1 or pc!=r['post']:return
        if (cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=r['sp'] or cpu.reg(10)!=STACK_BASE
                or cpu.reg(14)!=(0x163E7 if r['pc']==0x163EE else 0x16327)):
            raise ValueError('Invalid actual post-MMIO CPU boundary')
        if r['pc'] in (0x163BE,0x163D0) and cpu.reg(2)!=r['value']:
            raise ValueError('Original LDRB result has not retired into R2')
        if r['pc']==0x163D0:
            remaining=len(self.rx_bytes)
            if (self.owner is None or cpu.reg(5)!=remaining+1
                    or cpu.reg(1)!=self.owner['source']+2-remaining
                    or self.machine.u32(r['sp']+0x18)!=self.owner['source']+3-remaining):
                raise ValueError('Post-LDRB native destination/count')
        if r['pc']==0x163EE and (self.phase!='idle' or cpu.reg(0)!=0x200 or cpu.reg(6)!=BASE):
            raise ValueError('Original cleanup STRH has not retired')

    def validate_state(self):
        try:
            self._structure();self._lease();self._clock()
            if self.owner is not None:
                pair,library=self._hardware()
                released=self.phase=='complete' and not self.rx_bytes and self.machine.u32(self.owner['descriptor'])==0
                self._frame_proof(self.owner['sp'],pair,library,cleanup=released,captured=self.owner)
            if (self.owner is None and self.receipt is not None
                    and self.machine.instruction_entries<=self.receipt['instruction_entries']+1
                    and self.machine.cpu.reg(15)==0x163EE):
                raise ValueError('Unretired cleanup STRH')
            self._archive_boundary()
        except Trap as error:raise ValueError(str(error)) from error

    def summary(self):
        pair,_=self._configuration()
        return dict(policy=POLICY,enabled=pair is not None,phase=self.phase,calls=self.calls,
                    last_ticks=self.last_ticks,last_epoch=self.last_epoch,
                    queued=len(self.tx_bytes),received=len(self.rx_bytes),
                    pending=deepcopy(self.pending),history=list(self.history),
                    limitation='Exactly two initializer B4/B2 passes; pass1 static until observed; physical identity and maintenance callers remain unknown')
