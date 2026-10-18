"""Two owned task1008 E0 wire replies under an explicit virtual input.

The original receiver clocks E0/zero, discards its first token, stores the one
reply byte, returns its count and releases the native descriptor. Bits7/6 are
consumed by the two original wrappers. Their physical meaning is unrecovered;
this input does not represent SIM presence or replace either consumer.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY = 'ot756-task1008-two-owned-e0-query-replies-v1'
BASE, TABLE, HANDLE = 0x06009800, 0x03168314, 0x03168244
STACK_BASE, STACK_SIZE, ENTRY = 0x0314C524, 0x3E8, 0x03B476DD
FIRST_SP, COMPLETION_TICKS, MAX_CALLS = STACK_BASE+STACK_SIZE-0xC0, 1, 2
READ_SITES = {BASE+4: (0x16332,0x1634C,0x16366,0x16394,0x1639A,0x163DA),
              BASE+0x14: (0x16330,0x163BE,0x163D0)}
WRITE_SITES = {BASE: (0x1632A,0x16378,0x163EE), BASE+8: (0x16344,0x1635E)}
# No reply scratch +41, opaque saved registers, or second caller output +50.
COMMON_WORDS = (0xC,0x10,0x14,0x1C,0x20,0x24,0x34,0x38,0x3C,0x4C)
ANCESTORS = (((0x5C,0x03B4A251),(0x6C,0x03B47757),(0xB4,0x03B80EF3)),
             ((0x5C,0x03B47757),(0xA4,0x03B80EF3)))
CODE_SPANS = ((0x16284,0x18C),(0x03B6B1BC,0x10),(0x03B4A59C,0x22),
              (0x03B4A66C,4),(0x03B4A8EE,0x2E),(0x03B4A822,0x28),
              (0x03B499EC,0x32),(0x03B4A24A,0x40),
              (0x03B476DC,0xC4),(0x03B8492C,0x10),
              (0x03BBA964,0x3A),(0x03BBAA04,0xC),
              (0x11AD4,8),(0x11F00,0x40))
OWNER_FIELDS = {'ordinal','sp','tcb','descriptor','handle','request','reply','source','output','frame'}
HISTORY_FIELDS = OWNER_FIELDS-{'frame'} | {'sequence','started_ticks','started_epoch',
                  'completed_ticks','completed_epoch','cleanup_ticks','cleanup_epoch'}
RECEIPT_FIELDS = {'pc','post','sp','value','ticks','epoch','instruction_entries'}


def integer(value, lower=0, upper=0xFFFFFFFF):
    return type(value) is int and lower <= value <= upper


class SerialQueryReply:
    def __init__(self, machine, transport):
        self.machine, self.transport = machine, transport
        self.phase, self.owner, self.pending = 'idle', None, None
        self.tx_bytes, self.rx_bytes = [], []
        self.calls, self.history, self.receipt = 0, deque(maxlen=32), None
        self.last_ticks, self.last_epoch = transport.elapsed_ticks, transport.epochs

    @property
    def active(self):
        return self.phase != 'idle'

    @staticmethod
    def handles(address):
        return type(address) is int and address in (BASE,BASE+4,BASE+8,BASE+0x14)

    def owns_site(self, address):
        if not self.handles(address):return False
        if self.active:return True  # Never fall through after accepting ownership.
        if not 0x162D8 <= self.machine.context()['pc'] < 0x16410:return False
        if getattr(getattr(self.machine,'profile',None),'virtual_task_query_status',None) is None:
            return False  # The old negative policy remains the default.
        sp=self.machine.cpu.reg(13)
        if sp not in (FIRST_SP,FIRST_SP+0x10):return False
        return self.machine.u32(sp+0x34)==0x03B4A5B3

    def _fail(self, reason):
        raise Trap(f'OT756 task query reply: {reason}; {self.machine.context()}')

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        from .serial_fifo import SerialFIFO
        from .serial_rx_error import ReceiveError
        from .serial_material_reply import SerialMaterialReply
        m,t=self.machine,self.transport
        b,p=getattr(m,'board',None),getattr(m,'profile',None)
        library=getattr(m,'rom_library',None)
        status=getattr(p,'virtual_task_query_status',None)
        if (type(self) is not SerialQueryReply or type(p) is not OT756Profile
                or not hasattr(p,'virtual_task_query_status')
                or status is not None and (not integer(status,upper=0xFF) or status&~0xC0)
                or type(t) is not SerialFIFO or t.machine is not m
                or getattr(b,'machine',None) is not m or getattr(b,'serial',None) is not t
                or getattr(t,'query_reply',None) is not self
                or type(library) is not RomLibrary or library.machine is not m
                or type(t.receive_error) is not ReceiveError or t.receive_error.machine is not m
                or t.receive_error.transport is not t
                or type(t.material_reply) is not SerialMaterialReply
                or t.material_reply.machine is not m or t.material_reply.transport is not t):
            raise ValueError('Invalid optional task-query input/endpoint ownership')
        return status,library

    def _lease(self, address=None):
        lease=self.machine.device_transaction
        if lease is None:return
        if (address is not None and type(lease) is tuple and len(lease)==3
                and lease[0] is self.machine.board
                and type(lease[1]) is int and type(lease[2]) is int
                and lease[1]==address and lease[2]==address+2):return
        self._fail('foreign MMIO transaction or non-exact native halfword write lease')

    def _clock(self):
        t=self.transport
        if (not integer(t.elapsed_ticks,upper=(1<<63)-1) or not integer(t.epochs,upper=(1<<63)-1)
                or t.epochs>t.elapsed_ticks
                or (self.last_ticks,self.last_epoch)!=(t.elapsed_ticks,t.epochs)):
            self._fail('transport epoch must be observed before access/archive')

    def _prefix(self):
        error=self.transport.receive_error
        if (any(type(v) is not int for v in (error.attempt_count,error.error_count,error.cleanup_count))
                or (error.attempt_count,error.error_count,error.cleanup_count)!=(16,16,16)
                or len(error.history)!=14 or len(error.queued_history)!=2
                or error.phase!='idle' or error.owner is not None or error.pending is not None
                or error.tx_bytes or error.rx_tokens):
            self._fail('requires the retired fourteen startup plus two native API error queries')
        try:error._validate_history()
        except ValueError as error:self._fail('invalid retired negative prefix: '+str(error))

    def _hardware(self, write_address=None):
        from .interrupts import InterruptController
        status,library=self._configuration()
        self._lease(write_address)
        t,b=self.transport,self.machine.board
        irq=b.interrupts
        if (type(irq) is not InterruptController or not integer(irq.depth,upper=0xFFFF)
                or t.initialized is not True or t.phase!='idle' or t.owner is not None
                or t.pending is not None or t.tx_queue!=[] or t.rx_tokens!=[]
                or t.material_reply.phase!='idle' or t.material_reply.owner is not None
                or t.material_reply.pending is not None or t.material_reply.tx_bytes
                or t.material_reply.rx_bytes or type(b.requested_clock_mask) is not int
                or not b.requested_clock_mask&0x10):
            self._fail('physical serial bus/configuration/clock owned elsewhere')
        self._prefix()
        library._image()
        for address,size in CODE_SPANS:library._original(address,size)
        return status,library

    def _frame_proof(self, sp, status, library, *, cleanup=False, captured=None):
        m,u32=self.machine,self.machine.u32
        ordinal=self.calls
        if (status is None or not integer(ordinal,upper=1) or type(sp) is not int
                or sp!=FIRST_SP+ordinal*0x10):
            self._fail('disabled input or finite task1008 query frame')
        library._ram(STACK_BASE,STACK_SIZE,'task1008 query stack')
        library._ram(TABLE,0x2C,'query descriptor/controller')
        library._ram(0x660,12,'native TCB pool header')
        library._ram(0x2D30,8,'native current task/IRQ flags')
        if (u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40):
            self._fail('native initialized TCB pool')
        tcb=u32(0x2D30) if captured is None else captured['tcb']
        if not integer(tcb,0x1A3C,0x26BB) or (tcb-0x1A3C)%0x40:
            self._fail('task1008 TCB pool slot')
        library._ram(tcb,0x40,'native task1008 TCB')
        if (u32(tcb+0x18),u32(tcb+0x1C),u32(STACK_BASE))!=(STACK_BASE,STACK_SIZE,ENTRY):
            self._fail('native task1008 profile/entry lifetime')
        if (u32(HANDLE)!=1 or u32(TABLE)!=(0 if cleanup else sp+4)
                or u32(TABLE+4)!=0x03BBA965 or u32(TABLE+8)!=0x03BBA983
                or m.read(TABLE+0xC,2)!=b'\x01\0' or m.read(TABLE+0xE,1)!=b'\x07'
                or u32(TABLE+0x20)!=TABLE):
            self._fail('native channel1 handle/descriptor/callback/selection')
        pin=(0x8003,) if cleanup else (3,0x8003) if self.phase=='complete' and not self.rx_bytes else (3,)
        if (m.board.configuration.get(0x06002024)!=0x8A6A
                or m.board.configuration.get(0x060080AC) not in pin):
            self._fail('native select/release GPIO configuration')
        expected={0xC:1,0x10:1,0x14:1,0x1C:1,0x20:1,0x24:1,
                  0x34:0x03B4A5B3,0x38:sp+0x50,
                  0x3C:0x03B4A905 if ordinal==0 else 0x03B4A835,
                  0x4C:0x03B499F7 if ordinal==0 else 0x03B4A261,**dict(ANCESTORS[ordinal])}
        frame={offset:u32(sp+offset) for offset in expected}
        if (frame!=expected or m.read(sp+0x40,1)!=b'\xE0'
                or ordinal==0 and m.read(sp+0x50,1)!=b'\0'):
            self._fail('sparse initialized E0 wrapper/task ancestry')
        proof=dict(ordinal=ordinal,sp=sp,tcb=tcb,descriptor=TABLE,handle=1,request=0xE0,
                   reply=status,source=sp+0x40,output=sp+0x50,frame=frame)
        if captured is not None and proof!=captured:
            self._fail('captured native input/frame/configuration changed')
        return proof

    def _context(self, address, width, operation):
        m,cpu=self.machine,self.machine.cpu
        pc=cpu.reg(15);sites=READ_SITES if operation=='read' else WRITE_SITES
        if (type(address) is not int or type(width) is not int or address not in sites
                or pc not in sites[address] or width!=(1 if address==BASE+0x14 else 2)
                or m.remapped is not True or cpu.cpsr&0x3F!=0x33
                or cpu.reg(14)!=(0x163E7 if pc==0x163EE else 0x16327)
                or cpu.reg(10)!=STACK_BASE or m.read(0x2D35,1)!=b'\0'):
            self._fail('unsupported original access/state/width/IRQ/caller')
        self._clock()
        status,library=self._hardware(address if operation=='write' else None)
        proof=self._frame_proof(cpu.reg(13),status,library,cleanup=pc==0x163EE,captured=self.owner)
        if (m.u32(0x2D30)!=proof['tcb'] or cpu.reg(4)!=TABLE or cpu.reg(7)!=1
                or cpu.reg(6)!=(BASE if pc in (0x163DA,0x163D0,0x163EE) else 1)
                or (m.board.interrupts.depth!=0 if pc in (0x16394,0x1639A)
                    else m.board.interrupts.depth<=0)):
            self._fail('native descriptor/count registers and gate phase')
        if pc==0x163BE and cpu.reg(5)!=1 or pc==0x163EE and cpu.reg(5)!=0:
            self._fail('native remaining RX count at discard/cleanup')
        if pc in (0x1632A,0x16330,0x16332,0x1634C):pointer=proof['source']
        elif pc in (0x163D0,0x163EE):pointer=proof['source']+2
        else:pointer=proof['source']+1
        if m.u32(proof['sp']+0x18)!=pointer:self._fail('native advancing buffer pointer')
        if pc in (0x16394,0x1639A,0x163BE,0x163DA,0x163D0,0x163EE):
            if not 1<=m.u32(TABLE+0x24)<=0x8000:self._fail('native timeout exhausted or unproved')
        return pc,proof

    def _receipt(self, pc, sp, value):
        self.receipt=dict(pc=pc,post=pc+2,sp=sp,value=value,ticks=self.last_ticks,
                          epoch=self.last_epoch,instruction_entries=self.machine.instruction_entries)

    def read(self, address, width):
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        pc,proof=self._context(address,width,'read')
        if self.owner is None:self._fail('read without an owned task query')
        if address==BASE+4:
            if pc in (0x16332,0x1634C) and (self.phase!='queue' or self.tx_bytes or self.rx_bytes):
                self._fail('pre-transfer empty status phase')
            if pc==0x16366 and (self.phase!='queue' or self.tx_bytes!=[0xE0]):
                self._fail('only the one native dummy clock may be queued')
            if pc==0x163DA and (self.phase!='complete' or len(self.rx_bytes)!=1
                    or self.machine.cpu.reg(5)!=1):self._fail('native one-byte reply drain count')
            if pc in (0x16394,0x1639A) and self.phase not in ('busy','complete'):
                self._fail('status wait without an actual started transfer')
            return len(self.rx_bytes)
        if pc==0x16330:
            if self.phase!='queue' or self.tx_bytes or self.rx_bytes:self._fail('unproved pre-transfer discard')
            return 0  # Dead data overwritten by the original status load.
        if self.phase!='complete':self._fail('reply before positive-epoch completion')
        if pc==0x163BE:
            if self.rx_bytes!=[None,proof['reply']]:self._fail('only the command token may be discarded')
            value=0
        else:
            if (self.rx_bytes!=[proof['reply']] or self.machine.cpu.reg(5)!=1
                    or self.machine.cpu.reg(1)!=proof['source']+1):
                self._fail('native RX destination/remaining count')
            value=proof['reply']
        self.rx_bytes.pop(0);self._receipt(pc,proof['sp'],value)
        return value

    def write(self, address, width, value):
        if not integer(value,upper=0xFFFF):self._fail('exact native halfword value required')
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        pc,proof=self._context(address,width,'write');cpu=self.machine.cpu
        if pc==0x1632A:
            if value!=0 or cpu.reg(0)!=0 or self.phase!='idle' or self.calls>=MAX_CALLS:
                self._fail('only two ordered E0 task queries may begin')
            if self.calls and proof['tcb']!=self.history[0]['tcb']:
                self._fail('both queries must retain the native task scalar lineage')
            self.owner=proof;self.phase='queue'
        elif pc==0x16344:
            if (self.phase!='queue' or self.tx_bytes or value!=0xE0 or cpu.reg(3)!=value
                    or cpu.reg(2)!=1 or cpu.reg(5)!=proof['source']+1):
                self._fail('original single command byte ownership')
            self.tx_bytes.append(value)
        elif pc==0x1635E:
            if (self.phase!='queue' or self.tx_bytes!=[0xE0] or value!=0
                    or cpu.reg(5)!=0 or cpu.reg(2)!=1):self._fail('original single zero RX clock')
            self.tx_bytes.append(0)
        elif pc==0x16378:
            if (value!=1 or cpu.reg(3)!=1 or cpu.reg(2)!=2 or self.phase!='queue'
                    or self.tx_bytes!=[0xE0,0] or self.rx_bytes or self.machine.u32(TABLE+0x28)!=2):
                self._fail('start requires both native clock writes')
            self.pending=dict(started_ticks=self.last_ticks,started_epoch=self.last_epoch,
                              due_ticks=self.last_ticks+COMPLETION_TICKS)
            self.phase='busy'
        else:
            if value!=0x200 or cpu.reg(0)!=0x200 or self.phase!='complete' or self.rx_bytes:
                self._fail('cleanup requires native RX consumption and descriptor release')
            record={k:proof[k] for k in HISTORY_FIELDS&set(proof)}
            record.update(sequence=self.calls+1,**self.pending,cleanup_ticks=self.last_ticks,
                          cleanup_epoch=self.last_epoch);record.pop('due_ticks')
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
            self._lease();status,library=self._hardware()
            released=self.phase=='complete' and not self.rx_bytes and self.machine.u32(TABLE)==0
            self._frame_proof(self.owner['sp'],status,library,cleanup=released,captured=self.owner)
        if self.phase=='busy' and ticks>=self.pending['due_ticks']:
            self.pending.update(completed_ticks=ticks,completed_epoch=epoch)
            self.rx_bytes=[None,self.owner['reply']];self.tx_bytes=[];self.phase='complete'
        self.last_ticks,self.last_epoch=ticks,epoch

    def _structure(self):
        fields={'machine','transport','phase','owner','tx_bytes','rx_bytes','pending',
                'calls','history','receipt','last_ticks','last_epoch'}
        if (set(vars(self))!=fields or self.phase not in ('idle','queue','busy','complete')
                or not integer(self.machine.instruction_entries,upper=(1<<63)-1)
                or not integer(self.last_ticks,upper=(1<<63)-1) or not integer(self.last_epoch,upper=(1<<63)-1)
                or self.last_epoch>self.last_ticks or not integer(self.calls,upper=MAX_CALLS)
                or type(self.tx_bytes) is not list or type(self.rx_bytes) is not list
                or len(self.tx_bytes)>2 or len(self.rx_bytes)>2
                or any(not integer(v,upper=255) for v in self.tx_bytes)
                or any(v is not None and not integer(v,upper=255) for v in self.rx_bytes)
                or type(self.history) is not deque or self.history.maxlen!=32 or len(self.history)!=self.calls
                or (self.owner is None)!=(self.phase=='idle')
                or (self.pending is not None)!=(self.phase in ('busy','complete'))
                or self.phase=='idle' and (self.tx_bytes or self.rx_bytes)
                or self.phase in ('queue','busy') and self.rx_bytes
                or self.phase=='complete' and self.tx_bytes):
            raise ValueError('Invalid task-query protocol structure')
        status,_=self._configuration()
        for index,h in enumerate(self.history):
            if (type(h) is not dict or set(h)!=HISTORY_FIELDS
                    or any(not integer(v,upper=(1<<63)-1) for v in h.values())
                    or h['sequence']!=index+1 or h['ordinal']!=index or h['sp']!=FIRST_SP+16*index
                    or h['request']!=0xE0 or h['handle']!=1 or h['descriptor']!=TABLE
                    or h['source']!=h['sp']+0x40 or h['output']!=h['sp']+0x50
                    or status is None or h['reply']!=status
                    or not 0x1A3C<=h['tcb']<0x26BC or (h['tcb']-0x1A3C)%0x40
                    or not h['started_ticks']<h['completed_ticks']<=h['cleanup_ticks']<=self.last_ticks
                    or not h['started_epoch']<h['completed_epoch']<=h['cleanup_epoch']<=self.last_epoch
                    or any(h[k+'_epoch']>h[k+'_ticks'] for k in ('started','completed','cleanup'))):
                raise ValueError('Invalid retired task-query scalar history')
            if index and (h['tcb']!=self.history[0]['tcb']
                    or h['started_ticks']<self.history[index-1]['cleanup_ticks']
                    or h['started_epoch']<self.history[index-1]['cleanup_epoch']):
                raise ValueError('Invalid task-query scalar chronology')
        if self.owner is not None:
            o=self.owner
            words=set(COMMON_WORDS)|{k for k,_ in ANCESTORS[min(self.calls,1)]}
            if (type(o) is not dict or set(o)!=OWNER_FIELDS or self.calls>=MAX_CALLS
                    or type(o['frame']) is not dict or set(o['frame'])!=words
                    or any(type(k) is not int or not integer(v) for k,v in o['frame'].items())
                    or any(not integer(v) for k,v in o.items() if k!='frame')
                    or o['ordinal']!=self.calls or o['sp']!=FIRST_SP+16*self.calls
                    or o['descriptor']!=TABLE or o['handle']!=1 or o['request']!=0xE0
                    or o['source']!=o['sp']+0x40 or o['output']!=o['sp']+0x50
                    or status is None or o['reply']!=status
                    or self.calls and o['tcb']!=self.history[0]['tcb']):
                raise ValueError('Invalid active task-query scalar owner')
            if (self.phase=='queue' and self.tx_bytes not in ([],[0xE0],[0xE0,0])
                    or self.phase=='busy' and self.tx_bytes!=[0xE0,0]
                    or self.phase=='complete' and self.rx_bytes not in ([None,status],[status],[])):
                raise ValueError('Invalid active task-query wire queues')
            if self.pending is not None:
                p=self.pending;keys={'started_ticks','started_epoch','due_ticks'}
                if self.phase=='complete':keys|={'completed_ticks','completed_epoch'}
                if (type(p) is not dict or set(p)!=keys
                        or any(not integer(v,upper=(1<<63)-1) for v in p.values())
                        or p['due_ticks']!=p['started_ticks']+COMPLETION_TICKS
                        or p['started_ticks']>self.last_ticks or p['started_epoch']>self.last_epoch
                        or p['started_epoch']>p['started_ticks']
                        or self.phase=='busy' and self.last_ticks>=p['due_ticks']
                        or self.phase=='complete' and (not p['due_ticks']<=p['completed_ticks']<=self.last_ticks
                            or not p['started_epoch']<p['completed_epoch']<=self.last_epoch
                            or p['completed_epoch']>p['completed_ticks'])):
                    raise ValueError('Invalid task-query positive-epoch completion')
        if self.receipt is not None:
            r=self.receipt
            if (type(r) is not dict or set(r)!=RECEIPT_FIELDS
                    or any(not integer(v,upper=(1<<63)-1) for v in r.values())
                    or r['pc'] not in (0x1632A,0x16344,0x1635E,0x16378,0x163BE,0x163D0,0x163EE)
                    or r['post']!=r['pc']+2 or r['ticks']>self.last_ticks or r['epoch']>self.last_epoch
                    or r['epoch']>r['ticks'] or r['instruction_entries']>self.machine.instruction_entries):
                raise ValueError('Invalid task-query receipt')
            expected={0x1632A:0,0x16344:0xE0,0x1635E:0,0x16378:1,0x163BE:0,
                      0x163D0:status,0x163EE:0x200}[r['pc']]
            sp=self.owner['sp'] if self.owner is not None else self.history[-1]['sp'] if self.history else None
            if (r['value']!=expected or r['sp']!=sp
                    or r['pc']==0x163D0 and (self.owner is None or self.phase!='complete' or self.rx_bytes)):
                raise ValueError('Invalid task-query receipt value/lifetime')
        elif self.owner is not None or self.calls:
            raise ValueError('Owned task-query work lacks its instruction receipt')

    def _archive_boundary(self):
        cpu=self.machine.cpu;pc=cpu.reg(15);r=self.receipt
        if self.owner is not None:
            o=self.owner
            if pc==0x1632A:raise ValueError('Unretired initial query queue write')
            if pc in (0x16344,0x1635E,0x16378,0x163BE,0x163D0):
                address=BASE+8 if pc in (0x16344,0x1635E) else BASE+0x14 if pc in (0x163BE,0x163D0) else BASE
                operation='read' if pc in (0x163BE,0x163D0) else 'write'
                self._context(address,1 if operation=='read' else 2,operation)
                if (pc==0x16344 and (self.phase!='queue' or self.tx_bytes)
                        or pc==0x1635E and (self.phase!='queue' or self.tx_bytes!=[0xE0] or cpu.reg(2)!=1)
                        or pc==0x16378 and (self.phase!='queue' or self.tx_bytes!=[0xE0,0])
                        or pc==0x163BE and (self.phase!='complete' or self.rx_bytes!=[None,o['reply']])
                        or pc==0x163D0 and (self.phase!='complete' or self.rx_bytes!=[o['reply']] or cpu.reg(5)!=1)):
                    raise ValueError('Unretired mutating task-query callback')
        # A retired cleanup receipt must not claim a later reused copied site.
        if r is None or self.machine.instruction_entries>r['instruction_entries']+1 or pc!=r['post']:return
        if (cpu.cpsr&0x3F!=0x33 or cpu.reg(13)!=r['sp'] or cpu.reg(10)!=STACK_BASE
                or cpu.reg(14)!=(0x163E7 if r['pc']==0x163EE else 0x16327)):
            raise ValueError('Invalid actual post-query-MMIO CPU boundary')
        if r['pc'] in (0x163BE,0x163D0) and cpu.reg(2)!=r['value']:
            raise ValueError('Original query LDRB result has not retired into R2')
        if r['pc']==0x163D0 and (self.owner is None or cpu.reg(5)!=1
                or cpu.reg(1)!=self.owner['source']+1
                or self.machine.u32(r['sp']+0x18)!=self.owner['source']+2):
            raise ValueError('Post-query LDRB native destination/count')
        if r['pc']==0x163EE and (self.phase!='idle' or cpu.reg(0)!=0x200 or cpu.reg(6)!=BASE):
            raise ValueError('Original query cleanup STRH has not retired')

    def validate_state(self):
        try:
            self._structure();self._lease();self._clock()
            if self.owner is not None:
                status,library=self._hardware()
                released=self.phase=='complete' and not self.rx_bytes and self.machine.u32(TABLE)==0
                self._frame_proof(self.owner['sp'],status,library,cleanup=released,captured=self.owner)
            if (self.owner is None and self.receipt is not None
                    and self.machine.instruction_entries<=self.receipt['instruction_entries']+1
                    and self.machine.cpu.reg(15)==0x163EE):raise ValueError('Unretired query cleanup STRH')
            self._archive_boundary()
        except Trap as error:raise ValueError(str(error)) from error

    def summary(self):
        status,_=self._configuration()
        return dict(policy=POLICY,enabled=status is not None,phase=self.phase,calls=self.calls,
                    last_ticks=self.last_ticks,last_epoch=self.last_epoch,queued=len(self.tx_bytes),
                    received=len(self.rx_bytes),pending=deepcopy(self.pending),history=list(self.history),
                    limitation='Two owned task1008 E0 queries; virtual status bits7/6 only; physical meaning and SIM presence unknown')
