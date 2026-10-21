"""Controlled native fragments with synthetic outer IRQ/task/queue prerequisites.

The real deadline producer and source0 collector establish an owned timer IRQ.
The packet stores, CCEAAC descriptor publication, allocator, sparse bus copy,
readback, header and strobe execute as separate original-code fragments. This
does not claim the whole VM callback/reset path or DSP execution/completion.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import dsp_mailbox as mailbox_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_deadline18_active import due
from test_ot756_flash_execute import until

WINDOW, HEADER, CONTROL = 0x06003804, 0x06003800, 0x06004000
SOURCE, QUEUE, VM, QUEUE_BASE = 0x03298292, 0x0329B0AC, 0x0329B7EC, 0x0329B0A4
STACK, SIZE, TCB, ENTRY, INTERRUPTED = 0x0314C524, 0x3E8, 0x1EFC, 0x03B476DD, 0x0314C828
TX_SP, READ_SP, BODY_SP, HANDLER_SP = 0x3C270, 0x3C2B0, 0x3C2C8, 0x3C2E8
MEC, COMMANDS, SEQUENCE = 0x03166AEC, 0x03167ACD, 0x03167ACC
PACKET = (0x045D, 4, 0x03BE, 0xB000)
PAYLOAD = bytes.fromhex('5d040400be0300b0')


def box(m): return m.board.dsp_mailbox
def architecture(m): return export_context(m.cpu.save(), m.cpu)


@pytest.mark.parametrize('value', (0, 1, None, 'true', 0.0, []))
def test_mailbox_profile_requires_an_explicit_boolean(value):
    from ot756.profile import OT756Profile
    with pytest.raises(ValueError):
        OT756Profile(virtual_dsp_mailbox=value)


def start(m, pc, sp, lr, registers=()):
    # Explicit entry between separate controlled fragments, never CPU repair
    # during execution or after restoring an actual archive boundary.
    for r, v in ((8, 0x3C2FC), (10, STACK), (13, sp), (14, lr), *registers):
        m.cpu.set_reg(r, v)
    m.cpu.branch(pc | 1)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    m.board.interrupts.depth = 0


def seed(m, *, enabled=True, prepared=False):
    m.profile = replace(m.profile, virtual_dsp_mailbox=enabled)
    if not prepared: due(m)  # Real frame405 program and expiry at407; no forged due dictionary.
    else:
        assert m.board.deadline_timer.due is not None
        assert m.board.source0_timer.kind=='deadline18' and m.board.source0_timer.event==m.board.deadline_timer.due
    # A different ordinary task may be interrupted after the original program.
    # Current1008 ownership is synthetic and installed before source0 FIRST.
    m.write(TCB, bytes(0x40)); m.w32(TCB+0x18, STACK); m.w32(TCB+0x1C, SIZE)
    m.write(STACK, bytes(SIZE)); m.w32(STACK, ENTRY)
    m.write(INTERRUPTED, bytes(0x34)); m.w32(INTERRUPTED, 0x33)
    m.w32(INTERRUPTED+0x30, 0x16394); m.w32(0x3C3F8, INTERRUPTED)
    m.w32(0x2D30, TCB); m.write(0x2D35, b'\1')
    m.board.interrupts.mask |= 3  # Explicit native in-service mask prerequisite.
    m.write(HANDLER_SP, b'\xA5'*16)
    start(m, 0x16BD4, 0x3C2F8, 0x214,
          ((4, 0x11111111), (5, 0x22222222), (7, 0x06002800)))
    until(m, 0x16D0A, budget=30, quantum=1000)
    assert m.board.source0_timer.kind == 'deadline18'
    assert m.board.source0_timer.handler['tcb'] == TCB
    assert m.board.source0_timer.inputs['header'] == 3
    assert m.read(0x03167CC0, 3) == b'\0\xFF\1'  # Original collector cleared it.
    # The caller frames outside each fragment are explicit synthetic ancestry.
    # None of these words is a callback result, event flag or DSP reply.
    m.w32(TX_SP+0xC, 4)
    m.w32(TX_SP+0x24, 0x1C935)
    m.w32(TX_SP+0x54, 0x16D2D)
    m.write(QUEUE_BASE, b'\0\0')
    m.write(QUEUE_BASE+0x64, b'\1')  # Original CCEAAC producer index.
    m.write(QUEUE+4, b'\xA5'*8)  # Poison pointer/count/padding before producer.
    m.write(SOURCE, b'\xA5'*8)
    m.write(SEQUENCE, b'\0'); m.write(COMMANDS, b'\0')
    # Original resource getter and all four packet stores; stop before its
    # unrelated original B61BA4 time call, rather than supplying that return.
    start(m, 0x03CB1BA0, 0x3C298, 0x16D2D)
    until(m, 0x03CB1BB4, budget=20, quantum=1000)
    assert m.read(SOURCE, 8) == PAYLOAD
    # Real native queue publisher; stop at its actual caller return.
    start(m, 0x03CCEAAC, 0x3C2B8, 0x03CB1C0D, ((0, SOURCE),))
    until(m, 0x03CB1C0C, budget=20, quantum=1000)
    assert m.u32(QUEUE+4) == SOURCE and m.read(QUEUE+8, 1) == b'\4'
    assert m.read(QUEUE+9, 3) == b'\xA5'*3
    return m


def allocate(m, count=4, *, boundary=0x1CA36):
    # Only the caller arguments/frame are synthetic. Native B72700 enforces
    # its127-word capacity and writes the destination pointer/counters itself.
    start(m, 0x03CD22B8, TX_SP+8, 0x1CA37,
          ((0, TX_SP+0x10), (1, count), (2, 1), (7, QUEUE)))
    until(m, boundary, budget=20, quantum=1000)
    return m.cpu.reg(0)


def begin_tx(m):
    assert allocate(m) == 0
    assert m.u32(TX_SP+0x10) == WINDOW
    assert (m.read(MEC, 1), m.read(COMMANDS, 1)) == (b'\4', b'\1')
    start(m, 0x03CD22D8, TX_SP+8, 0x1CA53,
          ((0, SOURCE), (1, WINDOW), (2, 4), (4, VM), (5, 4), (6, 1), (7, QUEUE)))


def tx_done(m):
    begin_tx(m)
    until(m, 0x03CD22E4, budget=20, quantum=1000)
    assert box(m).phase == 'staging' and box(m).staged == dict(enumerate(PACKET))


def begin_readback(m):
    start(m, 0x03B72070, BODY_SP, 0x16DB7)


def header_done(m):
    tx_done(m); begin_readback(m)
    until(m, 0x16DB6, budget=20, quantum=1000)
    assert box(m).phase == 'header' and box(m).header == 0x400


def publish(m):
    header_done(m)
    # Continue this fragment's actual returned registers into original strobe.
    until(m, 0x16DC4, budget=20, quantum=1000)
    assert box(m).phase == 'published' and box(m).published == 1


def protected(m):
    return (architecture(m), deepcopy({k:v for k,v in vars(box(m)).items() if k!='machine'}),
        m.board.interrupts.snapshot(), m.read(SOURCE, 8), m.read(QUEUE+4, 5),
        m.read(TX_SP, 0x8C), m.read(MEC, 1), m.read(COMMANDS, 1), m.device_transaction)


def test_original_packet_queue_allocator_copy_readback_header_and_strobe_fragments(controlled_library):
    m = seed(controlled_library)
    publish(m)
    assert box(m).staged == dict(enumerate(PACKET))
    assert (box(m).header, box(m).control, box(m).sequence) == (0x400, 0x101, 1)
    assert box(m).owner is None and box(m).summary()['completed'] == 0
    assert box(m).summary()['replies'] == 0 and box(m).history[-1]['packet'] == PACKET
    assert (m.read(MEC, 1), m.read(COMMANDS, 1), m.read(SEQUENCE, 1)) == (b'\4', b'\1', b'\1')
    assert m.board.deadline_timer.due is not None  # Native final ACK has not run.
    box(m).validate_state()


@pytest.mark.parametrize('fragment,boundary', (('tx', 0x03B5D200),
    ('read', 0x03B5D20C), ('read', 0x03B5D20E),
    ('read', 0x03B720C8), ('read', 0x03B720D4),
    ('read', 0x03B720D6), ('publish', 0x16DC4)))
def test_actual_post_store_read_and_header_archives_resume_replacement_without_repairs(
        controlled_library, tmp_path, fragment, boundary):
    m = seed(controlled_library)
    if fragment == 'tx': begin_tx(m)
    else:
        tx_done(m); begin_readback(m)
    output = m.u32(0x03166E78)
    output_before = m.read(output, 8)
    until(m, boundary, budget=20, quantum=1000)
    if boundary == 0x03B5D20E:
        assert m.cpu.reg(3) == PACKET[0]
        assert m.read(output, 2) == output_before[:2]  # Original STRH not yet run.
    before = protected(m)
    path = tmp_path/'CONTROLLED-native-mailbox.ppst'
    save_state(m, path); restored = load_state(m, path)
    assert restored is not m and protected(restored) == before
    if fragment == 'tx':
        until(restored, 0x03CD22E4, budget=20, quantum=1000)
        begin_readback(restored)
    if boundary != 0x16DC4:
        until(restored, 0x16DC4, budget=20, quantum=1000)
    assert box(restored).published == 1 and box(restored).phase == 'published'
    assert restored.read(output, 8) == PAYLOAD
    assert protected(m) == before


@pytest.mark.parametrize('changed', ('width', 'lease'))
def test_unsafe_bus_request_rejects_before_mutation(controlled_library, changed):
    m = seed(controlled_library); begin_tx(m)
    until(m, 0x03B5D1FE, budget=20, quantum=1000)
    if changed == 'lease': m.device_transaction = (object(), WINDOW, WINDOW+2)
    before = protected(m)
    with pytest.raises(Trap): box(m).write(WINDOW, 1 if changed=='width' else 2, PACKET[0])
    assert protected(m) == before


@pytest.mark.parametrize('changed', ('packet','queue','code'))
def test_bus_store_does_not_reopen_producer_payload_queue_or_function(controlled_library,changed):
    m=seed(controlled_library);begin_tx(m)
    until(m,0x03B5D1FE,budget=20,quantum=1000)
    if changed=='packet':m.write(SOURCE+6,b'\x02\xB0')
    elif changed=='queue':m.w32(QUEUE+4,SOURCE+2)
    else:m.memory.write_code(0x03B4D026,b'\0\0')
    cpu=architecture(m);payload=m.read(SOURCE,8);queue=m.read(QUEUE,12)
    box(m).write(WINDOW,2,0x013A)
    assert box(m).bank[0]==0x013A
    assert (architecture(m),m.read(SOURCE,8),m.read(QUEUE,12))==(cpu,payload,queue)


def test_native_allocator_enforces_127_word_capacity_before_any_mailbox_store(controlled_library):
    m = seed(controlled_library)
    m.write(MEC, bytes((124,)))  # Explicit synthetic already-occupied allocator input.
    # Stop after the allocator's original status store, before its unrelated
    # failure-reporting bridge; no synthetic function return is supplied.
    assert allocate(m, 4, boundary=0x03CD22CA) != 0
    assert m.read(MEC, 1) == bytes((124,)) and m.read(COMMANDS, 1) == b'\0'
    assert box(m).phase == 'idle' and not box(m).staged and box(m).published == 0


def test_no_initial_or_published_incoming_reply_is_invented(controlled_library):
    m = seed(controlled_library)
    assert box(m).read(WINDOW,2)==0  # Explicit virtual reset bank; no RX event.
    assert box(m).rx_generation==0
    publish(m)
    before = protected(m)
    with pytest.raises(Trap): box(m).read(HEADER, 2)
    assert protected(m) == before


def test_disabled_endpoint_cannot_accept_an_original_store(controlled_library):
    m = seed(controlled_library, enabled=False); begin_tx(m)
    until(m, 0x03B5D1FE, budget=20, quantum=1000)
    before = protected(m)
    with pytest.raises(Trap): box(m).write(WINDOW, 2, PACKET[0])
    assert protected(m) == before


def test_publication_releases_old_tx_and_readback_stack_lifetimes(controlled_library, monkeypatch):
    m = seed(controlled_library); publish(m)
    # Ordinary synthetic NOP progress expires the immediate receipt window.
    m.memory.write_code(0x50000, b'\xC0\x46\xC0\x46\xFE\xE7')
    start(m, 0x50000, 0x3C2C8, 0x50005)
    assert m.run(1, quantum=2) == 'budget_exhausted'
    read = m.read
    def bounded(address, size):
        assert not (address < TX_SP+0x58 and TX_SP < address+size), 'retired TX/readback frame read'
        assert not (address < SOURCE+8 and SOURCE < address+size), 'retired source read'
        assert not (address < QUEUE+12 and QUEUE < address+size), 'retired metadata read'
        assert not (address < TCB+0x40 and TCB < address+size), 'retired TCB read'
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', bounded)
        box(m).validate_state()
    assert box(m).summary()['completed'] == box(m).summary()['replies'] == 0


def test_actual_post_store_archive_rejects_forged_bus_receipt(controlled_library,tmp_path):
    m = seed(controlled_library); begin_tx(m)
    until(m, 0x03B5D200, budget=20, quantum=1000)
    assert box(m).receipt['value'] == PACKET[0] and m.cpu.reg(3) == PACKET[0]
    box(m).receipt['value'] ^= 1
    before = protected(m)
    with pytest.raises(ValueError): box(m).validate_state()
    path = tmp_path/'CONTROLLED-invalid-mailbox-post-store.ppst'
    save_state(m, path)
    with pytest.raises(ValueError): load_state(m, path)
    assert protected(m) == before


def test_post_store_cpu_register_changes_do_not_invalidate_hardware_storage(controlled_library,tmp_path):
    m=seed(controlled_library);begin_tx(m)
    until(m,0x03B5D200,budget=20,quantum=1000)
    m.cpu.set_reg(3,PACKET[0]^1)
    box(m).validate_state()
    path=tmp_path/'CONTROLLED-hardware-independent-register.ppst';save_state(m,path)
    restored=load_state(m,path)
    assert restored.cpu.reg(3)==PACKET[0]^1 and box(restored).bank[0]==PACKET[0]


def test_incompatible_mailbox_policy_rejects_before_archive_replacement(controlled_library, tmp_path, monkeypatch):
    m = seed(controlled_library)
    path = tmp_path/'CONTROLLED-other-mailbox-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(mailbox_module, 'POLICY', 'CONTROLLED-incompatible-mailbox-policy')
        save_state(m, path)
    before = protected(m)
    def forbidden(*args, **kwargs): pytest.fail('incompatible mailbox policy reached constructor')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(m, path)
    assert protected(m) == before
