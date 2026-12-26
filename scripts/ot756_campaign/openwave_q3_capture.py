"""Observe stock L3 transport after the staged F2 POST checkpoint."""

from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE

from audit_ot756_openwave_forms import audit, check_bytes
from audit_ot756_provider_receive import TCB_CURRENT
from ot756.firmware import IMAGE_SHA256
from ot756.machine import LOW_RAM_END, MAIN_RAM_END
from ot756_campaign.openwave_body_copy import (
    BODY_COPY, COPY_CALL, MISSING_SENDER_STATE, POST_RETURN, STAGE_SECONDS, handoff_checkpoint, write_ledger,
)
from ot756_campaign.openwave_forms import NETWORK, STAGED, OBSERVED_ERRORS, Budget, BudgetLimit, l3_profile, restored
from ot756_campaign.receipts import campaign_lock
from ot756_campaign.receive_campaign import atomic_json


RECEIPT = "q3-transport.json"
MAX_EVENTS = 8192
TRANSACTION_OFFSET = 0x54
INIT_OFFSET_STORE = 0x03F609AE
ADVANCE_OFFSET_STORE = 0x03F61838
Q3_OPCODES = {
    0x03F12260: "02 49 c0 00 49 68 40 18 70 47",  # Bearer index to record
    0x03F10472: "41 69 95 f7 e0 fa",  # Load and invoke the overhead callback
    0x03F1B260: "0b 98 07 99 40 18",  # Stack prefix and retained length
    0x03F1B294: "80 7a 00 28",  # Test send latch
    INIT_OFFSET_STORE: "42 65",
    ADVANCE_OFFSET_STORE: "60 65",
    0x03F60D76: "63 6d 7f 69 28 1c 07 aa 08 a9",  # Group offset and argument pointers
    0x03F15D78: "ff b5 85 b0 0f ae 60 ce 29 88 14 1c 00 29 02 d1 20 68 00 28",
    0x03F15E14: "07 89 08 9b 28 48 1b 04 1b 0c",  # Used length and narrowing
    0x03ED56FA: "62 88 01 1c 60 31 00 92 cb 89 9a 42 06 d1 22 88 8b 89 9a 42",
    0x03ED5730: "1c f0 e6 fb f8 bd",  # Body-reader call and return
}


def audit_transport(firmware):
    image = firmware.read_bytes()
    audit(image)
    for address, expected in Q3_OPCODES.items():
        check_bytes(image, address, bytes.fromhex(expected))


def in_ram(address, width):
    return (0x1000 <= address < address + width <= LOW_RAM_END
            or 0x03000000 <= address < address + width <= MAIN_RAM_END)


class TransportCapture:
    def __init__(self, machine):
        self.machine = machine
        self.reg = machine.cpu.reg
        self.sites = Counter()
        self.events = []
        self.dropped = 0
        self.offset_watches = {}
        self.request = None
        self.body_read_calls = 0

    def value(self, address, width=4):
        # Never turn an unverified pointer into an MMIO access.
        if in_ram(address, width):
            return int.from_bytes(self.machine.read(address, width), "little")
        return None

    def stack(self, offset, width=4):
        return self.value(self.reg(13) + offset, width)

    def context(self, pc, event):
        return dict(site=f"0x{pc:08X}", event=event, epoch=self.machine.quanta,
                    tick=self.machine.board.timers.elapsed_ticks, task=self.value(TCB_CURRENT),
                    lr=self.reg(14), sp=self.reg(13))

    def append(self, pc, event, fields):
        if len(self.events) < MAX_EVENTS:
            self.events.append(self.context(pc, event) | fields)
        else:
            self.dropped += 1

    def site(self, _uc, pc, _width, _data):
        self.sites[pc] += 1
        name, decoder = SITES[pc]
        self.append(pc, name, decoder(self) if decoder else {})

    def handoff(self):
        is_post = self.reg(14) == POST_RETURN and self.reg(1) == 1
        if is_post:
            self.request = self.reg(0)
        return dict(staged_post=is_post, request_handle=self.reg(0), method=self.reg(1))

    def limits(self):
        return dict(wsp_session=self.stack(0x10), server_sdu_size=self.reg(0),
                    pdu_length=self.stack(0x2C), usable_send_buffer=self.stack(0x14))

    def wtp_state(self, wtp):
        return dict(wtp=wtp, sar=self.value(wtp + 0x198, 1), force_sar=self.value(wtp + 0x199, 1),
                    send_latch=self.value(wtp + 0x19A, 1))

    def watch_transaction(self):
        transaction = self.reg(0)
        slot = transaction + TRANSACTION_OFFSET
        if in_ram(slot, 4) and slot not in self.offset_watches:
            self.offset_watches[slot] = self.machine.uc.hook_add(
                UC_HOOK_MEM_WRITE, self.offset_write, slot, begin=slot, end=slot + 3,
            )
        return dict(transaction=transaction, transaction_id=self.reg(1), initial_byte_0x03=self.reg(2) & 0xFF)

    def offset_write(self, _uc, _access, address, width, value, slot):
        pc = self.reg(15)
        self.append(pc, "transaction_offset_write", dict(
            transaction=slot - TRANSACTION_OFFSET, address=address, width=width,
            old_offset=self.value(slot), written_value=value & ((1 << (8 * width)) - 1),
        ))

    def group(self):
        transaction, wtp = self.reg(4), self.reg(6)
        # IDs are passed in a two-halfword stack record. SP+0x18 is the
        # positive request count after reserving the 100-byte allowance.
        return dict(transaction=transaction, wtp=wtp, callback=self.reg(7),
                    transaction_ids=[self.stack(0x20, 2), self.stack(0x22, 2)],
                    group_budget=self.value(wtp + 0x1A4, 2), requested_count=self.stack(0x18, 2),
                    transaction_offset=self.reg(3), buffer_slot=self.reg(2),
                    buffer_handle=self.value(self.reg(2)))

    def advance(self):
        transaction = self.reg(4)
        # These counters have already been written when the offset store runs.
        return dict(transaction=transaction, value=self.reg(0),
                    group_segment_count=self.value(transaction + 0x4A, 1),
                    segment_counter=self.value(transaction + 0x46, 2))

    def refill(self):
        count_pointer, buffer_slot = self.stack(4), self.reg(2)
        return dict(offset=self.reg(3), count_pointer=count_pointer,
                    requested_count=self.value(count_pointer, 2) if count_pointer else None,
                    buffer_slot=buffer_slot, existing_buffer_handle=self.value(buffer_slot))

    def dispatch(self):
        ids = self.reg(1)
        return dict(dispatch_context=self.reg(0), transaction_ids=[self.value(ids, 2), self.value(ids + 2, 2)],
                    destination=self.reg(2), offset=self.reg(3), count=self.stack(0))

    def body_read(self):
        is_f2 = self.request is not None and self.reg(0) == self.request
        if is_f2 and self.reg(1):
            self.body_read_calls += 1
        return dict(request_handle=self.reg(0), staged_post=is_f2, destination=self.reg(1),
                    offset=self.reg(2), count=self.reg(3))

    @contextmanager
    def observe(self):
        uc = self.machine.uc
        hooks = []
        try:
            for pc in SITES:
                hooks.append(uc.hook_add(UC_HOOK_CODE, self.site, begin=pc, end=pc))
            yield
        finally:
            for hook in (*hooks, *self.offset_watches.values()):
                uc.hook_del(hook)


SITES = {
    NETWORK: ("post_handoff", TransportCapture.handoff),
    0x03F42744: ("explicit_post", None),
    0x03F42792: ("session_post", None),
    0x03F12260: ("bearer_index", lambda c: dict(bearer_index=c.reg(0))),
    0x03F12268: ("bearer_class", lambda c: dict(record=c.reg(0), bearer_class=c.value(c.reg(0) + 4, 1))),
    0x03F10474: ("overhead_callback", lambda c: dict(context=c.reg(0), callback=c.reg(1))),
    0x03F1B208: ("bearer_overhead", lambda c: dict(overhead_bytes=c.reg(0))),
    0x03F614CE: ("segment_overhead", lambda c: dict(overhead_bytes=c.reg(0))),
    0x03F140CC: ("connect_proposal", lambda c: dict(capability=c.reg(1), server_sdu_size=c.reg(2))),
    0x03F13564: ("connect_reply_store", lambda c: dict(address=c.reg(4) + 4, server_sdu_size=c.reg(0))),
    0x03F5FCF2: ("sar_after_receive", lambda c: c.wtp_state(c.reg(1) - 0x190)),
    0x03F1B260: ("prefix_and_body_length", lambda c: dict(prefix_length=c.stack(0x2C), body_length=c.stack(0x1C))),
    0x03F1B270: ("session_limit_check", TransportCapture.limits),
    0x03F1B294: ("sar_and_latch", lambda c: c.wtp_state(c.reg(0) - 0x190)),
    0x03F1B29A: ("send_rejected", None),
    0x03F1B314: ("single_fill", TransportCapture.dispatch),
    0x03F1B358: ("segmented_send", None),
    0x03F6094C: ("transaction_init", TransportCapture.watch_transaction),
    INIT_OFFSET_STORE: ("offset_seed", lambda c: dict(transaction=c.reg(0), value=c.reg(2))),
    ADVANCE_OFFSET_STORE: ("offset_advance", TransportCapture.advance),
    0x03F60D80: ("group_refill", TransportCapture.group),
    0x03F15D78: ("refill_entry", TransportCapture.refill),
    0x03F15DB6: ("wide_refill", TransportCapture.dispatch),
    0x03F15E1A: ("append_before_narrowing", lambda c: dict(offset=c.reg(3), buffer_used=c.reg(7))),
    0x03F15E1E: ("append_after_narrowing", lambda c: dict(offset=c.reg(3))),
    0x03F15E4E: ("append_refill", TransportCapture.dispatch),
    0x03ED56E8: ("body_dispatch", TransportCapture.dispatch),
    0x03ED5730: ("body_request_selected", lambda c: dict(request_handle=c.reg(0))),
    BODY_COPY: ("body_reader", TransportCapture.body_read),
    COPY_CALL: ("body_copy", lambda c: dict(destination=c.reg(0), source=c.reg(1), count=c.reg(2))),
    0x03ED5734: ("body_reader_return", lambda c: dict(return_r0=c.reg(0))),
}


def validate_cap(seconds):
    if not 0 < seconds <= STAGE_SECONDS:
        raise ValueError(f"Supply a Q3 cap between 1 and {STAGE_SECONDS} seconds")


def capture_plan(args):
    validate_cap(args.seconds)
    if args.firmware is not None:
        audit_transport(args.firmware)
    if args.out is not None:
        _, snapshot = handoff_checkpoint(args.out, IMAGE_SHA256)
    else:
        snapshot = None
    return dict(lineage="L3", task="Q3", guest_execution=False, mode="passive",
                epoch_policy="runtime-default", stock_nor_timing=True,
                rom_anchors_verified=args.firmware is not None, checked_handoff=snapshot,
                seconds_after_restore=args.seconds, sites={f"0x{pc:08X}": name for pc, (name, _) in SITES.items()},
                memory_watch="Transaction +0x54 from native initialization at 0x03F6094C",
                event_limit=MAX_EVENTS, receipt=RECEIPT,
                harness_driven_refills="STOPPED",
                still_requires_live_bearer=list(MISSING_SENDER_STATE),
                scope="L3 only. No bearer or gateway observation.")


def observe_window(firmware, profile, work, checkpoint, snapshot, seconds, result):
    with TemporaryDirectory(prefix="ot756-q3-") as directory:
        with restored(firmware, profile, checkpoint, Path(directory)) as machine:
            budget = Budget(None, "Q3", seconds)
            start_epoch = machine.quanta
            capture = TransportCapture(machine)
            try:
                if machine.cpu.reg(15) != STAGED or start_epoch != snapshot["epoch"]:
                    raise ValueError("The restore did not start at the recorded staged instruction")
                with capture.observe():
                    while True:
                        budget.check("passive transport observation", machine)
                        stop = machine.run(1, quantum=work[0], device_ticks=work[1])
                        if stop != "budget_exhausted":
                            raise RuntimeError(f"Stock Q3 observation stopped with {stop}")
            except BudgetLimit:
                pass
            finally:
                result.update(seconds=round(perf_counter() - budget.started, 3), start_epoch=start_epoch,
                              epochs=machine.quanta - start_epoch, staged_request_handle=capture.request,
                              staged_body_read_calls=capture.body_read_calls,
                              sites={f"0x{pc:08X}": capture.sites[pc] for pc in SITES},
                              events=capture.events, dropped_events=capture.dropped)


def run_capture(args):
    validate_cap(args.seconds)
    if args.firmware is None or args.out is None:
        raise ValueError("Supply --out and --firmware (or OT756_FIRMWARE)")
    output, firmware = args.out.resolve(), args.firmware.resolve()
    audit_transport(firmware)
    with campaign_lock(output):
        checkpoint, snapshot = handoff_checkpoint(output, IMAGE_SHA256)
        profile, work = l3_profile(output / "handoff-profile.json")
        result = dict(lineage="L3", task="Q3", label="passive", status="INCOMPLETE",
                      epoch_policy="runtime-default", stock_nor_timing=True,
                      firmware_sha256=IMAGE_SHA256, checkpoint_sha256=snapshot["sha256"],
                      staged_sha256=snapshot["body_sha256"], seconds=0, epochs=0,
                      harness_driven_refills="STOPPED", still_requires_live_bearer=list(MISSING_SENDER_STATE),
                      network_observation="None. No bearer or gateway is emulated.")
        print(f"[L3 Q3] Observing stock execution from {checkpoint} for up to {args.seconds} s.", flush=True)
        try:
            observe_window(firmware, profile, work, checkpoint, snapshot, args.seconds, result)
            result["status"] = "WINDOW COMPLETE"
        except OBSERVED_ERRORS as error:
            result["diagnostic"] = str(error)
        finally:
            atomic_json(output / RECEIPT, result)
            write_ledger(output)
    print(f"[L3 Q3] {result['status']} · {len(result.get('events', []))} events · "
          f"{result.get('staged_body_read_calls', 0)} staged body read calls · {output / RECEIPT}", flush=True)
    if result.get("diagnostic"):
        print(f"[L3 Q3] {result['diagnostic']}", flush=True)
    return 0 if result["status"] == "WINDOW COMPLETE" else 2
