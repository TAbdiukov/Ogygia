"""Real inherited pipes carry original AT replies, including after input EOF.

Firmware and runtime captures remain external. The subprocess starts its own
phone and AT manager; no host-generated response or guest buffer is inserted.
"""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest


def _protected_nor(machine):
    """Hash all NOR bytes outside the model's explicitly writable ranges."""
    flash = machine.flash
    digest = sha256()
    cursor = flash.base
    for start, end in flash.writable_ranges:
        digest.update(flash.data[cursor - flash.base:start - flash.base])
        cursor = end
    digest.update(flash.data[cursor - flash.base:])
    return digest.hexdigest()


def _native_worker(device_id, firmware, output):
    from phoneemu.at_interfaces import ATInterfaceManager
    from phoneemu.at_stdio import stdio_output

    channel = 'wired' if device_id == 'alcatel-ot715' else 'native'
    with stdio_output(['--at-stdio', channel]):
        return _run_native_worker(device_id, Path(firmware), Path(output), ATInterfaceManager)


def _run_native_worker(device_id, firmware, output, manager_type):
    from unicorn import UC_HOOK_CODE

    output.mkdir(parents=True, exist_ok=True)
    image_before = sha256(firmware.read_bytes()).hexdigest()
    trace, manager, machine = None, None, None
    counts, hooks, native_tx = Counter(), [], []
    deadline = time.monotonic() + 115
    try:
        if device_id == 'lg-w5200':
            from w5200.config import load_config
            from w5200.machine import Machine
            from w5200.trace import Trace
            config = load_config()
            config['nvram'].update(path=None, fresh=True, read_only=False)
            config['audio']['playback'] = False
            trace = Trace(output, 'at,assertion')
            machine = Machine(firmware, config, trace)
            channel, identity, manufacturer = 'native', 'ATI', b'LG Electronics Inc.'
            advance = lambda: machine.run(5)
            protected_before = None
        else:
            from ot715.machine import OT715Machine
            from ot715.profile import OT715Profile
            machine = OT715Machine(firmware, output_dir=output,
                profile=OT715Profile(serial_cable=True), audio_config={'enabled': False})
            channel, identity, manufacturer = 'wired', 'AT+CGMI', b'ALCATEL'
            advance = lambda: machine.run(100)
            protected_before = _protected_nor(machine)
            for pc, name in ((0x03C64888, 'ready'), (0x03C4C1E0, 'rx'),
                             (0x03C4D57C, 'line'), (0x03C4C0A4, 'parser'),
                             (0x03C4B938, 'tx')):
                expected = machine.read(pc, 8)

                def observe(uc, address, size, data, name=name, expected=expected):
                    assert machine.read(address, 8) == expected and machine.cpu.cpsr & 0x20
                    counts[name] += 1
                    if name == 'tx':
                        length = machine.cpu.reg(2)
                        assert 0 < length <= 4096
                        native_tx.append(machine.read(machine.cpu.reg(1), length))

                hooks.append(machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc))
            while not (machine.wired_serial.enabled and counts['ready']):
                assert time.monotonic() < deadline, 'Original wired AT initialization timed out'
                assert advance() == 'budget_exhausted'

        manager = manager_type(machine)
        manager.enable_stdio(channel)
        endpoint = manager._endpoints[channel][1]
        assert manager.state(channel)['endpoint'] == 'stdio'
        (output / 'ready.json').write_text(json.dumps({'channel': channel, 'identity': identity}),
                                         encoding='utf8')
        while True:
            assert time.monotonic() < deadline, f'Native pipe exchange timed out: {dict(counts)}'
            assert advance() == 'budget_exhausted'
            assert manager.state(channel)['endpoint'] == 'stdio', manager.state(channel)
            if channel == 'wired':
                original = b''.join(native_tx)
            else:
                original = b''.join(bytes.fromhex(row['raw_hex']) for row in machine.at.records
                                    if row['origin'] == 'firmware' and row['direction'] == 'tx')
            # Input EOF must not abandon the already accepted identity command
            # or the firmware's still-pending UART/host response bytes.
            if (endpoint.input_eof and original.count(b'\r\nOK\r\n') >= 2 and
                    manufacturer in original and endpoint.host_tx_bytes == len(original) and
                    not endpoint._rx and not endpoint._tx):
                break
        expected_input = len(b'AT\r') + len(identity.encode('ascii') + b'\r')
        assert endpoint.uart_rx_bytes == expected_input
        if channel == 'wired':
            assert all(counts[name] >= 2 for name in ('rx', 'line', 'parser', 'tx'))
            assert machine.wired_serial.rx_consumed == expected_input
            protected_after = _protected_nor(machine)
            assert protected_after == protected_before
        else:
            assert machine.at.completed == 0 and machine.at.waiting is None
            protected_after = None
        image_after = sha256(firmware.read_bytes()).hexdigest()
        assert image_before == image_after
        report = dict(success=True, device=device_id, identity=identity,
                      firmware_before=image_before, firmware_after=image_after,
                      protected_before=protected_before, protected_after=protected_after,
                      native_tx_hex=original.hex(), native_calls=dict(counts),
                      endpoint=endpoint.snapshot(), quanta=machine.quanta)
        (output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        return 0
    finally:
        if manager is not None:
            manager.close()
        if machine is not None:
            for hook in hooks:
                machine.uc.hook_del(hook)
            if device_id == 'alcatel-ot715':
                from ot715.state import dispose
                dispose(machine)
            else:
                machine.audio.close()
        if trace is not None:
            trace.close()


@pytest.mark.parametrize('device_id', ['lg-w5200', 'alcatel-ot715'])
def test_inherited_stdio_pipes_use_native_interpreter_and_drain_after_input_eof(device_id, tmp_path):
    from phoneemu.at_stdio import open_stdio

    variable = 'W5200_FIRMWARE' if device_id == 'lg-w5200' else 'OT715_FIRMWARE'
    filename = os.environ.get(variable)
    if not filename:
        pytest.skip(f'Set {variable} to the external original image')
    firmware = Path(filename)
    before = sha256(firmware.read_bytes()).hexdigest()
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / device_id
    environment = dict(os.environ, PYTHONPATH=str(root / 'src'), PYTHONUTF8='1')
    result, io = bytearray(), None
    deadline = time.monotonic() + 120
    with (tmp_path / 'diagnostics.log').open('wb') as diagnostics, \
            (tmp_path / 'unused-parent-output').open('wb') as sink:
        process = subprocess.Popen([sys.executable, '-X', 'utf8', str(Path(__file__).resolve()),
                                    '--native-worker', device_id, str(firmware), str(output)],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=diagnostics,
                                   cwd=root, env=environment)
        try:
            # This is the same real pipe backend used by the command-line
            # endpoint, not a mock byte source or a competing reader thread.
            io = open_stdio(stdin=process.stdout, stdout=sink)

            def collect():
                data = io.read(65536)
                if data:
                    result.extend(data)

            def wait_until(predicate):
                while not predicate():
                    collect()
                    if time.monotonic() >= deadline:
                        pytest.fail(f'Native {device_id} stdio exceeded 120 seconds: {bytes(result)!r}')
                    if process.poll() is not None:
                        details = (tmp_path / 'diagnostics.log').read_text(encoding='utf8', errors='replace')
                        pytest.fail(f'Native pipe worker exited {process.returncode}: {details[-6000:]}')
                    time.sleep(0.001)

            wait_until(lambda: (output / 'ready.json').exists())
            ready = json.loads((output / 'ready.json').read_text(encoding='utf8'))
            process.stdin.write(b'AT\n')
            process.stdin.flush()
            wait_until(lambda: b'\r\nOK\r\n' in result)
            process.stdin.write(ready['identity'].encode('ascii') + b'\r\n')
            process.stdin.flush()
            process.stdin.close()
            while process.poll() is None:
                collect()
                if time.monotonic() >= deadline:
                    pytest.fail(f'Native {device_id} response after EOF timed out: {bytes(result)!r}')
                time.sleep(0.001)
            while True:
                data = io.read(65536)
                if data == b'':
                    break
                if data:
                    result.extend(data)
                elif time.monotonic() >= deadline:
                    pytest.fail('Exited native pipe worker did not close its output')
            details = (tmp_path / 'diagnostics.log').read_text(encoding='utf8', errors='replace')
            assert process.returncode == 0, details[-6000:]
            report = json.loads((output / 'report.json').read_text(encoding='utf8'))
            assert report['success'] and report['endpoint']['input_eof']
            assert bytes(result) == bytes.fromhex(report['native_tx_hex'])
            assert result.count(b'\r\nOK\r\n') == 2
            assert (b'LG Electronics Inc.' if device_id == 'lg-w5200' else b'ALCATEL') in result
            assert report['firmware_before'] == report['firmware_after'] == before
            assert sha256(firmware.read_bytes()).hexdigest() == before
            assert report['endpoint']['rx_buffered'] == report['endpoint']['tx_buffered'] == 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            if io is not None:
                io.close()
            if not process.stdin.closed:
                process.stdin.close()
            process.stdout.close()


if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] != '--native-worker':
        raise SystemExit('This file is a test worker; use pytest for native stdio validation')
    raise SystemExit(_native_worker(*sys.argv[2:]))
