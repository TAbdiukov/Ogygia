"""Save and observe the L3 F2 handoff, then copy its body in an isolated harness."""

from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_CPSR

from audit_ot756_openwave_forms import ACTION, FORM_REQUEST_OPTIONS, audit
from audit_ot756_provider_receive import TCB_CURRENT, digest
from ot756.text_targets import BROWSER_HEAP, BROWSER_HEAP_SIZE
from ot756_campaign.openwave_forms import (
    NETWORK, OBSERVED_ERRORS, STAGED, Budget, FormRun, l3_profile, new_row, restored,
)
from ot756_campaign.openwave_forms_report import read_object
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.receive_campaign import GULOS_END, GULOS_START, atomic_json
from phoneemu.savestates import save_state


BODY_COPY = 0x03EF1F00
COPY_CALL = 0x03EF1F86
POST_RETURN = 0x03EF0CD7  # Thumb return address from the BL at 0x03EF0CD2.
SEND_BUFFER = 1450
BODY_LENGTH = 109046
COPY_PROGRESS_EVERY = 16
STAGE_SECONDS = 600
WINDOW_SECONDS, WINDOW_EPOCHS = 120, 2000
CHECKPOINT = "handoff.ppst"
TRANSPORT_SITES = (
    0x03F42744, 0x03F13374, 0x03F14950, 0x03F42792, 0x03F159D0, 0x03F15400,
    0x03F1B1E0, 0x03F1B244, 0x03F1B270, 0x03F1B27C, 0x03F1B314, 0x03F1B358,
    0x03F60D80, 0x03F15DB6, 0x03F15E1A, 0x03F15E4E, 0x03ED56E8,
    BODY_COPY, 0x03EF1F50, COPY_CALL,
)
MISSING_SENDER_STATE = (
    "Active bearer after connection, per-bearer overhead and send latch state",
    "Accepted peer Server SDU Size and live WTP SAR state after ConnectReply",
    "Live transaction IDs, prefix length and actual offset stores from transaction initialization onward",
    "Group progression, requested count and existing buffer on each refill; which refill arm runs",
)


def handoff_checkpoint(output, firmware_sha256):
    prior = read_object(output / "results.json", {})
    snapshot = prior.get("task_q", {}).get("checkpoint", {})
    path = output / CHECKPOINT
    if (prior.get("lineage") != "L3" or prior.get("firmware_sha256") != firmware_sha256
            or snapshot.get("file") != CHECKPOINT or snapshot.get("pc") != STAGED
            or snapshot.get("sha256") != digest(path.read_bytes())):
        raise ValueError("Task Q requires the matching L3 staged checkpoint and receipt")
    return path, snapshot


def body_copy_plan(seconds, rom):
    full_pieces, tail = divmod(BODY_LENGTH, SEND_BUFFER)
    return dict(
        lineage="L3", task="Q", guest_execution=False,
        rom_anchors_verified=rom is not None,
        task_p=dict(report="e47acc00", predictions="ea5a15ee",
                    skipped="Mode, serializer, size-limit and offset-width static sweeps already covered",
                    distinction="Small body uses the initial fill. Large refills can preserve or narrow the offset."),
        q1=dict(
            from_checkpoint="F2/loaded.ppst",
            last_loaded_epoch=428671, last_staged_epoch=466839, last_entry_epoch=466869,
            last_wall_seconds_approx=629,
            last_wall_basis="Historical JAR replay output creation to final receipt; includes restore",
            last_typing_wall_seconds_approx=370, last_submit_and_handoff_wall_seconds_approx=259,
            estimated_replay_seconds_at_deferred_key_rate=955,
            rate_basis="38,198 epochs at about 40 epochs/s; deferred-key rate is not an end-to-end measurement",
            cap_after_each_restore_seconds=seconds,
            phases=["Prepare confirmed URI from loaded state", "Restore confirmed URI, stage, hand off and observe"],
            checkpoint_pc=f"0x{STAGED:08X}", window_pc=f"0x{NETWORK:08X}",
            window_epochs=WINDOW_EPOCHS, window_wall_cap_seconds=WINDOW_SECONDS,
            window_estimated_seconds=50,
            estimated_total_seconds_using_last_wall_cost=679,
            estimate_excludes="Extra confirmed-state restore, checkpoint writes and read-hook overhead",
        ),
        q2=dict(label="L3 harness-driven", routine=f"0x{BODY_COPY:08X}",
                cap_after_restore_seconds=STAGE_SECONDS, body_length=BODY_LENGTH, requested_piece_bytes=SEND_BUFFER,
                pieces=full_pieces + bool(tail), expected_final_piece_bytes=tail or SEND_BUFFER),
        q3=dict(status="STOPPED", missing_state=MISSING_SENDER_STATE),
        observation_scope="L3 only. No bearer or gateway observation.",
    )


def binding(session, handle):
    extent = session.browser_allocation(handle, 1)
    if extent is None or extent[1] != BODY_LENGTH:
        raise ValueError("Expected the live 109,046-byte F2 multipart allocation")
    return extent


def ranges(offsets, width):
    """Coalesce adjacent or overlapping read extents, retaining exact access width separately."""
    result = []
    for start in sorted(offsets):
        end = start + width
        if result and start <= result[-1][1]:
            result[-1][1] = max(end, result[-1][1])
        else:
            result.append([start, end])
    return result


class HandoffObservation:
    def __init__(self, receipt):
        self.receipt = receipt
        self.started = None
        self.start_epoch = None
        self.handle = None
        self.pointer = None
        self.expected = None
        self.reads = {}
        self.sites = {}
        self.copies = []
        self.lost = None
        self.moves = []

    def stage(self, handle):
        machine = self.session.m
        pointer, length = binding(self.session, handle)
        self.handle, self.pointer = handle, pointer
        self.expected = machine.read(pointer, length)
        path = self.session.args.out / CHECKPOINT
        frame_budget = machine._frame_poll_run
        if (frame_budget is None or machine.pending is not None or machine.cpu.reg(15) != STAGED):
            raise ValueError("Staged snapshot requires a clean pre-instruction boundary")
        # Snapshot the paused CPU and memory for Q2, where the partial epoch
        # is discarded. Keep the original instruction allowance for live Q1.
        # The state adapter excludes this transient bookkeeping from archives.
        machine._frame_poll_run = None
        try:
            save_state(machine, path)
        finally:
            machine._frame_poll_run = frame_budget
        self.receipt["checkpoint"] = dict(file=CHECKPOINT, sha256=digest(path.read_bytes()),
                                          pc=STAGED, epoch=machine.quanta, handle=handle, data=pointer,
                                          length=length, body_sha256=digest(self.expected))

    def network(self):
        if self.expected is None:
            raise ValueError("The matching stock POST reached handoff before a staged snapshot")
        self.started = perf_counter()
        self.start_epoch = self.session.m.quanta
        self.receipt["entry"] = dict(pc=NETWORK, lr=self.session.m.cpu.reg(14), epoch=self.start_epoch,
                                     tick=self.session.m.board.timers.elapsed_ticks,
                                     task=self.session.m.u32(TCB_CURRENT))

    def matches_post(self):
        cpu = self.session.m.cpu
        return cpu.reg(1) == 1 and cpu.reg(14) == POST_RETURN

    def within_window(self):
        return (self.started is not None and self.session.m.quanta - self.start_epoch < WINDOW_EPOCHS
                and perf_counter() - self.started < WINDOW_SECONDS)

    def refresh(self):
        if self.handle is None or self.lost is not None:
            return
        try:
            pointer, _ = binding(self.session, self.handle)
        except ValueError:
            self.lost = dict(epoch=self.session.m.quanta, pc=self.session.m.cpu.reg(15))
            return
        if pointer != self.pointer:
            # Follow only relocation of this same entity, with unchanged bytes.
            if digest(self.session.m.read(pointer, BODY_LENGTH)) != self.receipt["checkpoint"]["body_sha256"]:
                self.lost = dict(epoch=self.session.m.quanta, pc=self.session.m.cpu.reg(15))
                return
            self.moves.append(dict(epoch=self.session.m.quanta, previous=self.pointer, data=pointer))
            self.pointer = pointer

    def read(self, _uc, _access, address, width, _value, _data):
        if self.handle is None or self.lost is not None or not self.within_window():
            return
        machine = self.session.m
        watched = address < self.pointer + BODY_LENGTH and self.pointer - 12 < address + width
        if watched or machine.u32(self.handle) != self.pointer:
            self.refresh()
        if self.lost is not None:
            return
        for name, base, length in (("handle", self.handle, 4), ("allocation_header", self.pointer - 12, 12),
                                   ("payload", self.pointer, BODY_LENGTH)):
            start, end = max(address, base), min(address + width, base + length)
            if start < end:
                cpu = machine.cpu
                if name == "payload" and machine.read(start, end - start) != self.expected[start - base:end - base]:
                    self.lost = dict(epoch=machine.quanta, pc=cpu.reg(15), reason="staged payload changed")
                    return
                key = (cpu.reg(15), cpu.reg(14), machine.u32(TCB_CURRENT), machine.quanta,
                       machine.board.timers.elapsed_ticks, name, width, end - start)
                self.reads.setdefault(key, set()).add(start - base)

    def site(self, _uc, pc, _width, _data):
        if self.within_window():
            self.sites[pc] = self.sites.get(pc, 0) + 1
            if pc == COPY_CALL:
                machine = self.session.m
                cpu = machine.cpu
                self.copies.append(dict(epoch=machine.quanta, tick=machine.board.timers.elapsed_ticks,
                                        pc=pc, lr=cpu.reg(14), task=machine.u32(TCB_CURRENT),
                                        destination=cpu.reg(0), source=cpu.reg(1), count=cpu.reg(2)))

    @contextmanager
    def observe(self, session):
        self.session = session
        machine = session.m
        heap, size = machine.u32(BROWSER_HEAP), machine.u32(BROWSER_HEAP_SIZE)
        if not 0x03000000 <= heap < heap + size <= 0x033CEBB8:
            raise ValueError("Expected the live Openwave heap")
        uc = machine.uc
        hooks = [uc.hook_add(UC_HOOK_MEM_READ, self.read, begin=heap, end=heap + size - 1)]
        try:
            for pc in TRANSPORT_SITES:
                hooks.append(uc.hook_add(UC_HOOK_CODE, self.site, begin=pc, end=pc))
            yield
        finally:
            for hook in hooks:
                uc.hook_del(hook)
            self.summarize()

    def finish(self):
        while self.within_window():
            self.refresh()
            self.session.step("passive stock handoff observation")

    def summarize(self):
        if self.started is None:
            self.receipt["window"] = dict(status="NOT REACHED")
            return
        epochs = self.session.m.quanta - self.start_epoch
        seconds = perf_counter() - self.started
        complete = epochs >= WINDOW_EPOCHS or seconds >= WINDOW_SECONDS
        entries = [dict(pc=pc, lr=lr, task=task, epoch=epoch, tick=tick, region=region,
                        width=width, ranges=ranges(offsets, covered))
                   for (pc, lr, task, epoch, tick, region, width, covered), offsets in self.reads.items()]
        self.receipt["window"] = dict(
            status="COMPLETE" if complete else "INCOMPLETE", start_epoch=self.start_epoch, epochs=epochs,
            seconds=round(seconds, 3), ranges="Half-open offsets relative to the named region",
            reads=entries, body_reads="Observed" if any(row["region"] == "payload" for row in entries)
            else "Unknown after allocation loss" if self.lost else
            "No read observed" if complete else "No read observed before interruption",
            allocation_lost=self.lost, relocations=self.moves, body_copy_calls=self.copies,
            sites={f"0x{pc:08X}": self.sites.get(pc, 0) for pc in TRANSPORT_SITES},
        )


def native_request(session, snapshot):
    """Let the original queue construct the final request handle from the staged entry."""
    machine, cpu = session.m, session.m.cpu
    if cpu.reg(15) != STAGED or machine.quanta != snapshot["epoch"]:
        raise ValueError("The checkpoint does not start at the recorded staged instruction")
    request = None

    def at_entry(uc, _pc, _width, _data):
        nonlocal request
        if (machine.pending is None and cpu.reg(14) == POST_RETURN
                and cpu.reg(1) == 1 and session.url(cpu.reg(2)) == ACTION):
            request = cpu.reg(0)
            machine.pending = ("stop", "task-q-request")
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, at_entry, begin=NETWORK, end=NETWORK)
    try:
        for _ in range(WINDOW_EPOCHS):
            result = session.run_epoch("original staging queue in Q2 harness")
            if result == "task-q-request":
                return request
            if result != "budget_exhausted":
                raise ValueError(f"Unexpected queue stop {result}")
    finally:
        machine.uc.hook_del(hook)
    raise ValueError("The staged checkpoint did not reach the POST handoff")


def direct_copy_body(session, request, result):
    machine = session.m
    descriptor = session.browser_allocation(request, 0x50)
    if descriptor is None:
        raise ValueError("The POST request has no live retained descriptor")
    pointer = descriptor[0]
    options = machine.u32(pointer + 0x4C)
    alternate = machine.u32(pointer + 0x10)
    result["request_descriptor"] = dict(handle=request, data=pointer, options=options,
                                        alternate_body_reader=alternate)
    # The form constructor stores this exact pointer to a read-only ROM
    # table. Keep the original bounded RAM read for other descriptors.
    if options == FORM_REQUEST_OPTIONS:
        target = machine.read(options + 0x18, 4)
    else:
        target = session.ram(options + 0x18, 4) if options else b""
    callback = int.from_bytes(target, "little") if len(target) == 4 else None
    result["request_descriptor"]["body_notification_callback"] = callback
    if callback is None:
        raise ValueError(f"Cannot verify the body notification callback at options 0x{options:08X} + 0x18")
    if alternate or callback:
        raise ValueError(f"Unexpected body callbacks: request +0x10 is 0x{alternate:08X}, "
                         f"options +0x18 is 0x{callback:08X}")
    return machine.u32(pointer + 0x14)


def copy_pieces(session, request, expected, result):
    machine, cpu = session.m, session.m.cpu
    handle = direct_copy_body(session, request, result)
    data, size = binding(session, handle)
    if machine.read(data, size) != expected:
        raise ValueError("The original queue retained a different body")
    sp, task = cpu.reg(13), machine.u32(TCB_CURRENT)
    pool, count, stride = (machine.u32(address) for address in (0x660, 0x664, 0x668))
    if (pool, count, stride) != (0x1A3C, 50, 0x40) or not pool <= task < pool + count * stride or (task - pool) % stride:
        raise ValueError("The original POST has no identified task stack")
    base, stack_size = machine.u32(task + 0x18), machine.u32(task + 0x1C)
    dst = (base + 0x103) & ~3
    if not (cpu.cpsr & 0x3F == 0x33 and 0x03000000 <= base < dst
            and dst + SEND_BUFFER + 32 <= sp <= base + stack_size <= 0x033CEBB8):
        raise ValueError("The POST task stack has no separate writable destination")

    def invoke(destination, offset, count):
        now = perf_counter()
        session.budget.check_limit("emulator-harness body copy", now)
        remaining = session.budget.limit - (now - session.budget.started)
        timeout = max(1, int(min(1, remaining) * 1_000_000))
        # CPU-only call on a disposable restore. Keep IRQ and FIQ out of the
        # injected call, use the original entry as an exclusive return PC.
        for reg, value in enumerate((request, destination, offset, count)):
            cpu.set_reg(reg, value)
        cpu.set_reg(14, NETWORK | 1)
        cpu.branch(BODY_COPY | 1)
        machine.uc.emu_start(BODY_COPY | 1, NETWORK, timeout=timeout, count=16_384)
        if machine.pending is not None or cpu.reg(15) != NETWORK or cpu.reg(13) != sp:
            raise ValueError("The firmware copy call did not return to its original stack")
        session.budget.check_limit("emulator-harness body copy", perf_counter())
        return cpu.reg(0)

    copies = []

    def observe_copy(_uc, _pc, _width, _data):
        source = cpu.reg(1)
        body_pointer, _ = binding(session, handle)
        copies.append(dict(offset=source - body_pointer, count=cpu.reg(2), destination=cpu.reg(0)))

    hook = machine.uc.hook_add(UC_HOOK_CODE, observe_copy, begin=COPY_CALL, end=COPY_CALL)
    try:
        machine.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr | 0xC0)
        check_pieces(machine, dst, expected, result, invoke, copies)
    finally:
        machine.uc.hook_del(hook)


def check_pieces(machine, dst, expected, result, invoke, copies):
    result["native_length"] = invoke(0, 0, 0)
    result["length_query_copies"] = copies[:]
    piece_count = (BODY_LENGTH + SEND_BUFFER - 1) // SEND_BUFFER
    print(f"[L3 Q2] ROM length query returned {result['native_length']:,} bytes. "
          f"Reading {piece_count} chunks from 0x{BODY_COPY:08X}.", flush=True)
    joined = bytearray()
    for index, offset in enumerate(range(0, BODY_LENGTH, SEND_BUFFER), 1):
        source = expected[offset:offset + SEND_BUFFER]
        # A complement sentinel detects unwritten bytes even on repeated data.
        machine.write(dst, bytes(byte ^ 0xFF for byte in source).ljust(SEND_BUFFER, b"\xA5"))
        copies.clear()
        count = invoke(dst, offset, SEND_BUFFER)
        piece = dict(offset=offset, requested=SEND_BUFFER, returned=count, expected=len(source),
                     short=count < SEND_BUFFER, unexpected_short=count < len(source),
                     firmware_copies=copies[:],
                     extent_matches=copies == [dict(offset=offset, count=len(source), destination=dst)])
        result["pieces"].append(piece)
        if count > SEND_BUFFER:
            raise ValueError(f"Out-of-range firmware return {count} at body offset {offset}")
        actual = machine.read(dst, count)
        joined.extend(actual)
        piece["exact"] = actual == source
        if not piece["exact"]:
            first = next((i for i, (a, b) in enumerate(zip(actual, source)) if a != b), min(count, len(source)))
            piece["first_difference"] = offset + first
        result.update(final_length=len(joined), final_sha256=digest(joined))
        if index == piece_count or index % COPY_PROGRESS_EVERY == 0:
            print(f"[L3 Q2] Read {index}/{piece_count} chunks, {len(joined):,}/{BODY_LENGTH:,} bytes.", flush=True)
    copies.clear()
    result["eof_return"] = invoke(dst, BODY_LENGTH, SEND_BUFFER)
    result["eof_copies"] = copies[:]
    result["passed"] = (all(piece["exact"] and piece["extent_matches"] for piece in result["pieces"])
                        and joined == expected and result["native_length"] == BODY_LENGTH
                        and result["eof_return"] == 0 and not result["eof_copies"]
                        and not result["length_query_copies"])


def write_ledger(output):
    receipt = read_object(output / "results.json", {})
    q1 = receipt.get("task_q", {})
    q2 = read_object(output / "body-copy.json", {})
    q3 = read_object(output / "q3-transport.json", {})
    window = q1.get("window", {})
    checkpoint = q1.get("checkpoint", {})
    pieces = q2.get("pieces", [])
    q1_label = "Confirmed" if window.get("status") == "COMPLETE" else "Unknown"
    q2_label = "Confirmed (harness-driven)" if q2.get("status") in {"PASS", "DIFFERENT"} else "Unknown (harness-driven)"
    lines = [
        "# L3 Task Q ledger", "",
        "- Q0 **Confirmed (ROM).** The large request has refill paths absent from the small control.",
        f"- Q1 stage checkpoint `{checkpoint.get('file', 'pending')}`.",
        f"- Q1 staged SHA-256 `{checkpoint.get('body_sha256', 'pending')}`.",
        f"- Q1 submission {receipt.get('submission', {}).get('status', 'pending')}.",
        f"- Q1 **{q1_label}.** Stock window {window.get('status', 'pending')}. "
        f"{window.get('epochs', 0)} epochs, {window.get('seconds', 0)} s.",
        f"- Q1 staged payload reads {window.get('body_reads', 'Unknown')}.",
        f"- Q2 **{q2_label}.** {q2.get('status', 'pending')}. {len(pieces)} pieces, "
        f"{q2.get('final_length', 0)} joined bytes.",
        *([f"- Q2 diagnostic {q2['diagnostic']}"] if q2.get("diagnostic") else []),
        f"- Q2 joined SHA-256 `{q2.get('final_sha256', 'pending')}`.",
        f"- Q2 short pieces (offsets) {[item['offset'] for item in pieces if item['short']]}.",
        f"- Q2 unexpected short pieces (offsets) {[item['offset'] for item in pieces if item['unexpected_short']]}.",
        f"- Q2 differing pieces (offsets) {[item['offset'] for item in pieces if item.get('exact') is False]}.",
        f"- Q2 different firmware copy extents {[item['offset'] for item in pieces if not item['extent_matches']]}.",
    ]
    if q3.get("status") and q3.get("checkpoint_sha256") == checkpoint.get("sha256"):
        events = q3.get("events", [])
        lines.append(f"- Q3 **Confirmed (passive).** {q3['status']}, {q3['epochs']:,} epochs in "
                     f"{q3['seconds']} s. {len(events)} events, {q3.get('dropped_events', 'unknown')} dropped. "
                     "See `q3-transport.json`.")
        if request := q3.get("staged_request_handle"):
            lines.append(f"- Q3 staged POST reached handoff with request handle `0x{request:08X}`.")
        indices = sorted({event["bearer_index"] for event in events if event.get("bearer_index") is not None})
        classes = sorted({event["bearer_class"] for event in events if event.get("bearer_class") is not None})
        if indices or classes:
            lines.append(f"- Q3 lookup observed bearer indices {indices} and record classes {classes}.")
        if "staged_body_read_calls" in q3:
            sites = q3.get("sites", {})
            lines.append(f"- Q3 POST sender hits {sites.get('0x03F42744', 'unknown')} explicit and "
                         f"{sites.get('0x03F42792', 'unknown')} session. "
                         f"Staged body read calls {q3['staged_body_read_calls']}.")
        if q3.get("diagnostic"):
            lines.append(f"- Q3 diagnostic {q3['diagnostic']}")
    lines.extend([
        "- Q3 **Unknown.** Live transport evidence is still required before direct refill calls.",
        *(f"  - {field}." for field in MISSING_SENDER_STATE),
        "- No network connection or gateway was observed.",
    ])
    (output / "ledger.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_body_copy(args):
    from ot756_campaign.openwave_forms_jar import compare_jar_part

    output, firmware = args.out.resolve(), args.firmware.resolve()
    with campaign_lock(output):
        image = firmware.read_bytes()
        audit(image)
        path, snapshot = handoff_checkpoint(output, digest(image))
        profile, work = l3_profile(output / "handoff-profile.json")
        started = perf_counter()
        result = dict(lineage="L3", label="harness-driven", status="INCOMPLETE",
                      started_utc=datetime.now(timezone.utc).isoformat(),
                      staged_sha256=snapshot["body_sha256"], checkpoint_sha256=snapshot["sha256"],
                      pieces=[], final_length=0, final_sha256=digest(b""), passed=False)
        print(f"[L3 Q2] Starting a fresh harness replay from {path} at epoch {snapshot['epoch']:,}.",
              flush=True)
        try:
            with restored(firmware, profile, path, output) as machine:
                session = FormRun(machine, work, output, new_row("F2"), "F2", Budget(None, "Q2", STAGE_SECONDS))
                data, length = binding(session, snapshot["handle"])
                expected = machine.read(data, length)
                if (data, length, digest(expected)) != (snapshot["data"], snapshot["length"], snapshot["body_sha256"]):
                    raise ValueError("Staged body differs from the checkpoint receipt")
                result["stored_jar_part"] = compare_jar_part(expected, image[GULOS_START:GULOS_END])
                if not result["stored_jar_part"]["exact_match"]:
                    raise ValueError("The staged multipart part differs from the stored factory JAR")
                print("[L3 Q2] Staged body verified. Replaying the firmware queue to the POST handoff.",
                      flush=True)
                request = native_request(session, snapshot)
                copy_pieces(session, request, expected, result)
                result["status"] = "PASS" if result["passed"] else "DIFFERENT"
        except OBSERVED_ERRORS as error:
            result["diagnostic"] = str(error)
        finally:
            result["finished_utc"] = datetime.now(timezone.utc).isoformat()
            result["elapsed_seconds"] = round(perf_counter() - started, 3)
            atomic_json(output / "body-copy.json", result)
            write_ledger(output)
    byte_count, elapsed = result["final_length"], result["elapsed_seconds"]
    detail = f"{len(result['pieces'])} chunks, {byte_count:,} bytes in {elapsed:.2f} s"
    print(f"[L3 Q2] {result['status']} · {detail} · {output / 'ledger.md'}", flush=True)
    if result["passed"]:
        print(f"[L3 Q2] Byte-for-byte match with staged body, EOF returned {result['eof_return']}. "
              f"SHA-256 {result['final_sha256']}", flush=True)
    if result.get("diagnostic"):
        print(f"[L3 Q2] {result['diagnostic']}")
    return 0 if result["passed"] else 2
