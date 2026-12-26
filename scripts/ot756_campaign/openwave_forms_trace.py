"""Read-only Thumb call receipts for the Openwave file button and form path."""

from contextlib import contextmanager
from struct import unpack

from unicorn import UC_HOOK_CODE

from audit_ot756_openwave_wap import BROWSER_EVENT, INPUT_ROUTER
from audit_ot756_provider_receive import OPEN, TCB_CURRENT
from ot756.file_transfer import describe_native_open
from ot756.text_targets import BROWSER_PRIORITY_QUEUE


# The priority pump at 03EC2934 checks this timer before taking a key.
DEFERRED_KEY_TIMER = 0x03392C8C
MAX_EVENTS_PER_SITE = 6
KEY_SITES = {
    INPUT_ROUTER: "handset-key-router",
    0x03EC2740: "Openwave-event-enqueue",
    BROWSER_EVENT: "Openwave-event-dispatch",
    0x03F0FD48: "save-deferred-key-timer",
    0x03F10044: "deferred-key-timer-callback",
}
PICKER_SITES = {
    0x03EB94DA: "companion-button-branch",
    0x03EB9506: "read-value-attribute",
    0x03EB9512: "read-accept-attribute",
    0x03EB952C: "read-name-attribute",
    0x03EB959A: "call-file-picker",
    0x03E75124: "file-picker-hook",
    0x03EB959E: "file-picker-return-site",
    0x03E75120: "picker-result-hook",
    0x03F58446: "picker-result-return-site",
    0x03F58468: "picker-result-return-site",
}
PATH_SITES = {
    0x03EFC1A8: "form-action-preparation",
    0x03F2AD10: "collect-form-pair",
    0x03F48104: "multipart-file-kind-test",
    0x03F48134: "decode-form-file-value",
    0x03F481E4: "skip-empty-file-value",
    0x03F481FA: "call-local-file-loader",
    0x03EF0614: "synchronous-resource-read",
    0x03EF121C: "local-file-loader",
    0x03EF12CC: "file-scheme-resolver",
    0x03EF1302: "first-file-suffix-lookup",
    0x03EF1306: "first-file-suffix-lookup-return",
    0x03EF1322: "second-file-suffix-lookup",
    0x03EF1326: "second-file-suffix-lookup-return",
    0x03EF1194: "alternate-local-lookup",
    0x03F1F2B4: "normalize-local-path",
    OPEN: "provider-open",
    0x03EBC364: "local-content-read",
    0x03F481FE: "local-file-loader-return-site",
    0x03EF1868: "local-request-error",
    0x03F4821A: "append-multipart-file-part",
    0x03EEC370: "form-build-failed",
    0x03F57946: "request-descriptor-staged",
    0x03EF0CD2: "call-network-handoff",
}


def queue_state(session):
    raw = session.ram(BROWSER_PRIORITY_QUEUE, 4 + 8 * 6)
    count = int.from_bytes(raw[:2], "little")
    packets = [dict(kind=kind, flags=flags, value=value) for kind, flags, value in
               (unpack("<HHI", raw[4 + 8*i:12 + 8*i]) for i in range(min(count, 6)))]
    position = session.focus_position()
    focus = dict(tag_table=position[0], index=position[1], viewport=position[2]) if position else None
    timer = session.m.board.queued_timer.active or {}
    return dict(epoch=session.m.quanta, view=session.view_id(), focus=focus,
                deferred_timer=session.word(DEFERRED_KEY_TIMER), raw_ticks=session.m.board.timers.elapsed_ticks,
                active_native_timer={key: timer[key] for key in ("handle", "node", "due_ticks") if key in timer},
                priority_count=count, priority_head=packets,
                **session.browser_schedule())


def decoded_arguments(session, address, regs, stack):
    r0, r1, r2, r3 = regs[:4]

    def string(pointer):
        return session.read_string(pointer) if pointer else None

    if address == INPUT_ROUTER:
        return dict(logical_key=r0, message=r1)
    if address == 0x03EC2740:
        return dict(kind=r0, value=r1, mode_argument=r2)
    if address == 0x03F0FD48:
        return dict(timer_id=r0)
    if address in (0x03EB959A, 0x03E75124):
        # The call site formats a decimal field identifier and resolves the
        # accept and value attribute handles before passing the three pointers.
        return dict(field_identifier=string(r0), accept=string(r1), value_attribute=string(r2))
    if address in (0x03EB9506, 0x03EB9512, 0x03EB952C):
        return dict(attribute_id=r2, element_locator=r1)
    if address == 0x03F2AD10:
        return dict(name=session.url(r0), value=session.url(r1), file_kind=bool(stack[0]) if stack else None)
    if address == 0x03F48104:
        return dict(kind_byte=r0, is_file=r0 == ord("f"))
    if address == 0x03F48134:
        return dict(destination=r0, escaped_value=string(r1), destination_capacity=r2)
    if address in (0x03F481FA, 0x03EF121C):
        return dict(uri=session.url(r0), body_out=r1, mime_out=r2, auxiliary_out=r3,
                    flag_out=stack[0] if stack else None)
    if address in (0x03EF0614, 0x03EF12CC, 0x03EF1194):
        return dict(uri=session.url(r0))
    if address == 0x03EF1868:
        return dict(request_handle=r0, code=r1)
    if address in (0x03EF1302, 0x03EF1322):
        return dict(uri_suffix=string(r0), root_argument=string(r1))
    if address in (0x03EB959E, 0x03F58446, 0x03F58468, 0x03EF1306, 0x03EF1326):
        return dict(return_register=r0)
    if address == OPEN:
        return describe_native_open(session.m.memory, r0)
    if address == 0x03F481FE and len(stack) >= 8:
        body_length, _ = session.handle_bytes(stack[7], 0)
        return dict(success=bool(r0), body_handle=stack[7], body_length=body_length, mime=session.url(stack[6]))
    if address == 0x03F4821A:
        length, _ = session.handle_bytes(r2, 0)
        return dict(multipart_builder=r0, part_headers=r1, body_handle=r2, body_length=length)
    if address == BROWSER_EVENT:
        packet = session.ram(r0, 8)
        if len(packet) == 8:
            kind, flags, value = unpack("<HHI", packet)
            return dict(kind=kind, flags=flags, value=value)
    return {}


@contextmanager
def record_native(session, phase, receipt, *, extra_sites=None, until=None):
    """Record instruction entry state without stepping, changing RAM or calling ROM."""
    sites = KEY_SITES | (PICKER_SITES if phase == "picker" else PATH_SITES)
    if extra_sites:
        sites.update(extra_sites)
    receipt.update(lineage="L3", phase=phase, before=queue_state(session),
                   monitored={f"0x{address:08X}": name for address, name in sites.items()},
                   events=[], hits={}, event_limit_per_site=MAX_EVENTS_PER_SITE, dropped_events=0)

    def observe(_uc, address, _width, _data):
        if until is not None and until():
            return
        machine, cpu = session.m, session.m.cpu
        if address == INPUT_ROUTER and cpu.reg(1) not in (0x1680, 0x1684, 0x1685):
            return
        key = f"0x{address:08X}"
        receipt["hits"][key] = receipt["hits"].get(key, 0) + 1
        if receipt["hits"][key] > MAX_EVENTS_PER_SITE:
            receipt["dropped_events"] += 1
            return
        regs = [cpu.reg(i) for i in range(8)]
        sp = cpu.reg(13)
        raw_stack = session.ram(sp, 32)
        stack = unpack("<8I", raw_stack) if len(raw_stack) == 32 else ()
        event = dict(pc=key, epoch=machine.quanta, task=f"0x{machine.u32(TCB_CURRENT):04X}",
                     lr=f"0x{cpu.reg(14):08X}", sp=f"0x{sp:08X}",
                     registers={f"r{i}": f"0x{value:08X}" for i, value in enumerate(regs)},
                     stack=[f"0x{value:08X}" for value in stack])
        args = decoded_arguments(session, address, regs, stack)
        if args:
            event["decoded"] = args
        receipt["events"].append(event)

    hooks = []
    try:
        for address in sites:
            hooks.append(session.m.uc.hook_add(UC_HOOK_CODE, observe, begin=address, end=address))
        yield
    finally:
        for hook in hooks:
            session.m.uc.hook_del(hook)
        receipt["after"] = queue_state(session)
