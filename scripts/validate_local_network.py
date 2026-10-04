"""Exercise local registration and unavailable calls through the external firmware.

Deterministic timing deliberately advances one native 100 Hz tick per quantum.
After SIM registration a shorter instruction quantum keeps this bounded test
fast while the original startup/search timers and GUI remain responsible for
state changes. No firmware RAM, UI state, or timer handle is patched.
"""
import argparse
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from unicorn import UC_HOOK_CODE
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME
from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace

SEARCH_TIMERS = (0x080FC6FC, 0x080FC708, 0x080FC714, 0x080FC720)


def validate(firmware, output, operator=DEFAULT_OPERATOR_NAME, *, reinsert=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config['nvram'].update(path=str(output / 'phone.nv'), fresh=True)
    config['sim'].update(inserted=True, operator_name=operator)
    config['audio']['enabled'] = False
    config['timer']['quanta_per_tick'] = 1
    trace = Trace(output, 'network,queue,lcd,sim')
    machine = Machine(firmware, config, trace)
    start = time.monotonic()
    messages, stages, commands = [], [], []
    error = None

    def observe(uc, address, size, user):
        pointer = machine.u32(machine.cpu.reg(1))
        info = machine.native.message_info(pointer)
        if info and info['event'] in (0x180B, 0x2F01, 0x506, 0x508):
            messages.append(dict(info, tick=machine.virtual_ticks,
                payload=machine.read(pointer + 12, info['payload_length']).hex()))

    address = (machine.code_base + 0xFFFEBCE4) & 0xffffffff
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address)

    def until(predicate, label, budget=12000):
        end = machine.quanta + budget
        while machine.quanta < end:
            machine.run(10)
            if predicate():
                stages.append(dict(name=label, ticks=machine.virtual_ticks,
                    quanta=machine.quanta, seconds=time.monotonic()-start))
                print('NETWORK_STAGE', json.dumps(stages[-1]), flush=True)
                return
        raise AssertionError('Native firmware quantum budget exceeded: ' + label)

    def command(text, expected):
        before = machine.at.completed
        machine.at.submit(text)
        identifier = machine.at.sequence
        until(lambda: machine.at.completed > before, text, 1500)
        reply = ''.join(row['text'] for row in machine.at.records
            if row['origin'] == 'firmware' and row.get('command_id') == identifier)
        commands.append(dict(command=text, reply=reply))
        assert expected in reply, (text, expected, reply)
        assert not any(row['origin'] == 'emulator' and row.get('command_id') == identifier
            and row['direction'] in ('error', 'timeout') for row in machine.at.records)
        return reply

    def settled():
        return (machine.network.active is None and not machine.network.pending
            and machine.at.active is None and machine.at.waiting is None)

    try:
        until(lambda: machine.network.registered and machine.sim.firmware_ready, 'registered')
        # A round quantum reproduces the historical semaphore-loop sampling
        # alias; the bounded host safe-point probe must keep inputs progressing.
        machine.config['scheduler']['quantum'] = 10000
        until(lambda: machine.u32(0x08131F20) == 0, 'original_startup_dialog_closed')
        command('AT+CREG?', '+CREG: 0,1')
        command('AT+COPS?', '+COPS: 0,0,"' + operator + '"')
        # Initial registration must terminate its four original search timers.
        handles = [int.from_bytes(machine.read(address + 6, 2), 'little') for address in SEARCH_TIMERS]
        assert handles == [0x7fff] * 4, handles
        requests_before = machine.network.counts['request_consumed']
        machine.run(1600)
        assert machine.network.counts['request_consumed'] == requests_before, 'Idle firmware restarted radio search'
        assert machine.network.registered and machine.sim.firmware_ready
        command('ATD123;', 'NO CARRIER')
        reply = command('AT+CLCC', 'OK')
        assert '+CLCC:' not in reply, 'An offline call remained active'
        until(settled, 'native_network_contexts_restored', 500)
        failures = [row for row in messages if row['event'] == 0x180B]
        assert any(row['source'] == 19 and row['destination'] == 21
            and bytes.fromhex(row['payload'])[4:6] == b'\x03\x32' for row in failures), failures
        command('AT+CREG?', '+CREG: 0,1')
        command('AT+COPS?', '+COPS: 0,0,"' + operator + '"')
        machine.display.frames['main'].image.save(output / 'registered.png')
        machine.sim.set_inserted(False)
        until(lambda: not machine.sim.firmware_ready and machine.sim.pending_presence is None
            and machine.sim.active is None, 'sim_removed')
        command('AT+CREG?', '+CREG: 0,2')
        reply = command('AT+COPS?', '+COPS: 0')
        assert operator not in reply
        command('AT+CPIN?', 'ERROR')
        assert not machine.network.snapshot()['registered']
        if reinsert:
            machine.run(1500)
            machine.sim.set_inserted(True)
            until(lambda: machine.sim.firmware_ready and machine.network.registered,
                'sim_reinserted', 20000)
            command('AT+CREG?', '+CREG: 0,1')
            command('AT+COPS?', '+COPS: 0,0,"' + operator + '"')
            until(settled, 'reinsert_contexts_restored', 500)
    except Exception as exc:
        error = str(exc)
    finally:
        machine.uc.hook_del(hook)
        machine.audio.close()
        machine.flash.save()
        machine.snapshot('local_network_validated' if error is None else 'local_network_diagnostic')
        trace.close()
        result = dict(error=error, operator=operator, stages=stages, commands=commands,
            messages=messages, network=machine.network.snapshot(), sim=machine.sim.snapshot(),
            milestones=machine.milestones, ticks=machine.virtual_ticks,
            quanta=machine.quanta, seconds=time.monotonic()-start,
            search_timer_handles=[int.from_bytes(machine.read(address+6, 2), 'little') for address in SEARCH_TIMERS],
            reinsert_requested=reinsert,
            safe_point_sampling=dict(probes=machine.safe_point_probes,
                deferred_quanta=machine.safe_point_misses))
        (output / 'validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('NETWORK_RESULT', json.dumps({key:result[key] for key in ('error','ticks','quanta','seconds')}), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--operator-name', default=DEFAULT_OPERATOR_NAME)
    parser.add_argument('--reinsert', action='store_true', help='Also require complete original SIM reinsertion')
    args = parser.parse_args()
    return bool(validate(args.firmware, args.output, args.operator_name, reinsert=args.reinsert)['error'])


if __name__ == '__main__':
    raise SystemExit(main())
