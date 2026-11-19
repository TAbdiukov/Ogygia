"""Confine an unknown H16 limiter-control word to its native OR1 echo.

The representative zero is never a physical/DSP reply. Only MCU-authored bit0
becomes known; upper fifteen lanes stay unknown after the actual same-port
store. Native code clobbers both affected registers before leaving the guard.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_wt_stop_service import _digest
from . import voice_limiter_standalone as standalone

ADDRESS,READ_PC,STORE_PC,GATE_PC=0x580003B6,0x080D91A6,0x080D91AA,0x08184E56
PATH=(0x080D91A8,STORE_PC,0x080D91AC,0x08184E40,0x08184E42,
    0x08184E44,0x08184E52,0x08184E54,GATE_PC)
WINDOWS=((0x080D918C,0x34),(0x08184E04,0x58))


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 opaque voice limiter bit0 set: '+detail)


class OpaqueVoiceLimiterBit0Set:
    def __init__(self,image,*,memory_read,registers,cpsr,voice_snapshot,wt_stop_snapshot,
                 sherif_snapshot,word_known_mask,record_partial,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Opaque voice limiter requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(fn)for fn in
            (memory_read,registers,cpsr,voice_snapshot,wt_stop_snapshot,sherif_snapshot,word_known_mask,record_partial)):
            raise ValueError('Opaque voice limiter requires boolean selection and explicit native/source callbacks')
        self._image=image;self.enabled=enabled
        self._read,self._regs,self._cpsr=memory_read,registers,cpsr
        self._voice,self._wt,self._sherif,self._mask,self._record=(voice_snapshot,wt_stop_snapshot,
            sherif_snapshot,word_known_mask,record_partial)
        self._issued=self._completed=self._board_store=self._global_store=self._published=False
        self._step=self._entry=self._flags=self._frame=self._source=self._known_hash=self._last_pc=None

    @property
    def sequence_pending(self):return self._step is not None

    @property
    def pending(self):return self.sequence_pending

    def _ordinary(self,address,size):
        guard(type(address)is int and type(size)is int and size>0 and any(lo<=address<address+size<=hi
            for lo,hi in((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'source lies outside bounded ordinary memory')
        data=self._read(address,size)
        guard(type(data)in(bytes,bytearray,memoryview)and len(data)==size,'ordinary source is incomplete')
        return bytes(data)

    def _code(self,live=True):
        hashes=[]
        for address,size in WINDOWS:
            data=self._image[address-0x08000000:address-0x08000000+size]
            guard(not live or self._ordinary(address,size)==data,'native OR/echo/callback clobber code changed')
            hashes.append(sha256(data).hexdigest())
        return hashes

    def _sources(self,initial=False):
        voice=self._voice()
        guard(type(voice)is dict and voice.get('enabled')is True
            and voice.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
            and type(voice.get('mcu_voice_requests'))is int and voice['mcu_voice_requests']==1
            and voice.get('pending_voice_operation_request')is True
            and type(voice.get('captured_requests'))is list and len(voice['captured_requests'])==1,
            'actual preceding pending VAFEON1 request is missing')
        request=voice['captured_requests'][0]
        guard(type(request)is dict and all(type(request.get(k))is int and request[k]==v for k,v in
            dict(address=0x80400000,width=2,value=1,pc=0x080D91A2,prior_authored_word=0).items())
            and type(request.get('registers'))is tuple and len(request['registers'])==16,
            'VAFEON source record changed')
        if type(self._source)is dict and 'standalone_voice_source'in self._source:
            proof=self._source['standalone_voice_source'];standalone.validate(self._image,request,proof)
            if proof['tag']==standalone.CLOSED_TAG:
                guard(standalone.closed_stop_reference(self._wt(),request,require_reopen=False)==proof['closed_stop_reference'],
                    'independent VoiceOn lost its earlier closed stop/dequeue history')
            return request,dict(voice_request_sha256=_digest(request),standalone_voice_source=deepcopy(proof))
        wt=self._wt()
        closed=standalone.closed_stop_reference(wt,request)
        if type(wt)is dict and (wt.get('request')is None or closed is not None):
            proof=standalone.capture(self,request,wt,closed=closed)
            return request,dict(voice_request_sha256=_digest(request),standalone_voice_source=proof)
        p=wt.get('pending_native_tone_on')if type(wt)is dict else None
        guard(type(p)is dict and type(p.get('admission'))is dict
            and type(p.get('consumer_store'))is dict and type(p.get('consumer_commit'))is dict
            and type(wt.get('request'))is dict
            and wt['request'].get('pending_tone_on_admission_sha256')==_digest(p['admission']),
            'native pending ToneOn dequeue/source is missing')
        if initial:
            guard(all(type(wt.get(k))is int and wt[k]==7 for k in
                ('issued_notifications','completed_native_tick_events','event_stage'))
                and wt.get('native_state2_observed')is False and wt.get('invalidating_stop_write')is None
                and p.get('state_store')is None and p.get('state_commit')is None,
                'this actual ToneOn callback is not awaiting its first state store')
        return request,dict(voice_request_sha256=_digest(request),stop_request_sha256=_digest(wt['request']),
            tone_admission_sha256=_digest(p['admission']),tone_consumer_commit_sha256=_digest(p['consumer_commit']))

    def _metadata(self,known):
        state=self._sherif();mask=self._mask(ADDRESS)
        guard(type(state)is dict and state.get('enabled')is True and state.get('active')is True
            and state.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
            and type(mask)is int and mask==known,'SHERIF authority or source knowledge changed')
        digest=state.get('full_known_words_sha256')
        guard(type(digest)is str and len(digest)==64 and all(c in '0123456789abcdef'for c in digest)
            and(self._known_hash is None or digest==self._known_hash),'unrelated known SHERIF data changed during confinement')
        if known:
            row=state.get('partial_words',{}).get(ADDRESS)
            guard(type(row)is dict and set(row)=={'representative','known_mask','unknown_mask'}
                and all(type(v)is int for v in row.values())
                and row==dict(representative=1,known_mask=1,unknown_mask=0xFFFE),'upper fifteen lanes were promoted or bit0 was lost')
        return digest

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if not self.enabled or address!=ADDRESS or self._issued:return None
        if self._mask(ADDRESS)==0xFFFF:
            return None  # An already authored whole word belongs to the normal latch owner.
        guard(all(type(v)is int for v in(address,width,pc,sp))and width==2 and pc==READ_PC,
            'only the proved unknown-word read/OR1/clobber path is owned')
        request,source=self._sources(True);entry=tuple(self._regs(n)for n in range(15));flags=self._cpsr()
        expected=list(request['registers'][:15]);expected[2]=ADDRESS
        guard(all(type(v)is int and 0<=v<=0xFFFFFFFF for v in entry)and entry==tuple(expected)
            and entry[0]==entry[1]==1 and entry[4]==0x45BAC and entry[13]==sp and entry[14]==0x08184E41
            and self._regs(15)==pc and(r2 is None or type(r2)is int and r2==ADDRESS)
            and type(flags)is int and 0<=flags<=0xFFFFFFFF and flags&0xC0000000==0,
            'actual native VAFEON-to-limiter operands or known input flags changed')
        frame=self._ordinary(sp,24)
        guard(frame[:8]==(0).to_bytes(4,'little')+(0x08184E05).to_bytes(4,'little')
            and frame[16:]==(0x45BAC).to_bytes(4,'little')+(0x080D977F).to_bytes(4,'little')
            and self._ordinary(0x45BAC,2)==b'\x10\0','native queued ToneOn caller/state changed')
        source.update(frame_sp=sp,frame_sha256=sha256(frame).hexdigest(),native_code_sha256=self._code())
        if 'standalone_voice_source'in source:standalone.live(self,source['standalone_voice_source'])
        known_hash=self._metadata(0)
        self._entry,self._flags,self._frame,self._source,self._known_hash=entry,flags,frame,source,known_hash
        self._issued,self._step=True,0
        return 0  # Register representative only; all sixteen initial lanes remain unknown.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        step=self._step;expected=list(self._entry);expected[0]=1 if step<4 else 0x10
        expected[1]=0 if step<8 else 2
        flags=self._flags if step<5 else(self._flags&0x0FFFFFFF)|0x20000000
        guard(self.enabled and all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp))
            and pc==PATH[step]and self._regs(15)==pc and sp==self._entry[13]
            and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and(r0,r1,r2)==tuple(expected[:3])and cpsr==flags,
            'unknown register or flags escaped the native same-port echo/clobber path')
        self._code();_,source=self._sources()
        guard(all(self._source[k]==v for k,v in source.items())
            and self._ordinary(sp,24)==self._frame and self._ordinary(0x45BAC,2)==b'\x10\0',
            'native source/frame changed before unknown registers were clobbered')
        if 'standalone_voice_source'in source:standalone.live(self,source['standalone_voice_source'])
        if step>=2:guard(self._board_store and self._global_store and self._published,'dual native store observations are incomplete')
        self._metadata(1 if self._published else 0);self._last_pc=pc
        if pc==GATE_PC:self._completed,self._step=True,None
        else:self._step+=1

    def _store(self,address,width,value,pc,sp):
        guard(self.enabled and self.sequence_pending and self._last_pc==STORE_PC
            and all(type(v)is int for v in(address,width,value,pc,sp))
            and(address,width,value,pc,sp)==(ADDRESS,2,1,STORE_PC,self._entry[13]),
            'only the native same-word OR1 echo can be published')
        guard(self._regs(15)==pc and self._regs(0)==1 and self._regs(2)==ADDRESS
            and self._regs(13)==sp and self._cpsr()==self._flags,
            'actual store operands/known flags changed after the instruction observer')
        self._code();_,source=self._sources()
        guard(all(self._source[k]==v for k,v in source.items())
            and self._ordinary(sp,24)==self._frame,'native source changed before partial publication')
        if 'standalone_voice_source'in source:standalone.live(self,source['standalone_voice_source'])
        self._metadata(1 if self._published else 0)

    def _publish(self):
        if self._board_store and self._global_store:
            guard(not self._published,'opaque partial output was replayed')
            self._record(value=1,pc=STORE_PC,voice_request_sha256=self._source['voice_request_sha256'])
            self._published=True;self._metadata(1)

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.sequence_pending:return False
        self._store(address,width,value,pc,sp);guard(not self._board_store,'duplicate Board observation')
        self._board_store=True;self._publish();return True

    def observe_guest_write(self,address,size,value,*,pc):
        if not self.sequence_pending:return
        self._store(address,size,value,pc,self._regs(13));guard(not self._global_store,'duplicate global observation')
        self._global_store=True;self._publish()

    def validate_state(self):
        def check(ok,detail):
            if not ok:raise ValueError('Invalid OT208 opaque voice limiter: '+detail)
        check(all(type(v)is bool for v in(self.enabled,self._issued,self._completed,self._board_store,self._global_store,self._published)),
            'untyped selection/history flags')
        if not self._issued:
            check(not any((self._completed,self._board_store,self._global_store,self._published))and all(v is None for v in
                (self._step,self._entry,self._flags,self._frame,self._source,self._known_hash,self._last_pc)),'unissued owner contains history')
            mask=self._mask(ADDRESS)
            check(type(mask)is int and mask in(0,0xFFFF),'unissued owner imported partial output without its receipt');return
        check(self.enabled and type(self._entry)is tuple and len(self._entry)==15 and type(self._frame)is bytes
            and len(self._frame)==24 and type(self._source)is dict and type(self._known_hash)is str
            and len(self._known_hash)==64,'captured native source is incomplete')
        request,source=self._sources()
        source.update(frame_sp=self._entry[13],frame_sha256=sha256(self._frame).hexdigest(),native_code_sha256=self._code(False))
        expected=list(request['registers'][:15]);expected[2]=ADDRESS
        check(self._source==source and self._entry==tuple(expected)and self._entry[:2]==(1,1)and self._entry[2]==ADDRESS
            and self._entry[13]==request['sp']and self._entry[14]==0x08184E41,'native source identity changed')
        check(type(self._flags)is int and 0<=self._flags<=0xFFFFFFFF and self._flags&0xC0000000==0
            and all(c in '0123456789abcdef'for c in self._known_hash),'captured flags or known-map digest changed')
        check(self._published==(self._board_store and self._global_store)
            and((self._completed and self._step is None and self._last_pc==GATE_PC and self._published)
                or(not self._completed and type(self._step)is int and 0<=self._step<len(PATH))),
            'dual-store/clobber progress is inconsistent')
        if self._published:
            row=self._sherif().get('partial_words',{}).get(ADDRESS)
            check(self._mask(ADDRESS)==1 and row==dict(representative=1,known_mask=1,unknown_mask=0xFFFE),
                'known bit0 or unknown upper lanes changed')

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='OPAQUE CPU OR1 ECHO ONLY; no initial limiter value or DSP result supplied',
            address=ADDRESS,read_pc=READ_PC,store_pc=STORE_PC,clobber_gate=GATE_PC,
            issued=self._issued,completed=self._completed,sequence_pending=self.sequence_pending,
            board_store_validated=self._board_store,global_store_observed=self._global_store,published=self._published,
            known_mask=1 if self._published else 0,unknown_mask=0xFFFE if self._published else 0xFFFF,
            representative=1 if self._published else None,captured_source=deepcopy(self._source),
            physical_limiter_state_samples_irqs_completion='UNKNOWN; none supplied')

    trace_snapshot=snapshot
