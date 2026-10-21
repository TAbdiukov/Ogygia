"""Known-reply policy and generic RX register tests, not native boot proof.

Register publications below are explicit host-entered unit inputs. Selected
receive tests reuse the original IRQ prefix and stop before the first CONTROL
read; only then do they exercise a different CPU context without running it.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.dsp_mailbox_rx import request_from_publication
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox_rx import prefix,receive,complete,architecture,protected,HEADER,WINDOW,CONTROL,STATUS


def publication(packet=(0x027C,0xFF06),*,number=17,wire=0xA9,commands=1):
    return dict(publication=number,header=len(packet)<<8|wire,control=0x100|commands,
                packet=packet,published_ticks=10,published_epoch=3,format='bus-v4')


@pytest.mark.parametrize('packet,commands,index',(
    ((0x027C,0xFF06),1,0),
    ((0x012B,0x027C,0xFF06),2,1),
    ((0x013A,0x027C,0xFF06,0x035E,0x1234,0xABCD),3,1)))
def test_known_request_uses_command_boundaries_not_publication_or_ready_generation(packet,commands,index):
    record=publication(packet,commands=commands);before=deepcopy(record)
    proof=request_from_publication(record)
    assert proof['publication']==17 and proof['command_index']==index
    assert proof['packet']==packet and proof is not record and record==before


@pytest.mark.parametrize('packet,commands',(
    ((0x013A,),1),((0x035E,0x0300,0x00D0),1),((0x027C,0xFF07),1),
    ((0x017C,),1),((0x027C,),1),((0x007C,0xFF06),1),
    ((0x045D,0x027C,0xFF06,0),1),((0x027C,0xFF06,0x027C,0xFF06),2),
    ((0x027C,0xFF06),2)))
def test_other_or_ambiguous_semantics_do_not_invent_an_A8_reply(packet,commands):
    assert request_from_publication(publication(packet,commands=commands)) is None


@pytest.mark.parametrize('field,value',(('publication',True),('publication',0),('header',False),
    ('packet',[0x027C,0xFF06]),('packet',(0x027C,False)),('packet',(0x027C,0x10000)),
    ('published_ticks',False),('published_epoch',11),('format','foreign')))
def test_request_proof_requires_typed_publication_scalars(field,value):
    record=publication();record[field]=value
    with pytest.raises(ValueError):request_from_publication(record)


@pytest.mark.parametrize('control',(0x101,0x201,0x8101,0x10101))
def test_known_reply_control_requires_exact_high_byte_01(control):
    record=publication();record['control']=control
    if control>0xFFFF:
        with pytest.raises(ValueError):request_from_publication(record)
    else:assert (request_from_publication(record) is not None)==(control==0x101)


def test_legacy_publication_projection_is_explicit_and_does_not_change_record():
    record=publication((0x012B,0x027C,0xFF06),number=2,wire=1,commands=2)
    del record['publication'];del record['format'];before=deepcopy(record)
    proof=request_from_publication(record,publication=2,format='legacy-v3')
    assert proof['format']=='legacy-v3' and proof['publication']==2 and record==before


def publish(m,packet,wire=0,commands=1):
    # These are bus inputs, not executed producers or a DSP result.
    m.profile=replace(m.profile,virtual_dsp_mailbox=True)
    for index,word in enumerate(packet):m.board.write(WINDOW+4*index,2,word)
    m.board.write(HEADER,2,len(packet)<<8|wire);m.board.write(CONTROL,2,0x100|commands)


def test_request_identity_survives_interleaved_unknown_publications_and_two_reply_limit(controlled_library,tmp_path):
    m=controlled_library;box=m.board.dsp_mailbox
    for unused in range(5):publish(m,(0x013A,))
    publish(m,(0x027C,0xFF06),0xFE);publish(m,(0x035E,0x1234,0xFFFF))
    publish(m,(0x027C,0xFF06),0xFF);publish(m,(0x027C,0xFF06),2)
    assert [p['publication'] for p in box.rx_requests]==[6,8]
    assert box.rx_generation==box.rx_serviced==0 and box.rx_event is None
    before=deepcopy(box.summary());path=tmp_path/'CONTROLLED-known-request-proofs.ppst'
    save_state(m,path);clone=load_state(m,path)
    assert clone is not m and clone.board.dsp_mailbox.summary()==before


@pytest.mark.parametrize('field',('published_ticks','published_epoch'))
def test_aged_unserviced_request_cannot_restore_a_future_clock_proof(controlled_library,field):
    m=controlled_library;publish(m,(0x027C,0xFF06));box=m.board.dsp_mailbox
    for unused in range(33):publish(m,(0x013A,))
    assert all(r['publication']!=1 for r in box.history)
    box.validate_state()  # Unarmed frame clock does not consume the request.
    proof=dict(box.rx_requests[0]);proof[field]=1;box.rx_requests=(proof,)
    with pytest.raises(ValueError):box.validate_state()


def selected(m):
    m=receive(prefix(m),0x16C74)
    assert m.board.dsp_mailbox.rx_phase=='due' and m.board.dsp_mailbox.rx_owner is None
    # The hardware owner remains the original selected Source0 handler. The
    # bus caller is now a different architectural mode/stack, never executed.
    m.uc.reg_write(UC_ARM_REG_CPSR,0x32);m.cpu.set_reg(15,0x50000)
    m.cpu.set_reg(13,0x50200);m.cpu.set_reg(14,0x50211)
    return m


def test_selected_header_and_window_are_idempotent_in_either_order_from_other_context(controlled_library):
    m=selected(controlled_library);before=architecture(m);box=m.board.dsp_mailbox
    for unused in range(2):
        assert m.board.read(HEADER,2)==0x0202
        assert m.board.read(WINDOW+4,2)==6
        assert m.board.read(WINDOW,2)==0x02A8
    assert box.rx_cursor==3 and box.rx_phase=='copied' and architecture(m)==before
    m.board.write(CONTROL,2,1)
    assert box.rx_phase=='acknowledged' and architecture(m)==before
    receipt=deepcopy(box.rx_receipt)
    assert m.board.read(CONTROL,2)==1 and box.rx_receipt==receipt
    # Hardware ACK cannot bypass Source0's real final native counter/POLL ABI.
    before=protected(m)
    with pytest.raises(Trap):m.board.read(STATUS,2)
    assert protected(m)==before


def test_selected_ack_can_discard_unread_words_without_software_payload_proof(controlled_library,monkeypatch):
    m=selected(controlled_library);box=m.board.dsp_mailbox;before=architecture(m);read=m.read
    def no_payload(a,n):
        assert not (a<0x03167AC6 and 0x03166E54<a+n),'RX ACK read guest payload/ring'
        return read(a,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',no_payload)
        m.board.write(CONTROL,2,1)
    assert box.rx_cursor==0 and box.rx_phase=='acknowledged' and architecture(m)==before
    assert m.board.source0_timer.phase=='ack-ready'


def test_actual_rx_tail_counter_preserves_opaque_volatile_lr(controlled_library):
    m=receive(prefix(controlled_library),0x16DE2)
    box=m.board.dsp_mailbox;source=m.board.source0_timer
    assert box.rx_phase=='acknowledged' and not source.inputs['last30']
    # The original IRQ/copy/ACK/deferred path constructed the complete frame.
    # This declared volatile LR is not executed as a return or used to choose
    # a hardware counter value; no guest frame, data or callback is repaired.
    m.cpu.set_reg(14,0x03CD1FA5)
    before=architecture(m),m.read(0x3C270,0x8C),m.read(0x03166E54,0x100)
    assert m.board.read(0x06006030,2)==source.handler['frame_number']//1326
    assert source.inputs['last30'] and source.receipt['lr']==0x03CD1FA5
    source._structure();box._structure()
    assert (architecture(m),m.read(0x3C270,0x8C),m.read(0x03166E54,0x100))==before
    service=dict(kind='mailbox-rx',generation=box.rx_generation,
                 **{k:source.handler[k] for k in ('tcb','frame_count','frame_number')})
    assert box._rx_tail_receipt(source.receipt,service)
    for invalid in (True,-1,1<<32):
        receipt=dict(source.receipt,lr=invalid)
        assert not box._rx_tail_receipt(receipt,service)


@pytest.mark.parametrize('lifetime',('active','retired'))
def test_actual_rx_tail_receipt_stays_within_owner_time_and_status(controlled_library,lifetime):
    m=prefix(controlled_library)
    if lifetime=='active':receive(m,0x16DE4)  # Actual native H30 read completed.
    else:complete(m)  # Actual final POLL returned8000 and retired the RX owner.
    box=m.board.dsp_mailbox;source=m.board.source0_timer
    owner=box.rx_owner if lifetime=='active' else box.rx_history[-1]
    service=dict(kind='mailbox-rx',generation=owner['generation'],
                 **{k:owner[k] for k in ('tcb','frame_count','frame_number')})
    before=protected(m)
    assert box._rx_tail_receipt(source.receipt,service)
    limits=(source.last_ticks,source.last_epoch) if lifetime=='active' else (owner['retired_ticks'],owner['retired_epoch'])
    for field,limit in zip(('ticks','epoch'),limits):
        assert not box._rx_tail_receipt(dict(source.receipt,**{field:limit+1}),service)
    # These are forged scalar-proof inputs, never guest bus results.
    poll=dict(source.receipt,pc=0x16BEE,sp=0x3C2E8,register=0,
              value=2 if lifetime=='active' else 0x8000)
    assert box._rx_tail_receipt(poll,service)
    poll['value']=0x8000 if lifetime=='active' else 2
    assert not box._rx_tail_receipt(poll,service)
    assert protected(m)==before
