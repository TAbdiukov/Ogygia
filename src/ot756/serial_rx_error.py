"""Finite original platform queries with virtual errors and no RX payload."""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-finite-startup-and-owned-native-query-error-v7'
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
              (0x03B47CF0,0x8C), (0x03B48E6C,4),
              (0x03B4AB92,0x24), (0x03B39578,0x52),
              (0x03B4A89E,0x26), (0x03B4AAF8,0x26),
              (0x16410,0x114), (0x03BB9050,0x1C), (0x03BB90B8,4),
              (0x03B4A57C,0x20), (0x03B6B03C,0x10),
              (0x03B4AA34,4), (0x03B4AA44,4), (0x03B4AC40,4), (0x03B4AC4C,4),
              (0x03B4A538,0x2A), (0x03B4A670,0x1C), (0x03BB9358,0x34),
              (0x03B4ABE6,0x3C), (0x03B395FA,0x38), (0x03B39670,0x10),
              (0x03B4AC84,0x148), (0x03B4AFA8,0x14),
              (0x03B41522,0xDE), (0x03B4172C,0xC),
              (0x03B3EA90,0x2C), (0x03B3EE4C,8), (0x03B86350,0x28),
              (0x03B4010E,0x74), (0x03B40254,0x30))
CONTRACTS = {0xE0: dict(buffer=0x40,output=0x88,size=0xA0,caller=0x03B4A5B3),
             0xF0: dict(buffer=0x38,output=0x50,size=0xC0,caller=0x03B4A5EB)}
HISTORY_FIELDS = {'sp','request','queued','discarded','started_ticks','started_epoch',
                  'error_ticks','error_epoch','cleanup_ticks','cleanup_epoch','predecessor'}
EA_FIELDS = {'route','ordinal','platform_sp','tx_proof'}
QUEUED_ROUTE = 'ea-queued-api'
EA_ROUTES = ('ea-loop','ea-later-first','ea-later-second')
QUEUED_FIELDS = {'route','job_index','tx_proof','queued_ring','flag_before','api_caller','result_pointer'}
API_CALLERS = {0x03B3EA9D:2, 0x03B4011D:0}
TAIL_ROUTES,TAIL_FIELDS=('task1008-e0-first','task1008-e0-second'),{'route','tail_index','tcb'}
TAIL_STACK,TAIL_SIZE,TAIL_ENTRY=0x0314C524,0x3E8,0x03B476DD
TAIL_SP=TAIL_STACK+TAIL_SIZE-0xC0
CODE_SPANS+=((0x03B499EC,0x32),(0x03B4A24A,0x30),(0x03B4A822,0x28),
             (0x03B476DC,0xC4),(0x03B8492C,0x10))
RING_HEADER, RING_ENTRIES = 0x03168308, 0x03168268
TX_FIELDS = {'data','count','source','sp','started_epoch','started_ticks',
             'completed_epoch','completed_ticks','cleanup_epoch','cleanup_ticks'}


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
        self.queued_history = deque(maxlen=32)
        self.queued_first = None

    @property
    def active(self):
        return self.phase != 'idle'

    def owns_site(self, address):
        # An unknown instruction inside this copied service must still fail in
        # this endpoint instead of falling through to the transmit-only policy.
        return address in (BASE,BASE+4,BASE+8,BASE+0x14) and 0x162D8 <= self.machine.context()['pc'] < 0x16410

    def _fail(self, reason):
        raise Trap(f'OT756 E0/F0/EA serial error: {reason}; {self.machine.context()}')

    @staticmethod
    def _contract(request, route=None):
        if type(request) is not int:return None
        if request in CONTRACTS:
            if request==0xE0 and route in TAIL_ROUTES:
                return dict(buffer=0x40,output=0x50,size=0xC0-0x10*TAIL_ROUTES.index(route),caller=0x03B4A5B3)
            return CONTRACTS[request]
        if request == 0xEA and route in EA_ROUTES+(QUEUED_ROUTE,):
            return dict(buffer=0x40, output=0x54 if route=='ea-loop' else 0x50,
                        size=0x9A if route==QUEUED_ROUTE else 0xC8 if route=='ea-loop' else 0xB8,
                        caller=0x03B4A5B3)
        return None

    @staticmethod
    def _platform_delta(route):
        return 0x78 if route=='ea-loop' else 0x68

    def _ring_record(self, proof):
        fields={'head','tail','callback','control','full','busy'}
        if (type(proof) is not dict or set(proof)!=fields
                or any(type(proof[k]) is not int for k in fields)
                or not 0<=proof['head']<20 or not 0<=proof['tail']<20
                or proof['head']!=(proof['tail']+1)%20 or proof['full']!=0 or proof['busy']!=1
                or proof['callback']!=0x03B4AC85 or proof['control'] not in API_CALLERS.values()):
            self._fail('single native queued operation ownership')
        return proof

    def _live_ring(self):
        if not self._ram(RING_HEADER,10):self._fail('native ring header outside ordinary RAM')
        header=self.machine.read(RING_HEADER,10)
        head,tail=int.from_bytes(header[:4],'little'),int.from_bytes(header[4:8],'little')
        if not 0<=head<20 or not 0<=tail<20:self._fail('native ring index outside twenty entries')
        address=RING_ENTRIES+8*tail
        if not self._ram(address,5):self._fail('native ring entry outside ordinary RAM')
        entry=self.machine.read(address,5)
        return self._ring_record(dict(head=head,tail=tail,callback=int.from_bytes(entry[:4],'little'),
                                      control=entry[4],full=header[8],busy=header[9]))

    def _position(self, index):
        if (any(type(v) is not int for v in (index,self.attempt_count,self.error_count,self.cleanup_count))
                or not 0<=index<14 or self.cleanup_count!=index
                or self.attempt_count!=index+(self.phase in ('busy','error'))
                or self.error_count!=index+(self.phase=='error')
                or len(self.history)!=self.error_count):
            self._fail('only the finite initial E0/F0/twelve-EA sequence is supported')

    def _tx_proof(self, proof, stack_sp, *, later, after, before, retired=None, queued_control=None, single=True):
        # Legacy queries bind the platform SP; a queued job binds its own RX
        # SP and its native table-selected control, independent of callers.
        queued=queued_control is not None
        integer=lambda value:type(value) is int and value>=0
        if (type(proof) is not dict or set(proof)!={'transfer_count','record'}
                or not integer(proof['transfer_count']) or not 0<proof['transfer_count']<=self.transport.transfer_count):
            self._fail('missing typed intervening native TX proof')
        record=proof['record']
        if (type(record) is not dict or set(record)!=TX_FIELDS
                or any(not integer(record[k]) for k in TX_FIELDS-{'data'})
                or type(record['data']) is not list or any(type(v) is not int for v in record['data'])
                or record['data']!=([0xCE,0xF0|queued_control] if queued else [0xCE,0xE0] if later else [0xC6,0x1C])
                or record['count']!=2 or record['source']!=(0x0315F57B if later or queued else 0x0315F577)
                or record['sp']!=stack_sp-(0x10 if queued else 0x58) or not self._ram(record['sp'],0x30)
                or not after['cleanup_ticks']<=record['started_ticks']<record['completed_ticks']<=record['cleanup_ticks']<=before[0]
                or not after['cleanup_epoch']<=record['started_epoch']<record['completed_epoch']<=record['cleanup_epoch']<=before[1]
                or any(record[k+'epoch']>record[k+'ticks'] for k in ('started_','completed_','cleanup_'))):
            detail={k:record.get(k) for k in ('source','sp','count','started_ticks','completed_ticks',
                    'cleanup_ticks','started_epoch','completed_epoch','cleanup_epoch')} if type(record) is dict else {}
            source=detail.get('source')
            detail['current_packet']=(self.machine.read(source,2).hex()
                                      if type(source) is int and self._ram(source,2) else None)
            detail['record_packet']=(bytes(record['data']).hex() if type(record) is dict
                and type(record.get('data')) is list and len(record['data'])==2
                and all(type(v) is int and 0<=v<=255 for v in record['data']) else None)
            self._fail(f'intervening original TX packet/frame/completion/cleanup chronology; '
                       f'EA route={"queued" if queued else "later" if later else "loop"}, owner_sp={stack_sp:#x}, TX={detail}')
        index=proof['transfer_count']-(self.transport.transfer_count-len(self.transport.history))-1
        if index<0 and retired is not None and self.transport.history:
            # Only an already retired EA event may use its independently
            # captured typed copy after the bounded TX journal evicts it.
            # Active admission always uses the strict retained-record branch.
            oldest=self.transport.history[0]
            if (len(retired)!=2 or any(not integer(v) for v in retired)
                    or not record['cleanup_ticks']<=retired[0]<=oldest['started_ticks']
                    or not record['cleanup_epoch']<=retired[1]<=oldest['started_epoch']):
                self._fail('aged completed TX/EA proof is newer than retained transport history')
            return record
        if not 0<=index<len(self.transport.history) or self.transport.history[index]!=record:
            self._fail('intervening native TX proof is absent from retained transport history')
        if single and any(r['started_epoch']>=after['cleanup_epoch'] or r['completed_epoch']>after['cleanup_epoch']
               for r in list(self.transport.history)[:index]):
            self._fail('more than one TX intervened after the native query predecessor')
        return record

    def _ea_lineage(self, sp, route, ordinal):
        self._position(2+ordinal)
        if self.owner is not None and (type(self.owner) is not dict
                or not EA_FIELDS<=set(self.owner) or type(self.owner['ordinal']) is not int
                or type(self.owner['platform_sp']) is not int):
            self._fail('invalid active EA family metadata')
        try:self._validate_history()
        except ValueError as error:self._fail(f'invalid finite query prefix: {error}')
        platform_sp=sp+self._platform_delta(route)
        if (len(self.history)<2 or self.history[0]['sp']!=platform_sp-0x50
                or self.history[1]['sp']!=platform_sp-0x70):
            self._fail('EA requires the same completed E0/F0 platform frame')
        if ordinal in (0,10):
            proof=(self.owner['tx_proof'] if self.owner is not None else
                   dict(transfer_count=self.transport.transfer_count,
                        record=deepcopy(self.transport.history[-1]) if self.transport.history else None))
        else:
            proof=self.history[2 if ordinal<10 else 12]['tx_proof']
        after=self.history[1 if ordinal<10 else 11]
        record=self._tx_proof(proof,platform_sp,later=ordinal>=10,after=after,
                              before=(self.transport.elapsed_ticks,self.transport.epochs))
        if (proof['transfer_count']!=self.transport.transfer_count
                or not self.transport.history or self.transport.history[-1]!=record
                or self.machine.read(record['source'],2)!=bytes(record['data'])):
            self._fail('extra or changed native TX between exact EA callers')
        if ordinal>=10:
            previous=self.history[2]['tx_proof']
            if (proof['transfer_count']!=previous['transfer_count']+1
                    or len(self.transport.history)<2 or self.transport.history[-2]!=previous['record']):
                self._fail('later EA requires exactly one specific intervening original transmit')
        if self.owner is not None and (self.owner['route']!=route or self.owner['ordinal']!=ordinal
                or self.owner['platform_sp']!=platform_sp or self.owner['tx_proof']!=proof):
            self._fail('active EA family/ordinal/platform/TX ownership changed')
        return platform_sp,deepcopy(proof)

    def _queued_extent(self, sp):
        # The two admitted callers pass their own SP as the result pointer.
        # The result's two bytes follow the API frame; the flag is its local
        # byte at +80. Neither may alias the controller's native ownership RAM.
        return (type(sp) is int and sp&3==0 and self._ram(sp,0x9A)
                and not any(sp<end and start<sp+0x9A for start,end in
                            ((0x03168244,DESCRIPTOR+0x2C),(0x0315F570,0x0315F580))))

    def _api_callsite(self, caller):
        if type(caller) is not int or caller not in API_CALLERS:
            self._fail('unsupported original native query API caller')
        address=(caller&~1)-4
        code=self.machine.read(address,4)
        first,second=int.from_bytes(code[:2],'little'),int.from_bytes(code[2:],'little')
        delta=((first&0x7FF)<<12)|((second&0x7FF)<<1)
        if delta&0x400000:delta-=0x800000
        if (first&0xF800!=0xF000 or second&0xF800!=0xF800
                or (address+4+delta)&0xFFFFFFFF!=0x03B41522):
            self._fail('original Thumb BL must call the guarded native query API')

    def _queued_lineage(self, sp, caller, ring):
        if any(type(v) is not int for v in (self.attempt_count,self.error_count,self.cleanup_count)):
            self._fail('invalid native query counters')
        index=self.cleanup_count-14
        if (index<0 or self.attempt_count!=14+index+(self.phase in ('busy','error'))
                or self.error_count!=14+index+(self.phase=='error') or len(self.history)!=14):
            self._fail('queued API requires the completed finite initial fourteen-query prefix')
        try:self._validate_history()
        except ValueError as error:self._fail(f'invalid native query lineage: {error}')
        if ring['control']!=API_CALLERS[caller]:
            self._fail('native immediate API selector/table control ownership')
        previous=(next((h for h in reversed(self.queued_history) if h.get('job_index')==index-1),None)
                  if index else self.history[13])
        if previous is None:self._fail('missing immediately preceding retired queued transport lease')
        if not index and (caller!=0x03B3EA9D or sp+0xC0!=self.history[0]['sp']+0x50):
            self._fail('first queued API requires the original supported platform lineage')
        proof=(self.owner['tx_proof'] if self.owner is not None else
               dict(transfer_count=self.transport.transfer_count,
                    record=deepcopy(self.transport.history[-1]) if self.transport.history else None))
        record=self._tx_proof(proof,sp,later=True,after=previous,
            before=(self.transport.elapsed_ticks,self.transport.epochs),
            queued_control=ring['control'],single=not index)
        if (proof['transfer_count']!=self.transport.transfer_count
                or not self.transport.history or self.transport.history[-1]!=record
                or self.machine.read(record['source'],2)!=bytes([0xCE,0xE0|ring['control']])):
            self._fail('native queued API requires its latest completed TX and original packet restore')
        old_proof=previous['tx_proof']
        if (proof['transfer_count']<=old_proof['transfer_count']
                or not index and (proof['transfer_count']!=old_proof['transfer_count']+1
                    or len(self.transport.history)<2 or self.transport.history[-2]!=old_proof['record'])):
            self._fail('finite native job ownership requires a new consumed original TX proof')
        if self.owner is not None and (self.owner.get('route')!=QUEUED_ROUTE
                or self.owner.get('job_index')!=index or self.owner.get('api_caller')!=caller
                or self.owner.get('result_pointer')!=sp+0x98 or self.owner.get('tx_proof')!=proof):
            self._fail('active native query API job/caller/TX ownership changed')
        return index,deepcopy(proof)

    def _events(self):
        return self.queued_history if self.owner is not None and self.owner.get('route') in (QUEUED_ROUTE,*TAIL_ROUTES) else self.history

    def _tail_scope(self,sp,route,*,access=False):
        m=self.machine;u32=m.u32
        ordinal=TAIL_ROUTES.index(route)
        if sp!=TAIL_SP+0x10*ordinal or not self._ram(TAIL_STACK,TAIL_SIZE):self._fail('finite task1008 E0 stack extent')
        tcb=self.owner['tcb'] if self.owner is not None and self.owner.get('route') in TAIL_ROUTES else u32(0x2D30)
        returns=((0x4C,0x03B499F7),(0x5C,0x03B4A251),(0x6C,0x03B47757),(0xB4,0x03B80EF3)) if not ordinal else (
                 (0x4C,0x03B4A261),(0x5C,0x03B47757),(0xA4,0x03B80EF3))
        if (not self._ram(0x660,12) or not self._ram(0x2D30,8)
                or (u32(0x660),u32(0x664),u32(0x668))!=(0x1A3C,50,0x40)
                or type(tcb) is not int or not 0x1A3C<=tcb<0x26BC or (tcb-0x1A3C)%0x40
                or not self._ram(tcb,0x40) or u32(tcb+0x18)!=TAIL_STACK
                or u32(tcb+0x1C)!=TAIL_SIZE or u32(TAIL_STACK)!=TAIL_ENTRY
                or any(u32(sp+o)!=v for o,v in returns)):
            self._fail('native task1008 E0 profile/sparse initialized caller ownership')
        if access and (u32(0x2D30)!=tcb or m.cpu.reg(10)!=TAIL_STACK or m.read(0x2D35,1)!=b'\0'):
            self._fail('task1008 E0 access must be in its ordinary current task')
        return tcb

    def _tail_lineage(self,sp,route):
        ordinal=TAIL_ROUTES.index(route);baseline=16+ordinal;tcb=self._tail_scope(sp,route)
        if self.owner is not None and (self.owner.get('route')!=route
                or type(self.owner.get('tail_index')) is not int or self.owner['tail_index']!=ordinal):
            self._fail('active task1008 E0 route/ordinal changed')
        if ((self.attempt_count,self.error_count,self.cleanup_count)!=(
                baseline+(self.phase in ('busy','error')),baseline+(self.phase=='error'),baseline)
                or len(self.history)!=14 or len(self.queued_history)!=2+ordinal+(self.phase=='error')):
            self._fail('only two ordered task1008 E0 after exact fourteen plus two retired queries')
        try:self._validate_history()
        except ValueError as error:self._fail('invalid completed prefix before task1008 E0: '+str(error))
        previous=self.queued_history[1+ordinal]
        if (previous.get('route')!=(TAIL_ROUTES[0] if ordinal else QUEUED_ROUTE)
                or previous.get('tail_index' if ordinal else 'job_index')!=(0 if ordinal else 1)
                or previous.get('cleanup_epoch') is None):
            self._fail('task1008 E0 requires its exact completed predecessor')
        return tcb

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
        if (type(sp) is not int or sp&3 or not self._ram(sp,0x50)
                or not self._ram(DESCRIPTOR,0x2C)):
            self._fail('bounded native query frame/descriptor')
        if sp in (TAIL_SP,TAIL_SP+0x10):
            head=bytearray(0x50)
            for offset in (0x34,0x3C,0x44,0x4C):head[offset:offset+4]=self.machine.read(sp+offset,4)
        else:head=self.machine.read(sp,0x50)
        word_head=lambda offset:int.from_bytes(head[offset:offset+4],'little')
        caller=word_head(0x34)
        route=ordinal=None
        if caller==0x03B4A5B3 and word_head(0x3C)==0x03B4ABA5:
            request=0xEA
            consumer=word_head(0x4C)
            if consumer==0x03B39583:
                route='ea-loop';ordinal=10-word_head(0x44)
                if not 0<=ordinal<10:self._fail('native EA loop counter outside its ten attempts')
            elif consumer in (0x03B47D25,0x03B47D2B):
                ordinal=10+(consumer==0x03B47D2B)
                route=EA_ROUTES[1+(consumer==0x03B47D2B)]
            elif consumer==0x03B4AD7F:
                route=QUEUED_ROUTE
            else:self._fail('unsupported EA consumer return')
        else:
            request=next((key for key,c in CONTRACTS.items() if c['caller']==caller),None)
            if request==0xE0:
                route=next((r for i,r in enumerate(TAIL_ROUTES)
                    if (word_head(0x3C),word_head(0x4C))==((0x03B4A905,0x03B499F7) if i==0 else (0x03B4A835,0x03B4A261))),None)
        if request is None:self._fail('unsupported original count-wrapper return')
        c=self._contract(request,route)
        if not self._ram(sp,c['size']):self._fail('complete native query caller frame extent')
        if route in TAIL_ROUTES:
            # The second wrapper does not initialize its caller's output on
            # failure. Do not read that byte or normalize it into a fake value.
            frame=bytearray(c['size'])
            for offset in (0xC,0x10,0x14,0x18,0x1C,0x20,0x34,0x38,0x3C,0x4C):
                frame[offset:offset+4]=self.machine.read(sp+offset,4)
            # The dummy TX is literal0 and error discards RX. Reply scratch
            # +41 is neither initialized nor consumed in this negative path.
            frame[0x40:0x41]=self.machine.read(sp+0x40,1)
            if route==TAIL_ROUTES[0]:frame[0x50:0x51]=self.machine.read(sp+0x50,1)
        else:frame=self.machine.read(sp,c['size'])
        word=lambda offset:int.from_bytes(frame[offset:offset+4],'little')
        pointer = sp+c['buffer']+bool(advancing or self.tx_bytes)
        if (word(0x14)!=1 or word(0x18)!=pointer or word(0x1C)!=1 or word(0x20)!=1
                or word(0xC)!=1 or word(0x10)!=1 or frame[c['buffer']]!=request):
            self._fail('original platform query caller/frame/buffer ownership')
        if request==0xE0:
            if route in TAIL_ROUTES:self._tail_lineage(sp,route)
            else:self._position(0)
            if (word(0x3C)!=(0x03B4A835 if route==TAIL_ROUTES[1] else 0x03B4A905)
                    or word(0x4C)!=(0x03B499F7 if route==TAIL_ROUTES[0] else 0x03B4A261 if route==TAIL_ROUTES[1] else 0x03B48D11)
                    or word(0x38)!=sp+c['output'] or route!=TAIL_ROUTES[1] and frame[c['output']]!=0):
                self._fail('original platform E0 caller/frame/output ownership')
        elif request==0xF0:
            if (word(0x24)!=sp+0x50 or word(0x44)!=0x03B4A661 or word(0x4C)!=0x03B395D3
                    or word(0x54)!=0x03B47CFB or word(0x58)!=0x12 or word(0x6C)!=0x03B48D33
                    or word(0x50)!=0 or frame[0xA8]!=0):
                self._fail('original initial F0 caller/native zero output/shared platform frame')
            self._f0_predecessor(sp)
        else:
            if word(0x24)!=1 or word(0x38)!=sp+c['output']:
                self._fail('original EA count/output-pointer ownership')
            if route=='ea-loop':
                if (word(0x54)!=0x0315F460 or word(0x5C)!=0x03B47D19
                        or word(0x60)!=0x12 or word(0x74)!=0x03B48D33 or frame[0xB0]!=0):
                    self._fail('native EA loop preserved output/shared platform frame')
            elif route==QUEUED_ROUTE:
                if (not self._queued_extent(sp) or word(0x28)!=sp+0x80 or word(0x2C)!=sp+0x98
                        or word(0x40)!=0x03B4ACEA or word(0x44)!=0x7FF
                        or word(0x50)!=0x03B4AC85 or word(0x54)!=sp+0x98
                        or word(0x64)!=0x03B415FF or word(0x94) not in API_CALLERS
                        or int.from_bytes(frame[0x98:0x9A],'little')!=0x3FF):
                    self._fail('native bounded query API poll/output/frame')
                self._api_callsite(word(0x94))
                ring=self._live_ring()
                if self.owner is not None and (self.owner.get('queued_ring')!=ring
                        or type(self.owner.get('flag_before')) is not int
                        or not 0<=self.owner['flag_before']<=255 or frame[0x80]!=self.owner['flag_before']):
                    self._fail('active native queued operation/unchanged flag output ownership')
            elif (word(0x44)!=1 or word(0x50)!=0x12
                    or word(0x64)!=0x03B48D33 or frame[0xA0]!=0):
                self._fail('native later EA preserved output/shared platform frame')
            if route==QUEUED_ROUTE:self._queued_lineage(sp,word(0x94),ring)
            else:self._ea_lineage(sp,route,ordinal)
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
        return frame,record,request,route,ordinal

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
        frame,record,request,route,ordinal=self._frame(sp,cleanup=cleanup,advancing=pc==0x16344)
        c=self._contract(request,route)
        if route in TAIL_ROUTES:self._tail_scope(sp,route,access=True)
        if (self.machine.cpu.reg(4)!=DESCRIPTOR or self.machine.cpu.reg(7)!=1
                or self.machine.cpu.reg(6)!=(BASE if pc in (0x163DA,0x163EE) else 1)
                or self.machine.cpu.reg(5)!=(sp+c['buffer']+1 if pc==0x16344 else 0 if pc==0x1635E
                                             else 1 if pc in (0x163BE,0x163DA,0x163EE) else DESCRIPTOR)
                or (self.machine.board.interrupts.depth!=0 if pc in (0x16394,0x1639A)
                    else self.machine.board.interrupts.depth<=0)):
            self._fail('native query descriptor/count registers')
        if pc in (0x16394,0x1639A,0x163BE,0x163DA,0x163EE) and not 1<=int.from_bytes(record[0x24:0x28],'little')<=0x8000:
            self._fail('native timeout count already exhausted or unproved')
        return context,frame,record,request,route,ordinal

    def read(self,address,width):
        context,*_=self._context(address,width,'read');pc=context['pc']
        if self.phase=='idle':self._fail('read without an owned query attempt')
        if address==BASE+4:
            if pc==0x16394 and self.phase=='error':self.error_observed=True
            return (0x800 if self.phase=='error' else 0)|len(self.rx_tokens)
        if pc==0x16330:
            if self.phase!='queue' or self.tx_bytes or self.rx_tokens:self._fail('unproved pre-transfer discard')
            return 0  # Immediately overwritten by status; not a peer response.
        if (self.phase!='error' or not self.error_observed or self.rx_tokens!=[None]):
            self._fail('only the single completed TX token can be discarded')
        self.rx_tokens.clear();self._events()[-1]['discarded']=True
        return 0  # Original163BE discards this byte; no RX payload is supplied.

    def write(self,address,width,value):
        context,frame,record,request,route,ordinal=self._context(address,width,'write');pc=context['pc']
        if type(value) is not int or not 0<=value<=0xFFFF:self._fail('original halfword value')
        if pc==0x1632A:
            if value!=0 or self.machine.cpu.reg(0)!=0 or self.phase!='idle':self._fail('overlapping/unproved query command')
            sp=context['sp']
            c=self._contract(request,route)
            if request==0xEA:
                if route==QUEUED_ROUTE:
                    caller=int.from_bytes(frame[0x94:0x98],'little')
                    ring=self._live_ring()
                    job_index,proof=self._queued_lineage(sp,caller,ring)
                else:platform_sp,proof=self._ea_lineage(sp,route,ordinal)
            self.owner=dict(sp=sp,request=request,buffer=sp+c['buffer'],output=sp+c['output'],
                reply_before=frame[c['buffer']+1],predecessor=self._f0_predecessor(sp) if request==0xF0 else None)
            if request==0xEA:
                if route==QUEUED_ROUTE:
                    self.owner.update(route=route,job_index=job_index,api_caller=caller,result_pointer=sp+0x98,
                        tx_proof=proof,queued_ring=deepcopy(ring),flag_before=frame[0x80])
                else:self.owner.update(route=route,ordinal=ordinal,platform_sp=platform_sp,tx_proof=proof)
            if route in TAIL_ROUTES:self.owner.update(route=route,tail_index=TAIL_ROUTES.index(route),tcb=self._tail_scope(sp,route))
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
                or not self._events()[-1]['discarded']):
            self._fail('cleanup requires causal error observation and native TX discard')
        event=self._events()[-1]
        event.update(cleanup_ticks=self.transport.elapsed_ticks,cleanup_epoch=self.transport.epochs)
        if route==QUEUED_ROUTE and event['job_index']==0:self.queued_first=deepcopy(event)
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
        events=self._events()
        events.append(dict(sp=self.owner['sp'],request=self.owner['request'],queued=2,discarded=False,
            started_ticks=self.pending['started_ticks'],started_epoch=self.pending['started_epoch'],
            error_ticks=self.transport.elapsed_ticks,error_epoch=self.transport.epochs,
            cleanup_ticks=None,cleanup_epoch=None,predecessor=self.owner['predecessor']))
        if self.owner.get('route') in TAIL_ROUTES:events[-1].update({key:deepcopy(self.owner[key]) for key in TAIL_FIELDS})
        if self.owner['request']==0xEA:
            fields=QUEUED_FIELDS if self.owner['route']==QUEUED_ROUTE else EA_FIELDS
            events[-1].update({key:deepcopy(self.owner[key]) for key in fields})
        self.pending=None;self.phase='error';self.rx_tokens=[None];self.error_count+=1
        self.machine.trace('serial_fifo','virtual_query_unavailable',policy=POLICY,sp=self.owner['sp'],request=self.owner['request'],
                           elapsed_ticks=self.transport.elapsed_ticks,epochs=self.transport.epochs)

    def validate_state(self):
        fields={'machine','transport','firmware','phase','owner','tx_bytes','rx_tokens','pending',
                'error_observed','attempt_count','error_count','cleanup_count','history','queued_history','queued_first'}
        if not hasattr(self,'firmware'):self.firmware=None
        if set(vars(self))!=fields:raise ValueError('Invalid OT756 E0 serial error fields')
        integer=lambda value:type(value) is int and value>=0
        if (self.phase not in ('idle','queue','busy','error') or type(self.error_observed) is not bool
                or type(self.tx_bytes) is not list or self.tx_bytes not in ([],[0xE0],[0xE0,0],[0xF0],[0xF0,0],[0xEA],[0xEA,0])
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
            c=self._contract(self.owner.get('request'),self.owner.get('route')) if type(self.owner) is dict else None
            expected_owner={'sp','request','buffer','output','reply_before','predecessor'}
            if type(self.owner) is dict and self.owner.get('route') in TAIL_ROUTES:expected_owner|=TAIL_FIELDS
            if type(self.owner) is dict and self.owner.get('request')==0xEA:
                expected_owner|=QUEUED_FIELDS if self.owner.get('route')==QUEUED_ROUTE else EA_FIELDS
            if (type(self.owner) is not dict or set(self.owner)!=expected_owner
                    or type(self.owner['request']) is not int or c is None
                    or not integer(self.owner['sp']) or not self._ram(self.owner['sp'],c['size'])
                    or type(self.owner['buffer']) is not int or type(self.owner['output']) is not int
                    or self.owner['buffer']!=self.owner['sp']+c['buffer']
                    or self.owner['output']!=self.owner['sp']+c['output']
                    or self.owner['request'] in (0xE0,0xEA) and self.owner['predecessor'] is not None
                    or self.owner['request']==0xEA and self.owner.get('route')!=QUEUED_ROUTE and
                       (type(self.owner['ordinal']) is not int or type(self.owner['platform_sp']) is not int
                        or self.owner['route'] not in EA_ROUTES)
                    or self.owner.get('route')==QUEUED_ROUTE and
                       (not integer(self.owner['job_index']) or type(self.owner['api_caller']) is not int
                        or self.owner['api_caller'] not in API_CALLERS or type(self.owner['result_pointer']) is not int
                        or self.owner['result_pointer']!=self.owner['sp']+0x98)
                    or self.tx_bytes and self.tx_bytes[0]!=self.owner['request']
                    or type(self.owner['reply_before']) is not int or not 0<=self.owner['reply_before']<=255):
                raise ValueError('Invalid OT756 E0 serial error owner')
            try:
                if self.owner.get('route')==QUEUED_ROUTE:
                    self._ring_record(self.owner['queued_ring'])
                    if type(self.owner['flag_before']) is not int or not 0<=self.owner['flag_before']<=255:
                        self._fail('invalid captured queued flag byte')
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
        self._validate_history()

    def _validate_history(self):
        integer=lambda value:type(value) is int and value>=0
        if (not isinstance(self.history,deque) or self.history.maxlen!=32
                or not integer(self.error_count) or len(self.history)!=min(self.error_count,14)):
            raise ValueError('Invalid OT756 E0 serial error history')
        previous=-1
        previous_cleanup_ticks=previous_cleanup_epoch=0
        for index,h in enumerate(self.history):
            expected=0xE0 if index==0 else 0xF0 if index==1 else 0xEA
            c=self._contract(h.get('request'),h.get('route')) if type(h) is dict else None
            expected_fields=HISTORY_FIELDS|(EA_FIELDS if expected==0xEA else set())
            if (type(h) is not dict or set(h)!=expected_fields
                    or type(h['request']) is not int or h['request']!=expected or c is None
                    or type(h['queued']) is not int or h['queued']!=2
                    or type(h['discarded']) is not bool or not integer(h['sp']) or h['sp']&3
                    or not self._ram(h['sp'],c['size']) or any(not integer(h[k]) for k in ('started_ticks','started_epoch','error_ticks','error_epoch'))
                    or not h['started_ticks']<h['error_ticks']<=self.transport.elapsed_ticks
                    or not previous<h['error_epoch']<=self.transport.epochs or h['started_epoch']>=h['error_epoch']
                    or h['started_epoch']>h['started_ticks'] or h['error_epoch']>h['error_ticks']
                    or h['started_ticks']<previous_cleanup_ticks or h['started_epoch']<previous_cleanup_epoch):
                raise ValueError('Invalid OT756 E0 serial error history record')
            if h['request']==0xE0:
                if h['predecessor'] is not None:raise ValueError('Invalid OT756 E0 predecessor')
            elif h['request']==0xF0:
                try:p=self._predecessor_record(h['predecessor'],h['sp'])
                except Trap as error:raise ValueError('Invalid OT756 F0 history predecessor') from error
                if (p['cleanup_ticks']>h['started_ticks'] or p['cleanup_epoch']>h['started_epoch']
                        or index>0 and self.history[index-1]!=p
                        or index==0 and self.error_count<=32):
                    raise ValueError('Invalid OT756 F0 predecessor chronology/history')
            else:
                ordinal=index-2
                route='ea-loop' if ordinal<10 else EA_ROUTES[ordinal-9]
                platform_sp=self.history[0]['sp']+0x50
                if (h['predecessor'] is not None or type(h['ordinal']) is not int or h['ordinal']!=ordinal
                        or h['route']!=route or type(h['platform_sp']) is not int or h['platform_sp']!=platform_sp
                        or h['sp']!=platform_sp-self._platform_delta(route)
                        or self.history[1]['sp']!=platform_sp-0x70):
                    raise ValueError('Invalid OT756 finite EA family/ordinal/platform lineage')
                try:
                    proof=h['tx_proof']
                    self._tx_proof(proof,platform_sp,later=ordinal>=10,
                        after=self.history[1 if ordinal<10 else 11],
                        before=(h['started_ticks'],h['started_epoch']),
                        retired=(h['cleanup_ticks'],h['cleanup_epoch'])
                            if not (self.phase=='error' and self.error_count<=14 and index==len(self.history)-1) else None)
                    first=self.history[2]['tx_proof']
                    if ordinal<10:
                        if proof!=first:self._fail('EA loop TX proof changed')
                    elif (proof['transfer_count']!=first['transfer_count']+1
                            or index==13 and proof!=self.history[12]['tx_proof']):
                        self._fail('later EA TX proof sequence changed')
                except Trap as error:raise ValueError('Invalid OT756 EA intervening TX history proof') from error
            current=self.phase=='error' and self.error_count<=14 and index==len(self.history)-1
            if current:
                if (h['cleanup_ticks'] is not None or h['cleanup_epoch'] is not None
                        or h['sp']!=self.owner['sp'] or h['request']!=self.owner['request']
                        or h['predecessor']!=self.owner['predecessor'] or h['discarded']!=(not self.rx_tokens)
                        or h['request']==0xEA and any(h[k]!=self.owner[k] for k in EA_FIELDS)
                        or h['discarded'] and not self.error_observed):
                    raise ValueError('Invalid OT756 active E0 error/discard history')
            elif (not h['discarded'] or not integer(h['cleanup_ticks']) or not integer(h['cleanup_epoch'])
                    or not h['error_ticks']<=h['cleanup_ticks']<=self.transport.elapsed_ticks
                    or not h['error_epoch']<=h['cleanup_epoch']<=self.transport.epochs
                    or h['cleanup_epoch']>h['cleanup_ticks']):
                raise ValueError('Invalid OT756 retired E0 serial error history')
            previous=h['error_epoch']
            if not current:previous_cleanup_ticks,previous_cleanup_epoch=h['cleanup_ticks'],h['cleanup_epoch']
        self._validate_queued_history()

    def _queued_event(self, h, after, *, current=False):
        integer=lambda value:type(value) is int and value>=0
        if (type(h) is not dict or set(h)!=HISTORY_FIELDS|QUEUED_FIELDS
                or type(h['request']) is not int or h['request']!=0xEA or h['route']!=QUEUED_ROUTE
                or not integer(h['job_index']) or type(h['api_caller']) is not int or h['api_caller'] not in API_CALLERS
                or not self._queued_extent(h['sp']) or type(h['result_pointer']) is not int
                or h['result_pointer']!=h['sp']+0x98 or h['predecessor'] is not None
                or type(h['queued']) is not int or h['queued']!=2 or type(h['discarded']) is not bool
                or type(h['flag_before']) is not int or not 0<=h['flag_before']<=255
                or any(not integer(h[k]) for k in ('started_ticks','started_epoch','error_ticks','error_epoch'))
                or not after['cleanup_ticks']<=h['started_ticks']<h['error_ticks']<=self.transport.elapsed_ticks
                or not after['cleanup_epoch']<=h['started_epoch']<h['error_epoch']<=self.transport.epochs
                or any(h[k+'epoch']>h[k+'ticks'] for k in ('started_','error_'))):
            raise ValueError('Invalid OT756 native query API history record')
        try:
            ring=self._ring_record(h['queued_ring'])
            if ring['control']!=API_CALLERS[h['api_caller']]:self._fail('captured native API caller/control mismatch')
            self._tx_proof(h['tx_proof'],h['sp'],later=True,after=after,
                before=(h['started_ticks'],h['started_epoch']),queued_control=ring['control'],single=not h['job_index'],
                retired=None if current else (h['cleanup_ticks'],h['cleanup_epoch']))
            if h['job_index']==0:
                if (h['api_caller']!=0x03B3EA9D or h['sp']+0xC0!=self.history[0]['sp']+0x50
                        or h['tx_proof']['transfer_count']!=self.history[12]['tx_proof']['transfer_count']+1):
                    self._fail('first owned native query API platform/TX lineage')
            elif h['tx_proof']['transfer_count']<=after['tx_proof']['transfer_count']:
                self._fail('native queued job reused an already consumed TX proof')
        except Trap as error:raise ValueError('Invalid OT756 native query API proof') from error
        if current:
            if (type(self.owner) is not dict or h['cleanup_ticks'] is not None or h['cleanup_epoch'] is not None
                    or h['sp']!=self.owner['sp'] or h['discarded']!=(not self.rx_tokens)
                    or any(h[k]!=self.owner.get(k) for k in QUEUED_FIELDS)
                    or h['discarded'] and not self.error_observed):
                raise ValueError('Invalid OT756 active native query API history')
        elif (not h['discarded'] or not integer(h['cleanup_ticks']) or not integer(h['cleanup_epoch'])
                or not h['error_ticks']<=h['cleanup_ticks']<=self.transport.elapsed_ticks
                or not h['error_epoch']<=h['cleanup_epoch']<=self.transport.epochs
                or h['cleanup_epoch']>h['cleanup_ticks']):
            raise ValueError('Invalid OT756 retired native query API history')

    def _tail_event(self,h,after,*,current=False):
        integer=lambda value:type(value) is int and value>=0
        if (type(h) is not dict or set(h)!=HISTORY_FIELDS|TAIL_FIELDS
                or type(h.get('tail_index')) is not int or h['tail_index'] not in (0,1)
                or h.get('route')!=TAIL_ROUTES[h['tail_index']]
                or type(h['request']) is not int or h['request']!=0xE0
                or not integer(h['sp']) or h['sp']!=TAIL_SP+0x10*h['tail_index']
                or type(h['tcb']) is not int or not 0x1A3C<=h['tcb']<0x26BC or (h['tcb']-0x1A3C)%0x40
                or type(h['queued']) is not int or h['queued']!=2 or type(h['discarded']) is not bool
                or h['predecessor'] is not None
                or after.get('route')!=(TAIL_ROUTES[0] if h['tail_index'] else QUEUED_ROUTE)
                or after.get('tail_index' if h['tail_index'] else 'job_index')!=(0 if h['tail_index'] else 1)
                or any(not integer(h[k]) for k in ('started_ticks','started_epoch','error_ticks','error_epoch'))
                or not after['cleanup_ticks']<=h['started_ticks']<h['error_ticks']<=self.transport.elapsed_ticks
                or not after['cleanup_epoch']<=h['started_epoch']<h['error_epoch']<=self.transport.epochs
                or h['started_epoch']>h['started_ticks'] or h['error_epoch']>h['error_ticks']):
            raise ValueError('Invalid finite task1008 E0 scalar lineage')
        if current:
            if (type(self.owner) is not dict or h['cleanup_ticks'] is not None or h['cleanup_epoch'] is not None
                    or h['sp']!=self.owner.get('sp') or any(h[k]!=self.owner.get(k) for k in TAIL_FIELDS)
                    or h['discarded']!=(not self.rx_tokens) or h['discarded'] and not self.error_observed):
                raise ValueError('Invalid active task1008 E0 event')
        elif (not h['discarded'] or not integer(h['cleanup_ticks']) or not integer(h['cleanup_epoch'])
                or not h['error_ticks']<=h['cleanup_ticks']<=self.transport.elapsed_ticks
                or not h['error_epoch']<=h['cleanup_epoch']<=self.transport.epochs
                or h['cleanup_epoch']>h['cleanup_ticks']):raise ValueError('Invalid retired task1008 E0 event')

    def _validate_queued_history(self):
        total=max(0,self.error_count-14)
        retired=max(0,self.cleanup_count-14)
        if (not isinstance(self.queued_history,deque) or self.queued_history.maxlen!=32
                or len(self.queued_history)!=min(total,32)
                or (self.queued_first is not None)!=(retired>0)):
            raise ValueError('Invalid OT756 bounded native query API journal/anchor')
        if not total:
            return
        if len(self.history)!=14:
            raise ValueError('Native query API journal lacks the complete startup prefix')
        initial=self.history[13]
        if self.queued_first is not None:
            self._queued_event(self.queued_first,initial)
            if self.queued_first['job_index']!=0:raise ValueError('Invalid OT756 native query API first-job anchor')
        previous=initial
        offset=total-len(self.queued_history)
        for index,h in enumerate(self.queued_history):
            job=offset+index
            if type(h) is dict and h.get('route') in TAIL_ROUTES:
                if job not in (2,3) or h.get('tail_index')!=job-2 or total>4:
                    raise ValueError('Task1008 E0 is two bounded final supplemental queries')
                self._tail_event(h,previous,current=self.phase=='error' and job==total-1)
                previous=h
                continue
            if job and index==0:previous=self.queued_first
            if type(h) is not dict or h.get('job_index')!=job:
                raise ValueError('Invalid OT756 native query API journal index')
            current=self.phase=='error' and job==total-1
            self._queued_event(h,previous,current=current)
            if (job==0 and self.queued_first is not None and h!=self.queued_first
                    or job and (self.queued_first is None
                        or h['tx_proof']['transfer_count']<self.queued_first['tx_proof']['transfer_count']+job)):
                raise ValueError('Invalid OT756 native query API anchor/monotonic TX lineage')
            previous=h

    def summary(self):
        return dict(policy=POLICY,phase=self.phase,owner=self.owner,pending=self.pending,
                    queued_bytes=list(self.tx_bytes),discard_tokens=len(self.rx_tokens),
                    error_observed=self.error_observed,attempt_count=self.attempt_count,
                    error_count=self.error_count,cleanup_count=self.cleanup_count,
                    history=list(self.history)+list(self.queued_history),
                    startup_history=list(self.history),queued_history=list(self.queued_history),queued_first=self.queued_first,
                    history_scope='immutable fourteen-query startup prefix plus latest32 owned native API transport leases; first retired lease retained separately',
                    coverage='finite initial E0/F0/ten loop EA/two later EA; owned direct native API callers/control2 or0; no peer response, RX payload or IRQ')
