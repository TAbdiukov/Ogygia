"""Repeatable, firmware-free observer microbenchmark using a synthetic valid TCB.

This measures host inspection only; it does not execute or replace guest code.
Run with the project Python. Results are written under artifacts/devices/lg-w5200/perf-rtos-probe.
"""
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from w5200.cpu import UnicornCPU
from w5200.native_rtos import NativeRtosObserver
from w5200.trace import Trace

out=Path('artifacts/devices/lg-w5200/perf-rtos-probe'); out.mkdir(parents=True,exist_ok=True)
trace=Trace(out)
cpu=UnicornCPU('TI925T',trace=trace)
u=cpu.uc
u.mem_map(0x08000000,0x20000)
def put(addr,value,size=4): u.mem_write(addr,value.to_bytes(size,'little'))
state=0x08008000; tcb=0x08009000; handle=0x0800A000
put(0x080077E8,state);put(state,1,1);put(state+0x14,tcb)
put(handle+0x13,0x50,1);put(handle+0x28,tcb);put(tcb+0xc,handle)
put(tcb+112,64);put(tcb+0x30,0x0114407F);put(tcb+0x34,0x08010000)
put(tcb+0x3c,0x2000);put(tcb+0x10,0)
reads=0
def read(address,size):
 global reads
 reads+=1
 return bytes(u.mem_read(address,size))
m=SimpleNamespace(read=read,cpu=cpu,uc=u,trace=trace,code_base=0x00FFFFF8)
n=NativeRtosObserver(m,descriptor_count=0,detailed=True)
def unbatched_reference_current():
 state=n._u32(n.state_global)
 if not state:return None
 mode=n._read(state,1)
 if not mode or not 0<mode[0]<0x80:return None
 tcb=n._u32(state+0x14)
 if not tcb:return None
 handle=n._u32(tcb+0xc)
 if not handle or n._read(handle+0x13,1)!=b'\x50':return None
 object_tcb=n._u32(handle+0x28)
 if not object_tcb or n._u32(object_tcb+0xc)!=handle:return None
 logical=n._u32(object_tcb+n.logical_id_offset)
 if logical is None or object_tcb!=tcb:return None
 return dict(handle=handle,tcb=tcb,logical_id=logical&255,entry=n._u32(tcb+0x30),native_saved_sp=n._u32(tcb+0x34),stack_size=n._u32(tcb+0x3c),native_status_word=n._u32(tcb+0x10),scheduler_state=state)
assert n.current()==unbatched_reference_current()
results={}
def bench(name,fn,count):
 global reads
 reads=0;start=time.perf_counter()
 for _ in range(count):fn()
 elapsed=time.perf_counter()-start
 results[name]=dict(iterations=count,seconds=elapsed,us_per_call=elapsed*1e6/count,guest_reads=reads)
bench('current_unbatched_reference',unbatched_reference_current,20000)
bench('current_batched',n.current,20000)
for reg,value in [(0,handle),(1,1),(2,0),(3,0),(13,0x08010000),(14,0x01050001)]:cpu.set_reg(reg,value)
cpu.branch(0x01040001)
def service():
 n._entry(u,0x00FEADA4,2,'semaphore_wait')
 cpu.set_reg(0,0)
 n._returned(u,0x01050000,2,None)
 cpu.set_reg(0,handle)
bench('semaphore_entry_and_return_detailed',service,5000)
bench('sampled_trace',lambda:trace('task','native_service_enter',target=1,task=64,args=[1,2,3,4],pc=3),50000)
trace.close()
print(json.dumps(results,indent=2))
(out/'benchmark.json').write_text(json.dumps(results,indent=2))
