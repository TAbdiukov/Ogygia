"""Owned OT756 native mailbox TX, with no invented DSP reply.

The first supported request publishes the original 045D resource-pointer
packet. Native bank readback, software-ring stores, header and strobe execute.
Publication is evidence of TX only; DSP execution/completion remains unknown.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap

POLICY='ot756-source0-native-resource-mailbox-tx-v1'
HEADER,WINDOW,CONTROL,MAX_WORDS=0x06003800,0x06003804,0x06004000,127
PACKET=(0x045D,4,0x03BE,0xB000)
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
OWNER_KEYS={'generation','tcb','stack_base','interrupted_sp','frame_number','frame_count',
 'source','count','index','queue','destination','first_ticks','first_epoch','tx_frame','readback'}
HISTORY_KEYS={'sequence','generation','tcb','frame_number','frame_count','packet','header','control',
 'first_ticks','first_epoch','published_ticks','published_epoch'}
RECEIPT_KEYS={'pc','post','sp','lr','address','value','register','index','instruction_entries','ticks','epoch'}


def integer(value,low=0,high=0xFFFFFFFF):return type(value) is int and low<=value<=high


class DspMailbox:
    def __init__(self,machine):
        self.machine=machine;self.phase='idle';self.owner=None
        self.staged={};self.read_cursor=0;self.header=self.control=None
        self.sequence=self.published=0;self.history=deque(maxlen=32);self.receipt=None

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
        if (s.kind!='deadline18' or s.phase not in ('ack-pending','ack-ready')
                or type(s.counter_program) is not dict or s.counter_program['index']!=8
                or s.counter_program['kind']!=0 or s.counter_serviced!=0
                or h['stack_kind']!='task' or (h['stack_base'],h['stack_size'])!=(STACK,SIZE)
                or self._word(STACK)!=ENTRY or self._word(0x2D30)!=h['tcb']
                or m.cpu.reg(10)!=STACK or m.cpu.reg(8)!=DISPATCH
                or m.cpu.cpsr&0x3F!=0x33 or s.inputs['header']!=3 or s.inputs['last30']
                or s.inputs['stamp'] is not None):self._fail('first original deadline8 callback/task1008 scope')
        if self.owner is not None and any(self.owner[k]!=h[k] for k in
                ('tcb','stack_base','interrupted_sp','frame_number','frame_count')):
            self._fail('mailbox owner changed during its source0 service')
        if self.owner is not None and self.owner['generation']!=s.counter_generation:
            self._fail('mailbox/source0 event generation changed')
        return s,c

    def _cpu(self,pc,sp,lr):
        cpu=self.machine.cpu
        if (cpu.reg(15),cpu.reg(13),cpu.reg(14))!=(pc,sp,lr):self._fail('exact original instruction/frame/return')

    def _tx_context(self,address,value):
        s,c=self._source0(address);self._cpu(TX_PC,TX_SP,TX_LR);m=self.machine;cpu=m.cpu
        index=(address-WINDOW)//4
        if (self.phase not in ('idle','staging') or index!=len(self.staged) or not 0<=index<len(PACKET)
                or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(3))!=(address,SOURCE+2*(index+1),3-index,value)
                or (cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7))!=(VM,4,1,QUEUE)
                or value!=PACKET[index] or (self._byte(MEC),self._byte(COMMANDS))!=(4,1)
                or self._word(QUEUE+4)!=SOURCE or self._byte(QUEUE+8)!=4):
            self._fail('native allocated four-word resource packet/queue/registers')
        self._ram(TX_SP,0x58);self._ram(SOURCE,8)
        frame={offset:self._word(TX_SP+offset) for offset in TX_WORDS}
        if frame!=TX_WORDS or self.machine.read(SOURCE,8)!=b''.join(v.to_bytes(2,'little') for v in PACKET):
            self._fail('initialized packet/VM sparse ancestry changed')
        if self.owner is not None and self.owner['tx_frame']!=frame:self._fail('active native TX frame changed')
        return s,c,frame,index

    def _ring(self,*,written=False,pending=False):
        m=self.machine;start,end=self._word(0x03166E6C),self._word(0x03166E70)
        header,out=self._word(0x03166E7C),self._word(0x03166E78)
        if ((start,end)!=(0x03166E88,0x03167AC6) or header&1 or out!=header+14
                or not start<=header<out<out+8+14<end):self._fail('first native software-header/payload ring extent')
        self._ram(header,22)
        if pending and self.read_cursor==4 and 0x03B720C8<=m.cpu.reg(15)<=HEADER_PC:
            self._cpu(m.cpu.reg(15),READ_SP,READ_LR)
            if (m.cpu.reg(5),m.cpu.reg(6))!=(4,8):self._fail('native final readback metadata registers')
            written=True  # Original C6 STRH already stored 0404; HEADER is still unexecuted.
        if (int.from_bytes(m.read(header+0xA,2),'little')!=(0x0404 if written else 0)
                or m.read(header+0xC,2)!=b'\0\0'):self._fail('native outgoing header count/quiet incoming field')
        return header,out

    def _readback_context(self,address):
        s,c=self._source0();self._cpu(READ_PC,READ_SP,READ_LR);m=self.machine;cpu=m.cpu
        if self.phase not in ('staged','readback') or len(self.staged)!=4 or self.read_cursor>=4:
            self._fail('readback requires a fully native-written bank')
        index=self.read_cursor;header,out=self._ring()
        if (address!=WINDOW+4*index or (cpu.reg(0),cpu.reg(1),cpu.reg(2))!=(out+2*index,address,3-index)
                or (cpu.reg(4),cpu.reg(5),cpu.reg(6),cpu.reg(7))!=(out,4,8,0x03167AC8)
                or self._word(READ_SP+0x14)!=0x16DB7
                or (self._byte(MEC),self._byte(COMMANDS))!=(4,1)):
            self._fail('original same-bank readback/native destination/count/return')
        proof=dict(header=header,output=out,return_lr=0x16DB7)
        if self.owner['readback'] is not None and self.owner['readback']!=proof:
            self._fail('native readback output/frame lifetime changed')
        return s,c,proof,index

    def _accepted(self,pc,address,value,register,index,clock):
        cpu=self.machine.cpu
        self.receipt=dict(pc=pc,post=pc+2,sp=cpu.reg(13),lr=cpu.reg(14),address=address,
            value=value,register=register,index=index,instruction_entries=self.machine.instruction_entries,
            ticks=clock.last_ticks,epoch=clock.last_epoch)

    def write(self,address,width,value):
        if not self.handles(address) or type(width) is not int or width!=2 or not integer(value,high=0xFFFF):
            self._fail('only exact aligned native halfword stores')
        self._structure();m=self.machine;cpu=m.cpu
        if WINDOW<=address<WINDOW+4*MAX_WORDS:
            s,c,frame,index=self._tx_context(address,value)
            if self.owner is None:
                h=s.handler
                self.owner={k:h[k] for k in ('tcb','stack_base','interrupted_sp','frame_number','frame_count')}
                self.owner.update(generation=s.counter_generation,source=SOURCE,count=4,index=1,queue=QUEUE,
                    destination=WINDOW,first_ticks=c.last_ticks,first_epoch=c.last_epoch,tx_frame=frame,readback=None)
            self.staged[index]=value;self.phase='staging' if index<3 else 'staged'
            if index==3:self.owner['tx_frame']=None  # Native dispatcher immediately reuses these words.
            self._accepted(TX_PC,address,value,3,index,c);self._trace('native_tx_word',index=index,value=value)
            return
        s,c=self._source0(address)
        if address==HEADER:
            self._cpu(HEADER_PC,READ_SP,READ_LR)
            if self.phase!='readback' or self.read_cursor!=4 or self.owner['readback'] is None:
                self._fail('header requires all actual native readback loads/stores')
            header,out=self._ring(written=True)
            if (self.owner['readback']!=dict(header=header,output=out,return_lr=0x16DB7)
                    or self._word(READ_SP+0x14)!=0x16DB7 or value!=(4<<8)|self.sequence
                    or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(3),cpu.reg(4),cpu.reg(5),cpu.reg(6))!=
                       (out+8,self.sequence,value,SEQUENCE,HEADER,4,8)
                    or self._byte(SEQUENCE)!=self.sequence
                    or m.read(out,8)!=b''.join(self.staged[i].to_bytes(2,'little') for i in range(4))):
                self._fail('native output copy/count/sequence/header computation')
            self.header=value;self.phase='header';self.owner['readback']=None
            self._accepted(HEADER_PC,address,value,2,0,c);self._trace('native_header_stored',value=value)
            return
        self._cpu(STROBE_PC,BODY_SP,READ_LR)
        if (self.phase!='header' or value!=0x101 or self.header!=0x400 or self.sequence!=0
                or (cpu.reg(0),cpu.reg(1),cpu.reg(2),cpu.reg(6))!=(value,0x100,CONTROL,1)
                or (self._byte(MEC),self._byte(COMMANDS),self._byte(SEQUENCE))!=(4,1,1)):
            self._fail('original one-packet publish strobe/count/header')
        record={k:self.owner[k] for k in ('generation','tcb','frame_number','frame_count','first_ticks','first_epoch')}
        record.update(sequence=1,packet=PACKET,header=self.header,control=value,
                      published_ticks=c.last_ticks,published_epoch=c.last_epoch)
        self.control=value;self.sequence=1;self.published=1;self.history.append(record)
        self.owner=None;self.phase='published'
        self._accepted(STROBE_PC,address,value,0,0,c);self._trace('native_oneway_request_published',packet=list(PACKET))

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
            self._attachment();self._structure();p=self.history[-1]
            if (self.phase!='published' or type(receipt) is not dict or type(service) is not dict
                    or any(type(receipt.get(k)) is not int for k in ('generation','pc','sp','lr','register','value','ticks','epoch'))
                    or receipt.get('kind')!='deadline18' or receipt.get('lr')!=0x03B76B43
                    or receipt.get('pc') not in (0x16DE2,0x16BEE)
                    or any(type(service.get(k)) is not int or service[k]!=p[k]
                           for k in ('generation','tcb','frame_count','frame_number'))
                    or receipt.get('generation')!=p['generation']
                    or type(receipt.get('ticks')) is not int or receipt['ticks']<p['published_ticks']
                    or type(receipt.get('epoch')) is not int or receipt['epoch']<p['published_epoch']):return False
            if receipt['pc']==0x16DE2:
                return (receipt.get('sp'),receipt.get('register'),receipt.get('value'))==(BODY_SP,0,p['frame_number']//1326)
            return receipt.get('sp')==0x3C2E8 and receipt.get('register')==0 and receipt.get('value') in (4,0x8000)
        except (Trap,ValueError,KeyError,TypeError,AttributeError,IndexError):return False

    def owns_source0_tail(self,pc,sp):
        """Original deferred1576C request changed LR; no callback is replaced."""
        try:
            from .source0_timer import Source0TimerIRQ
            self._structure();self._configuration();s=self.machine.board.source0_timer;c=self.machine.board.frame_clock
            if type(s) is not Source0TimerIRQ or s.machine is not self.machine or s.kind!='deadline18':return False
            s._code();s._event();s._handler(c);h=s.handler
            service=dict(generation=s.counter_generation,**{k:h[k] for k in ('tcb','frame_count','frame_number')})
            p=self.history[-1]
            if any(service[k]!=p[k] for k in service):return False
            s._context(pc,sp,0x03B76B43)
            if pc==0x16BEE:
                return sp==0x3C2E8 and s.inputs['last30'] and self.owns_source0_tail_receipt(s.receipt,service)
            cpu=self.machine.cpu;irq=self.machine.board.interrupts
            if (pc!=0x16DE2 or sp!=BODY_SP or s.inputs['header']!=3 or s.inputs['last30']
                    or (cpu.reg(4),cpu.reg(6))!=(1,1) or not irq.causes&(1<<19) or not irq.mask&(1<<19)):return False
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
            if (type(mec) is not int or type(packet_count) is not int or (mec,packet_count)!=(4,1)
                    or self.phase=='idle'):return False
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
            same=(s.kind=='deadline18' and s.counter_generation==r['generation']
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

    def _structure(self):
        fields={'machine','phase','owner','staged','read_cursor','header','control','sequence','published','history','receipt'}
        if (set(vars(self))!=fields or type(self.phase) is not str
                or self.phase not in ('idle','staging','staged','readback','header','published')
                or type(self.staged) is not dict or len(self.staged)>MAX_WORDS
                or any(type(k) is not int or not 0<=k<4 or not integer(v,high=0xFFFF) or v!=PACKET[k] for k,v in self.staged.items())
                or set(self.staged)!=set(range(len(self.staged)))
                or not integer(self.read_cursor,high=4) or not integer(self.sequence,high=1)
                or not integer(self.published,high=1) or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=self.published or (self.owner is not None)!=(self.phase not in ('idle','published'))
                or self.phase=='idle' and (self.staged or self.read_cursor or self.header is not None or self.control is not None or self.receipt is not None)
                or self.phase=='staging' and not 1<=len(self.staged)<4
                or self.phase in ('staged','readback','header','published') and len(self.staged)!=4
                or self.phase in ('idle','staging','staged') and self.read_cursor
                or self.phase=='readback' and not 1<=self.read_cursor<=4
                or self.phase in ('header','published') and self.read_cursor!=4
                or (self.header is not None)!=(self.phase in ('header','published'))
                or self.header is not None and (type(self.header) is not int or self.header!=0x400)
                or (self.control is not None)!=(self.phase=='published')
                or self.control is not None and (type(self.control) is not int or self.control!=0x101)
                or self.sequence!=self.published or (self.phase=='published')!=(self.published==1)):
            raise ValueError('Invalid OT756 DSP mailbox phase/bank structure')
        clock=self.machine.board.frame_clock
        if self.phase!='idle' and (type(clock.arm) is not dict
                or not integer(clock.arm.get('ticks'),high=(1<<63)-1)
                or not integer(clock.arm.get('epoch'),high=(1<<63)-1)
                or any(not integer(getattr(clock,k,None),high=(1<<63)-1) for k in ('last_ticks','last_epoch','frames'))):
            raise ValueError('Invalid mailbox frame-grid chronology')
        if self.owner is not None:
            o=self.owner
            if (type(o) is not dict or set(o)!=OWNER_KEYS or any(not integer(o[k]) for k in OWNER_KEYS-{'tx_frame','readback'})
                    or (o['source'],o['count'],o['index'],o['queue'],o['destination'])!=(SOURCE,4,1,QUEUE,WINDOW)
                    or o['stack_base']!=STACK or not 0x1A3C<=o['tcb']<0x26BC or (o['tcb']-0x1A3C)%0x40
                    or not 0<o['generation']<=self.machine.board.deadline_timer.writes
                    or o['frame_number']!=o['frame_count']%0x297000
                    or o['frame_count']>(o['first_ticks']-clock.arm['ticks'])//1024
                    or not 0<o['first_epoch']<=o['first_ticks']<=clock.last_ticks or o['first_epoch']>clock.last_epoch
                    or (o['tx_frame'] is not None)!=(self.phase=='staging')
                    or o['tx_frame'] is not None and (type(o['tx_frame']) is not dict or o['tx_frame']!=TX_WORDS
                        or any(type(k) is not int or type(v) is not int for k,v in o['tx_frame'].items()))
                    or (o['readback'] is not None)!=(self.phase=='readback')):
                raise ValueError('Invalid live mailbox scalar/frame owner')
            if o['readback'] is not None:
                r=o['readback']
                if (type(r) is not dict or set(r)!={'header','output','return_lr'}
                        or any(not integer(v) for v in r.values()) or r['return_lr']!=0x16DB7
                        or r['output']!=r['header']+14):raise ValueError('Invalid mailbox readback owner')
        for r in self.history:
            if (type(r) is not dict or set(r)!=HISTORY_KEYS or any(not integer(r[k]) for k in HISTORY_KEYS-{'packet'})
                    or type(r['packet']) is not tuple or r['packet']!=PACKET or any(type(v) is not int for v in r['packet'])
                    or (r['sequence'],r['header'],r['control'])!=(1,0x400,0x101)
                    or not 0<r['generation']<=self.machine.board.deadline_timer.writes
                    or not 0x1A3C<=r['tcb']<0x26BC or (r['tcb']-0x1A3C)%0x40
                    or r['frame_number']!=r['frame_count']%0x297000
                    or r['frame_count']>(r['first_ticks']-clock.arm['ticks'])//1024
                    or r['frame_count']>clock.frames
                    or not 0<r['first_ticks']<=r['published_ticks']<=clock.last_ticks
                    or not 0<r['first_epoch']<=r['first_ticks']
                    or not r['first_epoch']<=r['published_epoch']<=clock.last_epoch
                    or r['published_epoch']>r['published_ticks']):raise ValueError('Invalid retired mailbox scalar publication')
        if self.receipt is not None:
            r=self.receipt
            if (type(r) is not dict or set(r)!=RECEIPT_KEYS or any(not integer(v) for v in r.values())
                    or r['pc'] not in (TX_PC,READ_PC,HEADER_PC,STROBE_PC) or r['post']!=r['pc']+2
                    or r['value']>0xFFFF or r['ticks']>clock.last_ticks or r['epoch']>clock.last_epoch
                    or r['epoch']>r['ticks'] or r['instruction_entries']>self.machine.instruction_entries
                    or r['index']>=4 or r['register']!={TX_PC:3,READ_PC:3,HEADER_PC:2,STROBE_PC:0}[r['pc']]):
                raise ValueError('Invalid mailbox instruction receipt')
            expected=(TX_SP,TX_LR) if r['pc']==TX_PC else (BODY_SP,READ_LR) if r['pc']==STROBE_PC else (READ_SP,READ_LR)
            if (r['sp'],r['lr'])!=expected:raise ValueError('Mailbox receipt has foreign native frame')
            if r['pc'] in (TX_PC,READ_PC):
                if (r['address']!=WINDOW+4*r['index'] or r['value']!=PACKET[r['index']]
                        or r['pc']==TX_PC and (self.phase not in ('staging','staged') or r['index']!=len(self.staged)-1)
                        or r['pc']==READ_PC and (self.phase!='readback' or r['index']!=self.read_cursor-1)):
                    raise ValueError('Mailbox word receipt differs from its actual bank/cursor')
            elif r['pc']==HEADER_PC:
                if (r['address'],r['value'],r['index'],self.phase)!=(HEADER,0x400,0,'header'):
                    raise ValueError('Mailbox header receipt differs from its staged header')
            elif (r['address'],r['value'],r['index'],self.phase)!=(CONTROL,0x101,0,'published'):
                raise ValueError('Mailbox strobe receipt differs from its publication')
        elif self.phase!='idle':raise ValueError('Mailbox work lacks its native instruction receipt')

    def validate_state(self):
        try:
            self._attachment();self._lease();self._structure()
            if self.phase=='idle':return
            self._configuration()
            if self.owner is not None:
                self._source0()
                if self.phase=='staging':
                    if {o:self._word(TX_SP+o) for o in TX_WORDS}!=self.owner['tx_frame']:
                        self._fail('pending mailbox TX frame changed')
                    if self._word(QUEUE+4)!=SOURCE or self._byte(QUEUE+8)!=4 or self.machine.read(SOURCE,8)!=b''.join(v.to_bytes(2,'little') for v in PACKET):
                        self._fail('pending mailbox source/metadata changed')
                if self.phase=='readback' and self.owner['readback'] is not None:
                    header,out=self._ring(pending=True);r=self.owner['readback']
                    if r!=dict(header=header,output=out,return_lr=0x16DB7) or self._word(READ_SP+0x14)!=0x16DB7:
                        self._fail('pending mailbox readback frame changed')
            cpu=self.machine.cpu;r=self.receipt;pc=cpu.reg(15)
            if self.owner is not None and pc in (TX_PC,READ_PC,HEADER_PC,STROBE_PC):
                if pc==TX_PC:
                    if self.phase!='staging':self._fail('unretired accepted TX callback')
                    self._tx_context(cpu.reg(0),PACKET[len(self.staged)])
                elif pc==READ_PC:self._readback_context(cpu.reg(1))
                elif pc==HEADER_PC and self.phase!='readback':self._fail('unretired accepted header callback')
                elif pc==STROBE_PC and self.phase!='header':self._fail('unretired accepted strobe callback')
            recent=r is not None and self.machine.instruction_entries<=r['instruction_entries']+1
            if recent and pc==r['pc']:self._fail('unretired accepted host mailbox callback')
            if recent and pc==r['post']:
                if (cpu.cpsr&0x3F!=0x33 or (cpu.reg(13),cpu.reg(14))!=(r['sp'],r['lr'])
                        or cpu.reg(10)!=STACK or cpu.reg(r['register'])!=r['value']):
                    self._fail('native mailbox access result/store has not retired')
        except Trap as error:raise ValueError('Invalid OT756 native mailbox state') from error

    def summary(self):
        return dict(policy=POLICY,enabled=getattr(self.machine.profile,'virtual_dsp_mailbox',False),
            phase=self.phase,staged=dict(self.staged),read_cursor=self.read_cursor,header=self.header,
            control=self.control,sequence=self.sequence,published=self.published,completed=0,replies=0,
            history=deepcopy(list(self.history)),resource_request=None if not self.published else PACKET[1:],
            scope='one original045D resource-pointer TX; native readback/header/strobe; no DSP execution/completion/RX/IRQ')

    def _trace(self,event,**fields):
        c=self.machine.board.frame_clock
        self.machine.trace('dsp_mailbox',event,phase=self.phase,ticks=c.last_ticks,epoch=c.last_epoch,**fields)
