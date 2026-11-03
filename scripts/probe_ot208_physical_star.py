"""Fresh normal-profile physical F3 test; no scripted contact or desktop input.

Only normal SDL F3 events can forward contact7. The probe observes native
readiness and freezes at the causal Star glyph, before any later interaction.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

REPOSITORY = Path(__file__).resolve().parents[1]
if str(REPOSITORY) not in sys.path:
    sys.path.insert(0, str(REPOSITORY))
from scripts import probe_ot208_key_transition as helpers

CONTACT, SCANCODE, SETUP_PC = 7, 60, 0x0801C642
NO_SIM, EDITOR = 0x36E5, 0x36ED


def physical_star_trace_proof(rows, *, require_release=True):
    """Causality only, never an image/physical-acceptance claim by itself."""
    end = next((n for n, r in enumerate(rows) if
        (r.get('category') == 'assertion' and r.get('passed') is False)
        or r.get('event') == 'physical_star_terminal'), len(rows))
    live = rows[:end]
    def host(r, pressed):
        return (r.get('event') == 'host_scancode' and type(r.get('scancode')) is int
            and r['scancode'] == SCANCODE and r.get('pressed') is pressed and not r.get('repeat', False))
    def contact(r, pressed):
        return r.get('event') == 'contact' and r.get('contact') == CONTACT and r.get('pressed') is pressed
    downs = [n for n, r in enumerate(live) if host(r, True) and n + 1 < len(live) and contact(live[n + 1], True)]
    for down in downs:
        if any(r.get('event') == 'contact' and r.get('contact') != 6 for r in live[:down]):
            continue  # Earlier mouse/contact history cannot become a fresh F3 attempt.
        ups = [n for n in range(down + 2, len(live) - 1) if host(live[n], False) and contact(live[n + 1], False)]
        if require_release and not ups:
            continue
        up = ups[0] if ups else None
        callbacks = [(n, r) for n, r in enumerate(live) if n > down + 1
            and r.get('event') == 'native_ui_key_callback' and r.get('code') == 18]
        first = next(((n, r) for n, r in callbacks if r.get('kind') == 1 and r.get('handler') == 0x08027EC1), None)
        replay = next(((n, r) for n, r in callbacks if first is not None and n > first[0]
            and r.get('kind') == 0 and r.get('handler') == 0x08065C6D), None)
        frame = next((n for n, r in enumerate(live) if replay is not None and n > replay[0]
            and r.get('category') == 'lcd' and r.get('event') == 'native_frame'
            and r.get('native_key_event_count', 0) >= replay[1].get('sequence', 2)), None)
        if first is None or replay is None or frame is None:
            continue
        allowed = {down + 1} | ({up + 1} if up is not None else set())
        if any(r.get('event') == 'contact' and n not in allowed for n, r in enumerate(live)
               if down <= n <= max(frame, up + 1 if up is not None else frame)):
            continue
        return dict(causal=True, reason='fresh F3/contact/native callback/frame chain',
            host_down_index=down, host_up_index=up, native_callback_index=first[0],
            editor_replay_index=replay[0], frame_index=frame, terminal_index=end if end < len(rows) else None)
    return dict(causal=False, reason='no complete live F3/contact/native callback/frame chain; late events cannot claim earlier frames',
                terminal_index=end if end < len(rows) else None)


def source_manifest():
    result = helpers.source_manifest()
    path = Path(__file__).resolve()
    result[str(path.relative_to(REPOSITORY)).replace('\\', '/')] = dict(
        bytes=path.stat().st_size, sha256=helpers.sha256(path.read_bytes()))
    return result


def set_probe_status(window, text):
    """Redraw host status only; never reset the display mode/focus while held."""
    if window.status_text != text:
        window.status_text = text
        window._draw()


class PhysicalStarProbe:
    def __init__(self, machine, output, *, trace_records=None):
        from unicorn import UC_HOOK_CODE
        self.machine, self.output = machine, Path(output)
        self.window = None
        self.rows = trace_records if trace_records is not None else []
        self.ready = self.host_down = self.host_up = self.contact_down = self.contact_up = None
        self.visible_star = self.baseline = self.candidate = None
        self.frozen, self.terminal_reason, self.rejection = False, None, None
        self.waiting_for_release, self._expected_contact = False, None
        self.frames, self.frame_records = [], {}
        self.gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, self.frame_boundary)
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self.key_setup, begin=SETUP_PC, end=SETUP_PC)
        self.original_frame_callback = machine.display.on_frame
        machine.display.on_frame = self.native_frame

    def attach_window(self, window):
        if self.window is not None or window.variant != 'alnl1-unlocked' or window.scancode_contacts.get(SCANCODE) != CONTACT:
            raise ValueError('Physical probe requires one normal unlocked F3/contact7 window')
        self.window = window
        original = window._contact
        def observe_owner(contact, owner, pressed):
            if not self.frozen and owner != ('keyboard', SCANCODE):
                self.fail('a mouse or other key owner invalidated the F3-only test')
            # Normal window ownership still updates; a frozen probe never
            # forwards its resulting callback to the captured CPU state.
            original(contact, owner, pressed)
        window._contact = observe_owner

    def read(self, address, size):
        return self.machine.diagnostic_memory_read(address, size)

    def u32(self, address):
        return int.from_bytes(self.read(address, 4), 'little')

    def screens(self):
        data = self.read(0x712C6, 4)
        return [int.from_bytes(data[:2], 'little'), int.from_bytes(data[2:], 'little')]

    def stamp(self):
        m = self.machine
        return dict(instruction_admissions=m.instruction_clock(), device_clock_ticks=m.device_clock(),
                    pc=m.cpu.reg(15), screen_ids=self.screens())

    def freeze(self, reason):
        if not self.frozen:
            self.frozen, self.terminal_reason = True, reason

    def fail(self, reason):
        self.rejection = reason
        self.freeze('physical_star_rejected')
        self.machine.pending = ('trap', 'Physical STAR probe: ' + reason)
        self.machine.uc.emu_stop()

    def key_setup(self, uc, address, width, user):
        if self.ready is not None or self.frozen:
            return
        m = self.machine
        offset = 0x0801C53C - m.profile.image_base
        conditions = dict(
            live_setup=self.read(0x0801C53C, 0x108) == m.firmware.data[offset:offset + 0x108],
            no_sim=self.screens() == [NO_SIM, NO_SIM],
            entry_exit=(self.u32(0x712D0), self.u32(0x712D4)) == (0x0801C53D, 0x08021995),
            softkeys=(self.u32(0xA0300), self.u32(0xA030C)) == (0x0801C259, 0x08051E65),
            keymap=self.u32(0x42DD8) == 0x0823C1E8,
            star_conversion=self.read(0x0825361C, 8) == bytes.fromhex('0a0012000b000a02'),
            star_handler=self.u32(0x71450) == 0x08027EC1,
            no_prior_callback=m.native_key_event_count == 0,
            only_boot_edges=list(m.keypad.recent_edges) == [dict(contact=6, pressed=True, sequence=1),
                dict(contact=6, pressed=False, sequence=2)] and m.keypad.edge_count == 2 and not m.keypad.pressed,
            empty_ring=self.read(0x42E38, 2) == b'\0\0',
            released_cache=self.read(0x42DF0, 6) == b'\xFF' * 6 and self.read(0x42DD2, 1) == b'\0',
            irq_ready=m.native_irq_line(8) == 7 and not m.interrupts.mask & (1 << 7) and not m._pending_contact_irq,
            frame_available=m.display.last_frame is not None)
        if not all(conditions.values()):
            self.fail('native readiness mismatch: ' + ', '.join(k for k, v in conditions.items() if not v))
            return
        self.baseline = m.display.last_frame
        self.ready = dict(**self.stamp(), guards=conditions, baseline_frame=self.baseline.metadata['frame'],
                          baseline_rgb_sha256=helpers.sha256(self.baseline.rgb))
        helpers.write_json(self.output / 'physical-ready.json', self.ready)
        m.trace('input', 'physical_star_ready', **self.ready)
        print('READY_FOR_PHYSICAL_F3: hold F3 about one second, then release once.', flush=True)

    def host_key_event(self, *, scancode, pressed, repeat=False):
        if self.frozen:
            return
        self.machine.trace('input', 'host_scancode', scancode=scancode, pressed=pressed, repeat=repeat, **self.stamp())
        if scancode != SCANCODE or self.ready is None or self.window is None:
            self.fail('only a fresh F3 after the ready marker is supported')
            return
        owners = self.window._owners.get(CONTACT, set())
        if pressed:
            if repeat or self.host_down is not None and self.host_up is None and owners == {('keyboard', SCANCODE)}:
                return
            if self.host_down is not None or owners or self.machine.keypad.pressed:
                self.fail('F3 is repeated, already owned or mixed with another contact')
                return
            self.host_down, self._expected_contact = self.stamp(), True
        else:
            if self.host_down is None or self.host_up is not None or owners != {('keyboard', SCANCODE)}:
                self.fail('F3 keyup lacks its sole physical keyboard owner')
                return
            self.host_up, self._expected_contact = self.stamp(), False

    def contact(self, contact, pressed):
        if self.frozen:
            return
        owners = self.window._owners.get(CONTACT, set()) if self.window is not None else None
        if (contact != CONTACT or self._expected_contact is not pressed
                or owners != ({('keyboard', SCANCODE)} if pressed else set())):
            self.fail('contact edge lacks its immediately preceding F3 envelope; mouse/focus/close cannot supply it')
            return
        # This is the normal window's actual contact callback, never a scripted
        # key or semantic guest-event injection.
        if not self.machine.set_contact(contact, pressed):
            self.fail('physical edge did not change the native matrix')
            return
        record = dict(**self.stamp(), contact=contact, pressed=pressed,
                      keypad_edge_count=self.machine.keypad.edge_count, owner='keyboard F3')
        if pressed:
            self.contact_down = record
        else:
            self.contact_up = record
        self._expected_contact = None
        self.machine.trace('input', 'physical_f3_contact', **record)
        if self.visible_star is not None and self.contact_up is not None:
            self.freeze('physical_native_star_visible')

    def native_frame(self, frame):
        self.original_frame_callback(frame)
        self.frames.append(frame)
        self.frame_records[frame.metadata['frame']] = dict(frame.metadata, **self.stamp(),
            raw_sha256=helpers.sha256(frame.raw), rgb_sha256=helpers.sha256(frame.rgb))
        if not self.frozen and self.host_down is not None:
            self.candidate = frame
            self.gate.arm()

    def frame_boundary(self, uc, address, width, user):
        self.gate.disarm()
        if self.frozen or self.candidate is None or self.baseline is None:
            return
        frame = self.candidate
        causal = physical_star_trace_proof(self.rows, require_release=False)
        text = self.read(0x735C, 64).decode('utf-16le').split('\0', 1)[0]
        changed = helpers.changed_pixels(self.baseline.rgb, frame.rgb)
        glyph = helpers.dark_body_pixels(frame.rgb, frame.width, frame.height)
        if not (causal['causal'] and self.screens() == [EDITOR, EDITOR] and text == '*' and changed and glyph['count']):
            return
        self.visible_star = dict(**self.stamp(), frame=frame.metadata['frame'], editor_text=text,
            changed_pixels=changed, dark_editor_body_pixels=glyph, frame_rgb_sha256=helpers.sha256(frame.rgb),
            causal_trace=causal)
        if self.contact_up is not None:
            self.freeze('physical_native_star_visible')
        else:
            self.waiting_for_release = True
        self.machine.pending = ('stop', self.terminal_reason or 'physical_star_wait_release')
        uc.emu_stop()

    def save_frames(self):
        from PIL import Image
        frames, self.frames = self.frames, []
        for frame in frames:
            name = f"frame-{frame.metadata['frame']:06d}"
            Image.frombytes('RGB', (frame.width, frame.height), frame.rgb).save(self.output / 'frames' / (name + '.png'))
            (self.output / 'frames' / (name + '.rgb565')).write_bytes(frame.raw)
            with (self.output / 'frames/frames.jsonl').open('a', encoding='utf8') as stream:
                stream.write(json.dumps(self.frame_records[frame.metadata['frame']]) + '\n')
            if self.window is not None:
                self.window.displayRGBframe(frame.rgb, frame.width, frame.height)
        self.machine.drain_frames()

    def snapshot(self):
        causal = physical_star_trace_proof(self.rows)
        return dict(classification='PHYSICAL F3 PROBE; no scripted key/contact or desktop automation',
            ready=copy.deepcopy(self.ready), host_down=copy.deepcopy(self.host_down), host_up=copy.deepcopy(self.host_up),
            contact_down=copy.deepcopy(self.contact_down), contact_up=copy.deepcopy(self.contact_up),
            visible_star=copy.deepcopy(self.visible_star), causal_trace=causal,
            successful=self.terminal_reason == 'physical_native_star_visible' and causal['causal'],
            frozen=self.frozen, terminal_reason=self.terminal_reason, rejection=self.rejection,
            guest_patches=False, class_upgrades=False, native_callback_invocation=False,
            paused_guest_for_physical_keyup=self.waiting_for_release,
            release_irq_pending_at_capture=bool(getattr(self.machine, '_pending_contact_irq', False)),
            native_release_handling='not independently proved; editor replay is not physical keyup processing')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scale', type=int, default=4)
    parser.add_argument('--max-admissions', type=int, default=250000)
    args = parser.parse_args(argv)
    try:
        firmware, output = helpers.external_path(args.firmware, 'Firmware'), helpers.external_path(args.output, 'Capture')
        if not firmware.exists() or output.exists() or args.max_admissions <= 0 or not 1 <= args.scale <= 12:
            raise ValueError('Use an existing external firmware, new capture directory and positive limits')
        if firmware.is_relative_to(output) or output.is_relative_to(firmware if firmware.is_dir() else firmware.parent):
            raise ValueError('Capture and firmware directories must be separate')
    except ValueError as error:
        parser.error(str(error))
    sys.path.insert(0, str(REPOSITORY / 'src'))
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from ot208.window import OT208Window
    from phoneemu.errors import Trap
    profile_path = REPOSITORY / 'profiles/ot208-unlocked.toml'
    profile = load_profile(profile_path)
    if profile.variant != 'alnl1-unlocked':
        parser.error('The normal unlocked profile is required')
    before, rows = source_manifest(), []
    output.mkdir(parents=True)
    (output / 'frames').mkdir()
    manifest = dict(started_utc=datetime.now(timezone.utc).isoformat(), command=sys.argv if argv is None else argv,
        sources=before, git=helpers.git_state(), firmware_argument=str(firmware), profile_path=str(profile_path),
        settings=profile.snapshot(), starts_from_reset=True, class_upgrades=False, guest_patches=False,
        reused_nvram=False, classification='PHYSICAL F3 WINDOW PROBE; no automatic key or cursor input')
    helpers.write_json(output / 'source-manifest.json', manifest)
    m = probe = window = None
    result, error, code, admissions = 'initialization_failed', None, 1, 0
    started = last_progress = time.monotonic()
    with (output / 'trace.jsonl').open('x', encoding='utf8') as stream:
        def trace(category, event, **fields):
            row = dict(category=category, event=event, **fields)
            if category in ('lcd', 'input', 'assertion'):
                stream.write(json.dumps(row) + '\n')
                stream.flush()
                rows.append(row)
        try:
            m = OT208Machine(firmware, profile, trace=trace)
            probe = PhysicalStarProbe(m, output, trace_records=rows)
            window = OT208Window(args.scale, on_contact=probe.contact, on_key_event=probe.host_key_event, variant=profile.variant)
            probe.attach_window(window)
            set_probe_status(window, 'Booting firmware. Wait for the F3 ready signal.')
            helper = getattr(m.cpu.native_hooks, 'path', None)
            manifest.update(firmware_sha256=m.firmware_sha256, variant_metadata=m.variant_metadata,
                native_helper=dict(path=str(helper), sha256=helpers.sha256(Path(helper).read_bytes())) if helper else None)
            helpers.write_json(output / 'source-manifest.json', manifest)
            for admissions in range(1, args.max_admissions + 1):
                if not window.poll():
                    result = 'window_closed'
                    break
                if probe.frozen:
                    result = probe.terminal_reason
                    break
                if probe.waiting_for_release:
                    set_probe_status(window, 'Star is visible. Release F3 to finish.')
                    time.sleep(0.02)
                    continue  # Guest remains at its committed glyph boundary.
                result = m.run(1, quantum=profile.quantum)
                probe.save_frames()
                now = time.monotonic()
                if now - last_progress >= 20:
                    print(f'instructions={m.instruction_clock()} frames={m.display.frame_count} '
                          f'ready={probe.ready is not None} F3down={probe.contact_down is not None} '
                          f'F3up={probe.contact_up is not None} elapsed={now-started:.1f}s', flush=True)
                    last_progress = now
                if probe.ready is not None:
                    set_probe_status(window, 'Ready: hold F3 one second, then release once.')
                if result == 'physical_star_wait_release':
                    continue
                if result != 'budget_exhausted':
                    break
            if probe.frozen:
                result = probe.terminal_reason
            code = 0 if result == 'physical_native_star_visible' and probe.snapshot()['successful'] else 2
        except Trap as failure:
            result, error, code = 'diagnostic_stop', str(failure), 1
        except KeyboardInterrupt:
            result, error, code = 'interrupted', 'Operator interrupted; capture preserved', 130
        except (ValueError, OSError) as failure:
            result, error, code = 'probe_error', str(failure), 1
        finally:
            if probe is not None:
                probe.freeze(result)
                probe.save_frames()
            if m is not None:
                diagnostic = m.diagnostic(result, error)
                diagnostic['physical_star_probe'] = probe.snapshot() if probe is not None else None
                helpers.write_json(output / 'diagnostic.json', diagnostic)
                if m.board.remap_state == 3:
                    (output / 'low-ram.bin').write_bytes(m.diagnostic_memory_read(0, profile.low_ram_size))
                    (output / 'sram.bin').write_bytes(m.diagnostic_memory_read(profile.ram_base, profile.ram_size))
                (output / 'reset-window.bin').write_bytes(m.diagnostic_memory_read(0, profile.boot_window_size))
                if m.flash_bus is not None:
                    (output / 'runtime-nor.bin').write_bytes(bytes(m.flash_bus.baseline))
                if m.board.sherif is not None:
                    helpers.write_json(output / 'sherif-authored-words.json',
                        {hex(a): v for a, v in m.board.sherif.known_words.items()})
                if m.display.last_frame is not None:
                    from PIL import Image
                    frame = m.display.last_frame
                    Image.frombytes('RGB', (frame.width, frame.height), frame.rgb).save(output / 'last-frame.png')
                    (output / 'last-frame.rgb565').write_bytes(frame.raw)
    after = source_manifest()
    changes = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    manifest.update(finished_utc=datetime.now(timezone.utc).isoformat(), result=result, error=error,
        run_admissions=admissions, elapsed_seconds=time.monotonic()-started, sources_changed_during_run=changes,
        source_consistency='start/end source hashes identical' if not changes else 'FAILED: source changed')
    helpers.write_json(output / 'source-manifest.json', manifest)
    helpers.write_json(output / 'capture-hashes.json', {str(p.relative_to(output)).replace('\\', '/'):
        helpers.sha256(p.read_bytes()) for p in sorted(output.rglob('*')) if p.is_file()})
    if changes:
        code = 1
    print(f'{result}: {error or ""}\nCapture frozen: {output}', flush=True)
    if window is not None and not window.closed:
        set_probe_status(window, 'Capture frozen. Close window; inputs are ignored.')
        while window.poll():
            time.sleep(0.02)
        window.close()
    return code


if __name__ == '__main__':
    raise SystemExit(main())
