"""Bounded original-firmware key experiment; observes GUI state, never patches it."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from unicorn import UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace
c=load_config();c['nvram']['fresh']=True;c['nvram']['read_only']=False;c['nvram']['path']=None;c['scheduler']['quantum']=10000;c['timer']['quanta_per_tick']=10
out=Path('artifacts/devices/lg-w5200/gui-writable-input');t=Trace(out,'key,lcd,timer');m=Machine(sys.argv[1],c,t)
counts={}; gui=[]
def hit(u,a,s,d):
 name=d;counts[name]=counts.get(name,0)+1
 if counts[name]<8:print('HIT',name,hex(a),'q',m.quanta,'tick',m.callbacks.ticks,'regs',[hex(m.cpu.reg(i)) for i in range(4)],flush=True)
for name,off in [('draw_event',0x142338),('draw_main',0x1330D8),('open_window',0x142E5C),('render_layout',0x18A692),('flush',0x1C189C)]:
 a=m.code_base+off;m.uc.hook_add(UC_HOOK_CODE,hit,name,begin=a,end=a)
def summary(label):
 row=dict(label=label,q=m.quanta,ticks=m.callbacks.ticks,pc=hex(m.cpu.reg(15)),task=m.context()['task'],frames=m.display.counts,flags={hex(a):m.read(a,n).hex() for a,n in [(0x81320BC,16),(0x8139A2C,32),(0x813924C,4)]},calls=dict(counts),callbacks=m.callbacks.snapshot()); print('STATE',json.dumps(row),flush=True)
try:
 m.run(1800);summary('before')
 for code in [252,6,0]:
  m.queue_key(code,1,{252:'FlipOpen',6:'Numpad7',0:'EndPower'}[code]);m.run(600 if code else 5000);m.queue_key(code,0,{252:'FlipOpen',6:'Numpad7',0:'EndPower'}[code]);m.run(400);summary('after_'+str(code))
  if m.milestones.get('frame_after_key'):break
finally:
 m.snapshot('probe_end');t.close()
