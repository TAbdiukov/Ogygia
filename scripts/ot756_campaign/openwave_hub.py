"""Queue one local harness URL through the stock Openwave request path."""

from unicorn import UC_HOOK_CODE
from itertools import count

from audit_ot756_openwave_link import BROWSER_GUI_PUMP
from audit_ot756_provider_receive import TimeLimit
from ot756.input import KEY_LOGICAL_CODES
from ot756.text_input import BOUNDARY, NativeTextInput


def dispatch_idle(schedule):
    return not (schedule["request_count"] or schedule["dispatch_busy"] or schedule["wrapper_callback_busy"])


def request_hub(session):
    """Borrow the same verified GUI receive frame as the earlier local-link audit."""
    machine = session.m
    cpu = machine.cpu
    # The homepage can be visible with an empty queue while its request is still dispatching.
    session.wait("homepage dispatch idle before local hub URL", lambda: dispatch_idle(session.browser_schedule()),
                 sample=16, epochs=8192)
    guard = NativeTextInput(machine)
    guard._validate_code()
    owner = None
    arrived = object()
    returned = object()

    def observe_owner(uc, _address, _size, _data):
        nonlocal owner
        frame = guard._safe_boundary()
        if (frame and frame["kind"] == "editor" and session.browser_document()
                and dispatch_idle(session.browser_schedule())):
            owner = frame
            machine.pending = ("stop", arrived)
            uc.emu_stop()

    def observe_return(uc, _address, _size, _data):
        guard._retained_owner(owner)
        if cpu.reg(13) != sp:
            raise ValueError("Openwave did not return the borrowed stack pointer")
        machine.pending = ("stop", returned)
        uc.emu_stop()

    def advance_until(token, stage, epochs, *, wake_gui=False):
        for _ in count() if epochs is None else range(epochs):
            result = session.run_epoch(stage)
            if result is token:
                return True
            if result != "budget_exhausted":
                raise RuntimeError(f"{stage} stopped with {result} at PC {cpu.reg(15):08X}")
            if wake_gui and (KEY_LOGICAL_CODES["up"], 0x1680) in session.contact_events:
                machine.board.keypad.set_host_key("up", False)
        return False

    def invoke(address, *registers):
        for index, value in enumerate(registers):
            cpu.set_reg(index, value)
        cpu.set_reg(13, sp)
        cpu.set_reg(14, stop | 1)
        cpu.branch(address | 1)
        if not advance_until(returned, f"Openwave local call {address:08X}",
                             None if getattr(session, "wall_only", False) else 16384):
            raise TimeLimit(f"Openwave local call {address:08X} did not return")
        return cpu.reg(0)

    try:
        hook = machine.uc.hook_add(UC_HOOK_CODE, observe_owner, begin=BOUNDARY, end=BOUNDARY)
        stage = "safe GUI receive for local hub URL"
        try:
            if not advance_until(arrived, stage, 128):
                # A foreground GUI asleep in its receive loop needs a real
                # contact to reach the next borrowable receive boundary.
                session.contact_events.clear()
                machine.board.keypad.set_host_key("up", True)
                session.row["hub_gui_wake_key"] = "up"
                if not advance_until(arrived, stage, None if getattr(session, "wall_only", False) else 8192,
                                     wake_gui=True):
                    raise TimeLimit(stage)
        finally:
            if session.row.get("hub_gui_wake_key"):
                machine.board.keypad.set_host_key("up", False)
            machine.uc.hook_del(hook)

        scratch = owner["base"] + 0x100
        stop = scratch + 0x580
        sp = (owner["sp"] - 32) & ~7
        if (stop + 2 > sp - owner["reserve"]
                or scratch < owner["output"] + 12 and owner["output"] < stop + 2):
            raise ValueError("The native GUI stack has no separate scratch extent for the hub URL")
        saved = cpu.save()
        text = session.row["url"].encode("ascii") + b"\0"
        if len(text) >= 0x80:
            raise ValueError("The local hub URL exceeds its scratch extent")
        original = machine.read(scratch, len(text))
        hook = machine.uc.hook_add(UC_HOOK_CODE, observe_return, begin=stop, end=stop)
        try:
            session.row["hub_schedule_before_queue"] = session.browser_schedule()
            controller = invoke(0x03EC66E8)
            machine.write(scratch, text)
            url = invoke(0x03ED2A10, scratch)
            if not (controller and url):
                raise ValueError("Openwave could not allocate the local hub request")
            invoke(0x03EFBC60, controller, 6, url)
            schedule = session.browser_schedule()
            session.row["hub_schedule_after_queue"] = schedule
            requested = session.row.get("hub_request", {}).get("handle")
            if not requested:
                raise RuntimeError("The original browser did not queue the exact local hub URL")
            if (schedule["request_count"] == 1 and schedule["request_head"] == requested
                    and schedule["worker_events"] == 1 and not schedule["dispatch_busy"]
                    and not schedule["wrapper_callback_busy"] and schedule["wrapper_disabled"] != 1
                    and schedule["wrapper_enabled"] == 1):
                invoke(BROWSER_GUI_PUMP)
                session.row["hub_schedule_after_pump"] = session.browser_schedule()
        finally:
            machine.uc.hook_del(hook)
            guard._retained_owner(owner)
            machine.write(scratch, original)
            cpu.restore(saved)
    finally:
        guard.close()
