import argparse
import json
from .config import load_config
from .trace import Trace,Trap
from .machine import Machine
from .display import PygameUI
from .input_script import InputScript

def main(argv=None):
    p=argparse.ArgumentParser(description='LG W5200 runtime ARM/Thumb firmware emulator')
    p.add_argument('firmware')
    p.add_argument('--profile',choices=['lg-w5200'],default='lg-w5200')
    p.add_argument('--config')
    p.add_argument('--set',dest='overrides',action='append',default=[])
    p.add_argument('--headless',action='store_true')
    p.add_argument('--sim',action='store_true',help='Insert the configured local test SIM at startup')
    p.add_argument('--operator-name',help='SIM and local operator name (1-16 printable ASCII characters, no percent sign)')
    p.add_argument('--mute',action='store_true',help='Disable sound output')
    p.add_argument('--volume',type=float,help='Sound volume from 0 to 1')
    p.add_argument('--at-console',action=argparse.BooleanOptionalAction,default=None,
                   help='Read AT commands from this terminal while the firmware runs (enabled by default)')
    p.add_argument('--at-script',help='Text lines or JSON array of commands for the original AT parser')
    p.add_argument('--trace')
    p.add_argument('--output',default='artifacts/latest')
    p.add_argument('--stop-at')
    p.add_argument('--max-quanta',type=int,help='Zero runs until window closes or a diagnostic stops execution')
    p.add_argument('--nvram')
    p.add_argument('--fresh-nvram',action='store_true')
    p.add_argument('--read-only-nvram',action='store_true')
    timing=p.add_mutually_exclusive_group()
    timing.add_argument('--deterministic',action='store_true',help='Advance ticks by CPU quanta (headless default)')
    timing.add_argument('--realtime',action='store_true',help='Drive original timers from host monotonic time (window default)')
    p.add_argument('--tick-hz',type=int)
    p.add_argument('--input-script',help='JSON physical-key transitions at virtual ticks/quanta/milestones')
    args=p.parse_args(argv)
    trace=Trace(args.output,args.trace)
    machine=ui=None
    result='initialization failed'
    status=0
    try:
        config=load_config(args.config,args.overrides)
        if args.at_console is not None: config['at']['enabled']=args.at_console
        if args.sim: config['sim']['inserted']=True
        if args.operator_name: config['sim']['operator_name']=args.operator_name
        if args.headless: config['audio']['playback']=False
        if args.mute: config['audio']['enabled']=False
        if args.volume is not None: config['audio']['volume']=args.volume
        if args.fresh_nvram: config['nvram']['fresh']=True
        if args.read_only_nvram: config['nvram']['read_only']=True
        if args.nvram: config['nvram']['path']=args.nvram
        if args.tick_hz is not None:
            if args.tick_hz<=0: raise ValueError('tick-hz must be positive')
            config['timer']['tick_hz']=args.tick_hz
        machine=Machine(args.firmware,config,trace,args.stop_at)
        def console_output(row):
            if row['origin']=='firmware': print(row['text'],end='',flush=True)
            elif row['origin']=='emulator': print('[emulator] '+row['text'],flush=True)
        machine.at.output=console_output
        machine.at.start_stdin()
        if machine.at.enabled:
            print('AT console enabled: type AT commands here and press Enter. :help for controls, :quit to close input. Toggle AT IO in the Emulation menu; --no-at-console disables it at startup.',flush=True)
        if args.at_script: machine.at.load_script(args.at_script)
        script=InputScript(args.input_script,config['input']) if args.input_script else None
        if not args.headless: ui=PygameUI(machine.display,config['input'],emulation_config=config)
        limit=0 if not args.headless and args.max_quanta is None else args.max_quanta
        realtime=args.realtime or (not args.headless and not args.deterministic)
        result=machine.run(limit,ui=ui,input_script=script,realtime=realtime)
        if result=='budget_exhausted': status=2
    except KeyboardInterrupt:
        result='interrupted'
        status=130
    except (Trap,ValueError,OSError) as e:
        result=str(e)
        trace('cpu','trap',reason=result)
        status=1
    finally:
        if machine: machine.audio.close()
        if ui: ui.close()
        if machine:
            machine.flash.save()
            machine.snapshot(result)
            expected=('scatterload','vectors','reset_vector','stateful_rtos','task64_created','task_count','gui_entry','gui_loop','first_frame','nonblank_frame','native_audio_worker','timer_callback','key_event','key_received','frame_after_key')
            summary={'milestone_status':{name:'PASS' if machine.milestones.get(name) else 'NOT_REACHED' for name in expected},'result':result,'milestones':machine.milestones,'quanta':machine.quanta,
                     'timing':{'mode':machine.timing_mode,'host_clock':machine.host_clock.snapshot() if machine.host_clock else None},'native_hooks':machine.cpu.native_hooks.snapshot(),'virtual_ticks':machine.virtual_ticks,'callbacks':machine.callbacks.snapshot(),'audio_worker':machine.audio_worker.snapshot(),'sim':machine.sim.snapshot(),'network':machine.network.snapshot(),'battery':machine.battery.snapshot(),'audio':machine.audio.snapshot(),'at':machine.at.snapshot(),'text_input':machine.text_input.snapshot(),
                     'display':{'counts':machine.display.counts,'changed':machine.display.changed}}
            (trace.directory/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
            print(json.dumps(summary,indent=2))
        trace.close()
    return status
