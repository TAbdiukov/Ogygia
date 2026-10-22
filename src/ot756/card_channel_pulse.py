"""Accepted card100/200 power pulses; no ATR until native controller reset."""
from phoneemu.errors import Trap

POLICY='ot756-card-channel-power-pulse-v3'
BASE=0x06000800

def owns_site(machine,address,value=None):
    return type(address) is int and address==BASE and type(value) is int and value in (0x100,0x200)

def write(machine,address,width,value):
    from .board import Board
    from .power import PowerControl
    from .aux_serial_config import AuxSerialConfig,OPERATIONS
    from .frame_power import Source1PowerCommand
    from .frame_clock import Source1PeriodicClock
    from .card_channel_transport import CardChannelTransport
    b=getattr(machine,'board',None)
    def fail(why):raise Trap('OT756 card power pulse: '+why)
    if (type(b)is not Board or b.machine is not machine or not owns_site(machine,address,value)
            or type(width)is not int or width!=2):
        fail('known aligned halfword pulse required')
    power,aux,frame,transport=b.power,b.aux_serial_config,b.frame_power,b.card_channel_transport
    if (type(power)is not PowerControl or power.machine is not machine
            or power.phase!='idle' or power.owner is not None or power.pending is not None
            or type(aux)is not AuxSerialConfig or aux.machine is not machine
            or type(frame)is not Source1PowerCommand or frame.machine is not machine
            or type(transport)is not CardChannelTransport or transport.machine is not machine):
        fail('another shared power transaction owns the bus')
    aux._structure()
    if aux.step!=len(OPERATIONS) or aux.owner is not None:
        fail('actual unfinished Aux initializer retains its pulse')
    frame._structure()
    clock=b.frame_clock
    active=(type(clock)is Source1PeriodicClock and clock.machine is machine
            and clock.phase in ('ack-pending','ack-ready') and clock.handler is not None)
    if frame.owns_site(BASE) or active and frame.receipt is not None and frame.receipt['generation']==clock.generation:
        fail('active Source1 command retains its owner')
    try:power.validate_state()
    except ValueError as error:fail(str(error))
    # All peer validation precedes the transport's one atomic accepted store.
    transport.command_pulse(value)
