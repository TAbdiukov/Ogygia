"""Stored PIN81C mode; this register is not a card-presence input."""
from phoneemu.errors import Trap

POLICY='ot756-general-card-pin81c-storage-v2'
ADDRESS=0x0600081C

def owns_site(machine,address):
    from .card_channel_config import aux_owns
    return type(address)is int and address==ADDRESS and not aux_owns(machine,address)

def _source(machine,address,width,*,write=False,value=None):
    from .board import Board
    from .rom_library import RomLibrary
    from .aux_serial_config import AuxSerialConfig,OPERATIONS
    b=getattr(machine,'board',None);lib=getattr(machine,'rom_library',None)
    def fail(why):raise Trap('OT756 card pin-mode storage: '+why)
    if (type(b)is not Board or b.machine is not machine or type(lib)is not RomLibrary
            or lib.machine is not machine or type(address)is not int or address!=ADDRESS
            or type(width)is not int or width!=2 or machine.pending is not None
            or write and (type(value)is not int or not 0<=value<=65535)):
        fail('typed halfword storage and idle assist required')
    lease=machine.device_transaction
    if lease is not None and (not write or type(lease)is not tuple or len(lease)!=3
            or lease[0]is not b or type(lease[1])is not int or type(lease[2])is not int
            or lease[1:]!=(ADDRESS,ADDRESS+2)):
        fail('foreign bus transaction')
    aux=b.aux_serial_config
    if type(aux)is not AuxSerialConfig or aux.machine is not machine:
        fail('foreign initializer')
    aux._structure()
    if aux.step!=len(OPERATIONS) or aux.owner is not None:
        fail('unfinished Aux initializer retains this register')
    lib._image()
    if type(b.configuration)is not dict:fail('invalid current storage')
    current=b.configuration.get(ADDRESS,aux.configuration[ADDRESS])
    if type(current)is not int or not 0<=current<=65535:fail('invalid stored halfword')
    return current

def read(machine,address,width):return _source(machine,address,width)

def write(machine,address,width,value):
    _source(machine,address,width,write=True,value=value)
    machine.board.configuration[ADDRESS]=value
