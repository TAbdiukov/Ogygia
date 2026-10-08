"""Passive native ringtone-preview evidence; never supplies sound/device results.

Uses the external supported image and physical keypad contacts. Full fresh-reset
trials observe initialization; a checkpoint is only a subsequent iteration aid.
Private JSON/captures belong beneath artifacts/devices/alcatel-ot715/.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import time

from validate_ot715_milestones import (
    Run, IMAGE_SHA256, digest, native_menu, source_hashes, write_json, home_fields, guest_identity,
)
from ot715.profile import load_profile
from phoneemu.savestates import save_state, load_state
from ot715.machine import OT715Machine
from ot715.state import dispose
from inspect_ot715_ringtones import inventory


PROBES = {
    0x03C25356: 'sound_init_caller', 0x03C254EC: 'sound_init_kick',
    0x03C02D26: 'init_timer_queue', 0x03C02D3E: 'init_timer_arguments',
    0x03C0531C: 'sound_timer_handler', 0x03C05338: 'sound_timer_dispatch',
    0x03C0533C: 'sound_timer_result',
    0x03C043B2: 'sound_completion', 0x03C043CA: 'completion_dispatch',
    0x03C02E78: 'init_selector_callback', 0x03C2569C: 'startup_selector_callback',
    0x03C041E6: 'sound_consumer', 0x03C0592E: 'stream_api',
    0x03C05952: 'stream_native_error', 0x03D19AA6: 'stream_api_return',
    0x03C03F70: 'stream_resource_parser', 0x03CD8D0C: 'dsp_stream_setup',
    0x03CD8B10: 'dsp_action7', 0x03CD8BA2: 'dsp_b5',
    0x03CD8C28: 'dsp_b7', 0x03C02CE0: 'sound_timer_api',
    0x03C0580E: 'tone_api', 0x03C05896: 'tone_array_api',
    0x03C05A0A: 'volume_api', 0x03D1920A: 'sound_request_dispatch',
    0x03D199DC: 'stream_descriptor_builder',
    0x03D0683A: 'sound_selection_request', 0x03D19516: 'tone_descriptor_builder',
    0x03D1A55A: 'request_arbitration0', 0x03D1A62E: 'request_arbitration1',
    0x03D5B4C8: 'sounds_key_handler', 0x03C02D42: 'init_queue_result',
    0x03C03F9C: 'file_open_result', 0x03C03FAC: 'file_header_read_result',
    0x03C040F4: 'file_section_read_result', 0x03C04158: 'file_section_view_result',
    0x03C041A4: 'resource_parser_result',
    0x03D5BC0E: 'focus_preview_arm', 0x03D5B882: 'focus_source_refresh',
    0x03DED410: 'ui_timer_arm', 0x03DC8C8E: 'preview_start',
    0x03DC8DA6: 'preview_continue', 0x03DCA37C: 'preview_sound_request',
    0x03DCA342: 'preview_sound_prepare',
    0x03D5BD2C: 'focus_timer_expiry', 0x03D5BC2C: 'focus_timer_return',
    0x03C043A2: 'restore_sound_event_set',
    0x03C029E2: 'signed_parameter_producer', 0x03C046A8: 'cleanup_parameter_return',
    0x03C04574: 'native_stream_cancel', 0x03C045DE: 'native_seq_cancel',
    0x03C04DF2: 'volume_mode_refresh', 0x03C03C2E: 'stream_mode_refresh',
    0x03C045C2: 'cancel_mode_refresh', 0x03C02ED4: 'mode_refresh_entry',
    0x03C02EF2: 'mode_refresh_row', 0x03C02F6C: 'mode_refresh_limit',
    0x03C02F72: 'mode_refresh_limit',
}


def ram_bytes(machine, pointer, length):
    """Evidence only: unresolved pointers are reported, never followed broadly."""
    if type(pointer) is int and 0x03000000 <= pointer <= 0x03200000-length:
        return machine.read(pointer, length).hex()
    return None


def sound_state(machine):
    handle = machine.read(0x0307EC1C, 1)[0]
    count = machine.read(0x03C458E4, 1)[0]
    entity = machine.u32(0x030E2240+4*handle) if handle < count else None
    valid_entity = (type(entity) is int and
                    (0x03000000 <= entity <= 0x031FFFF4 or
                     0x03A00000 <= entity <= 0x03FFFFF4))
    control = machine.u32(entity+8) if valid_entity else None
    obj = machine.u32(control+8) if ram_bytes(machine, control, 16) is not None else None
    view = machine.u32(0x030989AC)
    return dict(file_ready=machine.read(0x030803AC, 1)[0],
                init_flag=machine.read(0x0307EB9B, 1)[0],
                timer_slot_hex=machine.read(0x0307EB9C, 4).hex(),
                cached_state=machine.read(0x0307EBA0, 1)[0],
                entity_id=handle, entity=entity, control=control,
                control_hex=ram_bytes(machine, control, 32), component=obj,
                view=view, view_hex=ram_bytes(machine, view, 200),
                component_hex=ram_bytes(machine, obj, 32),
                globals_hex=machine.read(0x0307EB88, 0x98).hex(),
                stream_mode=machine.read(0x0307EBE1, 1)[0],
                timebase=machine.u32(0x0307EBD0))


class PreviewProbe:
    """Exact-image, read-only observers, installed before guest reset runs."""
    def __init__(self, machine, *, enabled=True):
        self.machine, self.counts, self.events, self.hooks = machine, Counter(), [], []
        self.last_preview_start = None
        self.pending_reads, self.read_return_hooks = {}, {}
        self.phase = 'boot'
        for pc, name in (PROBES.items() if enabled else ()):
            expected = machine.firmware.data[pc-0x03A00000:pc-0x03A00000+8]
            def observe(uc, address, size, data, name=name, expected=expected):
                if machine.read(address, 8) != expected or not machine.cpu.cpsr & 0x20:
                    raise RuntimeError('Native preview probe code/state differs from external image')
                self.counts[name] += 1
                if name == 'preview_start':
                    self.last_preview_start = dict(count=self.counts[name],
                        source=machine.cpu.reg(1), time=machine.time)
                if len(self.events) >= 10000:
                    return
                cpu = machine.cpu
                event = dict(name=name, phase=self.phase, **machine.context(),
                             registers=[cpu.reg(i) for i in range(16)],
                             task=machine.u32(0x25D4), sound_state=sound_state(machine))
                event['stack_hex'] = ram_bytes(machine, cpu.reg(13), 64)
                if name == 'stream_api':
                    event['descriptor_hex'] = ram_bytes(machine, cpu.reg(0), 12)
                if name == 'stream_api_return':
                    event['status'] = cpu.reg(0)
                if name in ('volume_mode_refresh', 'stream_mode_refresh', 'cancel_mode_refresh',
                            'mode_refresh_entry', 'mode_refresh_row', 'mode_refresh_limit'):
                    if name in ('mode_refresh_row', 'mode_refresh_limit'):
                        # Later code reuses r4 for parameter routing. Only the
                        # first row load still retains the requested mode in r4;
                        # correlate the later limit with mode_refresh_entry.
                        mode = cpu.reg(4) if name == 'mode_refresh_row' else None
                        column = cpu.reg(5) if name == 'mode_refresh_row' else cpu.reg(3)
                        event['row_pointer'] = cpu.reg(1)
                    else:
                        mode, column = cpu.reg(0), cpu.reg(1)
                    event['mode_refresh'] = dict(mode=mode, column=column,
                        saved_mode=machine.read(0x0307EB98, 1)[0],
                        saved_level=machine.read(0x0307EBA2, 1)[0],
                        cached_format=machine.read(0x0307EBE1, 1)[0],
                        parameter_flags=machine.read(0x0307EBA5, 1)[0],
                        component_packet_hex=ram_bytes(machine, event['sound_state']['component'], 32))
                if name in ('sound_request_dispatch', 'request_arbitration0', 'request_arbitration1'):
                    event['request_hex'] = ram_bytes(machine, cpu.reg(0), 192)
                if name.startswith('file_'):
                    event['status'] = cpu.reg(0)
                    event['parser_stack_hex'] = ram_bytes(machine, cpu.reg(13), 0x4c)
                if name == 'resource_parser_result':
                    pointer = machine.u32(0x0307EBBC)
                    length = machine.u32(0x0307EBC8)
                    event['status'] = cpu.reg(4)
                    kind = machine.read(0x0307EBE0, 1)[0]
                    event['source_kind'] = kind
                    event['section_offset' if kind == 1 else 'section_address'] = pointer
                    event['section_bytes'] = length
                    payload = ram_bytes(machine, pointer, length) if kind == 0 and 0 < length <= 65536 else None
                    event['section_sha256'] = digest(bytes.fromhex(payload)) if payload else None
                self.events.append(event)
            self.hooks.append(machine._code_hook(observe, pc))
        if enabled:
            self.hooks.append(machine._code_hook(self.file_read, 0x03C1510A))

    def file_read(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        lr = cpu.reg(14)
        if not 0x03C03B00 <= (lr & ~1) < 0x03C05A00:
            return  # Other native filesystem users are outside this probe.
        expected = m.firmware.data[address-0x03A00000:address-0x03A00000+8]
        if m.read(address, 8) != expected or cpu.cpsr & 0x3f != 0x33 or not lr & 1:
            raise RuntimeError('Native sound file read lost its original Thumb/SVC call')
        key = (cpu.reg(13), lr & ~1, m.u32(0x25D4))
        if key in self.pending_reads:
            raise RuntimeError('Native file-read caller frame overlaps')
        record = dict(name='file_read_requested', phase=self.phase, **m.context(),
                      caller=lr, handle=cpu.reg(0), destination=cpu.reg(1),
                      requested_bytes=cpu.reg(2), count_pointer=cpu.reg(3))
        self.pending_reads[key] = record
        self.counts['file_read_requested'] += 1
        self.events.append(record)
        if key[1] not in self.read_return_hooks:
            self.read_return_hooks[key[1]] = m._code_hook(self.file_return, key[1])

    def file_return(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        request = self.pending_reads.pop(key, None)
        if request is None:
            return
        raw_count = ram_bytes(m, request['count_pointer'], 4)
        amount = int.from_bytes(bytes.fromhex(raw_count), 'little') if raw_count else None
        payload = (ram_bytes(m, request['destination'], amount)
                   if cpu.reg(0) == 0 and amount is not None
                   and 0 <= amount <= min(request['requested_bytes'], 65536) else None)
        self.counts['file_read_completed'] += 1
        self.events.append(dict(name='file_read_completed', phase=self.phase, **m.context(),
            request=request, status=cpu.reg(0), actual_bytes=amount,
            bytes_hex=payload, sha256=digest(bytes.fromhex(payload)) if payload else None))

    def snapshot(self):
        m = self.machine
        return dict(counts=dict(self.counts), events=self.events, sound_state=sound_state(m),
                    host_audio=m.host_audio.snapshot(), dsp=m.dsp_mailbox.snapshot())

    def close(self):
        for hook in self.hooks + list(self.read_return_hooks.values()):
            self.machine.uc.hook_del(hook)


def wait_guest(run, ticks):
    deadline = run.machine.time + ticks
    while run.machine.time < deadline:
        run.advance()


def route_capture(audio, output):
    """Keep a restored tail's already-open capture path truthful."""
    if audio._writer is None:
        audio.output = output
        audio.wav_path = output / 'audio.wav'


def sounds_view(machine):
    """Read the original user view, even while a different controller dispatches.

    Original C1E16 uses 03098888+24*controller: +14 header,+C context,+8 state.
    C2510 temporarily changes 030989A8/AC while dispatching controller events.
    The user stack at 030989E4/depth030989EE retains the visible Sounds view.
    This is observation only; it supplies no menu, source or sound state.
    """
    depth = machine.read(0x030989EE, 1)[0]
    if not 1 <= depth <= 10:
        raise RuntimeError('Original user view stack depth differs')
    controllers = list(machine.read(0x030989E4, depth))
    controller = controllers[-1]
    if controller >= 10:
        raise RuntimeError('Original user view controller differs')
    record = 0x03098888 + 24 * controller
    header, context = machine.u32(record+0x14), machine.u32(record+0x0c)
    if ram_bytes(machine, header, 0x3c) is None or machine.u32(header+0x1c) != 0x03D5B4C9:
        raise RuntimeError('Original Sounds list is not active')
    return dict(header=header, context=context, controller=controller,
                controller_record=record, view_stack=controllers)


def selected_ringtone(machine, catalogue):
    view = sounds_view(machine)
    header = view['header']
    selected = int.from_bytes(machine.read(header+0x2c, 2), 'little')
    count = int.from_bytes(machine.read(header+0x36, 2), 'little')
    if count != len(catalogue['resources']) or selected >= count:
        raise RuntimeError('Native Sounds index/catalogue count differs')
    resource = catalogue['resources'][selected]
    return dict(index=selected, filename=resource['filename'],
                encoded_source_id=resource['encoded_source_id'],
                resource_address=resource['address'], resource_bytes=resource['bytes'], **view)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--strict-sound', action='store_true')
    parser.add_argument('--no-poll-cache', action='store_true')
    parser.add_argument('--no-probes', action='store_true', help='Control trial without extra PC observers')
    parser.add_argument('--boot-only', action='store_true')
    parser.add_argument('--checkpoint', type=Path, help='Matching-policy complete state; not a cold-init proof')
    parser.add_argument('--checkpoint-stage', choices=('home', 'sounds'), default='home')
    parser.add_argument('--discover-menu', action='store_true')
    parser.add_argument('--selection-steps', default='1,1', help='Signed contacts per trial: positive Down, negative Up')
    parser.add_argument('--close-menu', action='store_true', help='Physical C cancels final preview')
    parser.add_argument('--roundtrip-states', action='store_true')
    parser.add_argument('--dwell-phases', type=int, default=4000)
    parser.add_argument('--switch-on-preview', action='store_true',
                        help='Before each next selection, wait for the native preview request instead of its dwell')
    parser.add_argument('--switch-offset-phases', type=int, default=0,
                        help='Additional emulated phases after observing that request; requires --switch-on-preview')
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--max-quanta', type=int, default=100000)
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,audio')
    parser.add_argument('--timing-mode', choices=('deterministic', 'realtime'), default='deterministic',
                        help='Use deterministic device time or the production elapsed board policy')
    args = parser.parse_args()
    if args.timeout <= 0 or args.max_quanta <= 0 or args.dwell_phases <= 0:
        parser.error('Budgets must be positive')
    if args.checkpoint_stage != 'home' and not args.checkpoint:
        parser.error('A Sounds resume point requires --checkpoint')
    if (args.switch_offset_phases < 0 or args.switch_offset_phases and not args.switch_on_preview
            or args.switch_on_preview and (args.no_probes or args.timing_mode != 'deterministic')):
        parser.error('Preview switches require probes, deterministic timing and a nonnegative offset')
    if not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('Use the original supported external KK188451 raw image')
    if args.output.exists():
        parser.error('Output must be a new directory; preserve existing captures')
    try:
        steps = [int(value) for value in args.selection_steps.split(',')]
        if not steps or any(abs(value) > 46 for value in steps):
            raise ValueError
    except ValueError:
        parser.error('selection-steps must be comma-separated integers from -46 to 46 (zero resumes current preview)')
    catalogue = inventory(args.firmware.read_bytes())
    args.nvram = args.output / 'phone.nv'
    args.sound_diagnostics, args.quantum, args.host_config = None, None, None
    args.host_set = ['timing_mode=' + args.timing_mode,
                     'native_poll_cache=' + ('false' if args.no_poll_cache else 'true')]
    profile = replace(load_profile(args.config), sim_inserted=True,
                      sound_diagnostics=not args.strict_sound)
    clone = None
    if args.checkpoint:
        template = OT715Machine(args.firmware, profile=profile,
            output_dir=args.output.parent / (args.output.name+'-loader'), fresh_nvram=True,
            audio_config={'enabled': True, 'playback': False})
        try:
            clone = load_state(template, args.checkpoint)
        finally:
            dispose(template)
        clone.flash.path, clone.display.output_dir = args.nvram, args.output
        route_capture(clone.host_audio, args.output)
        if clone.sound_diagnostics is not None:
            clone.sound_diagnostics.log_path = args.output / 'sound-errors.jsonl'
    run = Run(args, args.output, profile=profile, machine=clone)
    run.machine._input_trace = run.trace
    # A resumed board was constructed before Run's private trace existed.
    # Rebind host-only sinks; never change device/guest state.
    for obj in (run.machine, *vars(run.machine).values()):
        if hasattr(obj, 'trace'):
            obj.trace = run.trace
    probe, success, error = PreviewProbe(run.machine, enabled=not args.no_probes), False, None
    evidence = dict(source_revision=subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], text=True).strip(), source_hashes=source_hashes(),
        instrumentation='read-only PC observers; original physical keypad contacts',
        hardware_profile=profile.snapshot(), checkpoints=[], selections=[])
    evidence['diagnostic_script_hashes'] = {path.name: digest(path.read_bytes())
        for path in (Path(__file__), Path(__file__).with_name('inspect_ot715_ringtones.py'))}
    evidence['initial_guest_identity'] = guest_identity(run.machine)
    try:
        if not args.checkpoint:
            run.until(run.home_visible, 'native-home')
            save_state(run.machine, args.output / 'native-home.ppst')
            evidence['checkpoint_note'] = 'Fresh reset; observes initialization before Home checkpoint'
        else:
            evidence['checkpoint_note'] = 'Post-initialization iteration only; no cold-init inference'
            evidence['checkpoint_origin'] = str(args.checkpoint.resolve())
            evidence['checkpoint_sha256'] = digest(args.checkpoint.read_bytes())
        evidence['home'] = probe.snapshot()
        print('Guest resume point' if args.checkpoint else 'Native Home reached',
              run.machine.time, flush=True)
        if not args.boot_only:
            probe.phase = 'menu'
            if args.checkpoint_stage == 'home':
                run.contact('select', 'home-ok')
                run.until(lambda: not home_fields(run.machine)
                          and run.machine.u32(run.machine.u32(0x030989A8)) == 0x0309E0B0,
                          'native-carousel')
                for index in range(3):
                    run.contact('down', f'carousel-down-{index+1}')
                    wait_guest(run, 300)
                    run.capture(f'carousel-{index+1}-settled')
                run.contact('select', 'my-setup')
                run.until(lambda: native_menu(run.machine) is not None, 'my-setup-list')
                evidence['my_setup_menu'] = native_menu(run.machine)
                save_state(run.machine, args.output / 'my-setup.ppst')
                if args.discover_menu:
                    success = True
                    return 0
                run.choose_menu_entry(1, 'sounds-open')
                wait_guest(run, 1000)
            run.capture('sounds-settled')
            evidence['sounds_menu'] = native_menu(run.machine)
            evidence['sounds_header_hex'] = ram_bytes(run.machine, run.machine.u32(0x030989A8), 80)
            evidence['sounds_context_hex'] = ram_bytes(run.machine, run.machine.u32(0x030989AC), 128)
            save_state(run.machine, args.output / 'sounds.ppst')
            evidence['initial_ringtone'] = selected_ringtone(run.machine, catalogue)
            for index, count in enumerate(steps):
                probe.phase = f'preview-{index+1}'
                before = probe.snapshot()
                selection = dict(index=index+1, steps=count, before=before)
                evidence['selections'].append(selection)
                observed = probe.counts['preview_start']
                for step in range(abs(count)):
                    if step == abs(count) - 1:
                        observed = probe.counts['preview_start']
                    run.contact('down' if count > 0 else 'up', f'ringtone-{index+1}-down-{step+1}')
                selection['selected'] = selected_ringtone(run.machine, catalogue)
                switching = args.switch_on_preview and index + 1 < len(steps)
                if switching:
                    while (probe.last_preview_start is None
                            or probe.last_preview_start['count'] <= observed
                            or probe.last_preview_start['source'] != selection['selected']['encoded_source_id']):
                        run.advance()
                    selection['switch_trigger'] = dict(event='preview_start',
                        time=probe.last_preview_start['time'],
                        observed_at=run.machine.time, source=probe.last_preview_start['source'],
                        offset_phases=args.switch_offset_phases)
                deadline = run.machine.time + (args.switch_offset_phases if switching else args.dwell_phases)
                while run.machine.time < deadline:
                    run.advance()
                    melody = run.machine.dsp_mailbox.guard.melody_stream
                    state_stage = ('playback' if melody.reply_pending else
                                   'streaming' if melody.phase == 'controlled' and melody.data_frames >= 3 else None)
                    tone = run.machine.ial_tone
                    if tone.active and tone.note_due is not None and tone.last_control & 0x8000:
                        state_stage = 'ial-note'
                    done = evidence.setdefault('state_roundtrips', {})
                    if args.roundtrip_states and state_stage is not None and state_stage not in done:
                        state_path = args.output / (f'{state_stage}.ppst' if state_stage == 'ial-note'
                                                   else f'melody-{state_stage}.ppst')
                        save_state(run.machine, state_path)
                        before = (guest_identity(run.machine), run.machine.dsp_mailbox.snapshot(),
                                  tone.snapshot(), run.machine.factory_fallback.tone_resources.snapshot())
                        restored = load_state(run.machine, state_path)
                        try:
                            after = (guest_identity(restored), restored.dsp_mailbox.snapshot(),
                                     restored.ial_tone.snapshot(), restored.factory_fallback.tone_resources.snapshot())
                            if before != after:
                                raise RuntimeError('Melody complete-state roundtrip changed guest state')
                            done[state_stage] = dict(path=str(state_path), time=run.machine.time,
                                guest_unchanged=True, melody=melody.snapshot(), ial_tone=tone.snapshot())
                        finally:
                            dispose(restored)
                run.capture(f'ringtone-{index+1}-dwell')
                selection.update(time=run.machine.time,
                    selected=selected_ringtone(run.machine, catalogue), after=probe.snapshot(),
                    header=ram_bytes(run.machine, run.machine.u32(0x030989A8), 80),
                    context=ram_bytes(run.machine, run.machine.u32(0x030989AC), 128))
            if args.close_menu:
                run.contact('back', 'sounds-c-close')
                wait_guest(run, 500)
                run.capture('sounds-closed')
        success = True
    except Exception as exc:
        error = str(exc)
        print(error, flush=True)
    finally:
        evidence.update(success=success, error=error, preview=probe.snapshot(),
                        final_guest_identity=guest_identity(run.machine),
                        elapsed_host_seconds=time.monotonic()-run.started,
                        publication_sources=run.machine.dsp_mailbox.guard.transmitted_words)
        write_json(args.output / 'preview-evidence.json', evidence)
        probe.close()
        run.close(success=success)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
