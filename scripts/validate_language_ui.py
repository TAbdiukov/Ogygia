"""Bounded original-firmware language-menu validation via normal SDL key events."""
import argparse,json,os,sys,time,shutil
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from w5200.config import load_config
from w5200.machine import Machine
from w5200.display import PygameUI
from w5200.trace import Trace
from audio_cleanup_probe import AudioCleanupProbe

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('firmware');p.add_argument('--output',type=Path,required=True)
 p.add_argument('--nvram',type=Path);p.add_argument('--seconds',type=float,default=60)
 p.add_argument('--set',action='append',default=[])
 p.add_argument('--check-saved',action='store_true',help='Open Settings after rebooting a copied NVRAM image')
 a=p.parse_args();c=load_config(overrides=a.set)
 c['sim']['inserted']=True;c['audio']['playback']=False
 a.output.mkdir(parents=True,exist_ok=True)
 state=a.output/'phone.nv'
 if a.nvram:shutil.copy2(a.nvram,state)
 c['nvram'].update(path=str(state),fresh=not bool(a.nvram))
 trace=Trace(a.output);m=Machine(a.firmware,c,trace);cleanup=AudioCleanupProbe(m);ui=PygameUI(m.display,c['input'])
 started=time.monotonic();steps=[];phase=0;next_tick=0;release=None;ready_tick=None;reason='wall_budget';error=None
 sequence=[('menu','F1'),('settings_4','KP4'),('phone_settings_3','KP9'),('language_4','KP4'),('english_2','DOWN'),('confirm_english','RETURN'),('back_phone_settings','BACKSPACE'),('back_settings','BACKSPACE')]
 if a.check_saved:sequence=sequence[:2]
 try:
  while time.monotonic()-started<a.seconds:
   m.run(1,ui=ui,realtime=True)
   if release and m.virtual_ticks>=release[1]:
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP,scancode=release[0],key=ui.pg.K_z,unicode=''))
    release=None
   if not phase:
    if not (m.sim.firmware_ready and m.milestones.get('nonblank_frame') and m.u32(0x08131f20)==0):continue
    if ready_tick is None:ready_tick=m.virtual_ticks
    if m.virtual_ticks-ready_tick<250:continue
    m.display.frames['main'].image.save(a.output/'00-before-menu.png');phase=1
   if m.virtual_ticks<next_tick or release:continue
   if phase>1:
    name=sequence[phase-2][0]
    m.display.frames['main'].image.save(a.output/(name+'.png'))
   if phase>len(sequence):
    assert m.read(0x081325BA,1)==bytes([1]),'Original language preference is not English'
    assert m.read(0x080D7A55,1)==bytes([1]),'Original language mirror is not English'
    assert m.callbacks.completed_keys==2*len(sequence),'Key callbacks did not complete'
    observed=cleanup.snapshot()
    assert observed['accepted']==observed['completed'] and observed['active'] is None,'Original audio cleanup did not return'
    if not a.check_saved:assert observed['accepted']>=2,'Original confirmation sound was not exercised'
    reason='language_sequence_completed';break
   name,key=sequence[phase-1];scancode=getattr(ui.pg,'KSCAN_'+key)
   if name=='confirm_english':
    (a.output/'ram-before-confirm.bin').write_bytes(m.read(c['memory']['ram_base'],c['memory']['ram_size']))
    (a.output/'nvram-before-confirm.bin').write_bytes(m.flash.data)
   steps.append(dict(name=name,key=key,tick=m.virtual_ticks,seconds=time.monotonic()-started))
   print('LANGUAGE_STEP',json.dumps(steps[-1]),flush=True)
   ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,scancode=scancode,key=ui.pg.K_z,unicode='z'))
   release=(scancode,m.virtual_ticks+10);next_tick=m.virtual_ticks+(1000 if name=='confirm_english' else 150);phase+=1
 except Exception as exc:
  error=str(exc);reason='diagnostic'
 finally:
  if 'main' in m.display.frames:m.display.frames['main'].image.save(a.output/'final.png')
  m.audio.close();m.flash.save();m.snapshot(reason);ui.close();cleanup.close();trace.close()
  result=dict(reason=reason,error=error,language=m.read(0x081325BA,1)[0],language_mirror=m.read(0x080D7A55,1)[0],audio_cleanup=cleanup.snapshot(),steps=steps,quanta=m.quanta,ticks=m.virtual_ticks,milestones=m.milestones,callbacks=m.callbacks.snapshot(),sim=m.sim.snapshot(),audio=m.audio.snapshot(),wall_seconds=time.monotonic()-started)
  (a.output/'validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
  print('LANGUAGE_RESULT',json.dumps({k:result[k] for k in ['reason','error','quanta','ticks','wall_seconds']}),flush=True)
 return 0 if reason=='language_sequence_completed' else 1

if __name__=='__main__':raise SystemExit(main())
