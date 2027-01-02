"""One native mode2 clear; high fifteen SHERIF bits remain unknown.

Zero is only a register representative. The original instructions clear bit0,
echo the unknown upper lanes to the same port, then clobber the register and
flags before any branch can consume them. No DSP value or reply is supplied.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256
from .opaque_dsp_bit0_control import WINDOWS,READ_PC as OR_READ_PC


ADDRESS,READ_PC,STORE_PC,GATE_PC=0x5800037A,0x080ED036,0x080ED03C,0x08196AFC
MODE_ADDRESS,FRAME_SP,CLOBBER_VALUE=0x44378,0x40005C54,0x6B244
TASK,STACK_BASE,STACK_SIZE,TASK_ENTRY=0x25BF4,0x24BF8,0xFF8,0x081387B5
PATH=(0x080ED038,0x080ED03A,STORE_PC,0x080ED03E,0x080EFBB2,
      0x080EFBB4,0x08196AF8,0x08196AFA,GATE_PC)
ENTRY_FIXED=((0,0x58000360),(1,2),(4,MODE_ADDRESS),(5,0xFB34),
    (6,0),(10,0x400054B0),(11,0x25BEC),(12,0x08196C11),(13,FRAME_SP),(14,0x080EFBB3))
# The leaf preserves R2/R3 and never uses them. Both pairs occur in the same
# native L4 caller and still have to propagate exactly to the clobber.
SAVED_ARGUMENTS = ((0x80230000, 1), (0x2710, FRAME_SP+8))


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 opaque DSP bit0 clear: '+detail)


class OpaqueDSPBit0Clear:
    def __init__(self,firmware_data,*,memory_read,registers,sherif_snapshot,
                 word_known_mask,record_partial,enabled=False):
        if type(enabled)is not bool or any(not callable(fn)for fn in
                (memory_read,registers,sherif_snapshot,word_known_mask,record_partial)):
            raise ValueError('Opaque DSP clear requires a boolean and explicit native/authority callbacks')
        if not isinstance(firmware_data,(bytes,bytearray,memoryview)):
            raise ValueError('Opaque DSP clear requires the external unlocked image')
        self._image=bytes(firmware_data)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_SHA256:
            raise ValueError('Opaque DSP clear external image identity mismatch')
        self.enabled=enabled
        self._read,self._regs,self._sherif,self._mask,self._record=(memory_read,registers,
            sherif_snapshot,word_known_mask,record_partial)
        self._issued=self._completed=self._board_store=self._global_store=False
        self._step=self._entry=self._frame=self._known_hash=self._last_pc=self._source=None

    @property
    def sequence_pending(self):return self._step is not None

    @property
    def pending(self):return self.sequence_pending

    def _ordinary(self,address,size):
        guard(type(address)is int and type(size)is int and size>0 and any(lo<=address<address+size<=hi
            for lo,hi in ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'proof is outside bounded ordinary memory')
        data=self._read(address,size)
        guard(isinstance(data,(bytes,bytearray,memoryview))and len(data)==size,'incomplete proof bytes')
        return bytes(data)

    def _word(self,address):return int.from_bytes(self._ordinary(address,4),'little')

    def _code(self):
        for address,size in WINDOWS:
            offset=address-0x08000000
            guard(self._ordinary(address,size)==self._image[offset:offset+size],
                'native clear/caller/clobber source changed')

    def _metadata(self,known):
        state=self._sherif()
        guard(type(state)is dict and state.get('enabled')is True and state.get('active')is True
            and state.get('firmware_sha256')==UNLOCKED_SHA256,'active authoritative MCU handoff required')
        mask=self._mask(ADDRESS)
        guard(type(mask)is int and mask==known,'stale or unexpectedly known source lanes')
        digest=state.get('full_known_words_sha256')
        guard(type(digest)is str and len(digest)==64 and all(c in '0123456789abcdef'for c in digest)
            and (self._known_hash is None or digest==self._known_hash),'unrelated full-known data changed')
        if known:
            partial=state.get('partial_words',{}).get(ADDRESS)
            guard(type(partial)is dict and set(partial)=={'representative','known_mask','unknown_mask'}
                and all(type(v)is int for v in partial.values())
                and partial==dict(representative=0,known_mask=1,unknown_mask=0xFFFE),
                'bit0 must be known0 while every upper lane remains unknown')
        return digest

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if not self.enabled or address!=ADDRESS or self._issued or pc==OR_READ_PC:return None
        guard(all(type(v)is int for v in (address,width,pc,sp))
            and(width,pc,sp)==(2,READ_PC,FRAME_SP),'only this first native mode2 halfword read is proved')
        entry=tuple(self._regs(n)for n in range(15))
        guard(all(type(v)is int and 0<=v<=0xFFFFFFFF for v in entry)
            and all(entry[n]==v for n,v in ENTRY_FIXED)and self._regs(15)==READ_PC
            and entry[2:4] in SAVED_ARGUMENTS
            and(r2 is None or type(r2)is int and r2==entry[2]),'native mode2 operands/caller differ')
        guard(self._word(0x40006594)==TASK and self._word(TASK+0xC)==0x5441534B
            and self._ordinary(TASK+0x10,3)==b'L4\0'and self._word(TASK+0x24)==STACK_BASE
            and self._word(TASK+0x30)==STACK_SIZE and self._word(TASK+0x5C)==TASK_ENTRY
            and self._word(TASK+0x28)==entry[11] and self._ordinary(MODE_ADDRESS,1)==b'\2'
            and self._word(0xFB34+0x60)==1
            and all(self._word(sp+offset)==value for offset,value in
                ((4,0x0819A63B),(0x1C,0x080EF065),(0x34,0x0819A26B),
                 (0x3C,0x40000E63),(0x44,0x08127069))),
            'registered interrupted L4 task, native mode/callback or saved chain changed')
        self._code();digest=self._metadata(0);frame=self._ordinary(sp,0x50)
        self._entry,self._frame,self._known_hash=entry,frame,digest
        self._source=dict(mode=2,task_address=TASK,task_entry=TASK_ENTRY,stack_base=STACK_BASE,
            stack_size=STACK_SIZE,frame_sp=sp,frame_sha256=sha256(frame).hexdigest(),
            full_known_words_sha256=digest)
        self._issued,self._step=True,0
        return 0  # Representative only; all sixteen initial port bits stay unknown.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        guard(self.enabled,'a disabled pending sequence cannot advance')
        step=self._step;expected=list(self._entry)
        expected[0]=0x58000360 if step<5 else 2
        expected[1]=0 if step<7 else CLOBBER_VALUE
        expected[14]=0x080EFBB3 if step<6 else 0x080EFBB9
        flags=0x60000033 if step==0 else 0x80000033 if pc==GATE_PC else 0x40000033
        guard(all(type(v)is int for v in (pc,r0,r1,r2,cpsr,sp))and pc==PATH[step]
            and self._regs(15)==pc and sp==FRAME_SP
            and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and(r0,r1,r2)==tuple(expected[:3])and cpsr==flags,
            'native representative/register/flag path escaped before the clobber')
        self._code()
        guard(self._ordinary(FRAME_SP,0x50)==self._frame
            and self._ordinary(MODE_ADDRESS,1)==b'\2','native saved frame or mode changed')
        if step>=3:guard(self._board_store and self._global_store,'both actual store observations required')
        self._metadata(1 if self._global_store else 0);self._last_pc=pc
        if pc==GATE_PC:self._completed,self._step=True,None
        else:self._step+=1

    def _store(self,address,width,value,pc,sp):
        guard(self.enabled and self.sequence_pending and self._last_pc==STORE_PC
            and all(type(v)is int for v in (address,width,value,pc,sp))
            and(address,width,value,pc,sp)==(ADDRESS,2,0,STORE_PC,FRAME_SP),
            'only the exact same-port native clear echo may be stored')

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.sequence_pending:return False
        self._store(address,width,value,pc,sp)
        guard(not self._board_store,'duplicate Board store observation')
        self._board_store=True;return True

    def observe_guest_write(self,address,size,value,*,pc):
        if not self.sequence_pending:return
        self._store(address,size,value,pc,self._regs(13))
        guard(not self._global_store,'duplicate global store observation')
        self._record(value=0,pc=STORE_PC);self._global_store=True;self._metadata(1)

    def validate_state(self):
        def check(ok,detail):
            if not ok:raise ValueError('Invalid OT208 opaque DSP bit0 clear: '+detail)
        check(all(type(v)is bool for v in (self.enabled,self._issued,self._completed,
            self._board_store,self._global_store)),'untyped history flags')
        if not self._issued:
            check(not any((self._completed,self._board_store,self._global_store))
                and all(v is None for v in (self._step,self._entry,self._frame,self._known_hash,
                    self._last_pc,self._source)),'unissued owner contains history')
            return
        check(self.enabled and type(self._entry)is tuple and len(self._entry)==15
            and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in self._entry)
            and all(self._entry[n]==v for n,v in ENTRY_FIXED)
            and self._entry[2:4] in SAVED_ARGUMENTS
            and type(self._frame)is bytes and len(self._frame)==0x50
            and type(self._known_hash)is str and len(self._known_hash)==64
            and all(c in '0123456789abcdef'for c in self._known_hash),'native read/source history incomplete')
        check(self._source==dict(mode=2,task_address=TASK,task_entry=TASK_ENTRY,stack_base=STACK_BASE,
            stack_size=STACK_SIZE,frame_sp=FRAME_SP,frame_sha256=sha256(self._frame).hexdigest(),
            full_known_words_sha256=self._known_hash),'source receipt changed')
        check((self._completed and self._step is None and self._last_pc==GATE_PC
                and self._board_store and self._global_store)
            or(not self._completed and type(self._step)is int and 0<=self._step<len(PATH)),
            'echo/clobber stages are incomplete or inconsistent')
        if self._global_store:
            state=self._sherif();partial=state.get('partial_words',{}).get(ADDRESS)
            check(self._mask(ADDRESS)==1 and partial==dict(representative=0,known_mask=1,unknown_mask=0xFFFE),
                'authoritative bit0/unknown upper lanes changed')

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_SHA256,
            policy='OPAQUE CPU CLEAR ONLY: bit0 known0; upper fifteen lanes remain unknown',
            address=ADDRESS,read_pc=READ_PC,store_pc=STORE_PC,clobber_gate=GATE_PC,
            issued=self._issued,completed=self._completed,sequence_pending=self.sequence_pending,
            board_store_validated=self._board_store,global_store_observed=self._global_store,
            representative=0 if self._issued else None,known_mask=1 if self._global_store else 0,
            unknown_mask=0xFFFE if self._global_store else 0xFFFF,
            captured_source=deepcopy(self._source),physical_initial_word_and_dsp_mode='UNKNOWN')

    trace_snapshot=snapshot
