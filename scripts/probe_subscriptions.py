"""Observe original category-4 SIM status producers and subscription replay."""
from pathlib import Path
import sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from unicorn import UC_HOOK_CODE
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace
out=Path(sys.argv[2] if len(sys.argv)>2 else 'artifacts/devices/lg-w5200/subscription-observer');c=load_config();c['nvram'].update(fresh=True,path=None,read_only=False);t=Trace(out,'assertion,lcd,key');m=Machine(sys.argv[1],c,t);events=[]
def record(kind,**fields):
 row=dict(kind=kind,pc=hex(m.cpu.reg(15)),task=m.context()['task'],q=m.quanta,**fields);events.append(row);print('SUB',json.dumps(row),flush=True)
def subscribers():
 b=0x811944C+4*8;n=m.read(b+6,1)[0];return dict(count=n,tasks=list(m.read(b+7,n)))
def entry(u,a,s,d):
 if d=='sim_status_producer':record(d,status=m.cpu.reg(0),lr=hex(m.cpu.reg(14)),subscribers=subscribers())
 elif d=='fanout':
  if m.cpu.reg(1)==4:
   p=m.cpu.reg(0);record(d,message=m.native.message_info(m.u32(p)),subscribers=subscribers())
 elif d in ['replay','register']:
  p=m.u32(m.cpu.reg(0)+4);payload=m.read(p,4)
  if payload[1]==4:record(d,payload=payload.hex(),sim_ready=m.read(0x80FCE5D,1)[0],subscribers=subscribers())
for name,off in [('register',0x8FC84),('replay',0x773B0),('fanout',0x75528),('sim_status_producer',0x75BD4)]:
 a=m.code_base+off;m.uc.hook_add(UC_HOOK_CODE,entry,name,begin=a,end=a)
try:m.run(int(sys.argv[3]) if len(sys.argv)>3 else 250)
finally:
 record('final',subscribers=subscribers());m.snapshot('subscription_observer');(out/'subscription-events.json').write_text(json.dumps(dict(events=events,devices_sha256=hashlib.sha256(Path('src/w5200/devices.py').read_bytes()).hexdigest()),indent=2));t.close()
