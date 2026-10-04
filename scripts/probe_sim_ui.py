"""Exercise the original SIM UI and AT identity using external firmware only."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace
out=Path('artifacts/devices/lg-w5200/sim-ui-probe');c=load_config();c['sim'].update(inserted=True,operator_name='Test Mobile')
c['audio']['playback']=False;c['nvram'].update(fresh=True,path=None)
t=Trace(out,'sim,lcd,key,at');m=Machine(sys.argv[1],c,t)
sent=False;pressed=False;released=False;reason='budget';failed=False
try:
 for _ in range(40):
  reason=m.run(500)
  print('SIM_PROGRESS',m.quanta,hex(m.cpu.reg(15)),m.sim.card.transactions,m.display.counts,m.sim.card.read_files,m.sim.active and m.sim.active['kind'],flush=True)
  if m.sim.firmware_ready and m.sim.card.read_files.get(0x6f46) and not sent:
   m.config['timer']['quanta_per_tick']=1
   m.config['scheduler']['quantum']=1000
   for cmd in ('AT+CMEE=1','AT+CPIN?','AT+CIMI','AT+COPS?'):m.at.submit(cmd)
   sent=True
  if sent and m.u32(0x08131f20)==0 and m.quanta>=7000 and not pressed:
   m.display.frames['main'].image.save(out/'before-menu.png')
   m.queue_key(23,1,'F1');pressed=True
  elif pressed and not released:m.queue_key(23,0,'F1');released=True
  if released and m.at.completed>=4 and m.callbacks.completed_keys>=2 and m.milestones.get('frame_after_key'):break
 assert m.sim.firmware_ready and m.milestones.get('sim_ready')
 assert m.sim.card.read_files.get(0x6f46)
 assert m.at.completed==4 and not m.at.active and not m.at.waiting
 assert m.callbacks.completed_keys>=2 and m.milestones.get('frame_after_key')
 assert m.sim.active is None
 reason='sim_menu_validated'
except Exception as error:
 failed=True;reason=str(error);print('PROBE_ERROR',reason,flush=True)
finally:
 m.audio.close();m.snapshot(reason)
 (out/'feature-summary.json').write_text(json.dumps(dict(reason=reason,quanta=m.quanta,sim=m.sim.snapshot(),at=m.at.snapshot(),audio=m.audio.snapshot(),milestones=m.milestones),indent=2))
 t.close()

if failed:raise SystemExit(1)
