"""Virtual transport errors for the original initial platform E0/F0 queries."""
from collections import deque
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-platform-e0-f0-serial-virtual-error-v2'
BASE, DESCRIPTOR, ERROR_TICKS = 0x06009800, 0x03168314, 1
READ_SITES = {BASE+4: (0x16332,0x1634C,0x16366,0x16394,0x1639A,0x163DA),
              BASE+0x14: (0x16330,0x163BE)}
WRITE_SITES = {BASE: (0x1632A,0x16378,0x163EE), BASE+8: (0x16344,0x1635E)}
CODE_SPANS = ((0x162D8,0x138), (0x03B6B1BC,0x10), (0x03B4A59C,0x22),
              (0x03B4A66C,4),
              (0x03B4A8EE,0x2E), (0x03B48830,0xA), (0x03B48D0A,0x66),
              (0x03BBA964,0x3A), (0x03BBAA04,0xC),
              (0x11AD4,8), (0x11F00,0x20),
              (0x03B4A5D0,0x2C), (0x03B4A652,0x1A),
              (0x03B395CA,0x28), (0x03B39670,4),
              (0x03B47CF0,0x8C), (0x03B48E6C,4))
CONTRACTS = {0xE0: dict(buffer=0x40,output=0x88,size=0xA0,caller=0x03B4A5B3),
             0xF0: dict(buffer=0x38,output=0x50,size=0xC0,caller=0x03B4A5EB)}
HISTORY_FIELDS = {'sp','request','queued','discarded','started_ticks','started_epoch',
                  'error_ticks','error_epoch','cleanup_ticks','cleanup_epoch','predecessor'}


class ReceiveError:
    def __init__(self, machine, transport):
        self.machine, self.transport = machine, transport
        self.firmware = None
        self.phase = 'idle'
        self.owner = None
        self.tx_bytes = []
        self.rx_tokens = []
        self.pending = None
        self.error_observed = False
        self.attempt_count = self.error_count = self.cleanup_count = 0
        self.history = deque(maxlen=32)

    @property
    def active(self):
        return self.phase != 'idle'

    def owns_site(self, address):
        # An unknown instruction inside this copied service must still fail in
        # this endpoint instead of falling through to the transmit-only policy.
        return address in (BASE,BASE+4,BASE+8,BASE+0x14) and 0x162D8 <= self.machine.context()['pc'] < 0x16410

    def _fail(self, reason):
        raise Trap(f'OT756 E0/F0 serial error: {reason}; {self.machine.context()}')

    def _ram(self, address, size):
        from .machine import COPY_RANGES
        return (self.transport._ram(address,size)
                and not any(address < start+length and start < address+size
                            for start,_,length in COPY_RANGES))

    def _code(self):
        from .machine import COPY_RANGES,ROM_BASE,ROM_OFFSET,ROM_SIZE
        image = getattr(self.machine,'firmware',None)
        data,raw = getattr(image,'data',None),getattr(image,'file_data',None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached = getattr(self,'firmware',None)
        if cached is not None and (type(cached) is not tuple or len(cached)!=4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2] or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest()!=IMAGE_SHA256 or data is not raw and data!=raw
                    or not immutable and getattr(image,'sha256',None)!=IMAGE_SHA256):
                self._fail('unsupported actual raw image identity')
            self.firmware = (image,data,raw,immutable)
        if not self.machine.remapped:
            self._fail('copied receive routine lifetime')
        for address,size in CODE_SPANS:
            if ROM_BASE <= address and address+size <= ROM_BASE+ROM_SIZE:
                offset = address-ROM_BASE+ROM_OFFSET
            else:
                source = next(((start,raw) for start,raw,length in COPY_RANGES
                               if start<=address and address+size<=start+length),None)
                if source is None:self._fail('code outside verified original/copied extents')
                start,offset = source
                offset += address-start
            expected=data[offset:offset+size]
            if len(expected)!=size or self.machine.read(address,size)!=expected:
                self._fail(f'original receive/bridge/caller/callback identity at {address:#x}')

    def _lease(self):
        from .serial_fifo import SerialFIFO
        board = getattr(self.machine,'board',None)
        transport = self.transport
        if (board is None or type(transport) is not SerialFIFO or board.serial is not transport or transport.machine is not self.machine
                or transport.receive_error is not self or not transport.initialized or transport.phase!='idle'
                or transport.owner is not None or transport.pending is not None or transport.tx_queue or transport.rx_tokens):
            self._fail('foreign or unfinished transmit transport ownership')
        if not board.requested_clock_mask&0x10:
            self._fail('native clock4 request missing')

    def _predecessor_record(self, predecessor, sp):
        p=predecessor
        integer=lambda value:type(value) is int and value>=0
        if (type(p) is not dict or set(p)!=HISTORY_FIELDS or type(p['request']) is not int or p['request']!=0xE0
                or type(p['queued']) is not int or p['queued']!=2 or p['discarded'] is not True or p['predecessor'] is not None
                or type(p['sp']) is not int or p['sp']!=sp+0x20 or not self._ram(p['sp'],0xA0)
                or any(not integer(p[k]) for k in HISTORY_FIELDS-{'request','queued','discarded','predecessor','sp'})
                or not p['started_ticks']<p['error_ticks']<=p['cleanup_ticks']<=self.transport.elapsed_ticks
                or not p['started_epoch']<p['error_epoch']<=p['cleanup_epoch']<=self.transport.epochs
                or any(p[k+'epoch']>p[k+'ticks'] for k in ('started_','error_','cleanup_'))):
            self._fail('initial F0 requires a typed completed E0 predecessor/shared platform stack')
        return p

    def _f0_predecessor(self, sp):
        # The old transport frame is already overwritten by F0. Its retired,
        # bounded event record supplies lineage; only the shared platform's
        # still-live E0 output is checked by _frame.
        expected=(1,1,1,1) if self.phase in ('idle','queue') else (
            (2,1,1,1) if self.phase=='busy' else (2,2,1,2))
        if (self.attempt_count,self.error_count,self.cleanup_count,len(self.history))!=expected:
            self._fail('only initial F0 following the single completed E0 is supported')
        p=self._predecessor_record(self.history[0],sp)
        if self.owner is not None:
            owned=self._predecessor_record(self.owner['predecessor'],sp)
            if owned!=p:self._fail('F0 predecessor changed during the active transaction')
        return dict(p)

    def _frame(self, sp, *, cleanup=False, advancing=False, restoring=False):
        if (type(sp) is not int or sp&3 or not self._ram(sp,0x38)
                or not self._ram(DESCRIPTOR,0x2C)):
            self._fail('bounded native query frame/descriptor')
        caller=int.from_bytes(self.machine.read(sp+0x34,4),'little')
        request=next((key for key,c in CONTRACTS.items() if c['caller']==caller),None)
        if request is None:self._fail('unsupported original count-wrapper return')
        c=CONTRACTS[request]
        if not self._ram(sp,c['size']):self._fail('complete native query caller frame extent')
        frame=self.machine.read(sp,c['size'])
        word=lambda offset:int.from_bytes(frame[offset:offset+4],'little')
        pointer = sp+c['buffer']+bool(advancing or self.tx_bytes)
        if (word(0x14)!=1 or word(0x18)!=pointer or word(0x1C)!=1 or word(0x20)!=1
                or word(0xC)!=1 or word(0x10)!=1 or frame[c['buffer']]!=request):
            self._fail('original platform query caller/frame/buffer ownership')
        if request==0xE0:
            if (word(0x3C)!=0x03B4A905 or word(0x4C)!=0x03B48D11
                    or word(0x38)!=sp+0x88 or frame[0x88]!=0):
                self._fail('original platform E0 caller/frame/output ownership')
        else:
            if (word(0x24)!=sp+0x50 or word(0x44)!=0x03B4A661 or word(0x4C)!=0x03B395D3
                    or word(0x54)!=0x03B47CFB or word(0x58)!=0x12 or word(0x6C)!=0x03B48D33
                    or word(0x50)!=0 or frame[0xA8]!=0):
                self._fail('original initial F0 caller/native zero output/shared platform frame')
            self._f0_predecessor(sp)
        if self.owner is not None and (self.owner['sp']!=sp or self.owner['request']!=request
                or self.owner['buffer']!=sp+c['buffer'] or self.owner['output']!=sp+c['output']
                or frame[c['buffer']+1]!=self.owner['reply_before']):
            self._fail('native query transaction frame/reply scratch changed')
        record=self.machine.read(DESCRIPTOR,0x2C)
        owner_pointer=int.from_bytes(record[:4],'little')
        if (owner_pointer != (0 if cleanup else sp+4)
                or int.from_bytes(record[4:8],'little')!=0x03BBA965
                or int.from_bytes(record[8:12],'little')!=0x03BBA983
                or int.from_bytes(record[12:14],'little')!=1 or record[14]!=7
                or int.from_bytes(record[0x20:0x24],'little')!=DESCRIPTOR
                or int.from_bytes(self.machine.read(0x03168244,4),'little')!=1):
            self._fail('native channel1 descriptor/handle/active owner')
        pin_values = (0x8003,) if cleanup else (3,)
        if restoring and self.phase=='error' and self.error_observed and not self.rx_tokens:
            # Original cleanup changes the pin before clearing descriptor[0].
            # A snapshot in that short native interval is legitimate.
            pin_values=(3,0x8003)
        if self.machine.board.configuration.get(0x06002024)!=0x8A6A or self.machine.board.configuration.get(0x060080AC) not in pin_values:
            self._fail('original native pin selection/cleanup configuration')
        return frame,record,request

    def _context(self,address,width,operation):
        context=self.machine.context();pc=context['pc']
        sites=READ_SITES if operation=='read' else WRITE_SITES
        cleanup=pc==0x163EE
        if (address not in sites or pc not in sites[address] or width!=(1 if address==BASE+0x14 else 2)
                or context['state']!='Thumb' or context['mode']!=0x13
                or context['lr']!=(0x163E7 if cleanup else 0x16327)):
            self._fail(f'unsupported original access {address:#x} width={width}')
        self._code();self._lease()
        sp=context['sp']
        if self.owner is not None and self.owner['sp']!=sp:self._fail('foreign active native stack')
        frame,record,request=self._frame(sp,cleanup=cleanup,advancing=pc==0x16344)
        if (self.machine.cpu.reg(4)!=DESCRIPTOR or self.machine.cpu.reg(7)!=1
                or self.machine.cpu.reg(6)!=(BASE if pc in (0x163DA,0x163EE) else 1)
                or self.machine.cpu.reg(5)!=(sp+CONTRACTS[request]['buffer']+1 if pc==0x16344 else 0 if pc==0x1635E
                                             else 1 if pc in (0x163BE,0x163DA,0x163EE) else DESCRIPTOR)
                or (self.machine.board.interrupts.depth!=0 if pc in (0x16394,0x1639A)
                    else self.machine.board.interrupts.depth<=0)):
            self._fail('native query descriptor/count registers')
        if pc in (0x16394,0x1639A,0x163BE,0x163DA,0x163EE) and not 1<=int.from_bytes(record[0x24:0x28],'little')<=0x8000:
            self._fail('native timeout count already exhausted or unproved')
        return context,frame,record,request

    def read(self,address,width):
        context,_,_,_=self._context(address,width,'read');pc=context['pc']
        if self.phase=='idle':self._fail('read without an owned query attempt')
        if address==BASE+4:
            if pc==0x16394 and self.phase=='error':self.error_observed=True
            return (0x800 if self.phase=='error' else 0)|len(self.rx_tokens)
        if pc==0x16330:
            if self.phase!='queue' or self.tx_bytes or self.rx_tokens:self._fail('unproved pre-transfer discard')
            return 0  # Immediately overwritten by status; not a peer response.
        if (self.phase!='error' or not self.error_observed or self.rx_tokens!=[None]):
            self._fail('only the single completed TX token can be discarded')
        self.rx_tokens.clear();self.history[-1]['discarded']=True
        return 0  # Original163BE discards this byte; no RX payload is supplied.

    def write(self,address,width,value):
        context,frame,record,request=self._context(address,width,'write');pc=context['pc']
        if type(value) is not int or not 0<=value<=0xFFFF:self._fail('original halfword value')
        if pc==0x1632A:
            if value!=0 or self.machine.cpu.reg(0)!=0 or self.phase!='idle':self._fail('overlapping/unproved query command')
            sp=context['sp']
            c=CONTRACTS[request]
            self.owner=dict(sp=sp,request=request,buffer=sp+c['buffer'],output=sp+c['output'],
                reply_before=frame[c['buffer']+1],predecessor=self._f0_predecessor(sp) if request==0xF0 else None)
            self.phase='queue';return
        if pc in (0x16344,0x1635E):
            expected=request if pc==0x16344 else 0
            if (self.phase!='queue' or value!=expected or self.tx_bytes!=([] if pc==0x16344 else [request])
                    or self.machine.cpu.reg(3 if pc==0x16344 else 5)!=value):
                self._fail('unproved query request/dummy byte ownership')
            self.tx_bytes.append(value);return
        if pc==0x16378:
            if (value!=1 or self.phase!='queue' or self.tx_bytes!=[request,0]
                    or self.machine.cpu.reg(3)!=1
                    or int.from_bytes(record[0x28:0x2C],'little')!=2):
                self._fail('start requires exact query TX1/RX1 queued attempt')
            self.attempt_count+=1
            self.pending=dict(remaining_ticks=ERROR_TICKS,started_ticks=self.transport.elapsed_ticks,started_epoch=self.transport.epochs)
            self.phase='busy';return
        if (value!=0x200 or self.machine.cpu.reg(0)!=0x200 or self.phase!='error' or not self.error_observed or self.rx_tokens
                or not self.history[-1]['discarded']):
            self._fail('cleanup requires causal error observation and native TX discard')
        self.history[-1].update(cleanup_ticks=self.transport.elapsed_ticks,cleanup_epoch=self.transport.epochs)
        self.cleanup_count+=1
        self.phase='idle';self.owner=None;self.tx_bytes=[];self.pending=None;self.error_observed=False

    def advance(self,ticks):
        if type(ticks) is not int or ticks<0:raise ValueError('OT756 query error ticks must be nonnegative integers')
        if not ticks or self.pending is None:return
        if (self.phase!='busy' or type(self.owner) is not dict
                or self.tx_bytes!=[self.owner.get('request'),0] or self.rx_tokens
                or self.error_observed):
            self._fail('pending native query queue ownership changed')
        self._code();self._lease();self._frame(self.owner['sp'])
        self.pending['remaining_ticks']=max(0,self.pending['remaining_ticks']-ticks)
        if self.pending['remaining_ticks']:return
        self.history.append(dict(sp=self.owner['sp'],request=self.owner['request'],queued=2,discarded=False,
            started_ticks=self.pending['started_ticks'],started_epoch=self.pending['started_epoch'],
            error_ticks=self.transport.elapsed_ticks,error_epoch=self.transport.epochs,
            cleanup_ticks=None,cleanup_epoch=None,predecessor=self.owner['predecessor']))
        self.pending=None;self.phase='error';self.rx_tokens=[None];self.error_count+=1
        self.machine.trace('serial_fifo','virtual_query_unavailable',policy=POLICY,sp=self.owner['sp'],request=self.owner['request'],
                           elapsed_ticks=self.transport.elapsed_ticks,epochs=self.transport.epochs)

    def validate_state(self):
        fields={'machine','transport','firmware','phase','owner','tx_bytes','rx_tokens','pending',
                'error_observed','attempt_count','error_count','cleanup_count','history'}
        if not hasattr(self,'firmware'):self.firmware=None
        if set(vars(self))!=fields:raise ValueError('Invalid OT756 E0 serial error fields')
        integer=lambda value:type(value) is int and value>=0
        if (self.phase not in ('idle','queue','busy','error') or type(self.error_observed) is not bool
                or type(self.tx_bytes) is not list or self.tx_bytes not in ([],[0xE0],[0xE0,0],[0xF0],[0xF0,0])
                or any(type(value) is not int for value in self.tx_bytes)
                or type(self.rx_tokens) is not list or self.rx_tokens not in ([],[None])
                or any(not integer(getattr(self,key)) for key in ('attempt_count','error_count','cleanup_count'))
                or self.attempt_count!=self.error_count+(self.phase=='busy')
                or self.error_count!=self.cleanup_count+(self.phase=='error')
                or (self.pending is not None)!=(self.phase=='busy')
                or self.error_observed and self.phase!='error'
                or self.phase!='error' and self.rx_tokens
                or self.phase in ('busy','error') and len(self.tx_bytes)!=2
                or self.phase=='idle' and (self.owner is not None or self.tx_bytes or self.pending is not None)):
            raise ValueError('Invalid OT756 E0 serial error phase/counters/queues')
        if self.active:
            if (type(self.owner) is not dict or set(self.owner)!={'sp','request','buffer','output','reply_before','predecessor'}
                    or type(self.owner['request']) is not int or self.owner['request'] not in CONTRACTS
                    or not integer(self.owner['sp']) or not self._ram(self.owner['sp'],CONTRACTS[self.owner['request']]['size'])
                    or type(self.owner['buffer']) is not int or type(self.owner['output']) is not int
                    or self.owner['buffer']!=self.owner['sp']+CONTRACTS[self.owner['request']]['buffer']
                    or self.owner['output']!=self.owner['sp']+CONTRACTS[self.owner['request']]['output']
                    or self.owner['request']==0xE0 and self.owner['predecessor'] is not None
                    or self.tx_bytes and self.tx_bytes[0]!=self.owner['request']
                    or type(self.owner['reply_before']) is not int or not 0<=self.owner['reply_before']<=255):
                raise ValueError('Invalid OT756 E0 serial error owner')
            try:
                self._code();self._lease()
                retired=int.from_bytes(self.machine.read(DESCRIPTOR,4),'little')==0
                if retired and not (self.phase=='error' and self.error_observed and not self.rx_tokens):
                    self._fail('native descriptor retired before completed error/drain')
                context=self.machine.context()
                advancing=(self.phase=='queue' and not self.tx_bytes
                    and context['pc'] in (0x16342,0x16344) and context['state']=='Thumb' and context['mode']==0x13
                    and context['sp']==self.owner['sp'] and context['lr']==0x16327
                    and self.machine.board.interrupts.depth>0
                    and self.machine.cpu.reg(4)==DESCRIPTOR and self.machine.cpu.reg(5)==self.owner['buffer']+1
                    and self.machine.cpu.reg(6)==self.machine.cpu.reg(7)==1
                    and self.machine.cpu.reg(3)==(self.owner['buffer'] if context['pc']==0x16342 else self.owner['request']))
                self._frame(self.owner['sp'],cleanup=retired,restoring=True,advancing=advancing)
            except Trap as error:raise ValueError('Invalid OT756 E0 serial error native ownership') from error
        if self.pending is not None:
            p=self.pending
            if (type(p) is not dict or set(p)!={'remaining_ticks','started_ticks','started_epoch'}
                    or type(p['remaining_ticks']) is not int or p['remaining_ticks']!=ERROR_TICKS
                    or type(p['started_ticks']) is not int or p['started_ticks']!=self.transport.elapsed_ticks
                    or type(p['started_epoch']) is not int or p['started_epoch']!=self.transport.epochs):
                raise ValueError('Invalid OT756 E0 serial error pending epoch')
        if not isinstance(self.history,deque) or self.history.maxlen!=32 or len(self.history)!=min(self.error_count,32):
            raise ValueError('Invalid OT756 E0 serial error history')
        previous=-1
        previous_cleanup_ticks=previous_cleanup_epoch=0
        for index,h in enumerate(self.history):
            if (type(h) is not dict or set(h)!=HISTORY_FIELDS
                    or type(h['request']) is not int or h['request'] not in CONTRACTS or type(h['queued']) is not int or h['queued']!=2
                    or type(h['discarded']) is not bool or not integer(h['sp']) or h['sp']&3
                    or not self._ram(h['sp'],CONTRACTS[h['request']]['size']) or any(not integer(h[k]) for k in ('started_ticks','started_epoch','error_ticks','error_epoch'))
                    or not h['started_ticks']<h['error_ticks']<=self.transport.elapsed_ticks
                    or not previous<h['error_epoch']<=self.transport.epochs or h['started_epoch']>=h['error_epoch']
                    or h['started_epoch']>h['started_ticks'] or h['error_epoch']>h['error_ticks']
                    or h['started_ticks']<previous_cleanup_ticks or h['started_epoch']<previous_cleanup_epoch):
                raise ValueError('Invalid OT756 E0 serial error history record')
            if h['request']==0xE0:
                if h['predecessor'] is not None:raise ValueError('Invalid OT756 E0 predecessor')
            else:
                try:p=self._predecessor_record(h['predecessor'],h['sp'])
                except Trap as error:raise ValueError('Invalid OT756 F0 history predecessor') from error
                if (p['cleanup_ticks']>h['started_ticks'] or p['cleanup_epoch']>h['started_epoch']
                        or index>0 and self.history[index-1]!=p
                        or index==0 and self.error_count<=32):
                    raise ValueError('Invalid OT756 F0 predecessor chronology/history')
            current=self.phase=='error' and index==len(self.history)-1
            if current:
                if (h['cleanup_ticks'] is not None or h['cleanup_epoch'] is not None
                        or h['sp']!=self.owner['sp'] or h['request']!=self.owner['request']
                        or h['predecessor']!=self.owner['predecessor'] or h['discarded']!=(not self.rx_tokens)
                        or h['discarded'] and not self.error_observed):
                    raise ValueError('Invalid OT756 active E0 error/discard history')
            elif (not h['discarded'] or not integer(h['cleanup_ticks']) or not integer(h['cleanup_epoch'])
                    or not h['error_ticks']<=h['cleanup_ticks']<=self.transport.elapsed_ticks
                    or not h['error_epoch']<=h['cleanup_epoch']<=self.transport.epochs
                    or h['cleanup_epoch']>h['cleanup_ticks']):
                raise ValueError('Invalid OT756 retired E0 serial error history')
            previous=h['error_epoch']
            if not current:previous_cleanup_ticks,previous_cleanup_epoch=h['cleanup_ticks'],h['cleanup_epoch']

    def summary(self):
        return dict(policy=POLICY,phase=self.phase,owner=self.owner,pending=self.pending,
                    queued_bytes=list(self.tx_bytes),discard_tokens=len(self.rx_tokens),
                    error_observed=self.error_observed,attempt_count=self.attempt_count,
                    error_count=self.error_count,cleanup_count=self.cleanup_count,history=list(self.history),
                    coverage='virtual delayed initial E0/F0 transport errors; no peer response, RX payload or IRQ')
