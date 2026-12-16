"""Exercise the OT-756 guest copy, MIDI control, or Phase 6A provider campaign."""

import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack, unpack_from
from time import perf_counter, sleep
from types import SimpleNamespace
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audit_ot756_obex_put import archive_fixture
from ot756_campaign.epoch_policy import EPOCH_POLICIES, lineage, select_epoch_policy
from ot756.file_transfer import CLOSE, FLUSH_QUERY, LOOKUP, OPEN, READ, SLEEP, WRITE
from ot756.flash import BANK_SIZE, SECTOR_SIZE, NorFlash
from ot756.flash_execute import FAST_NOR_POLL as POLL
from ot756.machine import OT756Machine
from ot756.nor_byte_tail import COPY_BASE, COPY_RAW, COPY_SIZE
from ot756.profile import OT756Profile
from ot756.sound_inspection import DIRECTORY_BLOCK, _factory_sounds, _Volume
from phoneemu.savestates import export_context, import_context, load_state, save_state
from unicorn import UC_HOOK_CODE


PROVIDER = 0x033A9EAC
TARGET = 0x033AA178
TCB_CURRENT = 0x2D30
GUI = 0x03E3D585
FILE_MODE = 0x700
HEARTBEAT_SECONDS = 60
FACTORY_MIDI_SHA = "b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c"
QUEUE_POINTER, QUEUE_COUNT, RECLAIM = 0x03161594, 0x1C, 0x031615B8
WORKER = 0x1DFC
PUT, PUT_WRITE, PUT_CLOSE = 0x02EF511A, 0x02EF54AE, 0x02EF5528
IDLE_RETURN = (0x03B7FCA6, 0x03B7FCAA, 0x03B8057C, 0x03B80582, 0x03B5D59E)
COPY_RETURNS = {0x16122: "copy_import", 0x13AAE: "copy_import_volume", 0x153DC: "copy_import_fragment"}
DIRECTORIES = {"HTML": (30, "/UD/HTML"), "Melody": (5, "/UD/SOUND/MELO"),
               "Camera": (12, "/UD/PHO/CAM"), "Image": (9, "/UD/PHO/IMA"),
               "Recorded Melody": (4, "/UD/SOUND/REC"), "Java": (28, "/UD/JAVA"),
               "Inbox": (1, "/UD/INBOX")}
WATCH = {0x03EC6FC0: "java_archive", 0x03B025BC: "java_notification",
         0x03F5EDA8: "save_items", 0x03EF121C: "local_resource",
         0x03C365D8: "close_validator", 0x03C43D84: "move"}


class TimeLimit(Exception):
    pass


def digest(data):
    return sha256(data).hexdigest()


def emit(message):
    print(json.dumps(message), flush=True)


def replace_checkpoint(source, target):
    # On Windows a concurrent reader can temporarily prevent an atomic replace.
    for attempt in range(10):
        try:
            source.replace(target)
            return
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32) or attempt == 9:
                raise
            sleep(0.05)


def committed_files(machine, paths, payload=None, *, absent=()):
    flash = machine.flash
    image = bytearray(machine.firmware.data)
    for sector, data in flash.sectors.items():
        start = sector * SECTOR_SIZE
        image[start:start + SECTOR_SIZE] = data
    image = bytes(image)
    if not paths and not absent:
        return digest(image[:BANK_SIZE]), {}
    volume = _Volume(image)
    directories, _ = volume.read(DIRECTORY_BLOCK)
    target_names = {path.encode("ascii"): path for path in (*paths, *absent)}
    parents = {name.rsplit(b"/", 1)[0] for name in target_names}
    seen_parents = set()
    records = {}
    for offset in range(0, len(directories) - 91, 92):
        parent = directories[offset:offset + 92]
        directory = parent[30:].split(b"\0", 1)[0]
        if directory not in parents:
            continue
        seen_parents.add(directory)
        table, count = unpack_from("<H", parent)[0], unpack_from("<H", parent, 26)[0]
        children = volume.read(table)[0] if count else b""
        if count * 76 > len(children):
            raise ValueError(f"Short committed directory extent for {directory!r}")
        for index in range(count):
            entry = children[index * 76:(index + 1) * 76]
            path = target_names.get(directory + b"/" + entry[30:].split(b"\0", 1)[0])
            if path is not None:
                if path in absent:
                    raise ValueError(f"Unexpected committed directory record {path}")
                if path in records:
                    raise ValueError(f"Duplicate committed directory record {path}")
                size = unpack_from("<I", entry)[0]
                logical = unpack_from("<H", entry, 20)[0]
                data, _ = volume.read(logical)
                if size != len(payload) or data[:size] != payload or len(data) >= size + 32:
                    raise ValueError(f"Committed file extent differs for {path}")
                records[path] = {"directory": parent.hex(), "file": entry.hex()}
    if seen_parents != parents:
        raise ValueError("The committed directory scan did not find every parent directory")
    if set(records) != set(paths):
        raise ValueError("The committed directory scan did not find every readback path")
    return digest(image[:BANK_SIZE]), records


class Audit:
    def __init__(self, args, *, checkpoint_name="checkpoint.ppst", existing_out=False, backing_name=None):
        self.args = args
        self.started = perf_counter()
        self.last_checkpoint = self.started
        self.state_file = args.out / "checkpoint.json"
        self.checkpoint = args.out / checkpoint_name
        self.cursor = 0
        self.epoch_selection = getattr(args, "epoch_policy", "checkpoint")
        self.filename = getattr(args, "filename", "CTL.MID")
        inputs = dict(snapshot=digest(args.snapshot.read_bytes()), case=args.case,
                      directory=args.directory, fast_nor=args.fast_nor, omit_type=args.omit_type,
                      epoch_policy=self.epoch_selection, filename=self.filename,
                      **getattr(args, "identity", {}))
        if args.resume:
            self.state = json.loads(self.state_file.read_text(encoding="utf8")) if self.state_file.is_file() else {}
            saved_sha = digest(self.checkpoint.read_bytes())
            staged = self.state_file.with_name("next.json")
            recover_receipt = self.state.get("checkpoint_sha") != saved_sha and staged.is_file()
            if recover_receipt:
                # The archive was published before the matching receipt.
                candidate = json.loads(staged.read_text(encoding="utf8"))
                if candidate["checkpoint_sha"] == saved_sha:
                    self.state = candidate
            checkpoint_inputs = {"omit_type": False, "epoch_policy": "checkpoint",
                                 "filename": "CTL.MID", **self.state.get("inputs", {})}
            if checkpoint_inputs != inputs or self.state.get("checkpoint_sha") != saved_sha:
                raise ValueError("Checkpoint, input snapshot or run settings differ")
            if recover_receipt:
                replace_checkpoint(staged, self.state_file)
        else:
            args.out.mkdir(parents=True, exist_ok=existing_out)
        profile = OT756Profile(**json.loads(args.snapshot.with_suffix(".json").read_text())["profile"])
        continuation, (self.quantum, self.device_ticks) = select_epoch_policy(profile, self.epoch_selection)
        # The audit's explicit switch owns the timing and its per-operation receipt.
        continuation = replace(continuation, fast_nor=False)
        firmware = Path(os.environ["OT756_FIRMWARE"])
        backing = args.out / (backing_name or "scratch.nv")
        if backing_name is None and args.resume and backing.exists():
            # Keep the later backing separate from the checkpoint's committed view.
            backing = args.out / f"resume-{self.state['segments']}.nv"
            if backing.exists():
                raise ValueError("Resume backing already exists")
        self.m = load_state(OT756Machine(firmware, continuation if args.resume else profile,
                                         output=args.out, nvram=backing,
                                         sim_inserted=True, audio_config={"enabled": False}),
                            self.checkpoint if args.resume else args.snapshot)
        if self.m.profile.fast_nor:
            self.m.set_fast_nor(False)
        self.m.profile = continuation
        self.epoch_policy = continuation.virtual_epoch_policy
        self.clock_grid = continuation.virtual_frame_timebase
        if self.m.flash.path != backing:
            raise ValueError("Restore changed the disposable backing")
        if not args.resume:
            cpu = self.m.cpu
            owner = self.m.u32(TCB_CURRENT)
            base, size = (self.m.u32(owner + offset) for offset in (0x18, 0x1C))
            sp = (cpu.reg(13) - 32) & ~7
            if (cpu.cpsr & 0xBF != 0x33 or self.m.board.interrupts.depth
                    or self.m.u32(base) != GUI or not base + 0x1400 <= sp < base + size
                    or self.m.flash.pending is not None):
                raise ValueError("Snapshot is not at the expected idle, IRQ-enabled GUI task boundary")
            self.state = dict(inputs=inputs, owner=owner, sp=sp, scratch=base + 0x100,
                              original=export_context(cpu.save(), cpu), active=None, calls=[],
                              visits={}, time={}, samples={}, native_events=[], shortened={},
                              quanta=0, scheduler_seconds=0, segments=0,
                              first_nor=self.m.flash.completed_operations, first_epoch=self.m.quanta,
                              first_ticks=self.m.flash.elapsed_ticks,
                              original_directory=self.m.u32(PROVIDER))
        self.state["segments"] += 1
        self.wall_before = self.state.get("saved_wall_seconds", 0)
        self.last_progress = self.started
        self.scratch = self.state["scratch"]
        self.stop = self.scratch + 0x580
        self.returned = False
        self.visits = Counter(self.state["visits"])
        self.times = Counter(self.state["time"])
        self.samples = Counter(self.state["samples"])
        self.shortened = Counter(self.state["shortened"])
        self.yields = Counter(self.state.get("nor_yield_owners", {}))
        # Count accepted polls after the original witness has made its decision.
        if self.epoch_policy == "instruction-budget":
            witness = self.m.flash_execute._poll_witness
            original_observe = witness.observe

            def count_yield(view, address, width):
                admitted = original_observe(view, address, width)
                if admitted:
                    tcb = self.m.u32(TCB_CURRENT)
                    mode = self.m.cpu.reg(6)
                    self.yields[f"{tcb:04X}/R6={mode}"] += 1
                return admitted

            witness.observe = count_yield
        for address in (self.stop, *WATCH):
            self.m.uc.hook_add(UC_HOOK_CODE, self.observe, begin=address, end=address)
        if args.fast_nor:
            copied = self.m.firmware.data[COPY_RAW:COPY_RAW + COPY_SIZE]
            if self.m.read(COPY_BASE, COPY_SIZE) != copied:
                raise ValueError("Snapshot NOR poll code differs from the original copied writer")
            self.m.uc.hook_add(UC_HOOK_CODE, self.finish_nor, begin=POLL, end=POLL)

    def policy_receipt(self):
        m = self.m
        stack = m.u32(WORKER + 0x18)
        return dict(epoch_selection=self.epoch_selection, epoch_policy=self.epoch_policy,
                    lineage=lineage(self.epoch_policy, (self.quantum, self.device_ticks), self.args.fast_nor),
                    clock_grid=self.clock_grid, instructions_per_epoch=self.quantum,
                    ticks_per_epoch=self.device_ticks, nor_yields=self.yields.total(),
                    nor_yield_owners=dict(self.yields), worker0x1dfc=dict(
                        stack_base=stack, stack_size=m.u32(WORKER + 0x1C),
                        entry=m.u32(stack) if stack else None,
                        copied_writer_matches=m.read(COPY_BASE, COPY_SIZE)
                        == m.firmware.data[COPY_RAW:COPY_RAW + COPY_SIZE]))

    def storage_progress(self):
        m = self.m
        handle = m.u32(QUEUE_POINTER)
        return dict(nor_operations=m.flash.completed_operations - self.state["first_nor"],
                    native_queue=int.from_bytes(m.read(handle + QUEUE_COUNT, 2), "little") if handle else None,
                    reclaim=m.read(RECLAIM, 1)[0], nor_yields=self.yields.total())

    def finish_nor(self, uc, address, width, data):
        kind = self.m.flash_execute.complete_at_fast_nor_poll(address, width)
        if kind is not None:
            self.shortened[kind] += 1

    def observe(self, uc, address, width, data):
        if address == self.stop:
            if (self.state["active"] is None or self.m.u32(TCB_CURRENT) != self.state["owner"]
                    or self.m.cpu.reg(13) != self.state["sp"]):
                self.m.pending = ("trap", "OT-756 audit return did not belong to the borrowed GUI task")
            else:
                self.returned = True
                self.m.pending = ("stop", "audit_return")
            uc.emu_stop()
            return
        event = WATCH[address]
        self.visits[event] += 1
        if event in ("close_validator", "move"):
            self.state["native_events"].append(
                dict(event=event, file_id=self.m.cpu.reg(0),
                     operand=self.m.cpu.reg(3 if event == "close_validator" else 1)))

    def checkpoint_now(self):
        self.state.update(visits=self.visits, samples=self.samples, time=self.times, shortened=self.shortened,
                          nor_yield_owners=self.yields)
        next_file = self.checkpoint.with_name("next.ppst")
        save_state(self.m, next_file)
        self.state["checkpoint_sha"] = digest(next_file.read_bytes())
        self.state["saved_wall_seconds"] = self.wall_before + perf_counter() - self.started
        next_state = self.state_file.with_name("next.json")
        next_state.write_text(json.dumps(self.state), encoding="utf8")
        replace_checkpoint(next_file, self.checkpoint)
        replace_checkpoint(next_state, self.state_file)
        self.last_checkpoint = perf_counter()

    def run_quantum(self):
        m = self.m
        before = perf_counter()
        result = m.run(1, quantum=self.quantum, device_ticks=self.device_ticks)
        duration = perf_counter() - before
        pc = m.cpu.reg(15)
        if POLL <= pc <= 0x3C776:
            sample = "nor_poll"
        elif pc in COPY_RETURNS:
            sample = COPY_RETURNS[pc]
        elif m.u32(TCB_CURRENT) == 0x1A3C and pc in IDLE_RETURN:
            sample = "kernel_idle"
        else:
            sample = f"other:{pc:08X}/tcb:{m.u32(TCB_CURRENT):04X}"
        self.times[sample] += duration
        self.samples[sample] += 1
        self.state["scheduler_seconds"] += duration
        self.state["quanta"] += 1
        return result

    def wait_after_quantum(self, name):
        now = perf_counter()
        if now - self.last_progress >= HEARTBEAT_SECONDS:
            emit(dict(active=name, lineage=lineage(self.epoch_policy, (self.quantum, self.device_ticks),
                                                  self.args.fast_nor),
                      wall_seconds=self.wall_before + now - self.started,
                      quanta=self.state["quanta"], pc=f"{self.m.cpu.reg(15):08X}",
                      tcb=f"{self.m.u32(TCB_CURRENT):04X}",
                      shortened=self.shortened, **self.storage_progress()))
            self.last_progress = now
        if now - self.started >= self.args.seconds + 5:
            raise RuntimeError(f"{name} did not reach a checkpoint boundary after the wall cap")
        if self.m.pending is None:
            if now - self.started >= self.args.seconds:
                raise TimeLimit(name)
            if self.args.case == "provider" and now - self.last_checkpoint >= 45:
                self.checkpoint_now()

    def invoke(self, name, address, *args, writes=(), reads=()):
        index = self.cursor
        self.cursor += 1
        state, m = self.state, self.m
        if index < len(state["calls"]):
            record = state["calls"][index]
            if record["name"] != name:
                raise ValueError("Checkpoint call order changed")
            return record["return"], [bytes.fromhex(value) for value in record["read"]]
        if state["active"] is None:
            if m.pending is None and perf_counter() - self.started >= self.args.seconds:
                raise TimeLimit(name)
            if m.u32(TCB_CURRENT) != state["owner"]:
                raise ValueError("Call would start on another task's stack")
            for pointer, value in writes:
                m.write(pointer, value)
            for register, value in enumerate(args[:4]):
                m.cpu.set_reg(register, value)
            if args[4:]:
                m.write(state["sp"], pack("<" + "I" * len(args[4:]), *args[4:]))
            m.cpu.set_reg(13, state["sp"])
            m.cpu.set_reg(14, self.stop | 1)
            m.cpu.branch(address | 1)
            state["active"] = name
        elif state["active"] != name:
            raise ValueError("Checkpoint active call does not match the plan")
        self.returned = False
        while True:
            result = self.run_quantum()
            if self.returned:
                break
            if result != "budget_exhausted":
                raise RuntimeError(f"{name} stopped at {m.cpu.reg(15):#x}: {result}")
            self.wait_after_quantum(name)
        values = [m.read(pointer, length) for pointer, length in reads]
        record = {"name": name, "address": f"{address:08X}", "return": m.cpu.reg(0),
                  "read": [value.hex() for value in values]}
        state["calls"].append(record)
        state["active"] = None
        return record["return"], values

    def checked(self, name, address, *args, expected=0, **kwargs):
        result, values = self.invoke(name, address, *args, **kwargs)
        if result != expected:
            raise RuntimeError(f"{name} returned {result:#x}, expected {expected:#x}")
        return values

    def drain(self, label):
        status = self.scratch + 0xA0
        for attempt in range(1500):
            [busy] = self.checked(f"{label}-query-{attempt}", FLUSH_QUERY, status, 0, 0, 0,
                                  writes=((status, b"\xFF"),), reads=((status, 1),))
            if busy == b"\x00":
                latest = self.cursor == len(self.state["calls"]) and self.state["active"] is None
                if latest and self.m.flash.pending is not None:
                    raise ValueError("The native queue drained with an active NOR operation")
                return
            self.invoke(f"{label}-sleep-{attempt}", SLEEP, 100)
        raise RuntimeError("Native storage queue did not drain")

    def read_file(self, label, path, payload):
        name, handle_out = self.scratch, self.scratch + 0x80
        body, count = self.scratch + 0x200, self.scratch + 0x90
        [identifier] = self.checked(label + "-lookup", LOOKUP, name, count,
                                    writes=((name, path.encode("ascii") + b"\0"),), reads=((count, 4),))
        [handle] = self.checked(label + "-open", OPEN, name, handle_out, 1, FILE_MODE,
                                reads=((handle_out, 1),))
        [length, data] = self.checked(label + "-read", READ, handle[0], body, len(payload), count,
                                      reads=((count, 4), (body, len(payload))))
        [eof] = self.checked(label + "-eof", READ, handle[0], body, 1, count, reads=((count, 4),))
        self.checked(label + "-close", CLOSE, handle[0])
        if int.from_bytes(length, "little") != len(payload) or data != payload or eof != bytes(4):
            raise ValueError(f"Native readback differs for {path}")
        return int.from_bytes(identifier, "little")

    def provider_target(self):
        m = self.m
        if (m.u32(PROVIDER + 0x5C) & 0xFFFF == 0
                or m.u32(PROVIDER + 0x60) != 0x02F01EF4
                or m.u32(PROVIDER + 0x64) != 74
                or m.read(TARGET, 12) != pack("<III", 0x02EF5C51, 0x02EF5E8D, 1)):
            raise ValueError("Snapshot does not have the initialized native provider")
        if not self.args.resume and any(m.u32(PROVIDER + link) != PROVIDER + 0x74 for link in (0x74, 0x78)):
            raise ValueError("The provider already has an open object")
        category, folder = DIRECTORIES[self.args.directory]
        table, count = m.u32(PROVIDER + 0x68), m.u32(PROVIDER + 0x6C)
        directory = next((i for i in range(count)
                          if m.u32(table + 0x54 * i + 0x3C) == category
                          and m.read(table + 0x54 * i + 0x4C, 4).split(b"\0")[0] in (b"RW", b"RWD")), None)
        if directory is None:
            raise ValueError(f"The initialized provider has no writable {self.args.directory} record")
        return directory, folder

    def provider_open(self, directory, size):
        s = self.scratch
        filename, mime = self.filename.encode("ascii") + b"\0", b"audio/midi\0"
        type_pointer, type_size = (0, 0) if self.args.omit_type else (s + 0x50, len(mime))
        return self.invoke("named-put", PUT, PROVIDER, s, len(filename), type_pointer,
                           type_size, size,
                           writes=((PROVIDER, pack("<I", directory)), (s, filename), (s + 0x50, mime)),
                           reads=((PROVIDER + 4, 1),))

    def provider_body(self, handle, offset, chunk):
        s = self.scratch
        return self.invoke(f"body-{offset}", PUT_WRITE, PROVIDER, handle, s + 0x90, s + 0x200,
                           len(chunk), writes=((s + 0x200, chunk), (s + 0x90, bytes(4))),
                           reads=((s + 0x90, 4), (PROVIDER + 4, 1)))

    def provider(self, payload):
        directory, folder = self.provider_target()
        opened, [status] = self.provider_open(directory, len(payload))
        if not opened or status != b"\x20":
            raise ValueError(f"Named PUT refused open: {opened:#x}, status {status.hex()}")
        for offset in range(0, len(payload), 64):
            chunk = payload[offset:offset + 64]
            result, (accepted, status) = self.provider_body(opened, offset, chunk)
            if result != 0 or int.from_bytes(accepted, "little") != len(chunk) or status != b"\x20":
                raise ValueError("Provider did not accept the complete native Body chunk")
        [status] = self.checked("end-of-body", PUT_CLOSE, PROVIDER, opened, reads=((PROVIDER + 4, 1),))
        if status != b"\x20":
            raise ValueError(f"Provider completion status {status.hex()}")
        self.drain("provider-drain")
        destination = folder + "/" + self.filename
        identifier = self.read_file("provider-readback", destination, payload)
        self.drain("readback-drain")
        return dict(directory=directory, destination=destination, file_id=identifier)

    def copy(self, payload):
        s = self.scratch
        src, dest = "/UD/JAVA/WAPCHK.JAR", "/UD/INBOX/WAPCOPY.ARC"

        def write_file(label, path, data_ptr, init=()):
            [handle] = self.checked(label + "-create", OPEN, s, s + 0x80, 28, FILE_MODE,
                                    writes=(*init, (s, path.encode("ascii") + b"\0")), reads=((s + 0x80, 1),))
            [accepted] = self.checked(label + "-write", WRITE, handle[0], data_ptr, len(payload), s + 0x90,
                                      reads=((s + 0x90, 4),))
            if int.from_bytes(accepted, "little") != len(payload):
                raise ValueError("Short native write")
            self.checked(label + "-close", CLOSE, handle[0])

        write_file("source", src, s + 0x200, init=((s + 0x200, payload),))
        url, _ = self.invoke("parse-url", 0x03ED2A10, s, writes=((s, b"file:" + src.encode("ascii") + b"\0"),))
        if not url:
            raise ValueError("Original browser URL parser did not return a handle")
        response, _ = self.invoke("local-file-response", 0x03EF0614, url, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        if not response:
            raise ValueError("Original browser reader did not return a response")
        address, _ = self.invoke("response-pointer", 0x03ECBA74, response)
        body = self.m.u32(address + 40)
        media_handle = self.m.u32(address + 56)
        media, _ = self.invoke("lock-media", 0x03ECBB44, media_handle)
        label = self.m.read(media, 40).split(b"\0", 1)[0]
        self.invoke("unlock-media", 0x03ECBF98, media_handle)
        response_class = self.m.read(address + 60, 1)[0]
        response_status = int.from_bytes(self.m.read(address + 64, 2), "little")
        if (response_status, response_class, label) != (200, 1, b"application/java-archive"):
            raise ValueError("Browser response status, class or MIME differs from the historical copy")
        length, _ = self.invoke("body-size", 0x03ECBA80, body)
        pointer, _ = self.invoke("lock-body", 0x03ECBB44, body)
        if length != len(payload) or self.m.read(pointer, length) != payload:
            raise ValueError("Browser response body does not match the original archive")
        write_file("copy", dest, pointer)
        self.invoke("unlock-body", 0x03ECBF98, body)
        identifier = self.read_file("copy-readback", dest, payload)
        source_id = self.read_file("source-readback", src, payload)
        if source_id == identifier:
            raise ValueError("The source and destination resolve to the same native file")
        retry, _ = self.invoke("occupied-exclusive-create", OPEN, s, s + 0x80, 28, FILE_MODE,
                               writes=((s, dest.encode("ascii") + b"\0"),))
        if retry != 0x10003467:
            raise ValueError(f"Occupied exclusive create returned {retry:#x}")
        [after] = self.checked("occupied-path-lookup", LOOKUP, s, s + 0x90, reads=((s + 0x90, 4),))
        if int.from_bytes(after, "little") != identifier:
            raise ValueError("Occupied exclusive create changed the destination ID")
        self.drain("copy-drain")
        return dict(source=src, destination=dest, source_id=source_id, file_id=identifier)

    def run(self):
        payload = archive_fixture() if self.args.case == "copy" else next(
            row["payload"] for row in _factory_sounds(self.m.firmware.data) if row["name"].lower() == "tada.mid")
        if self.args.case == "provider" and (len(payload) != 192 or digest(payload) != FACTORY_MIDI_SHA):
            raise ValueError("Unexpected factory MIDI control")
        start = perf_counter()
        emit(dict(start=self.args.case, fast_nor=self.args.fast_nor, restore_seconds=start - self.started,
                  **self.policy_receipt()))
        status = "passed"
        detail = {}
        records = {}
        try:
            detail = self.copy(payload) if self.args.case == "copy" else self.provider(payload)
            if self.visits["java_archive"] or self.visits["java_notification"]:
                raise ValueError("Control reached a Java handler")
            if self.args.case == "provider":
                self.m.write(PROVIDER, pack("<I", self.state["original_directory"]))
            self.m.cpu.restore(import_context(self.m.cpu, self.state["original"]))
            paths = [detail[key] for key in ("source", "destination") if key in detail]
            committed_sha, records = committed_files(self.m, paths, payload)
            if self.args.case == "provider":
                # Verify the disposable disk backing through a fresh NOR owner,
                # with no RAM, CPU snapshot or live flash sectors from the run.
                backing = self.m.flash.path
                cold = NorFlash(self.m.firmware.data, backing, read_only=True)
                cold_sha, cold_records = committed_files(
                    SimpleNamespace(firmware=self.m.firmware, flash=cold), paths, payload)
                if (cold_sha, cold_records) != (committed_sha, records):
                    raise ValueError("Fresh NOR backing read differs from the live committed image")
                final = self.args.out / "finished.ppst"
                save_state(self.m, final)
                final.with_suffix(".json").write_text(json.dumps({"profile": self.m.profile.snapshot()},
                    indent=2) + "\n", encoding="utf8")
                detail.update(cold_backing=backing.name, cold_nor_readback_sha256=digest(payload),
                              finished_snapshot=final.name)
        except TimeLimit as error:
            status, detail = "capped", {"blocked_call": str(error)}
            if self.args.case == "provider":
                self.checkpoint_now()
        except (ValueError, RuntimeError) as error:
            status = "failed"
            detail["error"] = str(error)
        m = self.m
        if status != "passed":
            committed_sha, _ = committed_files(m, ())
        segment_wall = perf_counter() - self.started
        receipt = dict(status=status, **detail, case=self.args.case, fast_nor=self.args.fast_nor,
                       bytes=len(payload), sha256=digest(payload), wall_seconds=self.wall_before + segment_wall,
                       segment_wall_seconds=segment_wall,
                       quanta=self.state["quanta"], scheduler_seconds=self.state["scheduler_seconds"],
                       native_epochs=m.quanta - self.state["first_epoch"] if "first_epoch" in self.state else None,
                       elapsed_nor_ticks=m.flash.elapsed_ticks - self.state["first_ticks"]
                       if "first_ticks" in self.state else None,
                       quanta_per_second=self.state["quanta"] / max(1e-9, self.state["scheduler_seconds"]),
                       native_events=self.state["native_events"], calls=self.state["calls"],
                       visits={event: self.visits[event] for event in WATCH.values()},
                       shortened_operations=self.shortened, final_pc=f"{m.cpu.reg(15):08X}",
                       committed_nor_sha256=committed_sha, directory_records=records,
                       **self.policy_receipt(),
                       samples=[(key, self.samples[key], seconds) for key, seconds in self.times.most_common()])
        receipt.update(self.storage_progress())
        (self.args.out / "results.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
        emit({key: value for key, value in receipt.items() if key not in ("calls", "samples", "directory_records")})
        return 0 if status == "passed" else 2 if status == "capped" else 1


def main():
    if sys.argv[1:2] == ["campaign"]:
        from ot756_campaign.receive_campaign import main as campaign_main
        return campaign_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="Use campaign --help for the Phase 6A case runner.")
    parser.add_argument("case", choices=("copy", "provider"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--directory", choices=DIRECTORIES, default="Melody")
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--fast-nor", action="store_true")
    parser.add_argument("--epoch-policy", choices=EPOCH_POLICIES, default="checkpoint")
    parser.add_argument("--filename", choices=("CTL.MID", "CTL2.MID"), default="CTL.MID")
    parser.add_argument("--plan", action="store_true", help="Print the selected schedule without running firmware")
    parser.add_argument("--omit-type", action="store_true", help="Omit the OBEX Type field")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.seconds <= 3600 or args.resume and args.case != "provider":
        parser.error("Use a wall budget of 1–3600 seconds and resume only a provider run")
    if args.filename != "CTL.MID" and args.case != "provider":
        parser.error("Select a MIDI filename only for provider receives")
    if args.plan:
        profile = OT756Profile(**json.loads(args.snapshot.with_suffix(".json").read_text())["profile"])
        continuation, (quantum, ticks) = select_epoch_policy(profile, args.epoch_policy)
        emit(dict(case=args.case, filename=args.filename, directory=args.directory,
                  snapshot=str(args.snapshot), epoch_policy=continuation.virtual_epoch_policy,
                  lineage=lineage(continuation.virtual_epoch_policy, (quantum, ticks), args.fast_nor),
                  clock_grid=continuation.virtual_frame_timebase, instructions_per_epoch=quantum,
                  ticks_per_epoch=ticks, fast_nor=args.fast_nor, seconds=args.seconds, resume=args.resume))
        return 0
    return Audit(args).run()


if __name__ == "__main__":
    raise SystemExit(main())
