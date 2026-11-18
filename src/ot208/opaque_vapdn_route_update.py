"""Confine the native VAPDN24 read through known reassert/queue stores/POP."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .voice_dac_route_requests import checked_analog_record,_digest,_matches,_uint,_sha
from .opaque_voice_dac_shutdown import checked_zero_record,checked_zero_publication,KEY as ZERO_KEY
from .vapdn_route_trace import PATH,expected
from .analog_audio_power_request import STORE_PC as QUEUED_PC,FRAME_SP,CODE_WINDOWS as QUEUED_WINDOWS

ADDRESS,READ_PC,GATE_PC=0x8050010C,0x081AD6AA,0x08183FEC
WINDOWS=((0x081AD6A4,0x120),(0x08185250,0x18),(0x08183FDC,0x10),(0x08236F68,8))
ZERO_KEYS={'enabled','firmware_sha256','issued','completed','sequence_pending','board_store_validated',
    'global_store_observed','published','read_device_tick','request_sha256','source_sha256','post_analog_sha256'}
SOURCE_KEYS={'route_sha256','analog_request_sha256','zero_request_sha256','zero_source_sha256',
    'analog_history_sha256','native_context','native_code_sha256'}
QUEUED_TAG='native-vapdn-queued25-after-route-producer-v1'


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 opaque VAPDN route update: '+detail)


def post_zero_analog_sha256(source,request):
    """Hash the actual zero owner's closed authority, without live rebasing."""
    record=checked_zero_record(request)
    _guard(type(source)is dict and set(source)=={'route','analog','native_context'}
        and record['proof']['source_sha256']==_digest(source),
        'the retained zero source is detached from its actual publication')
    checked_zero_publication(source['analog'],0x13,record)
    post=deepcopy(source['analog'])
    post.update(authored_configuration_word=0,partial_control_word=dict(representative=0,known_mask=31,unknown_mask=65504),
        mcu_voice_dac_shutdown_zero_requests=1,captured_voice_dac_shutdown_zero_request=record)
    return _digest(post)


class OpaqueVAPDNRouteUpdate:
    hook_pcs=PATH

    def __init__(self,image,*,memory_read,registers,cpsr,source_snapshot,authored_word,device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('VAPDN update proof requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(c)for c in
            (memory_read,registers,cpsr,source_snapshot,authored_word,device_clock)):
            raise ValueError('VAPDN update requires boolean selection and native/source callbacks')
        self._image,self.enabled=image,enabled
        self._read,self._regs,self._cpsr,self._sources=memory_read,registers,cpsr,source_snapshot
        self._authored,self._clock=authored_word,device_clock
        self._issued=self._completed=self._board_store=self._global_store=False
        self._step=self._entry=self._flags=self._frame=self._source=self._last_pc=self._read_tick=self._board_tick=None
        self._stores=[]

    @property
    def sequence_pending(self):return self._step is not None

    @property
    def pending(self):return self.sequence_pending

    def _ordinary(self,address,size):
        _guard(_uint(address)and type(size)is int and size>0 and any(a<=address<address+size<=b for a,b in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),'proof source is outside ordinary memory')
        data=self._read(address,size)
        _guard(type(data)in(bytes,bytearray,memoryview)and len(data)==size,'incomplete ordinary source')
        return bytes(data)

    def _code(self,live=True):
        result=[]
        for address,size in WINDOWS:
            data=self._image[address-0x08000000:address-0x08000000+size]
            _guard(not live or self._ordinary(address,size)==data,'native route/table/return code changed')
            result.append(sha256(data).hexdigest())
        return result

    def _word(self, expected=0x24):
        value=self._authored()
        return type(value)is tuple and len(value)==2 and all(type(v)is int for v in value)and value==(expected,0x3F)

    def _records(self):
        s=self._sources()
        _guard(type(s)is dict and set(s)=={'route','analog','zero'}and all(type(v)is dict for v in s.values()),
            'actual route/analog/compact zero sources are absent')
        route,analog,zero=(s[k]for k in('route','analog','zero'))
        original=checked_analog_record(analog.get('captured_voice_dac_route_request'))
        record=checked_zero_record(analog.get(ZERO_KEY));p=record['proof']
        _guard(_matches(route,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            mcu_vapdn_requests=1,mcu_analog_requests=1,known_mask=31,unknown_mask=65504,sequence_pending=False))
            and route.get('captured_analog_request')==original and type(route.get('captured_route'))is dict
            and p['voice_route_request_sha256']==_digest(route['captured_route'])
            and p['voice_analog_request_sha256']==_digest(original)
            and _matches(analog,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,documented_rw_control_mask=31))
            and _matches(analog.get('partial_control_word'),dict(known_mask=31,unknown_mask=65504))
            and type(zero)is dict and set(zero)==ZERO_KEYS
            and _matches(zero,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,issued=True,completed=True,
                sequence_pending=False,board_store_validated=True,global_store_observed=True,published=True))
            and type(zero.get('read_device_tick'))is int and zero['read_device_tick']==p['read_device_tick']
            and zero.get('request_sha256')==_digest(record)and zero.get('source_sha256')==p['source_sha256']
            and _sha(zero.get('post_analog_sha256')),
            'owned13/24 and actual closed native zero identities changed')
        return s,p,dict(route_sha256=_digest(route['captured_route']),analog_request_sha256=_digest(original),
            zero_request_sha256=_digest(record),zero_source_sha256=p['source_sha256'])

    def _context(self,p,entry):
        sp=entry[13];parent=p['entry_registers'];ctx=p['native_context'];task=ctx['task']
        _guard(sp==parent[13]-0x30 and self._ordinary(parent[13],80)==struct.pack('<20I',*p['native_frame'])
            and p['native_frame'][5]&0xFFFF==1
            and self._ordinary(sp+0x1C,20)==struct.pack('<5I',*parent[4:8],0x08183FED)
            and int.from_bytes(self._ordinary(0x40006594,4),'little')==task['tcb']
            and self._ordinary(task['tcb']+12,12)==b'KSATL1AUDIO\0'
            and int.from_bytes(self._ordinary(task['tcb']+0x5C,4),'little')==task['entry']
            and task['stack_base']<=sp<sp+0x80<=task['stack_base']+task['stack_size'],
            'the fresh native call no longer owns its actual zero-source frame/task')
        header=self._ordinary(0x45B24,0x58);queue=struct.unpack('<10I',self._ordinary(0x45B7C,40))
        am=struct.unpack('<20I',self._ordinary(0x45BAC,80))
        _guard(header[8]==header[9]==header[0x50]==0 and header[4:6]==bytes(2)
            and header[0x18]==0 and queue==ctx['register_queue']and queue[0]==queue[1]<0xFFFFFFFF
            and am==ctx['am_queue']and am[:2]==(2,0)
            and header[0x50:0x58].hex()==ctx['flags_hex'],
            'actual device1/microphone/table/queue source changed')
        return dict(task=deepcopy(task),afe_header_hex=header.hex(),register_queue=queue,am_queue=am)

    def _identity(self,ids):return all(self._source.get(k)==v for k,v in ids.items())

    def _rows(self):
        sp=self._entry[13];q=self._source['native_context']['register_queue'][0]
        local=(int.from_bytes(self._frame[0x18:0x1C],'little')&0xFFFF0000)|0x25
        slot=0x45B84+8*(q&3)
        return((ADDRESS,2,0x24,0x081AD706),(sp+0x14,4,ADDRESS,0x081AD708),(sp+0x18,2,0x25,0x081AD70C),
            (slot,4,ADDRESS,0x081AD794),(slot+4,4,local,0x081AD796),(0x45B7C,4,q+1,0x081AD79C))

    def _expected(self,step):
        q=self._source['native_context']['register_queue'][0]
        value=(int.from_bytes(self._frame[0x18:0x1C],'little')&0xFFFF0000)|0x25
        return expected(step,self._entry,q,value)

    def _live(self):
        _guard(self._word(),'the actual24 latch/unknown upper10 changed during confinement')
        frame=bytearray(self._frame);queue=bytearray(struct.pack('<10I',*self._source['native_context']['register_queue']))
        for row in self._stores:
            a,w,v=row['address'],row['width'],row['value']
            if self._entry[13]<=a<a+w<=self._entry[13]+len(frame):frame[a-self._entry[13]:a-self._entry[13]+w]=v.to_bytes(w,'little')
            if 0x45B7C<=a<a+w<=0x45BA4:queue[a-0x45B7C:a-0x45B7C+w]=v.to_bytes(w,'little')
        ctx=self._source['native_context']
        _guard(self._ordinary(self._entry[13],len(frame))==frame and self._ordinary(0x45B7C,40)==queue
            and self._ordinary(0x45B24,0x58).hex()==ctx['afe_header_hex']
            and self._ordinary(0x45BAC,80)==struct.pack('<20I',*ctx['am_queue']),
            'native frame/software inputs/observed queue stores changed while R5 was opaque')

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if self.sequence_pending:_guard(False,'no additional device read belongs to this live unknown-lane proof')
        if not self.enabled or address!=ADDRESS or pc!=READ_PC or self._issued:return None
        # The update helper also checks the passive startup word. Leave that
        # case to the existing Board owners, which check prior active requests.
        if self._word(0) and self._regs(0)==0 and self._regs(1)==0:
            return None
        _guard(type(width)is int and width==2 and type(pc)is int and self._word(),'only the actual H16 known24 source has this proof')
        s,p,ids=self._records();entry=tuple(self._regs(n)for n in range(15));tick=self._clock();flags=self._cpsr()
        parent=p['entry_registers']
        _guard(all(_uint(v)for v in entry)and self._regs(15)==READ_PC
            and entry[:8]==(1,0,0,parent[13],0x45BA4,0x80500100,0,0x80500100)
            and entry[8:13]==parent[8:13]and entry[14]==0x08183FED
            and(sp is None or type(sp)is int and sp==entry[13])and(r2 is None or type(r2)is int and r2==entry[2])
            and type(flags)is int and flags==0x40000033 and _uint(tick,0xFFFFFFFFFFFFFFFF)and tick>p['device_tick']
            and _matches(s['analog'],dict(authored_configuration_word=0))
            and _matches(s['analog']['partial_control_word'],dict(representative=0)),
            'actual device1/call entry/closed-zero source changed')
        _guard(_digest(s['analog'])==s['zero']['post_analog_sha256'],'the actual post-zero authority changed before this read')
        context=self._context(p,entry);frame=self._ordinary(entry[13],0x80);code=self._code()
        self._entry,self._flags,self._frame,self._read_tick=entry,flags,frame,tick
        self._source=dict(**ids,analog_history_sha256=_digest(s['analog']),native_context=context,native_code_sha256=code)
        self._issued,self._step=True,0
        return 0x24  # Counterfactual all1024 upper10 patterns converge at the real POP.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        wanted,regs,flags=self._expected(self._step)
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp))and pc==wanted and self._regs(15)==pc
            and tuple(self._regs(n)for n in range(15))==regs and(r0,r1,r2,sp)==(regs[0],regs[1],regs[2],regs[13])
            and cpsr==flags,'native instruction/register/flags escaped the proved R5 lifetime')
        if self._step>PATH.index(0x081AD706):
            _guard(self._board_store and self._global_store,'same24 reassert lacks both actual observations')
        self._code();self._live();self._last_pc=pc
        if self._step==len(PATH)-1:
            _guard(len(self._stores)==6 and self._board_store and self._global_store,'native queue producer lost actual store observations')
            s,_,ids=self._records()
            _guard(self._identity(ids)and _digest(s['analog'])==self._source['analog_history_sha256'],
                'owned sources changed before POP convergence')
            self._completed,self._step=True,None
        else:self._step+=1

    def _check_write(self,address,width,value,pc,ordinal):
        _guard(self.sequence_pending and all(type(v)is int for v in(address,width,value,pc))
            and ordinal<6 and(address,width,value,pc)==self._rows()[ordinal]
            and self._step==PATH.index(pc)+1 and self._regs(15)==pc,
            'only the six exact ordered native stores belong to this read')
        _,regs,flags=self._expected(self._step-1)
        _guard(tuple(self._regs(n)for n in range(15))==regs and self._cpsr()==flags,
            'native store operands changed after its instruction observation')
        self._live()

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.sequence_pending:
            if self.claims_pending_native_output(address,width,value,pc=pc,sp=sp):
                return self._capture_queued_output(address,width,value,pc=pc,sp=sp)
            return False
        self._check_write(address,width,value,pc,0)
        _guard(not self._board_store,'the board replayed the actual same24 request')
        self._board_store=True;self._board_tick=self._clock()
        return True  # Same authored24 reassert; no source/receipt/latch replacement.

    def observe_guest_write(self,address,width,value,*,pc):
        if not self.sequence_pending:return
        ordinal=len(self._stores);self._check_write(address,width,value,pc,ordinal)
        tick=self._clock()
        _guard(type(tick)is int and tick==self._read_tick+PATH.index(pc)+1,'actual native store clock/ordinal changed')
        self._stores.append(dict(ordinal=ordinal+1,address=address,width=width,value=value,pc=pc,device_tick=tick))
        if ordinal==0:self._global_store=True

    def snapshot(self):
        result=dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,read_pc=READ_PC,clobber_gate=GATE_PC,
            issued=self._issued,completed=self._completed,sequence_pending=self.sequence_pending,
            board_store_validated=self._board_store,global_store_observed=self._global_store,
            read_device_tick=self._read_tick,board_reassert_device_tick=self._board_tick,
            captured_source=deepcopy(self._source),native_stores=deepcopy(self._stores),
            source_known_mask=0x3F,source_unknown_mask=0xFFC0,
            effects='R5 confinement and actual24/queued25 CPU producer only; no queued25 output/readback or input')
        if type(self._source)is dict and 'queued_output'in self._source:
            result['queued_output_effects']='separate actual H16 CPU command25; no physical readback, Analog publication or input'
        return result

    trace_snapshot=snapshot

    def validate_state(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid native VAPDN route-update confinement history')
        valid(all(type(v)is bool for v in(self.enabled,self._issued,self._completed,self._board_store,self._global_store)))
        if not self._issued:
            valid(not any((self._completed,self._board_store,self._global_store))and self._stores==[]and type(self._stores)is list
                and all(v is None for v in(self._step,self._entry,self._flags,self._frame,self._source,self._last_pc,self._read_tick,self._board_tick)));return
        valid(self.enabled and self._completed and self._step is None and self._last_pc==GATE_PC
            and self._board_store and self._global_store and type(self._source)is dict
            and set(self._source)in(SOURCE_KEYS,SOURCE_KEYS|{'queued_output'})
            and all(_sha(self._source.get(k))for k in SOURCE_KEYS-{'native_context','native_code_sha256'})
            and type(self._entry)is tuple and len(self._entry)==15 and all(_uint(v)for v in self._entry)
            and type(self._frame)is bytes and len(self._frame)==0x80 and type(self._flags)is int and self._flags==0x40000033
            and _uint(self._read_tick,0xFFFFFFFFFFFFFFFF)and self._read_tick<=self._clock()
            and self._source['native_code_sha256']==self._code(False)and type(self._stores)is list and len(self._stores)==6)
        try:s,p,ids=self._records()
        except Trap as exc:raise ValueError('VAPDN update lost its independently owned zero/13/24')from exc
        valid(self._identity(ids)and self._read_tick>p['device_tick']
            and self._source['analog_history_sha256']==s['zero']['post_analog_sha256'])
        ctx=self._source['native_context'];parent=p['entry_registers']
        valid(type(ctx)is dict and set(ctx)=={'task','afe_header_hex','register_queue','am_queue'}
            and type(ctx['task'])is dict and ctx['task']==p['native_context']['task']
            and _matches(ctx['task'],p['native_context']['task'])
            and ctx['register_queue']==p['native_context']['register_queue']
            and type(ctx['am_queue'])is tuple and len(ctx['am_queue'])==20 and all(_uint(v)for v in ctx['am_queue'])
            and ctx['am_queue']==p['native_context']['am_queue']
            and type(ctx['afe_header_hex'])is str and len(ctx['afe_header_hex'])==0xB0
            and all(c in'0123456789abcdef'for c in ctx['afe_header_hex'])
            and self._entry[:8]==(1,0,0,parent[13],0x45BA4,0x80500100,0,0x80500100)
            and self._entry[8:13]==parent[8:13]and self._entry[13]==parent[13]-0x30 and self._entry[14]==0x08183FED
            and self._frame[0x30:]==struct.pack('<20I',*p['native_frame'])
            and self._frame[0x1C:0x30]==struct.pack('<5I',*parent[4:8],0x08183FED))
        header=bytes.fromhex(ctx['afe_header_hex'])
        valid(header[8]==header[9]==header[0x50]==0 and header[4:6]==bytes(2)and header[0x18]==0
            and header[0x50:0x58].hex()==p['native_context']['flags_hex']and p['native_frame'][5]&0xFFFF==1
            and type(ctx['register_queue'])is tuple and len(ctx['register_queue'])==10
            and all(_uint(v)for v in ctx['register_queue'])and ctx['register_queue'][0]==ctx['register_queue'][1]<0xFFFFFFFF)
        for n,(row,expected_row)in enumerate(zip(self._stores,self._rows())):
            valid(type(row)is dict and set(row)=={'ordinal','address','width','value','pc','device_tick'}
                and all(type(v)is int for v in row.values())and row['ordinal']==n+1
                and tuple(row[k]for k in('address','width','value','pc'))==expected_row
                and row['device_tick']==self._read_tick+PATH.index(row['pc'])+1)
        valid(type(self._board_tick)is int and self._board_tick==self._stores[0]['device_tick'])
        if 'queued_output'in self._source:self._validate_queued_output()

    def claims_pending_native_output(self,address,width,value,*,pc,sp=None):
        """Cheap routing only; the decoder proves the actual native bus store."""
        return self.enabled is True and self._issued is True and not self.sequence_pending and address==ADDRESS and pc==QUEUED_PC

    def _producer_sha256(self):
        return _digest(dict(entry=self._entry,flags=self._flags,frame_sha256=sha256(self._frame).hexdigest(),
            source={k:self._source[k]for k in SOURCE_KEYS},last_pc=self._last_pc,read_tick=self._read_tick,
            board_tick=self._board_tick,stores=self._stores))

    def _consumed_queue(self):
        queue=list(self._source['native_context']['register_queue']);cursor=queue[0]
        queue[0]=queue[1]=cursor+1
        index=2+2*(cursor&3);queue[index:index+2]=[ADDRESS,self._stores[4]['value']]
        return tuple(queue)

    def _queued_code(self,live=False):
        values=[]
        for a,n in QUEUED_WINDOWS:
            raw=self._image[a-0x08000000:a-0x08000000+n]
            _guard(not live or self._ordinary(a,n)==raw,'native copied queue-writer code changed')
            values.append(sha256(raw).hexdigest())
        return values

    @staticmethod
    def _valid_task(task,regs):
        if not(type(task)is dict and set(task)=={'tcb','header_hex','entry','self_link','code_sha256'}):return False
        tcb,header,entry=task['tcb'],task['header_hex'],task['entry']
        return(_uint(tcb)and 4<=tcb<tcb+0x84<=0x100000 and not tcb&3 and regs[11]==tcb-4
            and type(header)is str and len(header)==24 and all(c in'0123456789abcdef'for c in header)
            and bytes.fromhex(header)[:4]==b'KSAT'and b'\0'in bytes.fromhex(header)[4:]
            and _uint(entry)and entry&1==1 and 0x08000000<=entry-1<entry+15<=0x08400000
            and type(task['self_link'])is int and task['self_link']==tcb and _sha(task['code_sha256']))

    def _capture_queued_output(self,address,width,value,*,pc,sp):
        _guard(all(type(v)is int for v in(address,width,value,pc))and(address,width,value,pc)==(ADDRESS,2,0x25,QUEUED_PC),
            'only the actual queued H16 command25 belongs to this producer')
        try:self.validate_state()
        except ValueError as exc:raise Trap('VAPDN queued25 lost its complete native producer')from exc
        _guard(self._completed and 'queued_output'not in self._source and self._word(),
            'queued25 requires the closed producer and unchanged24 latch; duplicate commands are unsupported')
        regs=tuple(self._regs(n)for n in range(16));flags=self._cpsr();tick=self._clock()
        local=self._stores[4]['value']
        _guard(all(_uint(v)for v in regs)and regs[:3]==(local,ADDRESS,0)
            and regs[3:8]==(FRAME_SP,0x45B24,0x45B64,0,0)
            and regs[13:16]==(FRAME_SP,0x080D9785,QUEUED_PC)
            and(sp is None or type(sp)is int and sp==FRAME_SP)
            and type(flags)is int and flags==0x33 and _uint(tick,0xFFFFFFFFFFFFFFFF)
            and tick>self._read_tick+len(PATH),
            'the queued command lost its actual copied writer operands/frame/age')
        queue=struct.unpack('<10I',self._ordinary(0x45B7C,40));am=struct.unpack('<20I',self._ordinary(0x45BAC,80))
        frame=struct.unpack('<18I',self._ordinary(FRAME_SP,0x48));bits=self._ordinary(0x45B74,8).hex()
        _guard(queue==self._consumed_queue()and am==self._source['native_context']['am_queue']
            and bits==self._source['native_context']['afe_header_hex'][0x50*2:0x58*2]
            and frame[4:10]==(ADDRESS,local,0x45BAC,1,0x580002A4,0x080D9785)and frame[17]==0x40003255,
            'the actual copied item/consumed producer slot or retained AM flags changed')
        tcb=int.from_bytes(self._ordinary(0x40006594,4),'little')
        _guard(_uint(tcb)and 4<=tcb<tcb+0x84<=0x100000 and not tcb&3,'queued writer lost its ordinary task descriptor')
        entry=int.from_bytes(self._ordinary(tcb+0x5C,4),'little')
        _guard(_uint(entry)and entry&1==1 and 0x08000000<=entry-1<entry+15<=0x08400000,'queued writer task has no native code entry')
        task=dict(tcb=tcb,header_hex=self._ordinary(tcb+12,12).hex(),entry=entry,
            self_link=int.from_bytes(self._ordinary(tcb+0x80,4),'little'),
            code_sha256=sha256(self._ordinary(entry-1,16)).hexdigest())
        _guard(self._valid_task(task,regs)and task['code_sha256']==sha256(self._image[entry-1-0x08000000:entry+15-0x08000000]).hexdigest(),
            'current registered task descriptor/code does not own the observed copied writer')
        s,_,ids=self._records()
        _guard(self._identity(ids)and self._source['analog_history_sha256']==s['zero']['post_analog_sha256'],
            'queued output lost its retained actual13/zero/24 ancestry')
        proof=dict(tag=QUEUED_TAG,producer_sha256=self._producer_sha256(),device_tick=tick,
            kernel_clock=int.from_bytes(self._ordinary(0x40005ED8,4),'little'),registers=regs,cpsr=flags,
            native_frame=frame,register_queue=queue,am_queue=am,flags_hex=bits,task=task,
            native_code_sha256=self._queued_code(True),prior_authored_word=0x24,known_mask=0x3F,unknown_mask=0xFFC0)
        # The Board applies this actual known CPU command after accepting the
        # decoder. No second read, Analog publication or hardware reply exists.
        self._source['queued_output']=dict(address=address,width=width,value=value,pc=pc,proof=proof)
        return True

    def _validate_queued_output(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid native queued VAPDN25 output history')
        row=self._source['queued_output']
        valid(type(row)is dict and set(row)=={'address','width','value','pc','proof'}
            and _matches(row,dict(address=ADDRESS,width=2,value=0x25,pc=QUEUED_PC)))
        p=row['proof'];keys={'tag','producer_sha256','device_tick','kernel_clock','registers','cpsr','native_frame',
            'register_queue','am_queue','flags_hex','task','native_code_sha256','prior_authored_word','known_mask','unknown_mask'}
        valid(type(p)is dict and set(p)==keys and p['tag']==QUEUED_TAG
            and p['producer_sha256']==self._producer_sha256()and _uint(p['device_tick'],0xFFFFFFFFFFFFFFFF)
            and self._read_tick+len(PATH)<p['device_tick']<=self._clock()and _uint(p['kernel_clock']))
        regs,frame,q,am=(p[k]for k in('registers','native_frame','register_queue','am_queue'));local=self._stores[4]['value']
        valid(type(regs)is tuple and len(regs)==16 and all(_uint(v)for v in regs)
            and regs[:3]==(local,ADDRESS,0)and regs[3:8]==(FRAME_SP,0x45B24,0x45B64,0,0)
            and regs[13:16]==(FRAME_SP,0x080D9785,QUEUED_PC)and type(p['cpsr'])is int and p['cpsr']==0x33
            and type(frame)is tuple and len(frame)==18 and all(_uint(v)for v in frame)
            and frame[4:10]==(ADDRESS,local,0x45BAC,1,0x580002A4,0x080D9785)and frame[17]==0x40003255
            and type(q)is tuple and all(_uint(v)for v in q)and q==self._consumed_queue()
            and type(am)is tuple and all(_uint(v)for v in am)and am==self._source['native_context']['am_queue']
            and p['flags_hex']==self._source['native_context']['afe_header_hex'][0x50*2:0x58*2]
            and _matches(p,dict(prior_authored_word=0x24,known_mask=0x3F,unknown_mask=0xFFC0))
            and type(p['native_code_sha256'])is list and p['native_code_sha256']==self._queued_code()
            and self._valid_task(p['task'],regs))
        entry=p['task']['entry']
        valid(p['task']['code_sha256']==sha256(self._image[entry-1-0x08000000:entry+15-0x08000000]).hexdigest())

    def validate_queued_output(self,*,current_word=None):
        """Typed foreign-control evidence; never reread an expired native frame."""
        self.validate_state()
        if not(type(self._source)is dict and 'queued_output'in self._source):
            raise ValueError('VAPDN25 has no actual queued native output')
        if current_word is not None and not(type(current_word)is tuple and len(current_word)==2
                and all(type(v)is int for v in current_word)and current_word==(0x25,0x3F)):
            raise ValueError('VAPDN25 current authored control or uncertainty changed')
        return deepcopy(self._source['queued_output'])
