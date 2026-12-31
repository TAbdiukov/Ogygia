import argparse
import json
from pathlib import Path
from phoneemu import APP_NAME
from phoneemu import startup_settings as startup_prefs
from phoneemu import wap_udp
from phoneemu.artifacts import device_artifact_root
from phoneemu.crash_report import crash_reporter, save_crash_report
from phoneemu.trace import console_run_result, is_console_milestone
from phoneemu.wap_gateway import gateway_preference_path
from phoneemu.wap_window import WindowInternet
from .config import load_config
from .timing import normalize_tick_hz
from .trace import Trap
from .session import RuntimeSession
from .display import PygameUI
from .input_script import InputScript
from .startup_settings import available as startup_settings_available
from .wap_udp import WapUdp, supported as wap_supported

def build_parser():
    from phoneemu.device_definition import device_ids
    p=argparse.ArgumentParser(description=f'{APP_NAME} runs original LG W5200 and Alcatel firmware')
    p.add_argument('--machine',choices=['auto',*device_ids()],
                   help='Detect supported firmware or select hardware explicitly (unknown images use LG)')
    p.add_argument('firmware',nargs='?',help='External original firmware image. Omit all options to open the dashboard.')
    p.epilog = 'Host windows: --dashboard or --player [MODEL [FIRMWARE]]'
    p.add_argument('--profile',choices=['lg-w5200'],default='lg-w5200')
    p.add_argument('--config')
    p.add_argument('--host-config',help='Editable shared host settings JSON/TOML')
    p.add_argument('--host-set',action='append',default=[],help='Shared host setting key=value')
    p.add_argument('--set',dest='overrides',action='append',default=[])
    p.add_argument('--headless',action='store_true')
    p.add_argument('--sim', action=argparse.BooleanOptionalAction, default=None,
                   help='Start with the configured local test SIM inserted or absent')
    p.add_argument('--operator-name',help='SIM and local operator name (1-16 printable ASCII characters, no percent sign)')
    p.add_argument('--mute',action='store_true',help='Disable sound output')
    p.add_argument('--volume',type=float,help='Sound volume from 0 to 1')
    from phoneemu.at_interfaces import add_at_arguments
    add_at_arguments(p)
    wap_udp.add_arguments(p)
    p.add_argument('--at-script',help='Text lines or JSON array of commands for the original AT parser')
    p.add_argument('--trace')
    p.add_argument('--output',default=(device_artifact_root('lg-w5200') / 'latest').as_posix())
    p.add_argument('--stop-at')
    p.add_argument('--max-quanta',type=int,help='Zero runs until window closes or a diagnostic stops execution')
    p.add_argument('--nvram')
    p.add_argument('--fresh-nvram',action='store_true')
    p.add_argument('--read-only-nvram',action='store_true')
    p.add_argument('--startup-settings', choices=startup_prefs.MODES,
                   help='Override the saved startup optimization mode for this session')
    timing=p.add_mutually_exclusive_group()
    timing.add_argument('--deterministic',action='store_true',help='Advance ticks by CPU quanta (headless default)')
    timing.add_argument('--realtime',action='store_true',help='Drive original timers from host monotonic time (window default)')
    p.add_argument('--tick-hz',type=normalize_tick_hz,
                   help='Exact ticks/second: integer or fraction (default 650/3)')
    p.add_argument('--input-script',help='JSON physical-key transitions at virtual ticks/quanta/milestones')
    return p


def main(argv=None):
    from phoneemu.at_stdio import stdio_output
    with stdio_output(argv):
        return _main(argv)


def _main(argv=None):
    import sys
    from phoneemu.device_definition import device_ids, load_device_entrypoint, get_device_definition
    from .machine_selection import select_machine

    argv = list(sys.argv[1:] if argv is None else argv)
    from phoneemu.host_startup import start_host_window
    host_result = start_host_window(argv)
    if host_result is not None:
        return host_result
    p=build_parser()
    try:
        model_parsers = [p] + [load_device_entrypoint(model, 'parser')()
                              for model in device_ids() if model != 'lg-w5200']
        machine,argv,detected=select_machine(argv,model_parsers)
    except (ValueError,OSError) as error:
        save_crash_report(None, error, phase='machine_selection')
        print(f'[{APP_NAME}] '+str(error),flush=True)
        return 1
    if machine!='lg-w5200':
        from phoneemu.device_definition import load_device_entrypoint
        if detected:
            name = get_device_definition(machine).display_name
            print(f'[{APP_NAME}] Detected {name} firmware; using its device memory map.',flush=True)
        return load_device_entrypoint(machine,'cli')(argv)
    args=p.parse_args(argv)
    report_crash=crash_reporter('lg-w5200',args)
    from phoneemu.at_interfaces import ATInterfaceManager, at_requests, list_channels
    try:
        requests=at_requests(args,'lg-w5200',headless=args.headless)
    except ValueError as error:
        p.error(str(error))
    if args.at_list_channels:
        print(list_channels('lg-w5200'),flush=True)
        return 0
    if args.firmware is None:
        p.error('firmware is required unless --at-list-channels is used')
    session=ui=internet=wap_adapter=None
    result='initialization failed'
    status=0
    trap_reason=None
    window_closed=False
    phase='startup'
    try:
        wap_configured=wap_udp.enabled(args)
        if args.headless and args.enable_internet:
            raise ValueError('--enable-internet requires a phone window. Use --wap-udp-adapter for headless runs.')
        if not args.headless and (args.wap_udp_replay is not None or args.wap_udp_trace is not None):
            raise ValueError('WAP UDP replay and trace overrides require --headless.')
        if args.wap_udp_adapter is not None:
            wap_udp.endpoint(args.wap_udp_adapter,args.allow_nonloopback)
        config=load_config(args.config,args.overrides)
        from phoneemu.device_definition import load_host_settings
        host_settings=load_host_settings('lg-w5200',args.host_config,args.host_set,
            base={'numpad_arrangement':config['input']['numpad_arrangement'],
                  'allow_any_input':config['input']['allow_any']})
        config['input']['allow_any'] = host_settings['allow_any_input']
        if args.sim is not None: config['sim']['inserted']=args.sim
        if args.operator_name: config['sim']['operator_name']=args.operator_name
        if args.headless: config['audio']['playback']=False
        if args.mute: config['audio']['enabled']=False
        if args.volume is not None: config['audio']['volume']=args.volume
        if args.fresh_nvram: config['nvram']['fresh']=True
        if args.read_only_nvram: config['nvram']['read_only']=True
        if args.nvram: config['nvram']['path']=args.nvram
        if args.tick_hz is not None:
            config['timer']['tick_hz']=args.tick_hz
        if args.wap_udp_trace is not None:
            trace_path=args.wap_udp_trace.resolve()
            nvram=config['nvram']['path']
            name=trace_path.name.casefold()
            reserved=name in {'summary.json','snapshot.json','session.json','trace.jsonl','audio.wav',
                              'at-transcript.jsonl','nvram.bin'} or name.startswith(('summary-boot-','ram-','main-','secondary-'))
            if ((nvram and trace_path==Path(nvram).resolve())
                    or (trace_path.parent==Path(args.output).resolve() and reserved)):
                raise ValueError('WAP UDP trace must use a separate output path.')
        startup_path = startup_prefs.preference_path('lg-w5200')
        startup_mode = args.startup_settings or startup_prefs.load_preferences(startup_path)
        session=RuntimeSession(args.firmware,config,args.output,args.trace,args.stop_at,
                               startup_mode=startup_mode)
        supports_internet=(not args.headless or wap_configured) and wap_supported(session.machine)
        if (wap_configured or args.enable_internet) and not supports_internet:
            raise ValueError('LG W5200 WAP requires the verified V309 image and local registration.')
        if args.headless and wap_configured:
            wap_adapter=WapUdp(args,session.output)
            wap_adapter.attach(session.machine)
        interfaces=ATInterfaceManager(session.machine,host_settings)
        session.at_interfaces=interfaces
        if args.at_script: session.machine.at.load_script(args.at_script)
        script=InputScript(args.input_script,config['input']) if args.input_script else None
        from phoneemu.savestates import SlotStore
        session.savestates=SlotStore(session.machine,host_settings['save_state_directory'],
                                   protected_inputs=(args.config,args.host_config))
        if not args.headless:
            ui=PygameUI(session.machine.display,config['input'],emulation_config=config,
                        host_settings=host_settings,internet_supported=supports_internet,
                        startup_optimizations=startup_settings_available(session.machine))
            if ui.spec.startup_optimizations:
                ui.set_optimization_mode(startup_mode)
            ui.player_firmware = args.firmware
            ui.set_savestates(session.savestates)
            ui.set_at_interfaces(interfaces)
            if supports_internet:
                internet=WindowInternet(session.machine,ui,session.output,gateway_preference_path('lg-w5200'),
                                        transport_type=WapUdp,gateway=args.wap_udp_adapter,
                                        allow_nonloopback=args.allow_nonloopback)
                if args.enable_internet:
                    try:
                        internet.toggle()
                    except (OSError,ValueError) as error:
                        ui.set_notice(f'Could not enable Internet: {error}')
        interfaces.start_requests(requests)
        for channel, endpoint, *_ in requests:
            if endpoint == 'socket':
                address=interfaces.state(channel)['address']
                print(f'[{APP_NAME}] AT socket {channel}: {address[0]}:{address[1]}',flush=True)
        limit=0 if not args.headless and args.max_quanta is None else args.max_quanta
        timing=('realtime' if args.realtime else 'deterministic' if args.deterministic
                else host_settings['timing_mode'])
        realtime=timing=='realtime' or (timing=='auto' and not args.headless)
        phase='execution'
        while True:
            if trap_reason is not None:
                result=ui.wait_for_recovery()
            else:
                try:
                    result=session.machine.run(limit,ui=ui,input_script=script,realtime=realtime)
                except Trap as error:
                    if ui is None:
                        raise
                    report_crash(error, machine=session.machine)
                    trap_reason=str(error)
                    detail=session.machine.pending
                    message=detail[1] if detail and detail[0]=='trap' else trap_reason
                    ui.show_trap(f'Trap: {message}')
                    session.trace('cpu','trap',reason=trap_reason)
                    try:
                        session.capture_trap(trap_reason)
                    except (OSError, ValueError) as capture_error:
                        print(f'[{APP_NAME}] Trap diagnostics could not be saved: {capture_error}',flush=True)
                    continue
            if result=='internet_toggle_requested' and internet is not None:
                try:
                    internet.toggle()
                except (OSError,ValueError) as error:
                    ui.set_notice(f'Could not change Internet: {error}')
                continue
            if result in ('import_nvram_requested','export_nvram_requested'):
                if session.nvram_action(result,ui,protected_inputs=(args.config,args.host_config)) and result=='import_nvram_requested':
                    if internet is not None: internet.rebind(session.machine)
                    script=None
                    trap_reason=None
                continue
            if result in ('save_state_requested','next_state_slot_requested','load_state_requested'):
                if session.state_action(result,ui) and result=='load_state_requested':
                    if internet is not None: internet.rebind(session.machine)
                    script=None
                    trap_reason=None
                continue
            selection = None
            if result == 'optimization_apply_requested':
                try:
                    selection = startup_prefs.validate_mode(ui.take_optimization_request())
                    if not startup_prefs.restarts_now(selection):
                        startup_prefs.save_preferences(startup_path, selection)
                        session.startup_mode = selection
                        ui.set_optimization_mode(selection)
                        ui.set_notice('Saved optimization mode for future startups.')
                        continue
                    if session.machine.flash.read_only:
                        raise ValueError('Startup settings require writable NVRAM')
                except (ValueError, OSError) as error:
                    ui.set_notice(f'Could not apply startup settings. {error}')
                    continue
                result = 'reset_requested'
            if result not in ('reset_requested','delete_nvram_requested'):
                break
            if session.restart(result,ui,protected_inputs=(args.config,args.host_config),
                               startup_mode=selection,
                               startup_preferences=startup_path if selection is not None else None):
                if selection is not None:
                    ui.set_optimization_mode(selection)
                if internet is not None: internet.rebind(session.machine)
                # Startup automation belongs to the first boot; do not replay
                # either AT script commands or physical transitions after reset.
                script=None
                trap_reason=None
        window_closed=result=='window_closed'
        if trap_reason is not None: status=1
        elif result=='budget_exhausted': status=2
    except KeyboardInterrupt:
        result='interrupted'
        status=130
    except (Trap,ValueError,OSError) as e:
        report_crash(e, machine=session.machine if session else None, phase=phase)
        result=str(e)
        if session: session.trace('cpu','trap',reason=result)
        else: print(f'[{APP_NAME}] '+result,flush=True)
        status=1
    except Exception as error:
        report_crash(error, machine=session.machine if session else None, phase=phase)
        raise
    finally:
        try:
            if session:
                result_summary=session.close(trap_reason if trap_reason is not None else result)
                if result_summary:
                    if result=='window_closed' and status==0:
                        print(f'[{APP_NAME}] {APP_NAME} closed. Session files: '+result_summary['output_directory'],flush=True)
                    else:
                        console_summary = dict(result_summary, result=console_run_result(result_summary['result']))
                        for field in ('milestones', 'milestone_status'):
                            if field in console_summary:
                                console_summary[field] = {
                                    name: value for name, value in console_summary[field].items()
                                    if is_console_milestone(name)
                                }
                        print(json.dumps(console_summary, indent=2))
        except (Trap,ValueError,OSError) as error:
            report_crash(error, machine=session.machine if session else None, phase='cleanup')
            print(f'[{APP_NAME}] Runtime cleanup failed: '+str(error),flush=True)
            status=1
            window_closed=False
        finally:
            try:
                if internet is not None: internet.close()
                if wap_adapter is not None: wap_adapter.close()
            finally:
                if ui: ui.close()
    if window_closed and ui:
        from phoneemu.host_actions import launch_after_phone
        try:
            launch_after_phone(getattr(ui, 'open_firmware_path', None),
                               getattr(ui, 'dashboard_requested', False))
        except (OSError, ValueError) as error:
            report_crash(error, phase='window_handoff')
            print(f'[{APP_NAME}] Could not open the selected window: {error}', flush=True)
            return 1
    return status
