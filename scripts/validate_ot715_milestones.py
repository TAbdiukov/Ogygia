"""Repeat native OT-715 game and Language/NOR milestones with an external image.

Run from a new output directory. Only physical keypad contacts alter input;
observers never write guest state. The persistence reader is a separate process
which boots at PC zero using only the writer's committed NOR delta file.
Game input comparisons restore a checkpoint produced by this run, not a fixture.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

from ot715.input import KEY_LOGICAL_CODES
from ot715.boot_measurement import BootMeasurement
from ot715.machine import OT715Machine
from ot715.profile import load_profile
from ot715.state import dispose
from phoneemu.device_definition import load_host_settings
from phoneemu.savestates import export_context, load_state, save_state
from phoneemu.trace import Trace

IMAGE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
PROTECTED_OFFSET = 0xF0000
GAME_STATE = 0x030DA7B0
GAME_XY = 0x030DA040
GAME_FIRE_FLAG = 0x030E48F1
GAME_KEYS = {'6': (15, (0, -2)), '4': (13, (0, 2)),
             '2': (11, (-2, 0)), '8': (17, (2, 0)), '5': (14, (0, 0)),
             'up': (4, (0, 0)), 'left': (3, (0, 0)),
             'down': (5, (0, 0)), 'right': (2, (0, 0))}
PROBES = {
    0x03D7FCAC: 'home_enter',
    0x03D7FCC0: 'home_pop',
    0x03CD86AA: 'sound_cancel_callback', 0x03CD85E4: 'sound_action6_arm',
    0x03CD86DE: 'sound_release_producer',
    0x03EEC5B4: 'game_menu', 0x03EE500E: 'game_init',
    0x03EEC6D8: 'game_start', 0x03EE519A: 'game_input',
    0x03EE52A6: 'game_input_return', 0x03EE8A9E: 'game_translate',
    0x03EE607E: 'game_update', 0x03EE52AA: 'game_render',
    0x03EE5110: 'game_projectile', 0x03D83BB4: 'language_automatic',
    0x03D83BC6: 'language_package', 0x03D83BEE: 'language_selected',
    0x03C12968: 'record_write', 0x03DF0E86: 'ui_key',
    0x03C0A884: 'key_release_publish', 0x03C0A8B2: 'key_release_pop',
    0x03EEC47A: 'splash_init', 0x03EEC498: 'splash_init_pop',
    0x03EEC49A: 'splash_update', 0x03EEC4BA: 'splash_update_pop',
    0x03EEC4BC: 'splash_render', 0x03EEC504: 'splash_render_pop',
    0x03D83C8A: 'language_choice', 0x03D83C9C: 'language_choice_pop',
    0x03C1323A: 'fs_copied', 0x03C0B736: 'fs_queued',
    0x03C12026: 'fs_commit', 0x03C12224: 'fs_commit_result',
    0x03C122C0: 'fs_retired',
    0x03D83B34: 'language_init', 0x03D83C1C: 'language_init_pop',
}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True), encoding='utf8')


def source_hashes():
    paths = sorted(path for path in (ROOT/'src').rglob('*')
                   if path.is_file() and path.suffix in ('.py','.c','.h')) + [Path(__file__).resolve()]
    return {str(path.relative_to(ROOT)).replace('\\', '/'): digest(path.read_bytes()) for path in paths}


def ram_pointer(machine, pointer, length=1):
    if type(pointer) is not int or not 0x03000000 <= pointer <= 0x03200000 - length:
        raise RuntimeError(f'Native pointer outside RAM: {pointer:#x}, length={length}')
    return pointer


def coordinates(machine):
    raw = machine.read(GAME_XY, 4)
    return [int.from_bytes(raw[n:n+2], 'little', signed=True) for n in (0, 2)]


def game_state(machine):
    return machine.read(GAME_STATE, 1)[0]


def games_splash_ready(run):
    m = run.machine
    row = 0x030E4DD4 + 32 * 0x3C
    if (game_state(m) != 0x3C or run.pending_splash
            or tuple(m.u32(row + offset) for offset in (8, 16, 20, 28))
               != (0x03EEC47B, 0x03EEC49B, 0x03EEC4BD, 0x030DA5B4)
            or not 1 <= m.read(0x030DA5B4, 1)[0] <= 10
            or not all(run.counts[name] for name in
                       ('splash_init_return', 'splash_timer_return', 'splash_render_return'))):
        return False
    initialized = next(event for event in run.events if event['name'] == 'splash_init_return')
    return (m.display.lcd_writes > initialized['lcd_writes']
            and m.display.changed['main'] > initialized['changed'])


def home_fields(machine):
    """Observed original state25/class12/layout28, plus its native view stack."""
    pointer = machine.u32(0x030989B0)
    if not 0x03000000 <= pointer <= 0x031FFFFC:
        return False
    depth = machine.read(0x030989EE, 1)[0]
    return (depth == 2 and machine.read(0x030989E4, 2) == b'\1\2'
            and machine.read(pointer, 4) == bytes((25, 0, 12, 28))
            and machine.u32(0x030989AC) == 0x0309DD74)


def release_consumed(events, logical, *, ui=False):
    """Matrix/driver release can precede consumption of a queued UI release."""
    returned = any(e['name'] == 'key_release_return' and e['logical'] == logical
                   for e in events)
    received = any(e['name']=='ui_key' and e['logical']==logical
                   and e['event_id']==0x1682 and e['flags']==8 for e in events)
    return returned and (not ui or received)


def language_choice_committed(run, view, selected, previous, *, after):
    """Selection changes byte+C; byte+D remains the original apply baseline."""
    m = run.machine
    if (m.u32(0x030989AC) != view or run.pending_language
            or m.read(view + 12, 2) != bytes((selected, previous))):
        return False
    header = ram_pointer(m, m.u32(0x030989A8), 0x34)
    if (m.u32(header + 0x1C) != 0x03D83AFB
            or int.from_bytes(m.read(header + 0x2C, 2), 'little') != selected):
        return False
    return any(event['name'] == 'language_choice_return'
               and event['view'] == view and event['selected'] == selected
               and event['checked'] == [selected, previous]
               for event in run.events[after:])


def language_nor_committed(run, *, after):
    """Only retire the matched native queued writes after their NOR work."""
    writes = {(event['record'], event['value']) for event in run.events[after:]
              if event['name'] == 'record_durable'}
    localized = any(event['name'] == 'record_durable' and event['record'] == 0x541C
                    and bytes.fromhex(event['value']).rstrip(b'\0') == b'en'
                    for event in run.events[after:])
    return ({(0x622B, '01'), (0x6205, '04')} <= writes and localized
            and run.machine.flash.pending is None and not run.machine.flash.failed
            and not run.pending_setters and not run.pending_fs_commits)


def language_visible(run, view):
    m = run.machine
    if m.u32(0x030989AC) != view or run.pending_language_init:
        return False
    returned = next((event for event in reversed(run.events)
                     if event['name'] == 'language_init_return' and event['view'] == view), None)
    if returned is None:
        return False
    header = ram_pointer(m, m.u32(0x030989A8), 0x34)
    frame = m.display.frames.get('main')
    return (m.u32(header + 0x1C) == 0x03D83AFB
            and int.from_bytes(m.read(header + 0x32, 2), 'little') == 4
            and m.display.lcd_writes > returned['lcd_before']
            and m.display.changed['main'] > returned['changed_before']
            and frame is not None and digest(frame.raw) != returned['frame_before'])


def native_contact_admission(machine):
    """Original A8CA admits up to five contacts in one main-idle epoch.

    C25666 reads the halfword at3084DF0; A8D6 compares it with30800A0.
    A changed epoch resets the burst count; otherwise A8E8 rejects count>4
    before decoding or publishing a key. Observe that predicate without
    fabricating an epoch change or waiting a guessed number of ticks.
    """
    epoch = int.from_bytes(machine.read(0x03084DF0, 2), 'little')
    previous = int.from_bytes(machine.read(0x030800A0, 2), 'little')
    count = machine.read(0x030800A2, 1)[0]
    return dict(epoch=epoch, previous_epoch=previous, burst_count=count,
                ready=count <= 4 or epoch != previous)


def native_menu(machine):
    """Read the firmware's filtered IDs and live selection, not nominal rows."""
    header = ram_pointer(machine, machine.u32(0x030989A8), 0x38)
    context = ram_pointer(machine, machine.u32(0x030989AC), 0x44)
    if machine.u32(header + 0x1C) != 0x03D572F5:
        return None
    count = int.from_bytes(machine.read(header + 0x36, 2), 'little')
    selected = int.from_bytes(machine.read(header + 0x2C, 2), 'little')
    if count == 0:
        return None  # The original list initializer has not finished.
    if count > 16 or selected >= count:
        raise RuntimeError('Native menu count/selection is outside evidenced bounds')
    return dict(header=header, context=context, selected=selected,
                entries=list(machine.read(context + 0x22, count)))


def guest_identity(machine):
    machine.flash_bus.restore()
    cpu = export_context(machine.cpu.save())  # Private context; never edit live banks.
    return dict(cpu=cpu, low_sha256=digest(machine.read(0, 0x60000)),
                ram_sha256=digest(machine.read(0x03000000, 0x200000)),
                nor_sha256=digest(bytes(machine.flash.data)),
                time=machine.time, quanta=machine.quanta,
                irq=machine.irq.snapshot(), timers=machine.timers.snapshot(),
                frame_timer=machine.frame_timer.snapshot(), keypad=machine.keypad.snapshot())


class Run:
    def __init__(self, args, output, *, fresh=True, machine=None, profile=None):
        self.args, self.output = args, output
        output.mkdir(parents=True, exist_ok=False)
        self.trace = Trace(output, args.trace)
        profile = profile or replace(load_profile(args.config), sim_inserted=True)
        if args.sound_diagnostics is not None:
            profile = replace(profile, sound_diagnostics=args.sound_diagnostics)
        if args.quantum is not None:
            profile = replace(profile, quantum=args.quantum)
        self.machine = machine or OT715Machine(args.firmware, profile=profile,
            trace=self.trace, output_dir=output, nvram=args.nvram,
            fresh_nvram=fresh, audio_config={'enabled': True, 'playback': False})
        self.settings = load_host_settings('alcatel-ot715', args.host_config, args.host_set)
        self.machine.configure_host(self.settings)
        self.machine.display.dump_frames = False
        self.counts, self.events, self.contacts = Counter(), [], []
        self.pending_setters, self.return_hooks = {}, {}
        self.pending_home, self.home_return_hooks = {}, {}
        self.pending_releases, self.release_return_hooks = {}, {}
        self.pending_splash, self.splash_return_hooks = {}, {}
        self.pending_language, self.language_return_hooks = {}, {}
        self.pending_language_init, self.language_init_return_hooks = {}, {}
        self.pending_fs_copies, self.queued_records, self.pending_fs_commits = {}, {}, {}
        self.pending_game_input = None
        self.hooks = []
        self.started = time.monotonic()
        self.initial_quanta = self.machine.quanta
        self.initial_nor = digest(bytes(self.machine.flash.data))
        self.input_nvram = digest(args.nvram.read_bytes()) if args.nvram.exists() else None
        self.native_helper = self.machine.cpu.native_hooks.snapshot()
        native_path = self.native_helper.get('library')
        if native_path is not None:
            self.native_helper['library_sha256'] = digest(Path(native_path).read_bytes())
        self.code = {pc: self.machine.firmware.data[pc-IMAGE_BASE:pc-IMAGE_BASE+8]
                     for pc in PROBES}
        self.boot = None
        if machine is None:
            self.boot = BootMeasurement(self.machine)
            self.boot.activate()
        for pc in PROBES:
            self.hooks.append(self.machine._code_hook(self.observe, pc))
        self.initial = dict(pc=self.machine.cpu.reg(15), time=self.machine.time,
                            quanta=self.machine.quanta, cold_reset=machine is None,
                            nvram_sha256=self.input_nvram, nor_sha256=self.initial_nor)
        self.checkpoints = []

    def event(self, name, **fields):
        cpu = self.machine.cpu
        return dict(name=name, pc=cpu.reg(15), time=self.machine.time,
                    quanta=self.machine.quanta, task=self.machine.u32(0x25D4),
                    cpsr=cpu.cpsr, sp=cpu.reg(13), lr=cpu.reg(14),
                    args=[cpu.reg(i) for i in range(4)], state=game_state(self.machine),
                    # Device snapshots include mutable retained transaction
                    # tokens. Keep evidence at this observed boundary rather
                    # than letting later RELEASE/START work rewrite history.
                    **deepcopy(fields))

    def observe(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError(f'Observer lacks native Thumb/SVC context at{address:#x}')
        if m.read(address, 8) != self.code[address]:
            raise RuntimeError(f'Original probe instructions changed at{address:#x}')
        name = PROBES[address]
        extra = {}
        if name in ('splash_init', 'splash_update', 'splash_render'):
            kind = name.removeprefix('splash_')
            callers = {'init': 0x03EE8889, 'update': 0x03EE8A05, 'render': 0x03EE8A41}
            if game_state(m) != 0x3C or cpu.reg(14) != callers[kind]:
                raise RuntimeError('Games splash callback lacks its original framework caller')
            key = (cpu.reg(13), cpu.reg(14) & ~1, m.u32(0x25D4))
            if key in self.pending_splash:
                raise RuntimeError('Games splash callback return ownership overlaps')
            self.pending_splash[key] = dict(kind=kind, action=cpu.reg(0), lr=cpu.reg(14),
                                            count=m.read(0x030DA5B4, 1)[0], popped=False)
            if key[1] not in self.splash_return_hooks:
                self.splash_return_hooks[key[1]] = m._code_hook(self.splash_returned, key[1])
        elif name in ('splash_init_pop', 'splash_update_pop', 'splash_render_pop'):
            kind = name.split('_')[1]
            frame = 24 if kind == 'render' else 8
            lr = m.u32(cpu.reg(13) + frame - 4)
            key = (cpu.reg(13) + frame, lr & ~1, m.u32(0x25D4))
            call = self.pending_splash.get(key)
            if call is None or call['kind'] != kind or call['lr'] != lr or call['popped']:
                raise RuntimeError('Games splash POP lacks its caller-owned frame')
            call['popped'] = True
        elif name in ('sound_cancel_callback','sound_action6_arm','sound_release_producer'):
            control, descriptor = m.u32(0x03098718), None
            if 0x03000000 <= control <= 0x031FFFF0:
                ring = m.u32(control+12)
                if 0x03000000 <= ring <= 0x031FFFF4:
                    descriptor = dict(control=control,ring=ring,bytes=m.read(ring,12).hex())
            extra = dict(registers=[cpu.reg(i) for i in range(8)],
                         stack_bytes=m.read(cpu.reg(13),16).hex(),
                         native_state=m.read(0x03098714,0x25).hex(),
                         source_descriptor=m.read(0x0307EBAC,8).hex(),
                         packed_generation=m.factory_fallback.key_sound_resources.packed,
                         frame=m.u32(0x03093E50),action=m.read(0x03093DA4,16).hex(),
                         allocation=descriptor,key_stream=m.dsp_mailbox.guard.key_sound_stream.snapshot())
        elif name == 'key_release_publish':
            # Original A87C pushes{r4,r5,r7,lr}; A884 publishes event1682,
            # then A8AE/A8B0 clear native held-state bytes before A8B2 POPs.
            # Await the committed caller return before repeating contacts;
            # otherwise an acknowledged matrix edge can still debounce into
            # a held-key repeat while the native release remains unfinished.
            if cpu.reg(1) != 0x1682 or cpu.reg(0) not in set(KEY_LOGICAL_CODES.values()) | {25}:
                raise RuntimeError('Native release publication has an unexpected key/event')
            saved_lr = m.u32(cpu.reg(13)+12)
            if not saved_lr & 1:
                raise RuntimeError('Native key release lacks a Thumb caller')
            key = (cpu.reg(13)+16, saved_lr & ~1, m.u32(0x25D4))
            if key in self.pending_releases:
                raise RuntimeError('Native key release return ownership overlaps')
            self.pending_releases[key] = dict(logical=cpu.reg(0), lr=saved_lr, popped=False)
            if key[1] not in self.release_return_hooks:
                self.release_return_hooks[key[1]] = m._code_hook(self.release_returned, key[1])
            extra = dict(logical=cpu.reg(0), event_id=cpu.reg(1))
        elif name == 'key_release_pop':
            key = (cpu.reg(13)+16, m.u32(cpu.reg(13)+12)&~1, m.u32(0x25D4))
            call = self.pending_releases.get(key)
            if call is None or call['lr'] != m.u32(cpu.reg(13)+12) or call['popped']:
                raise RuntimeError('Native key release POP lacks its caller-owned frame')
            call['popped'] = True
            extra = dict(logical=call['logical'])
        elif name == 'home_enter':
            key = (cpu.reg(13), cpu.reg(14) & ~1, m.u32(0x25D4))
            if key in self.pending_home:
                raise RuntimeError('Original Home handler ownership overlaps')
            self.pending_home[key] = dict(lr=cpu.reg(14), popped=False)
            if key[1] not in self.home_return_hooks:
                self.home_return_hooks[key[1]] = m._code_hook(self.home_returned, key[1])
        elif name == 'home_pop':
            key = (cpu.reg(13)+8, m.u32(cpu.reg(13)+4)&~1, m.u32(0x25D4))
            call = self.pending_home.get(key)
            if call is None or call['lr'] != m.u32(cpu.reg(13)+4) or call['popped']:
                raise RuntimeError('Original Home POP lacks its caller-owned frame')
            # Raw FCAC pushes{r7,lr}; FCC0 is the corresponding POP{r7,pc}.
            # The caller hook below proves that this POP actually committed.
            call['popped'] = True
        elif name == 'ui_key':
            packet = m.u32(cpu.reg(13) + 8)
            if not 0x03000000 <= packet <= 0x031FFFEC:
                return
            raw = m.read(packet, 20)
            if int.from_bytes(raw[6:8], 'little') != 20:
                return
            extra = dict(logical=raw[16], translated=cpu.reg(0),
                         event_id=int.from_bytes(raw[12:16], 'little'), flags=raw[17])
        elif name in ('game_input', 'game_input_return'):
            extra = dict(xy=coordinates(m), fire_flag=m.read(GAME_FIRE_FLAG, 1)[0])
            if name == 'game_input':
                if self.pending_game_input is not None or cpu.reg(14) != 0x03EEC6FB:
                    raise RuntimeError('Game input lacks its original framework caller')
                self.pending_game_input = dict(sp=cpu.reg(13), task=m.u32(0x25D4), action=cpu.reg(0))
            else:
                call = self.pending_game_input
                if (call is None or cpu.reg(13)!=call['sp']-16 or m.u32(0x25D4)!=call['task']
                        or m.u32(cpu.reg(13)+12)!=0x03EEC6FB):
                    raise RuntimeError('Game input return lacks its original caller-owned frame')
                extra['action'] = call['action']
                self.pending_game_input = None
        elif name == 'language_selected':
            view = ram_pointer(m, cpu.reg(4), 14)
            extra = dict(view=view, checked=list(m.read(view + 12, 2)))
        elif name == 'language_init':
            view = ram_pointer(m, m.u32(0x030989AC), 16)
            if not cpu.reg(14) & 1:
                raise RuntimeError('Language initialization lacks its Thumb caller')
            key = (cpu.reg(13), cpu.reg(14) & ~1, m.u32(0x25D4))
            if key in self.pending_language_init:
                raise RuntimeError('Language initializer return ownership overlaps')
            frame = m.display.frames.get('main')
            self.pending_language_init[key] = dict(view=view, lr=cpu.reg(14), popped=False,
                lcd_before=m.display.lcd_writes, changed_before=m.display.changed['main'],
                frame_before=None if frame is None else digest(frame.raw))
            if key[1] not in self.language_init_return_hooks:
                self.language_init_return_hooks[key[1]] = m._code_hook(self.language_initialized, key[1])
        elif name == 'language_init_pop':
            key = (cpu.reg(13) + 24, m.u32(cpu.reg(13) + 20) & ~1, m.u32(0x25D4))
            call = self.pending_language_init.get(key)
            if call is None or call['lr'] != m.u32(cpu.reg(13) + 20) or call['popped']:
                raise RuntimeError('Language initializer POP lacks its caller-owned frame')
            call['popped'] = True
        elif name == 'language_choice':
            view = ram_pointer(m, m.u32(0x030989AC), 14)
            header = ram_pointer(m, m.u32(0x030989A8), 0x34)
            selected = int.from_bytes(m.read(header + 0x2C, 2), 'little')
            if (m.u32(header + 0x1C) != 0x03D83AFB or selected > 4
                    or not cpu.reg(14) & 1
                    or not any(e['name'] == 'language_selected' and e['view'] == view
                               for e in self.events)):
                raise RuntimeError('Language selection lacks its initialized native view')
            key = (cpu.reg(13), cpu.reg(14) & ~1, m.u32(0x25D4))
            if key in self.pending_language:
                raise RuntimeError('Language selection return ownership overlaps')
            self.pending_language[key] = dict(view=view, selected=selected,
                previous=m.read(view + 13, 1)[0], lr=cpu.reg(14), popped=False)
            if key[1] not in self.language_return_hooks:
                self.language_return_hooks[key[1]] = m._code_hook(self.language_returned, key[1])
            extra = dict(view=view, selected=selected)
        elif name == 'language_choice_pop':
            key = (cpu.reg(13) + 8, m.u32(cpu.reg(13) + 4) & ~1, m.u32(0x25D4))
            call = self.pending_language.get(key)
            if call is None or call['lr'] != m.u32(cpu.reg(13) + 4) or call['popped']:
                raise RuntimeError('Language selection POP lacks its caller-owned frame')
            call['popped'] = True
        elif name == 'record_write':
            if cpu.reg(0) not in (0x622B, 0x6205, 0x541C):
                return
            length = cpu.reg(2)
            if cpu.reg(0) != 0x541C and length != 1:
                raise RuntimeError('Native Language setter must write one byte')
            if not 1 <= length <= 16:
                raise RuntimeError('Native Language record size exceeds the observed scope')
            source = ram_pointer(m, cpu.reg(1), length)
            extra = dict(record=cpu.reg(0), source_bytes=m.read(source, length).hex(), length=length)
            key = (cpu.reg(13), cpu.reg(14) & ~1, m.u32(0x25D4))
            if key in self.pending_setters:
                raise RuntimeError('Native setter return ownership overlaps')
            self.pending_setters[key] = dict(record=cpu.reg(0), value=extra['source_bytes'], length=length)
            if key[1] not in self.return_hooks:
                self.return_hooks[key[1]] = m._code_hook(self.setter_returned, key[1])
        elif name == 'fs_copied':
            setters = [call for key, call in self.pending_setters.items()
                       if key[2] == m.u32(0x25D4) and cpu.reg(13) < key[0]]
            if not setters:
                return
            if len(setters) != 1 or cpu.reg(5) != 16:
                raise RuntimeError('Native record queue copy lacks its sole setter owner')
            call = setters[0]
            node = ram_pointer(m, m.u32(cpu.reg(13) + 0x10), 24 + call['length'])
            packet = node + 8
            raw = m.read(packet, 16 + call['length'])
            saved_lr = m.u32(cpu.reg(13) + 0x3C)
            if (saved_lr != 0x03C0B737 or cpu.reg(4) != m.u32(0x0308020C)
                    or int.from_bytes(m.read(node + 4, 2), 'little') != len(raw)
                    or raw[12] != 2 or raw[13] != 0
                    or raw[16:].hex() != call['value']):
                raise RuntimeError('Native record queue copy has unexpected metadata/data')
            key = (cpu.reg(13) + 64, m.u32(0x25D4))
            self.pending_fs_copies[key] = dict(**call, packet=packet,
                index=int.from_bytes(raw[8:10], 'little'), raw=raw.hex())
            extra = dict(**self.pending_fs_copies[key])
        elif name == 'fs_queued':
            key = (cpu.reg(13), m.u32(0x25D4))
            call = self.pending_fs_copies.pop(key, None)
            if call is None:
                return
            if cpu.reg(0) != 0 or call['packet'] in self.queued_records:
                raise RuntimeError('Native record queue admission failed or overlaps')
            self.queued_records[call['packet']] = call
            extra = dict(**call)
        elif name == 'fs_commit':
            packet = cpu.reg(0) - 16
            call = self.queued_records.get(packet)
            if call is None:
                return
            if (cpu.reg(14) != 0x03C12225 or cpu.reg(2) != call['index']
                    or cpu.reg(3) != call['length'] or m.u32(cpu.reg(13) + 4) != 2
                    or m.read(packet, 16 + call['length']).hex() != call['raw']):
                raise RuntimeError('Native filesystem writer lacks its exact queued record')
            key = (cpu.reg(13), m.u32(0x25D4))
            if key in self.pending_fs_commits:
                raise RuntimeError('Native filesystem record commit ownership overlaps')
            self.pending_fs_commits[key] = dict(**call, before=m.flash.completed, result=None)
            extra = dict(**self.pending_fs_commits[key])
        elif name == 'fs_commit_result':
            key = (cpu.reg(13), m.u32(0x25D4))
            call = self.pending_fs_commits.get(key)
            if call is None:
                return
            if (cpu.reg(0) != 0 or m.u32(cpu.reg(13) + 0x18) != call['packet']
                    or m.flash.completed <= call['before'] or m.flash.pending is not None
                    or m.flash.failed):
                raise RuntimeError('Native filesystem record did not complete its NOR work')
            call['result'] = cpu.reg(0)
            extra = dict(**call, completed=m.flash.completed)
        elif name == 'fs_retired':
            key = (cpu.reg(13), m.u32(0x25D4))
            call = self.pending_fs_commits.get(key)
            if call is None:
                return
            if (call['result'] != 0 or cpu.reg(0) != 0
                    or m.u32(cpu.reg(13) + 0x18) != call['packet']):
                raise RuntimeError('Native filesystem queue retirement lacks its successful commit')
            self.pending_fs_commits.pop(key)
            self.queued_records.pop(call['packet'])
            self.events.append(self.event('record_durable', **call, completed=m.flash.completed))
            extra = dict(record=call['record'], value=call['value'], packet=call['packet'])
        self.counts[name] += 1
        row = self.event(name, **extra)
        if name not in ('game_update', 'game_render') or self.counts[name] <= 12:
            self.events.append(row)

    def setter_returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_setters.pop(key, None)
        if call is not None:
            self.events.append(self.event('record_write_return', **call, result=cpu.reg(0)))

    def language_returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_language.get(key)
        if call is None or not call['popped']:
            return
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Committed Language selection lacks native Thumb/SVC context')
        checked = list(m.read(call['view'] + 12, 2))
        if checked != [call['selected'], call['previous']]:
            raise RuntimeError('Original Language selection changed its retained apply baseline')
        self.pending_language.pop(key)
        self.counts['language_choice_return'] += 1
        self.events.append(self.event('language_choice_return', view=call['view'],
                                      selected=call['selected'], checked=checked))

    def language_initialized(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_language_init.get(key)
        if call is None or not call['popped']:
            return
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Committed Language initialization lacks native Thumb/SVC context')
        self.pending_language_init.pop(key)
        self.counts['language_init_return'] += 1
        self.events.append(self.event('language_init_return', view=call['view'], saved_lr=call['lr'],
            lcd_before=call['lcd_before'], changed_before=call['changed_before'],
            frame_before=call['frame_before'], checked=list(m.read(call['view'] + 12, 2))))

    def home_returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_home.get(key)
        if call is None or not call['popped']:
            return
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Committed Home return lacks native Thumb/SVC context')
        self.pending_home.pop(key)
        self.counts['home_return'] += 1
        frame = m.display.frames.get('main')
        self.events.append(self.event('home_return', lcd_writes=m.display.lcd_writes,
                                      changed=m.display.changed['main'],
                                      frame_sha256=None if frame is None else digest(frame.raw)))

    def release_returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_releases.get(key)
        if call is None or not call['popped']:
            return
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Committed key release lacks native Thumb/SVC context')
        self.pending_releases.pop(key)
        self.counts['key_release_return'] += 1
        self.events.append(self.event('key_release_return', logical=call['logical']))

    def splash_returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending_splash.get(key)
        if call is None or not call['popped']:
            return
        if cpu.reg(15) != address or cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Committed Games splash callback lacks native Thumb/SVC context')
        self.pending_splash.pop(key)
        name = f"splash_{call['kind']}_return"
        count = m.read(0x030DA5B4, 1)[0]
        if call['kind'] == 'update' and call['action'] == 19:
            if call['count'] >= 10 or count != call['count'] + 1 or cpu.reg(0) != 19:
                # A completed splash may return7 and transition normally;
                # only a genuine unfinished timer update establishes readiness.
                return
            name = 'splash_timer_return'
        self.counts[name] += 1
        self.events.append(self.event(name, action=call['action'], count=count,
                                      lcd_writes=m.display.lcd_writes,
                                      changed=m.display.changed['main']))

    def advance(self, quanta=1):
        m = self.machine
        if (m.quanta - self.initial_quanta >= self.args.max_quanta
                or time.monotonic() - self.started > self.args.timeout):
            raise RuntimeError('Validation budget exhausted; no milestone inferred')
        result = m.run(quanta)
        if self.boot is not None:
            self.boot.observe()
        if result != 'budget_exhausted':
            raise RuntimeError(f'Original firmware stopped: {result}')

    def until(self, predicate, label):
        while not predicate():
            self.advance()
        self.capture(label)

    def sound_idle(self):
        box = self.machine.dsp_mailbox
        stream = box.guard.key_sound_stream
        return (box.active is None and box.reply is None and not box.staged
                and stream.phase == 'idle' and stream.inflight is None)

    def contact(self, key, label):
        m = self.machine
        if m.keypad.held_keys or m.keypad.pending_events:
            raise RuntimeError('Previous physical contacts are not released')
        requested_at = m.time
        while not native_contact_admission(m)['ready']:
            self.advance()
        admission = native_contact_admission(m)
        before = len(self.events)
        logical = KEY_LOGICAL_CODES[key]
        self.contacts.append(dict(key=key, logical=logical, requested_at=requested_at,
                                  pressed_at=m.time, quanta=m.quanta, admission=admission))
        if not m.keypad.press(key):
            raise RuntimeError('Physical press did not change contacts')
        try:
            def consumed():
                return any((e['name'] == 'ui_key' and e['logical'] == logical
                            and e['event_id'] == 0x1680 and e['flags'] == 8)
                           or (e['name'] == 'game_translate' and e['args'][0] == logical)
                           for e in self.events[before:])
            while not consumed():
                self.advance()
        finally:
            m.keypad.release(key)
        self.contacts[-1]['released_at'] = m.time
        ui_contact = any(e['name']=='ui_key' and e['logical']==logical
                         and e['event_id']==0x1680 and e['flags']==8
                         for e in self.events[before:])
        self.contacts[-1]['consumer'] = 'ui' if ui_contact else 'game_translate'
        frame = m.frame_timer.frame_events
        while (m.keypad.pending_events or m.frame_timer.frame_events <= frame or not self.sound_idle()
                or not release_consumed(self.events[before:], logical, ui=ui_contact)):
            self.advance()
        self.contacts[-1]['native_release_return_at'] = next(
            e['time'] for e in self.events[before:]
            if e['name']=='key_release_return' and e['logical']==logical)
        if ui_contact:
            self.contacts[-1]['ui_release_consumed_at'] = next(
                e['time'] for e in self.events[before:]
                if e['name']=='ui_key' and e['logical']==logical and e['event_id']==0x1682 and e['flags']==8)
        self.capture(label)

    def capture(self, label):
        m = self.machine
        m.flash_bus.restore()
        if bytes(m.flash.data[PROTECTED_OFFSET:]) != m.firmware.data[PROTECTED_OFFSET:]:
            raise RuntimeError('Protected NOR changed')
        m.display.capture_if_dirty(m.read)
        frame = m.display.frames.get('main')
        image = f'{len(self.checkpoints)+1:03d}-{label}.png'
        if frame is not None:
            frame.image.save(self.output / image)
        row = dict(label=label, time=m.time, quanta=m.quanta, pc=m.cpu.reg(15),
                   game_state=game_state(m), coordinates=coordinates(m), counts=dict(self.counts),
                   display=m.display.snapshot(), flash=m.flash.snapshot(),
                   image=image if frame is not None else None,
                   protected_nor_unchanged=True, elapsed_host_seconds=time.monotonic()-self.started)
        self.checkpoints.append(row)
        write_json(self.output / 'checkpoints.json', self.checkpoints)
        return row

    def boot_home(self):
        if (self.initial['pc'],self.initial['time'],self.initial['quanta'],self.initial['cold_reset']) != (0,0,0,True):
            raise RuntimeError('Milestone validation must begin at the real reset vector')
        self.until(self.home_visible, 'native-home')
        self.contact('select', 'home-ok')
        # Home fields alone are insufficient: original OK must reach its carousel.
        self.until(lambda: not home_fields(self.machine)
                   and self.machine.u32(self.machine.u32(0x030989A8)) == 0x0309E0B0,
                   'native-carousel')

    def home_visible(self):
        returned = next((e for e in self.events if e['name']=='home_return'), None)
        frame = self.machine.display.frames.get('main')
        return (self.boot is not None and 'home_visible' in self.boot.events
                and self.counts['home_return']>0
                and home_fields(self.machine) and self.sound_idle()
                and returned is not None and frame is not None
                and self.machine.display.lcd_writes>returned['lcd_writes']
                and digest(frame.raw)!=returned['frame_sha256'])

    def choose_menu_entry(self, entry, label):
        while True:
            # Native drawing can temporarily withdraw the menu header after a
            # physical contact returns. Observe the requested filtered list
            # again before reading selection; do not require a sound lifecycle
            # to make this unrelated UI transition slow enough for the tool.
            self.until(lambda: (view := native_menu(self.machine)) is not None
                       and entry in view['entries'], label+'-filtered-list')
            view = native_menu(self.machine)
            if view['selected'] == view['entries'].index(entry):
                break
            self.contact('down', label + '-down')
        self.contact('select', label)

    def language(self):
        self.boot_home()
        for index in range(4): self.contact('down', f'carousel-tools-{index+1}')
        self.contact('select', 'tools-list')
        self.choose_menu_entry(24, 'tools-settings')
        self.choose_menu_entry(83, 'language-list')
        self.until(lambda: self.counts['language_selected'] > 0, 'language-ready')
        selected = next(e for e in reversed(self.events) if e['name'] == 'language_selected')
        view = selected['view']
        self.until(lambda: language_visible(self, view), 'language-visible')
        package_ptr = ram_pointer(self.machine, self.machine.u32(view + 8), 4)
        packages = list(self.machine.read(package_ptr, 4))
        if packages != [4, 0x15, 0x90, 0x91]:
            raise RuntimeError(f'Unexpected original Language package IDs: {packages}')
        return view, packages

    def close(self, *, success=False, extra=None):
        report = dict(success=success, initial=self.initial, profile=self.machine.profile.snapshot(),
                      host_settings=self.settings,
                      native_helper=self.native_helper,
                      firmware_sha256=self.machine.firmware.sha256, counts=dict(self.counts),
                      events=self.events, contacts=self.contacts, checkpoints=self.checkpoints,
                      pending_setters=list(self.pending_setters.values()),
                      pending_releases=list(self.pending_releases.values()),
                      pending_splash=list(self.pending_splash.values()),
                      pending_language=list(self.pending_language.values()),
                      pending_language_init=list(self.pending_language_init.values()),
                      queued_records=list(self.queued_records.values()),
                      pending_fs_copies=list(self.pending_fs_copies.values()),
                      pending_fs_commits=list(self.pending_fs_commits.values()),
                      final=self.machine.snapshot(), **(extra or {}))
        if self.boot is not None:
            report['boot_measurement'] = self.boot.snapshot()
        try:
            self.capture('final')
            if not success:
                # Preserve passive context for an exact native blocker without
                # trying to serialize a failed instruction/device transaction.
                for name, address, length in (('failure-low.bin', 0, 0x60000),
                                              ('failure-ram.bin', 0x03000000, 0x200000)):
                    (self.output / name).write_bytes(self.machine.read(address, length))
            self.machine.flash.save()
            report['nor_sha256'] = digest(bytes(self.machine.flash.data))
            report['saved_nvram_sha256'] = (digest(self.args.nvram.read_bytes())
                                            if self.args.nvram.exists() else None)
        finally:
            for hook in (self.hooks + list(self.return_hooks.values())
                         + list(self.home_return_hooks.values())
                         + list(self.release_return_hooks.values())
                         + list(self.splash_return_hooks.values())
                         + list(self.language_return_hooks.values())
                         + list(self.language_init_return_hooks.values())):
                self.machine.uc.hook_del(hook)
            if self.boot is not None:
                self.boot.close()
            dispose(self.machine)
            self.trace.close()
            write_json(self.output / 'report.json', report)
        return report


def game_controls(run, checkpoint):
    """Identical native checkpoint origin; baseline runs the exact same quanta."""
    results = {}
    for key, (action, delta) in GAME_KEYS.items():
        pair = []
        for input_key in (key, None):
            clone = load_state(run.machine, checkpoint)
            directory = run.output / ('input-' + key + ('-key' if input_key else '-none'))
            child_args = argparse.Namespace(**vars(run.args))
            child_args.nvram = directory / 'phone.nv'
            child_args.host_set = list(run.args.host_set) + ['timing_mode=deterministic']
            clone.flash.path = child_args.nvram
            clone.display.output_dir = directory
            child = Run(child_args, directory,
                        machine=clone)
            identity = guest_identity(clone)
            success = False
            try:
                if input_key:
                    child.contact(input_key, 'physical-key')
                    child.until(lambda: child.counts['game_input_return'] >= 1, 'native-input-return')
                    quanta = clone.quanta - identity['quanta']
                    held_identity = identity
                else:
                    if identity != held_identity:
                        raise RuntimeError('Paired game phones differ before physical input')
                    child.advance(quanta)
                child.capture('comparison-end')
                relevant = [e for e in child.events if e['name'] in
                            ('game_input', 'game_input_return', 'game_projectile')]
                pair.append(dict(initial=identity, quanta=quanta, final_xy=coordinates(clone),
                                 native_input=relevant, counts=dict(child.counts)))
                success = True
            finally:
                child.close(success=success,extra=dict(checkpoint_origin=str(checkpoint.resolve()),
                            checkpoint_sha256=digest(checkpoint.read_bytes()),physical_input=input_key))
        entry = next((e for e in pair[0]['native_input'] if e['name']=='game_input'), None)
        returned = next((e for e in pair[0]['native_input'] if e['name']=='game_input_return'), None)
        if entry is None or returned is None or entry['args'][0] != action:
            raise RuntimeError(f'Physical{key} lacks its original action{action}/return')
        actual_delta = [b-a for a,b in zip(entry['xy'], returned['xy'])]
        if actual_delta != list(delta):
            raise RuntimeError(f'Physical{key} native coordinate delta{actual_delta} !={delta}')
        if key == '5' and not any(e['name']=='game_projectile' for e in pair[0]['native_input']):
            raise RuntimeError('Physical digit5 did not execute the original projectile producer')
        if key == '6' and pair[1]['final_xy'] == pair[0]['final_xy']:
            raise RuntimeError('Digit6 has no causal difference against its no-input comparison')
        results[key] = dict(action=action, delta=actual_delta, pair=pair)
        write_json(run.output / 'game-controls.json', results)
    return results


def worker(args):
    run = Run(args, args.output, fresh=args.worker != 'read')
    success, extra = False, {}
    try:
        if args.worker == 'game':
            run.boot_home()
            for index in range(5): run.contact('down', f'carousel-games-{index+1}')
            run.contact('select', 'games-entry')
            run.until(lambda: game_state(run.machine)==0x3C, 'games-splash')
            # State3C can exist before its foreground widget receives the
            # initial draw. Early OK is consumed globally and aborts launch.
            # Await the original timer/update and committed visible rendering.
            run.until(lambda: games_splash_ready(run), 'games-splash-visible')
            run.contact('select', 'killer-launcher')
            run.until(lambda: game_state(run.machine)==0x3E, 'killer-launcher-ready')
            run.contact('left', 'new-game-selected')
            run.contact('select', 'killer-intro')
            run.until(lambda: game_state(run.machine)==0x5E and run.counts['game_init']>0, 'intro-ready')
            lcd_before = run.machine.display.lcd_writes
            changed_before = run.machine.display.changed['main']
            run.contact('select', 'game-start')
            run.until(lambda: game_state(run.machine)==0x40 and run.counts['game_start']>0
                      and run.counts['game_update']>=5 and run.counts['game_render']>=5
                      and run.machine.display.lcd_writes>lcd_before
                      and run.machine.display.changed['main']>changed_before,
                      'native-gameplay')
            resource = run.machine.u32(0x030DA230)
            if (resource!=0x03AF1F23 or run.machine.read(resource,1)!=b'\1'
                    or run.machine.read(0x030DA119,5)!=bytes((15,13,11,17,14))):
                raise RuntimeError('Original numeric/joystick game configuration changed')
            checkpoint = args.output / 'native-gameplay.ppst'
            save_state(run.machine, checkpoint)
            extra['controls'] = game_controls(run, checkpoint)
            extra['milestone'] = 'MILESTONE_GAME_START'
        else:
            view, packages = run.language()
            if args.worker == 'write':
                baseline = run.machine.flash.completed
                previous = run.machine.read(view + 13, 1)[0]
                header = ram_pointer(run.machine, run.machine.u32(0x030989A8), 0x38)
                while int.from_bytes(run.machine.read(header+0x2C,2),'little') != 1:
                    run.contact('up', 'choose-english')
                before_choice = len(run.events)
                run.contact('select', 'english-ok')
                run.until(lambda: language_choice_committed(run, view, 1, previous,
                          after=before_choice), 'english-selection-committed')
                if any(e['name']=='record_write' and e['record'] in (0x622B, 0x6205)
                       for e in run.events):
                    raise RuntimeError('Language unexpectedly committed before physical C')
                run.contact('back', 'english-c-commit')
                run.until(lambda: language_nor_committed(run, after=before_choice),
                          'native-language-nor-commit')
                if run.machine.flash.failed:
                    raise RuntimeError('Native NOR operation failed')
                extra.update(milestone='native Language committed; restart proof still required',
                             flash_completed_before=baseline)
            else:
                writer = json.loads((args.output.parent/'write'/'report.json').read_text())
                if not writer['success'] or run.initial_nor != writer['nor_sha256']:
                    raise RuntimeError('Cold reader NOR differs from the writer committed array')
                automatic = next(e for e in reversed(run.events) if e['name']=='language_automatic')
                package = next(e for e in reversed(run.events) if e['name']=='language_package')
                if (automatic['args'][0],package['args'][0])!=(1,4):
                    raise RuntimeError('Original cold-process Language getters did not return1/4')
                if run.machine.read(view+12,2)!=b'\1\1':
                    raise RuntimeError('Original cold-process Language UI did not check English')
                extra.update(milestone='MILESTONE_PERSISTENCE', writer_nor_sha256=writer['nor_sha256'],
                             checked=1, original_getters={'622B':1,'6205':4})
        success = True
    except Exception as error:
        extra['error'] = f'{type(error).__name__}: {error}'
        print(extra['error'], file=sys.stderr, flush=True)
    finally:
        run.close(success=success, extra=extra)
    return 0 if success else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('all','game','persistence'), default='all')
    parser.add_argument('--config', type=Path, help='Validated OT hardware profile')
    parser.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=None,
                        help='Diagnostic sound HLE; disable to test the strict native sound route')
    parser.add_argument('--host-config', type=Path)
    parser.add_argument('--host-set', action='append', default=[])
    parser.add_argument('--quantum', type=int, help='Diagnostic CPU work per slice; default profile value')
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--max-quanta', type=int, default=100000)
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,flash')
    parser.add_argument('--worker', choices=('game','write','read'), help=argparse.SUPPRESS)
    parser.add_argument('--nvram', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if (args.timeout<=0 or args.max_quanta<=0 or args.quantum is not None and args.quantum<=0):
        parser.error('Budgets and work quantum must be positive')
    if not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('Provide the supported external KK188451 raw firmware image')
    try:
        load_profile(args.config)
        load_host_settings('alcatel-ot715',args.host_config,args.host_set)
    except (ValueError,OSError) as error:
        parser.error(str(error))
    if args.output.exists():
        parser.error('Output must be a new directory; existing captures are preserved')
    if args.worker:
        if args.nvram is None:
            parser.error('Internal worker requires isolated NOR delta path')
        return worker(args)
    args.output.mkdir(parents=True)
    origin = dict(firmware=str(args.firmware.resolve()),firmware_sha256=IMAGE_SHA256,
                  source_sha256=source_hashes(),
                  config_sha256=digest(args.config.read_bytes()) if args.config else None,
                  host_config_sha256=digest(args.host_config.read_bytes()) if args.host_config else None,
                  sound_diagnostics=(args.sound_diagnostics if args.sound_diagnostics is not None
                                     else load_profile(args.config).sound_diagnostics),
                  policy='physical keypad only; fresh reset per worker; persistence reader loads NOR only')
    write_json(args.output/'origin.json', origin)
    phases = (['game'] if args.case=='game' else ['write','read'] if args.case=='persistence'
              else ['game','write','read'])
    rows = []
    for phase in phases:
        nvram = args.output/('game.nv' if phase=='game' else 'phone.nv')
        command = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()),
                   str(args.firmware.resolve()), '--output', str((args.output/phase).resolve()),
                   '--worker', phase, '--nvram', str(nvram.resolve()),
                   '--timeout',str(args.timeout),'--max-quanta',str(args.max_quanta),'--trace',args.trace]
        for flag,value in (('--config',args.config),('--host-config',args.host_config),('--quantum',args.quantum)):
            if value is not None: command.extend((flag,str(value)))
        for value in args.host_set: command.extend(('--host-set',value))
        if args.sound_diagnostics is not None:
            command.append('--sound-diagnostics' if args.sound_diagnostics else '--no-sound-diagnostics')
        started = time.monotonic()
        with (args.output/(phase+'.log')).open('w',encoding='utf8') as log:
            result = subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=False)
        rows.append(dict(phase=phase,returncode=result.returncode,seconds=time.monotonic()-started))
        print(json.dumps(rows[-1]),flush=True)
        if result.returncode:
            break
        if phase=='write':
            # Preserve the exact input that the separate reader will load.
            (args.output/'input-phone.nv').write_bytes(nvram.read_bytes())
    sources_unchanged = source_hashes()==origin['source_sha256']
    firmware_unchanged = digest(args.firmware.read_bytes())==IMAGE_SHA256
    configuration_unchanged = (
        (digest(args.config.read_bytes()) if args.config else None)==origin['config_sha256']
        and (digest(args.host_config.read_bytes()) if args.host_config else None)==origin['host_config_sha256'])
    success = len(rows)==len(phases) and all(r['returncode']==0 for r in rows)
    success = success and sources_unchanged and firmware_unchanged and configuration_unchanged
    write_json(args.output/'summary.json',dict(success=success,phases=rows,
               source_unchanged=sources_unchanged,firmware_unchanged=firmware_unchanged,
               configuration_unchanged=configuration_unchanged,origin=origin))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
