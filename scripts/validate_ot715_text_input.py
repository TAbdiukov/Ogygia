"""Validate opt-in host typing through original OT-715 text/view routines.

Firmware/checkpoints remain external inputs. A checkpoint must contain an empty
native text editor; --numeric-checkpoint may additionally contain the empty SMS
center editor. Without a checkpoint, boot and navigate using physical contacts.
No observations write guest buffers, widgets, settings, or instructions.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import time

import validate_ot715_milestones as native
from ot715.text_targets import focused_text_target


def text_state(machine, observed_target=None):
    target = focused_text_target(machine) if observed_target is None else dict(observed_target)
    if target is None:
        raise RuntimeError('The original view has no focused text widget')
    if observed_target is not None:
        # A Chinese candidate overlay can temporarily have multiple focused
        # records. Observe the already-established body for diagnostics only;
        # this is never permission for the host bridge to choose a target.
        if (machine.u32(0x030989A4) != target['root']
                or machine.read(0x030989A1, 1)[0] != target['controller']):
            raise RuntimeError('The observed native body was replaced')
        target['buffer'] = machine.u32(target['widget']+0x48)
        for name, offset in (('cursor', 0x18), ('count', 0x4C), ('capacity', 0x4E)):
            target[name] = int.from_bytes(machine.read(target['widget']+offset, 2), 'little')
        if (not 0x03000000 <= target['buffer'] < target['buffer']+target['capacity'] <= 0x03200000
                or target['count'] > target['capacity']):
            raise RuntimeError('Observed native body storage is invalid')
    raw = machine.read(target['buffer'], target['count'])
    if raw.startswith(b'\x80'):
        if len(raw) % 2 != 1:
            raise RuntimeError('Native wide text has an incomplete character')
        text = raw[1:].decode('utf-16-be')
    else:
        text = raw.decode('latin1')  # Raw legacy bytes, not a GSM alphabet claim.
    return dict(target=target, raw=raw.hex(), text=text,
                time=machine.time, pc=machine.cpu.reg(15))


def create_run(args, output, mode, checkpoint):
    output.parent.mkdir(parents=True, exist_ok=True)
    run_args = argparse.Namespace(firmware=args.firmware, config=None,
        sound_diagnostics=None, quantum=None, nvram=output/'phone.nv',
        trace='assertion,cpu,keypad', host_config=None,
        host_set=[f'timing_mode={mode}', 'allow_any_input=true'],
        max_quanta=args.max_quanta, timeout=args.timeout)
    if checkpoint is None:
        return native.Run(run_args, output)
    loader = output.parent/(output.name+'-loader')
    template = native.OT715Machine(args.firmware,
        profile=replace(native.load_profile(), sim_inserted=True),
        output_dir=loader, nvram=loader/'seed.nv', fresh_nvram=True,
        audio_config={'enabled': True, 'playback': False})
    try:
        machine = native.load_state(template, checkpoint)
    finally:
        native.dispose(template)
    machine.flash.path = run_args.nvram
    machine.display.output_dir = output
    machine.host_audio.wav_path = output/'audio.wav'
    machine.host_audio.transcript_path = output/'audio.jsonl'
    if machine.sound_diagnostics is not None:
        machine.sound_diagnostics.log_path = output/'sound-errors.jsonl'
    run = native.Run(run_args, output, machine=machine)
    machine._input_trace = run.trace
    for obj in (machine, *vars(machine).values()):
        if hasattr(obj, 'trace'):
            obj.trace = run.trace
    return run


def wait_target(run, label):
    run.until(lambda: focused_text_target(run.machine) is not None, label)
    return focused_text_target(run.machine)


def fresh_editor(run):
    """Native Messages/Normal path, including the absent SMS-center setting."""
    run.boot_home()  # Ends in the original carousel after physical OK.
    run.until(lambda: run.machine.sim_card.read_files.get(0x6F3A, 0) >= 5
              and run.machine.sim_card.read_files.get(0x6F3C, 0) >= 5
              and not run.machine.sim_card.rx, 'native-local-sim-records-read')
    run.contact('down', 'messages-carousel')
    run.contact('select', 'new-message')
    run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
              == 0x03D95639, 'normal-message-choice')
    run.contact('select', 'normal-message')
    target = wait_target(run, 'message-or-sms-center')
    if target.get('encoding_is_numeric'):
        # Configure only through native physical input and original Validate.
        run.contact('2', 'sms-center-2')
        run.contact('3', 'sms-center-3')
        run.contact('select', 'sms-center-options')
        run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                  == 0x03D7589D, 'sms-center-validate-option')
        run.contact('select', 'sms-center-validated')
        run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                  == 0x03D9B3D3, 'native-sending-parameters')
        run.contact('back', 'parameters-back')
        run.contact('back', 'messages-back')
        run.contact('select', 'new-message-after-center')
        run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                  == 0x03D95639, 'normal-after-center-choice')
        run.contact('select', 'empty-message')
        target = wait_target(run, 'native-message-editor')
    if target.get('encoding_is_numeric'):
        raise RuntimeError('Fresh native route remained in a number field')
    # This image's fresh factory settings use the custom Chinese SMS editor.
    # AC/widget101 is a transient basic editor constructed before original
    # E08180 replaces it with view180/widget204. Wait for that real producer;
    # queued text must never be carried across the view replacement.
    run.until(lambda: (focused_text_target(run.machine) or {}).get('view') == 0x180
              and (focused_text_target(run.machine) or {}).get('id') == 204,
              'native-custom-message-editor-initialized')


def restoration_observer(machine):
    bridge = machine.text_input
    original = bridge.on_return
    rows = []

    def returned():
        work = bridge.active
        if work is None or work['phase'] != work['last_phase']:
            return original()
        expected = native.export_context(bridge.saved)
        origin = deepcopy(work)
        original()
        actual = native.export_context(machine.cpu.save())
        row = dict(codepoint=origin['codepoint'], time=machine.time,
            origin_pc=origin['return_pc'], origin_tcb=origin['origin_tcb'],
            origin_sp=origin['origin_cpu']['registers'][13],
            origin_cpsr=origin['origin_cpu']['cpsr'],
            gate_depth=origin['gate_depth'], all_cpu_banks_restored=actual == expected,
            tcb_restored=machine.u32(0x25D4) == origin['origin_tcb'],
            gate_restored=machine.irq.gate_depth == origin['gate_depth'],
            argument_frame_restored=machine.read(origin['frame'], bridge.FRAME_SIZE)
                                   == origin['old_frame'])
        rows.append(row)
        if not all(row[name] for name in ('all_cpu_banks_restored', 'tcb_restored',
                                         'gate_restored', 'argument_frame_restored')):
            raise RuntimeError('Native host typing did not restore the interrupted context')

    bridge.on_return = returned
    return rows


def type_text(run, text, label):
    bridge = run.machine.text_input
    previous = bridge.counts['completed']
    outcome = bridge.queue_text(text)
    if outcome['rejected'] or outcome['accepted'] != list(map(ord, text)):
        raise RuntimeError(f'Host text rejected: {outcome}')
    discarded = bridge.counts['discarded_context']
    while (bridge.counts['completed'] != previous+len(text)
           or bridge.active or bridge.pending):
        if bridge.counts['discarded_context'] != discarded:
            raise RuntimeError('The original editor context changed before queued typing started')
        run.advance()
    run.capture(label)
    if bridge.counts['native_rejected']:
        raise RuntimeError('The native text API refused an in-bounds test character')
    return outcome


def text_trial(args, mode, output):
    run = create_run(args, output, mode, args.checkpoint)
    extra = dict(scope='restored native editor' if args.checkpoint else 'fresh reset and native navigation',
                 checkpoint=str(args.checkpoint) if args.checkpoint else None)
    success = False
    try:
        if args.checkpoint is None:
            fresh_editor(run)
        before = text_state(run.machine)
        extra['before'] = before
        if before['target'].get('encoding_is_numeric') or before['text']:
            raise RuntimeError('Use an empty original text editor for this trial')
        run.capture('empty-native-editor')
        native.save_state(run.machine, output/'empty-native-editor.ppst')
        returns = restoration_observer(run.machine)
        text = 'Hello @[]{}é'
        outcome = type_text(run, text, 'native-direct-typing-rendered')
        after = text_state(run.machine)
        expected = (b'\x80'+text.encode('utf-16-be')).hex()
        if after['raw'] != expected or after['target']['cursor'] != len(text):
            raise RuntimeError('Native encoded buffer/cursor differs from the requested text')
        extra.update(before=before, outcome=outcome, after=after, restoration=returns)
        frame = run.machine.display.frames.get('main')
        if frame is None or not frame.raw:
            raise RuntimeError('Native display produced no frame')
        completed = output/'completed.ppst'
        native.save_state(run.machine, completed)
        restored = native.load_state(run.machine, completed)
        try:
            restored_state = text_state(restored)
            if restored_state['raw'] != after['raw'] or restored_state['target']['cursor'] != len(text):
                raise RuntimeError('Save/load changed the native text or cursor')
            if restored.text_input.pending or restored.text_input.active:
                raise RuntimeError('Host typing resumed from handset save-state data')
            if native.export_context(restored.cpu.save()) != native.export_context(run.machine.cpu.save()):
                raise RuntimeError('Save/load changed the CPU context')
            # A load creates a new host bridge. Reapply the current host
            # preference, as the normal runtime does, and prove it can type
            # once without replaying characters or retaining stale hooks.
            restored.configure_host(run.settings)
            resumed_returns = restoration_observer(restored)
            resumed = restored.text_input.queue_text('Z')
            if resumed['rejected'] or resumed['accepted'] != [ord('Z')]:
                raise RuntimeError('The restored host bridge refused a new character')
            for _ in range(2000):
                if restored.text_input.counts['completed'] == 1:
                    break
                if restored.run(1) != 'budget_exhausted':
                    raise RuntimeError('Original firmware stopped during resumed typing')
            else:
                raise RuntimeError('The restored host bridge never completed new typing')
            resumed_state = text_state(restored)
            if (resumed_state['raw'] != (b'\x80'+(text+'Z').encode('utf-16-be')).hex()
                    or resumed_state['target']['cursor'] != len(text)+1
                    or restored.text_input.active or restored.text_input.pending
                    or len(resumed_returns) != 1):
                raise RuntimeError('Save/load duplicated or altered resumed native typing')
            restored.flash_bus.restore()
            if bytes(restored.flash.data[native.PROTECTED_OFFSET:]) != restored.firmware.data[native.PROTECTED_OFFSET:]:
                raise RuntimeError('Resumed typing changed protected NOR')
            extra.update(resumed_typing_checked=True, resumed_native_text=resumed_state,
                         resumed_cpu_restoration=resumed_returns)
        finally:
            native.dispose(restored)
        # Queued host keys are intentionally absent from handset archives.
        queued = run.machine.text_input.queue_text('Z')
        if queued['rejected'] or not run.machine.text_input.pending:
            raise RuntimeError('Pending-save scenario did not queue a character')
        native.save_state(run.machine, output/'pending-host-key-cancelled.ppst')
        if run.machine.text_input.pending:
            raise RuntimeError('Saving retained pending host characters')
        run.contact('back', 'native-c-after-direct')
        # The matrix/UI release is not the final text event. Original DF11CA
        # queues the semantic C operation; E00F26/E0E6FA can execute in the
        # following CPU slice. Observe that original mutation, not a guessed
        # dwell interval or an immediate generic key-delivery return.
        run.until(lambda: text_state(run.machine)['text'] == text[:-1],
                  'native-c-deletion-committed')
        deleted = text_state(run.machine)
        if deleted['text'] != text[:-1]:
            raise RuntimeError('Original C did not delete the last inserted character')
        run.contact('right', 'native-right-after-direct')
        run.until(lambda: text_state(run.machine)['text'] == deleted['text']+' ',
                  'native-predictive-word-separator-committed')
        right = text_state(run.machine)
        # Original predictive-editor Right may append a word separator. This
        # is native input behavior, rather than a promise of cursor-only motion.
        if right['text'] not in (deleted['text'], deleted['text']+' '):
            raise RuntimeError('Native Right changed existing inserted characters')
        run.contact('3', 'native-digit3-after-direct')
        if right['target']['view'] == 0x180:
            # Original Chinese input presents a candidate list before it
            # commits a character. Preserve that distinction from Latin T9.
            run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                      == 0x03DB5519, 'native-Chinese-input-candidates')
            mixed = text_state(run.machine, right['target'])
            if mixed['text'] != right['text']:
                raise RuntimeError('Native Chinese composition changed committed text early')
            run.contact('back', 'native-c-cancel-Chinese-composition')
            run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C) == 0
                      and (focused_text_target(run.machine) or {}).get('id') == 204,
                      'native-Chinese-composition-cancelled')
        else:
            run.until(lambda: text_state(run.machine)['text'].startswith(right['text'])
                      and text_state(run.machine)['text'] != right['text'],
                      'native-digit3-text-committed')
            mixed = text_state(run.machine)
            if not mixed['text'].startswith(right['text']) or mixed['text'] == right['text']:
                raise RuntimeError('Physical digit3 did not append through the native editor')
            run.contact('back', 'native-c-after-physical3')
            run.until(lambda: text_state(run.machine)['text'] == right['text'],
                      'native-composition-c-deletion-committed')
        before_retype = text_state(run.machine)
        type_text(run, 'X', 'direct-typing-after-native-contacts')
        after_retype = text_state(run.machine)
        if after_retype['text'] != right['text']+'X':
            raise RuntimeError('Direct typing failed after original C/predictive-key editing')
        extra.update(before=before, outcome=outcome, after=after,
                     after_c=deleted, after_right=right, after_physical3=mixed, restoration=returns,
                     after_second_c=before_retype, after_retype=after_retype,
                     save_load_checked=True, pending_host_key_cancelled=True)
        success = True
    except Exception as error:
        extra['error'] = f'{type(error).__name__}: {error}'
    report = run.close(success=success, extra=extra)
    return dict(mode=mode, success=success, error=extra.get('error'),
                output=str(output), restoration_count=len(extra.get('restoration', [])),
                final_native_text=extra.get('after_retype', {}).get('text'),
                protected_nor_unchanged=all(row['protected_nor_unchanged'] for row in run.checkpoints))


def numeric_trial(args, output):
    run = create_run(args, output, 'deterministic', args.numeric_checkpoint)
    calls = []
    extra = dict(scope='restored empty native SMS-center; original Validate and parameter getter')
    success = False
    try:
        before = text_state(run.machine)
        if not before['target'].get('encoding_is_numeric') or before['text']:
            raise RuntimeError('Use an empty native SMS-center checkpoint')
        returns = restoration_observer(run.machine)
        for pc in (0x03D9B3D2, 0x03DC492A):
            def observer(uc, address, size, data):
                context = run.machine.u32(0x030989AC)
                calls.append(run.event('native_sms_center_getter', address=address,
                    context=context, getter_args=[run.machine.cpu.reg(n) for n in range(4)],
                    number_type=run.machine.read(context+0x88, 1)[0],
                    number_length=run.machine.read(context+0x89, 1)[0],
                    number_bytes=run.machine.read(context+0x8A, 21).hex()))
            run.hooks.append(run.machine._code_hook(observer, pc))
        type_text(run, '1234', 'native-direct-number-rendered')
        after = text_state(run.machine)
        if after['raw'] != b'1234'.hex() or after['target']['cursor'] != 4:
            raise RuntimeError('Direct number entry changed the native ASCII format')
        rejected = run.machine.text_input.queue_text('A')
        if rejected['accepted'] or not rejected['rejected']:
            raise RuntimeError('The established number field accepted a letter')
        run.contact('select', 'native-number-options')
        run.until(lambda: run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                  == 0x03D7589D, 'native-validate-option')
        run.contact('select', 'native-number-validated')
        run.until(lambda: any(call['address'] == 0x03DC492A for call in calls)
                  and run.machine.u32(run.machine.u32(0x030989A8)+0x1C)
                  == 0x03D9B3D3, 'native-number-getter-rendered')
        if not any(call['address'] == 0x03DC492A and call['number_length'] == 4
                   and call['number_bytes'].startswith(b'1234'.hex()) for call in calls):
            raise RuntimeError('The original sending-parameter getter did not consume ASCII 1234')
        extra.update(before=before, after=after, rejected_letter=rejected,
                     original_getter_calls=calls, restoration=returns)
        success = True
    except Exception as error:
        extra['error'] = f'{type(error).__name__}: {error}'
    run.close(success=success, extra=extra)
    return dict(mode='numeric', success=success, error=extra.get('error'), output=str(output))


def window_trial(args, output):
    """Exercise actual SDL text events through the normal OT host window."""
    from ot715.window import OT715Window
    import pygame

    run = create_run(args, output, 'realtime', args.checkpoint)
    window = None
    extra, success = {}, False
    try:
        if args.checkpoint is None:
            fresh_editor(run)
        machine = run.machine
        before = text_state(machine)
        if before['text'] or before['target']['encoding_is_numeric']:
            raise RuntimeError('Use an empty original text editor for the SDL trial')
        returns = restoration_observer(machine)
        window = OT715Window(machine.display, machine.keypad, scale=2,
                             sim=machine.sim_card, host_settings=run.settings)
        text = 'Hi 23é'
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2,
            scancode=pygame.KSCAN_2, unicode='2', repeat=False))
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=text))
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_2,
            scancode=pygame.KSCAN_2))
        for _ in range(2000):
            if machine.text_input.counts['completed'] == len(text):
                break
            if machine.run(1, ui=window) != 'budget_exhausted':
                raise RuntimeError('The native SDL-window runtime stopped')
        else:
            raise RuntimeError('SDL text did not reach the original editor')
        state = text_state(machine)
        if (state['text'] != text or state['target']['cursor'] != len(text)
                or machine.keypad.held_keys
                or any(event['name'] == 'ui_key' for event in run.events)):
            raise RuntimeError('SDL typing duplicated a physical digit or altered native text')
        run.capture('sdl-native-text-rendered')
        window.present()
        pygame.image.save(pygame.display.get_surface(), output/'window.png')
        window.set_option('input.allow_any', False)
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text='ignored'))
        if machine.run(1, ui=window) != 'budget_exhausted':
            raise RuntimeError('Disabling SDL direct typing stopped the firmware')
        if machine.text_input.enabled or machine.text_input.pending or text_state(machine)['text'] != text:
            raise RuntimeError('Disabled SDL direct typing accepted characters')
        extra.update(before=before, after=state, restoration=returns,
                     sdl_text_event_checked=True, main_row_digit_not_duplicated=True,
                     disabled_typing_checked=True)
        success = True
    except Exception as error:
        extra['error'] = f'{type(error).__name__}: {error}'
    finally:
        if window is not None:
            window.close()
    run.close(success=success, extra=extra)
    return dict(mode='sdl-window', success=success, error=extra.get('error'), output=str(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, help='Optional external empty native text-editor state')
    parser.add_argument('--numeric-checkpoint', type=Path, help='Optional external empty SMS-center state')
    parser.add_argument('--sdl-window', action='store_true', help='Also exercise SDL TEXTINPUT through the native host window')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--modes', nargs='+', choices=('deterministic', 'realtime'),
                        default=['deterministic', 'realtime'])
    parser.add_argument('--max-quanta', type=int, default=30000)
    parser.add_argument('--timeout', type=float, default=120)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    before_hash = native.digest(args.firmware.read_bytes())
    sources = native.source_hashes()
    started = time.monotonic()
    trials = [text_trial(args, mode, args.output/mode) for mode in args.modes]
    if args.numeric_checkpoint:
        trials.append(numeric_trial(args, args.output/'numeric'))
    if args.sdl_window:
        trials.append(window_trial(args, args.output/'sdl-window'))
    after_hash = native.digest(args.firmware.read_bytes())
    result = dict(success=all(row['success'] for row in trials) and before_hash == after_hash,
        firmware_sha256=before_hash, external_firmware_unchanged=before_hash == after_hash,
        source_revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=native.ROOT,
                                                text=True).strip(),
        source_hashes_before=sources, source_hashes_after=native.source_hashes(),
        validator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        elapsed_host_seconds=time.monotonic()-started, trials=trials,
        evidence='native source bytes, original view rendering, physical contacts and full CPU restoration; glyph coverage follows firmware fonts')
    native.write_json(args.output/'summary.json', result)
    print(json.dumps({key: result[key] for key in ('success', 'external_firmware_unchanged',
                                                 'elapsed_host_seconds', 'trials')}, indent=2))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
