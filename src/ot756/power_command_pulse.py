"""Write-only10/20/40/80 power-domain pulses with no invented completion.

Original callers delay and maintain their own flags after these stores. The
physical electrical effects are UNKNOWN. This endpoint observes commands;
it supplies no status, backing word, time, IRQ, frame or guest-memory write.
Owned cold10/1, auxiliary100/200 and an active Source1 command80 keep their owners.
"""
from phoneemu.errors import Trap

BASE=0x06000800
COMMANDS=frozenset((0x10,0x20,0x40,0x80))


def owns_site(machine,address,value):
    # Address/value dispatch only: no task, caller, stack or mode permission.
    if not (type(address) is int and address==BASE and type(value) is int and value in COMMANDS):
        return False
    from .power import CODE_START,CODE_SIZE
    # The known cold routine owns its status-bearing protocol, including
    # malformed accesses beside its actual STRH; those must not fall through.
    return not CODE_START<=machine.context()['pc']<CODE_START+CODE_SIZE


def write(machine,address,width,value):
    from .board import Board
    from .rom_library import RomLibrary
    from .power import PowerControl,CODE_START,CODE_SIZE
    from .aux_serial_config import AuxSerialConfig
    from .frame_power import Source1PowerCommand
    from .frame_clock import Source1PeriodicClock
    m=machine;b=getattr(m,'board',None);lib=getattr(m,'rom_library',None)
    def fail(why):raise Trap(f'OT756 write-only power pulse {why}; {m.context()}')
    if (type(b) is not Board or b.machine is not m or type(lib) is not RomLibrary or lib.machine is not m
            or type(address) is not int or address!=BASE or type(width) is not int or width!=2
            or type(value) is not int or value not in COMMANDS or m.pending is not None):
        fail('only10/20/40/80 halfword commands without an unfinished assist are owned')
    if CODE_START<=m.context()['pc']<CODE_START+CODE_SIZE:
        fail('the native cold shutdown routine retains its protocol owner')
    lease=m.device_transaction
    if lease is not None and (type(lease) is not tuple or len(lease)!=3 or lease[0] is not b
            or type(lease[1]) is not int or type(lease[2]) is not int or lease[1:]!=(BASE,BASE+2)):
        fail('foreign or fragmented bus transaction')
    power=b.power;aux=b.aux_serial_config;frame=b.frame_power
    if (type(power) is not PowerControl or power.machine is not m
            or type(aux) is not AuxSerialConfig or aux.machine is not m
            or type(frame) is not Source1PowerCommand or frame.machine is not m
            or power.phase!='idle' or power.owner is not None or power.pending is not None):
        fail('shared BASE is owned by another power transaction')
    aux.cold_access();aux._structure()
    frame._structure()  # Scalar history only; do not reopen a retired frame.
    clock=b.frame_clock
    active=(type(clock) is Source1PeriodicClock and clock.machine is m
            and clock.phase in ('ack-pending','ack-ready') and clock.handler is not None)
    if (frame.owns_site(BASE) or active and frame.receipt is not None
            and frame.receipt['generation']==clock.generation):
        fail('active Source1 command instruction or current receipt retains its owner')
    try:power.validate_state()
    except ValueError as error:fail(str(error))
    lib._image()
    m.trace('power_command','virtual_pulse',command=value,
            physical_effect='UNKNOWN; no completion, time, IRQ or state write supplied')
