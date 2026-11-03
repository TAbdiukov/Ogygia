"""Passive receipts for native storage-return and RTC power-command code.

No call is executed by this observer, and no return is interpreted as success.
Even the final RTC receipt is a CPU-authored command, not physical power-off.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ENTRY_PC, BEFORE_NVRAM_PC = 0x0808069C, 0x080806A8
NVRAM_RETURN_PC, CLEAR_RETURN_PC, FS_RETURN_PC = 0x080806AC, 0x080806B0, 0x080806B4
BEFORE_DRIVER_PC, DRIVER_ENTRY_PC = 0x080806C4, 0x080DC644
HOOK_PCS=(ENTRY_PC,BEFORE_NVRAM_PC,NVRAM_RETURN_PC,CLEAR_RETURN_PC,FS_RETURN_PC,BEFORE_DRIVER_PC,DRIVER_ENTRY_PC)
PDN2,BBPU=0x8021005C,0x80210000
PDN2_PC,BBPU_PC=0x080DC672,0x080DC686
STORAGE_FIELDS={'nor_state','pending_flash_windows','nor_program_requests','nor_erase_requests',
    'codec_pending','security_nvram_pending','security_source_pending','security_phase',
    'device_transaction_pending','fs_volume_sha256','codec_registry_sha256'}


def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 native shutdown lifecycle: '+detail)


class NativeShutdownLifecycle:
    hook_pcs=HOOK_PCS

    def __init__(self,image,*,memory_read,registers,device_clock,rtc_snapshot,storage_snapshot,enabled=False):
        if type(enabled) is not bool or any(not callable(f)for f in
                (memory_read,registers,device_clock,rtc_snapshot,storage_snapshot)):
            raise ValueError('Shutdown lifecycle requires a boolean and actual native owner callbacks')
        if not isinstance(image,(bytes,bytearray,memoryview)):
            raise ValueError('Shutdown lifecycle requires the external unlocked image')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Shutdown lifecycle external image identity mismatch')
        self.enabled=enabled
        self._read,self._regs,self._clock,self._rtc,self._storage=(memory_read,registers,device_clock,rtc_snapshot,storage_snapshot)
        self._entry=self._task=self._pre_drv_storage=self._driver_entry=self._pending_rtc=None
        self._calls=[]
        self._rtc_commands=[]

    @property
    def sequence_pending(self):return False

    def _ordinary(self,a,n):
        guard(type(a) is int and type(n) is int and n>0 and any(lo<=a<a+n<=hi for lo,hi in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))), 'proof is outside ordinary memory')
        b=self._read(a,n)
        guard(isinstance(b,(bytes,bytearray,memoryview))and len(b)==n,'ordinary proof bytes are incomplete')
        return bytes(b)

    def _word(self,a):return struct.unpack('<I',self._ordinary(a,4))[0]

    def _code(self):
        for a,n in ((ENTRY_PC,0x34),(DRIVER_ENTRY_PC,0x50)):
            i=a-0x08000000
            guard(self._ordinary(a,n)==self._image[i:i+n],'native shutdown, storage caller or RTC RMW code changed')

    def _task_context(self):
        task=self._word(0x40006594)
        guard(self._word(task+0xC)==0x5441534B,'actual current native TASK marker is missing')
        base,size=self._word(task+0x24),self._word(task+0x30)
        guard(size>0 and not base&3 and any(lo<=base<base+size<=hi for lo,hi in
            ((0,0x100000),(0x40000000,0x4000A000))),'native task stack bounds are invalid')
        return dict(address=task,stack_base=base,stack_size=size,name_hex=self._ordinary(task+0x10,8).hex())

    def _storage_state(self):
        s=deepcopy(self._storage())
        guard(type(s) is dict and set(s)==STORAGE_FIELDS
            and type(s['nor_state']) is str and all(type(s[k])is int and s[k]>=0 for k in
                ('pending_flash_windows','nor_program_requests','nor_erase_requests'))
            and all(type(s[k])is bool for k in ('codec_pending','security_nvram_pending','security_source_pending','device_transaction_pending'))
            and (s['security_phase']is None or type(s['security_phase'])is str)
            and all(s[k]is None or type(s[k])is str and len(s[k])==64
                and all(c in '0123456789abcdef'for c in s[k]) for k in ('fs_volume_sha256','codec_registry_sha256')),
            'storage owner metadata is incomplete or untyped')
        return s

    @staticmethod
    def _quiescent(s):
        return (s['nor_state']=='ARRAY' and s['pending_flash_windows']==0 and not any(s[k]for k in
            ('codec_pending','security_nvram_pending','security_source_pending','device_transaction_pending'))
            and s['security_phase']in ('unarmed','complete'))

    def _tick(self):
        tick=self._clock()
        last=(self._rtc_commands[-1]['device_tick']if self._rtc_commands else self._calls[-1]['device_tick']if self._calls else 0)
        guard(type(tick)is int and tick>=last,'device clock moved backward or is untyped')
        return tick

    def _registers(self):
        r=[self._regs(i)for i in range(16)]
        guard(all(type(v)is int and 0<=v<=0xFFFFFFFF for v in r),'native register proof is untyped')
        return r

    def _context(self,sp,*,driver=False):
        guard(self._entry is not None and self._task_context()==self._task
            and self._ordinary(0x96A3D,1)==b'\1','shutdown entry/task/request history is missing or changed')
        expected_sp=self._entry['registers'][13]-(16 if driver else 8)
        guard(sp==expected_sp and self._task['stack_base']<=sp
            and self._ordinary(self._entry['registers'][13]-8,8)==struct.pack('<2I',
                self._entry['registers'][7],self._entry['registers'][14]),
            'native shutdown PUSH/frame/return chain changed')
        if driver:
            guard(self._driver_entry is not None and self._ordinary(sp,8)==struct.pack('<2I',
                self._driver_entry['registers'][7],0x080806C9),'native driver PUSH/return chain changed')

    def observe_instruction(self,pc,**context):
        if not self.enabled or pc not in HOOK_PCS:return
        guard(type(pc)is int and self._regs(15)==pc and self._pending_rtc is None,
              'native checkpoint PC or unaccepted RTC transaction changed')
        self._code();r=self._registers();storage=self._storage_state();tick=self._tick()
        index=len(self._calls)
        if index and pc==self._calls[-1]['pc']:
            # A normal archive can pause in this code hook before the original
            # instruction executes. Re-entering that exact, unchanged boundary
            # must not mint a second call/return receipt. Device ticks advance
            # with every native admission, so a later duplicate still rejects.
            prior=self._calls[-1]
            frame=self._ordinary(r[13]-16 if index==1 else r[13],16 if index==1 else 8).hex()
            guard(not self._rtc_commands and tick==prior['device_tick']
                and r==prior['registers']and storage==prior['storage']
                and frame==prior['observed_frame_hex']and self._task_context()==self._task
                and self._ordinary(0x96A3D,1)==b'\1',
                'a repeated checkpoint is not the exact saved pre-instruction boundary')
            if index>1:self._context(r[13])
            return False
        guard(index<len(HOOK_PCS)and pc==HOOK_PCS[index],'shutdown checkpoints are missing, repeated or reordered')
        if index==0:
            task=self._task_context()
            guard(self._ordinary(0x96A3D,1)==b'\1' and task['stack_base']<=r[13]-16<r[13]<=task['stack_base']+task['stack_size']
                and not r[13]&3 and r[14]&1 and 0x08000000<=r[14]<0x08400000,
                'native shutdown request, stack or caller is unproved')
        else:
            self._context(r[13])
            guard(all(r[i]==self._entry['registers'][i]for i in range(4,12)),
                  'native callee-saved shutdown registers changed')
            if pc==DRIVER_ENTRY_PC:guard(r[14]==0x080806C9,'native power driver callsite changed')
        if pc==BEFORE_DRIVER_PC:
            guard(self._quiescent(storage),'pre-driver storage remains busy; returned calls are not a drain-success claim')
        row=dict(pc=pc,device_tick=tick,registers=r,raw_return_r0=r[0],storage=storage,
            observed_frame_hex=self._ordinary(r[13]-16 if index==0 else r[13],16 if index==0 else 8).hex())
        if index==0:
            self._entry=deepcopy(row);self._task=task
        if pc==BEFORE_DRIVER_PC:self._pre_drv_storage=deepcopy(storage)
        if pc==DRIVER_ENTRY_PC:self._driver_entry=deepcopy(row)
        self._calls.append(row)

    def preflight_rtc_write(self,address,width,value,*,pc,sp=None):
        if not self.enabled:return False
        if pc not in (PDN2_PC,BBPU_PC):return False
        guard(all(type(v)is int for v in (address,width,value,pc,sp))and width==2 and 0<=value<=0xFFFF
            and (address,pc)==((PDN2,PDN2_PC)if not self._rtc_commands else (BBPU,BBPU_PC))
            and self._pending_rtc is None and len(self._rtc_commands)<2
            and len(self._calls)==len(HOOK_PCS),'RTC command lacks continuously observed storage-return/driver history')
        self._code();self._context(sp,driver=True);r=self._registers()
        guard(r[15]==pc and r[13]==sp and r[0]==(0x80210040 if address==PDN2 else BBPU)
            and r[1]==value and r[2]==(0x10 if address==PDN2 else 4),'RTC command operands differ from native RMW')
        rtc=deepcopy(self._rtc());words=rtc.get('registers')if type(rtc)is dict else None
        guard(type(words)is dict and all(type(words.get(a))is int and 0<=words[a]<=0xFFFF for a in
            (PDN2,BBPU,0x80210050,0x80210054)) and words[0x80210050]==0xA357 and words[0x80210054]==0x67D2,
            'native RTC power-key/configuration latches are unproved')
        expected=((words[PDN2]|0x80)&~0x10)if address==PDN2 else ((words[BBPU]|0x4308)&~6)
        guard(value==expected,'RTC word is not the actual unchanged native RMW formula')
        self._pending_rtc=dict(address=address,width=width,value=value,pc=pc,sp=sp,registers=r,
            device_tick=self._tick(),before_rtc=rtc,storage=self._storage_state(),
            preceding_calls_sha256=digest(self._calls),source_task_sha256=digest(self._task))
        return True

    def observe_rtc_write(self,address,width,value,*,pc,sp=None):
        if not self.enabled or self._pending_rtc is None:return
        pending=self._pending_rtc
        self._code();self._context(sp,driver=True)
        guard((address,width,value,pc,sp)==tuple(pending[k]for k in ('address','width','value','pc','sp'))
            and self._registers()==pending['registers']and self._tick()==pending['device_tick'],
            'accepted RTC output differs from its native preflight')
        expected=deepcopy(pending['before_rtc']);expected['registers'][address]=value
        guard(self._rtc()==expected,'normal RTC owner did not accept exactly this native latch write')
        row={k:deepcopy(v)for k,v in pending.items()if k!='before_rtc'}
        row.update(before_rtc_sha256=digest(pending['before_rtc']),after_rtc_sha256=digest(expected),
            before_word=pending['before_rtc']['registers'][address],after_word=value,
            powerkey1=expected['registers'][0x80210050],powerkey2=expected['registers'][0x80210054],
            key_bbpu=(value>>8)&255 if address==BBPU else None)
        self._rtc_commands.append(row);self._pending_rtc=None

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='PASSIVE native shutdown call/RTC-command receipts; no call, flush, input or power-off supplied',
            task=deepcopy(self._task),calls=deepcopy(self._calls),accepted_rtc_commands=deepcopy(self._rtc_commands),
            pending_rtc_preflight=self._pending_rtc is not None,sequence_pending=False,
            native_storage_returns='rawR0 recorded; not interpreted as success',
            physical_pmic_off_and_storage_drain_success='UNKNOWN; no off event or completion synthesized')

    trace_snapshot=snapshot

    def validate_state(self):
        def check(ok,why):
            if not ok:raise ValueError('Invalid OT208 native shutdown lifecycle: '+why)
        check(type(self.enabled)is bool and type(self._calls)is list and type(self._rtc_commands)is list,
              'observer state flags/records are untyped')
        check(self._pending_rtc is None,'archive interrupts an unaccepted RTC transaction')
        check(len(self._calls)<=len(HOOK_PCS)and len(self._rtc_commands)<=2,'one native path only')
        if not self._calls:
            check(self._entry is self._task is self._pre_drv_storage is self._driver_entry is None
                and not self._rtc_commands,'unobserved path contains reconstructed receipts')
            return
        check(self.enabled and self._entry==self._calls[0]and type(self._task)is dict,'entry/task provenance missing')
        check(set(self._task)=={'address','stack_base','stack_size','name_hex'}
            and all(type(self._task[k])is int for k in ('address','stack_base','stack_size'))
            and self._task['stack_size']>0 and type(self._task['name_hex'])is str
            and len(self._task['name_hex'])==16,'saved native task proof is untyped')
        for i,row in enumerate(self._calls):
            check(type(row)is dict and row.get('pc')==HOOK_PCS[i]and type(row.get('device_tick'))is int
                and type(row.get('registers'))is list and len(row['registers'])==16
                and row['device_tick']>=0 and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in row['registers'])
                and row['registers'][15]==HOOK_PCS[i]
                and row.get('raw_return_r0')==row['registers'][0]
                and (not i or row['device_tick']>=self._calls[i-1]['device_tick']),'native call chronology is invalid')
            check(type(row.get('observed_frame_hex'))is str and len(row['observed_frame_hex'])==(32 if i==0 else 16)
                and all(c in '0123456789abcdef'for c in row['observed_frame_hex'])
                and row['registers'][13]==self._entry['registers'][13]-(8 if i else 0)
                and (not i or row['observed_frame_hex']==struct.pack('<2I',
                    self._entry['registers'][7],self._entry['registers'][14]).hex()),'saved native PUSH frame changed')
        check((self._pre_drv_storage==self._calls[5]['storage']and self._quiescent(self._pre_drv_storage))
            if len(self._calls)>5 else self._pre_drv_storage is None,'pre-driver storage receipt changed')
        check(self._driver_entry==self._calls[6]if len(self._calls)>6 else self._driver_entry is None,
              'native driver entry receipt changed')
        for i,row in enumerate(self._rtc_commands):
            a,pc=(PDN2,PDN2_PC)if i==0 else (BBPU,BBPU_PC)
            check(len(self._calls)==len(HOOK_PCS)and type(row)is dict and row.get('address')==a
                and row.get('width')==2 and row.get('pc')==pc and type(row.get('value'))is int
                and row.get('preceding_calls_sha256')==digest(self._calls)
                and row.get('source_task_sha256')==digest(self._task)
                and type(row.get('device_tick'))is int
                and row['device_tick']>=(self._rtc_commands[i-1]['device_tick']if i else self._calls[-1]['device_tick'])
                and type(row.get('registers'))is list and len(row['registers'])==16
                and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in row['registers'])
                and row['registers'][15]==pc and row.get('sp')==self._entry['registers'][13]-16
                and row['registers'][13]==row['sp']and row['registers'][1]==row['value']
                and all(type(row.get(k))is str and len(row[k])==64
                    and all(c in '0123456789abcdef'for c in row[k]) for k in ('before_rtc_sha256','after_rtc_sha256'))
                and type(row.get('before_word'))is int and 0<=row['before_word']<=0xFFFF
                and row.get('after_word')==row['value']
                and row['value']==(((row['before_word']|0x80)&~0x10)if i==0 else ((row['before_word']|0x4308)&~6))
                and row.get('powerkey1')==0xA357 and row.get('powerkey2')==0x67D2
                and (i==0 or row.get('key_bbpu')==0x43),'RTC receipt lost accepted native output provenance')
