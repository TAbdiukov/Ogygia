"""Validate production real-time SIM/AT/menu paths with an external firmware image.

Uses the normal 100 Hz monotonic timer and default CPU/device quantum settings.
SDL scancode events exercise the production F1 input boundary; no guest memory,
firmware instructions, scheduler frequency, or callback behavior is patched.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.trace import Trace

p = argparse.ArgumentParser()
p.add_argument('firmware', type=Path)
p.add_argument('--output', type=Path, default=Path('artifacts/devices/lg-w5200/perf-sim-realtime'))
p.add_argument('--seconds', type=float, default=40)
a = p.parse_args()
config = load_config()
config['sim'].update(inserted=True, operator_name='Test Mobile')
config['nvram'].update(fresh=True, path=None)
config['audio']['playback'] = False
trace = Trace(a.output, 'sim,lcd,key,at')
start, cpu_start = time.perf_counter(), time.process_time()
m = Machine(a.firmware, config, trace)
ui = PygameUI(m.display, config['input'])
frames, times = [], {}
original_flush, original_mark = m.lcd_flush, m.mark

def wall(): return time.perf_counter() - start

def mark(name, **fields):
    if name not in m.milestones:
        times[name] = wall()
    original_mark(name, **fields)

def flush(secondary, address):
    original_flush(secondary, address)
    if not secondary:
        frame = m.display.frames['main']
        frames.append(dict(seconds=wall(), quanta=m.quanta, ticks=m.virtual_ticks,
                           digest=frame.digest, nonblank=any(frame.raw)))

m.mark, m.lcd_flush = mark, flush
commands_sent = pressed = released = False
reason, error = 'wall_budget', None
last_progress = 0.0
try:
    while wall() < a.seconds:
        m.run(100, ui=ui, realtime=True)
        now = wall()
        if m.sim.firmware_ready and m.sim.card.read_files.get(0x6f46) and not commands_sent:
            times['spn_ready'] = now
            for command in ('AT+CMEE=1', 'AT+CPIN?', 'AT+CIMI'):
                m.at.submit(command)
            commands_sent = True
        if (commands_sent and m.at.completed == 3 and not m.at.active and not m.at.waiting
                and m.milestones.get('nonblank_frame') and m.u32(0x08131f20) == 0 and not pressed):
            times['dialog_complete_observed'] = now
            m.display.frames['main'].image.save(a.output / 'before-menu.png')
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=ui.pg.KSCAN_F1,
                                               key=ui.pg.K_z, unicode='z'))
            times['f1_posted'] = now
            pressed = True
        if pressed and not released and now - times['f1_posted'] >= 0.08:
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_F1,
                                               key=ui.pg.K_z, unicode=''))
            released = True
        if released and m.callbacks.completed_keys >= 2 and m.milestones.get('frame_after_key'):
            reason = 'sim_at_menu_validated'
            break
        if now - last_progress >= 3:
            print('REALTIME_SIM', json.dumps(dict(wall=now, quanta=m.quanta,
                ticks=m.virtual_ticks, ready=m.sim.firmware_ready, frames=m.display.counts,
                apdu=m.sim.card.transactions, at=m.at.completed,
                dialog=hex(m.u32(0x08131f20)), pressed=pressed)), flush=True)
            last_progress = now
    assert reason == 'sim_at_menu_validated', 'SIM/AT/menu sequence exceeded wall budget'
    assert m.sim.firmware_ready and m.milestones.get('sim_ready')
    assert m.sim.card.read_files.get(0x6f46)
    transmitted = ''.join(row['text'] for row in m.at.records if row['origin'] == 'firmware' and row['direction'] == 'tx')
    assert '+CPIN: READY' in transmitted, repr(transmitted)
    assert config['sim']['imsi'] in transmitted, repr(transmitted)
    assert m.at.completed == 3 and not m.at.active and not m.at.waiting and not m.at.commands
    assert not any(row['direction'] in ('error', 'timeout') for row in m.at.records)
    assert m.callbacks.completed_keys >= 2 and m.milestones.get('frame_after_key')
except Exception as exc:
    error = repr(exc)
    reason = 'failed'
finally:
    elapsed, used = wall(), time.process_time() - cpu_start
    if 'main' in m.display.frames:
        m.display.frames['main'].image.save(a.output / 'after-menu.png')
        ui.pg.image.save(ui.screen, str(a.output / 'host-final.png'))
    report = dict(reason=reason, error=error, wall_seconds=elapsed, process_cpu_seconds=used,
        one_core_percent=100 * used / elapsed, times=times,
        key_to_frame_seconds=(times.get('frame_after_key', 0) - times['f1_posted']) if 'frame_after_key' in times and 'f1_posted' in times else None,
        frames=frames, quanta=m.quanta, ticks=m.virtual_ticks,
        timing=m.host_clock.snapshot() if m.host_clock else None,
        native_hooks=m.cpu.native_hooks.snapshot(), sim=m.sim.snapshot(),
        at=m.at.snapshot(), at_records=m.at.records, callbacks=m.callbacks.snapshot(),
        milestones=m.milestones, config=config,
        input_boundary='SDL synthetic physical F1 scancode -> production key map -> original firmware callback -> original GUI')
    m.audio.close()
    m.snapshot(reason)
    ui.close()
    trace.close()
    (a.output / 'benchmark.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('REALTIME_SIM_RESULT', json.dumps(report), flush=True)
if error:
    raise SystemExit(1)
