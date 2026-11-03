"""One native shutdown SIMON mask using the retained virtual OFF0 controls.

Only the existing selected model's R/W low2 are represented. Physical CONT
readback stays unknown; no new command, SIM status, reply, timing or IRQ exists.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_shutdown_wt_stop import matches
from .opaque_sim_status import SIM_ENTRY,SIM_STACK,SIM_STACK_SIZE

ADDRESS,READ_PC,SHIFT_PC,GATE_PC=0x80140000,0x0817EE8A,0x0817EE8C,0x0817EE8E
FRAME_SP,CALLER=0x247D4,0x080F6DD9
WINDOWS=((0x0817EE84,0xB4),(0x080F6DC8,0x20))
ENTRY_REGISTERS=(0x20000013,0xA57,0x80000304,0x08210010,0xA7C48,0xE6EC,ADDRESS,
    0,0,0,SIM_STACK,0x2485C,0x40001B75,FRAME_SP,CALLER,READ_PC)


def guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 shutdown retained SIMOFF probe: '+detail)


class OpaqueShutdownSIMOffProbe:
    def __init__(self,image,*,memory_read,diagnostic_memory_read,registers,sim_snapshot,
                 retry_snapshot,final_zero_snapshot,cleanup_snapshot,lifecycle_snapshot,enabled=False):
        if type(enabled)is not bool:raise ValueError('Shutdown SIM probe needs an explicit boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Shutdown SIM probe requires the external unlocked image')
        callbacks=(memory_read,diagnostic_memory_read,registers,sim_snapshot,retry_snapshot,
            final_zero_snapshot,cleanup_snapshot,lifecycle_snapshot)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Shutdown SIM probe requires retained native owners')
        (self._read,self._diagnostic_read,self._regs,self._sim,self._retry,self._zero,self._cleanup,self._lifecycle)=callbacks
        self.enabled=enabled;self._issued=False
        self._entry=self._frame=self._proof=self._flags=self._next=None

    @property
    def sequence_pending(self):return self._next is not None

    def _ordinary(self,address,size):
        guard(type(address)is int and type(size)is int and size>0 and any(
            begin<=address<address+size<=end for begin,end in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'evidence must be bounded ordinary memory')
        data=self._read(address,size)
        guard(isinstance(data,(bytes,bytearray,memoryview))and len(data)==size,'incomplete ordinary evidence')
        return bytes(data)

    def _code(self):
        for address,size in WINDOWS:
            offset=address-0x08000000
            guard(self._ordinary(address,size)==self._image[offset:offset+size],
                'native SIMOFF helper, literal or caller changed')

    def _context(self):
        self._code()
        pointer=int.from_bytes(self._ordinary(0x40006594,4),'little')
        guard(pointer==0x24860,'the actual shutdown SIM task changed')
        task=self._ordinary(pointer,0x60)
        word=lambda offset:int.from_bytes(task[offset:offset+4],'little')
        guard(word(0xC)==0x5441534B and task[0x10:0x14]==b'SIM\0'
            and word(0x24)==SIM_STACK and word(0x30)==SIM_STACK_SIZE and word(0x5C)==SIM_ENTRY
            and self._ordinary(FRAME_SP+0x24,4)==struct.pack('<I',CALLER)
            and self._ordinary(0x96A38,8)==bytes.fromhex('0000000000010000')
            and self._ordinary(0x712C6,4)==bytes(4)
            and self._ordinary(0x12748,2)==b'\2\0',
            'native shutdown flags, stopped asset, screens or saved SIM frame changed')

    def _proof_now(self):
        sim,retry,zero,cleanup=(fn()for fn in(self._sim,self._retry,self._zero,self._cleanup))
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        guard(matches(sim,dict(base=ADDRESS,access_width=2,irq_enable=64,disable_writes=1,
                accepted_active_commands=3,last_write_pc=0x080F6EB4))
            and matches(sim.get('control_knowledge'),dict(accepted_writes=12,known_mask=0,known_value=None))
            and matches(retry,common|dict(phase='finished',epoch_id=3,irq_asserted=False))
            and type(retry.get('completed_epochs'))is list and len(retry['completed_epochs'])==3,
            'all original finite startup attempts and unchanged unknown physical CONT authority are required')
        shutdown=retry.get('current_deactivation')
        guard(matches(shutdown,common|dict(epoch_id=3,phase='retired',retired_after_cleanup=True,
                native_result3_verified=True,off_store_pc=0x0817EEBA,off_post_pc=0x0817EEBC,
                off_board_store_validated=True,off_global_store_observed=True,virtual_events=1,
                virtual_status_inputs=1,irq_asserted=False))
            and retry['completed_epochs'][-1].get('deactivation')==shutdown
            and type(retry.get('zero_probes'))is list and len(retry['zero_probes'])==2
            and [r.get('kind')for r in retry['zero_probes']]==['new-worker','final']
            and all(matches(r,dict(issued=True,completed=True,sequence_pending=False,modeled_rw_mask=3,
                modeled_rw_value=0,physical_full_control_known_mask=0))for r in retry['zero_probes']),
            'last real OFF0 and both original masked probes must remain completed, not reset')
        guard(matches(zero,common|dict(program_serial=13,resource_id=0x99,mcu_final_zero_requests=1))
            and matches(cleanup,common|dict(program_serial=13,resource_id=0x99,issued=True,completed=True,
                operation_board_store_validated=True,operation_global_store_observed=True,
                ordinary_flag_store_observed=True,known_mask=1,unknown_mask=0xFFFE))
            and cleanup.get('operation_partial_word')==dict(representative=0,known_mask=1,unknown_mask=0xFFFE),
            'the distinct actual resource99 final cleanup must already be complete')
        return deepcopy(dict(sim=sim,retry=retry,zero=zero,cleanup=cleanup))

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if not self.enabled:return None
        guard(not self.sequence_pending,'unexpected device read before the native scalar mask')
        if address!=ADDRESS or self._issued:return None
        # Normal startup keeps its original finite actors and input budgets.
        if self._cleanup().get('completed')is not True:return None
        guard(all(type(v)is int for v in(address,width,pc,sp))
            and(address,width,pc,sp)==(ADDRESS,2,READ_PC,FRAME_SP),
            'only the actual later shutdown halfword probe is supported')
        self._context();proof=self._proof_now()
        lifecycle=self._lifecycle()
        guard(type(lifecycle)is dict and lifecycle.get('enabled')is True and lifecycle.get('calls')==[]
            and lifecycle.get('accepted_rtc_commands')==[],
            'this probe must precede the final NV/disk/RTC shutdown sequence')
        entry=tuple(self._regs(n)for n in range(16))
        guard(entry==ENTRY_REGISTERS and all(type(v)is int for v in entry)
            and(r2 is None or type(r2)is int and r2==entry[2]),'actual shutdown SIM operands changed')
        frame=self._diagnostic_read(FRAME_SP,0x30)
        guard(isinstance(frame,(bytes,bytearray,memoryview))and len(frame)==0x30,
            'the diagnostic frame is incomplete; opaque slots are not released')
        self._entry,self._frame,self._proof=entry,bytes(frame),proof
        self._issued,self._next=True,SHIFT_PC
        return 0  # Retained modeled R/W low2 only; upper14 die at native LSLS31.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        guard(type(pc)is int and pc==self._next and all(type(v)is int for v in(r0,r1,r2,cpsr,sp)),
            'unknown lanes left the exact mask sequence')
        expected=list(self._entry);expected[0]=0;expected[15]=pc
        guard(tuple(self._regs(n)for n in range(16))==tuple(expected)
            and(r0,r1,r2,sp)==(0,expected[1],expected[2],FRAME_SP)
            and cpsr&0xFF==0x33 and self._diagnostic_read(FRAME_SP,0x30)==self._frame
            and self._proof_now()==self._proof,'native operands, frame or retained command history changed')
        self._code()
        if pc==SHIFT_PC:self._flags,self._next=cpsr,GATE_PC
        else:
            guard(cpsr==((self._flags&~0xE0000000)|0x40000000),
                'LSLS31 did not establish known NZC from retained low2')
            self._next=None

    def observe_guest_write(self,*args,**kwargs):
        guard(not self.sequence_pending,'no guest write is part of this store-free mask')

    def write_override(self,*args,**kwargs):
        guard(not self.sequence_pending,'no device output is part of this store-free mask')
        return False

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU CONFINEMENT: retained virtual OFF0 low2; no additional command/status/input/event',
            address=ADDRESS,read_pc=READ_PC,clobber_gate=GATE_PC,issued=self._issued,
            completed=self._issued and not self.sequence_pending,sequence_pending=self.sequence_pending,
            frame_sp=FRAME_SP if self._issued else None,modeled_rw_mask=3,modeled_rw_value=0,
            physical_full_control_known_mask=0,unknown_mask=0xFFFC,
            guest_writes_card_data_irqs_and_new_virtual_inputs=0)

    trace_snapshot=snapshot

    def validate_state(self):
        if type(self.enabled)is not bool or type(self._issued)is not bool:
            raise ValueError('Invalid shutdown SIM probe policy/history flags')
        if not self._issued:
            if any(v is not None for v in(self._entry,self._frame,self._proof,self._flags,self._next)):
                raise ValueError('Unissued shutdown SIM probe contains mask history')
            return
        if not(self.enabled and type(self._entry)is tuple and len(self._entry)==16
            and all(type(v)is int for v in self._entry)and self._entry==ENTRY_REGISTERS
            and type(self._frame)is bytes and len(self._frame)==0x30 and type(self._proof)is dict
            and self._next in(None,SHIFT_PC,GATE_PC)
            and(self._next==SHIFT_PC and self._flags is None or type(self._flags)is int)):
            raise ValueError('Shutdown SIM probe lost its actual scalar/frame history')
        try:guard(self._proof_now()==self._proof,'shutdown SIM source history changed')
        except Trap as error:raise ValueError(str(error))from error
