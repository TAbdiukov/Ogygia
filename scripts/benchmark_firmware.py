"""Repeatable external-firmware wall/CPU profile; no image bytes are bundled."""
from pathlib import Path
import argparse,cProfile,json,os,pstats,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from w5200.config import load_config
from w5200.machine import Machine
from w5200.input_script import InputScript
from w5200.trace import Trace
p=argparse.ArgumentParser();p.add_argument('firmware');p.add_argument('--output',required=True);p.add_argument('--profile',action='store_true');p.add_argument('--quanta',type=int,default=400);p.add_argument('--sim',action='store_true');p.add_argument('--realtime',action='store_true');p.add_argument('--set',action='append',default=[]);a=p.parse_args()
out=Path(a.output);c=load_config(overrides=a.set);c['nvram'].update(fresh=True,path=None);c['audio']['playback']=False;c['sim']['inserted']=a.sim
trace=Trace(out);m=Machine(a.firmware,c,trace)
script=InputScript(Path(__file__).resolve().parents[1]/'examples/dial-1.json',c['input'])
frames=[];original=m.lcd_flush
wall=time.perf_counter();cpu=time.process_time()
def flush(secondary,address):
 original(secondary,address)
 if not secondary:frames.append(dict(quanta=m.quanta,wall_seconds=time.perf_counter()-wall,cpu_seconds=time.process_time()-cpu,digest=m.display.frames['main'].digest))
m.lcd_flush=flush
profiler=cProfile.Profile() if a.profile else None
reason='not_run';failure=None
try:
 if profiler:profiler.enable()
 reason=m.run(a.quanta,input_script=script,realtime=a.realtime)
except Exception as error:
 failure=str(error);reason='failure'
finally:
 if profiler:profiler.disable()
 elapsed=time.perf_counter()-wall;used=time.process_time()-cpu
 m.audio.close()
 report=dict(result=reason,error=failure,profiled=bool(profiler),wall_seconds=elapsed,process_cpu_seconds=used,one_core_percent=100*used/elapsed,logical_cpus=os.cpu_count(),quanta=m.quanta,ticks=m.virtual_ticks,timing_mode=m.timing_mode,native_hooks=m.cpu.native_hooks.snapshot(),host_clock=m.host_clock.snapshot() if m.host_clock else None,frames=frames,display_counts=m.display.counts,display_changed=m.display.changed,callbacks=m.callbacks.snapshot(),audio=m.audio.snapshot(),milestones=m.milestones,config=c,unaligned_words=m.cpu.unaligned_loads,unaligned_halfwords=m.cpu.unaligned_halfword_loads,rtos_return_hooks=len(m.native.return_hooks),rtos_calls=dict(m.native.calls))
 if profiler:
  profiler.dump_stats(str(out/'profile.pstats'))
  stats=pstats.Stats(profiler)
  rows=[dict(file=k[0],line=k[1],function=k[2],primitive_calls=v[0],total_calls=v[1],self_seconds=v[2],cumulative_seconds=v[3]) for k,v in stats.stats.items()]
  report['profile_top_self']=sorted(rows,key=lambda r:r['self_seconds'],reverse=True)[:40]
  report['profile_top_cumulative']=sorted(rows,key=lambda r:r['cumulative_seconds'],reverse=True)[:40]
 (out/'benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf8')
 print('BENCHMARK',json.dumps({k:v for k,v in report.items() if k not in ('config','audio','callbacks','profile_top_self','profile_top_cumulative','rtos_calls')}),flush=True)
 m.snapshot(reason);trace.close()
if failure:raise SystemExit(1)
