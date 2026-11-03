"""Explicit virtual board cut after the actual native final RTC command.

The command is not a physical acknowledgment. This host-only actuator neither
executes firmware nor writes CPU, RAM, MMIO, interrupts or persistence storage.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .shutdown_lifecycle import (HOOK_PCS,ENTRY_PC,DRIVER_ENTRY_PC,BEFORE_DRIVER_PC,
    PDN2,PDN2_PC,BBPU,BBPU_PC,STORAGE_FIELDS,digest)

CUT_PC=0x080DC688


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 virtual RTC power cut: '+detail)


def uint(value,bits=32):return type(value)is int and 0<=value<1<<bits


class VirtualRTCPowerOff:
    def __init__(self,image,*,memory_read,registers,cpsr,lifecycle_snapshot,rtc_snapshot,
                 storage_snapshot,instruction_clock,device_clock,enabled=False):
        if type(enabled)is not bool:raise ValueError('Virtual RTC power cut requires an explicit boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual RTC power cut requires the external unlocked image')
        callbacks=(memory_read,registers,cpsr,lifecycle_snapshot,rtc_snapshot,storage_snapshot,
            instruction_clock,device_clock)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Virtual RTC power cut requires actual native owner callbacks')
        (self._read,self._regs,self._cpsr,self._lifecycle,self._rtc,self._storage,self._instruction,self._clock)=callbacks
        self.enabled=enabled;self._receipt=None

    @property
    def powered_off(self):return self._receipt is not None

    @property
    def sequence_pending(self):return False

    def _ordinary(self,address,size):
        guard(type(address)is int and type(size)is int and size>0 and any(
            lo<=address<address+size<=hi for lo,hi in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'proof must be bounded ordinary memory')
        value=self._read(address,size)
        guard(isinstance(value,(bytes,bytearray,memoryview))and len(value)==size,'incomplete ordinary proof')
        return bytes(value)

    @staticmethod
    def _storage_view(storage,*,transaction):
        guard(type(storage)is dict and set(storage)==STORAGE_FIELDS
            and storage.get('nor_state')=='ARRAY'
            and all(uint(storage.get(k),64)for k in('pending_flash_windows','nor_program_requests','nor_erase_requests'))
            and storage['pending_flash_windows']==0
            and all(type(storage.get(k))is bool and storage[k]is False for k in
                ('codec_pending','security_nvram_pending','security_source_pending'))
            and storage.get('security_phase')in('unarmed','complete')
            and type(storage.get('device_transaction_pending'))is bool
            and storage['device_transaction_pending']is transaction
            and all(type(storage.get(k))is str and len(storage[k])==64
                and all(c in '0123456789abcdef'for c in storage[k])
                for k in('fs_volume_sha256','codec_registry_sha256')),
            'actual storage must be quiescent with typed volume/codec evidence')
        result=deepcopy(storage);result['device_transaction_pending']=False
        return result

    def _current(self):
        guard(type(self._image)is bytes and len(self._image)==0x400000
            and sha256(self._image).hexdigest()==UNLOCKED_IMAGE_SHA256,'external image backing changed')
        for address,size in((ENTRY_PC,0x34),(DRIVER_ENTRY_PC,0x50)):
            offset=address-0x08000000
            guard(self._ordinary(address,size)==self._image[offset:offset+size],
                'native storage/driver/RTC code or literals changed')
        lifecycle,rtc,storage=(fn()for fn in(self._lifecycle,self._rtc,self._storage))
        guard(type(lifecycle)is dict and lifecycle.get('enabled')is True
            and lifecycle.get('firmware_sha256')==UNLOCKED_IMAGE_SHA256
            and lifecycle.get('sequence_pending')is False and lifecycle.get('pending_rtc_preflight')is False,
            'actual continuous lifecycle owner is missing or busy')
        calls,commands,task=(lifecycle.get(k)for k in('calls','accepted_rtc_commands','task'))
        guard(type(calls)is list and len(calls)==len(HOOK_PCS)
            and all(type(row)is dict and type(row.get('pc'))is int and row['pc']==pc
                and uint(row.get('device_tick'),64)for row,pc in zip(calls,HOOK_PCS))
            and all(a['device_tick']<=b['device_tick']for a,b in zip(calls,calls[1:]))
            and type(commands)is list and len(commands)==2
            and type(task)is dict and set(task)=={'address','stack_base','stack_size','name_hex'}
            and all(uint(task.get(k))for k in('address','stack_base','stack_size'))
            and task['stack_size']>0 and type(task['name_hex'])is str and len(task['name_hex'])==16,
            'all seven real native checkpoints and their actual task must be retained')
        registers=[self._regs(n)for n in range(16)];flags=self._cpsr()
        instruction,tick=self._instruction(),self._clock()
        guard(all(uint(v)for v in registers)and registers[15]==CUT_PC
            and type(flags)is int and flags==0x20000033
            and uint(instruction,64)and instruction>0 and uint(tick,64)and instruction<=tick,
            'the actual post-store instruction, clock or flags changed')
        for row,address,pc,before,after,r0,r2 in(
                (commands[0],PDN2,PDN2_PC,0,0x80,0x80210040,0x10),
                (commands[1],BBPU,BBPU_PC,0x430E,0x4308,BBPU,4)):
            guard(type(row)is dict and all(type(row.get(k))is int and row[k]==v for k,v in
                    dict(address=address,width=2,pc=pc,value=after,before_word=before,after_word=after,
                        powerkey1=0xA357,powerkey2=0x67D2).items())
                and uint(row.get('device_tick'),64)
                and row.get('preceding_calls_sha256')==digest(calls)
                and row.get('source_task_sha256')==digest(task)
                and type(row.get('registers'))is list and len(row['registers'])==16
                and all(uint(v)for v in row['registers'])
                and row['registers'][0:3]==[r0,after,r2]
                and row['registers'][13]==registers[13]and row['registers'][15]==pc
                and type(row.get('sp'))is int and row['sp']==registers[13],
                'the two accepted halfword outputs lost their exact native request provenance')
        first,last=commands
        guard(calls[-1]['device_tick']<first['device_tick']<last['device_tick']==tick
            and registers[:15]==last['registers'][:15]
            and last.get('key_bbpu')==0x43 and type(last.get('key_bbpu'))is int
            and first.get('key_bbpu')is None
            and first.get('after_rtc_sha256')==last.get('before_rtc_sha256')
            and type(rtc)is dict and digest(rtc)==last.get('after_rtc_sha256'),
            'the current cut must be immediately after the same accepted BBPU store')
        words=rtc.get('registers')
        guard(type(words)is dict and all(type(words.get(a))is int and words[a]==v for a,v in
                ((PDN2,0x80),(BBPU,0x4308),(0x80210050,0xA357),(0x80210054,0x67D2))),
            'current RTC key/latch authority differs from the actual command')
        guard(self._storage_view(storage,transaction=False)==
                self._storage_view(calls[-2].get('storage'),transaction=False)==
                self._storage_view(first.get('storage'),transaction=True)==
                self._storage_view(last.get('storage'),transaction=True),
            'storage changed after the native pre-driver and final command receipts')
        pointer=int.from_bytes(self._ordinary(0x40006594,4),'little')
        current_task=self._ordinary(pointer,0x34)
        word=lambda offset:int.from_bytes(current_task[offset:offset+4],'little')
        guard(pointer==task['address']and word(0xC)==0x5441534B
            and current_task[0x10:0x18].hex()==task['name_hex']
            and(word(0x24),word(0x30))==(task['stack_base'],task['stack_size'])
            and self._ordinary(0x96A3D,1)==b'\1'
            and type(calls[0].get('registers'))is list and len(calls[0]['registers'])==16
            and all(uint(v)for v in calls[0]['registers'])
            and type(calls[-1].get('registers'))is list and len(calls[-1]['registers'])==16
            and all(uint(v)for v in calls[-1]['registers'])
            and registers[13]==calls[0]['registers'][13]-16
            and task['stack_base']<=registers[13]<registers[13]+16<=task['stack_base']+task['stack_size']
            and self._ordinary(registers[13],8)==struct.pack('<2I',calls[-1]['registers'][7],0x080806C9)
            and self._ordinary(registers[13]+8,8)==struct.pack('<2I',calls[0]['registers'][7],calls[0]['registers'][14]),
            'current native TASK, shutdown request or two PUSH/return frames changed')
        return dict(source='explicit-virtual-board-cut-after-native-rtc-command',pc=CUT_PC,width=2,
            instruction_clock=instruction,device_tick=tick,registers=registers,cpsr=flags,
            lifecycle_sha256=digest(lifecycle),rtc_sha256=digest(rtc),storage_sha256=digest(storage),
            native_calls_sha256=digest(calls),native_commands_sha256=digest(commands),
            native_task_sha256=digest(task),native_frame_sha256=sha256(self._ordinary(registers[13],16)).hexdigest())

    def observe_instruction(self,pc,width=2):
        if not self.enabled:return False
        guard(not self.powered_off,'the virtual board is already off; another cut cannot be issued')
        if pc!=CUT_PC:return False
        guard(type(pc)is int and type(width)is int and width==2,'only the exact post-store halfword boundary is supported')
        self._receipt=self._current()
        return True

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='EXPLICIT VIRTUAL BOARD POWER CUT after accepted native BBPU command; no physical acknowledgment',
            powered_off=self.powered_off,power_off_events=int(self.powered_off),sequence_pending=False,
            cut_pc=CUT_PC,receipt=deepcopy(self._receipt),
            hardware_replies_guest_writes_irqs_and_storage_flushes=0,
            physical_pmic_acknowledgment='UNKNOWN; no reply or completion invented')

    trace_snapshot=snapshot

    def validate_state(self):
        if type(self.enabled)is not bool:raise ValueError('Virtual RTC power-cut policy is untyped')
        if self._receipt is None:return
        if not self.enabled or type(self._receipt)is not dict:
            raise ValueError('Virtual board-off receipt lacks its explicit selected policy')
        try:guard(self._current()==self._receipt,'closed board-off receipt or current boundary/source changed')
        except (Trap,KeyError,TypeError,IndexError)as error:
            raise ValueError('Invalid OT208 virtual RTC power cut: '+str(error))from error
