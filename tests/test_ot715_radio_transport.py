"""Original RF copy/queue ABI plus bounded offline TX; no whole-phone claim."""
from types import SimpleNamespace

import pytest

from ot715.dsp_mailbox import DspMailbox
from ot715.radio_resources import RadioTransportGuard
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_radio_resources import radio, native_getter  # noqa: F401
from test_ot715_factory_resources import abi, firmware  # noqa: F401


class BoundGuard:
    def __init__(self, machine):
        self.machine, self.transmitted_words = machine, {}
        self.radio_transport = RadioTransportGuard(machine,self)
    def __call__(self, packet):
        return self.radio_transport.validate(packet,self.transmitted_words)
    def staged(self, packet):
        self.radio_transport.submitted(packet,self.transmitted_words)
    def completed(self, packet):
        self.radio_transport.finish(packet)
        self.transmitted_words.clear()
    def word_staged(self,address,value):
        index=(address-DspMailbox.WINDOW)//4
        if index==0: self.transmitted_words.clear()
        self.transmitted_words[index]=(self.machine.cpu.reg(1)-2,value)


@pytest.fixture
def native_transport(radio):
    m=radio
    for start,end in ((0,0x16000),(0x18000,0x2F000),(0x31000,0x60000)):
        m.memory.map(MemoryRegion(start,end-start,'original RF copied fixture','rwx',0))
    m.write(0,m.firmware.data[0x507188:0x567188])
    m.write(0x030E336C,m.firmware.data[0x53DF3C:0x53DF54])
    m.frame_timer=SimpleNamespace(service_snapshot_open=True,refresh_command_ready=lambda:None)
    guard=BoundGuard(m)
    box=DspMailbox(offline=True,guard=guard)
    m.dsp_mailbox=box
    endpoint=guard.radio_transport
    # Native getter wrappers/cache writes and unmodified halfword copy execute.
    # The fixture supplies destinations, not an RF allocator/boot claim.
    for identifier in (0x2100,0x2104,0x2108,0x2102,0x2106,0x211B,0x211C):
        native_getter(m,identifier)
    for i,slot in enumerate(endpoint.COPY_SLOTS):
        dest=0x03010000+0x20*i
        m.w32(slot,dest)
        assert m.call(0x2F338,dest,m.u32(endpoint.SOURCE_SLOTS[i]),1)==0
        assert m.read(dest,2)==b'\0\1'
    m.cpu.branch(0x03CB921B)
    for reg,value in ((0,0),(1,0x0309866C),(4,0x03093F44),(5,0x03093D68),(6,1),(7,1)):
        m.cpu.set_reg(reg,value)
    m.w32(m.cpu.reg(13)+8,1)
    endpoint.observe_copies(m.uc,0x03CB921A,2,None)
    yield m,guard,endpoint,box
    endpoint.close()
    endpoint.close()


def queue_header(m,endpoint):
    m.write(0x0309813C,bytes(0x88))
    m.write(0x0309813C,b'\1\1')
    m.w32(0x03098140,0x03097922)
    m.write(0x03098144,b'\1')
    m.write(0x030981A0,b'\1')
    m.write(0x03097922,b'\x3a\1')
    m.call(0x14B10,endpoint.copies[0])
    assert m.read(0x0309813C,2)==b'\4\2'
    m.cpu.branch(0x130C7)
    m.cpu.set_reg(6,0x0309813C)
    m.cpu.set_reg(1,2)
    endpoint.observe_queue(m.uc,0x130C6,4,None)


def publish(m,guard,endpoint,box,packet=None):
    packet=endpoint.PACKET if packet is None else packet
    entries=endpoint.pending[1]
    sources=endpoint._sources(entries,packet)
    for index,(source,word) in sources.items():
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*index,2,word)
    m.cpu.branch(0x6023)
    m.cpu.set_reg(13,0x00100F00)
    m.cpu.set_reg(5,len(packet))
    m.cpu.set_reg(6,len(packet)*2)
    m.w32(m.cpu.reg(13)+20,0x63B5)
    box.write(box.HEADER,2,len(packet)<<8|box.sequence)
    m.cpu.branch(0x63C3)
    box.write(box.CONTROL,2,0x100|endpoint.command_count(packet))


def test_original_header_copy_queue_and_delayed_tx_preserve_native_state(native_transport):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    assert endpoint.pending[1]==((0x03097922,1),(m.u32(0x03093F70),0),
                                 (m.u32(0x03093F74),0),(endpoint.copies[0],1))
    publish(m,guard,endpoint,box)
    before=m.cpu.snapshot(),m.read(0x03000000,0x100000)
    endpoint.validate_state()
    box.advance(1)
    assert endpoint.completed==0
    box.advance(1)
    assert box.completed==endpoint.completed==endpoint.reserved==1
    assert box.reply is None and box.replies==box.acknowledgements==0 and box.control==0
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x100000))
    endpoint.validate_state()


@pytest.mark.parametrize('mutation',['source','count','order','reference','base','index','code','context'])
def test_unknown_publication_or_mutated_native_owner_stays_blocked(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    if mutation in ('source','count','order'):
        generation,entries,packet,cursor,owners=endpoint.pending
        entries=list(entries)
        if mutation=='source': entries[-1]=(entries[-1][0]+4,1)
        if mutation=='count': entries[-1]=(entries[-1][0],0)
        if mutation=='order': entries[1],entries[2]=entries[2],entries[1]
        endpoint.pending=(generation,tuple(entries),packet,cursor,owners)
    elif mutation in ('reference','base','index'):
        owner=0x0308432C+16*endpoint.owners[1]
        m.write(owner+{'reference':12,'base':4,'index':8}[mutation],b'\0')
    elif mutation=='code': m.write(0x14B34,b'\0\0')
    else: m.frame_timer.service_snapshot_open=False
    with pytest.raises(Trap): publish(m,guard,endpoint,box)
    assert endpoint.reserved==box.published==0


@pytest.mark.parametrize('mutation',['entries','source','counter','copies','generation','joint-pending','bool-packet'])
def test_saved_reservation_cannot_replace_descriptor_source_or_generation(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    publish(m,guard,endpoint,box)
    pending,packet=endpoint.inflight
    if mutation=='entries': endpoint.inflight=((pending[0],(pending[1][0],)*4,packet,pending[3],pending[4]),packet)
    elif mutation=='source': guard.transmitted_words[1]=(endpoint.copies[1],0x0100)
    elif mutation=='counter': endpoint.reserved=True
    elif mutation=='copies': endpoint.copies=(True,endpoint.copies[1],endpoint.copies[2])
    elif mutation=='generation': endpoint.inflight=((True,pending[1],packet,pending[3],pending[4]),packet)
    elif mutation=='joint-pending': endpoint.pending=pending
    else:
        changed=(0x013A,True)
        endpoint.inflight=(pending,changed)
        box.active=changed
    with pytest.raises((Trap,ValueError)): endpoint.validate_state()


def test_zero_counter_cannot_hide_changed_rf_copied_code(native_transport):
    m,guard,endpoint,box=native_transport
    resources=m.factory_fallback.radio_resources
    resources.reads=0
    m.write(0x16F2E,b'\0\0')
    with pytest.raises(Trap,match='copied resource wrapper'):
        resources.validate_state()


def test_retired_idle_pins_do_not_require_released_resource_owners(native_transport):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    publish(m,guard,endpoint,box)
    box.advance(2)
    assert m.call(0x16F66)==0
    m.write(endpoint.copies[0],b'xx')
    endpoint.validate_state()


def test_reserved_transport_and_saved_audit_survive_native_source_retirement(native_transport):
    m,guard,endpoint,box=native_transport
    queue_header(m,endpoint)
    publish(m,guard,endpoint,box)
    assert m.call(0x16F66)==0
    for p in endpoint.copies: m.write(p,b'xx')
    for p in endpoint.COPY_SLOTS: m.w32(p,0)
    endpoint.validate_state()
    assert endpoint.validate(endpoint.PACKET,{}) is True
    box.advance(2)
    assert box.replies==box.acknowledgements==0 and endpoint.completed==1


def original_interval(m,entry,stop):
    def reached(uc,address,size,data):
        m.pending=('stop','original RF interval')
        uc.emu_stop()
    hook=m._code_hook(reached,stop)
    try:
        m.cpu.set_reg(13,0x00100F00)
        m.cpu.branch(entry|1)
        assert m.run(1,quantum=10000)=='original RF interval'
    finally: m.uc.hook_del(hook)


def native_blocks(m,endpoint):
    # Only allocation destinations are fixture data. Original CC88A4 copy
    # intervals produce each header/index and copy exact bounded source halves.
    for i,slot in enumerate(endpoint.BLOCK_SLOTS): m.w32(slot,0x03011000+0x100*i)
    m.cpu.set_reg(5,0x030959BC)
    m.cpu.set_reg(6,0)
    original_interval(m,0x03CC88C0,0x03CC88E8)
    original_interval(m,0x03CC8900,0x03CC892C)
    assert endpoint.blocks==tuple(m.u32(p) for p in endpoint.BLOCK_SLOTS)


@pytest.mark.parametrize('index',range(4))
def test_original_rf_blocks_copy_bounds_and_nonzero_queue_cursor(native_transport,index):
    m,guard,endpoint,box=native_transport
    native_blocks(m,endpoint)
    m.write(0x0309813C,bytes(0x88))
    m.write(0x030981A0,b'\1')
    m.write(0x0309861C,b'\1')
    m.write(0x03093E00,b'\1')  # Original131BC selects this active native queue.
    m.call(0x03CDB76C,endpoint.blocks[index])
    packet=endpoint.BLOCK_PACKETS[index]
    assert m.read(0x0309813C,2)==bytes((1,len(packet)))
    m.cpu.branch(0x130C7)
    m.cpu.set_reg(6,0x0309813C)
    m.cpu.set_reg(1,len(packet))
    endpoint.observe_queue(m.uc,0x130C6,4,None)
    assert endpoint.pending[3]==1
    assert endpoint.pending[1]==((endpoint.blocks[index],len(packet)),)
    publish(m,guard,endpoint,box,packet)
    endpoint.validate_state()
    box.advance(2)
    assert endpoint.completed==1 and box.replies==0


@pytest.mark.parametrize('mutation',['packet','staged','transmitted','cursor'])
def test_equal_valued_bool_or_impossible_saved_cursor_cannot_authorize_block(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    native_blocks(m,endpoint)
    packet=endpoint.BLOCK_PACKETS[0]
    endpoint.pending=(1,((endpoint.blocks[0],90),),packet,1,endpoint.owners)
    publish(m,guard,endpoint,box,packet)
    if mutation=='packet':
        changed=(0x5A5A,False)+packet[2:]
        pending,old=endpoint.inflight
        endpoint.inflight=(pending,changed)
        box.active=changed
    elif mutation=='staged': box.staged[1]=False
    elif mutation=='transmitted': guard.transmitted_words[1]=(endpoint.blocks[0]+2,False)
    else:
        pending,packet=endpoint.inflight
        endpoint.inflight=((pending[0],pending[1],packet,13,pending[4]),packet)
    with pytest.raises((Trap,ValueError)): endpoint.validate_state()


def test_reset_derived_reserved_rf_archive_keeps_deadline_after_source_reuse(firmware,tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from ot715.state import dispose
    from phoneemu.savestates import save_state,load_state
    m=OT715Machine(firmware,native_hooks='auto',output_dir=tmp_path/'native',
                  profile=OT715Profile(sim_inserted=True))
    restored=None
    def staged(uc,address,size,data):
        if m.dsp_mailbox.packet==RadioTransportGuard.PACKET:
            m.pending=('stop','native RF header reserved')
            uc.emu_stop()
    hook=m._code_hook(staged,0x63C2)
    try:
        assert m.run(5000,quantum=1000)=='native RF header reserved'
        endpoint=m.dsp_mailbox.guard.radio_transport
        assert endpoint.reserved==1 and endpoint.completed==0
        # The committed header owns copied mailbox words. Emulate subsequent
        # native source retirement in fixture RAM, without changing TX words,
        # original instructions, resource fields or a guest completion flag.
        for p in endpoint.copies: m.write(p,b'xx')
        for p in endpoint.COPY_SLOTS: m.w32(p,0)
        for h in endpoint.owners: m.write(0x0308432C+16*h,bytes(16))
        path=tmp_path/'native-reserved-source-reused.ppst'
        save_state(m,path)
        restored=load_state(m,path)
        box=restored.dsp_mailbox
        assert box.packet==endpoint.PACKET and box.active is None and box.due is None
        restored.cpu.branch(0x63C3)
        box.write(box.CONTROL,2,0x104)
        due=box.due
        reply_counts=(box.replies,box.acknowledgements)
        assert due-box.ticks==box.reply_ticks
        before=restored.cpu.snapshot(),restored.read(0x03000000,0x200000)
        box.advance(box.reply_ticks-1)
        assert box.guard.radio_transport.completed==0
        box.advance(1)
        assert box.guard.radio_transport.completed==1
        assert (box.replies,box.acknowledgements)==reply_counts
        assert before==(restored.cpu.snapshot(),restored.read(0x03000000,0x200000))
    finally:
        m.uc.hook_del(hook)
        if restored is not None: dispose(restored)
        dispose(m)


def test_equal_valued_bool_rf_packet_cannot_hide_without_reservation(native_transport):
    m,guard,endpoint,box=native_transport
    packet=endpoint.BLOCK_PACKETS[0]
    box.active=(0x5A5A,False)+packet[2:]
    with pytest.raises(ValueError): endpoint.validate_state()


def prepare_final_callback(m,endpoint):
    native_blocks(m,endpoint)
    native_getter(m,0x2008)
    # The isolated fixture supplies the outer callback frame/globals; original
    # template initialization and the complete 16558 packer execute unchanged.
    original_interval(m,0x146A6,0x146B2)
    m.write(0x0309813C,bytes(0x88))
    m.write(0x030981A0,b'\1')
    m.write(0x0309861C,b'\1')
    m.write(0x03093E00,b'\1')
    for p,v in zip((0x030959E1,0x030959DE,0x030959DD,0x030959DC),endpoint.PARAMETER_INPUTS):
        m.write(p,bytes((v,)))
    m.write(0x0309396C,b''.join(p.to_bytes(4,'little') for p in endpoint.CALLBACKS))
    m.write(0x03093994,b'\5\1')
    for r,v in ((4,0x03093994),(5,0x03093995),(6,0x03093DAC),(7,0x03093DA8),(14,0x03CC8A15)):
        m.cpu.set_reg(r,v)
    m.w32(0x00100F04,0x03CB8CF9)


def queue_parameters(m,endpoint):
    original_interval(m,0x16558,0x1658E)
    assert m.read(endpoint.PARAMETER_SOURCE,4)==b'\xfe\2\x11\x0a'
    assert m.read(0x0309813C,2)==b'\1\2'
    m.cpu.branch(0x130C7)
    m.cpu.set_reg(6,0x0309813C)
    m.cpu.set_reg(1,2)
    endpoint.observe_queue(m.uc,0x130C6,4,None)


def test_original_fe_packer_final_callback_and_tx_need_no_dsp_receive(native_transport):
    m,guard,endpoint,box=native_transport
    prepare_final_callback(m,endpoint)
    queue_parameters(m,endpoint)
    assert endpoint.pending[1]==((endpoint.PARAMETER_SOURCE,2),)
    assert endpoint.parameters==(1,endpoint.owners,endpoint.PARAMETER_INPUTS)
    publish(m,guard,endpoint,box,endpoint.PARAMETER_PACKET)
    before=m.cpu.snapshot(),m.read(0x03000000,0x100000)
    endpoint.validate_state()
    box.advance(2)
    assert endpoint.completed==1 and endpoint.parameter_reservations==1
    assert box.replies==box.acknowledgements==0
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x100000))
    with pytest.raises(Trap,match='already reserved'):
        m.cpu.set_reg(6,0x0309813C)
        m.cpu.set_reg(1,2)
        endpoint.observe_queue(m.uc,0x130C6,4,None)


@pytest.mark.parametrize('mutation',['callback','index','count','caller','outer-caller','2008','input','code'])
def test_fe_cannot_borrow_an_unproved_native_branch_or_callback(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    prepare_final_callback(m,endpoint)
    if mutation=='callback': m.w32(0x0309396C+20,0x03CC898D)
    elif mutation=='index': m.write(0x03093994,b'\4')
    elif mutation=='count': m.write(0x03093995,b'\2')
    elif mutation=='caller': m.cpu.set_reg(14,0x03CC8A17)
    elif mutation=='outer-caller': m.w32(0x00100F04,0x03CB8CFB)
    elif mutation=='2008': m.w32(0x03097720,m.u32(0x03097720)+1)
    elif mutation=='input': m.write(0x030959E1,b'\2')
    else: m.write(0x16570,b'\0\0')
    with pytest.raises(Trap): queue_parameters(m,endpoint)
    assert endpoint.reserved==box.published==0


@pytest.mark.parametrize('mutation',['token-type','owners','token-generation','repeat','cursor','sources'])
def test_saved_fe_reservation_is_typed_and_bound_to_its_original_sources(native_transport,mutation):
    m,guard,endpoint,box=native_transport
    prepare_final_callback(m,endpoint)
    queue_parameters(m,endpoint)
    publish(m,guard,endpoint,box,endpoint.PARAMETER_PACKET)
    if mutation=='token-type': endpoint.parameters=(1,endpoint.owners,(True,2,1,1))
    elif mutation=='owners': endpoint.owners=(20,21,22)
    elif mutation=='token-generation': endpoint.parameters=(2,endpoint.owners,endpoint.PARAMETER_INPUTS)
    elif mutation=='repeat': endpoint.parameter_reservations=0
    elif mutation=='cursor':
        pending,packet=endpoint.inflight
        endpoint.inflight=((pending[0],pending[1],packet,13,pending[4]),packet)
    else: guard.transmitted_words[1]=(endpoint.PARAMETER_SOURCE,0x0A11)
    with pytest.raises((Trap,ValueError)): endpoint.validate_state()


def test_reserved_fe_saved_proof_survives_original_source_and_owner_retirement(native_transport):
    m,guard,endpoint,box=native_transport
    prepare_final_callback(m,endpoint)
    queue_parameters(m,endpoint)
    publish(m,guard,endpoint,box,endpoint.PARAMETER_PACKET)
    assert m.call(0x16F66)==0
    m.write(endpoint.PARAMETER_SOURCE,b'xxxx')
    m.write(0x030959DC,b'xxxxxx')
    endpoint.validate_state()
    box.advance(2)
    assert endpoint.completed==1 and box.replies==0
