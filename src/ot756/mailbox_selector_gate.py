"""Stored mailbox demand register, independent of the native packet producer.

The transport owns the word and its optional positive-epoch TX-ready demand.
This dispatcher reserves only an already active interrupt-initializer/RMW
lease. It neither inspects a software queue nor advances firmware execution.
"""

from phoneemu.errors import Trap

ADDRESS, BASE = 0x06004008, 0x06004000
# Original native helper sites are retained as fixture/evidence anchors only.
READ, WRITE, LR = 0x03B725EE, 0x03B725F6, 0x03B725E1


def owns_site(machine, address):
    if type(address) is not int or address != ADDRESS:
        return False
    setup = getattr(getattr(machine, 'board', None), 'interrupt_setup', None)
    # Dispatch by ownership, including a malformed active lease. Its owner's
    # strict guard must reject it; failure must never fall through to storage.
    return (getattr(setup, 'owner', None) is None
            and getattr(setup, 'mailbox_owner', None) is None)


def _mailbox(machine):
    from .board import Board
    from .dsp_mailbox import DspMailbox
    from .interrupt_setup import InterruptSetup
    board = getattr(machine, 'board', None)
    box = getattr(board, 'dsp_mailbox', None)
    setup = getattr(board, 'interrupt_setup', None)
    if (type(board) is not Board or board.machine is not machine
            or type(box) is not DspMailbox or box.machine is not machine
            or type(setup) is not InterruptSetup or setup.machine is not machine
            or not owns_site(machine, ADDRESS)):
        raise Trap('OT756 mailbox demand has a foreign or active register owner')
    return box


def read(machine, address, width):
    if type(address) is not int or address != ADDRESS:
        raise Trap('OT756 mailbox demand read outside its register')
    return _mailbox(machine).read_demand(width)


def write(machine, address, width, value):
    if type(address) is not int or address != ADDRESS:
        raise Trap('OT756 mailbox demand store outside its register')
    return _mailbox(machine).write_demand(width, value)
