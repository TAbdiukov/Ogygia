"""General stored channel halfwords; physical channel identity is unknown.

The current bank is separate from the original initializer's historical
snapshot. Generic accesses never initialize it, complete work, or signal IRQs.
An actual active initializer read/store pair remains exclusively owned.
PIN joins current storage only after that initializer retires; its native
shutdown store does not rewrite the historical initializer receipt.
"""
BASE,CC,C8=0x060068C0,0x060068CC,0x060068C8
PIN=0x060080C4
PARAMETER_REGISTERS=frozenset((CC,C8))
C0,C4,D0=BASE,BASE+4,BASE+0x10
LATE_REGISTERS=frozenset((C0,C4,D0))
REGISTERS=PARAMETER_REGISTERS|LATE_REGISTERS|{PIN}
# address, helper entry, original LDRH, original STRH, consumed-bit operation
LATE_HELPERS=((C0,0x03B2BC36,0x03B2BC38,0x03B2BC3E,"clear100"),
              (C4,0x03B2BC4A,0x03B2BC4C,0x03B2BC56,"low2"),
              (D0,0x03B2BC60,0x03B2BC64,0x03B2BC70,"low3"),
              (C0,0x03B2BC76,0x03B2BC78,0x03B2BC82,"low8"),
              (C0,0x03B2BDE2,0x03B2BDE4,0x03B2BDEE,"set100"))
LATE_CODE=((0x03B2BC36,0x52),(0x03B2BDE2,0x16),(0x03B2BFC8,0x10),
           (0x03B8490C,0x10),(0x03B3D6A0,0x44))
READ_CC,WRITE_CC,READ_C8,WRITE_C8=0x03B2BD44,0x03B2BD54,0x03B2BD5A,0x03B2BD6C
SITES=frozenset((READ_CC,WRITE_CC,READ_C8,WRITE_C8))
STACK,SIZE,ENTRY,TCB,LR=0x0314BC28,0x640,0x03B3D6A1,0x1F7C,0x03B27E1D
CODE=((0x03B2BD40,0x32),(0x03B2BFC8,0x18),(0x03B27DBE,0x6A),
      (0x03B27E28,0x112),(0x03B8490C,0x10),(0x03B3D6A0,0x44))


def validate_configuration(machine):
    from .channel_config import ChannelConfig
    board=getattr(machine,'board',None);channel=getattr(board,'channel_config',None)
    config=getattr(board,'configuration',None)
    if (type(channel) is not ChannelConfig or channel.machine is not machine
            or type(channel.configuration) is not dict or type(config) is not dict
            or config is channel.configuration
            or any(type(config[a]) is not int or not 0<=config[a]<=0xFFFF
                   for a in REGISTERS if a in config)
            or PIN in config and (channel.step!=9 or channel.owner is not None or channel.pending is not None)):
        raise ValueError('Invalid OT756 stored channel halfwords')


def _initializer_owns(machine,address):
    """Choose a protocol owner before admission, never after a failed guard."""
    if address not in LATE_REGISTERS and address!=PIN:return False
    from .channel_config import ChannelConfig
    channel=getattr(getattr(machine,'board',None),'channel_config',None)
    if type(channel) is not ChannelConfig or channel.machine is not machine:return False
    # Native shutdown reads PIN7 then stores3. The initializer's historical
    # PIN7 receipt stays unchanged; earlier PIN accesses remain exclusive.
    if address==PIN:return channel.step!=9 or channel.owner is not None or channel.pending is not None
    if channel.owner is not None or channel.pending is not None:return True
    # The recognized first native read creates the real initializer receipt.
    # Other callers of that same leaf remain ordinary register accesses.
    return (channel.step==0 and machine.cpu.reg(15)==0x03B2BC78
            and machine.cpu.reg(14)==0x03B2BCA7)


def owns_site(machine,address):
    return type(address) is int and address in REGISTERS and not _initializer_owns(machine,address)


def _source(machine,address,width,*,write=False,value=None):
    from phoneemu.errors import Trap
    from .board import Board
    from .channel_config import ChannelConfig
    from .rom_library import RomLibrary
    m=machine;b=getattr(m,'board',None)
    channel=getattr(b,'channel_config',None);lib=getattr(m,'rom_library',None)
    def fail(reason):raise Trap(f'OT756 channel storage: {reason}; {m.context()}')
    if (type(address) is not int or address not in REGISTERS or type(width) is not int or width!=2
            or write and (type(value) is not int or not 0<=value<=0xFFFF)
            or type(b) is not Board or b.machine is not m
            or type(channel) is not ChannelConfig or channel.machine is not m
            or type(lib) is not RomLibrary or lib.machine is not m or m.pending is not None):
        fail('known halfword, typed backing, and no unfinished assist')
    lease=m.device_transaction
    if lease is not None and (not write or type(lease) is not tuple or len(lease)!=3
            or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
            or lease[1:]!=(address,address+2)):
        fail('conflicting device transaction')
    if _initializer_owns(m,address):fail('active native initializer owns this register')
    try:
        validate_configuration(m)
        if address in LATE_REGISTERS or address==PIN:channel.validate_state()
    except ValueError as error:fail(str(error))
    lib._image()
    return b.configuration


def read(machine,address,width):
    config=_source(machine,address,width)
    return config.get(address,machine.board.channel_config.configuration.get(address,0))


def write(machine,address,width,value):
    config=_source(machine,address,width,write=True,value=value)
    config[address]=value
