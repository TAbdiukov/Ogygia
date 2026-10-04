"""Validate local registration and full battery through the original idle UI."""
import argparse, json, os, shutil, sys, time
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME
from w5200.config import load_config
from w5200.machine import Machine
from w5200.display import PygameUI
from w5200.trace import Trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--operator-name', default=DEFAULT_OPERATOR_NAME)
    parser.add_argument('--seconds', type=float, default=45)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config['sim'].update(inserted=True, operator_name=args.operator_name)
    config['audio']['playback'] = False
    state = args.output / 'phone.nv'
    if args.nvram: shutil.copy2(args.nvram, state)
    config['nvram'].update(path=str(state), fresh=not bool(args.nvram))
    trace = Trace(args.output, 'network,battery,lcd,key,at,sim')
    m = Machine(args.firmware, config, trace)
    ui = PygameUI(m.display, config['input'])
    start = time.monotonic()
    phase = 0
    ready = None
    baseline = None
    result = dict(success=False)
    try:
        while time.monotonic() - start < args.seconds:
            m.run(1, ui=ui, realtime=True)
            if not phase:
                if not (m.network.registered and m.sim.firmware_ready and
                        m.battery.snapshot()['native_gauge_level'] == 3 and
                        m.milestones.get('nonblank_frame') and m.u32(0x08131f20) == 0):
                    continue
                if ready is None: ready = m.virtual_ticks
                if m.virtual_ticks - ready < 200: continue
                m.display.frames['main'].image.save(args.output / 'idle.png')
                (args.output / 'idle.raw').write_bytes(m.display.frames['main'].raw)
                assert m.read(0x0813918c, 92) == m.network.name
                for command in ('AT+CREG?', 'AT+COPS?', 'ATD123;', 'AT+CLCC'):
                    m.at.submit(command)
                phase = 1
            elif phase == 1 and m.at.completed == 4 and not m.at.active:
                replies = ''.join(r['text'] for r in m.at.records if r['origin'] == 'firmware')
                assert '+CREG: 0,1' in replies
                assert f'+COPS: 0,0,"{args.operator_name}"' in replies
                assert 'NO CARRIER' in replies
                baseline = m.network.counts['request_consumed']
                ready = m.virtual_ticks
                phase = 2
            elif phase == 2 and m.virtual_ticks - ready >= 1000:
                assert m.network.registered and m.battery.snapshot()['native_gauge_level'] == 3
                assert m.network.counts['request_consumed'] == baseline, 'Unexpected repeated mobility requests'
                assert not m.network.pending and not m.network.active
                m.display.frames['main'].image.save(args.output / 'after-offline-call.png')
                result.update(success=True, stable_ticks=m.virtual_ticks-ready)
                break
        assert result['success'], 'Local idle validation exceeded its wall-clock budget'
    except Exception as error:
        result['error'] = str(error)
    finally:
        result.update(wall_seconds=time.monotonic()-start, quanta=m.quanta, ticks=m.virtual_ticks,
                      milestones=m.milestones, network=m.network.snapshot(), battery=m.battery.snapshot(),
                      at=m.at.snapshot(), cpu=m.cpu.snapshot())
        ui.pg.image.save(ui.screen,str(args.output/'window.png'))
        m.audio.close(); m.flash.save(); m.snapshot('local_phone_validation'); ui.close(); trace.close()
        (args.output/'validation.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        print(json.dumps({k:v for k,v in result.items() if k not in ('cpu','milestones','network','battery','at')}), flush=True)
    return 0 if result['success'] else 1


if __name__ == '__main__': raise SystemExit(main())
