import argparse
import json
from .config import load_config
from .timing import normalize_tick_hz
from .trace import Trap
from .session import RuntimeSession
from .display import PygameUI
from .input_script import InputScript

def build_parser():
    p=argparse.ArgumentParser(description='LG W5200 runtime ARM/Thumb firmware emulator')
    p.add_argument('--machine',choices=['auto','lg-w5200','alcatel-ot715'],
                   help='Select the phone hardware model (default: detect OT-715, otherwise LG W5200)')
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
    p.add_argument('--tick-hz',type=normalize_tick_hz,
                   help='Exact ticks/second: integer or fraction (default 650/3)')
    p.add_argument('--input-script',help='JSON physical-key transitions at virtual ticks/quanta/milestones')
    return p


def main(argv=None):
    from ot715 import cli as ot715_cli
    from .machine_selection import select_machine
    p=build_parser()
    try:
        machine,argv,detected=select_machine(argv,(p,ot715_cli.build_parser()))
    except (ValueError,OSError) as error:
        print('[emulator] '+str(error),flush=True)
        return 1
    if machine=='alcatel-ot715':
        if detected:
            print('[emulator] Detected Alcatel OT-715 firmware; using its raw-image memory map.',flush=True)
        return ot715_cli.main(argv)
    args=p.parse_args(argv)
    session=ui=None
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
            config['timer']['tick_hz']=args.tick_hz
        session=RuntimeSession(args.firmware,config,args.output,args.trace,args.stop_at)
        def console_output(row):
            if row['origin']=='firmware': print(row['text'],end='',flush=True)
            elif row['origin']=='emulator': print('[emulator] '+row['text'],flush=True)
        session.machine.at.output=console_output
        session.machine.at.start_stdin()
        if session.machine.at.enabled:
            print('AT console enabled: type AT commands here and press Enter. :help for controls, :quit to close input. Toggle AT IO in the Emulation menu; --no-at-console disables it at startup.',flush=True)
        if args.at_script: session.machine.at.load_script(args.at_script)
        script=InputScript(args.input_script,config['input']) if args.input_script else None
        if not args.headless: ui=PygameUI(session.machine.display,config['input'],emulation_config=config)
        limit=0 if not args.headless and args.max_quanta is None else args.max_quanta
        realtime=args.realtime or (not args.headless and not args.deterministic)
        while True:
            result=session.machine.run(limit,ui=ui,input_script=script,realtime=realtime)
            if result not in ('reset_requested','delete_nvram_requested'):
                break
            if session.restart(result,ui):
                # Startup automation belongs to the first boot; do not replay
                # either AT script commands or physical transitions after reset.
                script=None
        if result=='budget_exhausted': status=2
    except KeyboardInterrupt:
        result='interrupted'
        status=130
    except (Trap,ValueError,OSError) as e:
        result=str(e)
        if session: session.trace('cpu','trap',reason=result)
        else: print('[emulator] '+result,flush=True)
        status=1
    finally:
        try:
            if session:
                result_summary=session.close(result)
                if result_summary:
                    if result=='window_closed' and status==0:
                        print('[emulator] Emulator closed. Session files: '+result_summary['output_directory'],flush=True)
                    else:
                        print(json.dumps(result_summary,indent=2))
        except (Trap,ValueError,OSError) as error:
            print('[emulator] Runtime cleanup failed: '+str(error),flush=True)
            status=1
        finally:
            if ui: ui.close()
    return status
