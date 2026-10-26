"""Caller-independent mailbox storage, publications and causal virtual readiness.

Bank words are opaque. Native producers, queues, readback, packet formatting
and application callbacks execute as guest instructions. Known receive policy
is separate from transport; TX acceptance never implies DSP job completion.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap
from .time_grid import frames_since

POLICY='ot756-general-mailbox-transport-v4'
HEADER,WINDOW,CONTROL,MAX_WORDS=0x06003800,0x06003804,0x06004000,127
PACKET=(0x045D,4,0x03BE,0xB000)
SELECTOR_PACKET=(0x012B,0x027C,0xFF06)
SECOND_SELECTOR_PACKET=(0x027C,0xFF06)
THIRD_SELECTOR_PACKET=(0x035E,0x0300,0x0000)
MAX_TX_GENERATION=31
PUBLICATION_WIRE=(0,1,2,4)+tuple(range(6,MAX_TX_GENERATION+4))
SECOND_SELECTOR_STACK,SECOND_SELECTOR_SP,SECOND_SELECTOR_TCB=0x0314BC28,0x0314C180,0x1F7C
RING,META,GATE,TRIGGER_PC=0x03166B30,0x03166E28,0x06004008,0x03B725F6
SELECTOR_SP,SELECTOR_STACK,SELECTOR_TCB=0x0314FDB8,0x0314FA78,0x1AFC
SELECTOR_TX_SP,SELECTOR_TX_LR=0x3C2A8,0x03B721ED
SELECTOR_CATALOG={
 1:dict(packet=SELECTOR_PACKET,source=0x03166B30,commands=2,before=1,publication=2,
        stack=SELECTOR_STACK,sp=SELECTOR_SP),
 2:dict(packet=SECOND_SELECTOR_PACKET,source=0x03166B36,commands=1,before=3,publication=3,
        stack=SECOND_SELECTOR_STACK,sp=SECOND_SELECTOR_SP),
 3:dict(packet=THIRD_SELECTOR_PACKET,source=0x03166B3A,commands=1,before=5,publication=4,
        stack=SECOND_SELECTOR_STACK,sp=0x0314C168)}
SOURCE,QUEUE,VM=0x03298292,0x0329B0AC,0x0329B7EC
MEC,COMMANDS,SEQUENCE=0x03166AEC,0x03167ACD,0x03167ACC
STACK,SIZE,ENTRY=0x0314C524,0x3E8,0x03B476DD
TX_PC,TX_SP,TX_LR=0x03B5D1FE,0x3C270,0x03CD22E5
READ_PC,READ_SP,READ_LR=0x03B5D20C,0x3C2B0,0x03B720BD
HEADER_PC,STROBE_PC=0x03B720D4,0x16DC2
BODY_SP,DISPATCH=0x3C2C8,0x3C2FC
RX_CONTROL_FIRST,RX_CONTROL_SECOND,RX_ACK=0x16C74,0x16C8A,0x16C94
RX_HEADER_PCS,RX_SP=(0x15456,0x15474),0x3C2B0
RX_PACKET,RX_HEADER,RX_CONTROL=(0x02A8,0x0006),0x0202,0x0201
RX_HANDLER_KEYS=('tcb','stack_base','interrupted_sp','frame_number','frame_count','first_ticks','first_epoch')
RX_TRIGGER_KEYS={'generation','ticks','epoch','arm_ticks','arm_epoch','instruction_entries',
 'publication_sequence','sequence','selector','registration','callback'}
RX_EVENT_KEYS={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
RX_OWNER_KEYS=set(RX_HANDLER_KEYS)|{'generation','header','output','sequence','header_reads','control_reads','ack_ticks','ack_epoch'}
RX_HISTORY_KEYS=set(RX_HANDLER_KEYS)|{'generation','trigger_ticks','trigger_epoch','ack_ticks','ack_epoch',
 'retired_ticks','retired_epoch','header','output','sequence','packet','hardware_header'}
RX_CODE_SPANS=((0x15450,0xD4),(0x11DF4,0x10),(0x1C2A0,0x18),
 (0x03B4D260,0x2A0),(0x03CC8FE4,0x10),(0x1568C,0xC0),(0x1D348,0x50),(0x03B4D4AA,0x60),
 (0x03B47C2C,0x1C))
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


from .dsp_mailbox_rx import KnownA8Receive, request_from_publication

GENERAL_FIELDS={'bank','demand_word','demand_pending','legacy_published','legacy_ready','rx_requests'}
CORRELATION_KEYS={'kind','generation','tcb','frame_count','frame_number'}
BUS_RECEIPT_KEYS={'format','operation','address','width','value','ticks','epoch'}
BUS_TRIGGER_KEYS={'format','generation','ticks','epoch','instruction_entries','publication_before'}
BUS_PENDING_KEYS={'format','ticks','epoch','instruction_entries'}
BUS_READY_KEYS={'format','generation','trigger_ticks','trigger_epoch','retired_ticks','retired_epoch','publication_sequence','publication','packet'}


def natural(value,maximum=(1<<63)-1):
    return type(value) is int and 0<=value<=maximum


class DspMailbox(KnownA8Receive):
    def __init__(self,machine):
        self.machine=machine;self.phase='idle';self.owner=None
        self.staged={};self.read_cursor=0;self.header=self.control=None
        self.sequence=self.published=0;self.history=deque(maxlen=32);self.receipt=None
        self.ready_generation=self.ready_serviced=0
        self.ready_trigger=self.ready_event=None;self.ready_history=deque(maxlen=32)
        self.rx_generation=self.rx_serviced=self.rx_cursor=0;self.rx_phase='idle'
        self.rx_trigger=self.rx_event=self.rx_owner=self.rx_receipt=None
        self.rx_history=deque(maxlen=32)
        # Explicit virtual reset storage. No factory values or DSP jobs implied.
        self.bank=(0,)*MAX_WORDS
        self.demand_word=self.demand_pending=None
        self.legacy_published=self.legacy_ready=0
        self.rx_requests=()

    @staticmethod
    def handles(address):
        return type(address) is int and (address in (HEADER,CONTROL) or
            WINDOW<=address<WINDOW+4*MAX_WORDS and (address-WINDOW)%4==0)

    def owns_site(self,address):
        return self.handles(address)

    def _fail(self,reason):
        raise Trap(f'OT756 mailbox transport: {reason}; {self.machine.context()}')

    def _attachment(self):
        from .board import Board
        b=getattr(self.machine,'board',None)
        if type(b) is not Board or b.machine is not self.machine or b.dsp_mailbox is not self:
            self._fail('foreign Board/transport ownership')

    def _configuration(self):
        from .profile import OT756Profile
        from .rom_library import RomLibrary
        self._attachment();m=self.machine
        if type(m.profile) is not OT756Profile or m.profile.virtual_dsp_mailbox is not True:
            self._fail('virtual mailbox policy disabled')
        lib=m.rom_library
        if type(lib) is not RomLibrary or lib.machine is not m:self._fail('foreign image proof owner')
        lib._image()
        return lib

    def _lease(self,address=None):
        lease=self.machine.device_transaction
        if lease is None:return
        if (address is not None and type(lease) is tuple and len(lease)==3
                and lease[0] is self.machine.board and type(lease[1]) is int
                and type(lease[2]) is int and lease[1:]==(address,address+2)):return
        self._fail('foreign or fragmented bus transaction')

    def _time(self):
        t=self.machine.board.timers
        if not natural(t.elapsed_ticks) or not natural(t.epochs,t.elapsed_ticks):
            self._fail('invalid board time domain')
        return t.elapsed_ticks,t.epochs

    def _clock(self):
        from .frame_clock import Source1PeriodicClock
        c=self.machine.board.frame_clock
        if type(c) is not Source1PeriodicClock or c.machine is not self.machine:
            self._fail('foreign frame clock domain')
        return c

    def _guard(self,address,width,*,write=False,value=None,enabled=True):
        from .rom_library import RomLibrary
        self._attachment()
        if (type(width) is not int or width!=2 or type(address) is not int
                or not (self.handles(address) or address==GATE)
                or write and (type(value) is not int or not 0<=value<=0xFFFF)
                or self.machine.pending is not None):self._fail('known halfword operation without an unfinished assist required')
        self._lease(address if write else None)
        if enabled:self._configuration()
        else:
            lib=self.machine.rom_library
            if type(lib) is not RomLibrary or lib.machine is not self.machine:self._fail('foreign image proof owner')
            lib._image()
        try:self._structure()
        except ValueError as error:self._fail(str(error))
        self._time()

    def _service(self):
        """Optional scalar correlation; native software frames are not bus inputs."""
        from .source0_timer import Source0TimerIRQ
        s=self.machine.board.source0_timer
        if type(s) is not Source0TimerIRQ or s.machine is not self.machine:
            self._fail('foreign source0 attachment')
        if s.phase not in ('ack-pending','ack-ready') or s.handler is None:return None
        h=s.handler
        generation={'queued25':s.generation,'deadline18':s.counter_generation,
                    'mailbox-tx':s.mailbox_generation,'mailbox-rx':s.rx_generation}.get(s.kind)
        if (type(h) is not dict or not natural(generation) or generation==0
                or any(not natural(h.get(k)) for k in ('tcb','frame_count','frame_number'))
                or h['frame_number']!=h['frame_count']%0x297000):
            self._fail('invalid active source0 service correlation')
        return dict(kind=s.kind,generation=generation,**{k:h[k] for k in ('tcb','frame_count','frame_number')})

    def _receipt(self,operation,address,value):
        ticks,epoch=self._time()
        return dict(format='bus-v4',operation=operation,address=address,width=2,value=value,ticks=ticks,epoch=epoch)

    def _demand_owner(self):
        from .interrupt_setup import InterruptSetup
        setup=self.machine.board.interrupt_setup
        if (type(setup) is not InterruptSetup or setup.machine is not self.machine
                or setup.owner is not None or setup.mailbox_owner is not None):
            self._fail('demand register has an active initializer/RMW owner')
        return setup

    def read_demand(self,width):
        self._guard(GATE,width,enabled=False);setup=self._demand_owner()
        value=self.demand_word if self.demand_word is not None else setup.configuration.get(GATE,0)
        if type(value) is not int or not 0<=value<=0xFFFF:self._fail('invalid stored demand word')
        return value

    def _new_trigger(self,ticks,epoch):
        return dict(format='bus-v4',generation=self.ready_generation+1,ticks=ticks,epoch=epoch,
                    instruction_entries=self.machine.instruction_entries,publication_before=self.published)

    def write_demand(self,width,value):
        self._guard(GATE,width,write=True,value=value,enabled=False);self._demand_owner()
        trigger=pending=None
        if self.machine.profile.virtual_dsp_mailbox and value&1==0:
            ticks,epoch=self._time()
            if self.ready_generation==self.ready_serviced:
                if self.demand_pending is None:trigger=self._new_trigger(ticks,epoch)
                else:pending=dict(format='bus-v4',ticks=ticks,epoch=epoch,instruction_entries=self.machine.instruction_entries)
            else:
                s=self.machine.board.source0_timer
                # Before selection, a level demand is already represented by
                # the current cause. A selected service needs one later fence.
                if s.kind=='mailbox-tx' and s.phase!='idle':
                    pending=dict(format='bus-v4',ticks=ticks,epoch=epoch,instruction_entries=self.machine.instruction_entries)
        self.demand_word=value
        if trigger is not None:self.ready_generation+=1;self.ready_trigger=trigger
        if pending is not None:self.demand_pending=pending
        self._trace('demand_stored',value=value)

    def accept_ready_trigger(self):
        # Compatibility API for callers of the understood demand register.
        self.write_demand(2,0)

    def _trigger_retired(self):
        # Causality uses completed board epochs; no caller/register ABI proof.
        if self.ready_trigger is None:self._fail('no accepted demand')

    def observe_epoch(self):
        if not self.machine.profile.virtual_dsp_mailbox:return
        self._observe_ready_epoch();self._observe_rx_epoch()

    def _observe_ready_epoch(self):
        self._attachment();self._structure();self._lease()
        ticks,epoch=self._time()
        if self.ready_generation==self.ready_serviced and self.demand_pending is not None:
            self.ready_trigger=self._new_trigger(ticks,epoch);self.ready_generation+=1;self.demand_pending=None
            return
        t=self.ready_trigger
        if t is None or self.ready_event is not None or ticks<=t['ticks'] or epoch<=t['epoch']:return
        clock=self._clock()
        # IRQ delivery belongs to the installed native clock/Source0 domain.
        if clock.arm is None:return
        due=t['ticks']+1
        self.ready_event=dict(generation=t['generation'],due_frame=max(0,frames_since(clock,due,clock.arm['ticks'])),
            due_ticks=due,observed_ticks=ticks,observed_epoch=epoch)
        self._trace('virtual_txready_due',generation=t['generation'])

    def _ready_event_proof(self,event=None):
        self._attachment();self._structure()
        if self.ready_event is None or (event is not None and event!=self.ready_event):
            self._fail('no matching accepted-demand TX-ready event')
        return True

    def _ready_first_proof(self):
        # TX-ready states capacity, including a genuinely empty native drain.
        return self._ready_event_proof()

    def _ready_published_proof(self,generation):
        self._ready_event_proof()
        if type(generation) is not int or generation!=self.ready_generation:
            self._fail('different ready generation')
        return True

    def acknowledge_ready(self,generation):
        self._ready_published_proof(generation)
        source=self.machine.board.source0_timer
        if source._ack_mailbox_proof(generation,self.ready_event) is not True:self._fail('unowned final ready poll')
        t=self.ready_trigger;ticks,epoch=self._time()
        packet=tuple(v for v in self.history[-1]['packet']) if self.history else ()
        self.ready_history.append(dict(format='bus-v4',generation=generation,
            trigger_ticks=t['ticks'],trigger_epoch=t['epoch'],retired_ticks=ticks,retired_epoch=epoch,
            publication_sequence=self.sequence,publication=self.published,packet=packet))
        self.ready_serviced=generation;self.ready_trigger=self.ready_event=None

    def write(self,address,width,value):
        self._guard(address,width,write=True,value=value)
        if self._rx_selected():return self._write_rx(address,width,value)
        ticks,epoch=self._time()
        if WINDOW<=address<WINDOW+4*MAX_WORDS:
            index=(address-WINDOW)//4
            bank=list(self.bank);bank[index]=value
            if self.owner is None:
                self.owner=dict(format='bus-v4',first_ticks=ticks,first_epoch=epoch)
                self.staged={};self.read_cursor=0
            self.bank=tuple(bank);self.staged[index]=value;self.phase='staging'
        elif address==HEADER:
            count=value>>8
            if not 1<=count<=MAX_WORDS:self._fail('TX header word count outside1..127')
            self.header=value;self.phase='header'
        elif address==CONTROL:
            count=0 if self.header is None else self.header>>8
            commands=value&255
            if value&0xFF00!=0x100 or not 1<=commands<=count<=MAX_WORDS:
                self._fail('unsupported TX control or missing bounded header')
            packet=tuple(self.bank[:count]);service=self._service()
            if service is None:service=dict(kind='bus',generation=0,tcb=0,frame_count=0,frame_number=0)
            first=self.owner or dict(first_ticks=ticks,first_epoch=epoch)
            record=dict(service,format='bus-v4',publication=self.published+1,packet=packet,
                sequence=((self.header&255)+1)&255,header=self.header,control=value,
                first_ticks=first['first_ticks'],first_epoch=first['first_epoch'],published_ticks=ticks,published_epoch=epoch)
            proof=request_from_publication(record)
            requests=self.rx_requests
            if proof is not None and len(requests)<2 and all(r['publication']!=proof['publication'] for r in requests):
                requests=(*requests,proof)
            self.control=value;self.sequence=record['sequence'];self.published+=1
            self.history.append(record);self.owner=None;self.phase='published';self.rx_requests=requests
            self._trace('native_oneway_request_published',packet=list(packet))
        self.receipt=self._receipt('write',address,value)

    def read(self,address,width):
        self._guard(address,width)
        if self._rx_selected():return self._read_rx(address,width)
        if WINDOW<=address<WINDOW+4*MAX_WORDS:
            value=self.bank[(address-WINDOW)//4]
            self.read_cursor+=1
            if self.owner is not None:self.phase='readback'
        elif address==CONTROL:
            # Explicit virtual input: no incoming response is currently selected.
            value=0
        else:self._fail('no selected incoming header')
        self.receipt=self._receipt('read',address,value)
        return value

    def _publication(self,kind,generation):
        return next((r for r in reversed(self.history) if r['kind']==kind and r['generation']==generation),None)

    def owns_source0_body(self,mec,packet_count):
        # These are native software counts, not a packet or caller permission.
        return (type(mec) is int and 0<=mec<=MAX_WORDS
                and type(packet_count) is int and 0<=packet_count<=MAX_WORDS
                and self._service() is not None)

    def _tail_service(self,service):
        s=self.machine.board.source0_timer
        if self._service()=={k:service[k] for k in CORRELATION_KEYS}:
            return dict(s.handler,retired_ticks=s.last_ticks,retired_epoch=s.last_epoch,active=True)
        return next((dict(r,active=False) for r in s.history
                     if all(r.get(k)==service.get(k) for k in CORRELATION_KEYS)),None)

    def owns_source0_tail_receipt(self,receipt,service):
        try:
            if type(receipt) is dict and receipt.get('kind')=='mailbox-rx':
                return self._rx_tail_receipt(receipt,service)
            if type(receipt) is not dict or type(service) is not dict:return False
            owner=self._tail_service(service)
            if owner is None:return False
            if (not natural(receipt.get('lr'),0xFFFFFFFF) or receipt.get('kind')!=service['kind']
                    or receipt.get('generation')!=service['generation']
                    or not natural(receipt.get('ticks')) or not natural(receipt.get('epoch'))
                    or not owner['first_ticks']<=receipt['ticks']<=owner['retired_ticks']
                    or not owner['first_epoch']<=receipt['epoch']<=owner['retired_epoch']):return False
            source=self.machine.board.source0_timer
            if receipt.get('pc')==0x16DE2:
                return (receipt.get('sp'),receipt.get('register'),receipt.get('value'))==(
                    source._frame_sp(BODY_SP,owner),0,service['frame_number']//1326)
            status={'queued25':8,'deadline18':4,'mailbox-tx':1}.get(service['kind'])
            return (receipt.get('pc'),receipt.get('sp'),receipt.get('register'))==(
                0x16BEE,source._frame_sp(0x3C2E8,owner),0) and receipt.get('value')==(status if owner['active'] else 0x8000)
        except (Trap,ValueError,KeyError,TypeError,AttributeError):return False

    def owns_source0_tail(self,pc,sp,*,poll_cycle=False):
        try:
            s=self.machine.board.source0_timer
            if type(poll_cycle) is not bool:return False
            if s.kind=='mailbox-rx':return False if poll_cycle else self._rx_tail(pc,sp)
            c=self._clock();s._code();s._event();s._handler(c)
            service=self._service()
            if service is None:return False
            # LR is residue from whichever native callback just returned.
            # Counter reads depend on their actual IRQ frame and progress,
            # independently of a callback address or deferred-queue contents.
            is_poll=pc==0x16BEE or poll_cycle and pc in (0x16BF0,0x16BF2)
            canonical=0x3C2E8 if is_poll else {0x16DE2:BODY_SP}.get(pc)
            if canonical is None or type(sp) is not int or sp!=s._frame_sp(canonical):return False
            s._context(pc,canonical)
            if is_poll:
                # The native POP already retired the body frame below this
                # SP. A later real IRQ may reuse those bytes before POLL. The
                # current handler and its actual H30/POLL receipt own this
                # scalar input; only the still-live H30 body reopens _body.
                return s.inputs['last30'] and self.owns_source0_tail_receipt(s.receipt,service)
            s._body()
            if s.inputs['header']!=3 or s.inputs['last30']:return False
            return True
        except (Trap,ValueError,KeyError,TypeError,AttributeError):return False

    def _ram(self,address,size):
        self.machine.rom_library._ram(address,size,'native source0 protocol observation')
    def _word(self,address):
        self._ram(address,4);return self.machine.u32(address)
    def _byte(self,address):
        self._ram(address,1);return self.machine.read(address,1)[0]
    def _half_rx(self,address):
        self._ram(address,2);return int.from_bytes(self.machine.read(address,2),'little')

    def _ready_structure(self):
        if (not natural(self.ready_generation) or not natural(self.ready_serviced,self.ready_generation)
                or self.ready_generation-self.ready_serviced>1
                or not natural(self.legacy_ready,min(self.ready_serviced,31,max(0,self.legacy_published-1)))
                or type(self.ready_history) is not deque or self.ready_history.maxlen!=32
                or len(self.ready_history)!=min(self.ready_serviced,32)
                or (self.ready_trigger is not None)!=(self.ready_generation!=self.ready_serviced)
                or self.ready_event is not None and self.ready_trigger is None):
            raise ValueError('Invalid generic TX-ready counters')
        ticks,epoch=self._time()
        if self.demand_pending is not None:
            p=self.demand_pending
            if (type(p) is not dict or set(p)!=BUS_PENDING_KEYS or p['format']!='bus-v4'
                    or not natural(p['ticks'],ticks) or not natural(p['epoch'],min(epoch,p['ticks']))
                    or not natural(p['instruction_entries'],self.machine.instruction_entries)):
                raise ValueError('Invalid coalesced demand fence')
        if self.ready_trigger is not None:
            t=self.ready_trigger
            if (type(t) is not dict or set(t)!=BUS_TRIGGER_KEYS or t['format']!='bus-v4'
                    or not natural(t['generation']) or t['generation']!=self.ready_generation or not natural(t['ticks'],ticks)
                    or not natural(t['epoch'],min(epoch,t['ticks'])) or not natural(t['publication_before'],self.published)
                    or not natural(t['instruction_entries'],self.machine.instruction_entries)):
                raise ValueError('Invalid accepted ready demand')
            if self.ready_event is not None:
                e=self.ready_event;clock=self._clock()
                if (type(e) is not dict or set(e)!=RX_EVENT_KEYS or any(not natural(v) for v in e.values())
                        or e['generation']!=self.ready_generation or e['due_ticks']!=t['ticks']+1
                        or clock.arm is None or e['due_frame']!=max(0,frames_since(clock,e['due_ticks'],clock.arm['ticks']))
                        or not e['due_ticks']<=e['observed_ticks']<=ticks
                        or not t['epoch']<e['observed_epoch']<=epoch
                        or e['observed_epoch']>e['observed_ticks']):raise ValueError('Invalid causal ready event')
        start=self.ready_serviced-len(self.ready_history)+1
        for generation,r in enumerate(self.ready_history,start):
            legacy=generation<=self.legacy_ready
            keys=READY_HISTORY_KEYS|({'packet'} if generation>=4 else set()) if legacy else BUS_READY_KEYS
            if (type(r) is not dict or set(r)!=keys or r['generation']!=generation
                    or any(not natural(r[k]) for k in ('trigger_ticks','trigger_epoch','retired_ticks','retired_epoch','publication_sequence'))
                    or not r['trigger_ticks']<r['retired_ticks']<=ticks
                    or not r['trigger_epoch']<r['retired_epoch']<=epoch
                    or r['publication_sequence']>255):raise ValueError('Invalid ready retirement journal')
            if (r['trigger_epoch']>r['trigger_ticks'] or r['retired_epoch']>r['retired_ticks']
                    or 'packet' in r and (type(r['packet']) is not tuple or len(r['packet'])>MAX_WORDS
                        or any(type(v) is not int or not 0<=v<=0xFFFF for v in r['packet']))
                    or not legacy and (r['format']!='bus-v4' or not natural(r['publication'],self.published))):
                raise ValueError('Invalid generic ready retirement')

    def _structure(self):
        fields={'machine','phase','owner','staged','read_cursor','header','control','sequence','published','history','receipt',
                'ready_generation','ready_serviced','ready_trigger','ready_event','ready_history',
                'rx_generation','rx_serviced','rx_phase','rx_trigger','rx_event','rx_owner','rx_cursor','rx_receipt','rx_history'}|GENERAL_FIELDS
        if (set(vars(self))!=fields or type(self.phase) is not str
                or self.phase not in ('idle','staging','staged','readback','header','published')
                or type(self.bank) is not tuple or len(self.bank)!=MAX_WORDS
                or any(type(v) is not int or not 0<=v<=0xFFFF for v in self.bank)
                or type(self.staged) is not dict or any(type(k) is not int or not 0<=k<MAX_WORDS
                    or type(v) is not int or not 0<=v<=0xFFFF for k,v in self.staged.items())
                or not natural(self.published) or not natural(self.legacy_published,min(self.published,32))
                or not natural(self.read_cursor) or not natural(self.sequence,255)
                or self.header is not None and (type(self.header) is not int or not 0<=self.header<=0xFFFF or not 1<=self.header>>8<=MAX_WORDS)
                or self.control is not None and (type(self.control) is not int or not 0<=self.control<=0xFFFF or self.control&0xFF00!=0x100
                    or not 1<=self.control&255<=MAX_WORDS)
                or self.demand_word is not None and (type(self.demand_word) is not int or not 0<=self.demand_word<=0xFFFF)
                or type(self.history) is not deque or self.history.maxlen!=32 or len(self.history)!=min(self.published,32)):
            raise ValueError('Invalid generic mailbox storage/counters')
        containers=(self.staged,self.history,self.ready_history,self.rx_history,self.machine.board.source0_timer.history)
        if len({id(value) for value in containers})!=len(containers):
            raise ValueError('Mailbox journals must have independent ownership')
        if any(self.bank[k]!=v for k,v in self.staged.items()):
            raise ValueError('Staged diagnostics differ from physical mailbox bank')
        if (self.phase=='idle' and (self.published or self.header is not None or self.control is not None or self.owner is not None)
                or self.phase=='header' and self.header is None
                or self.phase=='published' and not self.published):
            raise ValueError('Invalid mailbox phase/storage relationship')
        ticks,epoch=self._time()
        if self.owner is not None:
            o=self.owner
            if (type(o) is not dict or set(o)!={'format','first_ticks','first_epoch'} or o['format']!='bus-v4'
                    or not natural(o['first_ticks'],ticks) or not natural(o['first_epoch'],min(epoch,o['first_ticks']))
                    or self.phase not in ('staging','staged','readback','header') or not self.staged):
                raise ValueError('Invalid generic staging transaction')
        start=self.published-len(self.history)+1
        for publication,r in enumerate(self.history,start):
            legacy=publication<=self.legacy_published
            keys=HISTORY_KEYS if legacy else HISTORY_KEYS|{'format','publication'}
            if (type(r) is not dict or set(r)!=keys or type(r['packet']) is not tuple
                    or not 1<=len(r['packet'])<=MAX_WORDS or any(type(v) is not int or not 0<=v<=0xFFFF for v in r['packet'])
                    or r['kind'] not in ('bus','queued25','deadline18','mailbox-tx','mailbox-rx')
                    or any(not natural(r[k]) for k in HISTORY_KEYS-{'kind','packet'})
                    or r['header']>0xFFFF or r['header']>>8!=len(r['packet']) or r['sequence']!=((r['header']&255)+1)&255
                    or r['control']>0xFFFF or r['control']&0xFF00!=0x100 or not 1<=r['control']&255<=len(r['packet'])
                    or not r['first_ticks']<=r['published_ticks']<=ticks
                    or not r['first_epoch']<=r['published_epoch']<=epoch
                    or r['first_epoch']>r['first_ticks'] or r['published_epoch']>r['published_ticks']
                    or r['frame_number']!=r['frame_count']%0x297000
                    or r['kind']=='bus' and any(r[k] for k in CORRELATION_KEYS-{'kind'})
                    or r['kind']!='bus' and not r['generation']):
                raise ValueError('Invalid immutable TX publication')
            if not legacy and (r['format']!='bus-v4' or r['publication']!=publication):
                raise ValueError('Invalid absolute publication journal index')
        if self.phase=='published':
            last=self.history[-1]
            if (self.owner is not None or (self.header,self.control,self.sequence)!=(last['header'],last['control'],last['sequence'])
                    or self.bank[:len(last['packet'])]!=last['packet']):
                raise ValueError('Published mailbox bank differs from strobe snapshot')
        if self.receipt is not None:
            r=self.receipt
            if type(r) is not dict:raise ValueError('Invalid mailbox bus receipt')
            if r.get('format')=='bus-v4':
                if (set(r)!=BUS_RECEIPT_KEYS or r['operation'] not in ('read','write')
                        or not self.handles(r['address']) or type(r['width']) is not int or r['width']!=2
                        or type(r['value']) is not int or not 0<=r['value']<=0xFFFF
                        or not natural(r['ticks'],ticks) or not natural(r['epoch'],min(epoch,r['ticks']))):
                    raise ValueError('Invalid mailbox bus receipt')
                expected=(self.bank[(r['address']-WINDOW)//4] if WINDOW<=r['address']<WINDOW+4*MAX_WORDS else
                          self.header if r['address']==HEADER else self.control if r['operation']=='write' else 0)
                if r['value']!=expected:raise ValueError('Mailbox receipt differs from its stored transaction')
            elif (set(r)!=RECEIPT_KEYS or any(not natural(v) for v in r.values())
                    or self.legacy_published==0):raise ValueError('Invalid historical mailbox receipt')
        self._ready_structure();self._rx_structure()

    def validate_state(self):
        try:
            self._attachment();self._lease();self._structure()
            if self.machine.profile.virtual_dsp_mailbox:self._configuration()
        except Trap as error:raise ValueError(str(error)) from error
        peer=self.machine.board.source0_timer
        if peer.mailbox_acknowledged_generation!=self.ready_serviced or peer.rx_acknowledged_generation!=self.rx_serviced:
            raise ValueError('Mailbox retirement lacks its independent Source0 scalar')

    def summary(self):
        return dict(policy=POLICY,enabled=self.machine.profile.virtual_dsp_mailbox,
            phase=self.phase,staged=dict(self.staged),read_cursor=self.read_cursor,header=self.header,
            control=self.control,sequence=self.sequence,published=self.published,completed=0,replies=self.rx_serviced,
            bank=list(self.bank),history=deepcopy(list(self.history)),resource_request=None,
            demand_word=self.demand_word,demand_pending=deepcopy(self.demand_pending),
            ready_generation=self.ready_generation,ready_serviced=self.ready_serviced,
            ready_trigger=deepcopy(self.ready_trigger),ready_event=deepcopy(self.ready_event),ready_history=deepcopy(list(self.ready_history)),
            rx_generation=self.rx_generation,rx_serviced=self.rx_serviced,rx_phase=self.rx_phase,rx_cursor=self.rx_cursor,
            rx_trigger=deepcopy(self.rx_trigger),rx_event=deepcopy(self.rx_event),rx_owner=deepcopy(self.rx_owner),
            rx_history=deepcopy(list(self.rx_history)),rx_requests=deepcopy(self.rx_requests),
            scope='127 opaque stored TX words; native headers/strobes and causal demand; exactly two known A8 replies; DSP jobs UNKNOWN')

    def _trace(self,event,**fields):
        ticks,epoch=self._time()
        self.machine.trace('dsp_mailbox',event,phase=self.phase,ticks=ticks,epoch=epoch,**fields)
