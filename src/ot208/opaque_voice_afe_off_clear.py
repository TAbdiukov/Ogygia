"""Confine one native post-voice AAFEON clear; no engine completion input."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .voice_dac_route_requests import _digest,_matches,_uint,_sha
from .opaque_analog_audio_power_read import WINDOWS,COPIES
from .virtual_voice_audio_off_zero import TAG as INPUT_TAG,REQUEST_KEYS as INPUT_KEYS
from .opaque_vapdn_route_update import QUEUED_TAG
from . import sim_call_audio_idle

ADDRESS,READ_PC,STORE_PC,FLAG_PC,GATE_PC=0x80400020,0x080D8EF8,0x080D8EFE,0x080D8F00,0x080D978A
FRAME_SP,FLAG_ADDRESS=0x40005C14,0x45B78
PATH=(0x080D8EFA,0x080D8EFC,STORE_PC,FLAG_PC,0x080D8F02,0x080D8F04,0x080D9784,0x080D9786,0x080D9788,GATE_PC)
TAG='native-post-voice-afe-bit0-clear-v1'
PARENT_KEYS={'input_sha256','queued_output_sha256','afe_start_request_sha256','register_queue','am_queue','flags_hex','task'}
PROOF_KEYS={'tag','source_sha256','input_sha256','queued_output_sha256','afe_start_request_sha256',
    'read_device_tick','device_tick','entry_registers','entry_cpsr','native_frame','native_code_sha256',
    'source_known_value','known_mask','unknown_mask','board_store_validated','global_store_observed'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 post-voice AFE bit0 clear: '+detail)


def _same(a,b):
    if type(a)is not type(b):return False
    if type(a)is dict:return a.keys()==b.keys()and all(_same(a[k],b[k])for k in a)
    if type(a)in(tuple,list):return len(a)==len(b)and all(_same(x,y)for x,y in zip(a,b))
    return a==b


def checked_clear_record(request):
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and _matches(request,dict(address=ADDRESS,width=2,value=0,pc=STORE_PC)),
        'only the actual same-register H16 bit0 clear may be retained')
    p=request['proof']
    _guard(type(p)is dict and set(p)==PROOF_KEYS and _matches(p,dict(tag=TAG,source_known_value=1,known_mask=1,
        unknown_mask=65534,board_store_validated=True,global_store_observed=True))
        and all(_sha(p.get(k))for k in('source_sha256','input_sha256','queued_output_sha256','afe_start_request_sha256'))
        and _uint(p.get('read_device_tick'),0xFFFFFFFFFFFFFFFF)and _uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF)
        and p['device_tick']==p['read_device_tick']+3
        and type(p.get('entry_registers'))is tuple and len(p['entry_registers'])==15 and all(_uint(v)for v in p['entry_registers'])
        and p['entry_registers'][:8]==(ADDRESS,0x1000,0,FRAME_SP,0x45B74,0x45B64,0,0)
        and p['entry_registers'][13:15]==(FRAME_SP,0x080D9785)
        and type(p.get('entry_cpsr'))is int and p['entry_cpsr']==0x80000033
        and type(p.get('native_frame'))is tuple and len(p['native_frame'])==18 and all(_uint(v)for v in p['native_frame'])
        and (p['native_frame'][4]==0x8050010C and p['native_frame'][5]&0xFFFF==0x25
             or p['native_frame'][4:6]==(0x80500208,0))
        and p['native_frame'][6:10]==(0x45BAC,1,0x580002A4,0x080D9785)and p['native_frame'][17]==0x40003255
        and type(p.get('native_code_sha256'))is list and len(p['native_code_sha256'])==len(WINDOWS)+len(COPIES)
        and all(_sha(v)for v in p['native_code_sha256']),
        'the clear lost its typed virtual-input/native frame/code/independent-store source')
    return deepcopy(request)


def checked_clear_publication(current_word,request):
    row=checked_clear_record(request)
    _guard(type(current_word)is int and current_word==1,'bit0 publication requires the actual prior MCU operation1')
    return row


class OpaqueVoiceAFEOffClear:
    hook_pcs=PATH

    def __init__(self,image,*,memory_read,registers,cpsr,source_snapshot,authored_word,record_clear,device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Post-voice AFE confinement requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(c)for c in
            (memory_read,registers,cpsr,source_snapshot,authored_word,record_clear,device_clock)):
            raise ValueError('Post-voice AFE confinement requires boolean selection and actual native callbacks')
        self._image,self.enabled=image,enabled
        self._read,self._regs,self._cpsr,self._source=memory_read,registers,cpsr,source_snapshot
        self._word,self._record,self._clock=authored_word,record_clear,device_clock
        self._issued=self._completed=self._board_store=self._global_store=self._flag_store=self._published=False
        self._step=self._entry=self._flags=self._frame=self._parents=self._receipt=None
        self._read_tick=self._store_tick=self._flag_tick=self._last_pc=None

    @property
    def sequence_pending(self):return self._step is not None

    @property
    def pending(self):return self.sequence_pending

    def _ordinary(self,a,n):
        _guard(_uint(a)and type(n)is int and n>0 and any(x<=a<a+n<=y for x,y in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'source must be ordinary memory, never another peripheral read')
        data=self._read(a,n)
        _guard(type(data)in(bytes,bytearray,memoryview)and len(data)==n,'native source bytes are incomplete')
        return bytes(data)

    def _code(self,live=False):
        result=[]
        for a,n in WINDOWS:
            raw=self._image[a-0x08000000:a-0x08000000+n]
            if live:
                _guard(self._ordinary(a,n)==raw,'native echo/flag/clobber code changed')
            else:
                result.append(sha256(raw).hexdigest())
        for a,source,n in COPIES:
            raw=self._image[source-0x08000000:source-0x08000000+n]
            if live:
                _guard(self._ordinary(a,n)==raw,'copied native caller or thunk changed')
            else:
                result.append(sha256(raw).hexdigest())
        return result

    def _sources(self):
        try:s=self._source()
        except ValueError as exc:raise Trap('Post-voice AFE clear lost its validated actual input/output owner')from exc
        _guard(type(s)is dict and set(s)=={'input','queued_output','afe_start_request'},'compact actual input/queued25/AFE source is absent')
        if s['input']is None:return s,None
        inp,q,start=s['input'],s['queued_output'],s['afe_start_request']
        _guard(type(start) is dict and set(start)=={'address','width','value','pc'}
            and _matches(start,dict(address=ADDRESS,width=2,value=1,pc=0x081845A2)),
            'the original native AAFEON1 request changed')
        if type(inp) is dict and inp.get('tag') in sim_call_audio_idle.IDLE_TAGS:
            queue = sim_call_audio_idle.retained(inp, q, tag=inp['tag'])
            return s, dict(input_sha256=_digest(inp), queued_output_sha256=_digest(q),
                afe_start_request_sha256=_digest(start), register_queue=queue, am_queue=inp['am_queue'],
                flags_hex=sim_call_audio_idle.FLAG_BYTES, task=dict(sim_call_audio_idle.TASK))
        _guard(type(inp)is dict and set(inp)==INPUT_KEYS and _matches(inp,dict(tag=INPUT_TAG,address=0x80500208,width=2,value=0,pc=0x080D8EE8))
            and _uint(inp.get('device_tick'),0xFFFFFFFFFFFFFFFF)and _sha(inp.get('queued_output_sha256'))
            and type(inp.get('registers'))is tuple and len(inp['registers'])==16 and all(_uint(v)for v in inp['registers'])
            and type(inp.get('native_frame'))is tuple and len(inp['native_frame'])==18 and all(_uint(v)for v in inp['native_frame'])
            and type(q)is dict and set(q)=={'address','width','value','pc','proof'}
            and _matches(q,dict(address=0x8050010C,width=2,value=0x25,pc=0x080D8EAA))
            and inp['queued_output_sha256']==_digest(q)and type(q.get('proof'))is dict and q['proof'].get('tag')==QUEUED_TAG
            and type(q['proof'].get('register_queue'))is tuple and len(q['proof']['register_queue'])==10
            and all(_uint(v)for v in q['proof']['register_queue'])
            and type(q['proof'].get('am_queue'))is tuple and len(q['proof']['am_queue'])==20
            and all(_uint(v)for v in q['proof']['am_queue'])and q['proof']['am_queue'][:2]==(2,0)
            and inp['native_frame']==q['proof'].get('native_frame')and type(q['proof'].get('task'))is dict
            and q['proof'].get('flags_hex')=='0000000001000000',
            'the real supplied virtual0/consumed queued25/original native AAFEON1 identity changed')
        parents=dict(input_sha256=_digest(inp),queued_output_sha256=_digest(q),afe_start_request_sha256=_digest(start),
            register_queue=q['proof']['register_queue'],am_queue=q['proof']['am_queue'],flags_hex=q['proof']['flags_hex'],task=deepcopy(q['proof']['task']))
        return s,parents

    def _word_is(self,value):
        word=self._word()
        return type(word)is tuple and len(word)==2 and all(type(v)is int for v in word)and word==(value,1)

    def _live(self):
        p=self._parents;task=p['task'];tcb=task['tcb']
        flags=bytearray.fromhex(p['flags_hex'])
        if self._flag_store:flags[4]=0
        _guard(self._word_is(0 if self._published else 1)
            and self._ordinary(FRAME_SP,0x48)==self._frame
            and self._ordinary(0x45B7C,40)==struct.pack('<10I',*p['register_queue'])
            and self._ordinary(0x45BAC,80)==struct.pack('<20I',*p['am_queue'])
            and self._ordinary(0x45B74,8)==flags
            and self._ordinary(0x40006594,4)==tcb.to_bytes(4,'little')
            and self._ordinary(tcb+12,12).hex()==task['header_hex']
            and int.from_bytes(self._ordinary(tcb+0x5C,4),'little')==task['entry']
            and int.from_bytes(self._ordinary(tcb+0x80,4),'little')==tcb,
            'native frame/queues/task/current bit0 changed while upper15 was opaque')

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if self.sequence_pending:_guard(False,'no additional peripheral read belongs to this confinement')
        if not self.enabled or address!=ADDRESS or pc!=READ_PC or self._issued:return None
        s,parents=self._sources()
        if parents is None:return None
        regs=tuple(self._regs(n)for n in range(15));flags=self._cpsr();tick=self._clock();inp=s['input']
        _guard(type(width)is int and width==2 and type(address)is int and type(pc)is int and self._regs(15)==READ_PC
            and all(_uint(v)for v in regs)and regs[:8]==(ADDRESS,0x1000,0,FRAME_SP,0x45B74,0x45B64,0,0)
            and regs[8:13]==inp['registers'][8:13]and regs[13:15]==(FRAME_SP,0x080D9785)
            and(sp is None or type(sp)is int and sp==FRAME_SP)and(r2 is None or type(r2)is int and r2==0)
            and type(flags)is int and flags==0x80000033 and _uint(tick,0xFFFFFFFFFFFFFFFF)
            and tick>inp['device_tick']and self._word_is(1),
            'only the fresh native H16 consumer with actual MCU bit0=1 has this proof')
        frame=self._ordinary(FRAME_SP,0x48)
        _guard(frame==struct.pack('<18I',*inp['native_frame']),'the actual input/queued25 copied frame changed')
        # Validate all live sources before retaining any admission state.
        task=parents['task'];tcb=task.get('tcb')
        _guard(_uint(tcb)and 4<=tcb<tcb+0x84<=0x100000 and not tcb&3
            and type(task.get('header_hex'))is str and len(task['header_hex'])==24
            and _uint(task.get('entry'))and type(task.get('self_link'))is int and task['self_link']==tcb,
            'native registered task metadata changed')
        self._entry,self._flags,self._frame,self._parents,self._read_tick=regs,flags,frame,parents,tick
        try:self._code(True);self._live()
        except Exception:
            self._entry=self._flags=self._frame=self._parents=self._read_tick=None
            raise
        self._issued,self._step=True,0
        return 1  # Representative only; all32768 upper15 values echo/clobber identically.

    def _expected(self,step):
        regs=list(self._entry);pc=PATH[step];flags=self._flags
        regs[1]=1
        if step>=1:regs[1]=0;flags=0x60000033
        if step>=2:flags=0x40000033
        if step>=5:regs[13]=FRAME_SP+0x18
        if step>=6:
            regs[4:7]=struct.unpack_from('<3I',self._frame,0x18);regs[13]=FRAME_SP+0x28
        if step>=7:regs[1]=self._parents['am_queue'][0]
        if step>=8:regs[0]=1;flags=0x33
        if step>=9:flags=0x60000033 if regs[1]==0 else 0x20000033
        return pc,tuple(regs),flags

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        wanted,regs,flags=self._expected(self._step)
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp))and pc==wanted and self._regs(15)==pc
            and tuple(self._regs(n)for n in range(15))==regs and(r0,r1,r2,sp)==(regs[0],regs[1],regs[2],regs[13])
            and cpsr==flags,'native registers/flags escaped the upper15 proof')
        if self._step>PATH.index(STORE_PC):_guard(self._published and self._board_store and self._global_store,'the actual AFE echo lacks both store observations')
        if self._step>PATH.index(FLAG_PC):_guard(self._flag_store,'native audio-off flag clear was not observed')
        self._code(True);self._live();self._last_pc=pc
        if self._step==len(PATH)-1:
            _,parents=self._sources()
            _guard(_same(parents,self._parents),
                'actual input/output ancestry changed before register/flag convergence')
            self._completed,self._step=True,None
        else:self._step+=1

    def _store_check(self,address,width,value,pc,flag=False):
        wanted=(FLAG_ADDRESS,1,0,FLAG_PC)if flag else(ADDRESS,2,0,STORE_PC)
        _guard(self.sequence_pending and all(type(v)is int for v in(address,width,value,pc))
            and(address,width,value,pc)==wanted and self._step==PATH.index(pc)+1 and self._regs(15)==pc,
            'only the native same-word echo and independent flag clear are permitted')
        _,regs,flags=self._expected(self._step-1)
        _guard(tuple(self._regs(n)for n in range(15))==regs and self._cpsr()==flags,'native store operands changed after its observation')
        self._live()

    def _publish(self):
        if not(self._board_store and self._global_store):return
        _guard(not self._published,'the same native echo cannot publish twice')
        p=dict(tag=TAG,source_sha256=_digest(self._parents),**{k:self._parents[k]for k in
            ('input_sha256','queued_output_sha256','afe_start_request_sha256')},read_device_tick=self._read_tick,
            device_tick=self._store_tick,entry_registers=self._entry,entry_cpsr=self._flags,
            native_frame=struct.unpack('<18I',self._frame),native_code_sha256=self._code(),
            source_known_value=1,known_mask=1,unknown_mask=65534,board_store_validated=True,global_store_observed=True)
        row=checked_clear_record(dict(address=ADDRESS,width=2,value=0,pc=STORE_PC,proof=p))
        self._record(request=deepcopy(row));self._receipt=row;self._published=True
        _guard(self._word_is(0),'the typed same-word bit0 publication changed physical uncertainty')

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.sequence_pending:return False
        self._store_check(address,width,value,pc)
        _guard(not self._board_store and(sp is None or type(sp)is int and sp==FRAME_SP),'duplicate or wrong-frame Board store')
        tick=self._clock();_guard(type(tick)is int and tick==self._read_tick+3,'actual Board store ordinal changed')
        _guard(self._store_tick is None or self._store_tick==tick,'independent store clocks disagree')
        self._store_tick=tick;self._board_store=True;self._publish();return True

    def observe_guest_write(self,address,width,value,*,pc):
        if not self.sequence_pending:return
        if address==FLAG_ADDRESS:
            self._store_check(address,width,value,pc,True)
            _guard(not self._flag_store and self._published,'flag clear requires the preceding actual published echo')
            tick=self._clock();_guard(type(tick)is int and tick==self._read_tick+4,'actual flag-clear ordinal changed')
            self._flag_store=True;self._flag_tick=tick;return
        self._store_check(address,width,value,pc)
        _guard(not self._global_store,'duplicate global same-word echo observation')
        tick=self._clock();_guard(type(tick)is int and tick==self._read_tick+3,'actual global store ordinal changed')
        _guard(self._store_tick is None or self._store_tick==tick,'independent echo clocks disagree')
        self._store_tick=tick;self._global_store=True;self._publish()

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,issued=self._issued,completed=self._completed,
            sequence_pending=self.sequence_pending,board_store_validated=self._board_store,global_store_observed=self._global_store,
            flag_store_observed=self._flag_store,published=self._published,read_device_tick=self._read_tick,
            flag_device_tick=self._flag_tick,captured_clear=deepcopy(self._receipt),captured_source=deepcopy(self._parents),
            known_mask=1,unknown_mask=65534,representative=0 if self._published else None,
            effects='native bit0 clear/flag output and CPU convergence only; no physical completion, IRQ, sample or new input')

    def validate_state(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid post-voice AFE bit0 confinement history')
        flags=(self.enabled,self._issued,self._completed,self._board_store,self._global_store,self._flag_store,self._published)
        valid(all(type(v)is bool for v in flags))
        if not self._issued:
            valid(not any(flags[2:])and all(v is None for v in(self._step,self._entry,self._flags,self._frame,self._parents,
                self._receipt,self._read_tick,self._store_tick,self._flag_tick,self._last_pc)));return
        valid(all(flags)and self._step is None and self._last_pc==GATE_PC
            and type(self._entry)is tuple and len(self._entry)==15 and all(_uint(v)for v in self._entry)
            and type(self._frame)is bytes and len(self._frame)==0x48 and type(self._parents)is dict and set(self._parents)==PARENT_KEYS
            and type(self._flags)is int and self._flags==0x80000033 and _uint(self._read_tick,0xFFFFFFFFFFFFFFFF)
            and type(self._store_tick)is int and self._store_tick==self._read_tick+3
            and type(self._flag_tick)is int and self._flag_tick==self._read_tick+4 and self._flag_tick<=self._clock())
        try:
            row=checked_clear_record(self._receipt);s,parents=self._sources()
        except Trap as exc:raise ValueError('Post-voice AFE clear lost its actual supplied input/source')from exc
        valid(parents is not None and _same(parents,self._parents)and s['input']['device_tick']<self._read_tick
            and self._entry[:8]==(ADDRESS,0x1000,0,FRAME_SP,0x45B74,0x45B64,0,0)
            and self._entry[8:13]==s['input']['registers'][8:13]and self._entry[13:15]==(FRAME_SP,0x080D9785)
            and struct.unpack('<18I',self._frame)==s['input']['native_frame'])
        p=row['proof']
        valid(p['source_sha256']==_digest(self._parents)
            and all(p[k]==parents[k]for k in('input_sha256','queued_output_sha256','afe_start_request_sha256'))
            and p['entry_registers']==self._entry and p['entry_cpsr']==self._flags and p['native_frame']==struct.unpack('<18I',self._frame)
            and p['native_code_sha256']==self._code()and p['read_device_tick']==self._read_tick and p['device_tick']==self._store_tick)
