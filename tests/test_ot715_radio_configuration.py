"""Original populated configuration producers in an isolated ABI fixture."""
import json
from types import SimpleNamespace

import pytest

from ot715.dsp_boot_stream import RADIO_AFTER_WAKE
from phoneemu.errors import Trap
from test_ot715_radio_transport import (native_transport,queue_header,publish,native_blocks,
    prepare_final_callback,queue_parameters,original_interval)  # noqa: F401
from test_ot715_radio_resources import radio  # noqa: F401
from test_ot715_factory_resources import abi,firmware  # noqa: F401


def completed_calibration(m,g,r,box):
    queue_header(m,r)
    publish(m,g,r,box)
    box.advance(2)
    native_blocks(m,r)
    for index in (0,1):
        m.write(0x0309813C,bytes(0x88))
        m.write(0x030981A0,b'\1')
        m.write(0x0309861C,b'\1')
        m.call(0x03CDB76C,r.blocks[index])
        packet=r.BLOCK_PACKETS[index]
        m.cpu.branch(0x130C7)
        m.cpu.set_reg(6,0x0309813C)
        m.cpu.set_reg(1,len(packet))
        r.observe_queue(m.uc,0x130C6,4,None)
        publish(m,g,r,box,packet)
        box.advance(2)
    prepare_final_callback(m,r)
    queue_parameters(m,r)
    publish(m,g,r,box,r.PARAMETER_PACKET)
    box.advance(2)


def prepare_configuration(m,g,r,box):
    from test_ot715_radio_resources import native_getter
    completed_calibration(m,g,r,box)
    native_getter(m,0x2117)
    native_getter(m,0x2009)
    g.sound_endpoint=SimpleNamespace(started=False)
    box.activation_batch=RADIO_AFTER_WAKE
    box.activation_completions=1
    # Explicit fixture destination/status, not an allocator or boot claim.
    m.w32(0x03094808,0x03019000)
    m.cpu.branch(0x03CC0395)
    m.cpu.set_reg(0,0)
    r.observe_configuration_buffer(m.uc,0x03CC0394,2,None)
    m.call(0x142EA,0x31,2,0xFC)
    m.write(0x0309813C,bytes(0x88))
    m.write(0x030981A0,b'\1')
    m.write(0x0309861C,b'\1')
    m.write(0x03093E00,b'\1')
    m.write(0x03094804,b'\0')
    m.write(0x03094F9C,b'\0')
    m.write(0x03093965,b'\2')
    m.w32(0x03093968,0x03CC02E3)
    m.write(0x03093E78,b'\0\0')
    frame=(8,0x03093964,0,0x03093E00,0x03098624,0x03CB4375)
    m.write(0x00100F00,b''.join(w.to_bytes(4,'little') for w in frame))
    for reg,value in ((4,0x03094850),(5,0x03093E7C),(6,0x03093E78),(7,0x03094804),(14,0x03CC0347)):
        m.cpu.set_reg(reg,value)


def queue_configuration(m,r):
    original_interval(m,0x137EE,0x1381A)
    assert m.read(r.CONFIGURATION_SOURCE,4)==b'\x31\2\0\0'
    # Execute the original callback-ring publication, then the paired original
    # caller/thunk/template producer; no response or callback is invoked by HLE.
    original_interval(m,0x03CC0346,0x03CC0364)
    original_interval(m,0x03CC0382,0x16158)
    assert m.read(0x0309813C,2)==b'\2\2'
    m.cpu.branch(0x130C7)
    m.cpu.set_reg(6,0x0309813C)
    m.cpu.set_reg(1,2)
    r.observe_queue(m.uc,0x130C6,4,None)


def test_original_configuration_and_direct_empty_template_are_two_commands_without_rx(native_transport):
    m,g,r,box=native_transport
    prepare_configuration(m,g,r,box)
    queue_configuration(m,r)
    assert r.pending[1]==((r.CONFIGURATION_SOURCE,2),(r._field(9,0x20),0))
    assert r.configuration_buffer==(1,0x03019000,1238)
    assert json.loads(json.dumps(r.snapshot()))['configuration'][3] == r.configuration[3].hex()
    publish(m,g,r,box,r.CONFIGURATION_PACKET)
    r.validate_state()
    before=m.cpu.snapshot(),m.read(0x03000000,0x100000)
    box.advance(2)
    assert r.completed==5 and r.configuration_reservations==1
    assert box.replies==box.acknowledgements==0
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x100000))
    with pytest.raises(Trap,match='already reserved'):
        m.cpu.set_reg(6,0x0309813C)
        m.cpu.set_reg(1,2)
        r.observe_queue(m.uc,0x130C6,4,None)


@pytest.mark.parametrize('mutation',['flag','field','template','caller','buffer','branch','code'])
def test_configuration_cannot_authorize_nonzero_fields_flags_or_other_owner(native_transport,mutation):
    m,g,r,box=native_transport
    prepare_configuration(m,g,r,box)
    if mutation=='flag': m.write(0x03094804,b'\1')
    elif mutation=='field': m.w32(0x03098630,m.u32(0x03098630)+1)
    elif mutation=='template': m.w32(0x030959D8,m.u32(0x030959D8)+1)
    elif mutation=='caller': m.cpu.set_reg(14,0x03CC0349)
    elif mutation=='buffer': m.w32(0x03094808,0x03019004)
    elif mutation=='branch': m.write(0x03093965,b'\x29')
    else: m.write(0x13814,b'\0\0')
    with pytest.raises(Trap): queue_configuration(m,r)
    assert r.configuration_reservations==0 and r.reserved==4


@pytest.mark.parametrize('mutation',['buffer-size','paired','token-owner','history-bool','frame','repeat'])
def test_saved_configuration_reservation_is_typed_and_one_use(native_transport,mutation):
    m,g,r,box=native_transport
    prepare_configuration(m,g,r,box)
    queue_configuration(m,r)
    publish(m,g,r,box,r.CONFIGURATION_PACKET)
    if mutation=='buffer-size': r.configuration_buffer=(1,0x03019000,1236)
    elif mutation=='paired': r.configuration_paired=False
    elif mutation=='token-owner': r.configuration=(1,(20,21,22),*r.configuration[2:])
    elif mutation=='history-bool': r.history_start=False
    elif mutation=='frame': r.configuration=(1,r.owners,r.configuration[2],bytes(24),r.configuration[4])
    else: r.configuration_reservations=0
    with pytest.raises((Trap,ValueError)): r.validate_state()


def test_reserved_configuration_retains_sources_after_native_resource_retirement(native_transport):
    m,g,r,box=native_transport
    prepare_configuration(m,g,r,box)
    queue_configuration(m,r)
    publish(m,g,r,box,r.CONFIGURATION_PACKET)
    assert m.call(0x16F66)==0
    m.w32(0x03094808,0)
    m.w32(0x03098630,0)
    m.w32(0x030959D8,0)
    m.write(r.CONFIGURATION_SOURCE,b'xxxx')
    r.validate_state()
    box.advance(2)
    assert r.completed==5 and box.replies==0
