"""Observe writable NOR commands and native storage progress with a runtime image."""
from pathlib import Path
from collections import Counter,deque
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from unicorn import UC_HOOK_CODE
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace,Trap
class ProbeTrace(Trace):
 def __init__(self,directory):
  super().__init__(directory,'flash,assertion,lcd,poll,cpu');self.flash_counts=Counter();self.flash_tail=deque(maxlen=12);self.errors=[]
 def __call__(self,category,event,**fields):
  if category=='flash':
   self.flash_counts[event]+=1;self.flash_tail.append(dict(event=event,**fields))
   if fields.get('error'):self.errors.append(dict(event=event,**fields))
  return super().__call__(category,event,**fields)
c=load_config();c['nvram'].update(fresh=True,read_only=False,path=None);c['scheduler']['quantum']=10000;c['timer']['quanta_per_tick']=10
out=Path('artifacts/devices/lg-w5200/flash-progress');t=ProbeTrace(out);m=Machine(sys.argv[1],c,t);returns=Counter();active={};hooks=set();programs=[]
def enter(u,a,s,d):
 lr=m.cpu.reg(14);sp=m.cpu.reg(13);active[(lr&~1,sp)]=d
 if d=='program':programs.append(dict(quanta=m.quanta,args=[m.cpu.reg(i) for i in range(4)],lr=lr))
 if (lr&~1) not in hooks:
  hooks.add(lr&~1);m.uc.hook_add(UC_HOOK_CODE,leave,begin=lr&~1,end=lr&~1)
def leave(u,a,s,d):
 what=active.pop((a,m.cpu.reg(13)),None)
 if what:returns[(what,m.cpu.reg(0))]+=1
for name,off in [('program',0x1fef74),('erase',0x1fee40)]:
 a=m.code_base+off;m.uc.hook_add(UC_HOOK_CODE,enter,name,begin=a,end=a)
reason='budget_exhausted'
try:
 for i in range(20):
  reason=m.run(150)
  row=dict(q=m.quanta,ticks=m.callbacks.ticks,pc=hex(m.cpu.reg(15)),task=m.context()['task'],flash=dict(t.flash_counts),errors=len(t.errors),pending=m.flash.pending,state=m.flash.state,returns={str(k):v for k,v in returns.items()},ldrh=m.cpu.unaligned_halfword_loads,frames=m.display.counts)
  print('PROGRESS',json.dumps(row),flush=True)
  if m.milestones.get('nonblank_frame'):break
except Trap as e:
 reason=str(e);print('TRAP',reason,flush=True)
finally:
 m.snapshot(reason);(out/'flash-probe.json').write_text(json.dumps(dict(reason=reason,flash=dict(t.flash_counts),errors=t.errors,last=list(t.flash_tail),programs=programs,returns={str(k):v for k,v in returns.items()}),indent=2));t.close()
