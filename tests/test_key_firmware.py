"""Causal original-firmware input/frame regression using an external image."""
import json
import os
from pathlib import Path

import pytest

from w5200.config import load_config
from w5200.input_script import InputScript
from w5200.machine import Machine
from w5200.trace import Trace


@pytest.mark.parametrize('arrangement,code',[('phone',6),('original',8)])
@pytest.mark.skipif(not os.environ.get('W5200_FIRMWARE'),
                    reason='Set W5200_FIRMWARE to an external runtime firmware image')
def test_physical_numpad_event_changes_original_firmware_frame(tmp_path,arrangement,code):
    firmware = Path(os.environ['W5200_FIRMWARE'])
    assert firmware.is_file()
    script_path = Path(__file__).resolve().parents[1] / 'examples' / 'dial-1.json'
    results = {}

    for name in ('input', 'control'):
        config = load_config()
        config['input']['numpad_arrangement']=arrangement
        # Both runs use the same default scheduler/timer cadence and start from
        # independent erased, writable NVRAM; only the physical input differs.
        config['nvram'].update(fresh=True, path=None, read_only=False)
        folder = tmp_path / name
        trace = Trace(folder, 'key,lcd,queue')
        try:
            machine = Machine(firmware, config, trace)
            script = InputScript(script_path, config['input']) if name == 'input' else None
            try:
                assert machine.run(400, input_script=script) == 'budget_exhausted'
            except Exception:
                machine.snapshot(name + '_key_regression_failure')
                raise
            assert machine.quanta == 400
            assert machine.flash.read_only is False
            assert machine.milestones['scatterload'] and machine.milestones['vectors']
            assert machine.milestones['gui_loop'] and machine.milestones['nonblank_frame']
            frame = machine.display.frames['main']
            assert frame.image.size == (128, 128)
            assert len(frame.image.getcolors() or []) > 1
            results[name] = dict(raw=frame.raw, pixels=frame.image.tobytes(), digest=frame.digest,
                                 quanta=machine.quanta, ticks=machine.virtual_ticks,
                                 completed_keys=machine.callbacks.completed_keys,
                                 milestones=dict(machine.milestones),
                                 delivered=set(script.delivered) if script else set(),
                                 frame_count=machine.display.counts['main'])
        finally:
            trace.close()
        results[name]['trace'] = [json.loads(line) for line in (folder / 'trace.jsonl').read_text().splitlines()]

    keyed, control = results['input'], results['control']
    assert keyed['delivered'] == {0, 1}
    assert keyed['completed_keys'] >= 2
    for milestone in ('key_event', 'key_received', 'frame_after_key'):
        assert keyed['milestones'][milestone], milestone
    transitions = [row for row in keyed['trace']
                   if row['category'] == 'key' and row['event'] == 'host_transition']
    assert [(row['physical'], row['code'], row['action']) for row in transitions] == [
        ('Numpad7', code, 1), ('Numpad7', code, 0)]

    # This trace is emitted only when the native queue receive returns to GUI
    # task64; the host never constructs or directly delivers these messages.
    received = [row['message'] for row in keyed['trace']
                if row['category'] == 'key' and row['event'] == 'gui_received_key']
    # Original 4C678 initializes u16 code and u8 action only; byte3 is
    # allocator padding, now sometimes reused from a battery status message.
    assert len(received) >= 2
    assert [(message['event'], message['destination'], message['payload_length'], message['payload_prefix'][:6])
            for message in received[:2]] == [
        (0x1A01, 64, 4, f'{code:02x}0001'), (0x1A01, 64, 4, f'{code:02x}0000')]
    native_sends = [row['message'] for row in keyed['trace']
                    if row['category'] == 'queue' and row['event'] == 'native_send_enter'
                    and (row.get('message') or {}).get('event') == 0x1A01]
    assert {f'{code:02x}0001', f'{code:02x}0000'} <= {message['payload_prefix'][:6] for message in native_sends
                                       if message['destination'] == 64}

    assert control['completed_keys'] == 0
    assert not any(control['milestones'].get(name) for name in ('key_event', 'key_received', 'frame_after_key'))
    assert not any(row['category'] == 'key' and row['event'] == 'gui_received_key'
                   for row in control['trace'])
    assert keyed['quanta'] == control['quanta'] == 400
    assert keyed['ticks'] == control['ticks']
    assert keyed['raw'] != control['raw']
    assert keyed['pixels'] != control['pixels']
    summary = {name: {key: value for key, value in result.items()
                      if key in ('digest', 'quanta', 'ticks', 'completed_keys', 'frame_count')}
               for name, result in results.items()}
    summary['native_gui_payloads'] = [message['payload_prefix'] for message in received[:2]]
    (tmp_path / 'key-causality-summary.json').write_text(json.dumps(summary, indent=2))
    print('KEY_CAUSALITY', json.dumps(summary))
