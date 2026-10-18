"""Native resource TX and one bounded selector TXready.

The first supported request publishes the original 045D resource-pointer
packet. Native bank readback, software-ring stores, header and strobe execute.
Publication is evidence of TX only; DSP execution/completion remains unknown.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY='ot756-native-resource-and-selector-txready-mailbox-v2'
HEADER,WINDOW,CONTROL,MAX_WORDS=0x06003800,0x06003804,0x06004000,127
PACKET=(0x045D,4,0x03BE,0xB000)
SELECTOR_PACKET=(0x012B,0x027C,0xFF06)
RING,META,GATE,TRIGGER_PC=0x03166B30,0x03166E28,0x06004008,0x03B725F6
SELECTOR_SP,SELECTOR_STACK,SELECTOR_TCB=0x0314FDB8,0x0314FA78,0x1AFC
SELECTOR_TX_SP,SELECTOR_TX_LR=0x3C2A8,0x03B721ED
SOURCE,QUEUE,VM=0x03298292,0x0329B0AC,0x0329B7EC
MEC,COMMANDS,SEQUENCE=0x03166AEC,0x03167ACD,0x03167ACC
STACK,SIZE,ENTRY=0x0314C524,0x3E8,0x03B476DD
TX_PC,TX_SP,TX_LR=0x03B5D1FE,0x3C270,0x03CD22E5
READ_PC,READ_SP,READ_LR=0x03B5D20C,0x3C2B0,0x03B720BD
HEADER_PC,STROBE_PC=0x03B720D4,0x16DC2
BODY_SP,DISPATCH=0x3C2C8,0x3C2FC
TX_WORDS={0:QUEUE,4:0x1CA53,0xC:4,0x10:WINDOW,0x24:0x1C935,0x54:0x16D2D}
CODE_SPANS=((0x03B5D1F8,0x24),(0x03CD22D8,0x1C),
 (0x1C7F0,0x410),(0x125CC,0x20),(0x03CD22B8,0x20),(0x03B72700,0x40),
 (0x03CCEAAC,0x2C),(0x03CB1BA0,0x64),(0x03CB1C04,0x80),
 (0x03B4D026,4),(0x03B4D1C8,4),(0x03B72070,0xC4),(0x12000,0x10),(0x12040,0x20),
 (0x11C44,0x10),(0x03B6A9F8,0xC),(0x03B76B1C,0x38),
 (0x03C00960,0x10),(0x03C009F8,8))
CODE_SPANS += ((0x03B72134,0xF0),(0x12020,0x10),(0x03B7255C,0xC4),
 (0x03B4D218,0x88),(0x03B4D08A,0xB6),(0x03CB1BFC,8),
 (0x1C59E,0x20),(0x1C3BC,0x31C),(0x03CCC89C,0x20),(0x03CCAB4C,0x10),
 (0x03CC6E74,0x48),(0x03B849DC,0x10))
SELECTOR_TX_WORDS={4:META,8:RING+0x2C0,0xC:0,0x10:0x03166B22,0x14:0,0x18:0,0x1C:0x16D6B}
OWNER_KEYS={'generation','tcb','stack_base','interrupted_sp','frame_number','frame_count',
 'source','count','index','queue','destination','first_ticks','first_epoch','tx_frame','readback','kind'}
HISTORY_KEYS={'sequence','generation','tcb','frame_number','frame_count','packet','header','control',
 'first_ticks','first_epoch','published_ticks','published_epoch','kind'}
RECEIPT_KEYS={'pc','post','sp','lr','stack_base','address','value','register','index','instruction_entries','ticks','epoch'}
TRIGGER_KEYS={'generation','tcb','sp','lr','ticks','epoch','instruction_entries','arm_ticks','arm_epoch','sequence'}
READY_HISTORY_KEYS={'generation','trigger_ticks','trigger_epoch','retired_ticks','retired_epoch','publication_sequence'}


def integer(value,low=0,high=0xFFFFFFFF):return type(value) is int and low<=value<=high


class DspMailbox:
    def __init__(self,machine):
        self.machine=machine;self.phase='idle';self.owner=None
        self.staged={};self.read_cursor=0;self.header=self.control=None
        self.sequence=self.published=0;self.history=deque(maxlen=32);self.receipt=None
        self.ready_generation=self.ready_serviced=0
        self.ready_trigger=self.ready_event=None;self.ready_history=deque(maxlen=32)

    def _packet(self):
        kind=self.owner['kind'] if self.owner is not None else self.history[-1]['kind'] if self.history else 'deadline18'
        return SELECTOR_PACKET if kind=='mailbox-tx' else PACKET

    def _publication(self,kind,generation):
        return next((r for r in reversed(self.history) if r['kind']==kind and r['generation']==generation),None)

    def _ready_queue(self,*,first=False):
        # Original16D5A..5E consumes only flag bit4; unrelated bits survive.
        self._ram(META,0x12);self._ram(RING,6)
        if (tuple(self._word(META+o) for o in (0,4,8,12))!=(RING+6,RING,RING+6,META)
                or self.machine.read(META+16,2)!=b'\2\0'
                or self.machine.read(RING,6)!=b'\x2B\x01\x7C\x02\x06\xFF'
                or first and not self._byte(0x03166B22)&4):
            self._fail('one original012B/027C selector queue changed')

    def accept_ready_trigger(self):
        """Called only after the existing exact F6 native write proof."""
        from . import mailbox_selector_gate
        from .source0_timer import Source0TimerIRQ
        self._structure();self._configuration();m=self.machine;c=m.board.frame_clock;s=m.board.source0_timer
        mailbox_selector_gate._source(m,TRIGGER_PC,write=True)
        c._structure();c._clock();c._code();c._setup()
        if (self.phase!='published' or self.published!=1 or self.sequence!=1
                or self.ready_generation or self.ready_trigger is not None or self.ready_event is not None
                or type(s) is not Source0TimerIRQ or s.machine is not m or s.phase!='idle' or s.handler is not None
                or c.handler is not None or type(c.arm) is not dict):
            self._fail('selector trigger requires first retired resource TX and idle independent owners')
        self._ready_queue()
        trigger=dict(generation=1,tcb=self._word(0x2D30),sp=m.cpu.reg(13),lr=m.cpu.reg(14),
            ticks=c.last_ticks,epoch=c.last_epoch,instruction_entries=m.instruction_entries,
            arm_ticks=c.arm['ticks'],arm_epoch=c.arm['epoch'],sequence=1)
        self.ready_generation=1;self.ready_trigger=trigger

    def _trigger_retired(self):
        t=self.ready_trigger;c=self.machine.cpu;entries=self.machine.instruction_entries
        if entries<t['instruction_entries'] or c.reg(15)==TRIGGER_PC:
            self._fail('accepted host F6 callback has not retired')
        if entries<=t['instruction_entries']+1:
            if (c.reg(15),c.reg(13),c.reg(14),c.reg(10),c.reg(2))!=(TRIGGER_PC+2,t['sp'],t['lr'],SELECTOR_STACK,0) or c.cpsr&0x3F!=0x33:
                self._fail('original immediately-post-F6 CPU result changed')

    def observe_epoch(self):
        if self.ready_trigger is None or self.ready_event is not None:return
        self._attachment();self._structure();self._configuration();self._lease()
        c=self.machine.board.frame_clock;t=self.ready_trigger
        c._structure();c._clock();c._code();c._setup();self._trigger_retired()
        if c.last_ticks<=t['ticks'] or c.last_epoch<=t['epoch']:return
        self._ready_queue()
        due=t['ticks']+1
        self.ready_event=dict(generation=1,due_frame=(due-t['arm_ticks'])//1024,due_ticks=due,
                             observed_ticks=c.last_ticks,observed_epoch=c.last_epoch)
        self._trace('virtual_selector_txready_due',generation=1)

    def _ready_event_proof(self,event=None):
        self._attachment();self._structure();e=self.ready_event if event is None else event
        if self.ready_event is None or type(e) is not dict or e!=self.ready_event:
            self._fail('exact independent TXready event required')
        return True

    def _ready_first_proof(self):
        self._ready_event_proof();self._configuration();self._ready_queue(first=True)
        if self.phase!='published' or self.published!=1 or self.owner is not None:
            self._fail('first selector service precedes old TX retirement')
        return True

    def _ready_published_proof(self,generation):
        self._attachment();self._structure()
        r=self._publication('mailbox-tx',generation)
        if (type(generation) is not int or generation!=1 or self.phase!='published' or self.published!=2
                or r is None or (r['packet'],r['sequence'],r['header'],r['control'])!=(SELECTOR_PACKET,2,0x301,0x102)):
            self._fail('TXready ACK precedes original selector bank/header/strobe publication')
        return True

    def acknowledge_ready(self,generation):
        self._structure();self._ready_event_proof();self._ready_published_proof(generation)
        s=self.machine.board.source0_timer
        if s._ack_mailbox_proof(generation,self.ready_event) is not True:self._fail('unowned final TXready poll')
        t=self.ready_trigger;c=self.machine.board.frame_clock
        record=dict(generation=1,trigger_ticks=t['ticks'],trigger_epoch=t['epoch'],
            retired_ticks=c.last_ticks,retired_epoch=c.last_epoch,publication_sequence=2)
        self.ready_history.append(record);self.ready_serviced=1
        self.ready_trigger=self.ready_event=None

    @staticmethod
    def handles(address):
        return type(address) is int and (address in (HEADER,CONTROL) or
            WINDOW<=address<WINDOW+4*MAX_WORDS and (address-WINDOW)%4==0)

    def owns_site(self,address):
        return self.handles(address) and (address!=CONTROL or self.machine.context()['pc']==STROBE_PC)

    def _fail(self,reason):raise Trap(f'OT756 native DSP mailbox TX: {reason}; {self.machine.context()}')

    def _attachment(self):
        if (type(self) is not DspMailbox or getattr(self.machine.board,'dsp_mailbox',None) is not self
                or self.machine.board.machine is not self.machine):self._fail('typed Board/component owner')

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        self._attachment();m=self.machine;p=m.profile;library=m.rom_library
        if (type(p) is not OT756Profile or type(getattr(p,'virtual_dsp_mailbox',None)) is not bool
                or p.virtual_dsp_mailbox is not True):self._fail('virtual_dsp_mailbox must be explicitly enabled')
        if type(library) is not RomLibrary or library.machine is not m:self._fail('original-code proof owner')
        library._image()
        for address,size in CODE_SPANS:library._original(address,size)
        return library

    def _ram(self,address,size):
        from .machine import COPY_RANGES
        library=self.machine.rom_library;library._ram(address,size,'native mailbox owned RAM')
        if any(address<base+n and base<address+size for base,_,n in COPY_RANGES):
            self._fail('mailbox data cannot overlap copied code/data')
        if not any(r.base<=address<address+size<=r.base+r.size and 'r' in r.permissions and 'w' in r.permissions
                   for r in self.machine.memory.descriptors):self._fail('mailbox RAM requires ordinary readable/writable backing')

    def _word(self,address):
        self._ram(address,4);return self.machine.u32(address)

    def _byte(self,address):
        self._ram(address,1);return self.machine.read(address,1)[0]

    def _lease(self,address=None):
        m=self.machine;lease=m.device_transaction
        if lease is None:return
        if (address is not None and type(lease) is tuple and len(lease)==3 and lease[0] is m.board
                and type(lease[1]) is int and type(lease[2]) is int
                and (lease[1],lease[2])==(address,address+2)):return
        self._fail('foreign transaction or non-exact native Board STRH lease')

    def _source0(self,write_address=None):
        from .source0_timer import Source0TimerIRQ,SOURCE as LINE,OWNER as IRQ_OWNER
        from .frame_clock import Source1PeriodicClock
        from .deadline_timer import DeadlineTimerCounter18
        from .interrupts import InterruptController
        m=self.machine;b=m.board;s=b.source0_timer;c=b.frame_clock;d=b.deadline_timer;q=b.interrupts
        self._lease(write_address);self._configuration()
        if (type(s) is not Source0TimerIRQ or s.machine is not m or type(c) is not Source1PeriodicClock
                or c.machine is not m or type(d) is not DeadlineTimerCounter18 or d.machine is not m
                or type(q) is not InterruptController or type(q.owners) is not dict or q.owners.get(LINE)!=IRQ_OWNER
                or type(q.configuration) is not list or len(q.configuration)!=28
                or type(q.configuration[0]) is not int or q.configuration[0]!=0xB
                or type(q.initialization_control) is not int or q.initialization_control!=0
                or type(q.fiq_selection) is not int or q.fiq_selection!=0
                or type(q.depth) is not int or q.depth!=0
                or self._word(0x3C308)!=0x16BD5):self._fail('owned ordinary source0 callback/gate')
        # Pure proof boundary: full Source0.validate_state/_body would recurse
        # through this owner or reject its still-live native Board write lease.
        c._structure();c._clock();c._code();c._setup();d._structure()
        s._structure();s._code();s._event();s._handler(c)
        h=s.handler
        if (s.phase not in ('ack-pending','ack-ready') or h['stack_kind']!='task'
                or self._word(0x2D30)!=h['tcb'] or m.cpu.reg(10)!=h['stack_base']
                or m.cpu.reg(8)!=DISPATCH or m.cpu.cpsr&0x3F!=0x33
                or s.inputs['header']!=3 or s.inputs['last30'] or s.inputs['stamp'] is not None):
            self._fail('owned original source0 task/body scope')
        if s.kind=='deadline18':
            if (type(s.counter_program) is not dict or s.counter_program['index']!=8
                    or s.counter_program['kind']!=0 or s.counter_serviced!=0
                    or (h['stack_base'],h['stack_size'])!=(STACK,SIZE) or self._word(STACK)!=ENTRY):
                self._fail('first original deadline8 resource callback scope')
            generation=s.counter_generation
        elif s.kind=='mailbox-tx':
            self._ready_event_proof(s.event);generation=s.mailbox_generation
        else:self._fail('unowned mailbox service kind')
        if self.owner is not None and (self.owner['kind']!=s.kind
                or any(self.owner[k]!=h[k] for k in ('tcb','stack_base','interrupted_sp','frame_number','frame_count'))
                or self.owner['generation']!=generation):
            self._fail('mailbox/source0 service frame or generation changed')
        return s,c

    def _cpu(self,pc,sp,lr):
        cpu=self.machine.cpu
        if (cpu.reg(15),cpu.reg(13),cpu.reg(14))!=(pc,sp,lr):self._fail('exact original instruction/frame/return')

    def _tx_context(self,address,value):
        s,c=self._source0(address);m=self.machine;cpu=m.cpu;selector=s.kind=='mailbox-tx'
        packet=SELECTOR_PACKET if selector else PACKET;n=len(packet);index=(address-WINDOW)//4
        sp,lr=(SELECTOR_TX_SP,SELECTOR_TX_LR) if selector else (TX_SP,TX_LR)
        self._cpu(TX_PC,sp,lr)
        initial=self.phase=='published' and selector and self.published==1
        staged=0 if initial else len(self.staged)
        if (not (initial or self.phase in ('idle','staging')) or index!=staged or not 0<=index<n
                or value!=packet[index]):self._fail('ordered native TX bank word/value')
        if selector:
            if ((cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(3),cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7))!=
                    (address,RING+2*(index+1),n-1-index,value,n,WINDOW,0,RING+0x300)
                    or (self._byte(MEC),self._byte(COMMANDS))!=(0,2)
                    or tuple(self._word(META+o) for o in (0,4,8,12))!=(RING+6,RING,RING+6,META)
                    or self.machine.read(META+16,2)!=b'\0\0'):
                self._fail('original selector queue drain registers/cursors/counters')
            source,words=RING,SELECTOR_TX_WORDS
        else:
            if ((cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(3))!=(address,SOURCE+2*(index+1),n-1-index,value)
                    or (cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7))!=(VM,4,1,QUEUE)
                    or (self._byte(MEC),self._byte(COMMANDS))!=(4,1)
                    or self._word(QUEUE+4)!=SOURCE or self._byte(QUEUE+8)!=4):
                self._fail('original allocated resource packet/queue/registers')
            source,words=SOURCE,TX_WORDS
        self._ram(sp,max(words)+4);self._ram(source,2*n)
        frame={offset:self._word(sp+offset) for offset in words}
        if frame!=words or self.machine.read(source,2*n)!=b''.join(v.to_bytes(2,'little') for v in packet):
            self._fail('initialized native TX packet/sparse ancestry changed')
        if self.owner is not None and self.owner['tx_frame']!=frame:self._fail('active native TX frame changed')
        return s,c,frame,index

    def _ring(self,*,written=False,pending=False):
        m=self.machine;n=len(self._packet());start,end=self._word(0x03166E6C),self._word(0x03166E70)
        header,out=self._word(0x03166E7C),self._word(0x03166E78)
        if ((start,end)!=(0x03166E88,0x03167AC6) or header&1 or out!=header+14
                or not start<=header<out<out+2*n+14<end):self._fail('first native software-header/payload ring extent')
        self._ram(header,14+2*n)
        if pending and self.read_cursor==n and 0x03B720C8<=m.cpu.reg(15)<=HEADER_PC:
            self._cpu(m.cpu.reg(15),READ_SP,READ_LR)
            if (m.cpu.reg(5),m.cpu.reg(6))!=(n,2*n):self._fail('native final readback metadata registers')
            written=True  # Original C6 STRH already stored 0404; HEADER is still unexecuted.
        if (int.from_bytes(m.read(header+0xA,2),'little')!=(((n<<8)|n) if written else 0)
                or m.read(header+0xC,2)!=b'\0\0'):self._fail('native outgoing header count/quiet incoming field')
        return header,out

    def _readback_context(self,address):
        s,c=self._source0();self._cpu(READ_PC,READ_SP,READ_LR);m=self.machine;cpu=m.cpu;n=len(self._packet())
        if self.phase not in ('staged','readback') or len(self.staged)!=n or self.read_cursor>=n:
            self._fail('readback requires a fully native-written bank')
        index=self.read_cursor;header,out=self._ring()
        if (address!=WINDOW+4*index or (cpu.reg(0),cpu.reg(1),cpu.reg(2))!=(out+2*index,address,n-1-index)
                or (cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7))!=(out,n,2*n,0x03167AC8)
                or self._word(READ_SP+0x14)!=0x16DB7
                or (self._byte(MEC),self._byte(COMMANDS))!=(n,2 if s.kind=='mailbox-tx' else 1)):
            self._fail('original same-bank readback/native destination/count/return')
        proof=dict(header=header,output=out,return_lr=0x16DB7)
        if self.owner['readback'] is not None and self.owner['readback']!=proof:
            self._fail('native readback output/frame lifetime changed')
        return s,c,proof,index

    def _accepted(self,pc,address,value,register,index,clock):
        cpu=self.machine.cpu
        self.receipt=dict(pc=pc,post=pc+2,sp=cpu.reg(13),lr=cpu.reg(14),stack_base=cpu.reg(10),address=address,
            value=value,register=register,index=index,instruction_entries=self.machine.instruction_entries,
            ticks=clock.last_ticks,epoch=clock.last_epoch)

    def write(self,address,width,value):
        if not self.handles(address) or type(width) is not int or width!=2 or not integer(value,high=0xFFFF):
            self._fail('only exact aligned native halfword stores')
        self._structure();m=self.machine;cpu=m.cpu
        if WINDOW<=address<WINDOW+4*MAX_WORDS:
            s,c,frame,index=self._tx_context(address,value);selector=s.kind=='mailbox-tx'
            packet=SELECTOR_PACKET if selector else PACKET;n=len(packet)
            if self.owner is None:
                h=s.handler
                owner={k:h[k] for k in ('tcb','stack_base','interrupted_sp','frame_number','frame_count')}
                owner.update(kind=s.kind,generation=s.mailbox_generation if selector else s.counter_generation,
                    source=RING if selector else SOURCE,count=n,index=0 if selector else 1,
                    queue=META if selector else QUEUE,destination=WINDOW,
                    first_ticks=c.last_ticks,first_epoch=c.last_epoch,tx_frame=frame,readback=None)
                self.owner=owner;self.staged={};self.read_cursor=0;self.header=self.control=None
            self.staged[index]=value;self.phase='staging' if index<n-1 else 'staged'
            if index==n-1:self.owner['tx_frame']=None
            self._accepted(TX_PC,address,value,3,index,c);self._trace('native_tx_word',index=index,value=value)
            return
        s,c=self._source0(address);packet=self._packet();n=len(packet)
        if address==HEADER:
            self._cpu(HEADER_PC,READ_SP,READ_LR)
            if self.phase!='readback' or self.read_cursor!=n or self.owner['readback'] is None:
                self._fail('header requires all actual native readback loads/stores')
            header,out=self._ring(written=True)
            if (self.owner['readback']!=dict(header=header,output=out,return_lr=0x16DB7)
                    or self._word(READ_SP+0x14)!=0x16DB7 or value!=(n<<8)|self.sequence
                    or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(3),cpu.reg(4),cpu.reg(5),cpu.reg(6))!=
                       (out+2*n,self.sequence,value,SEQUENCE,HEADER,n,2*n)
                    or self._byte(SEQUENCE)!=self.sequence
                    or m.read(out,2*n)!=b''.join(self.staged[i].to_bytes(2,'little') for i in range(n))):
                self._fail('native output copy/count/sequence/header computation')
            self.header=value;self.phase='header';self.owner['readback']=None
            self._accepted(HEADER_PC,address,value,2,0,c);self._trace('native_header_stored',value=value)
            return
        self._cpu(STROBE_PC,BODY_SP,READ_LR);commands=2 if s.kind=='mailbox-tx' else 1
        expected_sequence=1 if s.kind=='mailbox-tx' else 0
        if (self.phase!='header' or value!=(0x100|commands) or self.header!=((n<<8)|expected_sequence)
                or self.sequence!=expected_sequence or self.published!=expected_sequence
                or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(6))!=(value,0x100,CONTROL,1)
                or (self._byte(MEC),self._byte(COMMANDS),self._byte(SEQUENCE))!=(n,commands,expected_sequence+1)):
            self._fail('original publish strobe/count/header/sequence')
        record={k:self.owner[k] for k in ('kind','generation','tcb','frame_number','frame_count','first_ticks','first_epoch')}
        record.update(sequence=expected_sequence+1,packet=packet,header=self.header,control=value,
                      published_ticks=c.last_ticks,published_epoch=c.last_epoch)
        self.control=value;self.sequence=expected_sequence+1;self.published=self.sequence;self.history.append(record)
        self.owner=None;self.phase='published'
        self._accepted(STROBE_PC,address,value,0,0,c);self._trace('native_oneway_request_published',packet=list(packet))

    def read(self,address,width):
        if (type(width) is not int or width!=2 or not self.handles(address)
                or not WINDOW<=address<WINDOW+4*MAX_WORDS):self._fail('no initial register or incoming DSP reply read')
        self._structure();s,c,proof,index=self._readback_context(address)
        value=self.staged[index];self.owner['readback']=proof;self.phase='readback';self.read_cursor+=1
        self._accepted(READ_PC,address,value,3,index,c)
        return value

    def owns_source0_tail_receipt(self,receipt,service):
        """Scalar-only join; neither retired IRQ nor TX frames remain leased."""
        try:
            self._attachment();self._structure()
            if (self.phase!='published' or type(receipt) is not dict or type(service) is not dict
                    or any(type(receipt.get(k)) is not int for k in ('generation','pc','sp','lr','register','value','ticks','epoch'))
                    or receipt.get('kind') not in ('deadline18','mailbox-tx') or receipt.get('lr')!=0x03B76B43
                    or receipt.get('pc') not in (0x16DE2,0x16BEE)):return False
            p=self._publication(receipt['kind'],receipt['generation'])
            if (p is None or service.get('kind',receipt['kind'])!=receipt['kind']
                    or any(type(service.get(k)) is not int or service[k]!=p[k]
                           for k in ('generation','tcb','frame_count','frame_number'))
                    or receipt.get('generation')!=p['generation']
                    or type(receipt.get('ticks')) is not int or receipt['ticks']<p['published_ticks']
                    or type(receipt.get('epoch')) is not int or receipt['epoch']<p['published_epoch']):return False
            if receipt['pc']==0x16DE2:
                return (receipt.get('sp'),receipt.get('register'),receipt.get('value'))==(BODY_SP,0,p['frame_number']//1326)
            status=1 if receipt['kind']=='mailbox-tx' else 4
            return receipt.get('sp')==0x3C2E8 and receipt.get('register')==0 and receipt.get('value') in (status,0x8000)
        except (Trap,ValueError,KeyError,TypeError,AttributeError,IndexError):return False

    def owns_source0_tail(self,pc,sp):
        """Original deferred1576C request changed LR; no callback is replaced."""
        try:
            from .source0_timer import Source0TimerIRQ
            self._structure();self._configuration();s=self.machine.board.source0_timer;c=self.machine.board.frame_clock
            if type(s) is not Source0TimerIRQ or s.machine is not self.machine or s.kind not in ('deadline18','mailbox-tx'):return False
            s._code();s._event();s._handler(c);h=s.handler
            generation=s.mailbox_generation if s.kind=='mailbox-tx' else s.counter_generation
            service=dict(kind=s.kind,generation=generation,**{k:h[k] for k in ('tcb','frame_count','frame_number')})
            p=self._publication(s.kind,generation)
            if p is None or any(service[k]!=p[k] for k in service):return False
            s._context(pc,sp,0x03B76B43)
            if pc==0x16BEE:
                return sp==0x3C2E8 and s.inputs['last30'] and self.owns_source0_tail_receipt(s.receipt,service)
            cpu=self.machine.cpu;irq=self.machine.board.interrupts
            if (pc!=0x16DE2 or sp!=BODY_SP or s.inputs['header']!=3 or s.inputs['last30']
                    or (cpu.reg(4),cpu.reg(6))!=((0,1) if s.kind=='mailbox-tx' else (1,1))
                    or not irq.causes&(1<<19) or not irq.mask&(1<<19)):return False
            buffer=self._word(0x03166AD0)
            if buffer not in (0x031667C8,0x0316694C):return False
            count=self._byte(buffer)
            if not 1<=count<=32:return False
            record=buffer+4+12*(count-1)
            # Diagnostic pre-instruction stops may repeat after restoration.
            # Ownership comes from the original code/context and this native
            # publication, rather than a transient instruction-history suffix.
            return (self._byte(record),self._word(record+4),self._word(record+8))==(0,0x1576D,0)
        except (Trap,ValueError,KeyError,TypeError,AttributeError,IndexError):return False

    def owns_source0_body(self,mec,packet_count):
        """Pure typed exception for native TX counters; never call Source0._body."""
        try:
            self._structure()
            if (type(mec) is not int or type(packet_count) is not int or self.phase=='idle'):return False
            kind=self.owner['kind'] if self.owner is not None else self.history[-1]['kind']
            expected=(3,2) if kind=='mailbox-tx' else (4,1)
            if (mec,packet_count)!=expected:return False
            if self.phase!='published':
                self._source0();return self.owner is not None
            # A following native source0 body samples the previous TX counters
            # before its original C9A/CA0 stores clear them. Old stack/metadata
            # are expired: only retained TX scalars and the still-owned bank join.
            from .source0_timer import Source0TimerIRQ
            from .frame_clock import Source1PeriodicClock
            self._lease();self._configuration();s=self.machine.board.source0_timer;c=self.machine.board.frame_clock
            if (type(s) is not Source0TimerIRQ or s.machine is not self.machine
                    or type(c) is not Source1PeriodicClock or c.machine is not self.machine):return False
            c._structure();c._clock();c._code();c._setup();s._structure();s._code();s._event();s._handler(c)
            h=s.handler;r=self.history[-1];cpu=self.machine.cpu;pc=cpu.reg(15)
            generation=s.mailbox_generation if s.kind=='mailbox-tx' else s.counter_generation
            same=(s.kind==r['kind'] and generation==r['generation']
                  and h['tcb']==r['tcb'] and h['frame_count']==r['frame_count'])
            if same:
                if pc!=0x16DE2 or s.inputs['header']!=3 or s.inputs['last30']:return False
                return self.owns_source0_tail(pc,BODY_SP)
            if not r['published_ticks']<=h['first_ticks'] or h['frame_count']<r['frame_count']:return False
            # Only the next body's input prefix precedes its original reset.
            # No later collector/nonquiet callback inherits the previous bank.
            if pc==0x16C48:
                if s.inputs['first30'] or s.inputs['header'] or s.inputs['stamp'] is not None:return False
                s._context(pc,BODY_SP,0x16BEF)
            elif pc in (0x03B72062,0x03B72064):
                if not s.inputs['first30'] or s.inputs['body_done'] or s.inputs['header']:return False
                s._context(pc,0x3C2C0,0x03B7885F)
            elif pc in (0x03B7248C,0x03B7248E,0x03B72490,0x03B72492,0x03B72494):
                expected=0 if pc==0x03B7248C else 1 if pc==0x03B7248E else 2
                if not s.inputs['first30'] or s.inputs['header']!=expected or s.inputs['stamp'] is not None:return False
                s._context(pc,0x3C2A0,0x155D1)
                if cpu.reg(0)!=0x3C2A8:return False
            else:return False
            return True
        except (Trap,ValueError,KeyError,TypeError,AttributeError):return False

    def _ready_structure(self):
        c=self.machine.board.frame_clock
        if (not integer(self.ready_generation,high=1) or not integer(self.ready_serviced,high=self.ready_generation)
                or type(self.ready_history) is not deque or self.ready_history.maxlen!=32
                or len(self.ready_history)!=self.ready_serviced
                or (self.ready_trigger is not None)!=(self.ready_generation>self.ready_serviced)
                or self.ready_event is not None and self.ready_trigger is None):
            raise ValueError('Invalid independent TXready phase/counters')
        if self.ready_trigger is not None:
            t=self.ready_trigger
            if (type(t) is not dict or set(t)!=TRIGGER_KEYS or any(not integer(v) for v in t.values())
                    or (t['generation'],t['sp'],t['lr'],t['sequence'])!=(1,SELECTOR_SP,0x03B725E1,1)
                    or not 0x1A3C<=t['tcb']<0x26BC or (t['tcb']-0x1A3C)%0x40
                    or type(c.arm) is not dict or (t['arm_ticks'],t['arm_epoch'])!=(c.arm['ticks'],c.arm['epoch'])
                    or not 0<t['epoch']<=t['ticks']<=c.last_ticks or t['epoch']>c.last_epoch
                    or t['ticks']<t['arm_ticks'] or t['epoch']<t['arm_epoch']
                    or t['instruction_entries']>self.machine.instruction_entries or self.published<1
                    or t['ticks']<self.history[0]['published_ticks']
                    or t['epoch']<self.history[0]['published_epoch']):
                raise ValueError('Invalid scalar native F6 trigger')
            if self.ready_event is not None:
                e=self.ready_event;keys={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
                if (type(e) is not dict or set(e)!=keys or any(not integer(v) for v in e.values())
                        or e['generation']!=1 or e['due_ticks']!=t['ticks']+1
                        or e['due_frame']!=(e['due_ticks']-t['arm_ticks'])//1024
                        or not e['due_ticks']<=e['observed_ticks']<=c.last_ticks
                        or not t['epoch']<e['observed_epoch']<=c.last_epoch):
                    raise ValueError('Invalid independent positive-epoch TXready event')
            if (self.owner is not None and self.owner['kind']=='mailbox-tx' or self.published==2):
                if self.ready_event is None:raise ValueError('Selector TX lacks its live independent ready event')
                first=self.owner if self.owner is not None else self.history[1]
                if first['first_ticks']<=t['ticks'] or first['first_epoch']<=t['epoch']:
                    raise ValueError('Selector service precedes its positive-epoch trigger')
        for r in self.ready_history:
            if (type(r) is not dict or set(r)!=READY_HISTORY_KEYS or any(not integer(v) for v in r.values())
                    or (r['generation'],r['publication_sequence'])!=(1,2)
                    or not 0<r['trigger_ticks']<r['retired_ticks']<=c.last_ticks
                    or not 0<r['trigger_epoch']<r['retired_epoch']<=c.last_epoch
                    or self.published!=2 or r['retired_ticks']<self.history[1]['published_ticks']
                    or r['retired_epoch']<self.history[1]['published_epoch']
                    or self.history[1]['first_ticks']<=r['trigger_ticks']
                    or self.history[1]['first_epoch']<=r['trigger_epoch']
                    or r['trigger_ticks']<self.history[0]['published_ticks']
                    or r['trigger_epoch']<self.history[0]['published_epoch']):
                raise ValueError('Invalid retired scalar TXready acknowledgement')
        if self.ready_serviced:
            peer=self.machine.board.source0_timer
            if (type(getattr(peer,'mailbox_acknowledged_generation',None)) is not int
                    or peer.mailbox_acknowledged_generation!=1):
                raise ValueError('Retired TXready ACK lacks independent source0 scalar')

    def _structure(self):
        fields={'machine','phase','owner','staged','read_cursor','header','control','sequence','published','history','receipt',
                'ready_generation','ready_serviced','ready_trigger','ready_event','ready_history'}
        if (set(vars(self))!=fields or type(self.phase) is not str
                or self.phase not in ('idle','staging','staged','readback','header','published')
                or type(self.staged) is not dict or not integer(self.published,high=2)
                or not integer(self.sequence,high=2) or self.sequence!=self.published
                or type(self.history) is not deque or self.history.maxlen!=32 or len(self.history)!=self.published
                or (self.owner is not None)!=(self.phase not in ('idle','published'))):
            raise ValueError('Invalid OT756 DSP mailbox phase/counters')
        if self.owner is not None and (type(self.owner) is not dict or set(self.owner)!=OWNER_KEYS
                or self.owner.get('kind') not in ('deadline18','mailbox-tx')):
            raise ValueError('Invalid mailbox owner type/kind')
        if any(type(r) is not dict or set(r)!=HISTORY_KEYS or r.get('kind') not in ('deadline18','mailbox-tx') for r in self.history):
            raise ValueError('Invalid mailbox publication type/kind')
        packet=self._packet();n=len(packet);selector=packet==SELECTOR_PACKET
        if (any(type(k) is not int or not 0<=k<n or not integer(v,high=0xFFFF) or v!=packet[k] for k,v in self.staged.items())
                or set(self.staged)!=set(range(len(self.staged))) or not integer(self.read_cursor,high=n)
                or self.phase=='idle' and (self.published or self.staged or self.read_cursor or self.header is not None or self.control is not None or self.receipt is not None)
                or self.phase=='published' and self.published not in (1,2)
                or self.phase=='staging' and not 1<=len(self.staged)<n
                or self.phase in ('staged','readback','header','published') and len(self.staged)!=n
                or self.phase in ('idle','staging','staged') and self.read_cursor
                or self.phase=='readback' and not 1<=self.read_cursor<=n
                or self.phase in ('header','published') and self.read_cursor!=n
                or (self.header is not None)!=(self.phase in ('header','published'))
                or self.header is not None and (type(self.header) is not int or self.header!=((n<<8)|(self.sequence-(self.phase=='published'))))
                or (self.control is not None)!=(self.phase=='published')
                or self.control is not None and (type(self.control) is not int or self.control!=(0x102 if selector else 0x101))):
            raise ValueError('Invalid OT756 DSP mailbox phase/bank structure')
        clock=self.machine.board.frame_clock
        if self.phase!='idle' and (type(clock.arm) is not dict or not integer(clock.arm.get('ticks'),high=(1<<63)-1)
                or not integer(clock.arm.get('epoch'),high=(1<<63)-1)
                or any(not integer(getattr(clock,k,None),high=(1<<63)-1) for k in ('last_ticks','last_epoch','frames'))):
            raise ValueError('Invalid mailbox frame-grid chronology')
        if self.owner is not None:
            o=self.owner;words=SELECTOR_TX_WORDS if selector else TX_WORDS
            maximum=self.ready_generation if selector else self.machine.board.deadline_timer.writes
            if (any(not integer(o[k]) for k in OWNER_KEYS-{'kind','tx_frame','readback'})
                    or (o['source'],o['count'],o['index'],o['queue'],o['destination'])!=
                       ((RING,3,0,META,WINDOW) if selector else (SOURCE,4,1,QUEUE,WINDOW))
                    or (not selector and o['stack_base']!=STACK) or selector and self.published!=1
                    or not selector and self.published!=0
                    or not 0x1A3C<=o['tcb']<0x26BC or (o['tcb']-0x1A3C)%0x40
                    or not 0<o['generation']<=maximum or o['frame_number']!=o['frame_count']%0x297000
                    or o['frame_count']>(o['first_ticks']-clock.arm['ticks'])//1024
                    or not 0<o['first_epoch']<=o['first_ticks']<=clock.last_ticks or o['first_epoch']>clock.last_epoch
                    or (o['tx_frame'] is not None)!=(self.phase=='staging')
                    or o['tx_frame'] is not None and (type(o['tx_frame']) is not dict or o['tx_frame']!=words
                        or any(type(k) is not int or type(v) is not int for k,v in o['tx_frame'].items()))
                    or (o['readback'] is not None)!=(self.phase=='readback')):
                raise ValueError('Invalid live mailbox scalar/frame owner')
            if o['readback'] is not None:
                r=o['readback']
                if (type(r) is not dict or set(r)!={'header','output','return_lr'} or any(not integer(v) for v in r.values())
                        or r['return_lr']!=0x16DB7 or r['output']!=r['header']+14):raise ValueError('Invalid mailbox readback owner')
        previous=None
        for index,r in enumerate(self.history):
            sel=index==1;expected=SELECTOR_PACKET if sel else PACKET
            maximum=self.ready_generation if sel else self.machine.board.deadline_timer.writes
            if (any(not integer(r[k]) for k in HISTORY_KEYS-{'kind','packet'})
                    or (r['kind'],r['packet'],r['sequence'],r['header'],r['control'])!=
                       (('mailbox-tx',expected,2,0x301,0x102) if sel else ('deadline18',expected,1,0x400,0x101))
                    or type(r['packet']) is not tuple or any(type(v) is not int for v in r['packet'])
                    or not 0<r['generation']<=maximum or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or r['frame_number']!=r['frame_count']%0x297000
                    or r['frame_count']>(r['first_ticks']-clock.arm['ticks'])//1024 or r['frame_count']>clock.frames
                    or not 0<r['first_ticks']<=r['published_ticks']<=clock.last_ticks
                    or not 0<r['first_epoch']<=r['first_ticks'] or not r['first_epoch']<=r['published_epoch']<=clock.last_epoch
                    or r['published_epoch']>r['published_ticks']
                    or previous is not None and (r['first_ticks']<previous['published_ticks'] or r['first_epoch']<previous['published_epoch'])):
                raise ValueError('Invalid retired mailbox scalar publication')
            previous=r
        if self.receipt is not None:
            r=self.receipt
            if (type(r) is not dict or set(r)!=RECEIPT_KEYS or any(not integer(v) for v in r.values())
                    or r['pc'] not in (TX_PC,READ_PC,HEADER_PC,STROBE_PC) or r['post']!=r['pc']+2
                    or r['value']>0xFFFF or r['ticks']>clock.last_ticks or r['epoch']>clock.last_epoch
                    or r['epoch']>r['ticks'] or r['instruction_entries']>self.machine.instruction_entries
                    or r['index']>=n or r['register']!={TX_PC:3,READ_PC:3,HEADER_PC:2,STROBE_PC:0}[r['pc']]):
                raise ValueError('Invalid mailbox instruction receipt')
            txsp,txlr=(SELECTOR_TX_SP,SELECTOR_TX_LR) if selector else (TX_SP,TX_LR)
            expected=(txsp,txlr) if r['pc']==TX_PC else (BODY_SP,READ_LR) if r['pc']==STROBE_PC else (READ_SP,READ_LR)
            if (r['sp'],r['lr'])!=expected:raise ValueError('Mailbox receipt has foreign native frame')
            if ((not selector and r['stack_base']!=STACK)
                    or self.owner is not None and r['stack_base']!=self.owner['stack_base']):
                raise ValueError('Mailbox receipt has foreign interrupted stack base')
            if r['pc'] in (TX_PC,READ_PC):
                if (r['address']!=WINDOW+4*r['index'] or r['value']!=packet[r['index']]
                        or r['pc']==TX_PC and (self.phase not in ('staging','staged') or r['index']!=len(self.staged)-1)
                        or r['pc']==READ_PC and (self.phase!='readback' or r['index']!=self.read_cursor-1)):
                    raise ValueError('Mailbox word receipt differs from actual bank/cursor')
            elif r['pc']==HEADER_PC:
                if (r['address'],r['value'],r['index'],self.phase)!=(HEADER,self.header,0,'header'):
                    raise ValueError('Mailbox header receipt differs from staged header')
            elif (r['address'],r['value'],r['index'],self.phase)!=(CONTROL,self.control,0,'published'):
                raise ValueError('Mailbox strobe receipt differs from publication')
        elif self.phase!='idle':raise ValueError('Mailbox work lacks native instruction receipt')
        self._ready_structure()

    def validate_state(self):
        try:
            self._attachment();self._lease();self._structure()
            if self.phase=='idle':return
            self._configuration()
            if self.ready_trigger is not None:self._trigger_retired()
            if self.owner is not None:
                self._source0()
                if self.phase=='staging':
                    selector=self.owner['kind']=='mailbox-tx'
                    sp,words=(SELECTOR_TX_SP,SELECTOR_TX_WORDS) if selector else (TX_SP,TX_WORDS)
                    if {o:self._word(sp+o) for o in words}!=self.owner['tx_frame']:
                        self._fail('pending mailbox TX frame changed')
                    source,packet=(RING,SELECTOR_PACKET) if selector else (SOURCE,PACKET)
                    if self.machine.read(source,2*len(packet))!=b''.join(v.to_bytes(2,'little') for v in packet):
                        self._fail('pending mailbox source/metadata changed')
                    if selector:
                        if (tuple(self._word(META+o) for o in (0,4,8,12))!=(RING+6,RING,RING+6,META)
                                or self.machine.read(META+16,2)!=b'\0\0'):
                            self._fail('pending selector drain metadata changed')
                    elif self._word(QUEUE+4)!=SOURCE or self._byte(QUEUE+8)!=4:
                        self._fail('pending resource metadata changed')
                if self.phase=='readback' and self.owner['readback'] is not None:
                    header,out=self._ring(pending=True);r=self.owner['readback']
                    if r!=dict(header=header,output=out,return_lr=0x16DB7) or self._word(READ_SP+0x14)!=0x16DB7:
                        self._fail('pending mailbox readback frame changed')
            cpu=self.machine.cpu;r=self.receipt;pc=cpu.reg(15)
            if self.owner is not None and pc in (TX_PC,READ_PC,HEADER_PC,STROBE_PC):
                if pc==TX_PC:
                    if self.phase!='staging':self._fail('unretired accepted TX callback')
                    self._tx_context(cpu.reg(0),self._packet()[len(self.staged)])
                elif pc==READ_PC:self._readback_context(cpu.reg(1))
                elif pc==HEADER_PC and self.phase!='readback':self._fail('unretired accepted header callback')
                elif pc==STROBE_PC and self.phase!='header':self._fail('unretired accepted strobe callback')
            recent=r is not None and self.machine.instruction_entries<=r['instruction_entries']+1
            if recent and pc==r['pc']:self._fail('unretired accepted host mailbox callback')
            if recent and pc==r['post']:
                if (cpu.cpsr&0x3F!=0x33 or (cpu.reg(13),cpu.reg(14))!=(r['sp'],r['lr'])
                        or cpu.reg(10)!=r['stack_base'] or cpu.reg(r['register'])!=r['value']):
                    self._fail('native mailbox access result/store has not retired')
        except Trap as error:raise ValueError('Invalid OT756 native mailbox state') from error

    def summary(self):
        return dict(policy=POLICY,enabled=getattr(self.machine.profile,'virtual_dsp_mailbox',False),
            phase=self.phase,staged=dict(self.staged),read_cursor=self.read_cursor,header=self.header,
            control=self.control,sequence=self.sequence,published=self.published,completed=0,replies=0,
            history=deepcopy(list(self.history)),resource_request=None if not self.published else PACKET[1:],
            ready_generation=self.ready_generation,ready_serviced=self.ready_serviced,
            ready_trigger=deepcopy(self.ready_trigger),ready_event=deepcopy(self.ready_event),
            ready_history=deepcopy(list(self.ready_history)),
            scope='original045D TX then one positive-epoch selector TXready; native012B/027C drain/readback/header/strobe; no DSP execution/completion/RX')

    def _trace(self,event,**fields):
        c=self.machine.board.frame_clock
        self.machine.trace('dsp_mailbox',event,phase=self.phase,ticks=c.last_ticks,epoch=c.last_epoch,**fields)
