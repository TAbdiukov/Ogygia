"""Source-cold, internal-contact STAR probe; never physical host-key acceptance.

The normal selected profile owns every compatibility input. This script only
observes native boundaries and changes one keypad contact via set_contact().
Firmware, runtime NOR/NVRAM and captures must remain outside the repository.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


REPOSITORY = Path(__file__).resolve().parents[1]
SETUP_PC, STOP_COMMIT_PC = 0x0801C642, 0x080E90D0
CONTACT, MMI_STAR, NO_SIM, EDITOR = 7, 18, 0x36E5, 0x36ED
TRACE_CATEGORIES = frozenset(('boot', 'mmio', 'assertion', 'cpu', 'lcd', 'input'))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf8')


def external_path(value, description):
    path = Path(value).expanduser().resolve()
    if path.is_relative_to(REPOSITORY):
        raise ValueError(f'{description} must be outside the repository: {path}')
    return path


def source_manifest():
    paths = {Path(__file__).resolve(), REPOSITORY / 'profiles/ot208-unlocked.toml'}
    for directory in ('src/ot208', 'src/phoneemu', 'native'):
        root = REPOSITORY / directory
        paths.update(path for path in root.rglob('*')
                     if path.is_file() and path.suffix in ('.py', '.c', '.h'))
    return {str(path.relative_to(REPOSITORY)).replace('\\', '/'):
            dict(bytes=path.stat().st_size, sha256=sha256(path.read_bytes()))
            for path in sorted(paths)}


def git_state():
    def read(*arguments):
        try:
            result = subprocess.run(['git', '-C', str(REPOSITORY), *arguments],
                capture_output=True, text=True, check=False)
            return result.stdout.strip() if result.returncode == 0 else None
        except OSError:
            return None
    return dict(head=read('rev-parse', 'HEAD'), status=read('status', '--short'))


def dark_body_pixels(rgb, width, height):
    """Observe native pixels, excluding status/softkey bars and border row110.

    The blank captured editor has no dark pixel in this interior; its red
    cursor is excluded by requiring all three channels below80. No glyph or
    whole-frame template is supplied to the renderer.
    """
    points = []
    for y in range(16, min(110, height)):
        for x in range(2, max(2, width - 2)):
            offset = 3 * (y * width + x)
            if max(rgb[offset:offset + 3]) < 80:
                points.append((x, y))
    bounds = ([min(x for x, _ in points), min(y for _, y in points),
               max(x for x, _ in points), max(y for _, y in points)]
              if points else None)
    return dict(count=len(points), bounding_box=bounds,
                region='2 <= x < width-2; 16 <= y < 110; all RGB channels < 80')


def changed_pixels(first, second):
    if len(first) != len(second):
        raise ValueError('Native baseline and current RGB frames differ in extent')
    return sum(first[offset:offset + 3] != second[offset:offset + 3]
               for offset in range(0, len(first), 3))


class InternalStarProbe:
    def __init__(self, machine, output):
        from unicorn import UC_HOOK_CODE
        self.machine, self.output = machine, output
        self.press = self.release = self.transition = self.visible_star = None
        self.baseline = self.candidate = None
        self.frames = []
        self.frame_records = {}
        self.gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, self.frame_boundary)
        self.hooks = [machine.uc.hook_add(UC_HOOK_CODE, self.key_setup,
                         begin=SETUP_PC, end=SETUP_PC),
                      machine.uc.hook_add(UC_HOOK_CODE, self.stop_committed,
                         begin=STOP_COMMIT_PC, end=STOP_COMMIT_PC)]
        self.original_frame_callback = machine.display.on_frame
        machine.display.on_frame = self.native_frame

    def read(self, address, size):
        return self.machine.diagnostic_memory_read(address, size)

    def u32(self, address):
        return int.from_bytes(self.read(address, 4), 'little')

    def screens(self):
        data = self.read(0x712C6, 4)
        return [int.from_bytes(data[:2], 'little'), int.from_bytes(data[2:], 'little')]

    def stamp(self):
        m = self.machine
        return dict(instruction_admissions=m.instruction_clock(),
                    device_clock_ticks=m.device_clock(), pc=m.cpu.reg(15),
                    registers=m.cpu.snapshot(), screen_ids=self.screens())

    def fail(self, detail):
        self.machine.pending = ('trap', 'Internal STAR probe guard: ' + detail)
        self.machine.uc.emu_stop()

    def live_code(self, address, size):
        m = self.machine
        offset = address - m.profile.image_base
        return self.read(address, size) == m.firmware.data[offset:offset + size]

    def key_setup(self, uc, address, width, user):
        if self.press is not None:
            return
        m = self.machine
        expected_edges = [dict(contact=6, pressed=True, sequence=1),
                          dict(contact=6, pressed=False, sequence=2)]
        conditions = dict(
            live_native_setup=self.live_code(0x0801C53C, 0x108),
            no_sim=self.screens() == [NO_SIM, NO_SIM],
            entry_exit_handlers=(self.u32(0x712D0), self.u32(0x712D4)) == (0x0801C53D, 0x08021995),
            native_key_registrations=(self.u32(0xA0300), self.u32(0xA030C)) == (0x0801C259, 0x08051E65),
            initialized_keymap=self.u32(0x42DD8) == 0x0823C1E8 and self.read(0x0823C1EF, 1) == b'\x0A',
            driver_to_mmi_star=self.read(0x0825361C, 8) == bytes.fromhex('0a0012000b000a02'),
            no_prior_native_callback=m.native_key_event_count == 0,
            no_prior_internal_contacts=(not m.keypad.pressed and m.keypad.edge_count == 2
                and list(m.keypad.recent_edges) == expected_edges and m.boot_power_contact == 6),
            no_pending_contact_irq=not m._pending_contact_irq,
            empty_native_key_ring=self.read(0x42E38, 2) == b'\0\0',
            native_released_cache=self.read(0x42DF0, 6) == b'\xFF' * 6 and self.read(0x42DD2, 1) == b'\0',
            native_star_handler=self.u32(0x7132C + 16 * MMI_STAR + 4) == 0x08027EC1,
            native_irq_mapping=m.native_irq_line(8) == 7,
            native_irq_registration=self.read(0x40005FA4 + 7 * 12, 12) ==
                bytes.fromhex('07000000c5920e08a4302308'),
            native_irq_unmasked=not m.interrupts.mask & (1 << 7),
            native_frame_available=m.display.last_frame is not None)
        if not all(conditions.values()):
            self.fail('fresh no-SIM setup mismatch: ' + ', '.join(k for k, v in conditions.items() if not v))
            return
        self.baseline = m.display.last_frame
        self.press = dict(**self.stamp(), guards=conditions,
                          baseline_frame=self.baseline.metadata['frame'],
                          baseline_rgb_sha256=sha256(self.baseline.rgb),
                          source='internal headless contact API; no physical host key')
        if not m.set_contact(CONTACT, True):
            self.fail('STAR contact was already held')
            return
        m.trace('input', 'headless_probe_star_pressed', contact=CONTACT, **self.press)
        # Return to the ordinary run loop before this POP executes. Its normal
        # keypad publication delivers the contact; no interrupt is forced here.
        m.pending = ('stop', 'headless_probe_contact_pressed')
        uc.emu_stop()

    def stop_committed(self, uc, address, width, user):
        if self.press is None or self.release is not None:
            return
        m = self.machine
        stop = m.virtual_wt_stop_service.snapshot()
        request = stop.get('request') or {}
        valid = (self.live_code(0x080E90C4, 20)
            and self.read(0x12748, 2) == b'\x03\x01'
            and stop.get('recorded_native_stop_requests') == 1
            and stop.get('invalidating_stop_write') is None
            and request.get('source') == 'continuously-observed-native-store'
            and (request.get('address'), request.get('width'), request.get('value'), request.get('pc'))
                == (0x12749, 1, 1, 0x080E90CE)
            and request.get('commit_device_tick') == m.device_clock()
            and m.keypad.pressed == {CONTACT})
        if not valid:
            self.fail('playing-stop store was not continuously observed before STAR release')
            return
        self.release = dict(**self.stamp(), native_stop_request=request)
        if not m.set_contact(CONTACT, False):
            self.fail('STAR was not held at the native stop commit')
            return
        m.trace('input', 'headless_probe_star_released', contact=CONTACT, **self.release)

    def native_frame(self, frame):
        self.original_frame_callback(frame)
        record = dict(frame.metadata, **self.stamp(), raw_sha256=sha256(frame.raw),
                      rgb_sha256=sha256(frame.rgb))
        self.frame_records[frame.metadata['frame']] = record
        self.frames.append(frame)
        if self.press is not None and self.machine.native_key_event_count:
            self.candidate = frame
            self.gate.arm()

    def frame_boundary(self, uc, address, width, user):
        self.gate.disarm()
        frame = self.candidate
        if frame is None or self.baseline is None:
            return
        m = self.machine
        changed = changed_pixels(self.baseline.rgb, frame.rgb)
        screen = self.screens()
        if self.release is None or screen != [EDITOR, EDITOR] or not changed:
            return
        kinds = {event['kind'] for event in m.native_key_events if event['code'] == MMI_STAR}
        text = self.read(0x735C, 64).decode('utf-16le').split('\0', 1)[0]
        metrics = dark_body_pixels(frame.rgb, frame.width, frame.height)
        proof = dict(**self.stamp(), frame=frame.metadata['frame'], changed_pixels=changed,
                     native_star_callback_kinds=sorted(kinds), editor_text=text,
                     dark_editor_body_pixels=metrics, frame_rgb_sha256=sha256(frame.rgb))
        if self.transition is None:
            self.transition = proof
        if {0, 1} <= kinds and text == '*' and metrics['count'] > 0:
            self.visible_star = proof
            m.pending = ('stop', 'headless_native_star_visible')
            uc.emu_stop()

    def save_frames(self):
        from PIL import Image
        pending, self.frames = self.frames, []
        for frame in pending:
            name = f"frame-{frame.metadata['frame']:06d}"
            Image.frombytes('RGB', (frame.width, frame.height), frame.rgb).save(self.output / 'frames' / (name + '.png'))
            (self.output / 'frames' / (name + '.rgb565')).write_bytes(frame.raw)
            with (self.output / 'frames/frames.jsonl').open('a', encoding='utf8') as stream:
                stream.write(json.dumps(self.frame_records[frame.metadata['frame']]) + '\n')
        m = self.machine
        m.drain_frames()

    def snapshot(self):
        return dict(classification='INTERNAL HEADLESS PROBE; physical host-key acceptance OPEN',
                    contact=CONTACT, driver_key=0x0A, mmi_key=MMI_STAR, key='STAR',
                    press=self.press, release=self.release, first_changed_editor_frame=self.transition,
                    visible_star=self.visible_star, successful=self.visible_star is not None,
                    dispatch_scope='native MMI dispatches including editor replay; not physical down/up labels',
                    guest_patches=False, native_callback_invocation=False,
                    manual_irq_unmask_or_queue_writes=False)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('firmware', type=Path, help='external ALNL1 scatter directory or supported image')
    result.add_argument('--output', type=Path, required=True, help='new external capture directory; must not exist')
    result.add_argument('--max-admissions', type=int, default=250000,
                        help='maximum bounded machine.run calls (default250000, each up to --quantum instructions)')
    result.add_argument('--quantum', type=int, default=100000)
    result.add_argument('--progress-every', type=int, default=250, help='report after this many run admissions')
    return result


def main(argv=None, *, retain_machine=None):
    """Run from reset; an optional host observer may retain objects for inspection."""
    if retain_machine is not None and not callable(retain_machine):
        raise ValueError('retain_machine must be a callable host inspection observer')
    arguments = parser()
    args = arguments.parse_args(argv)
    for field in ('max_admissions', 'quantum', 'progress_every'):
        if getattr(args, field) <= 0:
            arguments.error('--' + field.replace('_', '-') + ' must be positive')
    try:
        firmware = external_path(args.firmware, 'Firmware input')
        output = external_path(args.output, 'Capture output')
        if not firmware.exists():
            raise ValueError(f'Firmware input does not exist: {firmware}')
        if output.exists():
            raise ValueError(f'Refusing to overwrite an existing capture path: {output}')
        if firmware.is_relative_to(output) or output.is_relative_to(firmware if firmware.is_dir() else firmware.parent):
            raise ValueError('Capture output must be separate from the firmware input directory')
    except ValueError as error:
        arguments.error(str(error))

    source = str(REPOSITORY / 'src')
    if source not in sys.path:
        sys.path.insert(0, source)
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.errors import Trap

    profile_path = REPOSITORY / 'profiles/ot208-unlocked.toml'
    profile = load_profile(profile_path)
    if (profile.variant != 'alnl1-unlocked' or profile.wt_stop_policy != 'virtual-first-stop'
            or profile.keytone_start_policy != 'virtual-first-keytone-start'):
        arguments.error('The normal unlocked profile must explicitly select the separately approved stop/start policies')
    before = source_manifest()
    output.mkdir(parents=True, exist_ok=False)
    (output / 'frames').mkdir()
    manifest = dict(started_utc=datetime.now(timezone.utc).isoformat(),
        command=sys.argv if argv is None else [str(Path(__file__)), *map(str, argv)],
        repository=str(REPOSITORY), git=git_state(), sources=before,
        firmware_argument=str(firmware), profile_path=str(profile_path), settings=profile.snapshot(),
        max_run_admissions=args.max_admissions, quantum=args.quantum,
        classification='SOURCE-COLD INTERNAL HEADLESS TEST; physical host-key acceptance OPEN',
        starts_from_reset=True, class_upgrades=False, guest_patches=False,
        reused_nvram=False, output_inputs_and_nvram_external=True)
    write_json(output / 'source-manifest.json', manifest)
    machine = probe = None
    result, error, admissions, code = 'initialization_failed', None, 0, 1
    started = last_progress = time.monotonic()
    print(f'Cold headless STAR probe; captures: {output}', flush=True)
    with (output / 'trace.jsonl').open('x', encoding='utf8') as stream:
        def trace(category, event, **fields):
            if category in TRACE_CATEGORIES:
                stream.write(json.dumps(dict(category=category, event=event, **fields)) + '\n')
        try:
            machine = OT208Machine(firmware, profile, trace=trace)
            probe = InternalStarProbe(machine, output)
            if retain_machine is not None:
                retain_machine(machine, probe)
            manifest['firmware_sha256'] = machine.firmware_sha256
            manifest['variant_metadata'] = machine.variant_metadata
            helper = getattr(machine.cpu.native_hooks, 'path', None)
            manifest['native_helper'] = (dict(path=str(helper), sha256=sha256(Path(helper).read_bytes()))
                                         if helper is not None else None)
            write_json(output / 'source-manifest.json', manifest)
            for admissions in range(1, args.max_admissions + 1):
                result = machine.run(1, quantum=args.quantum)
                probe.save_frames()
                now = time.monotonic()
                if admissions % args.progress_every == 0 or now - last_progress >= 30:
                    print(f'run admissions={admissions} instructions={machine.instruction_clock()} '
                          f'frames={machine.display.frame_count} callbacks={machine.native_key_event_count} '
                          f'pressed={probe.press is not None} released={probe.release is not None} '
                          f'elapsed={now - started:.1f}s', flush=True)
                    last_progress = now
                if result == 'headless_probe_contact_pressed':
                    continue
                if result != 'budget_exhausted':
                    break
            code = 0 if result == 'headless_native_star_visible' else 2
        except Trap as failure:
            result, error, code = 'diagnostic_stop', str(failure), 1
        except KeyboardInterrupt:
            result, error, code = 'interrupted', 'Interrupted by operator; capture preserved', 130
        except (ValueError, OSError) as failure:
            result, error, code = 'probe_error', str(failure), 1
        finally:
            if machine is not None:
                if probe is not None:
                    probe.save_frames()
                diagnostic = machine.diagnostic(result, error)
                diagnostic['headless_probe'] = probe.snapshot() if probe is not None else None
                diagnostic['run_admissions'] = admissions
                write_json(output / 'diagnostic.json', diagnostic)
                if machine.board.remap_state == 3:
                    (output / 'low-ram.bin').write_bytes(machine.diagnostic_memory_read(0, profile.low_ram_size))
                    (output / 'sram.bin').write_bytes(machine.diagnostic_memory_read(profile.ram_base, profile.ram_size))
                (output / 'reset-window.bin').write_bytes(machine.diagnostic_memory_read(0, profile.boot_window_size))
                if machine.flash_bus is not None:
                    (output / 'runtime-nor.bin').write_bytes(bytes(machine.flash_bus.baseline))
                last = machine.display.last_frame
                if last is not None:
                    from PIL import Image
                    Image.frombytes('RGB', (last.width, last.height), last.rgb).save(output / 'last-frame.png')
                    (output / 'last-frame.rgb565').write_bytes(last.raw)
                if machine.board.sherif is not None:
                    write_json(output / 'sherif-authored-words.json',
                        {hex(address): value for address, value in machine.board.sherif.known_words.items()})
            stream.flush()
    after = source_manifest()
    changed_sources = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    manifest.update(finished_utc=datetime.now(timezone.utc).isoformat(), result=result, error=error,
                    run_admissions=admissions, elapsed_seconds=time.monotonic() - started,
                    sources_changed_during_run=changed_sources)
    if changed_sources:
        code = 1
        manifest['source_consistency'] = 'FAILED: relevant source files changed during this run'
    else:
        manifest['source_consistency'] = 'start/end source hashes identical'
    write_json(output / 'source-manifest.json', manifest)
    write_json(output / 'capture-hashes.json',
               {str(path.relative_to(output)).replace('\\', '/'): sha256(path.read_bytes())
                for path in sorted(output.rglob('*')) if path.is_file()})
    print(f'{result}: {error or ""}\nCaptures: {output}\nPhysical host-key acceptance remains OPEN.', flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
